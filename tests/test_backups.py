from datetime import datetime
from zipfile import ZipFile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import backups as api
from app.core import runtime_config
from app.core.config import settings
from app.core.maintenance_gate import admit
from app.core.security import require_admin
from app.services import backup_data, backups


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime_config, 'PATH', tmp_path / 'settings/runtime.json')
    monkeypatch.setattr(settings, 'storage_local_path', tmp_path / 'files')
    monkeypatch.setattr(backup_data, 'save', lambda archive, progress, **kwargs: {'documents': 1})
    monkeypatch.setattr(backups, '_status', {})
    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[require_admin] = lambda: True
    with TestClient(app) as test:
        yield test


def test_live_progress_and_completion(client, monkeypatch):
    from threading import Event
    from time import sleep

    ready, finish = Event(), Event()

    def save(archive, progress, **kwargs):
        progress('备份全文与向量索引', 10, 40, '条')
        ready.set()
        assert finish.wait(5)
        return {'documents': 40}

    monkeypatch.setattr(backup_data, 'save', save)
    base = '/api/admin/backups'
    try:
        assert client.post(base).status_code == 202
        assert ready.wait(2)
        state = client.get(base).json()
        assert state['busy'] and state['elapsed_seconds'] >= 0
        assert state['progress'] == {'completed': 10, 'total': 40, 'unit': '条'}
        assert client.post(base).status_code == 409
    finally:
        finish.set()
    for _ in range(100):
        state = client.get(base).json()
        if not state['busy']:
            break
        sleep(0.01)
    assert not state['busy'] and state['message'] == '备份完成' and state['progress'] is None


def test_rotation_and_daily_catchup(client):
    base = '/api/admin/backups'
    assert not backups.due(datetime.now())
    assert client.post(base + '/schedule', json={'enabled': True, 'time': '00:00', 'keep': 1}).is_success
    assert backups.due(datetime.now())
    manual = backups.create('manual')
    old = backups.create('scheduled')
    assert not backups.due(datetime.now())
    current = backups.create('scheduled')
    assert manual.exists() and current.exists() and not old.exists()
    assert len(client.get(base).json()['backups']) == 2
    assert client.post(base + '/schedule', json={'keep': 0}).status_code == 422


def test_delete_only_selected_backup_and_no_immediate_catchup(client):
    backups.configure(backups.Schedule(enabled=True, time='00:00'))
    manual = backups.create('manual')
    scheduled = backups.create('scheduled')
    url = f'/api/admin/backups/{scheduled.stem}'
    with backups._busy:
        assert client.delete(url).status_code == 409
    assert scheduled.exists()
    assert client.delete(url).status_code == 204
    assert not scheduled.exists() and manual.exists()
    assert not backups.due(datetime.now())
    assert client.delete(url).status_code == 404
    assert client.delete('/api/admin/backups/instance.key').status_code == 404
    assert (backups.root() / 'instance.key').is_file()


def test_export_import_and_restore(client, monkeypatch):
    base = '/api/admin/backups'
    source = backups.create('manual')
    contents = client.get(f'{base}/{source.stem}/export').content
    headers = {'Content-Type': 'application/octet-stream'}
    assert client.post(base + '/import', content=contents[:-1], headers=headers).status_code == 422
    identifier = client.post(base + '/import', content=contents, headers=headers).json()['id']
    assert client.post(f'{base}/{identifier}/restore', json={}).status_code == 422
    calls = []
    monkeypatch.setattr(backup_data, 'restore', lambda archive, info, progress: calls.append(info['documents']))
    assert backups._busy.acquire(False)
    backups._run('restore', identifier)
    assert calls == [1] and any(row['kind'] == 'safety' for row in backups.records())
    with pytest.raises(ValueError):
        backups.resolve('../instance.key')


def test_no_pdf_and_file_rollback(client, tmp_path):
    from contextlib import ExitStack
    paper = settings.storage_local_path / settings.minio_bucket / 'papers' / 'paper'
    artifact = paper / 'extracted' / 'parsed' / 'text.md'
    artifact.parent.mkdir(parents=True)
    artifact.write_text('saved')
    (paper / 'original.pdf').write_bytes(b'pdf')
    with ZipFile(tmp_path / 'test.zip', 'w') as archive:
        backup_data._artifacts(archive)
        assert archive.namelist() == ['files/paper/extracted/parsed/text.md']
    artifact.write_text('current')
    with ZipFile(tmp_path / 'test.zip') as archive, ExitStack() as undo:
        backup_data._restore_files(archive, tmp_path, undo)
        assert artifact.read_text() == 'saved'
    assert artifact.read_text() == 'current'


def test_backup_exclusion():
    with admit() as request, admit(exclusive=True) as blocked:
        assert request and not blocked
    with admit(exclusive=True) as operation, admit() as blocked:
        assert operation and not blocked
