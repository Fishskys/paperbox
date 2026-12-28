"""Round-trip a disposable PostgreSQL database, isolated search alias and local files."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text


def main():
    from app.core import runtime_config

    prefix = 'verify_backup_' + uuid4().hex
    alias = prefix + '_alias'
    with TemporaryDirectory() as tmp:
        runtime_config.PATH = Path(tmp) / 'settings/runtime.json'
        os.environ.update(OPENSEARCH_ALIAS=alias, STORAGE_BACKEND='local', STORAGE_LOCAL_PATH=tmp,
                          HEALTH_PROBE_ON_STARTUP='false', MCP_ENABLED='false', AUTH_ENABLED='false', LOG_FILE='')
        from app.core.config import settings
        from app.db.session import dispose_engine, get_engine
        from app.search import opensearch
        from app.services import backups

        admin = create_engine(settings.database_url, isolation_level='AUTOCOMMIT')
        client = opensearch.get_client()
        assert opensearch.ALIAS == alias and not opensearch.alias_targets(client)
        with admin.connect() as conn:
            conn.exec_driver_sql(f'CREATE DATABASE {prefix}')
        try:
            settings.postgres_dsn = admin.url.set(database=prefix).render_as_string(hide_password=False)
            with get_engine().connect() as conn:
                assert conn.scalar(text('select current_database()')) == prefix
            command.upgrade(Config('alembic.ini'), 'head')
            opensearch.ensure_index(client, index=prefix, alias=alias)
            paper = str(uuid4())
            with get_engine().begin() as conn:
                conn.execute(text("INSERT INTO papers (id,title,fingerprint,status) VALUES (:id,'probe','unique','INDEXED')"), {'id': paper})
            doc = {'paper_id': paper, 'text': 'test'}
            if settings.embedding_dimension:
                doc.update(embedding_dimension=settings.embedding_dimension, embedding=[0.25] * settings.embedding_dimension)
            client.index(index=alias, id='probe', body=doc, refresh=True)
            artifact = Path(tmp) / settings.minio_bucket / 'papers' / paper / 'extracted' / 'text.md'
            artifact.parent.mkdir(parents=True)
            artifact.write_text('saved')
            from fastapi.testclient import TestClient
            from app.main import app
            import time

            with TestClient(app) as api:
                base = '/api/admin/backups'

                def run(path, body):
                    for _ in range(20):
                        assert api.post(path, json=body).status_code == 202
                        for _ in range(600):
                            time.sleep(0.1)
                            info = api.get(base).json()
                            if not info['busy']:
                                break
                        if not info['message'].startswith('有请求'):
                            assert not info['failed'] and not info['busy'], info['message']
                            return info
                    raise RuntimeError('busy')

                assert api.get('/health').status_code == 200
                key = run(base, {})['backups'][0]['id']
                data = api.get(f'{base}/{key}/export').content
                imported = api.post(f'{base}/import', content=data, headers={'content-type': 'application/octet-stream'}).json()['id']
                artifact.write_text('changed')
                client.indices.delete(index=prefix)
                with get_engine().begin() as conn:
                    conn.execute(text("UPDATE papers SET title='changed'"))
                run(f'{base}/{imported}/restore', {'confirm': 'RESTORE'})
                assert client.get(index=alias, id='probe')['_source'] == doc
                assert artifact.read_text() == 'saved'
                with get_engine().connect() as conn:
                    assert conn.scalar(text('SELECT title FROM papers')) == 'probe'
        finally:
            dispose_engine()
            with admin.connect() as conn:
                conn.exec_driver_sql(f'DROP DATABASE {prefix} WITH (FORCE)')
            admin.dispose()
            for index in {prefix, *opensearch.alias_targets(client)}:
                if index == prefix or index.startswith('paperbox-restore-'):
                    client.indices.delete(index=index, ignore=[404])


if __name__ == '__main__':
    main()
