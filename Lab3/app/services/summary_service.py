"""Condition summaries with draft inspection tasks (Vision & Scope, BL-8).

Flow of BL-8 without a language model: the facts of the period are taken
only from the farm's own records; the text is built by a template, checked
for references and forbidden terms, and if user-typed names break the check,
it is rebuilt with codes instead of names (the "repeat once" step).
"""

import statistics
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.core.i18n import translate
from app.core.security import utc_now
from app.models import (
    ConditionEvent,
    Inspection,
    InspectionTask,
    Plot,
    Summary,
    TaskStatusHistory,
    User,
)
from app.models.enums import FarmRole, Metric, SummaryStatus, TaskSource, TaskStatus
from app.repositories.analytics import AggregateRepository
from app.repositories.entities import (
    EventRepository,
    InspectionRepository,
    PlotRepository,
    RuleRepository,
    SummaryRepository,
    TaskHistoryRepository,
    TaskRepository,
)
from app.schemas.work import SummaryRequest
from app.services.access import AccessService
from app.services.analytics_service import resolve_period
from app.services.settings_service import SettingsService
from app.services.summary_builder import (
    TEMPLATE_VERSION,
    ClosedTask,
    DraftTask,
    MetricChange,
    PlotEvents,
    SummaryFacts,
    compose_summary,
    texts_with_refs,
)
from app.services.summary_validation import parse_ref, summary_issues

SUMMARIZED_METRICS = (Metric.SOIL_MOISTURE, Metric.AIR_TEMPERATURE)
GENERATOR_NAME = "template"
LIMIT_WINDOW = timedelta(hours=24)


class SummaryService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.summaries = SummaryRepository(db)
        self.events = EventRepository(db)
        self.tasks = TaskRepository(db)
        self.history = TaskHistoryRepository(db)
        self.inspections = InspectionRepository(db)
        self.plots = PlotRepository(db)
        self.rules = RuleRepository(db)
        self.aggregates = AggregateRepository(db)
        self.access = AccessService(db)

    def request_summary(
        self, user: User, farm_id: uuid.UUID, data: SummaryRequest, locale: str
    ) -> Summary:
        """Build, validate and store a summary; plots needing a check get draft tasks."""
        self.access.require(user, farm_id, FarmRole.AGRONOMIST)
        if data.plot_id is not None:
            self.access.require_plot(user, data.plot_id, FarmRole.AGRONOMIST)
        self._check_daily_limit(farm_id)
        start, end = resolve_period(data.period_start, data.period_end)
        plots = self._plots(farm_id, data.plot_id)
        drafts = self._create_drafts(farm_id, plots, locale)
        facts = self._facts(farm_id, plots, (start, end), drafts, locale)
        status, content = self._validated_content(farm_id, facts, locale, user)
        summary = self.summaries.add(
            Summary(
                farm_id=farm_id,
                plot_id=data.plot_id,
                period_start=start,
                period_end=end,
                locale=locale,
                status=status,
                content=content,
                model_name=GENERATOR_NAME,
                prompt_version=TEMPLATE_VERSION,
                requested_by=user.id,
            )
        )
        self.db.commit()
        return summary

    def list_summaries(
        self, user: User, farm_id: uuid.UUID, limit: int, offset: int
    ) -> tuple[list[Summary], int]:
        self.access.require(user, farm_id, FarmRole.VIEWER)
        condition = Summary.farm_id == farm_id
        items = self.summaries.list(
            condition, order_by=[Summary.created_at.desc()], limit=limit, offset=offset
        )
        return items, self.summaries.count(condition)

    def get_summary(self, user: User, summary_id: uuid.UUID) -> Summary:
        summary = self.summaries.get(summary_id)
        if summary is None:
            raise NotFoundError("summary")
        self.access.require(user, summary.farm_id, FarmRole.VIEWER)
        return summary

    def _check_daily_limit(self, farm_id: uuid.UUID) -> None:
        """IR-15: the administrator limits how many summaries one farm requests per day.

        Every summary creates draft tasks and scans a period of measurements,
        so an unlimited number of requests would flood the farm with drafts.
        """
        limit = SettingsService(self.db).current().summary_daily_limit
        recent = self.summaries.count(
            Summary.farm_id == farm_id, Summary.created_at >= utc_now() - LIMIT_WINDOW
        )
        if recent >= limit:
            raise AppError("summary_limit_reached", status_code=429, limit=limit)

    # ── Validation ──

    def _validated_content(
        self, farm_id: uuid.UUID, facts: SummaryFacts, locale: str, user: User
    ) -> tuple[SummaryStatus, dict[str, Any] | None]:
        """First attempt with names, one more with codes only; otherwise the summary fails."""
        attempts = ((True, SummaryStatus.READY), (False, SummaryStatus.FALLBACK))
        for use_names, status in attempts:
            content = compose_summary(facts, locale, user.unit_system, use_names)
            pairs = texts_with_refs(content)
            all_refs = {ref for _, refs in pairs for ref in refs}
            if not summary_issues(pairs, self._existing_refs(farm_id, all_refs)):
                return status, content
        return SummaryStatus.FAILED, None

    def _existing_refs(self, farm_id: uuid.UUID, refs: set[str]) -> set[str]:
        """References that point to records of this farm, checked in the database.

        The check does not trust the builder: a reference to another farm's
        record would disclose its existence.
        """
        ids: dict[str, list[int]] = defaultdict(list)
        for ref in refs:
            parsed = parse_ref(ref)
            if parsed is not None:
                ids[parsed[0]].append(parsed[1])
        sources = {
            "E": (self.events, ConditionEvent),
            "T": (self.tasks, InspectionTask),
            "I": (self.inspections, Inspection),
        }
        existing = set()
        for kind, record_ids in ids.items():
            repository, model = sources[kind]
            rows = repository.list(model.id.in_(record_ids), model.farm_id == farm_id)
            existing |= {f"{kind}-{row.id}" for row in rows}
        return existing

    # ── Facts of the period ──

    def _plots(self, farm_id: uuid.UUID, plot_id: uuid.UUID | None) -> list[Plot]:
        if plot_id is not None:
            return [self.plots.get(plot_id)]
        return self.plots.list(Plot.farm_id == farm_id, order_by=[Plot.code])

    def _facts(
        self,
        farm_id: uuid.UUID,
        plots: list[Plot],
        period: tuple[datetime, datetime],
        drafts: list[DraftTask],
        locale: str,
    ) -> SummaryFacts:
        start, end = period
        codes = {plot.id: plot.code for plot in plots}
        plot_id = plots[0].id if len(plots) == 1 else None
        events = [
            e for e in self.events.overlapping(farm_id, plot_id, start, end) if e.plot_id in codes
        ]
        return SummaryFacts(
            plot_events=self._plot_events(events, codes, locale),
            metric_changes=self._metric_changes(plots, start, end),
            closed_tasks=self._closed_tasks(farm_id, codes, start, end),
            inspection_refs=[
                f"I-{inspection.id}"
                for inspection in self.inspections.list(
                    Inspection.farm_id == farm_id,
                    Inspection.plot_id.in_(codes),
                    Inspection.observed_at >= start,
                    Inspection.observed_at < end,
                    order_by=[Inspection.id],
                )
            ],
            drafts=drafts,
        )

    def _plot_events(
        self, events: list[ConditionEvent], codes: dict[uuid.UUID, str], locale: str
    ) -> list[PlotEvents]:
        by_plot: dict[uuid.UUID, list[ConditionEvent]] = defaultdict(list)
        for event in events:
            by_plot[event.plot_id].append(event)
        result = []
        for plot_id, plot_events in by_plot.items():
            rules = {r.id: r for e in plot_events if (r := self.rules.get(e.rule_id)) is not None}
            ordered = sorted(rules.values(), key=lambda rule: rule.code)
            result.append(
                PlotEvents(
                    plot_code=codes[plot_id],
                    rule_codes=[rule.code for rule in ordered],
                    rule_names=[
                        rule.name_en if locale == "en" else rule.name_uk for rule in ordered
                    ],
                    refs=[f"E-{event.id}" for event in plot_events],
                    max_severity=max(float(event.severity) for event in plot_events),
                )
            )
        return sorted(result, key=lambda item: item.plot_code)

    def _metric_changes(
        self, plots: list[Plot], start: datetime, end: datetime
    ) -> list[MetricChange]:
        """Mean of each metric in the period against the period of the same length before it."""
        previous_start = start - (end - start)
        changes = []
        for plot in plots:
            for metric in SUMMARIZED_METRICS:
                current = self._mean(plot.id, metric, start, end)
                if current is not None:
                    previous = self._mean(plot.id, metric, previous_start, start)
                    changes.append(MetricChange(plot.code, metric, current, previous))
        return changes

    def _mean(
        self, plot_id: uuid.UUID, metric: Metric, start: datetime, end: datetime
    ) -> float | None:
        values = [
            hour.mean
            for hour in self.aggregates.plot_hourly(plot_id, metric, start, end)
            if hour.mean is not None
        ]
        return statistics.fmean(values) if values else None

    def _closed_tasks(
        self, farm_id: uuid.UUID, codes: dict[uuid.UUID, str], start: datetime, end: datetime
    ) -> list[ClosedTask]:
        tasks = self.tasks.list(
            InspectionTask.farm_id == farm_id,
            InspectionTask.plot_id.in_(codes),
            InspectionTask.status == TaskStatus.CLOSED,
            InspectionTask.closed_at >= start,
            InspectionTask.closed_at < end,
            order_by=[InspectionTask.closed_at],
        )
        return [
            ClosedTask(
                ref=f"T-{task.id}",
                plot_code=codes[task.plot_id],
                result=task.result,
                inspection_refs=[
                    f"I-{inspection.id}"
                    for inspection in self.inspections.list(Inspection.task_id == task.id)
                ],
            )
            for task in tasks
        ]

    # ── Draft tasks ──

    def _create_drafts(self, farm_id: uuid.UUID, plots: list[Plot], locale: str) -> list[DraftTask]:
        """Propose a check for every plot whose active events are not covered by any task.

        Drafts do not enter the inspection list until an agronomist confirms
        them (status Draft → New) or rejects them (Draft → Cancelled).
        """
        pending = self.tasks.event_ids_in_pending_tasks(farm_id)
        uncovered: dict[uuid.UUID, list[ConditionEvent]] = defaultdict(list)
        for event in self.events.active_for_farm(farm_id):
            if event.id not in pending:
                uncovered[event.plot_id].append(event)
        drafts = []
        for plot in plots:
            events = uncovered.get(plot.id)
            if not events:
                continue
            refs = [f"E-{event.id}" for event in events]
            task = self.tasks.add(
                InspectionTask(
                    farm_id=farm_id,
                    plot_id=plot.id,
                    title=translate("task_title_draft", locale, plot=plot.code),
                    description=translate("draft_reason", locale, refs=", ".join(refs)),
                    status=TaskStatus.DRAFT,
                    source=TaskSource.SUMMARY,
                    events=events,
                )
            )
            self.history.add(
                TaskStatusHistory(task_id=task.id, from_status=None, to_status=TaskStatus.DRAFT)
            )
            drafts.append(DraftTask(ref=f"T-{task.id}", plot_code=plot.code, refs=refs))
        return drafts
