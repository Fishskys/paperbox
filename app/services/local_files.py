"""Private filesystem object namespace. Only the service account may write here."""

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from minio.datatypes import Object


class ObjectStorageError(RuntimeError):
    """The configured storage backend failed."""


class ObjectNotFound(ObjectStorageError):
    """The requested key does not exist."""


def path_for(root: Path, bucket: str, key: str = "") -> Path:
    parts = [bucket, *key.split("/")] if key else [bucket]
    path = root
    for part in parts:
        if (
            part in {"", ".", ".."}
            or part.startswith(".pb-")
            or any(char in part for char in "/\\:\0")
        ):
            raise ValueError("Invalid storage path")
        path /= part
        if path.is_symlink():
            raise ValueError("Storage links are forbidden")
    return path


def sidecar(path: Path) -> Path:
    return path.with_name(".pb-" + hashlib.sha256(path.name.encode()).hexdigest())


@contextmanager
def atomic_file(path: Path):
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=".pb-", delete=False
    ) as file:
        tmp = Path(file.name)
        try:
            yield file
            file.flush()
            os.fsync(file.fileno())
            file.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def write_file(path, stream, length, content_type, metadata, *, source=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with atomic_file(path) as out:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            out.write(chunk)
        if length >= 0 and out.tell() != length:
            raise OSError("Object length mismatch")
        if source:
            out.flush()
            os.utime(out.fileno(), (source["mtime"], source["mtime"]))
    info = {
        "sha256": digest.hexdigest(),
        "content_type": content_type,
        "metadata": metadata or {},
        "source": source,
    }
    with atomic_file(sidecar(path)) as out:
        out.write(json.dumps(info).encode())
    return info


@contextmanager
def storage_errors():
    try:
        yield
    except FileNotFoundError as exc:
        raise ObjectNotFound("Object not found") from exc
    except (ValueError, OSError) as exc:
        raise ObjectStorageError("Local storage operation failed") from exc


class LocalFiles:
    def __init__(self, root: Path):
        self.root = root

    def bucket_exists(self, bucket):
        with storage_errors():
            return path_for(self.root, bucket).is_dir()

    def make_bucket(self, bucket):
        with storage_errors():
            path_for(self.root, bucket).mkdir(mode=0o700, parents=True, exist_ok=True)

    def put_object(self, bucket, key, data, length, content_type, metadata=None):
        with storage_errors():
            if not key:
                raise ValueError('Empty object key')
            path = path_for(self.root, bucket, key)
            info = write_file(path, data, length, content_type, metadata)
            return Object(bucket, key, size=path.stat().st_size, etag=info["sha256"])

    def get_object(self, bucket, key):
        with storage_errors():
            return path_for(self.root, bucket, key).open("rb")

    def stat_object(self, bucket, key):
        with storage_errors():
            path = path_for(self.root, bucket, key)
            if not path.is_file():
                raise ObjectNotFound("Missing file")
            stat = path.stat()
            meta = sidecar(path)
            if meta.is_symlink():
                raise ValueError("Invalid metadata link")
            info = json.loads(meta.read_bytes()) if meta.exists() else {}
            return Object(
                bucket,
                key,
                size=stat.st_size,
                etag=info.get("sha256"),
                last_modified=datetime.fromtimestamp(stat.st_mtime, UTC),
                content_type=info.get("content_type"),
                metadata=info.get("metadata"),
            )

    def remove_object(self, bucket, key):
        with storage_errors():
            path = path_for(self.root, bucket, key)
            path.unlink(missing_ok=True)
            sidecar(path).unlink(missing_ok=True)

    def list_objects(self, bucket, prefix="", recursive=True):
        with storage_errors():
            base = path_for(self.root, bucket)
            folder = path_for(self.root, bucket, prefix.rpartition("/")[0])
            if not folder.is_dir():
                return

            def fail(exc):
                raise exc

            for directory, dirs, files in folder.walk(on_error=fail):
                if not recursive:
                    for name in sorted(dirs):
                        key = (directory / name).relative_to(base).as_posix() + "/"
                        if key.startswith(prefix):
                            yield Object(bucket, key)
                    dirs.clear()
                for name in sorted(files):
                    if name.startswith(".pb-"):
                        continue
                    path = directory / name
                    key = path.relative_to(base).as_posix()
                    if not key.startswith(prefix) or path.is_symlink():
                        continue
                    try:
                        stat = path.stat()
                    except FileNotFoundError:
                        continue
                    yield Object(
                        bucket,
                        key,
                        size=stat.st_size,
                        etag=f"{stat.st_ino}-{stat.st_mtime_ns}",
                        last_modified=datetime.fromtimestamp(stat.st_mtime, UTC),
                    )
