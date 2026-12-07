"""Repositories of concrete entities."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import aliased

from app.models import (
    AuditLog,
    ConditionEvent,
    Farm,
    FarmMember,
    Inspection,
    InspectionRoute,
    InspectionTask,
    Measurement,
    Notification,
    Photo,
    Plot,
    RefreshToken,
    Rule,
    SensorNode,
    Summary,
    SystemSetting,
    TaskStatusHistory,
    User,
    task_events,
)
from app.models.enums import EventStatus, FarmRole, TaskSource, TaskStatus
from app.repositories.base import BaseRepository

# A task in one of these statuses still waits for (or is under) inspection.
OPEN_TASK_STATUSES = (TaskStatus.NEW, TaskStatus.PLANNED, TaskStatus.IN_PROGRESS)
# Events of a draft are already proposed for inspection, so they wait for its review.
PENDING_TASK_STATUSES = (TaskStatus.DRAFT, *OPEN_TASK_STATUSES)


class AuditRepository(BaseRepository[AuditLog]):
    model = AuditLog

    def forget_addresses(self, user_id: Any) -> None:
        """An IP address is personal data; the entries themselves stay for accountability."""
        self.db.execute(update(AuditLog).where(AuditLog.user_id == user_id).values(ip_address=None))


class UserRepository(BaseRepository[User]):
    model = User

    def get_by_email(self, email: str) -> User | None:
        """Find a user by e-mail, case-insensitively."""
        return self.db.scalar(select(User).where(func.lower(User.email) == email.lower()))


class RefreshTokenRepository(BaseRepository[RefreshToken]):
    model = RefreshToken

    def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        return self.db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))

    def revoke_all_for_user(self, user_id: Any, when: datetime) -> None:
        """Revoke every active refresh token of a user (logout from all devices)."""
        self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=when)
        )

    def delete_for_user(self, user_id: Any) -> None:
        self.db.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id))


class FarmRepository(BaseRepository[Farm]):
    model = Farm

    def list_for_user(self, user_id: Any) -> list[tuple[Farm, str]]:
        """Farms where the user is a member, together with the user's role."""
        query = (
            select(Farm, FarmMember.role)
            .join(FarmMember, FarmMember.farm_id == Farm.id)
            .where(FarmMember.user_id == user_id)
            .order_by(Farm.name)
        )
        return [(farm, role) for farm, role in self.db.execute(query)]


class MemberRepository(BaseRepository[FarmMember]):
    model = FarmMember

    def user_ids_with_roles(self, farm_id: Any, roles: Sequence[FarmRole]) -> list[Any]:
        query = select(FarmMember.user_id).where(
            FarmMember.farm_id == farm_id, FarmMember.role.in_(roles)
        )
        return list(self.db.scalars(query))

    def get_member(self, farm_id: Any, user_id: Any) -> FarmMember | None:
        return self.db.get(FarmMember, (farm_id, user_id))

    def list_with_users(self, farm_id: Any) -> list[tuple[FarmMember, User]]:
        query = (
            select(FarmMember, User)
            .join(User, User.id == FarmMember.user_id)
            .where(FarmMember.farm_id == farm_id)
            .order_by(User.full_name)
        )
        return [(member, user) for member, user in self.db.execute(query)]

    def farms_with_only_owner(self, user_id: Any) -> list[str]:
        """Names of farms where the user is the single owner (they would lose their owner)."""
        other = aliased(FarmMember)
        other_owner = (
            select(other.user_id)
            .where(
                other.farm_id == FarmMember.farm_id,
                other.role == FarmRole.OWNER,
                other.user_id != user_id,
            )
            .exists()
        )
        query = (
            select(Farm.name)
            .join(FarmMember, FarmMember.farm_id == Farm.id)
            .where(FarmMember.user_id == user_id, FarmMember.role == FarmRole.OWNER, ~other_owner)
            .order_by(Farm.name)
        )
        return list(self.db.scalars(query))

    def delete_for_user(self, user_id: Any) -> None:
        self.db.execute(delete(FarmMember).where(FarmMember.user_id == user_id))


class PlotRepository(BaseRepository[Plot]):
    model = Plot


class NodeRepository(BaseRepository[SensorNode]):
    model = SensorNode

    def with_farm_names(self) -> list[tuple[SensorNode, str]]:
        """All nodes of the system, oldest keys first and revoked keys before them."""
        query = (
            select(SensorNode, Farm.name)
            .join(Farm, Farm.id == SensorNode.farm_id)
            .order_by(SensorNode.key_issued_at.asc().nulls_first(), SensorNode.serial_number)
        )
        return [(node, farm_name) for node, farm_name in self.db.execute(query)]

    def get_by_serial(self, serial_number: str) -> SensorNode | None:
        return self.db.scalar(select(SensorNode).where(SensorNode.serial_number == serial_number))


class MeasurementRepository(BaseRepository[Measurement]):
    model = Measurement

    def for_farm(
        self, farm_id: Any, start: datetime, end: datetime
    ) -> list[tuple[Measurement, str, str | None]]:
        """Readings of all nodes of a farm with the node serial and the plot code."""
        query = (
            select(Measurement, SensorNode.serial_number, Plot.code)
            .join(SensorNode, SensorNode.id == Measurement.node_id)
            .outerjoin(Plot, Plot.id == SensorNode.plot_id)
            .where(
                SensorNode.farm_id == farm_id,
                Measurement.measured_at >= start,
                Measurement.measured_at < end,
            )
            .order_by(Measurement.measured_at, SensorNode.serial_number)
        )
        return [(row, serial, plot) for row, serial, plot in self.db.execute(query)]

    def insert_ignoring_duplicates(self, rows: Sequence[dict[str, Any]]) -> list[int]:
        """Bulk insert readings; rows whose (node_id, seq_no) already exist are skipped.

        Uses PostgreSQL ``INSERT ... ON CONFLICT DO NOTHING RETURNING`` so the
        de-duplication is atomic even when a node re-sends the same batch.
        Returns the sequence numbers that were actually inserted.
        """
        if not rows:
            return []
        statement = (
            pg_insert(Measurement)
            .values(list(rows))
            .on_conflict_do_nothing(index_elements=[Measurement.node_id, Measurement.seq_no])
            .returning(Measurement.seq_no)
        )
        return list(self.db.scalars(statement))

    def latest_by_node(self, node_ids: Sequence[Any]) -> dict[Any, Measurement]:
        """Return the newest reading of every given node with a single query."""
        rank = func.row_number().over(
            partition_by=Measurement.node_id,
            order_by=(Measurement.measured_at.desc(), Measurement.seq_no.desc()),
        )
        ranked = (
            select(Measurement.id, rank.label("rank"))
            .where(Measurement.node_id.in_(node_ids))
            .subquery()
        )
        query = (
            select(Measurement)
            .join(ranked, ranked.c.id == Measurement.id)
            .where(ranked.c.rank == 1)
        )
        return {row.node_id: row for row in self.db.scalars(query)}

    def query_for_node(
        self, node_id: Any, time_from: datetime | None, time_to: datetime | None
    ) -> Select:
        conditions = [Measurement.node_id == node_id]
        if time_from is not None:
            conditions.append(Measurement.measured_at >= time_from)
        if time_to is not None:
            conditions.append(Measurement.measured_at < time_to)
        return select(Measurement).where(and_(*conditions)).order_by(Measurement.measured_at.desc())


class RuleRepository(BaseRepository[Rule]):
    model = Rule

    def find(self, farm_id: Any, code: str, plot_id: Any | None) -> Rule | None:
        """The farm-wide rule (``plot_id`` None) or the plot override with this code."""
        plot_condition = Rule.plot_id.is_(None) if plot_id is None else Rule.plot_id == plot_id
        query = select(Rule).where(Rule.farm_id == farm_id, Rule.code == code, plot_condition)
        return self.db.scalars(query.order_by(Rule.created_at)).first()

    def enabled_for_plot(self, farm_id: Any, plot_id: Any) -> list[Rule]:
        """Enabled farm-wide rules and rules of the given plot."""
        return self.list(
            Rule.farm_id == farm_id,
            Rule.is_enabled.is_(True),
            or_(Rule.plot_id.is_(None), Rule.plot_id == plot_id),
            order_by=[Rule.code],
        )


class EventRepository(BaseRepository[ConditionEvent]):
    model = ConditionEvent

    def active_for_farm(self, farm_id: Any) -> list[ConditionEvent]:
        return self.list(
            ConditionEvent.farm_id == farm_id,
            ConditionEvent.status == EventStatus.ACTIVE,
            order_by=[ConditionEvent.plot_id, ConditionEvent.started_at],
        )

    def overlapping(
        self, farm_id: Any, plot_id: Any | None, start: datetime, end: datetime
    ) -> list[ConditionEvent]:
        """Events of a farm (or one plot) that lasted at least partly within [start, end)."""
        conditions = [
            ConditionEvent.farm_id == farm_id,
            ConditionEvent.started_at < end,
            or_(ConditionEvent.ended_at.is_(None), ConditionEvent.ended_at >= start),
        ]
        if plot_id is not None:
            conditions.append(ConditionEvent.plot_id == plot_id)
        return self.list(*conditions, order_by=[ConditionEvent.plot_id, ConditionEvent.id])

    def not_ended_before(self, plot_id: Any, rule_id: Any, since: datetime) -> list[ConditionEvent]:
        """Events of a rule on a plot that are still active or ended after ``since``."""
        return self.list(
            ConditionEvent.plot_id == plot_id,
            ConditionEvent.rule_id == rule_id,
            or_(ConditionEvent.ended_at.is_(None), ConditionEvent.ended_at >= since),
            order_by=[ConditionEvent.started_at],
        )


class TaskRepository(BaseRepository[InspectionTask]):
    model = InspectionTask

    def unassign_open(self, user_id: Any) -> None:
        """Open tasks of a person who left go back to the pool to be assigned again."""
        self.db.execute(
            update(InspectionTask)
            .where(
                InspectionTask.assignee_id == user_id,
                InspectionTask.status.in_(OPEN_TASK_STATUSES),
            )
            .values(assignee_id=None)
        )

    def list_by_urgency(
        self, *conditions: ColumnElement[bool], limit: int, offset: int
    ) -> list[InspectionTask]:
        """Highest priority first; equal priorities by the oldest linked event (BL-5)."""
        oldest_event = (
            select(func.min(ConditionEvent.started_at))
            .join(task_events, task_events.c.event_id == ConditionEvent.id)
            .where(task_events.c.task_id == InspectionTask.id)
            .scalar_subquery()
        )
        order = [
            InspectionTask.priority_score.desc(),
            oldest_event.asc().nulls_last(),
            InspectionTask.created_at.asc(),
        ]
        return self.list(*conditions, order_by=order, limit=limit, offset=offset)

    def open_rule_task(self, plot_id: Any) -> InspectionTask | None:
        """The automatic task of a plot that is not finished yet (at most one exists)."""
        return self.db.scalar(
            select(InspectionTask)
            .where(
                InspectionTask.plot_id == plot_id,
                InspectionTask.source == TaskSource.RULE,
                InspectionTask.status.in_(OPEN_TASK_STATUSES),
            )
            .order_by(InspectionTask.created_at.desc())
            .limit(1)
        )

    def last_closed(self, plot_id: Any) -> InspectionTask | None:
        """The most recently closed task of a plot: the last time someone checked it."""
        return self.db.scalar(
            select(InspectionTask)
            .where(
                InspectionTask.plot_id == plot_id,
                InspectionTask.status == TaskStatus.CLOSED,
                InspectionTask.closed_at.is_not(None),
            )
            .order_by(InspectionTask.closed_at.desc())
            .limit(1)
        )

    def event_ids_in_pending_tasks(self, farm_id: Any) -> set[int]:
        """Events already linked to a draft or to a task that is not finished."""
        query = (
            select(task_events.c.event_id)
            .join(InspectionTask, InspectionTask.id == task_events.c.task_id)
            .where(
                InspectionTask.farm_id == farm_id,
                InspectionTask.status.in_(PENDING_TASK_STATUSES),
            )
        )
        return set(self.db.scalars(query))


class NotificationRepository(BaseRepository[Notification]):
    model = Notification

    def delete_for_user(self, user_id: Any) -> None:
        self.db.execute(delete(Notification).where(Notification.user_id == user_id))


class SummaryRepository(BaseRepository[Summary]):
    model = Summary


class TaskHistoryRepository(BaseRepository[TaskStatusHistory]):
    model = TaskStatusHistory


class InspectionRepository(BaseRepository[Inspection]):
    model = Inspection

    def get_by_client_uuid(self, client_uuid: Any) -> Inspection | None:
        return self.db.scalar(select(Inspection).where(Inspection.client_uuid == client_uuid))


class PhotoRepository(BaseRepository[Photo]):
    model = Photo

    def all_storage_keys(self) -> list[str]:
        return list(self.db.scalars(select(Photo.storage_key).order_by(Photo.storage_key)))


class RouteRepository(BaseRepository[InspectionRoute]):
    model = InspectionRoute


class SystemSettingRepository(BaseRepository[SystemSetting]):
    model = SystemSetting
