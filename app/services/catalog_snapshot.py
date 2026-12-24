"""Bounded, read-only acceleration for the default catalog view."""

from collections import Counter
from dataclasses import dataclass
from sys import getsizeof
from threading import Lock, Thread

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Keep PostgreSQL's case folding and collation, including for equal-count facet ties.
_ROWS = text("""
    WITH names AS (
        SELECT pa.paper_id, array_agg(DISTINCT a.name) AS authors,
               string_agg(a.name, ' ') AS searchable
        FROM paper_authors pa JOIN authors a ON a.id = pa.author_id
        GROUP BY pa.paper_id
    )
    SELECT p.id::text, lower(p.title),
           convert_to(lower(concat_ws(' ', p.title, p.abstract, p.doi, p.arxiv_id,
                                      v.name, n.searchable)), 'UTF8'),
           p.year::text, p.paper_type, v.name, n.authors
    FROM papers p LEFT JOIN venues v ON v.id = p.venue_id
    LEFT JOIN names n ON n.paper_id = p.id
    WHERE p.deleted_at IS NULL ORDER BY p.created_at DESC, p.id
""")
_KEYS = ('year', 'paper_type', 'venue', 'authors')
_ORDER = text("""
    SELECT name FROM unnest(CAST(:names AS text[])) AS names(name) ORDER BY name
""")
_VERSION = text("""
    SELECT CASE WHEN pg_current_xact_id_if_assigned() IS NULL AND NOT pg_is_in_recovery()
                THEN pg_current_snapshot()::text END,
           ARRAY(SELECT lower(w) FROM unnest(CAST(:words AS text[])) AS words(w))
""")


@dataclass(slots=True)
class _Snapshot:
    rows: list
    order: dict

    def page(self, terms, words, limit, offset, facets_out):
        needles = [term.encode() for term in terms]
        matches = [(pid, title, keys) for pid, title, data, keys in self.rows
                   if all(term in data for term in needles)]
        if facets_out is not None:
            for i, kind in enumerate(_KEYS):
                counts = Counter(key for _, _, keys in matches for key in keys[i])
                top = sorted(counts, key=lambda key: (-counts[key], self.order[key]))[:50]
                facets_out[kind] = [{'key': key, 'count': counts[key]} for key in top]
        if words:
            # Input is already newest-first with the UUID as final tiebreaker.
            matches.sort(key=lambda row: sum(row[1].count(word) for word in words), reverse=True)
        return [row[0] for row in matches[offset:offset + limit]], len(matches)


def _load(conn, budget):
    rows, keys = [], {}
    used = 0
    for pid, title, data, year, kind, venue, authors in conn.execute(_ROWS.execution_options(yield_per=128)):
        groups = []
        for values in ([year], [kind], [venue], authors or []):
            for value in values:
                if value is not None and value not in keys:
                    keys[value] = value
                    used += getsizeof(value) + getsizeof(0)
            groups.append(tuple(keys[v] for v in values if v is not None))
        row = (pid, title, data, tuple(groups))
        rows.append(row)
        used += getsizeof(row) + sum(map(getsizeof, row)) + sum(map(getsizeof, groups))
        if used + getsizeof(rows) + getsizeof(keys) > budget:
            return None
    for rank, key in enumerate(conn.scalars(_ORDER, {'names': list(keys)})):
        keys[key] = rank
    return _Snapshot(rows, keys)


_lock = Lock()
_current = (None, None)


def _refresh(engine, key, budget):
    global _current
    try:
        with engine.connect() as conn:
            snapshot = _load(conn, budget)
            if conn.execute(_VERSION, {'words': []}).scalar() == key[1]:
                _current = (key, snapshot)
    except SQLAlchemyError as exc:
        logger.warning('catalog snapshot unavailable; continuing with SQL: %s', type(exc).__name__)
    finally:
        _lock.release()


def try_page(session, words, limit, offset, facets_out):
    global _current
    budget = settings.catalog_snapshot_mb * 1024**2
    if not budget or session.get_bind().dialect.name != 'postgresql':
        return None
    version, terms = session.execute(_VERSION, {'words': words}).one()
    if not version:
        return None
    engine = session.get_bind().engine
    key = (engine, version, budget)
    # A changed MVCC snapshot invalidates the entire view, even on unrelated writes.
    # Never queue requests behind a rebuild or keep two generations resident here.
    if not _lock.acquire(blocking=False):
        return None
    if _current[0] != key:
        _current = (None, None)
        try:
            Thread(target=_refresh, args=(engine, key, budget), daemon=True, name='catalog-load').start()
        except RuntimeError:
            _lock.release()
            logger.warning('catalog loader could not start; continuing with SQL')
        return None
    snapshot = _current[1]
    _lock.release()
    if snapshot is None:  # Already measured this generation and exceeded the budget.
        return None
    return snapshot.page(terms, [w.lower() for w in words], limit, offset, facets_out)
