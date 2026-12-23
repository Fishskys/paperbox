"""Build or query disposable indexes in a trusted benchmark_local_search snapshot."""

import argparse
import json
import os
import resource
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import numpy as np

from scripts.benchmark_local_search import tokenize


def build_text(root):
    import tantivy

    path = root / "tantivy"
    path.mkdir()
    builder = tantivy.SchemaBuilder()
    builder.add_unsigned_field("row", fast=True)
    for name in ("title", "body"):
        builder.add_text_field(name, tokenizer_name="whitespace", index_option="freq")
    schema = builder.build()
    index = tantivy.Index(schema, path=str(path))
    writer = index.writer(heap_size=64000000, num_threads=2)
    with closing(
        sqlite3.connect((root / "search.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        rows = db.execute("SELECT title, body FROM chunks ORDER BY rowid")
        for row, (title, body) in enumerate(rows):
            writer.add_document(
                tantivy.Document.from_dict(
                    {"row": row, "title": title, "body": body}, schema
                )
            )
    writer.commit()
    writer.wait_merging_threads()
    return sum(p.stat().st_size for p in path.iterdir() if p.is_file())


def build_vector(root, count, dimension):
    import faiss

    matrix = np.memmap(
        root / "vectors", mode="r", dtype=np.float32, shape=(count, dimension)
    )
    faiss.omp_set_num_threads(4)
    cells = min(256, max(1, count // 64))
    index = faiss.IndexIVFScalarQuantizer(
        faiss.IndexFlatL2(dimension),
        dimension,
        cells,
        faiss.ScalarQuantizer.QT_8bit,
        faiss.METRIC_L2,
    )
    index.cp.niter = 8
    sample = np.random.default_rng(42).choice(
        count, min(count, cells * 64), replace=False
    )
    index.train(matrix[sample])
    for offset in range(0, count, 4096):
        index.add(matrix[offset : offset + 4096])
    path = root / "ivf.faiss"
    faiss.write_index(index, str(path))
    return path.stat().st_size


def top_papers(fetch, papers, names):
    limit = min(100, len(papers))
    while True:
        rows = fetch(limit)
        ranking = list(dict.fromkeys(names[papers[i]] for i in rows if i >= 0))
        if (
            len(ranking) >= 10
            or len(rows) < limit
            or limit == len(papers)
            or rows[-1] < 0
        ):
            return ranking[:10]
        limit = min(limit * 2, len(papers))


def text_search(root, papers, names):
    import tantivy

    index = tantivy.Index.open(str(root / "tantivy"))
    searcher = index.searcher()
    if searcher.num_docs != len(papers):
        raise ValueError("incomplete text index")

    def search(text):
        tokens = list(dict.fromkeys(tokenize(text).split()))
        if not tokens:
            return []
        query = index.parse_query(
            " ".join(tokens), ["title", "body"], field_boosts={"title": 2.0}
        )

        def fetch(limit):
            hits = searcher.search(query, limit=limit, count=False).hits
            return searcher.fast_field_values("row", [addr for _, addr in hits])

        return top_papers(fetch, papers, names)

    return search


def overlap(expected, actual):
    return sum(
        len(set(a).intersection(b)) for a, b in zip(expected, actual, strict=True)
    )


def refine(fd, rows, query):
    # Read only the candidates, without mapping every touched page into process RSS.
    valid = rows[rows >= 0]
    size = query.nbytes
    data = b"".join(os.pread(fd, size, int(row) * size) for row in valid)
    matrix = np.frombuffer(data, dtype=np.float32).reshape(len(valid), query.size)
    delta = matrix - query
    return valid[np.argsort(np.einsum("ij,ij->i", delta, delta))]


def peak():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def measure(label, search, queries, expected, repeat):
    times = []
    common = returned = 0
    for _ in range(repeat):
        results = []
        for query in queries:
            start = time.perf_counter()
            results.append(search(query))
            times.append((time.perf_counter() - start) * 1000)
        common += overlap(expected, results)
        returned += sum(map(len, results))
    print(
        json.dumps(
            {
                "engine": label,
                "samples": len(times),
                "p50_p95_ms": np.percentile(times, [50, 95]).round(3).tolist(),
                "common": common,
                "expected": sum(map(len, expected)) * repeat,
                "returned": returned,
                "peak_rss_mib": peak(),
            }
        ),
        flush=True,
    )


def run(root, engine, build, repeat):
    info = json.loads((root / "ready.json").read_text())
    if build:
        start = time.perf_counter()
        size = (
            build_text(root)
            if engine == "text"
            else build_vector(root, info["count"], info["dimension"])
        )
        print(
            json.dumps(
                {
                    "engine": engine,
                    "build_s": round(time.perf_counter() - start, 2),
                    "index_mib": round(size / 2**20, 2),
                    "peak_rss_mib": peak(),
                }
            )
        )
        return
    ref = json.loads((root / "reference.json").read_text())
    papers = np.load(root / "papers.npy")
    if len(papers) != info["count"]:
        raise ValueError("incomplete paper map")
    names = ref["names"]
    if engine == "text":
        measure(
            "tantivy",
            text_search(root, papers, names),
            ref["queries"],
            ref["keyword"],
            repeat,
        )
        return

    import faiss

    faiss.omp_set_num_threads(1)
    index = faiss.read_index(str(root / "ivf.faiss"))
    if index.ntotal != len(papers) or index.d != info["dimension"]:
        raise ValueError("incomplete vector index")
    vectors = np.asarray(ref["vectors"], dtype=np.float32)
    expected = ref["semantic"]
    print(
        json.dumps(
            {
                "os_common": overlap(expected, ref["ann"]),
                "expected": sum(map(len, expected)),
            }
        )
    )

    with (root / "vectors").open("rb") as raw:

        def search(query, *, exact=False):
            def fetch(limit):
                rows = index.search(query[None, :], limit)[1][0]
                return refine(raw.fileno(), rows, query) if exact else rows

            return top_papers(fetch, papers, names)

        for probes in (4, 8, 16, 32, 64, 128, 256):
            index.nprobe = min(probes, index.nlist)
            label = f"ivf-sq8-{index.nprobe}"
            measure(label, search, vectors, expected, repeat)
            measure(
                label + "-fp32",
                lambda q: search(q, exact=True),
                vectors,
                expected,
                repeat,
            )
            if index.nprobe == index.nlist:
                break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("engine", choices=["text", "vector"])
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--repeat", type=int, default=2)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("repeat must be positive")
    run(args.snapshot.resolve(), args.engine, args.build, args.repeat)
