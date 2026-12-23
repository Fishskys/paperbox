"""Read-only OpenSearch comparison against a disposable local SSD snapshot."""

import argparse
import json
import re
import resource
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

import numpy as np


def tokenize(text):
    words = []
    for part in re.findall(r"[一-鿿]+|[a-z0-9]+", text.lower()):
        if part[0] >= "一" and len(part) > 1:
            words.extend(part[i : i + 2] for i in range(len(part) - 1))
        else:
            words.append(part)
    return " ".join(words)


def build(root, sources, dimension, model):
    with (
        closing(sqlite3.connect(root / "search.db")) as db,
        (root / "vectors").open("xb") as out,
    ):
        db.execute(
            "CREATE VIRTUAL TABLE chunks USING fts5(paper UNINDEXED, title, body)"
        )
        count = 0
        for row in sources:
            vector = np.asarray(row["embedding"], dtype=np.float32)
            if (
                vector.shape != (dimension,)
                or not np.isfinite(vector).all()
                or row["embedding_model"] != model
            ):
                raise ValueError("incompatible vector or model")
            out.write(vector.tobytes())
            db.execute(
                "INSERT INTO chunks VALUES (?,?,?)",
                (
                    row["paper_id"],
                    tokenize(row.get("title") or ""),
                    tokenize(row["text"]),
                ),
            )
            count += 1
            if count % 10000 == 0:
                db.commit()
                print(json.dumps({"indexed": count}), flush=True)
        db.commit()
    return count


def export():
    from opensearchpy.helpers import scan

    from app.core.config import settings
    from app.search.opensearch import ALIAS, alias_targets, get_client

    started = time.perf_counter()
    client = get_client()
    (index,) = alias_targets(client, ALIAS)
    total = client.count(index=index)["count"]
    with tempfile.TemporaryDirectory(
        dir="/tmp", prefix="paperbox-search-", delete=False
    ) as directory:
        root = Path(directory)
        print(directory, flush=True)
        fields = ["paper_id", "title", "text", "embedding", "embedding_model"]
        with closing(
            scan(client, index=index, query={"_source": fields}, size=256)
        ) as hits:
            n = build(
                root,
                (hit["_source"] for hit in hits),
                settings.embedding_dimension,
                settings.embedding_model,
            )
        if not total or total != n:
            raise ValueError("incomplete snapshot")
        info = {
            "index": index,
            "count": n,
            "dimension": settings.embedding_dimension,
            "model": settings.embedding_model,
            "build_s": round(time.perf_counter() - started, 2),
        }
        (root / "ready.json").write_text(json.dumps(info))
        print(json.dumps(info))


def keyword(db, query):
    tokens = tokenize(query).split()
    if not tokens:
        return []
    match = " OR ".join(f'"{t}"' for t in dict.fromkeys(tokens))
    return [
        row[0]
        for row in db.execute(
            "SELECT paper FROM chunks WHERE chunks MATCH ? AND rank MATCH 'bm25(0,2,1)' "
            "GROUP BY paper ORDER BY min(rank), paper LIMIT 10",
            (match,),
        )
    ]


def semantic(matrix, norms, papers, query):
    # Squared L2 without a second matrix-sized allocation. Query norm is constant.
    distances = norms - 2 * (matrix @ np.asarray(query, dtype=np.float32))
    best = np.full(papers.max() + 1, np.inf, dtype=np.float32)
    np.minimum.at(best, papers, distances)
    return np.argsort(best)[:10]


def check_scale(norms, vectors):
    if not np.isfinite(norms).all() or np.any(norms <= 0):
        raise ValueError("invalid snapshot vector norms")
    query_norms = np.linalg.norm(vectors, axis=1)
    if not np.isfinite(query_norms).all() or np.any(query_norms <= 0):
        raise ValueError("invalid query vector norms")
    unit = np.isclose(norms, 1, atol=1e-4)
    if unit.any() != unit.all() or not np.all(
        np.isclose(query_norms, 1, atol=1e-4) == unit.all()
    ):
        raise ValueError(
            "inconsistent unit normalization; rebuild the index before comparing"
        )


def remote_ids(client, index, clause, *, docvalues):
    body = {"size": 10, "collapse": {"field": "paper_id"}, "query": clause}
    if docvalues:
        body.update(_source=False, docvalue_fields=["paper_id"])
    else:
        body["_source"] = ["paper_id"]
    response = client.search(index=index, body=body)
    if response["timed_out"] or response["_shards"]["failed"]:
        raise RuntimeError("partial OpenSearch results")
    hits = response["hits"]["hits"]
    if docvalues:
        return [h["fields"]["paper_id"][0] for h in hits]
    return [h["_source"]["paper_id"] for h in hits]


def compare(root, repeat, *, evaluation=False):
    from app.core.config import settings
    from app.search.opensearch import ALIAS, alias_targets, get_client
    from app.services.embedding_service import embed_texts
    from scripts.eval import DEFAULT_LABELS, DEFAULT_QUERIES, load_labels, load_queries

    info = json.loads((root / "ready.json").read_text())
    client = get_client()
    if (
        info["model"] != settings.embedding_model
        or info["dimension"] != settings.embedding_dimension
        or list(alias_targets(client, ALIAS)) != [info["index"]]
        or client.count(index=info["index"])["count"] != info["count"]
    ):
        raise ValueError("model or index changed; rebuild")
    matrix = np.memmap(
        root / "vectors",
        dtype=np.float32,
        mode="r",
        shape=(info["count"], info["dimension"]),
    )
    norms = np.einsum("ij,ij->i", matrix, matrix)
    queries = [
        "SAR ADC",
        "phase noise",
        "time interleaved ADC",
        "analog layout",
        "模数转换器",
        "低功耗",
    ]
    if evaluation:
        queries = [row["query"] for row in load_queries(DEFAULT_QUERIES)]
    vectors = embed_texts(queries, input_type="query")
    check_scale(norms, vectors)
    with closing(
        sqlite3.connect((root / "search.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        ids = {}
        papers = np.fromiter(
            (
                ids.setdefault(p, len(ids))
                for (p,) in db.execute("SELECT paper FROM chunks ORDER BY rowid")
            ),
            dtype=np.int32,
        )
        names = list(ids)
        if len(papers) != len(matrix):
            raise ValueError("matrix and full-text rows differ")
        labels = (
            {p for group in load_labels(DEFAULT_LABELS).values() for p in group}
            if evaluation
            else set()
        )
        print(
            json.dumps(
                {
                    "papers": len(ids),
                    "labels_present": len(labels.intersection(ids)),
                    "labels_total": len(labels),
                    "matrix_mib": matrix.nbytes / 2**20,
                    "unit_vectors": bool(np.allclose(norms, 1, atol=1e-4)),
                }
            ),
            flush=True,
        )
        reference = {
            "queries": queries,
            "vectors": vectors,
            "names": names,
            "keyword": [],
            "semantic": [],
            "ann": [],
        }
        for mode in ("keyword", "semantic"):
            samples = []
            for iteration in range(repeat):
                for query, vector in zip(queries, vectors, strict=True):
                    clause = (
                        {"multi_match": {"query": query, "fields": ["title^2", "text"]}}
                        if mode == "keyword"
                        else {"knn": {"embedding": {"vector": vector, "k": 100}}}
                    )
                    # Alternate request order so neither fetch strategy always hits a warm query.
                    timings = {}
                    rankings = {}
                    first = bool(len(samples) % 2)
                    for docvalues in (first, not first):
                        t = time.perf_counter()
                        rankings[docvalues] = remote_ids(
                            client, info["index"], clause, docvalues=docvalues
                        )
                        timings[docvalues] = (time.perf_counter() - t) * 1000
                    remote = set(rankings[False])
                    u = time.perf_counter()
                    local = (
                        keyword(db, query)
                        if mode == "keyword"
                        else [names[i] for i in semantic(matrix, norms, papers, vector)]
                    )
                    v = time.perf_counter()
                    if iteration == 0:
                        if mode == "keyword":
                            reference[mode].append(rankings[True])
                        else:
                            reference[mode].append(local)
                            reference["ann"].append(rankings[True])
                    samples.append(
                        (
                            timings[False],
                            (v - u) * 1000,
                            len(remote.intersection(local)),
                            len(remote),
                            len(local),
                            timings[True],
                            int(rankings[False] != rankings[True]),
                        )
                    )
            print(
                json.dumps(
                    {
                        "mode": mode,
                        "samples": len(samples),
                        "os_local_p50_p95_ms": np.percentile(
                            np.array(samples)[:, :2], [50, 95], axis=0
                        )
                        .round(2)
                        .tolist(),
                        "common_os_local_totals": np.sum(samples, axis=0)[2:5].tolist(),
                        "docvalues_p50_p95_ms": np.percentile(
                            np.array(samples)[:, 5], [50, 95]
                        )
                        .round(2)
                        .tolist(),
                        "docvalues_order_mismatches": int(np.sum(samples, axis=0)[6]),
                        "peak_rss_mib": round(
                            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1
                        ),
                    }
                ),
                flush=True,
            )
        np.save(root / "papers.npy", papers)
        (root / "reference.json").write_text(json.dumps(reference))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--repeat", type=int, default=4)
    parser.add_argument("--evaluation", action="store_true")
    args = parser.parse_args()
    if args.repeat < 1 or (args.evaluation and not args.compare):
        parser.error("use a positive repeat count and --evaluation only with --compare")
    if args.compare:
        compare(args.compare.resolve(), args.repeat, evaluation=args.evaluation)
    else:
        export()
