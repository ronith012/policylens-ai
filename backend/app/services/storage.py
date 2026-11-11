"""Object storage abstraction (docs/TRD.md §2: "never store originals in Postgres").

`LocalFilesystemStorage` is the dev stand-in for the S3-compatible bucket
the TRD specifies. Swap in an S3 implementation behind the same
`StorageClient` protocol when `settings.object_storage_bucket` is set —
no caller-side code should need to change.
"""

import uuid
from pathlib import Path
from typing import BinaryIO, Protocol

from app.core.config import settings


class StorageClient(Protocol):
    def save(self, *, owner_id: uuid.UUID, filename: str, content: BinaryIO) -> str:
        """Persist a file and return its storage reference (a URL or path)."""
        ...


class LocalFilesystemStorage:
    def __init__(self, base_dir: str | None = None) -> None:
        self.base_dir = Path(base_dir or settings.local_storage_dir)

    def save(self, *, owner_id: uuid.UUID, filename: str, content: BinaryIO) -> str:
        owner_dir = self.base_dir / str(owner_id)
        owner_dir.mkdir(parents=True, exist_ok=True)
        safe_name = f"{uuid.uuid4()}_{Path(filename).name}"
        destination = owner_dir / safe_name
        with destination.open("wb") as f:
            f.write(content.read())
        return str(destination)


def get_storage_client() -> StorageClient:
    if settings.object_storage_bucket:
        raise NotImplementedError(
            "S3-compatible storage not yet implemented — "
            "set OBJECT_STORAGE_BUCKET only once that backend exists."
        )
    return LocalFilesystemStorage()
