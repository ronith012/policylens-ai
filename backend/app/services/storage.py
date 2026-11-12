"""Object storage abstraction (docs/TRD.md §2: "never store originals in Postgres").

`LocalFilesystemStorage` is the dev stand-in for the S3-compatible bucket
the TRD specifies — fine locally, but never safe to deploy on a host with
an ephemeral filesystem (e.g. Render's free web services, which wipe local
files on every restart or idle spin-down). `R2Storage` is the real
implementation, against Cloudflare R2 (S3-compatible, generous free tier,
no egress fees) — set `OBJECT_STORAGE_BUCKET` plus the R2 credentials below
to use it. No caller-side code needs to change either way; both back the
same `StorageClient` protocol, including reading a file back out for the
ingestion pipeline (`app/workers/ingestion.py`), not just saving it.
"""

import uuid
from pathlib import Path
from typing import BinaryIO, Protocol

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings


class StorageClient(Protocol):
    def save(self, *, owner_id: uuid.UUID, filename: str, content: BinaryIO) -> str:
        """Persist a file and return its storage reference (a path or object key)."""
        ...

    def read(self, reference: str) -> bytes:
        """Read back the bytes for a reference previously returned by `save`."""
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

    def read(self, reference: str) -> bytes:
        return Path(reference).read_bytes()


class StorageReadError(Exception):
    pass


class R2Storage:
    """S3-compatible storage against Cloudflare R2. `reference` is the
    object key (not a full URL) — the bucket is already fixed by config,
    and R2 buckets aren't meant to be addressed by a public URL by default.
    """

    def __init__(self, bucket: str, endpoint_url: str, access_key_id: str, secret_access_key: str) -> None:
        self.bucket = bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name="auto",
        )

    def save(self, *, owner_id: uuid.UUID, filename: str, content: BinaryIO) -> str:
        key = f"{owner_id}/{uuid.uuid4()}_{Path(filename).name}"
        try:
            self._client.put_object(Bucket=self.bucket, Key=key, Body=content.read())
        except (BotoCoreError, ClientError) as exc:
            raise StorageReadError(f"R2 upload failed: {exc}") from exc
        return key

    def read(self, reference: str) -> bytes:
        try:
            response = self._client.get_object(Bucket=self.bucket, Key=reference)
            return response["Body"].read()
        except (BotoCoreError, ClientError) as exc:
            raise StorageReadError(f"R2 read failed for {reference!r}: {exc}") from exc


def get_storage_client() -> StorageClient:
    if settings.object_storage_bucket:
        if not settings.object_storage_endpoint_url or not settings.object_storage_access_key_id or not settings.object_storage_secret_access_key:
            raise RuntimeError(
                "OBJECT_STORAGE_BUCKET is set but OBJECT_STORAGE_ENDPOINT_URL/"
                "OBJECT_STORAGE_ACCESS_KEY_ID/OBJECT_STORAGE_SECRET_ACCESS_KEY are not"
            )
        return R2Storage(
            bucket=settings.object_storage_bucket,
            endpoint_url=settings.object_storage_endpoint_url,
            access_key_id=settings.object_storage_access_key_id,
            secret_access_key=settings.object_storage_secret_access_key,
        )
    return LocalFilesystemStorage()
