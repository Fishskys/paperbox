import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.search import mappings
from app.services import embedding_service


@pytest.mark.parametrize('template', [None, '.env.example', 'deploy/advanced.env.example'])
def test_no_inference_defaults(monkeypatch, template):
    for key in ('EMBEDDING_URL', 'EMBEDDING_MODEL', 'EMBEDDING_DIMENSION',
                'RERANK_URL', 'RERANK_MODEL', 'RERANK_ENABLED', 'EMBEDDING_PROVIDERS',
                'EMBEDDING_PROVIDER', 'RERANK_PROVIDERS', 'RERANK_PROVIDER'):
        monkeypatch.delenv(key, raising=False)
    path = Path(__file__).resolve().parents[1] / template if template else None
    config = Settings(_env_file=path)
    assert config.embedding_model == config.embedding_url == ''
    assert config.embedding_dimension is None
    assert config.rerank_model == config.rerank_url == ''
    assert not config.rerank_enabled
    assert config.embedding_providers == config.rerank_providers == []
    assert not config.embedding_provider and not config.rerank_provider
    monkeypatch.setattr(mappings, 'settings', config)
    monkeypatch.setattr(embedding_service, 'settings', config)
    assert 'embedding' not in mappings.build_mapping()['mappings']['properties']
    assert embedding_service.check_dimension_consistency()['expected'] is None
    with pytest.raises(embedding_service.EmbeddingError, match='EMBEDDING_MODEL'):
        embedding_service.embed_texts(['test'])


def test_explicit_model_settings():
    config = Settings(_env_file=None, EMBEDDING_URL='http://vectors.test',
                      EMBEDDING_MODEL='org/model', EMBEDDING_DIMENSION='384')
    assert config.embedding_model == 'org/model'
    assert config.embedding_dimension == 384
    with pytest.raises(ValidationError):
        Settings(_env_file=None, EMBEDDING_DIMENSION='0')


def test_provider_lists_select_independently(monkeypatch):
    vectors = [
        dict(name='a', url='https://a.test', model='v1', dimension=3, api_key='only-a'),
        dict(name='b', url='http://b.test:8100/', model='v2', dimension=4),
    ]
    rankers = [dict(name='a', url='https://r.test', model='r1', api_key='only-r'),
               dict(name='b', url='https://s.test', model='r2')]
    monkeypatch.setenv('EMBEDDING_PROVIDERS', json.dumps(vectors))
    monkeypatch.setenv('RERANK_PROVIDERS', json.dumps(rankers))
    monkeypatch.setenv('EMBEDDING_API_KEY', 'legacy')
    monkeypatch.setenv('EMBEDDING_PROVIDER', 'b')
    monkeypatch.setenv('RERANK_PROVIDER', 'a')
    config = Settings(_env_file=None)
    assert (config.embedding_url, config.embedding_model, config.embedding_dimension) == (
        'http://b.test:8100', 'v2', 4)
    assert config.embedding_api_key == ''
    assert (config.rerank_url, config.rerank_model, config.rerank_api_key) == (
        'https://r.test', 'r1', 'only-r')
    assert 'only-r' not in repr(config) and 'only-a' not in repr(config)
    other = Settings(_env_file=None, EMBEDDING_PROVIDER='a', RERANK_PROVIDER='b')
    assert other.embedding_api_key == 'only-a' and other.rerank_api_key == ''
    assert other.embedding_dimension == 3 and other.rerank_model == 'r2'


def test_adding_an_unselected_provider_preserves_legacy_connection():
    config = Settings(_env_file=None, EMBEDDING_MODEL='existing', EMBEDDING_PROVIDER='',
                      EMBEDDING_PROVIDERS=[dict(name='new', url='https://new.test',
                                                model='next', dimension=5)])
    assert config.embedding_model == 'existing'


@pytest.mark.parametrize('changes', [
    {'EMBEDDING_PROVIDER': 'missing'}, {'RERANK_PROVIDER': 'missing'},
    {'EMBEDDING_PROVIDERS': [dict(name='x', url='https://x.test', model='v')]},
    {'RERANK_PROVIDERS': [dict(name='x', url='https://x.test', model='r')] * 2},
    {'RERANK_PROVIDERS': [dict(name='x', url='file:///tmp', model='r')]},
])
def test_invalid_providers_are_rejected(changes):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **changes)
