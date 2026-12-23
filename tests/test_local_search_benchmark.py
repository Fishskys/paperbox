import sqlite3
from contextlib import closing
from unittest.mock import Mock

import numpy as np
import pytest

from scripts.benchmark_local_search import (
    build,
    check_scale,
    keyword,
    remote_ids,
    semantic,
)
from scripts.benchmark_search_indexes import (
    build_text,
    build_vector,
    refine,
    text_search,
    top_papers,
)


def test_unit_and_raw_must_not_mix():
    check_scale(np.array([4, 9]), [[2, 3]])
    check_scale(np.array([1, 1]), [[0.6, 0.8]])
    for norms, query in [([1, 4], [1, 0]), ([4], [1, 0]), ([1], [2, 3]), ([0], [0, 0])]:
        with pytest.raises(ValueError):
            check_scale(np.array(norms), [query])


@pytest.mark.parametrize("docvalues", [True, False])
def test_fetch_ids_preserves_order_and_rejects_partial_results(docvalues):
    client = Mock()
    response = {
        "timed_out": False,
        "_shards": {"failed": 0},
        "hits": {
            "hits": [
                {"fields": {"paper_id": [p]}}
                if docvalues
                else {"_source": {"paper_id": p}}
                for p in ["b", "a"]
            ]
        },
    }
    client.search.return_value = response
    assert remote_ids(client, "idx", {}, docvalues=docvalues) == ["b", "a"]
    assert ("docvalue_fields" in client.search.call_args.kwargs["body"]) == docvalues
    response["_shards"]["failed"] = 1
    with pytest.raises(RuntimeError, match="partial"):
        remote_ids(client, "idx", {}, docvalues=docvalues)


def test_snapshot(tmp_path):
    rows = [
        {
            "paper_id": paper,
            "title": "ADC",
            "text": "低功耗",
            "embedding": vector,
            "embedding_model": "m",
        }
        for paper, vector in [("a", [1, 2]), ("a", [1, 1]), ("b", [2, 4])]
    ]
    assert build(tmp_path, rows, 2, "m") == 3
    with closing(sqlite3.connect(tmp_path / "search.db")) as db:
        assert keyword(db, "低功耗") == ["a", "b"]
        assert keyword(db, "ADC") == ["a", "b"]
        assert keyword(db, "***") == []
    matrix = np.memmap(tmp_path / "vectors", mode="r", dtype=np.float32, shape=(3, 2))
    norms = np.sum(matrix**2, axis=1)
    assert semantic(matrix, norms, np.array([0, 0, 1]), [1, 1]).tolist() == [0, 1]


def test_invalid_vector(tmp_path):
    with pytest.raises(ValueError, match="incompatible"):
        build(tmp_path, [{"embedding": [0]}], 2, "m")


def test_expand_duplicate_chunks_and_ignore_padding():
    names = list("abcdefghijk")
    papers = [0] * 100 + list(range(1, 11))
    assert top_papers(lambda n: range(n), papers, names) == names[:10]
    assert top_papers(lambda n: [101, 0, -1], papers, names) == ["c", "a"]
    assert top_papers(lambda n: [], papers, names) == []


def test_refine_candidates(tmp_path):
    path = tmp_path / "vectors"
    np.array([[1, 1], [4, 4], [2, 2]], dtype=np.float32).tofile(path)
    query = np.array([2, 2], dtype=np.float32)
    with path.open("rb") as f:
        assert refine(f.fileno(), np.array([1, 2, 0, -1]), query).tolist() == [2, 0, 1]
        assert not refine(f.fileno(), np.array([-1]), query).size


def test_local_indexes(tmp_path):
    pytest.importorskip("tantivy")
    faiss = pytest.importorskip("faiss")
    rows = [
        {
            "paper_id": str(i),
            "title": "ADC",
            "text": "低功耗" if i == 4 else "noise",
            "embedding": [i + 1, 1],
            "embedding_model": "m",
        }
        for i in range(64)
    ]
    build(tmp_path, rows, 2, "m")
    assert build_text(tmp_path) > 0
    search = text_search(tmp_path, range(64), list(map(str, range(64))))
    assert search("低功耗") == ["4"]
    assert len(search("ADC")) == 10
    assert search("absent") == []
    assert search("***") == []
    assert build_vector(tmp_path, 64, 2) > 0
    index = faiss.read_index(str(tmp_path / "ivf.faiss"))
    assert index.search(np.array([[5, 1]], dtype=np.float32), 1)[1].item() == 4
