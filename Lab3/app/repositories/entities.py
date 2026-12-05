"""Repositories of concrete entities."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Select, and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models import (
    ConditionEvent,
    Farm,
    FarmMember,
    Inspection,
    InspectionRoute,
    InspectionTask,
    Measurement,
    Photo,
    Plot,
    RefreshToken,
    Rule,
    SensorNode,
    TaskStatusHistory,
    User,
)
from app.repositories.base import BaseRepository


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


class PlotRepository(BaseRepository[Plot]):
    model = Plot


class NodeRepository(BaseRepository[SensorNode]):
    model = SensorNode

    def get_by_serial(self, serial_number: str) -> SensorNode | None:
        return self.db.scalar(select(SensorNode).where(SensorNode.serial_number == serial_number))


class MeasurementRepository(BaseRepository[Measurement]):
    model = Measurement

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


class TaskHistoryRepository(BaseRepository[TaskStatusHistory]):
    model = TaskStatusHistory


class InspectionRepository(BaseRepository[Inspection]):
    model = Inspection

    def get_by_client_uuid(self, client_uuid: Any) -> Inspection | None:
        return self.db.scalar(select(Inspection).where(Inspection.client_uuid == client_uuid))


class PhotoRepository(BaseRepository[Photo]):
    model = Photo


class RouteRepository(BaseRepository[InspectionRoute]):
    model = InspectionRoute
