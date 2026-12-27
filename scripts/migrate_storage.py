"""Copy current MinIO objects into an empty private filesystem tree and verify."""

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from itertools import batched
from pathlib import Path

from app.core.config import settings
from app.services.local_files import path_for, sidecar, write_file
from app.services.object_storage import build_client


def migrate(client, bucket, root, workers, verify, resume=False):
    folder = path_for(root, bucket)
    if not verify and not resume:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder.mkdir(mode=0o700)
    if not folder.is_dir():
        raise ValueError("Missing destination bucket")

    def transfer(obj):
        key = obj.object_name
        path = path_for(root, bucket, key)
        source = {
            "etag": obj.etag,
            "size": obj.size,
            "mtime": obj.last_modified.timestamp(),
        }
        if sidecar(path).is_symlink():
            raise ValueError("Unsafe metadata path")
        if verify or (resume and path.exists() and sidecar(path).exists()):
            info = json.loads(sidecar(path).read_bytes())
            if info["source"] != source:
                raise ValueError(f"Source changed: {key}")
        else:
            response = client.get_object(
                bucket, key, request_headers={"If-Match": f'"{obj.etag}"'}
            )
            try:
                meta = {
                    k.lower(): v
                    for k, v in response.headers.items()
                    if k.lower().startswith("x-amz-meta-")
                }
                info = write_file(
                    path,
                    response,
                    obj.size,
                    response.headers.get("Content-Type"),
                    meta,
                    source=source,
                )
            finally:
                response.close()
                response.release_conn()
        with path.open("rb") as file:
            if (
                hashlib.file_digest(file, "sha256").hexdigest() != info["sha256"]
                or path.stat().st_size != obj.size
            ):
                raise ValueError(f"Integrity mismatch: {key}")
        return key, obj.size

    seen = set()
    total = 0
    with ThreadPoolExecutor(workers) as pool:
        objects = client.list_objects(bucket, recursive=True)
        for batch in batched(objects, 1000):
            for key, size in pool.map(transfer, batch):
                seen.add(key)
                total += size
            print(f"Checked {len(seen)} objects, {total} bytes", flush=True)
    actual = {
        p.relative_to(folder).as_posix()
        for p in folder.rglob("*")
        if not p.name.startswith(".pb-") and p.is_file()
    }
    if actual != seen:
        raise ValueError("Destination key set differs from source")
    print("Verified all keys, sizes and SHA-256 digests.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--resume", action="store_true")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    migrate(
        build_client(),
        settings.minio_bucket,
        args.destination,
        args.workers,
        args.verify,
        args.resume,
    )
