import httpx
import pytest

from app.core.config import settings
from app.services import embedding_service, rerank_service


@pytest.mark.parametrize("role,send_title", [("document", True), ("document", False), ("query", True)])
def test_embedding_request(monkeypatch, role, send_title):
    monkeypatch.setattr(settings, "embedding_model", "custom/model")
    monkeypatch.setattr(settings, "embedding_send_title", send_title)
    monkeypatch.setattr(settings, "embedding_api_key", "test")
    monkeypatch.setattr(settings, "embedding_dimension", 2)

    def post(client, url, *, json, headers):
        assert url.endswith("/v1/embeddings")
        assert headers == {"Authorization": "Bearer test"}
        expected = {"input": ["text"], "input_type": role, "model": "custom/model"}
        if role == "document" and send_title:
            expected["title"] = "title"
        assert json == expected
        return httpx.Response(200, json={"model": "custom/model", "data": [{"index": 0, "embedding": [3, 4]}]})

    monkeypatch.setattr(httpx.Client, "post", post)
    assert embedding_service.embed_texts(["text"], input_type=role, title="title", retries=0) == [[3, 4]]


def test_texts_per_http_request(monkeypatch):
    monkeypatch.setattr(settings, 'embedding_texts_per_request', 2)
    calls = []

    def post(texts, *args):
        calls.append(list(texts))
        return [[1.0] * settings.embedding_dimension for _ in texts]

    monkeypatch.setattr(embedding_service, '_post_batch', post)
    embedding_service.embed_texts(['a', 'b', 'c'])
    assert calls == [['a', 'b'], ['c']]


def test_rerank_top_n_keeps_original_index(monkeypatch):
    monkeypatch.setattr(settings, "rerank_enabled", True)
    monkeypatch.setattr(settings, "rerank_model", "custom/ranker")
    monkeypatch.setattr(settings, "rerank_api_key", "test")

    def post(url, *, json, headers, timeout):
        assert url.endswith("/v1/rerank")
        assert json["model"] == "custom/ranker"
        assert headers == {"Authorization": "Bearer test"}
        return httpx.Response(200, request=httpx.Request("POST", url), json={"results": [{"index": 1, "score": 5}]})

    monkeypatch.setattr(httpx, "post", post)
    assert rerank_service.rerank_texts("q", ["a", "b"], 1) == [rerank_service.RerankScore(1, 5)]
