from threading import Lock
from unittest.mock import MagicMock, Mock

import pytest

from app.services import catalog_snapshot as catalog


def _connection():
    conn = Mock()
    conn.execute.return_value = [
        ('new', 'adc', b'adc ieee', '2025', None, 'IEEE', ['Zoe']),
        ('old', 'adc adc', b'adc adc ieee 100%_a', '2024', 'journal', 'IEEE', ['Ada']),
    ]
    conn.scalars.return_value = ['2024', '2025', 'Zoe', 'Ada', 'journal', 'IEEE']
    return conn


def test_snapshot_order_literals_and_full_facets():
    snapshot = catalog._load(_connection(), 10000)
    facets = {}
    assert snapshot.page(['adc', 'ieee'], ['adc', 'ieee'], 1, 0, facets) == (['old'], 2)
    assert facets['authors'] == [{'key': 'Zoe', 'count': 1}, {'key': 'Ada', 'count': 1}]
    assert facets['venue'] == [{'key': 'IEEE', 'count': 2}]
    assert facets['paper_type'] == [{'key': 'journal', 'count': 1}]
    assert snapshot.page(['%_'], ['%_'], 20, 0, None) == (['old'], 1)
    assert snapshot.page([], [], 1, 0, None) == (['new'], 2)
    other = {}
    assert snapshot.page([], [], 1, 2, other) == ([], 2)
    assert facets == other
    assert catalog._load(_connection(), 1) is None


@pytest.fixture
def session(monkeypatch):
    session = MagicMock()
    session.get_bind.return_value.dialect.name = 'postgresql'
    session.execute.return_value.one.return_value = ('v1', ['adc'])
    monkeypatch.setattr(catalog.settings, 'catalog_snapshot_mb', 1)
    monkeypatch.setattr(catalog, '_lock', Lock())
    monkeypatch.setattr(catalog, '_current', (None, None))
    monkeypatch.setattr(catalog, 'Thread', Mock())
    return session


def test_single_loader_and_invalidation(session):
    args = session, ['ADC'], 1, 0, None
    assert catalog.try_page(*args) is None
    assert catalog.try_page(*args) is None
    catalog.Thread.assert_called_once()
    engine, key, budget = catalog.Thread.call_args.kwargs['args']
    conn = engine.connect.return_value.__enter__.return_value
    conn.execute.return_value.scalar.return_value = 'v1'
    conn.execute.return_value.__iter__.return_value = _connection().execute.return_value
    conn.scalars.return_value = []
    catalog._refresh(engine, key, budget)
    assert catalog.try_page(*args) == (['old'], 2)
    session.execute.return_value.one.return_value = (None, ['adc'])
    assert catalog.try_page(*args) is None
    session.execute.return_value.one.return_value = ('v2', ['adc'])
    assert catalog.try_page(*args) is None
    assert catalog.Thread.call_count == 2
    conn.execute.return_value.scalar.return_value = 'v3'
    catalog._refresh(*catalog.Thread.call_args.kwargs['args'])
    assert catalog._current == (None, None)


def test_disabled_or_oversize_snapshot(session, monkeypatch):
    args = session, [], 1, 0, None
    engine = session.get_bind().engine
    monkeypatch.setattr(catalog, '_current', ((engine, 'v1', 1024**2), None))
    assert catalog.try_page(*args) is None
    catalog.Thread.assert_not_called()
    monkeypatch.setattr(catalog.settings, 'catalog_snapshot_mb', 0)
    session.execute.reset_mock()
    assert catalog.try_page(*args) is None
    session.execute.assert_not_called()
