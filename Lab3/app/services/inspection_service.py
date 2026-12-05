"""Use cases for the inspection journal and vine photos."""

import hashlib
import logging
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.models import Inspection, Photo, User
from app.models.enums import FarmRole
from app.repositories.entities import (
    InspectionRepository,
    NodeRepository,
    PhotoRepository,
    PlotRepository,
    TaskRepository,
)
from app.schemas.work import InspectionCreate, InspectionUpdate
from app.services.access import AccessService
from app.services.storage import FileStorage, sniff_image_type

logger = logging.getLogger(__name__)


class InspectionService:
    def __init__(self, db: Session, storage: FileStorage) -> None:
        self.db = db
        self.storage = storage
        self.inspections = InspectionRepository(db)
        self.photos = PhotoRepository(db)
        self.plots = PlotRepository(db)
        self.nodes = NodeRepository(db)
        self.tasks = TaskRepository(db)
        self.access = AccessService(db)

    def list_inspections(
        self, user: User, farm_id: uuid.UUID, plot_id: uuid.UUID | None, limit: int, offset: int
    ) -> tuple[list[Inspection], int]:
        self.access.require(user, farm_id, FarmRole.VIEWER)
        conditions = [Inspection.farm_id == farm_id]
        if plot_id is not None:
            conditions.append(Inspection.plot_id == plot_id)
        items = self.inspections.list(
            *conditions, order_by=[Inspection.observed_at.desc()], limit=limit, offset=offset
        )
        return items, self.inspections.count(*conditions)

    def get_inspection(self, user: User, inspection_id: int) -> Inspection:
        inspection = self._load(inspection_id)
        self.access.require(user, inspection.farm_id, FarmRole.VIEWER)
        return inspection

    def create_inspection(
        self, user: User, farm_id: uuid.UUID, data: InspectionCreate
    ) -> tuple[Inspection, bool]:
        """Save an observation. Returns ``(inspection, created)``.

        If a record with the same ``client_uuid`` already exists (the phone
        re-sent it after a lost response), the existing record is returned.
        """
        self.access.require(user, farm_id, FarmRole.INSPECTOR)
        existing = self.inspections.get_by_client_uuid(data.client_uuid)
        if existing is not None:
            self.access.require(user, existing.farm_id, FarmRole.INSPECTOR)
            return existing, False
        self._check_links(farm_id, data.plot_id, data.node_id, data.task_id)
        inspection = self.inspections.add(
            Inspection(farm_id=farm_id, author_id=user.id, **data.model_dump())
        )
        self.db.commit()
        return inspection, True

    def update_inspection(
        self, user: User, inspection_id: int, data: InspectionUpdate
    ) -> Inspection:
        inspection = self._load(inspection_id)
        self.access.require(user, inspection.farm_id, FarmRole.INSPECTOR)
        changes = data.model_dump(exclude_unset=True)
        if changes.get("task_id") is not None:
            self._check_links(inspection.farm_id, inspection.plot_id, None, changes["task_id"])
        self.inspections.update(inspection, changes)
        self.db.commit()
        return inspection

    def delete_inspection(self, user: User, inspection_id: int) -> None:
        inspection = self._load(inspection_id)
        self.access.require(user, inspection.farm_id, FarmRole.AGRONOMIST)
        keys = [photo.storage_key for photo in inspection.photos]
        self.inspections.delete(inspection)
        self.db.commit()
        for key in keys:  # files are removed only after the database change is committed
            self._delete_file_quietly(key)

    # ── Photos ───────────────────────────────────────────────────────────────
    def add_photo(
        self,
        user: User,
        inspection_id: int,
        content: bytes,
        original_name: str | None,
        taken_at: datetime | None,
    ) -> Photo:
        """Validate and store a photo, then register it in the database."""
        settings = get_settings()
        inspection = self._load(inspection_id)
        self.access.require(user, inspection.farm_id, FarmRole.INSPECTOR)
        if len(content) > settings.max_photo_size_mb * 1024 * 1024:
            raise AppError("photo_size", status_code=413, max=settings.max_photo_size_mb)
        content_type = sniff_image_type(content)
        if content_type is None or content_type not in settings.allowed_photo_types:
            raise AppError("photo_type", status_code=415, type=content_type or "unknown")

        key = self.storage.save(content, content_type)
        try:
            photo = self.photos.add(
                Photo(
                    inspection_id=inspection.id,
                    storage_key=key,
                    original_name=(original_name or "")[:255] or None,
                    content_type=content_type,
                    size_bytes=len(content),
                    sha256=hashlib.sha256(content).hexdigest(),
                    taken_at=taken_at,
                )
            )
            self.db.commit()
        except Exception:
            self._delete_file_quietly(key)  # keep storage consistent with the database
            raise
        return photo

    def get_photo_file(self, user: User, photo_id: uuid.UUID) -> tuple[Photo, Path]:
        photo = self._load_photo(photo_id)
        self.access.require(user, photo.inspection.farm_id, FarmRole.VIEWER)
        return photo, self.storage.path_of(photo.storage_key)

    def delete_photo(self, user: User, photo_id: uuid.UUID) -> None:
        photo = self._load_photo(photo_id)
        self.access.require(user, photo.inspection.farm_id, FarmRole.INSPECTOR)
        key = photo.storage_key
        self.photos.delete(photo)
        self.db.commit()
        self._delete_file_quietly(key)

    # ── Helpers ──────────────────────────────────────────────────────────────
    def _check_links(
        self, farm_id: uuid.UUID, plot_id: uuid.UUID, node_id: uuid.UUID | None, task_id: int | None
    ) -> None:
        """Every referenced plot, node and task must belong to the same farm."""
        plot = self.plots.get(plot_id)
        if plot is None or plot.farm_id != farm_id:
            raise AppError("plot_other_farm", status_code=422)
        if node_id is not None:
            node = self.nodes.get(node_id)
            if node is None or node.farm_id != farm_id:
                raise AppError("node_other_farm", status_code=422)
        if task_id is not None:
            task = self.tasks.get(task_id)
            if task is None or task.farm_id != farm_id:
                raise AppError("task_other_farm", status_code=422)

    def _load(self, inspection_id: int) -> Inspection:
        inspection = self.inspections.get(inspection_id)
        if inspection is None:
            raise NotFoundError("inspection")
        return inspection

    def _load_photo(self, photo_id: uuid.UUID) -> Photo:
        photo = self.photos.get(photo_id)
        if photo is None:
            raise NotFoundError("photo")
        return photo

    def _delete_file_quietly(self, key: str) -> None:
        try:
            self.storage.delete(key)
        except OSError:
            logger.warning("Could not delete stored file %s", key)
