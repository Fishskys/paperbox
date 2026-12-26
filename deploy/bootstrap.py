"""First install only. Run inside the API image, before starting the worker."""
import logging
import subprocess
import sys
import time

from opensearchpy import TransportError
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.db.session import SessionLocal
from app.search.opensearch import INDEX, alias_targets, get_client


def wait_for_storage():
    client = get_client()
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        try:
            with SessionLocal() as session:
                session.execute(text('SELECT 1'))
            if client.cluster.health()['status'] in ('yellow', 'green'):
                return client
        except (OperationalError, TransportError):
            pass
        time.sleep(2)
    raise SystemExit('Storage unavailable. Check postgres and opensearch logs.')


if __name__ == '__main__':
    logging.getLogger('opensearch').setLevel(logging.ERROR)
    print('Waiting for PostgreSQL and OpenSearch (up to 10 minutes)...', flush=True)
    targets = alias_targets(wait_for_storage())
    if targets and targets != [INDEX]:
        raise SystemExit('Existing search alias points elsewhere. Refusing to retarget it.')
    subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], check=True)
    for script in ('create_index', 'ensure_search_pipelines'):
        subprocess.run([sys.executable, f'scripts/{script}.py'], check=True)
