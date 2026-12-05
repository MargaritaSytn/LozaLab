"""Role-based access control within farms."""

import uuid

from sqlalchemy.orm import Session

from app.core.errors import AppError, ForbiddenError, NotFoundError
from app.models import Plot, User
from app.models.enums import FarmRole
from app.repositories.entities import FarmRepository, MemberRepository, PlotRepository


class AccessService:
    """Checks that a user has at least a given role in a farm.

    System administrators are treated as owners of every farm. A user who is
    not a member gets 404 instead of 403, so the existence of other customers'
    farms is not disclosed.
    """

    def __init__(self, db: Session) -> None:
        self.members = MemberRepository(db)
        self.farms = FarmRepository(db)
        self.plots = PlotRepository(db)

    def role_in_farm(self, user: User, farm_id: uuid.UUID) -> FarmRole | None:
        if user.is_system_admin:
            return FarmRole.OWNER
        member = self.members.get_member(farm_id, user.id)
        return member.role if member else None

    def require(self, user: User, farm_id: uuid.UUID, min_role: FarmRole) -> FarmRole:
        """Return the user's role or raise if it is weaker than ``min_role``."""
        if self.farms.get(farm_id) is None:
            raise NotFoundError("farm")
        role = self.role_in_farm(user, farm_id)
        if role is None:
            raise NotFoundError("farm")
        if role.rank < min_role.rank:
            raise ForbiddenError()
        return role

    def require_plot(self, user: User, plot_id: uuid.UUID, min_role: FarmRole) -> Plot:
        """Load a plot the user may access with at least ``min_role``."""
        plot = self.plots.get(plot_id)
        if plot is None:
            raise NotFoundError("plot")
        self.require(user, plot.farm_id, min_role)
        return plot

    def require_assignee(self, farm_id: uuid.UUID, assignee_id: uuid.UUID | None) -> None:
        """A task or route may be assigned only to a farm member who can do inspections."""
        if assignee_id is None:
            return
        member = self.members.get_member(farm_id, assignee_id)
        if member is None or member.role.rank < FarmRole.INSPECTOR.rank:
            raise AppError("assignee_invalid", status_code=422)
