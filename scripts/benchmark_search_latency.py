"""Read-only WebUI-style retrieval benchmark; no search-log writes or cache flushes."""

import argparse
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from statistics import median
from threading import Barrier, Lock
from time import perf_counter

from app.search.opensearch import get_client
from app.services.search_service import search_papers


class Probe:
    def __init__(self):
        self.client = get_client()
        self.lock = Lock()
        self.times = []

    def search(self, **kwargs):
        start = perf_counter()
        response = self.client.search(**kwargs)
        with self.lock:
            self.times.append((perf_counter() - start) * 1000)
        return response


def measure(query, workers, rerank):
    probe = Probe()
    barrier = Barrier(workers)

    def run():
        barrier.wait(timeout=10)
        start = perf_counter()
        telemetry = {}
        outcome = search_papers(query, backend="native", recall_k=10, client=probe,
                                rerank=rerank, telemetry=telemetry)
        if rerank and not telemetry.get("reranked"):
            raise RuntimeError("rerank did not run")
        return (perf_counter() - start) * 1000, outcome

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(run) for _ in range(workers)]
        samples = [f.result() for f in futures]
    result = samples[0][1]
    if not result.results or any(value != result for _, value in samples):
        raise RuntimeError("empty or inconsistent concurrent results")
    return result, {
        "median_ms": round(median(t for t, _ in samples), 2),
        "max_ms": round(max(t for t, _ in samples), 2),
        "engine_calls": len(probe.times),
        "engine_median_ms": round(median(probe.times), 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queries", nargs="+")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--rerank", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.workers <= 16:
        parser.error("workers must be 1..16")
    logging.getLogger().setLevel(logging.WARNING)
    for i, query in enumerate(args.queries):
        expected = None
        for phase, workers in [("first", 1), ("repeat", 1), ("concurrent", args.workers)]:
            result, metrics = measure(query, workers, args.rerank)
            if expected is not None and result != expected:
                raise RuntimeError("results changed between phases")
            expected = result
            print(json.dumps(dict(query_index=i, phase=phase, workers=workers, **metrics)), flush=True)


if __name__ == "__main__":
    main()
