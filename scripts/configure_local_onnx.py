"""First-install check inside the API container, before index creation."""

import time
from uuid import uuid4

import httpx

from app.core import runtime_config
from app.core.config import Settings, settings

URL = 'http://local-onnx:8091'


def _catalog(client: httpx.Client) -> list[dict]:
    for attempt in range(60):
        try:
            response = client.get('/v1/models', timeout=5)
            return response.raise_for_status().json()['data']
        except httpx.TransportError:
            if attempt == 59:
                raise
            time.sleep(2)


def configure(client: httpx.Client, config: Settings) -> None:
    revision, values = runtime_config.read()
    changes = {}
    catalog = None
    for kind in ('embedding', 'rerank'):
        keys = ('providers', 'provider', 'model', 'url', 'api_key')
        if any(getattr(config, f'{kind}_{key}') for key in keys) or any(
            key.startswith(kind + '_') and key.split('_', 1)[1] in (*keys, 'enabled') for key in values
        ):
            continue
        if catalog is None:
            catalog = _catalog(client)
        model = next((m for m in catalog if m['type'] == kind), None)
        if not model:
            raise ValueError(f'No {kind} model in local-onnx catalog')
        provider = {'name': 'local-onnx', 'url': URL, 'model': model['id']}
        if kind == 'embedding':
            result = client.post('/v1/embeddings', json={'model': model['id'], 'input': ['paperbox']})
            vector = result.raise_for_status().json()['data'][0]['embedding']
            if not isinstance(vector, list) or not vector or len(vector) != (
                model.get('dimension') or model.get('dimension_configured') or len(vector)
            ):
                raise ValueError('Invalid embedding dimension')
            provider['dimension'] = len(vector)
        else:
            result = client.post('/v1/rerank', json={
                'model': model['id'], 'query': 'paperbox', 'documents': ['paperbox'],
            })
            if result.raise_for_status().json()['results'][0]['index'] != 0:
                raise ValueError('Invalid rerank result')
            changes['rerank_enabled'] = True
        changes[f'{kind}_providers'] = [provider]
        changes[f'{kind}_provider'] = provider['name']
    if changes:
        merged = values | changes
        Settings(**{key.upper(): value for key, value in merged.items()})
        if runtime_config.read()[0] != revision:
            raise RuntimeError('Settings changed during model initialization; retry start')
        runtime_config.write(uuid4().hex, merged)


if __name__ == '__main__':
    with httpx.Client(base_url=URL, trust_env=False, timeout=600) as client:
        try:
            configure(client, settings)
        except (httpx.HTTPError, ValueError, IndexError, KeyError) as exc:
            raise SystemExit(f'local-onnx initialization failed ({type(exc).__name__}). '
                             'Check model downloads and ./paperbox logs local-onnx; retry start.') from None
