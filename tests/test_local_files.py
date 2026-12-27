import hashlib
import sys
from datetime import UTC, datetime
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.config import Settings, settings
from app.services import object_storage as store
from scripts.migrate_storage import migrate


@pytest.fixture(autouse=True)
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_backend", "local")
    monkeypatch.setattr(settings, "storage_local_path", tmp_path)
    monkeypatch.setattr(settings, "minio_bucket", "sample")


def test_user_storage_defaults_and_override(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.delenv('STORAGE_LOCAL_PATH', raising=False)
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    monkeypatch.setattr(sys, 'platform', 'linux')
    assert Settings(_env_file=None).storage_local_path == tmp_path / '.local/share/paperbox/storage'
    monkeypatch.setattr(sys, 'platform', 'win32')
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local'))
    assert Settings(_env_file=None).storage_local_path == tmp_path / 'local/paperbox/storage'
    monkeypatch.delenv('LOCALAPPDATA')
    assert Settings(_env_file=None).storage_local_path == tmp_path / 'AppData/Local/paperbox/storage'
    monkeypatch.setenv('STORAGE_LOCAL_PATH', str(tmp_path / 'custom'))
    assert Settings(_env_file=None).storage_local_path == tmp_path / 'custom'


def test_local_install_validation(tmp_path, monkeypatch):
    from app.core import runtime_config
    from deploy import validate

    monkeypatch.setenv('STORAGE_BACKEND', 'local')
    monkeypatch.setattr(runtime_config, 'PATH', tmp_path / 'runtime.json')
    validate.main()
    monkeypatch.setattr(settings, 'storage_local_path', tmp_path / 'missing')
    with pytest.raises(SystemExit, match='Storage volume'):
        validate.main()


def test_roundtrip():
    item = store.upload_stream_hashed("papers/a/raw", BytesIO(b"abc"), length=3)
    assert item.sha256 == hashlib.sha256(b"abc").hexdigest()
    assert store.object_exists(item.object_key)
    assert store.move_object(item.object_key, "papers/b/raw")
    assert not store.object_exists(item.object_key)
    with store.open_stream("papers/b/raw") as stream:
        assert stream.read() == b"abc"
    assert [o.object_name for o in store.list_objects("papers/b/r")] == ["papers/b/raw"]
    assert store.delete_prefix("b") == 1
    with pytest.raises(store.ObjectNotFound):
        store.download_bytes("papers/b/raw")


def test_short_stream_keeps_previous_object():
    store.upload_bytes("file", b"abc")
    with pytest.raises(store.ObjectStorageError):
        store.upload_file("file", BytesIO(b"x"), length=3)
    assert store.download_bytes("file") == b"abc"


@pytest.mark.parametrize(
    "key", ["../escape", "/abs", "a//b", "a/../b", "x\\y", "link/out", ".pb-hidden"]
)
def test_paths(tmp_path, key):
    store.ensure_bucket()
    (tmp_path / "sample/link").symlink_to(tmp_path)
    with pytest.raises(store.ObjectStorageError):
        store.upload_bytes(key, b"bad")


def test_migrate_and_verify(tmp_path):
    source = Mock()
    obj = SimpleNamespace(
        object_name="papers/x/raw", size=3, etag="id", last_modified=datetime.now(UTC)
    )
    source.list_objects.return_value = [obj]
    body = BytesIO(b"abc")
    body.headers = {"Content-Type": "application/pdf", "X-Amz-Meta-kind": "original"}
    body.release_conn = Mock()
    source.get_object.return_value = body
    migrate(source, "sample", tmp_path, 1, False)
    migrate(source, "sample", tmp_path, 1, False, True)
    source.get_object.assert_called_once()
    assert store.stat_object(obj.object_name).metadata["x-amz-meta-kind"] == "original"
    migrate(source, "sample", tmp_path, 1, True)
    (tmp_path / "sample" / obj.object_name).write_bytes(b"xyz")
    with pytest.raises(ValueError, match="Integrity"):
        migrate(source, "sample", tmp_path, 1, True)
