"""Preflight inside the actual API image; never echo raw credential values."""
import os
import sys
from zoneinfo import ZoneInfo

from pydantic import ValidationError


def main():
    try:
        from app.core.config import settings
        from app.core.runtime_config import PATH

        ZoneInfo(os.environ['TZ'])
        if os.environ.get('STORAGE_BACKEND') == 'local':
            if not getattr(settings, 'local_storage', False):
                raise SystemExit('API image does not support filesystem storage. Rebuild it before starting.')
            root = settings.storage_local_path
            if not root.is_dir() or not os.access(root, os.R_OK | os.W_OK | os.X_OK):
                raise SystemExit('Storage volume is missing or inaccessible to the API user.')
        if not os.access(PATH.parent, os.W_OK):
            raise SystemExit('Settings volume is not writable by the API user.')
        if settings.rerank_enabled and not (settings.rerank_model and settings.rerank_url):
            raise SystemExit('RERANK_ENABLED requires a selected provider or URL and model.')
        if any((settings.embedding_url, settings.embedding_model, settings.embedding_dimension)) and not all(
            (settings.embedding_url, settings.embedding_model, settings.embedding_dimension)
        ):
            raise SystemExit('Configure embedding URL, model and dimension together, or leave all empty.')
        _ = settings.health_timeout_map, settings.health_cache_ttl_map
    except ValidationError as exc:
        for error in exc.errors(include_input=False):
            print('Invalid configuration:', '.'.join(map(str, error['loc'])) or 'cross-field constraint', error['type'], file=sys.stderr)
        raise SystemExit(1) from None
    except (KeyError, ValueError, OSError, RuntimeError) as exc:
        raise SystemExit(f'Invalid TZ, advanced.env or runtime.json: {type(exc).__name__}') from None
    print('Application configuration OK')


if __name__ == '__main__':
    main()
