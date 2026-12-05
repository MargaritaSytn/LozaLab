"""Template text of a condition summary (Vision & Scope, BL-8, the fallback without a model).

The builder gets facts already selected from the farm's data and turns them
into localized items, each with references to the records it is based on.
It never receives names or e-mails of people, so no personal data can get
into a summary.
"""

from dataclasses import dataclass
from typing import Any

from app.core.i18n import format_number, translate
from app.models.enums import Metric, TaskResult, UnitSystem
from app.services.analytics_service import metric_unit, spread_converter, value_converter

TEMPLATE_VERSION = "template-1"
SEVERITY_DIGITS = 2


@dataclass(frozen=True)
class PlotEvents:
    """Events of one plot in the period."""

    plot_code: str
    rule_codes: list[str]
    rule_names: list[str]
    refs: list[str]
    max_severity: float


@dataclass(frozen=True)
class MetricChange:
    """Mean of a metric in the period and in the period just before it, metric units."""

    plot_code: str
    metric: Metric
    current: float
    previous: float | None


@dataclass(frozen=True)
class ClosedTask:
    ref: str
    plot_code: str
    result: TaskResult | None
    inspection_refs: list[str]


@dataclass(frozen=True)
class DraftTask:
    ref: str
    plot_code: str
    refs: list[str]


@dataclass(frozen=True)
class SummaryFacts:
    plot_events: list[PlotEvents]
    metric_changes: list[MetricChange]
    closed_tasks: list[ClosedTask]
    inspection_refs: list[str]
    drafts: list[DraftTask]


def _item(text: str, refs: list[str]) -> dict[str, Any]:
    return {"text": text, "refs": refs}


def _events_item(events: PlotEvents, locale: str, use_names: bool) -> dict[str, Any]:
    rules = events.rule_names if use_names else events.rule_codes
    text = translate(
        "summary_plot_events",
        locale,
        plot=events.plot_code,
        rules=", ".join(rules),
        severity=format_number(events.max_severity, locale, SEVERITY_DIGITS),
    )
    return _item(text, events.refs)


def _metric_item(change: MetricChange, locale: str, units: UnitSystem) -> dict[str, Any]:
    value = value_converter(change.metric, units)(change.current)
    params = {
        "plot": change.plot_code,
        "metric": translate(f"metric_{change.metric.value}", locale),
        "value": format_number(value, locale),
        "unit": metric_unit(change.metric, units),
    }
    if change.previous is None:
        return _item(translate("summary_metric_value", locale, **params), [])
    difference = spread_converter(change.metric, units)(change.current - change.previous)
    change_text = format_number(difference, locale, signed=True)
    return _item(translate("summary_metric_change", locale, change=change_text, **params), [])


def _closed_task_item(task: ClosedTask, locale: str) -> dict[str, Any]:
    result = translate(f"result_{task.result.value}", locale) if task.result else "—"
    text = translate(
        "summary_task_closed", locale, task=task.ref, plot=task.plot_code, result=result
    )
    return _item(text, [task.ref, *task.inspection_refs])


def compose_summary(
    facts: SummaryFacts, locale: str, units: UnitSystem, use_names: bool
) -> dict[str, Any]:
    """Structured summary: ``{"items": [{"text", "refs"}], "draft_tasks": [...]}``.

    With ``use_names=False`` rule names typed by users are replaced by rule
    codes; this is the safe variant used when the names fail validation.
    """
    items = [_events_item(events, locale, use_names) for events in facts.plot_events]
    if not facts.plot_events:
        items.append(_item(translate("summary_quiet", locale), []))
    items += [_metric_item(change, locale, units) for change in facts.metric_changes]
    items += [_closed_task_item(task, locale) for task in facts.closed_tasks]
    if facts.inspection_refs:
        count = translate("summary_inspections", locale, count=len(facts.inspection_refs))
        items.append(_item(count, facts.inspection_refs))
    return {
        "items": items,
        "draft_tasks": [
            {"ref": draft.ref, "plot": draft.plot_code, "refs": draft.refs}
            for draft in facts.drafts
        ],
    }


def texts_with_refs(content: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """Everything a summary shows to users, for validation."""
    pairs = [(item["text"], item["refs"]) for item in content["items"]]
    pairs += [(draft["ref"], [draft["ref"], *draft["refs"]]) for draft in content["draft_tasks"]]
    return pairs
