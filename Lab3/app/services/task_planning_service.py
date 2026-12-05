"""Inspection tasks created from condition events (Vision & Scope, BL-5 and BL-6)."""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.i18n import translate
from app.models import ConditionEvent, InspectionTask, Notification, Plot, Rule, TaskStatusHistory
from app.models.enums import FarmRole, TaskPriority, TaskSource, TaskStatus
from app.repositories.entities import (
    EventRepository,
    MemberRepository,
    NotificationRepository,
    PlotRepository,
    RuleRepository,
    TaskHistoryRepository,
    TaskRepository,
)
from app.services.priority import (
    LEVEL_DEADLINES,
    EventInput,
    Priority,
    RepeatPolicy,
    compute_priority,
    is_repeat_suppressed,
)
from app.services.settings_service import SettingsService

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
NOTIFIED_ROLES = (FarmRole.OWNER, FarmRole.AGRONOMIST)
LEVEL_ORDER = [TaskPriority.LOW, TaskPriority.MEDIUM, TaskPriority.HIGH, TaskPriority.CRITICAL]


@dataclass
class PlanningResult:
    created: int = 0
    updated: int = 0
    suppressed: int = 0
    notified: int = 0


class TaskPlanningService:
    """Keeps one automatic task per plot in step with the plot's active events.

    The task's priority is recalculated on every run, because the event
    durations and the time since the last check keep growing.
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.events = EventRepository(db)
        self.tasks = TaskRepository(db)
        self.history = TaskHistoryRepository(db)
        self.plots = PlotRepository(db)
        self.rules = RuleRepository(db)
        self.members = MemberRepository(db)
        self.notifications = NotificationRepository(db)
        settings = SettingsService(db).current()
        self.repeat_policy = RepeatPolicy(
            quiet_period=timedelta(hours=settings.repeat_quiet_period_h),
            min_rise=settings.repeat_severity_rise,
        )
        self.notified_levels = set(settings.notification_levels)

    def plan_farm(self, farm_id: uuid.UUID, now: datetime) -> PlanningResult:
        result = PlanningResult()
        pending = self.tasks.event_ids_in_pending_tasks(farm_id)
        by_plot: dict[uuid.UUID, list[ConditionEvent]] = defaultdict(list)
        for event in self.events.active_for_farm(farm_id):
            if event.rule_id is not None:  # the weight of a deleted rule is unknown
                by_plot[event.plot_id].append(event)
        for plot_id, events in by_plot.items():
            plot = self.plots.get(plot_id)
            new_events = [event for event in events if event.id not in pending]
            self._plan_plot(plot, new_events, now, result)
        self.db.commit()
        return result

    def _plan_plot(
        self, plot: Plot, new_events: list[ConditionEvent], now: datetime, result: PlanningResult
    ) -> None:
        task = self.tasks.open_rule_task(plot.id)
        if task is None:
            allowed = self._not_repeated(plot, new_events, now)
            result.suppressed += len(new_events) - len(allowed)
            if not allowed:
                return
            task = self._create_task(plot, allowed, now)
            previous_level = None
            result.created += 1
        else:
            task.events.extend(new_events)
            previous_level = task.priority_level
            result.updated += 1
        priority = self._priority(plot, task.events, now)
        self._apply(task, priority, now)
        if self._needs_notice(previous_level, priority.level):
            result.notified += self._notify(plot, task)

    def _not_repeated(
        self, plot: Plot, events: list[ConditionEvent], now: datetime
    ) -> list[ConditionEvent]:
        """BL-6: drop events of rules checked during the quiet period that did not get worse."""
        last = self.tasks.last_closed(plot.id)
        if last is None or last.closed_at is None:
            return events
        checked = _severity_by_rule(last)
        since_close = now - last.closed_at
        return [
            event
            for event in events
            if not is_repeat_suppressed(
                checked.get(self._rule(event.rule_id).code),
                float(event.severity),
                since_close,
                self.repeat_policy,
            )
        ]

    def _create_task(
        self, plot: Plot, events: list[ConditionEvent], now: datetime
    ) -> InspectionTask:
        codes = sorted({self._rule(event.rule_id).code for event in events})
        title = translate(
            "task_title_auto", get_settings().default_locale, plot=plot.code, rules=", ".join(codes)
        )
        task = self.tasks.add(
            InspectionTask(
                farm_id=plot.farm_id,
                plot_id=plot.id,
                title=title,
                status=TaskStatus.NEW,
                source=TaskSource.RULE,
                events=list(events),
            )
        )
        self.history.add(
            TaskStatusHistory(
                task_id=task.id,
                from_status=None,
                to_status=TaskStatus.NEW,
                changed_at=now,
                comment=", ".join(f"E-{event.id}" for event in events),
            )
        )
        return task

    def _priority(self, plot: Plot, events: list[ConditionEvent], now: datetime) -> Priority:
        last = self.tasks.last_closed(plot.id)
        days_since_check = (now - last.closed_at) / DAY if last and last.closed_at else None
        inputs = [
            EventInput(
                event_id=event.id,
                rule_code=self._rule(event.rule_id).code,
                weight=self._rule(event.rule_id).weight,
                severity=float(event.severity),
                duration_h=((event.ended_at or now) - event.started_at) / HOUR,
            )
            for event in events
            if event.rule_id is not None
        ]
        return compute_priority(inputs, days_since_check, float(plot.importance_factor))

    @staticmethod
    def _apply(task: InspectionTask, priority: Priority, now: datetime) -> None:
        task.priority_score = Decimal(str(priority.score))
        task.priority_level = priority.level
        task.priority_breakdown = priority.breakdown()
        deadline = LEVEL_DEADLINES[priority.level]
        if deadline is not None:
            # A rising priority shortens the deadline; a falling one never extends it.
            new_due = now + deadline
            task.due_at = min(task.due_at, new_due) if task.due_at else new_due

    def _needs_notice(self, previous: TaskPriority | None, current: TaskPriority) -> bool:
        """Notify on a new urgent task or when a task becomes more urgent than before."""
        if current not in self.notified_levels:
            return False
        return previous is None or LEVEL_ORDER.index(current) > LEVEL_ORDER.index(previous)

    def _notify(self, plot: Plot, task: InspectionTask) -> int:
        self.db.flush()
        recipients = set(self.members.user_ids_with_roles(plot.farm_id, NOTIFIED_ROLES))
        if task.assignee_id is not None:
            recipients.add(task.assignee_id)
        for user_id in recipients:
            self.notifications.add(
                Notification(
                    user_id=user_id,
                    farm_id=plot.farm_id,
                    task_id=task.id,
                    message_code=f"notify_task_{task.priority_level.value}",
                    params={"task": f"T-{task.id}", "plot": plot.code},
                )
            )
        return len(recipients)

    def _rule(self, rule_id: uuid.UUID | None) -> Rule:
        # Rules are loaded once per run by the identity map of the session.
        return self.rules.get(rule_id)


def _severity_by_rule(task: InspectionTask) -> dict[str, float]:
    """Highest severity of every rule at the moment the task was prioritized last."""
    severities: dict[str, float] = {}
    for item in (task.priority_breakdown or {}).get("events", []):
        code = item["rule_code"]
        severities[code] = max(severities.get(code, 0.0), item["severity"])
    return severities
