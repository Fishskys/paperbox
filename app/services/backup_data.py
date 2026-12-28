"""Stream a consistent business snapshot; never execute SQL from an archive."""

import json
import shutil
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from opensearchpy.helpers import bulk, scan
from psycopg import sql
from sqlalchemy import text

from app.core import runtime_config
from app.core.config import Settings, settings
from app.db.models import Base
from app.db.session import get_engine
from app.search import opensearch
from app.search.mappings import build_mapping
from app.services.local_files import path_for


def _tables():
    # Authentication and physical cluster ownership must stay with this deployment.
    return [table for table in Base.metadata.sorted_tables
            if table.name not in {'api_keys', 'managed_search_indices', 'cleanup_locks'}]


def _copy(conn, archive, *, restore=False, progress=None):
    tables = _tables()
    with conn.connection.driver_connection.cursor() as cursor:
        if restore:
            names = sql.SQL(', ').join(sql.Identifier(t.name) for t in tables)
            cursor.execute(sql.SQL('TRUNCATE {}').format(names))
        for n, table in enumerate(tables):
            if progress:
                progress('备份数据库', n, len(tables), '张表')
            columns = sql.SQL(', ').join(sql.Identifier(c.name) for c in table.columns)
            direction = sql.SQL('FROM STDIN' if restore else 'TO STDOUT')
            command = sql.SQL('COPY {} ({}) {}').format(sql.Identifier(table.name), columns, direction)
            with cursor.copy(command) as stream, archive.open(
                f'database/{table.name}', 'r' if restore else 'w', force_zip64=not restore
            ) as file:
                if restore:
                    while block := file.read(1024 * 1024):
                        stream.write(block)
                else:
                    for row in stream:
                        file.write(row)


def _schema(conn):
    return conn.scalar(text('SELECT version_num FROM alembic_version'))


def _artifacts(archive, progress=None):
    root = settings.storage_local_path
    papers = path_for(root, settings.minio_bucket, 'papers')
    if not papers.exists():
        return
    directories = list(papers.iterdir())
    for n, paper in enumerate(directories):
        if progress:
            progress('备份解析产物', n, len(directories), '个目录')
        if paper.is_symlink():
            raise ValueError('论文目录包含符号链接')
        for name in ('extracted', 'figures'):
            folder = paper / name
            if folder.is_symlink():
                raise ValueError('解析目录包含符号链接')
            for file in folder.rglob('*'):
                if file.is_symlink():
                    raise ValueError('解析文件包含符号链接')
                if file.is_file() and file.suffix.lower() != '.pdf':
                    archive.write(file, 'files/' + file.relative_to(papers).as_posix())


def _index(client, *, optional=False):
    targets = opensearch.alias_targets(client)
    if optional and not targets:
        return ''
    if len(targets) != 1:
        raise ValueError('需要唯一的活动论文索引')
    return targets[0]


def save(archive, progress, *, safety=False):
    if not settings.local_storage:
        raise ValueError('业务备份仅支持本地文件存储')
    progress('备份数据库')
    client = opensearch.get_client()
    index = _index(client, optional=safety)
    with get_engine().begin() as conn:
        conn.exec_driver_sql('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        schema = _schema(conn)
        _copy(conn, archive, progress=progress)
    archive.writestr('settings.json', json.dumps(runtime_config.read()[1]))
    progress('备份解析产物')
    _artifacts(archive, progress)
    if not index:
        archive.writestr('mapping.json', json.dumps(build_mapping()['mappings']))
        archive.writestr('documents.jsonl', b'')
        return dict(schema=schema, documents=0, bucket=settings.minio_bucket, dimension=None, missing_index=True)
    progress('备份全文与向量索引')
    client.indices.refresh(index=index)
    expected = client.count(index=index)['count']
    progress('备份全文与向量索引', 0, expected, '条')
    mapping = client.indices.get_mapping(index=index)[index]['mappings']
    dimension = opensearch.mapping_embedding_dimension({'mappings': mapping})
    archive.writestr('mapping.json', json.dumps(mapping))
    count = 0
    with archive.open('documents.jsonl', 'w', force_zip64=True) as out:
        for hit in scan(client, index=index, size=500, scroll='5m', request_timeout=120):
            source = hit['_source']
            if dimension and source.get('embedding_dimension') and len(source.get('embedding') or []) != dimension:
                raise ValueError('索引文档缺少完整向量')
            out.write((json.dumps([hit['_id'], source], ensure_ascii=False, separators=(',', ':')) + '\n').encode())
            count += 1
            if count % 100 == 0 or count == expected:
                progress('备份全文与向量索引', count, expected, '条')
    if count != expected or _index(client) != index:
        raise ValueError('索引发生变化，请重试')
    return dict(schema=schema, documents=count, bucket=settings.minio_bucket, dimension=dimension)


def _stage_index(client, archive, manifest, name, progress):
    body = build_mapping()
    body['mappings'] = json.loads(archive.read('mapping.json'))
    client.indices.create(index=name, body=body)

    def actions():
        with archive.open('documents.jsonl') as stream:
            for n, row in enumerate(stream):
                identifier, source = json.loads(row)
                if n % 2000 == 0:
                    progress('恢复索引', n, manifest['documents'], '条')
                yield {'_index': name, '_id': identifier, '_source': source}

    bulk(client, actions(), chunk_size=300, request_timeout=120)
    client.indices.refresh(index=name)
    if client.count(index=name)['count'] != manifest['documents']:
        raise ValueError('恢复后的索引数量不匹配')


def _restore_files(archive, temporary, undo):
    papers = path_for(settings.storage_local_path, settings.minio_bucket, 'papers')
    for i, entry in enumerate(archive.infolist()):
        if not entry.filename.startswith('files/'):
            continue
        parts = entry.filename.split('/')[1:]
        if (len(parts) < 3 or parts[1] not in ('extracted', 'figures') or entry.filename.lower().endswith('.pdf')
                or any(p in ('', '.', '..') or '\\' in p or ':' in p for p in parts)):
            raise ValueError('解析产物路径无效')
        target = papers
        for part in parts:
            target /= part
            if target.is_symlink():
                raise ValueError('恢复目标包含符号链接')
        target.parent.mkdir(parents=True, exist_ok=True)
        staged = temporary / 'incoming'
        with archive.open(entry) as src, staged.open('wb') as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
        if target.exists():
            previous = temporary / str(i)
            target.replace(previous)
            undo.callback(previous.replace, target)
        else:
            undo.callback(target.unlink, missing_ok=True)
        staged.replace(target)


def _swap(client, old, new):
    client.indices.update_aliases(body=opensearch.build_alias_swap_body(old, new, settings.opensearch_alias))


def restore(archive, manifest, progress):
    values = json.loads(archive.read('settings.json'))
    if values.keys() - runtime_config.LABELS.keys():
        raise ValueError('运行配置与当前版本不兼容')
    candidate = Settings(**{key.upper(): value for key, value in values.items()})
    if not settings.local_storage or settings.minio_bucket != manifest['bucket']:
        raise ValueError('文件存储配置不匹配')
    if manifest['dimension'] not in (None, candidate.embedding_dimension):
        raise ValueError('备份索引与向量配置维度不匹配')
    with get_engine().connect() as conn:
        if _schema(conn) != manifest['schema']:
            raise ValueError('数据库迁移版本不匹配')
    client = opensearch.get_client()
    old = _index(client, optional=True)
    new = 'paperbox-restore-' + uuid4().hex
    settings.storage_local_path.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=settings.storage_local_path) as tmp, ExitStack() as undo:
        undo.callback(client.indices.delete, index=new, ignore=[404])
        _stage_index(client, archive, manifest, new, progress)
        progress('恢复解析产物')
        _restore_files(archive, Path(tmp), undo)
        progress('恢复数据库及运行配置')
        with get_engine().begin() as conn:
            conn.exec_driver_sql("SET LOCAL lock_timeout = '10s'")
            _copy(conn, archive, restore=True)
            undo.callback(runtime_config.write, *runtime_config.read())
            runtime_config.write(uuid4().hex, values)
            if _index(client, optional=True) != old:
                raise ValueError('活动索引发生变化')
            if old:
                undo.callback(_swap, client, new, old)
            _swap(client, old, new)
        undo.pop_all()
