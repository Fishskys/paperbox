"""Single-worker admission gate for database, index and filesystem maintenance."""

from contextlib import contextmanager
from threading import Lock

from starlette.responses import JSONResponse

_lock = Lock()
_active = 0
_exclusive = False


@contextmanager
def admit(*, exclusive=False):
    global _active, _exclusive
    with _lock:
        allowed = not _exclusive and not (exclusive and _active)
        if allowed:
            _active += 1
            _exclusive = exclusive
    try:
        yield allowed
    finally:
        if allowed:
            with _lock:
                _active -= 1
                _exclusive = False


class MaintenanceGate:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get('path', '')
        if scope['type'] != 'http' or path.startswith('/api/admin/backups') or path in ('/health', '/api/auth/context'):
            return await self.app(scope, receive, send)
        with admit() as allowed:
            if not allowed:
                return await JSONResponse({'detail': '备份或恢复进行中，请稍后重试'}, 503)(scope, receive, send)
            await self.app(scope, receive, send)
