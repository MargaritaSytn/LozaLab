"""File storage for photos.

``LocalFileStorage`` keeps files on disk. It implements the same small
interface that the S3-compatible storage (MinIO) will implement in production,
so the rest of the code does not depend on where files live.
"""

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


class FileStorage(Protocol):
    def save(self, content: bytes, content_type: str) -> str: ...
    def path_of(self, key: str) -> Path: ...
    def delete(self, key: str) -> None: ...


class LocalFileStorage:
    """Stores files under ``root/photos/YYYY/MM/<uuid>.<ext>``."""

    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()

    def save(self, content: bytes, content_type: str) -> str:
        now = datetime.now(UTC)
        key = f"photos/{now:%Y/%m}/{uuid.uuid4()}{EXTENSIONS.get(content_type, '.bin')}"
        target = self.path_of(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return key

    def path_of(self, key: str) -> Path:
        """Resolve a key to a path, refusing keys that escape the storage root."""
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise ValueError("Storage key outside of the storage root")
        return path

    def delete(self, key: str) -> None:
        self.path_of(key).unlink(missing_ok=True)


def sniff_image_type(content: bytes) -> str | None:
    """Detect the real image type by magic bytes (the client's Content-Type is not trusted)."""
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None
