from concurrent.futures import Future, ThreadPoolExecutor
from threading import Event

import pytest

from app.services import embedding_service as service
from app.services import inference_cache


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(service, "_vectors", inference_cache.InferenceCache())
    monkeypatch.setattr(service.settings, "query_vector_cache_size", 2)


def test_eviction_and_bypass(monkeypatch):
    calls = []

    def infer(texts, **kwargs):
        calls.extend(texts)
        return [[1.25]]

    monkeypatch.setattr(service, "embed_texts", infer)
    embed = service.embed_text
    embed("a")[0] = 0
    embed("b")
    assert embed("a") == [1.25]
    embed("c")
    embed("b")
    assert calls == list("abcb")
    monkeypatch.setattr(service.settings, "embedding_model", "other-model")
    embed("b")
    embed("b", "document")
    embed("b", title="title")
    monkeypatch.setattr(service.settings, "query_vector_cache_size", 0)
    embed("b")
    assert len(calls) == 8


@pytest.mark.parametrize("fail", [True, False])
def test_concurrent_inference(monkeypatch, fail):
    waiting = Event()
    calls = []

    class TrackedFuture(Future):
        def result(self, *args, **kwargs):
            waiting.set()
            return super().result(*args, **kwargs)

    def infer(texts, **kwargs):
        calls.extend(texts)
        assert waiting.wait(5)
        if fail and len(calls) == 1:
            raise service.EmbeddingError("unavailable")
        return [[0.5]]

    monkeypatch.setattr(inference_cache, "Future", TrackedFuture)
    monkeypatch.setattr(service, "embed_texts", infer)
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(service.embed_text, "same") for _ in range(2)]
        for job in jobs:
            if fail:
                with pytest.raises(service.EmbeddingError):
                    job.result()
            else:
                assert job.result() == [0.5]
    assert calls == ["same"]
    assert not service._vectors._pending
    assert service.embed_text("same") == [0.5]
    assert len(calls) == 1 + int(fail)


@pytest.mark.parametrize('value,width', [(0.5, 4), (0.1, 8)])
def test_lossless_storage(monkeypatch, value, width):
    monkeypatch.setattr(service, 'embed_texts', lambda *a, **kw: [[value]])
    assert service.embed_text('x') == service.embed_text('x') == [value]
    assert next(iter(service._vectors._values.values())).itemsize == width
