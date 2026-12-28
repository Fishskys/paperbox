"""Administrative business backups, independent of installer rollback."""

import asyncio
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.core.security import require_admin
from app.services import backups

router = APIRouter(prefix='/api/admin/backups', tags=['backups'], dependencies=[Depends(require_admin)])


class Confirmation(BaseModel):
    confirm: Literal['RESTORE']


@router.get('')
def inventory():
    return backups.status()


@router.post('/schedule')
def configure(body: backups.Schedule):
    return backups.configure(body)


@router.post('', status_code=202)
async def create():
    try:
        return backups.start('manual')
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post('/import', status_code=201)
async def upload(request: Request):
    if request.headers.get('content-type') != 'application/octet-stream':
        raise HTTPException(415, '请选择 Paperbox 备份文件')
    with NamedTemporaryFile(dir=backups.root(), delete=False) as file:
        path = Path(file.name)
        try:
            async for block in request.stream():
                if file.tell() + len(block) > 128 * 1024**3:
                    raise HTTPException(413, '备份超过 128 GiB')
                await asyncio.to_thread(file.write, block)
            file.close()
            return await asyncio.to_thread(backups.accept, path)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except OSError as exc:
            raise HTTPException(507, '备份写入失败，请检查可用空间') from exc
        finally:
            path.unlink(missing_ok=True)


@router.delete('/{identifier}', status_code=204)
def delete(identifier: str):
    try:
        backups.remove(identifier)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(500, '删除备份失败，请检查文件权限') from exc


@router.get('/{identifier}/export')
def export(identifier: str):
    try:
        path = backups.resolve(identifier)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return FileResponse(path, filename=path.name, media_type='application/octet-stream', headers={'Cache-Control': 'no-store'})


@router.post('/{identifier}/restore', status_code=202)
async def restore(identifier: str, body: Confirmation):
    try:
        backups.resolve(identifier)
        return backups.start('restore', identifier)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
