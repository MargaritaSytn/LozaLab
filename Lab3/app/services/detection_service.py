"""Evaluation of rules R-01 – R-09 and synchronization of condition events (BL-4)."""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import ConditionEvent, Plot, Rule, SensorNode
from app.models.enums import EventStatus, Metric, NodeStatus
from app.models.measurement import QUALITY_OUT_OF_RANGE, QUALITY_SENSOR_ERROR
from app.repositories.analytics import AggregateRepository, PlotHour, ReadingWindowRepository
from app.repositories.entities import (
    EventRepository,
    FarmRepository,
    NodeRepository,
    PlotRepository,
    RuleRepository,
)
from app.services.aggregation_service import floor_hour
from app.services.comparison_service import ComparisonService
from app.services.plot_comparison import SeasonalNorm, Standardized
from app.services.rule_engine import (
    Detection,
    HourSeries,
    detect_invalid_readings,
    detect_leaf_wetness,
    detect_plot_deviation,
    detect_seasonal_deviation,
    detect_sharp_change,
    detect_silence,
    detect_stuck_values,
    detect_threshold,
    merge_overlapping,
)
from app.services.rule_params import (
    LeafWetnessParams,
    NodeFaultParams,
    PlotDeviationParams,
    SeasonalDeviationParams,
    SharpChangeParams,
    ThresholdParams,
)
from app.services.settings_service import SettingsService

logger = logging.getLogger(__name__)

INVALID_READING_FLAGS = QUALITY_OUT_OF_RANGE | QUALITY_SENSOR_ERROR
STUCK_CHECKED_METRICS = (Metric.SOIL_MOISTURE, Metric.AIR_TEMPERATURE, Metric.AIR_HUMIDITY)
SEVERITY_STEP = Decimal("0.01")


@dataclass
class EvaluationContext:
    """Everything shared by the rules of one farm during one run."""

    farm_id: uuid.UUID
    zone: ZoneInfo
    start: datetime
    end: datetime
    now: datetime
    z_cache: dict[Metric, dict[datetime, Standardized[uuid.UUID]]] = field(default_factory=dict)
    norm_cache: dict[tuple[uuid.UUID, Metric, date], SeasonalNorm | None] = field(
        default_factory=dict
    )


@dataclass
class EvaluationResult:
    created: int = 0
    updated: int = 0
    closed: int = 0
    skipped_rules: list[str] = field(default_factory=list)

    def add(self, other: "EvaluationResult") -> None:
        self.created += other.created
        self.updated += other.updated
        self.closed += other.closed
        self.skipped_rules += other.skipped_rules


_STATISTIC_FIELDS = {"mean": "mean", "min": "minimum", "max": "maximum"}


def _series(hours: list[PlotHour], statistic: str = "mean") -> HourSeries:
    return [(hour.hour_start, getattr(hour, _STATISTIC_FIELDS[statistic])) for hour in hours]


def _overlaps(event: ConditionEvent, detection: Detection) -> bool:
    ends_after_start = event.ended_at is None or event.ended_at >= detection.start
    return (
        event.node_id == detection.node_id
        and ends_after_start
        and (event.started_at <= detection.end)
    )


def _severity(value: float) -> Decimal:
    return Decimal(str(value)).quantize(SEVERITY_STEP)


class DetectionService:
    """Runs the rules over the recent hourly aggregates of a farm.

    The run is idempotent: a period that overlaps an existing event of the
    same rule updates that event instead of creating a duplicate, and an
    active event whose condition is gone is closed.
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.farms = FarmRepository(db)
        self.plots = PlotRepository(db)
        self.nodes = NodeRepository(db)
        self.rules = RuleRepository(db)
        self.events = EventRepository(db)
        self.aggregates = AggregateRepository(db)
        self.readings = ReadingWindowRepository(db)
        self.comparison = ComparisonService(db)
        self.detectors: dict[str, Callable[[Rule, Plot, EvaluationContext], list[Detection]]] = {
            "R-01": self._threshold,
            "R-02": self._threshold,
            "R-03": self._threshold,
            "R-04": self._threshold,
            "R-05": self._leaf_wetness,
            "R-06": self._sharp_change,
            "R-07": self._plot_deviation,
            "R-08": self._seasonal_deviation,
            "R-09": self._node_fault,
        }

    def evaluate_farm(self, farm_id: uuid.UUID, now: datetime) -> EvaluationResult:
        """Evaluate every enabled rule on every plot of a farm and commit the events."""
        farm = self.farms.get(farm_id)
        if farm is None:
            raise NotFoundError("farm")
        end = floor_hour(now)
        context = EvaluationContext(
            farm_id=farm_id,
            zone=ZoneInfo(farm.timezone),
            start=end - timedelta(hours=SettingsService(self.db).current().detection_window_h),
            end=end,
            now=now,
        )
        result = EvaluationResult()
        for plot in self.plots.list(Plot.farm_id == farm_id, order_by=[Plot.code]):
            for rule in self._effective_rules(farm_id, plot.id):
                result.add(self._evaluate_rule(rule, plot, context))
        self.db.commit()
        return result

    def _effective_rules(self, farm_id: uuid.UUID, plot_id: uuid.UUID) -> list[Rule]:
        """Farm rules where a plot-specific rule with the same code replaces the farm one."""
        by_code: dict[str, Rule] = {}
        for rule in self.rules.enabled_for_plot(farm_id, plot_id):
            if rule.plot_id is not None or rule.code not in by_code:
                by_code[rule.code] = rule
        return list(by_code.values())

    def _evaluate_rule(
        self, rule: Rule, plot: Plot, context: EvaluationContext
    ) -> EvaluationResult:
        detector = self.detectors.get(rule.code)
        if detector is None:
            return EvaluationResult()
        try:
            detections = detector(rule, plot, context)
        except ValidationError:
            # A typo in the JSON parameters must not stop the other rules.
            logger.warning("Rule %s (%s) has invalid parameters, skipped", rule.code, rule.id)
            return EvaluationResult(skipped_rules=[rule.code])
        return self._sync_events(rule, plot, merge_overlapping(detections), context)

    # ── Detectors: they translate stored data into series for the pure functions ──

    def _threshold(self, rule: Rule, plot: Plot, context: EvaluationContext) -> list[Detection]:
        params = _params(ThresholdParams, rule)
        hours = self.aggregates.plot_hourly(plot.id, rule.metric, context.start, context.end)
        in_season = [
            hour for hour in hours if params.in_season(hour.hour_start.astimezone(context.zone))
        ]
        return detect_threshold(_series(in_season, params.statistic), params)

    def _leaf_wetness(self, rule: Rule, plot: Plot, context: EvaluationContext) -> list[Detection]:
        params = _params(LeafWetnessParams, rule)

        def means(metric: Metric) -> dict[datetime, float]:
            hours = self.aggregates.plot_hourly(plot.id, metric, context.start, context.end)
            return {hour.hour_start: hour.mean for hour in hours if hour.mean is not None}

        return detect_leaf_wetness(
            means(Metric.LEAF_WETNESS),
            means(Metric.AIR_TEMPERATURE),
            means(Metric.AIR_HUMIDITY),
            params,
        )

    def _sharp_change(self, rule: Rule, plot: Plot, context: EvaluationContext) -> list[Detection]:
        params = _params(SharpChangeParams, rule)
        look_back = context.start - timedelta(hours=params.window_h)
        hours = self.aggregates.plot_hourly(plot.id, Metric.SOIL_MOISTURE, look_back, context.end)
        return detect_sharp_change(_series(hours), params, since=context.start)

    def _plot_deviation(
        self, rule: Rule, plot: Plot, context: EvaluationContext
    ) -> list[Detection]:
        params = _params(PlotDeviationParams, rule)
        detections = []
        for metric in params.metrics:
            if metric not in context.z_cache:
                context.z_cache[metric] = self.comparison.hourly_z_scores(
                    context.farm_id, metric, context.start, context.end
                )
            z_series = [
                (hour, result.z_scores.get(plot.id))
                for hour, result in context.z_cache[metric].items()
            ]
            detections += detect_plot_deviation(z_series, params, metric)
        return detections

    def _seasonal_deviation(
        self, rule: Rule, plot: Plot, context: EvaluationContext
    ) -> list[Detection]:
        params = _params(SeasonalDeviationParams, rule)
        detections = []
        for metric in params.metrics:

            def norm_for(hour: datetime, metric: Metric = metric) -> SeasonalNorm | None:
                day = hour.astimezone(context.zone).date()
                week = day - timedelta(days=day.weekday())
                key = (plot.id, metric, week)
                if key not in context.norm_cache:
                    context.norm_cache[key] = self.comparison.seasonal_norm_for(
                        plot.id, metric, day, context.zone
                    )
                return context.norm_cache[key]

            hours = self.aggregates.plot_hourly(plot.id, metric, context.start, context.end)
            detections += detect_seasonal_deviation(_series(hours), norm_for, params, metric)
        return detections

    def _node_fault(self, rule: Rule, plot: Plot, context: EvaluationContext) -> list[Detection]:
        """R-09 is evaluated per node, so each faulty node gets its own event."""
        params = _params(NodeFaultParams, rule)
        nodes = self.nodes.list(
            SensorNode.plot_id == plot.id, SensorNode.status == NodeStatus.ACTIVE
        )
        detections = []
        for node in nodes:
            found = self._faults_of_node(node, params, context)
            detections += [replace(detection, node_id=node.id) for detection in found]
        return detections

    def _faults_of_node(
        self, node: SensorNode, params: NodeFaultParams, context: EvaluationContext
    ) -> list[Detection]:
        faults: list[Detection | None] = [
            detect_silence(
                node.last_seen_at,
                node.measurement_interval_s,
                params.missing_intervals,
                context.now,
            ),
            detect_invalid_readings(
                self.readings.flagged_times(
                    node.id, context.start, context.end, INVALID_READING_FLAGS
                )
            ),
        ]
        for metric in STUCK_CHECKED_METRICS:
            rows = self.aggregates.node_hourly(node.id, metric, context.start, context.end)
            series = [
                (
                    row.hour_start,
                    None if row.std_value is None else float(row.std_value),
                    row.sample_count,
                )
                for row in rows
            ]
            faults += detect_stuck_values(series, params.stuck_hours, metric)
        return [fault for fault in faults if fault is not None]

    # ── Events ──

    def _sync_events(
        self,
        rule: Rule,
        plot: Plot,
        detections: list[Detection],
        context: EvaluationContext,
    ) -> EvaluationResult:
        """Create, extend or close events so that they match the detections of this run."""
        result = EvaluationResult()
        existing = self.events.not_ended_before(plot.id, rule.id, context.start)
        matched: set[int] = set()
        for detection in detections:
            ongoing = detection.end >= context.end
            event = next((e for e in existing if _overlaps(e, detection)), None)
            if event is None:
                event = self.events.add(self._new_event(rule, plot, detection, ongoing))
                result.created += 1
            else:
                self._update_event(rule, event, detection, ongoing)
                result.updated += 1
            matched.add(event.id)
        for event in existing:
            if event.status == EventStatus.ACTIVE and event.id not in matched:
                # The condition is gone; it ended at the latest before this window.
                event.status = EventStatus.CLOSED
                event.ended_at = max(event.started_at, context.start)
                result.closed += 1
        self.db.flush()
        return result

    @staticmethod
    def _new_event(rule: Rule, plot: Plot, detection: Detection, ongoing: bool) -> ConditionEvent:
        return ConditionEvent(
            farm_id=plot.farm_id,
            plot_id=plot.id,
            node_id=detection.node_id,
            rule_id=rule.id,
            started_at=detection.start,
            ended_at=None if ongoing else detection.end,
            severity=_severity(detection.severity),
            status=EventStatus.ACTIVE if ongoing else EventStatus.CLOSED,
            details=_details(rule, detection, detection.start),
        )

    @staticmethod
    def _update_event(
        rule: Rule, event: ConditionEvent, detection: Detection, ongoing: bool
    ) -> None:
        event.started_at = min(event.started_at, detection.start)
        event.ended_at = None if ongoing else detection.end
        event.status = EventStatus.ACTIVE if ongoing else EventStatus.CLOSED
        # The window moves on, so the worst hour may already be behind it.
        event.severity = max(event.severity, _severity(detection.severity))
        event.details = _details(rule, detection, event.started_at)


def _params[ParamsT: BaseModel](model: type[ParamsT], rule: Rule) -> ParamsT:
    return model.model_validate(rule.params)


def _details(rule: Rule, detection: Detection, started_at: datetime) -> dict[str, Any]:
    """Event details with references to the hourly aggregates that caused it."""
    return {
        "rule_code": rule.code,
        "metric": rule.metric,
        "aggregates": {"from": started_at.isoformat(), "to": detection.end.isoformat()},
        "causes": detection.causes,
    }
