import os
import shutil
import subprocess
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_release_versions():
    from scripts.check_release import check
    version = (ROOT / 'deploy/VERSION').read_text().strip()
    assert check(tag='v' + version) == version
    with pytest.raises(ValueError, match='Tag'):
        check(tag='v0.0.0-invalid')


def test_storage_wait_checks_status_without_string_timeout(monkeypatch):
    from deploy import bootstrap

    client = Mock()
    client.cluster.health.side_effect = [{'status': 'red'}, {'status': 'yellow'}]
    monkeypatch.setattr(bootstrap, 'get_client', lambda: client)
    monkeypatch.setattr(bootstrap, 'SessionLocal', lambda: nullcontext(Mock()))
    monkeypatch.setattr(bootstrap.time, 'sleep', lambda _: None)
    assert bootstrap.wait_for_storage() is client
    assert client.cluster.health.call_count == 2
    client.cluster.health.assert_called_with()


@pytest.fixture
def cli(tmp_path):
    deploy = tmp_path / 'deploy'
    deploy.mkdir()
    for name in ('.env.example', 'advanced.env.example', 'compose.yaml', 'bootstrap.py', 'validate.py', 'VERSION'):
        shutil.copy(ROOT / 'deploy' / name, deploy)
    shutil.copy(ROOT / 'paperbox', tmp_path)
    docker = tmp_path / 'docker'
    docker.write_text('''#!/bin/bash
echo "$*" >> ../calls
echo "$PB_BIND_HOST" >> ../binds
case "$*" in
  *alembic_version*) echo "${DB_REV:-abc}" ;;
  *' run '*ScriptDirectory*) echo "${TARGET_REV:-abc}" ;;
  *ScriptDirectory*) echo abc ;;
  *'service=api') echo api ;;
  *'service=webui') echo webui ;;
  'port api '*) echo 127.0.0.1:8077 ;;
  'port webui '*) echo 127.0.0.1:8089 ;;
  *'--force-recreate api webui')
    if [[ ${FAIL_SWITCH:-} && -z ${PB_API_IMAGE:-} ]]; then exit 1; fi ;;
  *' run '*) exit "${BOOT_EXIT:-0}" ;;
  *pg_dump*) echo database ;;
  *pg_restore*) grep -q database ;;
esac
''')
    docker.chmod(0o700)

    def run(*args, ok=True, **env):
        result = subprocess.run(
            ['./paperbox', *args], check=False, cwd=tmp_path, capture_output=True, text=True,
            env=dict(env, PATH=f'{tmp_path}:{os.environ["PATH"]}'),
        )
        assert (result.returncode == 0) == ok, result.stderr
        return result.stdout

    run('init')
    return run


def test_inference_is_external(cli, tmp_path):
    for path in ('deploy/compose.yaml', 'infra/docker-compose.yml'):
        compose = (ROOT / path).read_text()
        assert '\n  embedding:' not in compose
        assert 'EMBEDDING_URL:' not in compose and 'RERANK_URL:' not in compose
    config = tmp_path / 'deploy/advanced.env'
    assert 'EMBEDDING_URL=' in config.read_text()
    config.write_text('EMBEDDING_URL=http://external.test:8123\nRERANK_ENABLED=false\n')
    cli('init')
    cli('start')
    assert 'external.test' in config.read_text()
    assert ' up -d postgres opensearch\n' in (tmp_path / 'calls').read_text()


def test_legacy_identity_keeps_object_volume(cli, tmp_path):
    identity = tmp_path / 'deploy/.state/identity'
    identity.write_text(identity.read_text().replace('local', 'a' * 48))
    cli('start')
    calls = (tmp_path / 'calls').read_text()
    assert '-f legacy-minio.yaml up -d postgres opensearch minio' in calls


def test_init_preserves_config_and_credentials(cli, tmp_path):
    identity = tmp_path / 'deploy/.state/identity'
    before = identity.read_bytes()
    assert identity.stat().st_mode & 0o077 == 0
    config = tmp_path / 'deploy/.env'
    config.write_text('PB_API_PORT=8077\nPB_WEB_PORT=8077\n')
    cli('init', ok=False)
    assert identity.read_bytes() == before
    cli('start', ok=False)
    assert ' up ' not in (tmp_path / 'calls').read_text()


def test_bootstrap_retries_then_skips_and_backup_is_scoped(cli, tmp_path):
    state = tmp_path / 'deploy/.state'
    cli('backup', ok=False)
    assert not list(state.glob('backup-*'))
    cli('start', BOOT_EXIT='1', ok=False)
    assert not (state / 'installed').exists()
    cli('start')
    cli('stop')
    assert (tmp_path / 'calls').read_text().endswith(' down\n')
    cli('start')
    assert (tmp_path / 'calls').read_text().count(' run ') == 4
    cli('backup')
    backup = next(state.glob('backup-*'))
    assert {p.name for p in backup.iterdir()} == {
        '.env', 'advanced.env', 'identity', 'installed', 'postgres.dump', 'runtime.json', 'SHA256SUMS',
    }


def test_unknown_upgrade_fails_closed(cli, tmp_path):
    (tmp_path / 'deploy/.state/installed').write_text('0.8.0')
    cli('upgrade', '--dry-run', ok=False)
    cli('start', ok=False)
    assert ' up ' not in (tmp_path / 'calls').read_text()


def test_offline_never_falls_back_to_network(cli, tmp_path):
    (tmp_path / 'deploy/platform').write_text(os.uname().machine)
    cli('start', ok=False)
    cli('pull', ok=False)
    cli('init', '--local-onnx', ok=False)
    assert ' pull ' not in (tmp_path / 'calls').read_text()


def test_update_download_verifies_before_exposing_archive(cli, tmp_path):
    curl = tmp_path / 'curl'
    curl.write_text('''#!/bin/bash
case "${!#}" in
  */latest) echo https://github.com/Fishskys/paperbox/releases/tag/v9.0.0 ;;
  */SHA256SUMS) printf "%s  paperbox-9.0.0-linux-%s-online.tar.gz\\n" "$HASH" "$ARCH" ;;
  *) printf archive ;;
esac
''')
    curl.chmod(0o700)
    import hashlib
    arch = 'amd64' if os.uname().machine == 'x86_64' else 'arm64'
    cli('update', 'download', HASH='0'*64, ARCH=arch, ok=False)
    assert not list(tmp_path.glob('*.tar.gz'))
    cli('update', 'download', HASH=hashlib.sha256(b'archive').hexdigest(), ARCH=arch)
    assert (tmp_path / f'paperbox-9.0.0-linux-{arch}-online.tar.gz').read_bytes() == b'archive'
    assert not (tmp_path / 'deploy/.state/installed').exists()


def test_config_apply_checks_before_recreate(cli, tmp_path):
    cli('start')
    cli('config', 'apply', BOOT_EXIT='1', ok=False)
    calls = tmp_path / 'calls'
    assert '--force-recreate' not in calls.read_text()
    cli('config', 'apply')
    assert '--no-deps --force-recreate api webui' in calls.read_text()


def test_app_upgrade_previews_then_recreates_only_apps(cli, tmp_path):
    (tmp_path / 'deploy/VERSION').write_text('0.11.0')
    state = tmp_path / 'deploy/.state'
    installed = state / 'installed'
    installed.write_text('0.10.0')
    cli('upgrade', '--dry-run')
    assert installed.read_text() == '0.10.0'
    cli('upgrade', '--apply')
    calls = (tmp_path / 'calls').read_text()
    assert '--force-recreate api webui' in calls
    assert 'pg_dump' not in calls and 'alembic upgrade' not in calls
    assert 'alembic_version' in calls and 'ScriptDirectory' in calls
    assert installed.read_text().strip() == '0.11.0'
    assert (next(state.glob('pre-upgrade-*')) / 'installed').read_text() == '0.10.0'
    cli('rollback', '--apply')
    assert installed.read_text().strip() == '0.10.0'


def test_schema_mismatch_blocks_switch_and_rollback(cli, tmp_path):
    (tmp_path / 'deploy/VERSION').write_text('0.11.0')
    state = tmp_path / 'deploy/.state'
    (state / 'installed').write_text('0.10.0')
    cli('upgrade', '--apply', DB_REV='other', ok=False)
    cli('upgrade', '--apply', TARGET_REV='new', ok=False)
    assert '--force-recreate' not in (tmp_path / 'calls').read_text()
    cli('upgrade', '--apply')
    cli('rollback', '--apply', DB_REV='new', ok=False)
    assert 'stop webui api' not in (tmp_path / 'calls').read_text()
    assert (state / 'installed').read_text().strip() == '0.11.0'


def test_upgrade_failure_restores_old_images(cli, tmp_path):
    state = tmp_path / 'deploy/.state'
    (state / 'installed').write_text('0.11.0')
    (tmp_path / 'deploy/VERSION').write_text('0.12.0')
    cli('upgrade', '--apply', FAIL_SWITCH='1', ok=False)
    assert (state / 'installed').read_text() == '0.11.0'
    assert (tmp_path / 'calls').read_text().count('--force-recreate api webui') == 2
    assert next(state.glob('pre-upgrade-*/rolled-back')).is_file()


def test_network_scope_and_volumes(cli, tmp_path):
    binds = tmp_path / 'binds'
    config = tmp_path / 'deploy/advanced.env'
    before = config.read_bytes()
    cli('start', 'other', ok=False)
    for args, expected in [(('start', 'lan'), '0.0.0.0'), (('config', 'apply'), '0.0.0.0'),
                           (('start',), '127.0.0.1'), (('start', 'local'), '127.0.0.1')]:
        cli(*args)
        assert binds.read_text().splitlines()[-1] == expected
    assert before == config.read_bytes()
    for path in ('deploy/compose.yaml', 'docker-compose.yml'):
        compose = (ROOT / path).read_text()
        assert compose.count('${PB_BIND_HOST:-127.0.0.1}') == 2
        assert 'files:/srv/data/storage' in compose and 'logs:/srv/logs/app' in compose
        assert 'STORAGE_LOCAL_PATH: /srv/data/storage' in compose


def test_onnx_setup_only_on_first_install(cli, tmp_path):
    (tmp_path / 'deploy/.state/onnx').touch()
    cli('start')
    cli('start')
    calls = (tmp_path / 'calls').read_text()
    assert calls.count('scripts.configure_local_onnx') == 1
    assert calls.index('--build local-onnx') < calls.index('scripts.configure_local_onnx') < calls.index('up -d api webui')


def test_local_models_are_measured_and_saved_atomically(tmp_path, monkeypatch):
    import httpx
    from app.core import runtime_config
    from app.core.config import Settings
    from scripts.configure_local_onnx import configure, URL

    monkeypatch.setattr(runtime_config, 'PATH', tmp_path / 'runtime.json')
    config = Settings(_env_file=None, EMBEDDING_URL='', EMBEDDING_MODEL='', EMBEDDING_DIMENSION=None,
                      RERANK_URL='', RERANK_MODEL='', RERANK_ENABLED=False)
    responses = {
        '/v1/models': {'data': [{'type': 'embedding', 'id': 'org/test', 'dimension_configured': 2},
                               {'type': 'rerank', 'id': 'org/rank'}]},
        '/v1/embeddings': {'data': [{'embedding': [1, 2]}]},
        '/v1/rerank': {'results': []},
    }
    with httpx.Client(base_url=URL, transport=httpx.MockTransport(
        lambda req: httpx.Response(200, json=responses[req.url.path]),
    )) as client:
        with pytest.raises(IndexError):
            configure(client, config)
        assert not runtime_config.PATH.exists()
        responses['/v1/rerank']['results'] = [{'index': 0, 'score': 1}]
        configure(client, config)
        revision, values = runtime_config.read()
        resolved = Settings(_env_file=None, **{k.upper(): v for k, v in values.items()})
        assert resolved.embedding_url == resolved.rerank_url == URL
        assert resolved.embedding_dimension == 2 and resolved.embedding_model == 'org/test'
        assert resolved.rerank_enabled and resolved.rerank_model == 'org/rank'
        responses.clear()
        configure(client, resolved)
        assert runtime_config.read()[0] == revision


def test_restore_and_purge_guards(cli, tmp_path):
    cli('start')
    cli('backup')
    backup = next((tmp_path / 'deploy/.state').glob('backup-*'))
    cli('restore', backup.name, ok=False)
    cli('uninstall', '--purge', 'wrong', ok=False)
    (backup / 'advanced.env').write_text('tampered')
    cli('restore', backup.name, '--apply', ok=False)
    assert 'stop webui api' not in (tmp_path / 'calls').read_text()
    cli('uninstall')
    assert 'down -v' not in (tmp_path / 'calls').read_text()
