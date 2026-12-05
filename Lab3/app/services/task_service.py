"""Use cases for rules, condition events, inspection tasks and routes."""

import uuid

from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.core.security import utc_now
from app.models import (
    ConditionEvent,
    InspectionRoute,
    InspectionTask,
    RouteStop,
    Rule,
    TaskStatusHistory,
    User,
)
from app.models.enums import (
    EventStatus,
    FarmRole,
    RouteStatus,
    TaskPriority,
    TaskSource,
    TaskStatus,
)
from app.repositories.entities import (
    EventRepository,
    PlotRepository,
    RouteRepository,
    RuleRepository,
    TaskHistoryRepository,
    TaskRepository,
)
from app.schemas.work import (
    RouteCreate,
    RouteUpdate,
    RuleCreate,
    RuleUpdate,
    TaskCreate,
    TaskStatusChange,
    TaskUpdate,
)
from app.services.access import AccessService
from app.services.route_planner import Point, Stop, path_length, plan_route

# Allowed status transitions of an inspection task (finite state machine).
TASK_TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.DRAFT: frozenset({TaskStatus.NEW, TaskStatus.CANCELLED}),
    TaskStatus.NEW: frozenset({TaskStatus.PLANNED, TaskStatus.IN_PROGRESS, TaskStatus.CANCELLED}),
    TaskStatus.PLANNED: frozenset({TaskStatus.NEW, TaskStatus.IN_PROGRESS, TaskStatus.CANCELLED}),
    TaskStatus.IN_PROGRESS: frozenset(
        {TaskStatus.PLANNED, TaskStatus.CLOSED, TaskStatus.CANCELLED}
    ),
    TaskStatus.CLOSED: frozenset(),
    TaskStatus.CANCELLED: frozenset(),
}

DISTANCE_DIGITS = 2

# Field inspectors may start and close tasks; planning and cancelling need an agronomist.
INSPECTOR_TARGETS = frozenset({TaskStatus.IN_PROGRESS, TaskStatus.CLOSED})


class RuleService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.rules = RuleRepository(db)
        self.events = EventRepository(db)
        self.plots = PlotRepository(db)
        self.access = AccessService(db)

    def list_rules(self, user: User, farm_id: uuid.UUID) -> list[Rule]:
        self.access.require(user, farm_id, FarmRole.VIEWER)
        return self.rules.list(
            Rule.farm_id == farm_id, order_by=[Rule.code, Rule.plot_id.nulls_first()]
        )

    def create_rule(self, user: User, farm_id: uuid.UUID, data: RuleCreate) -> Rule:
        """Create a rule; with ``plot_id`` it overrides the farm-wide rule for one plot."""
        self.access.require(user, farm_id, FarmRole.AGRONOMIST)
        if data.plot_id is not None:
            plot = self.plots.get(data.plot_id)
            if plot is None or plot.farm_id != farm_id:
                raise AppError("plot_other_farm", status_code=422)
        rule = self.rules.add(Rule(farm_id=farm_id, **data.model_dump()))
        self.db.commit()
        return rule

    def update_rule(self, user: User, rule_id: uuid.UUID, data: RuleUpdate) -> Rule:
        rule = self._load(rule_id)
        self.access.require(user, rule.farm_id, FarmRole.AGRONOMIST)
        self.rules.update(rule, data.model_dump(exclude_unset=True))
        self.db.commit()
        return rule

    def delete_rule(self, user: User, rule_id: uuid.UUID) -> None:
        rule = self._load(rule_id)
        self.access.require(user, rule.farm_id, FarmRole.AGRONOMIST)
        self.rules.delete(rule)
        self.db.commit()

    def list_events(
        self,
        user: User,
        farm_id: uuid.UUID,
        status: EventStatus | None,
        plot_id: uuid.UUID | None,
        limit: int,
        offset: int,
    ) -> tuple[list[ConditionEvent], int]:
        self.access.require(user, farm_id, FarmRole.VIEWER)
        conditions = [ConditionEvent.farm_id == farm_id]
        if status is not None:
            conditions.append(ConditionEvent.status == status)
        if plot_id is not None:
            conditions.append(ConditionEvent.plot_id == plot_id)
        items = self.events.list(
            *conditions, order_by=[ConditionEvent.started_at.desc()], limit=limit, offset=offset
        )
        return items, self.events.count(*conditions)

    def _load(self, rule_id: uuid.UUID) -> Rule:
        rule = self.rules.get(rule_id)
        if rule is None:
            raise NotFoundError("rule")
        return rule


class TaskService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.tasks = TaskRepository(db)
        self.history = TaskHistoryRepository(db)
        self.plots = PlotRepository(db)
        self.access = AccessService(db)

    def list_tasks(
        self,
        user: User,
        farm_id: uuid.UUID,
        statuses: list[TaskStatus] | None,
        plot_id: uuid.UUID | None,
        limit: int,
        offset: int,
    ) -> tuple[list[InspectionTask], int]:
        """Tasks of a farm by urgency: priority, then the oldest event, then the oldest task."""
        self.access.require(user, farm_id, FarmRole.VIEWER)
        conditions = [InspectionTask.farm_id == farm_id]
        if statuses:
            conditions.append(InspectionTask.status.in_(statuses))
        if plot_id is not None:
            conditions.append(InspectionTask.plot_id == plot_id)
        items = self.tasks.list_by_urgency(*conditions, limit=limit, offset=offset)
        return items, self.tasks.count(*conditions)

    def get_task(self, user: User, task_id: int) -> InspectionTask:
        task = self._load(task_id)
        self.access.require(user, task.farm_id, FarmRole.VIEWER)
        return task

    def create_task(self, user: User, farm_id: uuid.UUID, data: TaskCreate) -> InspectionTask:
        """Create a manual task; automatic tasks come from TaskPlanningService."""
        self.access.require(user, farm_id, FarmRole.AGRONOMIST)
        plot = self.plots.get(data.plot_id)
        if plot is None or plot.farm_id != farm_id:
            raise AppError("plot_other_farm", status_code=422)
        self.access.require_assignee(farm_id, data.assignee_id)
        task = self.tasks.add(
            InspectionTask(
                farm_id=farm_id,
                source=TaskSource.MANUAL,
                status=TaskStatus.NEW,
                created_by=user.id,
                **data.model_dump(),
            )
        )
        self.history.add(
            TaskStatusHistory(
                task_id=task.id, from_status=None, to_status=TaskStatus.NEW, changed_by=user.id
            )
        )
        self.db.commit()
        return task

    def update_task(self, user: User, task_id: int, data: TaskUpdate) -> InspectionTask:
        task = self._load(task_id)
        self.access.require(user, task.farm_id, FarmRole.AGRONOMIST)
        changes = data.model_dump(exclude_unset=True)
        self.access.require_assignee(task.farm_id, changes.get("assignee_id"))
        self.tasks.update(task, changes)
        self.db.commit()
        return task

    def change_status(self, user: User, task_id: int, data: TaskStatusChange) -> InspectionTask:
        """Move a task through its life cycle and record the change in the history."""
        task = self._load(task_id)
        needed = FarmRole.INSPECTOR if data.to_status in INSPECTOR_TARGETS else FarmRole.AGRONOMIST
        self.access.require(user, task.farm_id, needed)
        if data.to_status not in TASK_TRANSITIONS[task.status]:
            raise AppError(
                "invalid_transition",
                status_code=409,
                src=task.status.value,
                dst=data.to_status.value,
            )
        if data.to_status == TaskStatus.CLOSED:
            if data.result is None:
                raise AppError("result_required", status_code=422)
            task.result = data.result
            task.result_comment = data.result_comment
            task.closed_at = utc_now()
            task.closed_by = user.id
        self.history.add(
            TaskStatusHistory(
                task_id=task.id,
                from_status=task.status,
                to_status=data.to_status,
                changed_by=user.id,
                comment=data.comment,
            )
        )
        task.status = data.to_status
        self.db.commit()
        return task

    def get_history(self, user: User, task_id: int) -> list[TaskStatusHistory]:
        task = self.get_task(user, task_id)
        return self.history.list(
            TaskStatusHistory.task_id == task.id, order_by=[TaskStatusHistory.id]
        )

    def delete_task(self, user: User, task_id: int) -> None:
        task = self._load(task_id)
        self.access.require(user, task.farm_id, FarmRole.AGRONOMIST)
        self.tasks.delete(task)
        self.db.commit()

    def _load(self, task_id: int) -> InspectionTask:
        task = self.tasks.get(task_id)
        if task is None:
            raise NotFoundError("task")
        return task


class RouteService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.routes = RouteRepository(db)
        self.tasks = TaskRepository(db)
        self.plots = PlotRepository(db)
        self.access = AccessService(db)

    def list_routes(
        self, user: User, farm_id: uuid.UUID, limit: int, offset: int
    ) -> tuple[list[InspectionRoute], int]:
        self.access.require(user, farm_id, FarmRole.VIEWER)
        condition = InspectionRoute.farm_id == farm_id
        items = self.routes.list(
            condition, order_by=[InspectionRoute.planned_date.desc()], limit=limit, offset=offset
        )
        return items, self.routes.count(condition)

    def get_route(self, user: User, route_id: uuid.UUID) -> InspectionRoute:
        route = self._load(route_id)
        self.access.require(user, route.farm_id, FarmRole.VIEWER)
        return route

    def create_route(self, user: User, farm_id: uuid.UUID, data: RouteCreate) -> InspectionRoute:
        self.access.require(user, farm_id, FarmRole.AGRONOMIST)
        self.access.require_assignee(farm_id, data.assignee_id)
        route = self.routes.add(
            InspectionRoute(
                farm_id=farm_id,
                name=data.name,
                planned_date=data.planned_date,
                assignee_id=data.assignee_id,
                created_by=user.id,
            )
        )
        self._set_stops(route, data.task_ids)
        self.db.commit()
        return route

    def update_route(self, user: User, route_id: uuid.UUID, data: RouteUpdate) -> InspectionRoute:
        route = self._load(route_id)
        self.access.require(user, route.farm_id, FarmRole.AGRONOMIST)
        changes = data.model_dump(exclude_unset=True)
        self.access.require_assignee(route.farm_id, changes.get("assignee_id"))
        task_ids = changes.pop("task_ids", None)
        self.routes.update(route, changes)
        if task_ids is not None:
            self._set_stops(route, task_ids)
        self.db.commit()
        return route

    def delete_route(self, user: User, route_id: uuid.UUID) -> None:
        route = self._load(route_id)
        self.access.require(user, route.farm_id, FarmRole.AGRONOMIST)
        self.routes.delete(route)
        self.db.commit()

    def optimize_route(
        self, user: User, route_id: uuid.UUID, start: Point | None
    ) -> tuple[InspectionRoute, float, list[int]]:
        """Reorder the stops of a planned round (BL-7).

        Returns the route, its length in kilometres and the tasks that could
        not be placed because their plot has no centre.
        """
        route = self._load(route_id)
        self.access.require(user, route.farm_id, FarmRole.AGRONOMIST)
        if route.status != RouteStatus.PLANNED:
            raise AppError("route_not_planned", status_code=409)
        tasks = sorted(
            (self.tasks.get(stop.task_id) for stop in route.stops),
            key=lambda task: task.priority_score,
            reverse=True,  # without a start point the most urgent plot comes first
        )
        located, unplaced = [], []
        for task in tasks:
            plot = self.plots.get(task.plot_id)
            if plot.centroid_lat is None or plot.centroid_lon is None:
                unplaced.append(task.id)
                continue
            point = (float(plot.centroid_lat), float(plot.centroid_lon))
            critical = task.priority_level == TaskPriority.CRITICAL
            located.append(Stop(task_id=task.id, point=point, critical=critical))
        ordered = plan_route(located, start)
        self._set_stops(route, [stop.task_id for stop in ordered] + unplaced)
        self.db.commit()
        points = ([start] if start else []) + [stop.point for stop in ordered]
        return route, round(path_length(points), DISTANCE_DIGITS), unplaced

    def _set_stops(self, route: InspectionRoute, task_ids: list[int]) -> None:
        """Replace the stops of a route keeping the given order; tasks must belong to the farm."""
        if len(set(task_ids)) != len(task_ids):
            raise AppError("duplicate_task_in_route", status_code=422)
        for task_id in task_ids:
            task = self.tasks.get(task_id)
            if task is None or task.farm_id != route.farm_id:
                raise AppError("task_other_farm", status_code=422)
        route.stops.clear()
        self.db.flush()
        route.stops.extend(
            RouteStop(task_id=task_id, stop_order=index)
            for index, task_id in enumerate(task_ids, 1)
        )
        self.db.flush()

    def _load(self, route_id: uuid.UUID) -> InspectionRoute:
        route = self.routes.get(route_id)
        if route is None:
            raise NotFoundError("route")
        return route
