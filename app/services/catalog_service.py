"""Model-free metadata predicates and query-scoped, paper-counting facets."""

from sqlalchemy import String, cast, func, literal, null, or_, select, union_all

from app.db.models import Author, Paper, PaperAuthor, Venue

SCOPES = ("all", "title", "authors", "venue", "doi", "arxiv_id", "abstract")
SORTS = ("relevance", "newest", "year_desc", "year_asc", "title")


def metadata_predicate(scope: str, word: str):
    escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"
    fields = {"title": Paper.title, "abstract": Paper.abstract, "doi": Paper.doi, "arxiv_id": Paper.arxiv_id}
    predicates = {name: column.ilike(pattern, escape="\\") for name, column in fields.items()}
    authors = select(PaperAuthor.paper_id).join(Author).where(Author.name.ilike(pattern, escape="\\"))
    predicates["authors"] = Paper.id.in_(authors)
    predicates["venue"] = Paper.venue_id.in_(select(Venue.id).where(Venue.name.ilike(pattern, escape="\\")))
    if scope == "all":
        if len(word) < 3:
            # No usable trigram: allow a title hit to short-circuit the other fields.
            return or_(*predicates.values())
        # Separate indexed legs let PostgreSQL use each field's trigram index.
        legs = [select(Paper.id).where(Paper.deleted_at.is_(None), predicates[key])
                for key in (*fields, 'venue')]
        # Plan each word independently instead of expanding all joins together.
        matches = union_all(*legs, authors).cte().prefix_with('MATERIALIZED', dialect='postgresql')
        return Paper.id.in_(select(matches.c.id))
    return predicates[scope]


def _facet_queries(filtered):
    queries = []
    for name, column in (("year", filtered.c.year), ("paper_type", filtered.c.paper_type)):
        queries.append(select(literal(name).label("facet"), cast(column, String).label("key"), func.count().label("count"))
            .where(column.is_not(None)).group_by(column))
    queries.append(select(literal("venue").label("facet"), Venue.name.label("key"), func.count().label("count"))
        .select_from(filtered.join(Venue, Venue.id == filtered.c.venue_id)).group_by(Venue.name))
    queries.append(select(literal("authors").label("facet"), Author.name.label("key"), func.count(func.distinct(filtered.c.id)).label("count"))
        .select_from(filtered.join(PaperAuthor, PaperAuthor.paper_id == filtered.c.id).join(Author, Author.id == PaperAuthor.author_id)).group_by(Author.name))
    for query in queries:
        cols = query.selected_columns
        top = query.order_by(cols.count.desc(), cols.key).limit(50).subquery()
        yield select(null(), top.c.facet, top.c.key, top.c.count)


def catalog_page(session, statement, order, limit, offset, facets_out):
    # Share the expensive matching step across the page, exact total and facet buckets.
    columns = [Paper.id, Paper.year, Paper.paper_type, Paper.venue_id]
    if order:
        columns.append(func.row_number().over(order_by=order).label('position'))
    filtered = statement.with_only_columns(*columns).cte('filtered_papers')
    queries = []
    if order:
        queries.append(select(filtered.c.id, literal('page').label('kind'), null().label('key'),
                              filtered.c.position.label('value')).where(
            filtered.c.position.between(offset + 1, offset + limit)
        ))
    queries.append(select(null().label('id'), literal('total').label('kind'), null().label('key'),
                          func.count().label('value')).select_from(filtered))
    if facets_out is not None:
        facets_out.update({name: [] for name in ('year', 'paper_type', 'venue', 'authors')})
        queries.extend(_facet_queries(filtered))
    result = union_all(*queries).subquery()
    ids = []
    count = 0
    for pid, kind, key, value in session.execute(select(result).order_by(
        result.c.kind, result.c.value.desc(), result.c.key
    )):
        if kind == 'page':
            ids.append(pid)
        elif kind == 'total':
            count = value
        else:
            facets_out[kind].append({'key': key, 'count': value})
    ids.reverse()  # Facets use descending counts, page positions run upwards.
    return ids, count
