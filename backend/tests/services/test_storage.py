from io import BytesIO
from unittest.mock import MagicMock

import pytest

from app.core.config import settings
from app.services.storage import LocalFilesystemStorage, R2Storage, StorageReadError, get_storage_client


def test_get_storage_client_defaults_to_local(monkeypatch):
    monkeypatch.setattr(settings, "object_storage_bucket", None)
    assert isinstance(get_storage_client(), LocalFilesystemStorage)


def test_get_storage_client_requires_full_r2_config(monkeypatch):
    monkeypatch.setattr(settings, "object_storage_bucket", "my-bucket")
    monkeypatch.setattr(settings, "object_storage_endpoint_url", None)
    monkeypatch.setattr(settings, "object_storage_access_key_id", None)
    monkeypatch.setattr(settings, "object_storage_secret_access_key", None)
    with pytest.raises(RuntimeError):
        get_storage_client()


def test_local_filesystem_storage_round_trip(tmp_path):
    storage = LocalFilesystemStorage(base_dir=str(tmp_path))
    import uuid

    owner_id = uuid.uuid4()
    reference = storage.save(owner_id=owner_id, filename="policy.pdf", content=BytesIO(b"hello world"))
    assert storage.read(reference) == b"hello world"


def test_r2_storage_save_and_read_round_trip():
    storage = R2Storage(
        bucket="test-bucket",
        endpoint_url="https://example.r2.cloudflarestorage.com",
        access_key_id="key",
        secret_access_key="secret",
    )
    storage._client = MagicMock()

    import uuid

    key = storage.save(owner_id=uuid.uuid4(), filename="policy.pdf", content=BytesIO(b"hello world"))
    storage._client.put_object.assert_called_once()
    assert storage._client.put_object.call_args.kwargs["Bucket"] == "test-bucket"
    assert storage._client.put_object.call_args.kwargs["Body"] == b"hello world"

    storage._client.get_object.return_value = {"Body": BytesIO(b"hello world")}
    assert storage.read(key) == b"hello world"
    storage._client.get_object.assert_called_once_with(Bucket="test-bucket", Key=key)


def test_r2_storage_read_raises_storage_read_error_on_client_error():
    from botocore.exceptions import ClientError

    storage = R2Storage(
        bucket="test-bucket",
        endpoint_url="https://example.r2.cloudflarestorage.com",
        access_key_id="key",
        secret_access_key="secret",
    )
    storage._client = MagicMock()
    storage._client.get_object.side_effect = ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")

    with pytest.raises(StorageReadError):
        storage.read("some/key")
