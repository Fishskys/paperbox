"""Embedding service client (MVP-SPEC section 7).

The worker talks to the standalone embedding server (``EMBEDDING_URL``) which
exposes ``POST /v1/embeddings`` with a model and an input list. Every vector is
validated against ``EMBEDDING_DIMENSION`` before it reaches PostgreSQL or
OpenSearch.

This module also owns the startup three-way dimension check (``2026-10-07``):
``check_dimension_consistency`` compares the container's measured output width
against ``EMBEDDING_DIMENSION`` and against the live index mapping, so a
misconfigured deployment fails at startup instead of at the first embed batch.
"""

from __future__ import annotations

import time
from array import array
from collections import OrderedDict
from collections.abc import Sequence
from concurrent.futures import Future
from hashlib import sha256
from threading import Lock

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.services.inference_http import auth_headers, model_path

logger = get_logger(__name__)

EMBED_PATH = "/v1/embeddings"


class EmbeddingError(RuntimeError):
    """Raised when the embedding server cannot produce valid vectors."""


def _endpoint() -> str:
    base = settings.embedding_url.rstrip("/")
    return f"{base}{EMBED_PATH}"


def _post_batch(texts: Sequence[str], timeout: float, input_type: str | None = None,
                title: str | None = None) -> list[list[float]]:
    payload: dict[str, object] = {"input": list(texts), "model": settings.embedding_model}
    # 角色提示（仿 Cohere/Voyage input_type）：服务端据此套用模型检索前缀。
    # 传 "query"/"document"；传 None 则不加前缀（保持旧行为）。
    if input_type:
        payload["input_type"] = input_type
    if settings.embedding_send_title and input_type == "document" and title:
        payload["title"] = title
    with httpx.Client(timeout=timeout) as client:
        response = client.post(_endpoint(), json=payload, headers=auth_headers(settings.embedding_api_key))
    if response.status_code >= 400:
        raise EmbeddingError(
            f"embedding server returned HTTP {response.status_code}: {response.text[:300]}"
        )
    try:
        data = response.json()
    except ValueError as exc:
        raise EmbeddingError("embedding server returned a non-JSON body") from exc
    if not isinstance(data, dict):
        raise EmbeddingError("embedding server returned a non-object body")
    embeddings = data.get("data")
    if data.get("model") != settings.embedding_model or not isinstance(embeddings, list):
        raise EmbeddingError("unexpected embedding model or missing data")
    vectors: list[list[float]] = []
    for index, item in enumerate(embeddings):
        if not isinstance(item, dict) or item.get("index") != index:
            raise EmbeddingError("unexpected embedding index")
        vector = item.get("embedding")
        if not isinstance(vector, (list, tuple)) or not vector:
            raise EmbeddingError(f"embedding #{index} is not a non-empty vector")
        vectors.append([float(value) for value in vector])
    return vectors


def validate_dimension(vectors: Sequence[Sequence[float]], expected: int | None = None) -> None:
    """Raise :class:`EmbeddingError` unless every vector has ``expected`` dims."""
    dimension = expected or settings.embedding_dimension
    for index, vector in enumerate(vectors):
        if len(vector) != dimension:
            raise EmbeddingError(
                f"embedding #{index} has dimension {len(vector)}, expected {dimension}"
            )


def embed_texts(
    texts: Sequence[str],
    batch_size: int | None = None,
    retries: int | None = None,
    input_type: str = "document",
    title: str | None = None,
) -> list[list[float]]:
    """Embed ``texts`` in batches, retrying transient failures with backoff.

    Args:
        texts: raw strings; empty strings are sent as-is because the number of
            returned vectors must line up one-to-one with the input.
        batch_size: number of texts per HTTP request (default 32 from spec,
            overridable through ``EMBEDDING_BATCH_SIZE``).
        retries: extra attempts per batch after the first failure (default 2).
        input_type: retrieval role passed to the embedding server so it can
            apply the model's asymmetric prefix ("query" for search queries,
            "document" for indexed chunks). Defaults to "document": every
            corpus/index call site embeds documents. Pass "query" for queries.
        title: optional document title forwarded to the server for the
            ``{title}`` slot of the document prefix (EG2 recommends it). Only
            meaningful when every text in the batch shares that title.

    Returns:
        One vector per input text, already dimension-checked.
    """
    items = list(texts)
    if not items:
        return []

    if batch_size is None:
        batch_size = settings.embedding_batch_size or 32
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")
    if retries is None:
        retries = settings.embedding_max_retries
    retries = max(0, int(retries))

    timeout = settings.embedding_timeout
    vectors: list[list[float]] = []
    for start in range(0, len(items), batch_size):
        batch = items[start : start + batch_size]
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                produced = _post_batch(batch, timeout, input_type, title)
                if len(produced) != len(batch):
                    raise EmbeddingError(
                        f"embedding server returned {len(produced)} vectors for "
                        f"{len(batch)} texts"
                    )
                validate_dimension(produced)
                vectors.extend(produced)
                break
            except Exception as exc:
                last_error = exc
                if attempt >= retries:
                    raise EmbeddingError(
                        f"embedding failed for batch at offset {start} after "
                        f"{attempt + 1} attempts: {exc}"
                    ) from exc
                delay = 0.5 * (2**attempt)
                logger.warning(
                    "embedding batch failed, retrying",
                    extra={
                        "extra_fields": {
                            "offset": start,
                            "attempt": attempt + 1,
                            "delay_s": delay,
                            "error": str(exc),
                        }
                    },
                )
                time.sleep(delay)
        if last_error is not None and len(vectors) < min(start + batch_size, len(items)):
            raise EmbeddingError(f"embedding batch at offset {start} produced no vectors")
    return vectors


_cache_lock = Lock()
_QueryKey = tuple[str, str, int, bytes]
_vectors: OrderedDict[_QueryKey, array] = OrderedDict()
_pending: dict[_QueryKey, Future[array]] = {}


def embed_text(text: str, input_type: str = "query", title: str | None = None) -> list[float]:
    """Convenience wrapper for a single text (used by semantic search).

    ``input_type`` defaults to "query" because the only callers are search
    queries; corpus indexing goes through :func:`embed_texts` ("document").
    """
    capacity = settings.query_vector_cache_size
    if not capacity or input_type != 'query' or title is not None:
        return embed_texts([text], input_type=input_type, title=title)[0]

    key = (_endpoint(), settings.embedding_model, settings.embedding_dimension,
           sha256(text.encode()).digest())
    with _cache_lock:
        if key in _vectors:
            _vectors.move_to_end(key)
            return _vectors[key].tolist()
        future = _pending.get(key)
        leader = future is None
        if future is None:
            future = _pending[key] = Future()
    if not leader:
        return future.result().tolist()

    # Never hold the cache lock across inference; unrelated queries can progress.
    try:
        vector = array('d', embed_texts([text], input_type=input_type, title=title)[0])
        with _cache_lock:
            _vectors[key] = vector
            while len(_vectors) > capacity:
                _vectors.popitem(last=False)
    except BaseException as exc:
        future.set_exception(exc)
        raise
    else:
        future.set_result(vector)
        return vector.tolist()
    finally:
        with _cache_lock:
            del _pending[key]


def embedding_metadata() -> dict[str, object]:
    """Model/dimension pairs recorded on papers and chunks."""
    return {
        "embedding_model": settings.embedding_model,
        "embedding_dimension": settings.embedding_dimension,
    }


# --------------------------------------------------------------------------- #
# startup three-way dimension check (2026-10-07)
#
# The dimension used to be stated in three places that never talked: the
# container's model (its real output width), ``EMBEDDING_DIMENSION`` (what the
# app validates against) and the live index mapping (what ``knn_vector`` was
# built for). A mismatch surfaced only as the first failed embed batch, or --
# worse -- as a silently degraded kNN search. The check runs once at startup
# (``app.main`` lifespan): a *verified* mismatch stops the process, an
# unreachable piece only warns (the app may legitimately start before its
# containers, and ``validate_dimension`` still guards every write).
# --------------------------------------------------------------------------- #

#: HTTP timeout for the model metadata probe.
STARTUP_PROBE_TIMEOUT = 5.0


def container_dimension(timeout: float = STARTUP_PROBE_TIMEOUT) -> int | None:
    """The embedding model's output dimension, or ``None`` if unknown.

    Prefer the loaded model's width, otherwise use its catalog width. Every failure --
    connection refused, timeout, non-200, unexpected body -- is a warning and
    ``None``: "cannot verify", never a mismatch.
    """
    url = settings.embedding_url.rstrip("/") + model_path(settings.embedding_model)
    try:
        response = httpx.get(url, timeout=timeout, headers=auth_headers(settings.embedding_api_key))
    except Exception as exc:  # noqa: BLE001 - unreachable is a warning, not a crash
        logger.warning(
            "embedding container not reachable for the dimension check (%s): %s",
            url,
            exc,
        )
        return None
    if response.status_code != 200:
        logger.warning(
            "embedding container answered HTTP %s to the dimension check: %s",
            response.status_code,
            url,
        )
        return None
    try:
        body = response.json()
        if not isinstance(body, dict):
            return None
        dimension = body.get("dimension") or body.get("dimension_configured")
    except ValueError:
        logger.warning("embedding container returned non-JSON model metadata")
        return None
    if not isinstance(dimension, int):
        logger.warning(
            "embedding container has no measured dimension yet (model not loaded?)"
        )
        return None
    return dimension


def index_dimension(index: str | None = None) -> int | None:
    """The ``knn_vector`` dimension the live physical index was built for.

    ``None`` when the index does not exist yet (``ensure_index`` will create it
    from ``EMBEDDING_DIMENSION``), or when OpenSearch cannot be reached, or the
    mapping carries no ``embedding`` field -- all "cannot verify".
    """
    from app.search import opensearch  # local: keeps the client import lazy

    name = index or opensearch.INDEX
    try:
        client = opensearch.get_client()
        if not opensearch.index_exists(client, name):
            return None
        mapping = client.indices.get_mapping(index=name)
    except Exception as exc:  # noqa: BLE001 - unreachable is a warning, not a crash
        logger.warning(
            "OpenSearch not reachable for the dimension check (%s): %s",
            settings.opensearch_url,
            exc,
        )
        return None
    return opensearch.mapping_embedding_dimension(mapping)


def check_dimension_consistency() -> dict[str, int | None]:
    """Compare the three dimension statements; raise on a verified mismatch.

    Returns the small report that gets logged. Raises :class:`RuntimeError`
    only on a mismatch that was actually measured -- a deployment whose
    ``EMBEDDING_DIMENSION`` disagrees with its model or with its index cannot
    embed or search correctly, so it must not come up at all.
    """
    expected = settings.embedding_dimension
    container = container_dimension()
    live = index_dimension()
    if container is not None and container != expected:
        raise RuntimeError(
            f"EMBEDDING_DIMENSION={expected} but the embedding model "
            f"{settings.embedding_model!r} produces {container}-dim vectors. "
            "Fix EMBEDDING_DIMENSION (or deploy the model you meant), and note "
            "that every existing chunk was embedded with the old model: after "
            "a model switch the whole library must be re-embedded "
            "(scripts/reindex.py), whatever the dimension is."
        )
    if live is not None and live != expected:
        raise RuntimeError(
            f"EMBEDDING_DIMENSION={expected} but the live index "
            f"{settings.opensearch_index!r} was built for {live}-dim vectors. "
            "A knn_vector dimension cannot be changed in place: point "
            "OPENSEARCH_INDEX at a new index and re-embed every paper "
            "(scripts/reindex.py)."
        )
    logger.info(
        "embedding dimension check passed",
        extra={
            "extra_fields": {
                "expected": expected,
                "container": container,
                "index": live,
            }
        },
    )
    return {"expected": expected, "container": container, "index": live}


__all__ = [
    "EMBED_PATH",
    "EmbeddingError",
    "check_dimension_consistency",
    "container_dimension",
    "embed_text",
    "embed_texts",
    "embedding_metadata",
    "index_dimension",
    "validate_dimension",
]
