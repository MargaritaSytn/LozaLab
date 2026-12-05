"""Use cases for farms, farm members and plots."""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import Farm, FarmMember, Plot, Rule, User
from app.models.enums import AuditAction, FarmRole
from app.repositories.entities import (
    FarmRepository,
    MemberRepository,
    PlotRepository,
    RuleRepository,
    UserRepository,
)
from app.schemas.farms import FarmCreate, FarmUpdate, MemberAdd, MemberRead, PlotCreate, PlotUpdate
from app.services.access import AccessService
from app.services.audit_service import AuditService
from app.services.geo import ring_area_ha, ring_centroid
from app.services.settings_service import SettingsService

# ICU collations give correct alphabetical order for Ukrainian (і, ї, є, ґ) and English.
COLLATIONS = {"uk": "uk-UA-x-icu", "en": "en-US-x-icu"}


class FarmService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.farms = FarmRepository(db)
        self.members = MemberRepository(db)
        self.users = UserRepository(db)
        self.rules = RuleRepository(db)
        self.access = AccessService(db)
        self.audit = AuditService(db)

    # ── Farms ────────────────────────────────────────────────────────────────
    def create_farm(self, user: User, data: FarmCreate) -> Farm:
        """Create a farm, make the creator its owner and copy the rule templates."""
        farm = self.farms.add(Farm(**data.model_dump()))
        self.members.add(FarmMember(farm_id=farm.id, user_id=user.id, role=FarmRole.OWNER))
        for template in SettingsService(self.db).current().rule_templates:
            self.rules.add(Rule(farm_id=farm.id, **template.model_dump()))
        self.db.commit()
        return farm

    def list_farms(self, user: User) -> list[tuple[Farm, FarmRole]]:
        return self.farms.list_for_user(user.id)

    def get_farm(self, user: User, farm_id: uuid.UUID) -> tuple[Farm, FarmRole]:
        role = self.access.require(user, farm_id, FarmRole.VIEWER)
        return self.farms.get(farm_id), role

    def update_farm(
        self, user: User, farm_id: uuid.UUID, data: FarmUpdate
    ) -> tuple[Farm, FarmRole]:
        role = self.access.require(user, farm_id, FarmRole.OWNER)
        farm = self.farms.update(self.farms.get(farm_id), data.model_dump(exclude_unset=True))
        self.db.commit()
        return farm, role

    def delete_farm(self, user: User, farm_id: uuid.UUID) -> None:
        self.access.require(user, farm_id, FarmRole.OWNER)
        self.farms.delete(self.farms.get(farm_id))
        self.db.commit()

    # ── Members ──────────────────────────────────────────────────────────────
    def list_members(self, user: User, farm_id: uuid.UUID) -> list[MemberRead]:
        self.access.require(user, farm_id, FarmRole.VIEWER)
        return [
            MemberRead(
                user_id=u.id,
                email=u.email,
                full_name=u.full_name,
                role=m.role,
                joined_at=m.joined_at,
            )
            for m, u in self.members.list_with_users(farm_id)
        ]

    def add_member(self, user: User, farm_id: uuid.UUID, data: MemberAdd) -> MemberRead:
        """Add an existing user to the farm by e-mail."""
        self.access.require(user, farm_id, FarmRole.OWNER)
        invitee = self.users.get_by_email(data.email)
        if invitee is None:
            raise NotFoundError("user")
        if self.members.get_member(farm_id, invitee.id) is not None:
            raise ConflictError("already_member")
        member = self.members.add(FarmMember(farm_id=farm_id, user_id=invitee.id, role=data.role))
        self.audit.record(
            AuditAction.MEMBER_ADDED,
            user.id,
            "farm",
            farm_id,
            member=str(invitee.id),
            role=data.role,
        )
        self.db.commit()
        return MemberRead(
            user_id=invitee.id,
            email=invitee.email,
            full_name=invitee.full_name,
            role=member.role,
            joined_at=member.joined_at,
        )

    def change_member_role(
        self, user: User, farm_id: uuid.UUID, member_id: uuid.UUID, role: FarmRole
    ) -> None:
        self.access.require(user, farm_id, FarmRole.OWNER)
        member = self._get_member(farm_id, member_id)
        if member.role == FarmRole.OWNER and role != FarmRole.OWNER:
            self._ensure_not_last_owner(farm_id)
        self.audit.record(
            AuditAction.MEMBER_ROLE_CHANGED,
            user.id,
            "farm",
            farm_id,
            member=str(member_id),
            old_role=member.role,
            new_role=role,
        )
        member.role = role
        self.db.commit()

    def remove_member(self, user: User, farm_id: uuid.UUID, member_id: uuid.UUID) -> None:
        self.access.require(user, farm_id, FarmRole.OWNER)
        member = self._get_member(farm_id, member_id)
        if member.role == FarmRole.OWNER:
            self._ensure_not_last_owner(farm_id)
        self.members.delete(member)
        self.audit.record(
            AuditAction.MEMBER_REMOVED, user.id, "farm", farm_id, member=str(member_id)
        )
        self.db.commit()

    def _get_member(self, farm_id: uuid.UUID, member_id: uuid.UUID) -> FarmMember:
        member = self.members.get_member(farm_id, member_id)
        if member is None:
            raise NotFoundError("member")
        return member

    def _ensure_not_last_owner(self, farm_id: uuid.UUID) -> None:
        owners = self.members.count(
            FarmMember.farm_id == farm_id, FarmMember.role == FarmRole.OWNER
        )
        if owners <= 1:
            raise ConflictError("last_owner")


class PlotService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.plots = PlotRepository(db)
        self.access = AccessService(db)

    def list_plots(
        self, user: User, farm_id: uuid.UUID, locale: str, limit: int, offset: int
    ) -> tuple[list[Plot], int]:
        """Plots of a farm sorted alphabetically according to the user's language."""
        self.access.require(user, farm_id, FarmRole.VIEWER)
        condition = Plot.farm_id == farm_id
        order = Plot.name.collate(COLLATIONS.get(locale, COLLATIONS["en"]))
        items = self.plots.list(condition, order_by=[order], limit=limit, offset=offset)
        return items, self.plots.count(condition)

    def get_plot(self, user: User, plot_id: uuid.UUID) -> Plot:
        plot = self._load(plot_id)
        self.access.require(user, plot.farm_id, FarmRole.VIEWER)
        return plot

    def create_plot(self, user: User, farm_id: uuid.UUID, data: PlotCreate) -> Plot:
        self.access.require(user, farm_id, FarmRole.AGRONOMIST)
        values = data.model_dump()
        values.update(self._geometry_fields(values.get("contour"), data.area_ha))
        plot = self.plots.add(Plot(farm_id=farm_id, **values))
        self.db.commit()
        return plot

    def update_plot(self, user: User, plot_id: uuid.UUID, data: PlotUpdate) -> Plot:
        plot = self._load(plot_id)
        self.access.require(user, plot.farm_id, FarmRole.AGRONOMIST)
        changes = data.model_dump(exclude_unset=True)
        if "contour" in changes:
            changes.update(
                self._geometry_fields(changes["contour"], changes.get("area_ha", plot.area_ha))
            )
        self.plots.update(plot, changes)
        self.db.commit()
        return plot

    def delete_plot(self, user: User, plot_id: uuid.UUID) -> None:
        plot = self._load(plot_id)
        self.access.require(user, plot.farm_id, FarmRole.AGRONOMIST)
        self.plots.delete(plot)
        self.db.commit()

    def _load(self, plot_id: uuid.UUID) -> Plot:
        plot = self.plots.get(plot_id)
        if plot is None:
            raise NotFoundError("plot")
        return plot

    @staticmethod
    def _geometry_fields(contour: dict[str, Any] | None, area_ha: Decimal | None) -> dict[str, Any]:
        """Derive centroid (and area, when not given) from the outer ring of the contour."""
        if not contour:
            return {"centroid_lat": None, "centroid_lon": None}
        outer_ring = contour["coordinates"][0]
        lat, lon = ring_centroid(outer_ring)
        fields: dict[str, Any] = {
            "centroid_lat": Decimal(f"{lat:.6f}"),
            "centroid_lon": Decimal(f"{lon:.6f}"),
        }
        if area_ha is None:
            fields["area_ha"] = Decimal(f"{ring_area_ha(outer_ring):.2f}")
        return fields
