"""Single-worker settings editor. Validate the entire next boot before publishing it."""
from math import isfinite
from threading import Lock
from uuid import uuid4

import httpx
from pydantic import AnyHttpUrl, ValidationError

from app.core import runtime_config as store
from app.core.config import CHUNK_MODES, PARSER_BACKENDS, SEARCH_BACKENDS, Settings, settings
from app.core.inference import Provider
from app.schemas.runtime_settings import DeploymentConnection, SettingField, SettingsPatch, SettingsView
from app.services.embedding_service import EMBED_PATH
from app.services.inference_http import auth_headers

_lock = Lock()
_choices = {
    'search_backend': sorted(SEARCH_BACKENDS), 'parser_backend': sorted(PARSER_BACKENDS),
    'chunk_mode': sorted(CHUNK_MODES), 'docling_table_mode': ['accurate', 'fast'],
    'log_level': ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'],
}
_zero_allowed = {
    'rrf_keyword_weight', 'rrf_semantic_weight', 'parser_max_pages', 'ingest_queue_high_watermark',
    'chunk_semantic_min_tokens', 'health_probe_cache_ttl', 'query_vector_cache_size', 'rerank_cache_size',
    'catalog_snapshot_mb', 'search_log_results_limit',
}
_secret = 'query_rewrite_api_key'
_url = 'query_rewrite_url'


class Conflict(Exception):
    pass


class InvalidSetting(Exception):
    pass


def detect_dimension(provider: Provider) -> int:
    key = provider.api_key.get_secret_value()
    if 'api_key' not in provider.model_fields_set:
        _, values = store.read()
        for old in _load(values).embedding_providers:
            if old.name == provider.name and old.url == provider.url:
                key = old.api_key.get_secret_value()
    try:
        response = httpx.post(str(provider.url).rstrip('/') + EMBED_PATH,
                              json={'model': provider.model, 'input': ['dimension probe'], 'input_type': 'query'},
                              headers=auth_headers(key), timeout=15, follow_redirects=False)
        if response.status_code != 200:
            raise InvalidSetting(f'向量服务返回 HTTP {response.status_code}，请检查地址、模型和密钥')
        body = response.json()
        data = body['data']
        vector = data[0]['embedding']
        if (body['model'] != provider.model or len(data) != 1 or data[0]['index'] != 0
                or not isinstance(vector, list) or not vector
                or not all(type(n) in (float, int) and isfinite(n) for n in vector)):
            raise ValueError
        return len(vector)
    except httpx.HTTPError:
        raise InvalidSetting('向量服务连接失败或超时') from None
    except (ValueError, KeyError, IndexError, TypeError, OverflowError):
        raise InvalidSetting('向量服务未返回匹配模型的有效向量') from None


def _kind(key):
    if key == _secret:
        return 'secret'
    if key.endswith('_providers'):
        return 'providers'
    if key.endswith('_provider'):
        return 'provider'
    return {int: 'integer', float: 'number', bool: 'boolean', str: 'string'}[Settings.model_fields[key].annotation]


def _public(key, value):
    if key == _secret:
        return bool(value)
    if key.endswith('_providers'):
        return [dict(p.model_dump(mode='json', exclude={'api_key'}), has_key=bool(p.api_key)) for p in value]
    if key.endswith('_url') and value:
        try:
            Provider(name='url', model='url', url=value)
        except ValidationError:
            return ''
    return value


def _load(values):
    return Settings(**{k.upper(): v for k, v in values.items()})


def _view(revision, values, saved):
    # Named selectors replace the flat settings in-place. Read the unselected connections separately.
    base = Settings(EMBEDDING_PROVIDER='', RERANK_PROVIDER='')
    connections = {}
    for kind in ('embedding', 'rerank'):
        url = _public(f'{kind}_url', getattr(base, f'{kind}_url'))
        model = getattr(base, f'{kind}_model')
        if url and model:
            connections[f'{kind}_providers'] = DeploymentConnection(
                url=url, model=model, dimension=base.embedding_dimension if kind == 'embedding' else None,
            )
    return SettingsView(revision=revision, fields=[
        SettingField(key=k, group=store.CATEGORIES.get(group, group), section=group if group in store.CATEGORIES else '',
                     deployment=connections.get(k), label=label, kind=_kind(k), options=_choices.get(k, []),
                     value=_public(k, getattr(saved, k)), overridden=k in values, restart=k in store.RESTART,
                     pending=k in store.RESTART and getattr(saved, k) != getattr(settings, k))
        for group, fields in store.GROUPS.items() for k, label in fields.items()
    ])


def read() -> SettingsView:
    with _lock:
        revision, values = store.read()
        return _view(revision, values, _load(values))


def _providers(rows, previous):
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise InvalidSetting('提供商必须是列表')
    result = []
    for item in rows:
        row = item.copy()
        row.pop('has_key', None)
        # Never forward an existing credential to a replacement endpoint.
        for old in previous:
            if row.get('name') == old.name and AnyHttpUrl(row.get('url')) == old.url:
                row.setdefault('api_key', old.api_key.get_secret_value())
        result.append(row)
    return result


def _validate(key, value, previous):
    kind = _kind(key)
    if kind == 'providers':
        return _providers(value, getattr(previous, key))
    if kind in ('integer', 'number'):
        minimum = key in _zero_allowed or key.endswith('_retries')
        valid = (type(value) in (int, float) and (kind == 'number' or type(value) is int)
                 and abs(value) <= 2**53 - 1 and isfinite(value) and (value >= 0 if minimum else value > 0))
    elif kind == 'boolean':
        valid = isinstance(value, bool)
    else:
        valid = isinstance(value, str) and (key not in _choices or value in _choices[key])
        if valid and key.endswith('_url') and value:
            Provider(name='url', model='url', url=value)
    if not valid:
        raise InvalidSetting(f'{store.LABELS[key]}：取值无效')
    return value


def update(patch: SettingsPatch) -> SettingsView:
    with _lock:
        revision, values = store.read()
        if revision != patch.revision:
            raise Conflict('配置已更新，请重新加载后再修改')
        reset = set(patch.reset)
        changed = reset | patch.changes.keys()
        if not changed or changed - store.LABELS.keys() or reset & patch.changes.keys():
            raise InvalidSetting('配置项未开放或变更冲突')
        previous = _load(values)
        for key in reset:
            values.pop(key, None)
        try:
            for key, value in patch.changes.items():
                values[key] = _validate(key, value, previous)
            if _url in reset:
                if _secret not in patch.changes:
                    values.pop(_secret, None)
            elif _url in patch.changes and values[_url] != previous.query_rewrite_url and _secret not in patch.changes:
                values[_secret] = ''
            if _secret in reset and _url in values:
                raise InvalidSetting('恢复部署密钥时请同时恢复改写服务地址')
            candidate = _load(values)
        except ValidationError as exc:
            error = exc.errors(include_input=False)[0]
            loc = error['loc']
            if loc:
                name = str(loc[0]).lower()
                raise InvalidSetting(f'{store.LABELS.get(name, name)}：请检查格式与取值范围') from None
            reason = str(error['msg'])
            for token, hint in [('DOCLING_TIMEOUT', '请求超时必须大于文档处理超时'),
                                ('QUERY_REWRITE', '启用改写需要服务地址、模型和密钥'),
                                ('PROVIDER', '提供商名称不能重复，且必须包含所选项')]:
                if token in reason:
                    raise InvalidSetting(hint) from None
            raise InvalidSetting('配置组合无效') from None
        if candidate.figure_render_dpi > candidate.figure_render_max_dpi and changed & {'figure_render_dpi', 'figure_render_max_dpi'}:
            raise InvalidSetting('渲染 DPI 不能高于最大 DPI')
        if candidate.rerank_enabled and changed & store.GROUPS['精排模型'].keys() and not (candidate.rerank_url and candidate.rerank_model):
            raise InvalidSetting('启用精排需要选择提供商或配置部署连接')
        revision = uuid4().hex
        store.write(revision, values)
        # Imported references point at the same Settings instance throughout the process.
        settings.__dict__.update({k: getattr(candidate, k) for k in changed - store.RESTART})
        return _view(revision, values, candidate)
