"""Application-level backups of the database and photos (IR-16).

A backup is one zip archive::

    manifest.json           format, time, schema revision, rows per table, photos
    tables/<table>.jsonl    one JSON object per row
    media/<storage key>     photo files referenced by the ``photos`` table

The application makes it itself instead of calling ``pg_dump``, so the server
needs no database client tools and an administrator can restore through the API.
"""

import io
import itertools
import json
import logging
import re
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import Table
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, NotFoundError
from app.core.security import utc_now
from app.db.base import Base
from app.models import User
from app.models.enums import AuditAction
from app.repositories.backup import TableDumpRepository
from app.repositories.entities import PhotoRepository, UserRepository
from app.services.audit_service import AuditService
from app.services.settings_service import SettingsService
from app.services.storage import FileStorage

logger = logging.getLogger(__name__)

FORMAT_VERSION = 1
BACKUP_PREFIX = "vcms-backup-"
TIME_FORMAT = "%Y%m%dT%H%M%S%f"
# Microseconds in the name keep two backups made within one second apart.
NAME_PATTERN = re.compile(rf"^{BACKUP_PREFIX}(\d{{8}}T\d{{12}})Z\.zip$")
MANIFEST = "manifest.json"
TABLES_DIR = "tables/"
MEDIA_DIR = "media/"
ROWS_PER_INSERT = 1000
DAILY = timedelta(days=1)
# Sessions are not data: after a restore everybody signs in again.
SKIPPED_TABLES = frozenset({"refresh_tokens"})


@dataclass(frozen=True)
class BackupInfo:
    name: str
    created_at: datetime
    size_bytes: int


@dataclass(frozen=True)
class RestoreReport:
    name: str
    tables: dict[str, int]
    photos: int
    safety_backup: str


def backup_name(created_at: datetime) -> str:
    return f"{BACKUP_PREFIX}{created_at.strftime(TIME_FORMAT)}Z.zip"


def created_at_of(name: str) -> datetime | None:
    """Time encoded in a backup name, or None for files that are not backups."""
    match = NAME_PATTERN.match(name)
    if match is None:
        return None
    return datetime.strptime(match.group(1), TIME_FORMAT).replace(tzinfo=UTC)


def backed_up_tables() -> list[Table]:
    """Tables in dependency order, so parents are restored before their children."""
    return [table for table in Base.metadata.sorted_tables if table.name not in SKIPPED_TABLES]


class BackupService:
    def __init__(self, db: Session, storage: FileStorage, root: str | None = None) -> None:
        self.db = db
        self.storage = storage
        self.root = Path(root or get_settings().backup_root).resolve()
        self.dump = TableDumpRepository(db)
        self.photos = PhotoRepository(db)
        self.users = UserRepository(db)
        self.audit = AuditService(db)

    # ── Creating ──

    def create(self, actor_id: uuid.UUID | None) -> BackupInfo:
        """Write a new archive; it gets its final name only when it is complete."""
        self._begin_snapshot()
        created_at = utc_now()
        self.root.mkdir(parents=True, exist_ok=True)
        target = self.root / backup_name(created_at)
        partial = target.with_suffix(".part")
        try:
            with zipfile.ZipFile(partial, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                rows = {
                    table.name: self._write_table(archive, table) for table in backed_up_tables()
                }
                photos = self._write_photos(archive)
                manifest = {
                    "format": FORMAT_VERSION,
                    "created_at": created_at.isoformat(),
                    "schema_revision": self.dump.schema_revision(),
                    "tables": rows,
                    "photos": photos,
                }
                archive.writestr(MANIFEST, json.dumps(manifest, indent=2))
        except (OSError, SQLAlchemyError):
            partial.unlink(missing_ok=True)
            raise
        partial.replace(target)
        self.audit.record(AuditAction.BACKUP_CREATED, actor_id, "backup", target.name)
        self.db.commit()
        return self._info(target)

    def _begin_snapshot(self) -> None:
        """Read all tables in one REPEATABLE READ transaction.

        The worker may write while a backup is made; this isolation level shows
        every table as of the same moment, so the archive is consistent.
        """
        self.db.commit()
        self.db.connection(execution_options={"isolation_level": "REPEATABLE READ"})

    def _write_table(self, archive: zipfile.ZipFile, table: Table) -> int:
        count = 0
        with archive.open(f"{TABLES_DIR}{table.name}.jsonl", "w", force_zip64=True) as stream:
            for row in self.dump.rows_as_json(table):
                stream.write(row.encode() + b"\n")
                count += 1
        return count

    def _write_photos(self, archive: zipfile.ZipFile) -> int:
        stored = 0
        for key in self.photos.all_storage_keys():
            path = self.storage.path_of(key)
            if not path.is_file():
                logger.warning("Photo file %s is missing and is not backed up", key)
                continue
            archive.write(path, f"{MEDIA_DIR}{key}")
            stored += 1
        return stored

    # ── Listing ──

    def list_backups(self) -> list[BackupInfo]:
        """Backups, newest first; unfinished and foreign files are ignored."""
        if not self.root.is_dir():
            return []
        found = [self._info(path) for path in self.root.iterdir() if created_at_of(path.name)]
        return sorted(found, key=lambda info: info.created_at, reverse=True)

    def path_of(self, name: str) -> Path:
        """The archive file; the strict name pattern also rules out paths outside the root."""
        if created_at_of(name) is None or not (self.root / name).is_file():
            raise NotFoundError("backup")
        return self.root / name

    @staticmethod
    def _info(path: Path) -> BackupInfo:
        created_at = created_at_of(path.name)
        assert created_at is not None  # only files matching the pattern get here
        return BackupInfo(name=path.name, created_at=created_at, size_bytes=path.stat().st_size)

    # ── Restoring ──

    def restore(self, admin: User, name: str) -> RestoreReport:
        """Replace all data with the archive; the current state is backed up first."""
        path = self.path_of(name)
        try:
            with zipfile.ZipFile(path) as archive:
                manifest = json.loads(archive.read(MANIFEST))
                self._check_compatible(manifest)
                safety = self.create(admin.id)
                self.dump.truncate(Base.metadata.sorted_tables)
                rows = {
                    table.name: self._restore_table(archive, table)
                    for table in backed_up_tables()
                    if table.name in manifest["tables"]
                }
                photos = self._restore_photos(archive)
        except (zipfile.BadZipFile, KeyError, ValueError) as error:
            self.db.rollback()
            raise ConflictError("backup_damaged") from error
        for table in backed_up_tables():
            for column in table.columns:
                if column.identity is not None:
                    self.dump.reset_identity(table, column.name)
        self.db.expire_all()
        # The administrator may not exist in the restored data; then the entry has no actor.
        actor_id = admin.id if self.users.count(User.id == admin.id) else None
        self.audit.record(
            AuditAction.BACKUP_RESTORED, actor_id, "backup", name, safety_backup=safety.name
        )
        self.db.commit()
        return RestoreReport(name=name, tables=rows, photos=photos, safety_backup=safety.name)

    def _check_compatible(self, manifest: dict[str, Any]) -> None:
        """Rows fit only the schema they were taken from: columns may differ between revisions."""
        revision = manifest.get("schema_revision")
        if manifest.get("format") != FORMAT_VERSION or revision != self.dump.schema_revision():
            raise ConflictError("backup_incompatible", revision=revision)

    def _restore_table(self, archive: zipfile.ZipFile, table: Table) -> int:
        count = 0
        with archive.open(f"{TABLES_DIR}{table.name}.jsonl") as raw:
            lines = (line.rstrip("\n") for line in io.TextIOWrapper(raw, encoding="utf-8"))
            for batch in itertools.batched(filter(None, lines), ROWS_PER_INSERT):
                self.dump.insert_json_rows(table, batch)
                count += len(batch)
        return count

    def _restore_photos(self, archive: zipfile.ZipFile) -> int:
        restored = 0
        for entry in archive.namelist():
            if not entry.startswith(MEDIA_DIR) or entry.endswith("/"):
                continue
            # path_of raises ValueError for a key that would leave the storage root.
            target = self.storage.path_of(entry.removeprefix(MEDIA_DIR))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(entry))
            restored += 1
        return restored

    # ── Retention ──

    def prune(self, now: datetime) -> list[str]:
        """Delete backups older than the retention period from the system settings."""
        keep = timedelta(days=SettingsService(self.db).current().backup_retention_days)
        expired = [info.name for info in self.list_backups() if now - info.created_at > keep]
        for name in expired:
            (self.root / name).unlink(missing_ok=True)
            logger.info("Backup %s expired and was deleted", name)
        return expired

    def back_up_if_due(self, now: datetime) -> BackupInfo | None:
        """IR-16: at least one backup a day, made by the worker; then expired ones go."""
        latest = next(iter(self.list_backups()), None)
        created = None
        if latest is None or now - latest.created_at >= DAILY:
            created = self.create(actor_id=None)
        self.prune(now)
        return created
