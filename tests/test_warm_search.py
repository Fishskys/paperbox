import io
import json
import mmap

import pytest

from infra import warm_search as warm


def test_only_missing_blocks_within_budget(tmp_path, monkeypatch):
    index = tmp_path / '0/index'
    index.mkdir(parents=True)
    (index / '_a.fdt').write_bytes(b'other')
    (index / '_b.vec').write_bytes(b'x' * (3 * warm.MIB))
    (index / 'segments_1').write_bytes(b'ignored')
    pages = warm.MIB // mmap.PAGESIZE
    monkeypatch.setattr(warm, 'residency', lambda f, size: bytearray([1] * pages + [0]))
    assert warm.warm(tmp_path, warm.MIB + 17) == {
        'checked_bytes': warm.MIB + 17, 'read_bytes': 17}
    monkeypatch.setattr(warm, 'residency', lambda f, size: bytearray([1]))
    assert warm.warm(tmp_path, 4 * warm.MIB) == {
        'checked_bytes': 3 * warm.MIB + 5, 'read_bytes': 0}


def test_alias_is_resolved_again_and_must_be_unique(monkeypatch):
    def entry(uuid):
        return {'settings': {'index': {'uuid': uuid}}}

    responses = iter([{'one': entry('abc')}, {'two': entry('xyz')},
                      {'one': entry('a'), 'two': entry('b')}, {'bad': entry('..')}])
    monkeypatch.setattr(warm, 'urlopen', lambda *a, **kw: io.StringIO(json.dumps(next(responses))))
    assert warm.active_uuid('current') == 'abc'
    assert warm.active_uuid('current') == 'xyz'
    for _ in range(2):
        with pytest.raises(ValueError):
            warm.active_uuid('current')


def test_disabled_never_probes(monkeypatch):
    monkeypatch.setenv('OPENSEARCH_WARM_MIB', '0')
    monkeypatch.setattr(warm, 'active_uuid', lambda alias: pytest.fail('unexpected request'))
    warm.main()
