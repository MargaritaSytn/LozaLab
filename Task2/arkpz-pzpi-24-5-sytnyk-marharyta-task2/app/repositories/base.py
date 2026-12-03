"""Generic repository: the single place where ORM queries for one model are built."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.orm import Session

from app.db.base import Base


class BaseRepository[ModelT: Base]:
    """CRUD operations shared by all repositories."""

    model: type[ModelT]

    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, entity_id: Any) -> ModelT | None:
        """Return an entity by primary key or ``None``."""
        return self.db.get(self.model, entity_id)

    def list(
        self,
        *conditions: ColumnElement[bool],
        order_by: Sequence[Any] = (),
        limit: int | None = None,
        offset: int = 0,
    ) -> list[ModelT]:
        """Return entities matching all ``conditions`` with ordering and paging."""
        query: Select = select(self.model).where(*conditions).order_by(*order_by).offset(offset)
        if limit is not None:
            query = query.limit(limit)
        return list(self.db.scalars(query))

    def count(self, *conditions: ColumnElement[bool]) -> int:
        """Count entities matching all ``conditions``."""
        query = select(func.count()).select_from(self.model).where(*conditions)
        return int(self.db.scalar(query) or 0)

    def add(self, entity: ModelT) -> ModelT:
        """Stage a new entity and flush it so that generated keys are available."""
        self.db.add(entity)
        self.db.flush()
        return entity

    def update(self, entity: ModelT, changes: dict[str, Any]) -> ModelT:
        """Apply a dict of attribute changes (only keys present in the request)."""
        for field, value in changes.items():
            setattr(entity, field, value)
        self.db.flush()
        self.db.refresh(
            entity
        )  # return values exactly as stored (rounding, server-side updated_at)
        return entity

    def delete(self, entity: ModelT) -> None:
        """Delete an entity; cascades are handled by the database."""
        self.db.delete(entity)
        self.db.flush()
