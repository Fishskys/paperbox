from fastapi import APIRouter, Depends, HTTPException, Response

from app.core.security import require_admin
from app.core.inference import Provider
from app.schemas.runtime_settings import SettingsPatch, SettingsView
from app.services import runtime_settings as service

router = APIRouter(prefix='/api/settings', tags=['settings'], dependencies=[Depends(require_admin)])


@router.post('/embedding/dimension')
def detect_dimension(body: Provider) -> dict[str, int]:
    try:
        return {'dimension': service.detect_dimension(body)}
    except service.InvalidSetting as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get('')
def read(response: Response) -> SettingsView:
    response.headers['Cache-Control'] = 'no-store'
    return service.read()


@router.patch('')
def update(body: SettingsPatch, response: Response) -> SettingsView:
    response.headers['Cache-Control'] = 'no-store'
    try:
        return service.update(body)
    except service.Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except service.InvalidSetting as exc:
        raise HTTPException(422, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(503, '无法写入配置，请检查配置卷权限和可用空间') from exc
