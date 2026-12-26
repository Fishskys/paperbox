import pytest
import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.runtime_settings import router
from app.core import runtime_config as store
from app.core.config import get_settings, settings
from app.services import runtime_settings as service


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, 'PATH', tmp_path / 'config/runtime.json')
    monkeypatch.setattr(service, 'settings', settings.model_copy(deep=True))
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def patch(client, changes, revision='initial', reset=None):
    return client.patch('/api/settings', json={'revision': revision, 'changes': changes, 'reset': reset or []})


def test_deployment_connections_coexist_with_named_providers(client, monkeypatch):
    monkeypatch.setenv('EMBEDDING_URL', 'https://deployment.example.org')
    monkeypatch.setenv('EMBEDDING_MODEL', 'deployed')
    monkeypatch.setenv('EMBEDDING_API_KEY', 'private-key')
    monkeypatch.setenv('RERANK_URL', 'https://rank.example.org')
    monkeypatch.setenv('RERANK_MODEL', 'rank')
    row = dict(name='other', model='other', url='https://other.example.org', dimension=7)
    response = patch(client, {'embedding_providers': [row], 'embedding_provider': 'other'})
    assert 'private-key' not in response.text
    fields = {f['key']: f for f in response.json()['fields']}
    assert fields['embedding_providers']['deployment']['model'] == 'deployed'
    assert fields['embedding_providers']['value'][0]['name'] == 'other'
    assert fields['rerank_providers']['deployment']['model'] == 'rank'
    assert fields['embedding_providers']['group'] == fields['rerank_providers']['group'] == '模型提供商'
    assert fields['ingest_archive_max_files']['group'] == '导入与队列'
    assert 'private-key' not in store.PATH.read_text()


def test_empty_or_sensitive_deployment_url(client, monkeypatch):
    monkeypatch.setenv('EMBEDDING_URL', '')
    monkeypatch.setenv('RERANK_URL', 'https://private-key@example.org')
    response = client.get('/api/settings')
    assert 'private-key' not in response.text
    assert all(not f['deployment'] for f in response.json()['fields'] if f['kind'] == 'providers')


def test_edit_reload_and_reset(client):
    view = client.get('/api/settings').json()
    assert len(view['fields']) == len(store.LABELS)
    old = settings.ingest_concurrency
    response = patch(client, {'ingest_concurrency': old + 1, 'rrf_keyword_weight': 0.37})
    assert response.status_code == 200
    assert store.PATH.stat().st_mode & 0o777 == 0o600
    assert service.settings.rrf_keyword_weight == 0.37
    assert service.settings.ingest_concurrency == old
    assert get_settings.__wrapped__().ingest_concurrency == old + 1
    assert any(f['pending'] and f['key'] == 'ingest_concurrency' for f in response.json()['fields'])
    assert patch(client, {'rrf_keyword_weight': 1}).status_code == 409
    assert patch(client, {}, response.json()['revision'], ['rrf_keyword_weight']).status_code == 200
    assert service.settings.rrf_keyword_weight == settings.rrf_keyword_weight


@pytest.mark.parametrize('changes', [
    {'auth_enabled': True}, {'ingest_concurrency': 0}, {'docling_timeout': 1, 'docling_document_timeout': 2},
    {'parser_backend': 'unknown'}, {'embedding_provider': 'missing'}, {'rrf_keyword_weight': '1'},
    {'embedding_providers': [{'name': 'p', 'api_key': 'private'}]}, {'docling_url': 'https://private@example.org'},
])
def test_invalid_patch_is_atomic(client, changes):
    response = patch(client, {**changes, 'search_log_enabled': False})
    assert response.status_code == 422 and 'private' not in response.text
    assert not store.PATH.exists()
    assert service.settings.search_log_enabled == settings.search_log_enabled


def test_provider_secret_is_write_only_and_bound_to_endpoint(client):
    row = dict(name='test', model='test', url='https://example.org', dimension=7)
    response = patch(client, {'embedding_providers': [dict(row, api_key='private')], 'embedding_provider': 'test'})
    assert response.status_code == 200 and 'private' not in response.text
    assert 'private' not in client.get('/api/settings').text
    response = patch(client, {'embedding_providers': [row]}, response.json()['revision'])
    assert get_settings.__wrapped__().embedding_api_key == 'private'
    row['url'] = 'https://other.example.org'
    assert patch(client, {'embedding_providers': [row]}, response.json()['revision']).status_code == 200
    assert not get_settings.__wrapped__().embedding_api_key


def test_write_failure(client, monkeypatch):
    def fail(*args):
        raise PermissionError
    monkeypatch.setattr(store, 'write', fail)
    assert patch(client, {'search_log_enabled': not settings.search_log_enabled}).status_code == 503
    assert service.settings.search_log_enabled == settings.search_log_enabled


def test_probe_uses_saved_key_only_at_same_address(client, monkeypatch):
    row = dict(name='test', model='demo', url='https://example.org')
    assert patch(client, {'embedding_providers': [dict(row, api_key='private', dimension=7)]}).is_success
    before = store.read()
    calls = []

    def post(url, **kwargs):
        calls.append((url, kwargs['headers']))
        return httpx.Response(200, json={'model': 'demo', 'data': [{'index': 0, 'embedding': [1, 2, 3]}]})

    monkeypatch.setattr(service.httpx, 'post', post)
    path = '/api/settings/embedding/dimension'
    assert client.post(path, json=row).json() == {'dimension': 3}
    assert calls[-1] == ('https://example.org/v1/embeddings', {'Authorization': 'Bearer private'})
    assert client.post(path, json=dict(row, url='https://other.example.org')).is_success
    assert calls[-1][1] == {}
    assert client.post(path, json=dict(row, api_key='')).is_success
    assert calls[-1][1] == {}
    assert store.read() == before


@pytest.mark.parametrize('response', [httpx.Response(401, text='private'), httpx.Response(200, json={'data': []}),
                                      httpx.Response(200, json={'model':'demo','data':[{'index':0,'embedding':[False]}]})])
def test_probe_rejects_bad_response(client, monkeypatch, response):
    monkeypatch.setattr(service.httpx, 'post', lambda *a, **kw: response)
    result = client.post('/api/settings/embedding/dimension', json=dict(name='p', model='demo', url='https://example.org'))
    assert result.status_code == 502 and 'private' not in result.text
    assert not store.PATH.exists()
