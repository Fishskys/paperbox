"""Instance-signed business archives and daily retention."""

import asyncio
import hmac
import json
import os
import secrets
from functools import lru_cache
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from time import monotonic
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from pydantic import BaseModel, Field

from app import __version__
from app.core import runtime_config
from app.core.logging import get_logger
from app.core.maintenance_gate import admit
from app.services import backup_data
from app.services.local_files import atomic_file
from app.workers import queue

logger = get_logger(__name__)
_busy = Lock()
_status = {'message': '', 'failed': False}
_task = None
_timer = None


class Schedule(BaseModel):
    enabled: bool = False
    time: str = Field('03:00', pattern=r'^(?:[01]\d|2[0-3]):[0-5]\d$')
    keep: int = Field(7, ge=1, le=365)


def root():
    folder = runtime_config.PATH.parent / 'backups'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder


def schedule():
    path = root() / 'schedule.json'
    return Schedule.model_validate_json(path.read_bytes()) if path.exists() else Schedule()


def configure(body):
    with atomic_file(root() / 'schedule.json') as stream:
        stream.write(body.model_dump_json().encode())
    return body


def _digest(stream):
    key = root() / 'instance.key'
    if not key.exists():
        with atomic_file(key) as file:
            file.write(secrets.token_bytes(32))
    secret = key.read_bytes()
    if len(secret) != 32:
        raise ValueError('备份签名密钥无效')
    mac = hmac.new(secret, digestmod='sha256')
    stream.seek(32)
    while block := stream.read(1024 * 1024):
        mac.update(block)
    return mac.digest()


def _manifest(path, *, verify=False):
    with path.open('rb') as file:
        if verify and not hmac.compare_digest(file.read(32), _digest(file)):
            raise ValueError('备份损坏或不是本实例签发的备份')
        with ZipFile(file) as archive:
            info = json.loads(archive.read('manifest.json'))
    if verify and (info['format'] != 1 or info['version'] != __version__):
        raise ValueError('备份版本不兼容')
    return info


@lru_cache(maxsize=256)
def _summary(path, modified, size):
    # ZIP central directories can contain hundreds of thousands of artifacts.
    return dict(_manifest(path), id=path.stem, kind=path.stem.split('-')[0], size=size)


def records():
    rows = []
    for path in root().glob('*.pbbackup'):
        if path.is_symlink():
            continue
        try:
            stat = path.stat()
            rows.append(_summary(path, stat.st_mtime_ns, stat.st_size))
        except Exception:
            logger.warning('unreadable backup %s', path.name)
    return sorted(rows, key=lambda row: row['created'], reverse=True)


def status():
    snapshot = _status.copy()
    started = snapshot.pop('started', None)
    if started is not None:
        snapshot['elapsed_seconds'] = int(monotonic() - started)
    return dict(snapshot, busy=_busy.locked(), backups=records(), schedule=schedule(),
                server_time=datetime.now().astimezone().isoformat())


def _progress(message, completed=0, total=0, unit=''):
    if message != _status.get('message'):
        logger.info('backup stage: %s', message)
    counts = dict(completed=completed, total=total, unit=unit) if total else None
    _status.update(message=message, failed=False, progress=counts)


def create(kind):
    destination = root() / f'{kind}-{uuid4().hex}.pbbackup'
    with NamedTemporaryFile(dir=root(), delete=False) as file:
        path = Path(file.name)
        try:
            file.write(bytes(32))
            with ZipFile(file, 'w', compression=ZIP_DEFLATED, compresslevel=1) as archive:
                info = backup_data.save(archive, _progress, safety=kind == 'safety')
                info.update(format=1, version=__version__, created=datetime.now(UTC).isoformat())
                archive.writestr('manifest.json', json.dumps(info))
            _progress('校验备份')
            digest = _digest(file)
            file.seek(0)
            file.write(digest)
            file.flush()
            os.fsync(file.fileno())
            file.close()
            _manifest(path, verify=True)
            path.replace(destination)
        finally:
            path.unlink(missing_ok=True)
    if kind == 'scheduled':
        automatic = [row for row in records() if row['kind'] == kind]
        for row in automatic[schedule().keep:]:
            resolve(row['id']).unlink()
    return destination


def resolve(identifier):
    import re
    if not re.fullmatch(r'(manual|scheduled|imported|safety)-[0-9a-f]{32}', identifier):
        raise ValueError('备份编号无效')
    path = root() / f'{identifier}.pbbackup'
    if path.is_symlink() or not path.is_file():
        raise ValueError('找不到备份')
    return path


def remove(identifier):
    if not _busy.acquire(blocking=False):
        raise RuntimeError('备份或恢复任务执行中，请稍后删除')
    try:
        path = resolve(identifier)
        if identifier.startswith('scheduled-'):
            created = datetime.fromisoformat(_manifest(path)['created']).astimezone().date()
            if created == datetime.now().date():
                # Deleting today's run must not trigger another catch-up on the next tick.
                with atomic_file(root() / 'last-scheduled') as file:
                    file.write(created.isoformat().encode())
        path.unlink()
        logger.info('deleted backup %s', identifier)
    finally:
        _busy.release()


def accept(path):
    _manifest(path, verify=True)
    destination = root() / f'imported-{uuid4().hex}.pbbackup'
    path.replace(destination)
    return {'id': destination.stem}


def _run(kind, identifier):
    started = monotonic()
    _status.update(started=started)
    try:
        with admit(exclusive=True) as allowed:
            stats = queue.stats()
            if not allowed or stats['running'] or stats['queued']:
                raise ValueError('有请求或任务正在执行，请空闲时重试')
            if kind == 'restore':
                path = resolve(identifier)
                info = _manifest(path, verify=True)
                create('safety')
                with ZipFile(path) as archive:
                    backup_data.restore(archive, info, _progress)
                _progress('恢复完成，请重启 API 以加载恢复的配置')
            else:
                create(kind)
                _progress('备份完成')
    except Exception as exc:
        message = str(exc) if type(exc) is ValueError else f'{type(exc).__name__}，请检查服务日志和磁盘空间'
        logger.error('backup operation failed: %s (%s)', kind, type(exc).__name__)
        _status.update(message=message, failed=True, progress=None)
    finally:
        elapsed = monotonic() - started
        _status.update(started=None, elapsed_seconds=int(elapsed))
        logger.info('backup operation ended: kind=%s failed=%s elapsed=%.2fs', kind, _status['failed'], elapsed)
        _busy.release()


def start(kind, identifier=None):
    global _task
    if not _busy.acquire(blocking=False):
        raise ValueError('已有备份或恢复任务执行中')
    _status.update(elapsed_seconds=0, operation=kind)
    _progress('正在准备恢复' if identifier else '正在准备备份')
    _task = asyncio.create_task(asyncio.to_thread(_run, kind, identifier))
    return {'accepted': True}


def due(now):
    policy = schedule()
    if not policy.enabled or now.strftime('%H:%M') < policy.time:
        return False
    marker = root() / 'last-scheduled'
    if marker.exists() and marker.read_text() == now.date().isoformat():
        return False
    return not any(row['kind'] == 'scheduled' and datetime.fromisoformat(row['created']).astimezone().date() == now.date()
                   for row in records())


async def _loop():
    while True:
        await asyncio.sleep(60)
        try:
            if not _busy.locked() and await asyncio.to_thread(due, datetime.now()):
                start('scheduled')
        except Exception as exc:
            logger.error('backup scheduling failed: %s', type(exc).__name__)


def launch():
    global _timer
    _timer = asyncio.create_task(_loop())


async def stop():
    if _timer:
        _timer.cancel()
        await asyncio.gather(_timer, return_exceptions=True)
    if _task and not _task.done():
        await _task
