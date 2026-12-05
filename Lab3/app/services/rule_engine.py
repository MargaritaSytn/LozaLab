"""Detection of unusual conditions in hourly series (Vision & Scope, BL-4).

Every detector receives plain hourly series and returns periods with a
severity; it does not know about the database. A series is a list of
``(hour_start, value)`` pairs in time order; a missing hour breaks a period.
"""

import operator
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.services.agro_metrics import WET_HOUR_MIN_FRACTION
from app.services.plot_comparison import SeasonalNorm
from app.services.rule_params import (
    LeafWetnessParams,
    PlotDeviationParams,
    SeasonalDeviationParams,
    SharpChangeParams,
    ThresholdParams,
)

HOUR = timedelta(hours=1)
MIN_SEVERITY = 0.5
MAX_SEVERITY = 1.0
Z_SEVERITY_SCALE = 4  # |z| = 4 is treated as the most severe deviation (R-07)
VALUE_DIGITS = 2

HourSeries = Sequence[tuple[datetime, float | None]]

COMPARATORS: dict[str, Callable[[float, float], bool]] = {
    "lt": operator.lt,
    "le": operator.le,
    "gt": operator.gt,
    "ge": operator.ge,
}


@dataclass(frozen=True)
class Detection:
    """A period [start, end) when a rule held, with the reasons in ``causes``."""

    start: datetime
    end: datetime
    severity: float
    causes: list[dict[str, Any]] = field(default_factory=list)
    node_id: uuid.UUID | None = None


def threshold_severity(value: float, threshold: float, reference_range: float) -> float:
    """s = 0.5 + 0.5·min(1, |x − x_thr| / Δ): just crossing the threshold gives 0.5."""
    return MIN_SEVERITY + (MAX_SEVERITY - MIN_SEVERITY) * min(
        1.0, abs(value - threshold) / reference_range
    )


def z_severity(z_score: float) -> float:
    """s = min(1, |z| / 4) for rule R-07."""
    return min(MAX_SEVERITY, abs(z_score) / Z_SEVERITY_SCALE)


def flagged_runs(
    hours: Sequence[datetime], flags: Sequence[bool], min_hours: int
) -> list[tuple[int, int]]:
    """Index ranges ``(first, last)`` of consecutive flagged hours lasting ``min_hours`` or more."""
    runs = []
    start: int | None = None
    for index, flag in enumerate(flags):
        gap = index > 0 and hours[index] - hours[index - 1] != HOUR
        if start is not None and (not flag or gap):
            runs.append((start, index - 1))
            start = None
        if flag and start is None:
            start = index
    if start is not None:
        runs.append((start, len(flags) - 1))
    return [(first, last) for first, last in runs if last - first + 1 >= min_hours]


def _rounded(value: float) -> float:
    return round(value, VALUE_DIGITS)


def detect_threshold(series: HourSeries, params: ThresholdParams) -> list[Detection]:
    """R-01 – R-04: the value is beyond the threshold for at least ``min_duration_h`` hours.

    Severity uses the most extreme value of the period, so a long dry spell
    that kept getting drier is rated by its worst hour.
    """
    compare = COMPARATORS[params.op]
    hours = [hour for hour, _ in series]
    flags = [value is not None and compare(value, params.threshold) for _, value in series]
    pick_peak = min if params.op in ("lt", "le") else max
    detections = []
    for first, last in flagged_runs(hours, flags, params.min_duration_h):
        peak = pick_peak(value for _, value in series[first : last + 1] if value is not None)
        detections.append(
            Detection(
                start=hours[first],
                end=hours[last] + HOUR,
                severity=threshold_severity(peak, params.threshold, params.reference_range),
                causes=[
                    {
                        "peak": _rounded(peak),
                        "threshold": params.threshold,
                        "duration_h": last - first + 1,
                    }
                ],
            )
        )
    return detections


def detect_leaf_wetness(
    wet_fraction: Mapping[datetime, float],
    temperature: Mapping[datetime, float],
    humidity: Mapping[datetime, float],
    params: LeafWetnessParams,
) -> list[Detection]:
    """R-05: wet leaves at t_min ≤ T ≤ t_max and RH ≥ rh_min for at least ``min_wet_hours``.

    The duration itself is the value compared with the threshold, so the
    reference range Δ is given in hours.
    """
    hours = sorted(wet_fraction)

    def favourable(hour: datetime) -> bool:
        t, rh = temperature.get(hour), humidity.get(hour)
        return (
            wet_fraction[hour] >= WET_HOUR_MIN_FRACTION
            and t is not None
            and params.t_min <= t <= params.t_max
            and rh is not None
            and rh >= params.rh_min
        )

    detections = []
    for first, last in flagged_runs(hours, [favourable(h) for h in hours], params.min_wet_hours):
        duration = last - first + 1
        detections.append(
            Detection(
                start=hours[first],
                end=hours[last] + HOUR,
                severity=threshold_severity(duration, params.min_wet_hours, params.reference_range),
                causes=[{"wet_hours": duration, "threshold": params.min_wet_hours}],
            )
        )
    return detections


def detect_sharp_change(
    series: HourSeries, params: SharpChangeParams, since: datetime
) -> list[Detection]:
    """R-06: max − min of the trailing ``window_h`` hours reaches ``delta_pp``.

    The series starts ``window_h`` hours before ``since`` so the first hours of
    the evaluated period also have a full look-back window.
    """
    window = timedelta(hours=params.window_h)
    hours = [hour for hour, _ in series]
    swings: list[float] = []
    for hour in hours:
        recent = [v for h, v in series if hour - window < h <= hour and v is not None]
        swings.append(max(recent) - min(recent) if recent else 0.0)
    flags = [
        hour >= since and swing >= params.delta_pp
        for hour, swing in zip(hours, swings, strict=True)
    ]
    detections = []
    for first, last in flagged_runs(hours, flags, min_hours=1):
        peak = max(swings[first : last + 1])
        detections.append(
            Detection(
                start=hours[first],
                end=hours[last] + HOUR,
                severity=threshold_severity(peak, params.delta_pp, params.reference_range),
                causes=[{"change_pp": _rounded(peak), "threshold": params.delta_pp}],
            )
        )
    return detections


def detect_plot_deviation(
    z_scores: HourSeries, params: PlotDeviationParams, metric: str
) -> list[Detection]:
    """R-07: |z| ≥ z_threshold for at least ``min_duration_h`` hours."""
    hours = [hour for hour, _ in z_scores]
    flags = [z is not None and abs(z) >= params.z_threshold for _, z in z_scores]
    detections = []
    for first, last in flagged_runs(hours, flags, params.min_duration_h):
        peak = max(
            (z for _, z in z_scores[first : last + 1] if z is not None), key=lambda z: abs(z)
        )
        detections.append(
            Detection(
                start=hours[first],
                end=hours[last] + HOUR,
                severity=max(MIN_SEVERITY, z_severity(peak)),
                causes=[
                    {"metric": metric, "z_peak": _rounded(peak), "duration_h": last - first + 1}
                ],
            )
        )
    return detections


def detect_seasonal_deviation(
    series: HourSeries,
    norm_for: Callable[[datetime], SeasonalNorm | None],
    params: SeasonalDeviationParams,
    metric: str,
) -> list[Detection]:
    """R-08: |x − x̄hist| ≥ k·σhist; severity grows by 0.5 per extra σ.

    Hours without enough history are not flagged: without a norm there is
    nothing to deviate from.
    """

    def excess(hour: datetime, value: float | None) -> float | None:
        norm = norm_for(hour)
        if value is None or norm is None or norm.std == 0:
            return None
        if norm.seasons < params.min_history_seasons:
            return None
        return abs(value - norm.mean) / norm.std

    sigmas = [excess(hour, value) for hour, value in series]
    hours = [hour for hour, _ in series]
    flags = [sigma is not None and sigma >= params.sigma_threshold for sigma in sigmas]
    detections = []
    for first, last in flagged_runs(hours, flags, min_hours=1):
        peak = max(sigma for sigma in sigmas[first : last + 1] if sigma is not None)
        detections.append(
            Detection(
                start=hours[first],
                end=hours[last] + HOUR,
                severity=threshold_severity(peak, params.sigma_threshold, reference_range=1),
                causes=[{"metric": metric, "sigma_peak": _rounded(peak)}],
            )
        )
    return detections


def detect_stuck_values(
    series: Sequence[tuple[datetime, float | None, int]], stuck_hours: int, metric: str
) -> list[Detection]:
    """R-09: σ = 0 over several readings for ``stuck_hours`` hours means a frozen sensor.

    ``series`` holds ``(hour, std, sample_count)``; one reading per hour has no
    spread by definition, so such hours are not evidence of a fault.
    """
    hours = [hour for hour, _, _ in series]
    flags = [std == 0 and count > 1 for _, std, count in series]
    return [
        Detection(
            start=hours[first],
            end=hours[last] + HOUR,
            severity=MAX_SEVERITY,
            causes=[{"fault": "stuck", "metric": metric, "duration_h": last - first + 1}],
        )
        for first, last in flagged_runs(hours, flags, stuck_hours)
    ]


def detect_silence(
    last_seen_at: datetime | None, interval_s: int, missing_intervals: int, now: datetime
) -> Detection | None:
    """R-09: no data for ``missing_intervals`` measurement intervals; the period lasts until now."""
    if last_seen_at is None:
        return None
    silence = now - last_seen_at
    if silence < timedelta(seconds=interval_s * missing_intervals):
        return None
    return Detection(
        start=last_seen_at,
        end=now,
        severity=MAX_SEVERITY,
        causes=[{"fault": "no_data", "silent_h": _rounded(silence / HOUR)}],
    )


def detect_invalid_readings(flagged_times: Sequence[datetime]) -> Detection | None:
    """R-09: readings outside the physical range or with a sensor error flag."""
    if not flagged_times:
        return None
    first, last = min(flagged_times), max(flagged_times)
    return Detection(
        start=first.replace(minute=0, second=0, microsecond=0),
        end=last.replace(minute=0, second=0, microsecond=0) + HOUR,
        severity=MAX_SEVERITY,
        causes=[{"fault": "invalid_values", "readings": len(flagged_times)}],
    )


def merge_overlapping(detections: Sequence[Detection]) -> list[Detection]:
    """Join periods of one rule (and one node) that overlap or touch into a single detection.

    One event per continuous problem is easier to act on than several
    events for its different symptoms, so their causes are kept together.
    """
    merged: list[Detection] = []
    for detection in sorted(detections, key=lambda item: (str(item.node_id), item.start)):
        last = merged[-1] if merged else None
        if last and last.node_id == detection.node_id and detection.start <= last.end:
            merged[-1] = Detection(
                start=last.start,
                end=max(last.end, detection.end),
                severity=max(last.severity, detection.severity),
                causes=last.causes + detection.causes,
                node_id=last.node_id,
            )
        else:
            merged.append(detection)
    return merged
