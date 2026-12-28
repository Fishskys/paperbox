"""Environment-driven configuration for paperbox.

All settings come from environment variables (see ``.env`` at the repository
root, which is git-ignored). Nothing is hard-coded: this machine runs the
infrastructure inside WSL2 (mirrored networking) while the app runs on Windows,
and the dependency ports are reachable through ``localhost`` as long as they are
allowed by the host firewall (see ``.env.example``).
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path
from typing import Literal

#: 进程时区（2026-10-10）：全栈统一 Asia/Shanghai，可用环境变量 ``TZ`` 覆盖。
#:
#: 为什么要在这里（导入期）定：日志里的时间、`.env` 里不带偏移的时间戳、以及
#: 会话内 ``datetime.now()`` 的语义都取决于进程时区，而宿主环境并不保证它 ——
#: 容器默认 UTC、WSL 与 Windows 各自的默认值也不同，同一份日志里出现两种偏移
#: 比完全没有时区更难查（真机上就发生过：`docker exec ... psql` 看到的比本地早
#: 8 小时，被当成"数据写错时间"排查了一轮）。
#:
#: 注意：这只改**解释与渲染**口径。数据库里 ``timestamptz`` 存的是绝对时刻，
#: 改 TZ 不动任何已存数据；接口返回的仍是带偏移的 ISO 串（UTC），浏览器自己转本地。
os.environ.setdefault("TZ", "Asia/Shanghai")
if hasattr(time, "tzset"):  # POSIX 有 tzset；Windows 交给系统时区
    time.tzset()

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core import runtime_config
from app.core.inference import EmbeddingProvider, Provider, select_provider

REPO_ROOT = Path(__file__).resolve().parents[2]


def _default_storage_path() -> Path:
    if sys.platform == 'win32':
        base = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local')
    else:
        base = Path.home() / '.local' / 'share'
    return base / 'paperbox' / 'storage'


#: Accepted values of ``PARSER_BACKEND``. ``docling`` is the new primary backend,
#: ``pypdf`` the degradation backend (and the default until the acceptance run).
PARSER_BACKENDS = frozenset({"pypdf", "pymupdf", "docling"})

#: Accepted values of ``SEARCH_BACKEND`` (plan section 7, M5). ``native`` = one ``hybrid``
#: request fused by the ``paperbox-rrf60`` search pipeline and collapsed to papers
#: (**deployed default**, ``app/search/native.py``); ``python`` = the two-leg
#: retriever whose legs are fused in-process. Both passed the M5 gate and the
#: python path is kept as the A/B baseline and the fallback. Only ``mode=hybrid``
#: is affected -- keyword/semantic are single-leg and always use the Python path.
SEARCH_BACKENDS = frozenset({"python", "native"})

#: Accepted values of ``MCP_TOOLSET``. Frozen at ``v1`` (docs/architecture/11-mcp-agent-interface.md
#: section 8): a breaking change to a tool schema ships as a new value, so a client
#: can pin the one it was written against.
MCP_TOOLSETS = frozenset({"v1"})

#: Accepted values of ``CHUNK_MODE``. Kept here rather than imported from
#: ``app.parsing.chunking``: that module imports ``app.core.logging``, which
#: imports this one, so the dependency has to point this way.
CHUNK_MODES = frozenset({"length", "semantic"})

#: Accepted values of ``AUTH_READ_ACCESS`` (plan D1/D8): whether the read
#: endpoints consult a credential (``key``) or answer anyone (``public``, the
#: default — the behaviour of the 2026-10-12 opening).
READ_ACCESS_PUBLIC = "public"
READ_ACCESS_KEY = "key"
READ_ACCESS_MODES = frozenset({READ_ACCESS_PUBLIC, READ_ACCESS_KEY})

#: ``EMBEDDING_HEALTH_MODE`` vocabulary: the probe speaks the container's own
#: endpoints, or an OpenAI-compatible ``/embeddings``.
EMBEDDING_HEALTH_CONTAINER = "container"
EMBEDDING_HEALTH_OPENAI = "openai_compatible"
EMBEDDING_HEALTH_MODES = frozenset({EMBEDDING_HEALTH_CONTAINER, EMBEDDING_HEALTH_OPENAI})


class Settings(BaseSettings):
    """Typed view over the process environment."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        hide_input_in_errors=True,
        extra="ignore",
    )

    # --- application ---
    app_name: str = "paperbox"
    app_env: str = Field(default="local", alias="APP_ENV")
    metadata_sync_interval_s: float = Field(default=5, gt=0, alias="METADATA_SYNC_INTERVAL_S")
    metadata_sync_batch_size: int = Field(default=20, ge=1, le=200, alias="METADATA_SYNC_BATCH_SIZE")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_file: str = Field(default="logs/app/paperbox.log", alias="LOG_FILE")
    log_max_bytes: int = Field(default=50 * 1024 * 1024, ge=1024, alias="LOG_MAX_BYTES")
    log_backup_count: int = Field(default=5, ge=1, le=100, alias="LOG_BACKUP_COUNT")
    system_container_runtime: str = Field(default="auto", pattern="^(auto|podman|docker|disabled)$", alias="SYSTEM_CONTAINER_RUNTIME")
    system_container_names: dict[str, str] = Field(default_factory=lambda: {
        "postgres": "paperbox-postgres", "opensearch": "paperbox-opensearch",
        "minio": "paperbox-minio", "docling": "paperbox-docling",
    }, alias="SYSTEM_CONTAINER_NAMES")
    system_metrics_timeout_s: float = Field(default=3, ge=0.1, le=10, alias="SYSTEM_METRICS_TIMEOUT_S")
    system_log_scan_bytes: int = Field(default=8 * 1024 * 1024, ge=1024, le=64 * 1024 * 1024, alias="SYSTEM_LOG_SCAN_BYTES")
    cleanup_auto_enabled: bool = Field(default=False, alias="CLEANUP_AUTO_ENABLED")
    trash_retention_days: int = Field(default=30, ge=1, le=3650, alias="TRASH_RETENTION_DAYS")
    cleanup_interval_s: int = Field(default=3600, ge=60, alias="CLEANUP_INTERVAL_S")
    cleanup_preview_hours: int = Field(default=24, ge=1, le=168, alias="CLEANUP_PREVIEW_HOURS")
    cleanup_batch_size: int = Field(default=100, ge=1, le=1000, alias="CLEANUP_BATCH_SIZE")
    cleanup_scan_limit: int = Field(default=20000, ge=100, le=1000000, alias="CLEANUP_SCAN_LIMIT")
    cleanup_log_days: int = Field(default=30, ge=1, alias="CLEANUP_LOG_DAYS")
    cleanup_search_days: int = Field(default=90, ge=1, alias="CLEANUP_SEARCH_DAYS")
    cleanup_job_days: int = Field(default=90, ge=7, alias="CLEANUP_JOB_DAYS")
    cleanup_failed_job_days: int = Field(default=180, ge=7, alias="CLEANUP_FAILED_JOB_DAYS")
    cleanup_cache_days: int = Field(default=30, ge=1, alias="CLEANUP_CACHE_DAYS")
    cleanup_figure_days: int = Field(default=180, ge=7, alias="CLEANUP_FIGURE_DAYS")

    # --- PostgreSQL (fact source for paper metadata) ---
    postgres_dsn: str = Field(
        default="postgresql+psycopg://postgres:postgres@127.0.0.1:5432/paperbox",
        alias="POSTGRES_DSN",
    )
    postgres_host: str = Field(default="127.0.0.1", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, alias="POSTGRES_PORT")
    postgres_user: str = Field(default="postgres", alias="POSTGRES_USER")
    postgres_password: str = Field(default="postgres", alias="POSTGRES_PASSWORD")
    postgres_db: str = Field(default="paperbox", alias="POSTGRES_DB")

    # --- OpenSearch (full-text + vector index) ---
    opensearch_url: str = Field(default="http://127.0.0.1:9200", alias="OPENSEARCH_URL")
    # `.env` 是唯一真源（见 `UserManual.md` 应用配置章）；这里的默认值只是没配 .env 时的兜底，
    # 必须跟着当前物理索引走 —— v1/v2 已于 2026-09-30 drop。
    opensearch_index: str = Field(default="paper_chunks_v3", alias="OPENSEARCH_INDEX")
    opensearch_alias: str = Field(default="paper_chunks_current", alias="OPENSEARCH_ALIAS")

    storage_backend: Literal['local', 'minio'] | None = Field(default=None, alias='STORAGE_BACKEND')
    storage_local_path: Path = Field(default_factory=_default_storage_path, alias='STORAGE_LOCAL_PATH')

    @property
    def local_storage(self) -> bool:
        if self.storage_backend:
            return self.storage_backend == 'local'
        # Existing .env files predate the selector. Never silently change their store.
        return not self.model_fields_set.intersection({'minio_endpoint', 'minio_access_key', 'minio_secret_key'})

    # --- Legacy object storage ---
    minio_endpoint: str = Field(default="127.0.0.1:9000", alias="MINIO_ENDPOINT")
    minio_access_key: str = Field(default="minioadmin", alias="MINIO_ACCESS_KEY")
    minio_secret_key: str = Field(default="minioadmin", alias="MINIO_SECRET_KEY")
    minio_secure: bool = Field(default=False, alias="MINIO_SECURE")
    minio_bucket: str = Field(default="paperbox", alias="MINIO_BUCKET")

    # --- Inference service ---
    embedding_providers: list[EmbeddingProvider] = Field(default_factory=list, alias="EMBEDDING_PROVIDERS")
    embedding_provider: str = Field(default="", alias="EMBEDDING_PROVIDER")
    embedding_url: str = Field(default="", alias="EMBEDDING_URL")
    embedding_model: str = Field(default="", alias="EMBEDDING_MODEL", pattern=r"^\S*$")
    embedding_dimension: int | None = Field(default=None, alias="EMBEDDING_DIMENSION", gt=0)
    embedding_send_title: bool = Field(default=True, alias="EMBEDDING_SEND_TITLE")
    embedding_texts_per_request: int = Field(default=16, alias="EMBEDDING_TEXTS_PER_REQUEST")
    query_vector_cache_size: int = Field(default=256, ge=0, le=4096, alias="QUERY_VECTOR_CACHE_SIZE")
    catalog_snapshot_mb: int = Field(default=24, ge=0, alias="CATALOG_SNAPSHOT_MB")
    #: Per-batch HTTP timeout includes any server-side queueing.
    embedding_timeout: float = Field(default=300.0, alias="EMBEDDING_TIMEOUT")
    embedding_max_retries: int = Field(default=2, alias="EMBEDDING_MAX_RETRIES")
    #: Which contract the **probe** speaks (``container`` | ``openai_compatible``).
    embedding_health_mode: str = Field(
        default=EMBEDDING_HEALTH_CONTAINER, alias="EMBEDDING_HEALTH_MODE"
    )
    embedding_api_key: str = Field(default="", alias="EMBEDDING_API_KEY", repr=False, exclude=True)

    # --- HTTP API ---
    paper_api_key: str = Field(default="change-me", alias="PAPER_API_KEY")
    paper_api_host: str = Field(default="0.0.0.0", alias="PAPER_API_HOST")
    paper_api_port: int = Field(default=8077, alias="PAPER_API_PORT")
    #: Master auth switch, all-on/all-off (plan: 2026-10-05_145619-api-auth-keys-roles
    #: section 3 D1): governs REST ``/api/*`` and ``/mcp`` alike. Off (default) = every caller
    #: is an anonymous admin; on = both surfaces require a bearer key from
    #: ``api_keys`` (or the environment bootstrap keys). ``MCP_ENABLED`` still decides
    #: whether ``/mcp`` exists at all.
    auth_enabled: bool = Field(default=False, alias="AUTH_ENABLED")
    #: Read-door policy (plan D1/D8), the one knob that moves the read surface:
    #: ``public`` (default) = a read endpoint never consults the credential, and a
    #: caller without one is the anonymous **read** identity; ``key`` = reads need a
    #: ``read`` key like writes need ``write``. The write and admin surfaces do not
    #: depend on it at all — they follow ``AUTH_ENABLED`` alone (plan D2). While the
    #: master switch is off the value has nothing to act on; that combination is
    #: legitimate and deliberately silent (plan D7).
    auth_read_access: str = Field(default="public", alias="AUTH_READ_ACCESS")

    # --- rerank (SPEC-P1 section D2) ---
    rerank_providers: list[Provider] = Field(default_factory=list, alias="RERANK_PROVIDERS")
    rerank_provider: str = Field(default="", alias="RERANK_PROVIDER")
    #: Enable cross-encoder reranking.
    rerank_enabled: bool = Field(default=False, alias="RERANK_ENABLED")
    rerank_model: str = Field(default="", alias="RERANK_MODEL", pattern=r"^\S*$")
    rerank_api_key: str = Field(default="", alias="RERANK_API_KEY", repr=False, exclude=True)
    rerank_url: str = Field(default="", alias="RERANK_URL")
    rerank_timeout: float = Field(default=60.0, alias="RERANK_TIMEOUT")
    rerank_cache_size: int = Field(default=128, ge=0, le=4096, alias="RERANK_CACHE_SIZE")
    #: Candidate over-fetch factor before reranking (top_k * this).
    rerank_candidates: int = Field(default=5, alias="RERANK_CANDIDATES")

    # --- RRF fusion weights (SPEC-P1 section H2) ---
    #: Weight of the keyword (BM25) leg in RRF fusion. 1.0 == the classic
    #: unweighted RRF; 0.0 removes the leg from the fusion.
    rrf_keyword_weight: float = Field(default=1.0, alias="RRF_KEYWORD_WEIGHT")
    #: Weight of the semantic (kNN) leg in RRF fusion.
    rrf_semantic_weight: float = Field(default=1.0, alias="RRF_SEMANTIC_WEIGHT")

    # --- retrieval backend (plan section 7, M5) ---
    #: Effective hybrid backend; a request may override it for one call
    #: (``SearchRequest.backend``), which is how the A/B drives both paths
    #: against the same process. An unknown value fails at startup, not at
    #: query time.
    search_backend: str = Field(default="native", alias="SEARCH_BACKEND")

    # --- MCP agent interface (2026-10-04) ---
    #: Contract: docs/architecture/11-mcp-agent-interface.md
    #: Mount the Streamable HTTP MCP endpoint at /mcp. Off by default on purpose:
    #: turning it on also requires an explicit host allowlist, so an existing
    #: deployment cannot be broken by an upgrade.
    mcp_enabled: bool = Field(default=False, alias="MCP_ENABLED")
    #: Comma separated ``Host`` allowlist for the Streamable HTTP transport.
    #: **No default**: the SDK default accepts ``127.0.0.1``/``localhost`` only and
    #: answers every other Host with a bare-text 421, so a LAN agent would look
    #: broken for no visible reason. Empty while ``MCP_ENABLED=true`` fails at
    #: startup (see ``_check_mcp``).
    mcp_allowed_hosts: str = Field(default="", alias="MCP_ALLOWED_HOSTS")
    #: Master switch for every writing tool; off means they are not even listed.
    mcp_write_enabled: bool = Field(default=False, alias="MCP_WRITE_ENABLED")
    #: Per-tool switches, all gated behind ``mcp_write_enabled`` as well.
    mcp_allow_delete: bool = Field(default=False, alias="MCP_ALLOW_DELETE")
    mcp_allow_metadata_write: bool = Field(
        default=False, alias="MCP_ALLOW_METADATA_WRITE"
    )
    mcp_allow_reindex: bool = Field(default=False, alias="MCP_ALLOW_REINDEX")
    #: Character budget for one tool result's body text, and the ceiling a caller
    #: may ask for. Asking above the ceiling is an error, never a silent clamp.
    mcp_max_chars: int = Field(default=8000, alias="MCP_MAX_CHARS")
    mcp_max_chars_ceiling: int = Field(default=32000, alias="MCP_MAX_CHARS_CEILING")
    #: How long a writing tool waits for its job before handing back a job id.
    #: Must stay below the client's per-tool timeout.
    mcp_wait_seconds: int = Field(default=120, alias="MCP_WAIT_SECONDS")
    #: Tool contract version (frozen at v1, see the contract doc section 8).
    mcp_toolset: str = Field(default="v1", alias="MCP_TOOLSET")
    #: Fallback download host for clients that do not send one through the request
    #: (stdio shells). Empty means "use the Host the agent reached us on".
    mcp_public_base_url: str = Field(default="", alias="MCP_PUBLIC_BASE_URL")
    #: ``name:key`` pairs (``;`` separated) that name the calling agent in the
    #: audit log. Empty falls back to ``PAPER_API_KEY`` (agent name ``default``).
    paper_api_keys: str = Field(default="", alias="PAPER_API_KEYS")

    # --- query rewrite (SPEC-P1 section I1) ---
    #: Off by default: when disabled the search path behaves exactly as before
    #: and never talks to the LLM endpoint.
    query_rewrite_enabled: bool = Field(default=False, alias="QUERY_REWRITE_ENABLED")
    query_rewrite_url: str = Field(default="", alias="QUERY_REWRITE_URL")
    query_rewrite_api_key: str = Field(default="", alias="QUERY_REWRITE_API_KEY")
    query_rewrite_model: str = Field(default="", alias="QUERY_REWRITE_MODEL")
    query_rewrite_timeout: float = Field(default=10.0, alias="QUERY_REWRITE_TIMEOUT")
    #: Hard cap on the rewritten query length (and the input length we rewrite).
    query_rewrite_max_chars: int = Field(default=300, alias="QUERY_REWRITE_MAX_CHARS")
    query_rewrite_target_language: str = Field(
        default="en", alias="QUERY_REWRITE_TARGET_LANGUAGE"
    )
    #: Token budget for one rewrite call. Reasoning models (deepseek-flash,
    #: o-series, ...) spend tokens on hidden ``reasoning_content`` first: with a
    #: 64-token cap the visible ``content`` came back empty and
    #: ``finish_reason="length"`` -- the rewrite silently degraded. 512 leaves
    #: room for the reasoning plus a one-line query.
    query_rewrite_max_tokens: int = Field(default=512, alias="QUERY_REWRITE_MAX_TOKENS")

    # --- search logging (SPEC-P1 section B) ---
    search_log_enabled: bool = Field(default=True, alias="SEARCH_LOG_ENABLED")
    search_log_results_limit: int = Field(default=20, alias="SEARCH_LOG_RESULTS_LIMIT")

    # --- ingestion limits (used from Phase 1 onwards) ---
    ingest_download_timeout: float = Field(default=120.0, alias="INGEST_DOWNLOAD_TIMEOUT")
    ingest_max_file_mb: int = Field(default=100, alias="INGEST_MAX_FILE_MB")
    #: How many ingestion pipelines may run at the same time (2026-09-19).
    #: Uploads beyond this limit wait in the in-process queue (stage ``QUEUED``)
    #: instead of piling onto the embedding server and OpenSearch at once.
    #: Keep it small: each pipeline streams a PDF, embeds ~40 chunks on 4 ORT
    #: threads and bulk-indexes into the same single-node OpenSearch.
    ingest_concurrency: int = Field(default=2, alias="INGEST_CONCURRENCY")

    # --- upload admission (2026-09-19, plan section 4) ---
    #: How many ``/ingest/files`` requests may be *in flight* at once. The excess
    #: is answered with ``429 + Retry-After`` instead of being buffered: the
    #: client has no concurrency knob, the server owns the decision.
    ingest_upload_concurrency: int = Field(default=2, alias="INGEST_UPLOAD_CONCURRENCY")
    #: Processing-backlog depth at which *multi-file* uploads are refused (429).
    #: Single-file uploads are exempt -- one human waiting is one job. 0 disables
    #: backlog throttling entirely.
    ingest_queue_high_watermark: int = Field(
        default=50, alias="INGEST_QUEUE_HIGH_WATERMARK"
    )
    #: Files per ``/ingest/files`` request (``422`` when exceeded).
    ingest_max_files_per_request: int = Field(
        default=20, alias="INGEST_MAX_FILES_PER_REQUEST"
    )
    #: Total bytes per ``/ingest/files`` request (``413`` when exceeded).
    ingest_max_request_mb: int = Field(default=200, alias="INGEST_MAX_REQUEST_MB")

    # --- server-side directory import (2026-09-19, plan section 3.2) ---
    #: Whitelist of roots ``/ingest/dir`` may read, separated by ``;`` or ``,``.
    #: **Empty means the endpoint is disabled** (404): reading the server's own
    #: filesystem is a new attack surface, so it is opt-in per deployment.
    ingest_local_roots: str = Field(default="", alias="INGEST_LOCAL_ROOTS")
    #: Escape hatch for the inbound-URL safety gate (``app/services/net_guard.py``):
    #: comma-separated host names and/or CIDRs that may resolve to a non-public
    #: address. Empty = every private/loopback/link-local target is refused.
    ingest_allow_private_hosts: str = Field(
        default="", alias="INGEST_ALLOW_PRIVATE_HOSTS"
    )

    # --- archive import (2026-09-19, plan section 3.3) ---
    #: Size ceiling for the uploaded archive itself.
    ingest_archive_max_mb: int = Field(default=500, alias="INGEST_ARCHIVE_MAX_MB")
    #: Ceiling on extracted entries (zip bomb guard #1).
    ingest_archive_max_files: int = Field(default=2000, alias="INGEST_ARCHIVE_MAX_FILES")
    #: Ceiling on the total uncompressed size (zip bomb guard #2).
    ingest_archive_max_uncompressed_mb: int = Field(
        default=5000, alias="INGEST_ARCHIVE_MAX_UNCOMPRESSED_MB"
    )
    #: Ceiling on the uncompressed/compressed ratio (zip bomb guard #3).
    ingest_archive_max_ratio: int = Field(default=100, alias="INGEST_ARCHIVE_MAX_RATIO")
    #: Where archives are extracted (empty = the system temp directory).
    ingest_archive_tmp_dir: str = Field(default="", alias="INGEST_ARCHIVE_TMP_DIR")
    #: How long an extraction directory may survive after its jobs finished.
    ingest_archive_ttl_hours: int = Field(default=24, alias="INGEST_ARCHIVE_TTL_HOURS")

    # --- housekeeping (2026-09-19, plan section 5) ---
    #: Interval of the staging/extraction GC; it also runs once at startup.
    ingest_gc_interval_s: int = Field(default=300, alias="INGEST_GC_INTERVAL_S")

    # --- parsing backend (plan 2026-09-28_160551-docling-parser-backend section 2 T4) ---
    #: ``docling`` (default) or ``pypdf``. docling is the primary backend for
    #: two-column/tabled papers; pypdf stays the degradation backend and is used
    #: automatically whenever docling is unreachable, with the reason recorded in
    #: the degradation ledger. One key flips the whole pipeline back (plan section 6.1).
    parser_backend: str = Field(default="docling", alias="PARSER_BACKEND")
    pdf_process_timeout: int = Field(default=120, ge=1, le=3600, alias="PDF_PROCESS_TIMEOUT")
    pdf_process_concurrency: int = Field(default=2, ge=1, le=8, alias="PDF_PROCESS_CONCURRENCY")
    pdffigures2_jar: str = Field(default="data/tools/pdffigures2/pdffigures2.jar", alias="PDFFIGURES2_JAR")
    pdffigures2_java: str = Field(default="java", alias="PDFFIGURES2_JAVA")
    figure_auto_extract: bool = Field(default=False, alias="FIGURE_AUTO_EXTRACT")
    figure_extract_concurrency: int = Field(default=1, ge=1, le=4, alias="FIGURE_EXTRACT_CONCURRENCY")
    figure_extract_timeout: int = Field(default=600, ge=1, le=3600, alias="FIGURE_EXTRACT_TIMEOUT")
    figure_render_dpi: int = Field(default=300, ge=72, le=600, alias="FIGURE_RENDER_DPI")
    figure_render_max_dpi: int = Field(default=600, ge=72, le=1200, alias="FIGURE_RENDER_MAX_DPI")
    figure_max_pixels: int = Field(default=40_000_000, ge=1, alias="FIGURE_MAX_PIXELS")
    figure_thumbnail_max_edge: int = Field(default=480, ge=32, le=2048, alias="FIGURE_THUMBNAIL_MAX_EDGE")
    figure_max_per_paper: int = Field(default=200, ge=1, le=1000, alias="FIGURE_MAX_PER_PAPER")
    figure_max_temp_bytes: int = Field(default=1_073_741_824, ge=1024, alias="FIGURE_MAX_TEMP_BYTES")
    #: Parses allowed to run at once. Keep at 1: docling is CPU-bound and its
    #: container is deliberately capped, so a second concurrent parse only makes
    #: both slower and walks into the memory ceiling the caps exist for.
    parser_concurrency: int = Field(default=1, alias="PARSER_CONCURRENCY")
    #: Cache parse artifacts in MinIO (plan T7). Off = always re-parse.
    parser_cache: bool = Field(default=True, alias="PARSER_CACHE")
    #: 0 = whole document; >0 parses only the first N pages (becomes docling's
    #: ``page_range`` and is recorded as a degradation).
    parser_max_pages: int = Field(default=0, alias="PARSER_MAX_PAGES")

    # --- chunking (plan 2026-09-28_160551-docling-parser-backend section 2 T7.2) ---
    #: Boundary policy of ``chunk_document``. ``length`` (default) grows a chunk
    #: until the next paragraph would push it past the target token count;
    #: ``semantic`` embeds the section's sentences with the retrieval model and
    #: cuts where the similarity dips. Semantic mode calls the embedding server
    #: during parsing; a failed call degrades that section to ``length`` and
    #: logs a warning, it never fails the ingestion job.
    chunk_mode: str = Field(default="length", alias="CHUNK_MODE")

    #: Semantic mode only: cosine below which a sentence boundary counts as a
    #: candidate cut (see ``chunking.SEMANTIC_SIMILARITY_THRESHOLD``). Deployed
    #: value is what the A/B in ``logs/eval/chunking`` picked.
    chunk_semantic_threshold: float = Field(
        default=0.80, alias="CHUNK_SEMANTIC_THRESHOLD"
    )
    #: Semantic mode only: a dip may cut only once the pending chunk has at least
    #: this many estimated tokens (``chunking.SEMANTIC_MIN_TOKENS``).
    chunk_semantic_min_tokens: int = Field(
        default=200, alias="CHUNK_SEMANTIC_MIN_TOKENS"
    )

    # --- docling-serve (plan section 1.3 mapping table; every value below is measured,
    #     not guessed -- see the plan's section 0.5/0.6/0.7/0.8 notes) ---
    #: Base URL of docling-serve. May point at a NAS or any other host; the
    #: local container is the rollback.
    #: **Empty disables the backend**: the client raises ``DoclingUnavailable``
    #: without dialing, so "no docling configured" degrades instead of timing out.
    #: Empty (the default) = the docling backend is off and parses fall back to
    #: pypdf immediately. Deleting the line from .env and leaving it blank are
    #: now the same thing (review 2026-10-05, P3 -- the old default pointed at
    #: 127.0.0.1:8091 and contradicted the documented "empty = off").
    docling_url: str = Field(default="", alias="DOCLING_URL")
    #: Client-side timeout. Must stay *above* ``DOCLING_DOCUMENT_TIMEOUT``: the
    #: server aborts the document itself, and a shorter client timeout would throw
    #: away a parse that was about to finish.
    docling_timeout: float = Field(default=660.0, alias="DOCLING_TIMEOUT")
    #: ``document_timeout`` form field. The server default is *no* deadline, which
    #: let a 5-page paper burn every core for 17+ minutes; always send one. 600s
    #: covers the worst measured case (formula-dense 7-page paper, 252s on the NAS).
    docling_document_timeout: float = Field(
        default=600.0, alias="DOCLING_DOCUMENT_TIMEOUT"
    )
    #: Retries for transient failures (5xx / timeout / transport error / empty
    #: body). 4xx and "200 with a non-empty errors list" are never retried.
    docling_max_retries: int = Field(default=1, alias="DOCLING_MAX_RETRIES")
    #: Send ``do_ocr=true``. The corpus is born-digital, and the server default is
    #: true -- so we switch it off explicitly (measured: OCR costs >50% throughput).
    docling_ocr: bool = Field(default=False, alias="DOCLING_OCR")
    #: ``accurate`` | ``fast``.
    docling_table_mode: str = Field(default="accurate", alias="DOCLING_TABLE_MODE")
    #: Formula LaTeX (plan decision 16) -- **off by default**: it is the single
    #: most expensive knob (measured 5.9s -> 39.2s on a 5-page paper, 252s on the
    #: worst formula-dense one, and ~310s for a full 5.9MB import against ~52s on
    #: the pypdf path). Deployments that need ``$$...$$`` turn it on together with
    #: ``DOCLING_FORMULA_PRESET`` and an image that carries the formula models.
    #: When it *is* on and the server fails on it, the client retries once with
    #: formulas off and reports ``formulas=text``. The value is part of the parse
    #: artifact cache identity (see ``parser_service.parse_options``), so
    #: flipping it re-parses instead of replaying a differently-shaped markdown.
    docling_formula_enrichment: bool = Field(
        default=False, alias="DOCLING_FORMULA_ENRICHMENT"
    )
    #: Required *together with* ``do_formula_enrichment``: on its own the server
    #: answers 404 (``Preset 'default' not found for CodeFormulaVlmOptions``).
    #: ``granite_docling`` is the remote alternative and is not used here.
    docling_formula_preset: str = Field(
        default="codeformulav2", alias="DOCLING_FORMULA_PRESET"
    )
    #: Page-boundary marker. Both backends emit the same string, and the marker
    #: count is ``pages - 1`` (measured for every paper in the T2/T2d corpus).
    docling_page_break: str = Field(
        default="<!-- page-break -->", alias="DOCLING_PAGE_BREAK"
    )
    #: Image tag, used as the fallback parser version when ``GET /version`` is
    #: unreachable (the pinned tag is part of the artifact provenance).
    docling_image_tag: str = Field(default="", alias="DOCLING_IMAGE_TAG")

    # --- dependency probes (``GET /health``, ``app/services/health_service.py``) ---
    #: Timeout for probes whose target may sit outside this machine (docling on
    #: the NAS, a third-party embedding API). Internal dependencies keep the
    #: shorter local default baked into their spec (3 s).
    health_http_timeout: float = Field(default=10.0, alias="HEALTH_HTTP_TIMEOUT")
    #: Per-dependency override, ``name=seconds`` pairs: ``docling=5,embedding=10``.
    #: Wins over ``HEALTH_HTTP_TIMEOUT`` for the names it mentions. Kept as the raw
    #: string (pydantic-settings would demand JSON for a dict field) and parsed by
    #: :func:`parse_timeout_overrides` through :attr:`health_timeout_map`.
    health_timeout_overrides: str = Field(default="", alias="HEALTH_TIMEOUT_OVERRIDES")
    #: Extra attempts after a failed **HTTP** probe (PostgreSQL and the object
    #: store answer through clients that handle their own reconnects).
    health_probe_retries: int = Field(default=1, alias="HEALTH_PROBE_RETRIES")
    #: How long a probe verdict may be reused, in seconds. It applies to **every**
    #: dependency, local ones included: a bulk upload hammers ``/health`` and each
    #: call must not re-probe the whole stack (nor buy an API call). Per-dependency
    #: values come from ``HEALTH_CACHE_TTL_OVERRIDES``.
    health_probe_cache_ttl: float = Field(default=300.0, alias="HEALTH_PROBE_CACHE_TTL")
    #: Per-dependency TTL override, same ``name=seconds`` syntax as the timeout one
    #: (``opensearch=30,embedding=900``). Parsed through
    #: :func:`parse_seconds_overrides` by :attr:`health_cache_ttl_map`.
    health_cache_ttl_overrides: str = Field(default="", alias="HEALTH_CACHE_TTL_OVERRIDES")
    #: Probe every dependency once while booting (logged, never fatal) so a
    #: deployment's log line answers "were the dependencies up when I started?".
    #: **There is deliberately no periodic probing** -- on demand only: this one
    #: plus whatever ``/health`` is called with. A timer would bill a third-party
    #: dependency on every tick.
    health_probe_on_startup: bool = Field(default=True, alias="HEALTH_PROBE_ON_STARTUP")

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        return value.strip().upper()

    @model_validator(mode="after")
    def _resolve_inference_providers(self) -> Settings:
        # Replace the entire connection, including empty keys, to prevent credential reuse.
        vector = select_provider(self.embedding_providers, self.embedding_provider, "EMBEDDING")
        ranker = select_provider(self.rerank_providers, self.rerank_provider, "RERANK")
        if vector is not None:
            self.embedding_url = str(vector.url).rstrip("/")
            self.embedding_model = vector.model
            self.embedding_dimension = vector.dimension
            self.embedding_api_key = vector.api_key.get_secret_value()
            self.embedding_health_mode = vector.health_mode
            self.embedding_send_title = vector.send_title
        if ranker is not None:
            self.rerank_url = str(ranker.url).rstrip("/")
            self.rerank_model = ranker.model
            self.rerank_api_key = ranker.api_key.get_secret_value()
        return self

    @field_validator("embedding_dimension", mode="before")
    @classmethod
    def _blank_dimension(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("embedding_texts_per_request")
    @classmethod
    def _check_embedding_texts_per_request(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("EMBEDDING_TEXTS_PER_REQUEST must be positive")
        return value

    @field_validator("embedding_health_mode")
    @classmethod
    def _check_embedding_health_mode(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in EMBEDDING_HEALTH_MODES:
            raise ValueError(
                "EMBEDDING_HEALTH_MODE must be one of "
                f"{sorted(EMBEDDING_HEALTH_MODES)}, got {value!r}"
            )
        return normalized

    @field_validator("rrf_keyword_weight", "rrf_semantic_weight")
    @classmethod
    def _check_rrf_weight(cls, value: float) -> float:
        # 0.0 disables a leg on purpose; negatives would invert the ranking.
        if value < 0:
            raise ValueError("RRF weights must be non-negative")
        return value

    @field_validator("ingest_concurrency")
    @classmethod
    def _check_ingest_concurrency(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("INGEST_CONCURRENCY must be positive")
        return value

    @field_validator("auth_read_access")
    @classmethod
    def _check_auth_read_access(cls, value: str) -> str:
        normalized = (value or "").strip().lower()
        if normalized not in READ_ACCESS_MODES:
            raise ValueError(
                f"AUTH_READ_ACCESS must be one of {sorted(READ_ACCESS_MODES)}"
            )
        return normalized

    @field_validator("parser_backend")
    @classmethod
    def _check_parser_backend(cls, value: str) -> str:
        normalized = (value or "").strip().lower()
        if normalized not in PARSER_BACKENDS:
            raise ValueError(
                f"PARSER_BACKEND must be one of {sorted(PARSER_BACKENDS)}"
            )
        return normalized

    @field_validator("search_backend")
    @classmethod
    def _check_search_backend(cls, value: str) -> str:
        normalized = (value or "").strip().lower()
        if normalized not in SEARCH_BACKENDS:
            raise ValueError(f"SEARCH_BACKEND must be one of {sorted(SEARCH_BACKENDS)}")
        return normalized

    @field_validator("parser_concurrency")
    @classmethod
    def _check_parser_concurrency(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("PARSER_CONCURRENCY must be positive")
        return value

    @field_validator("chunk_mode")
    @classmethod
    def _check_chunk_mode(cls, value: str) -> str:
        normalized = (value or "").strip().lower()
        if normalized not in CHUNK_MODES:
            raise ValueError(f"CHUNK_MODE must be one of {sorted(CHUNK_MODES)}")
        return normalized

    @field_validator("chunk_semantic_threshold")
    @classmethod
    def _check_chunk_semantic_threshold(cls, value: float) -> float:
        if not 0.0 < value <= 1.0:
            raise ValueError("CHUNK_SEMANTIC_THRESHOLD must be in (0, 1]")
        return value

    @field_validator(
        "parser_max_pages", "docling_max_retries", "chunk_semantic_min_tokens"
    )
    @classmethod
    def _check_non_negative(cls, value: int) -> int:
        if value < 0:
            raise ValueError("must be zero or positive")
        return value

    @field_validator("docling_table_mode")
    @classmethod
    def _check_table_mode(cls, value: str) -> str:
        normalized = (value or "").strip().lower()
        if normalized not in {"accurate", "fast"}:
            raise ValueError("DOCLING_TABLE_MODE must be 'accurate' or 'fast'")
        return normalized

    @field_validator("query_rewrite_max_chars")
    @classmethod
    def _check_rewrite_max_chars(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("QUERY_REWRITE_MAX_CHARS must be positive")
        return value

    @model_validator(mode="after")
    def _check_docling_timeouts(self) -> Settings:
        """The server must abort before the client gives up.

        ``document_timeout`` is what stops a runaway conversion, so a client
        timeout below it can only discard a parse that was about to finish (and
        on the NAS the worst measured paper needs 252s of the 600s budget).
        """
        if self.docling_timeout <= self.docling_document_timeout:
            raise ValueError(
                "DOCLING_TIMEOUT must be greater than DOCLING_DOCUMENT_TIMEOUT"
            )
        return self

    @model_validator(mode="after")
    def _check_query_rewrite(self) -> Settings:
        """Fail fast instead of silently degrading to no-rewrite."""
        if not self.query_rewrite_enabled:
            return self
        missing = [
            name
            for name, value in (
                ("QUERY_REWRITE_URL", self.query_rewrite_url),
                ("QUERY_REWRITE_MODEL", self.query_rewrite_model),
                ("QUERY_REWRITE_API_KEY", self.query_rewrite_api_key),
            )
            if not str(value).strip()
        ]
        if missing:
            raise ValueError(
                "QUERY_REWRITE_ENABLED=true requires " + ", ".join(missing)
            )
        return self

    @model_validator(mode="after")
    def _check_mcp(self) -> Settings:
        """MCP: never let the transport fall back to the SDK's localhost default.

        ``streamable_http_app()`` arms DNS-rebinding protection with a localhost
        allowlist, and answers every other Host with a bare-text 421 -- invisible
        from the client side. So enabling MCP without naming the hosts we serve is
        a startup error, not a runtime surprise.
        """
        if self.mcp_max_chars <= 0:
            raise ValueError("MCP_MAX_CHARS must be positive")
        if self.mcp_max_chars_ceiling < self.mcp_max_chars:
            raise ValueError("MCP_MAX_CHARS_CEILING must be >= MCP_MAX_CHARS")
        if self.mcp_wait_seconds < 0:
            raise ValueError("MCP_WAIT_SECONDS must be >= 0")
        if self.mcp_toolset not in MCP_TOOLSETS:
            raise ValueError(f"MCP_TOOLSET must be one of {sorted(MCP_TOOLSETS)}")
        if self.mcp_enabled and self.auth_enabled and not self.bootstrap_keys and not (
            self.paper_api_key and self.paper_api_key != "change-me"
        ):
            raise ValueError(
                "MCP_ENABLED=true with AUTH_ENABLED=true needs a credential: set "
                "PAPER_API_KEYS (prefix:key; ...) or a real PAPER_API_KEY, "
                "otherwise every /mcp request is a 401"
            )
        if self.mcp_enabled and not self.mcp_allowed_host_list:
            raise ValueError(
                "MCP_ENABLED=true requires MCP_ALLOWED_HOSTS to list every host "
                "agents use (the LAN IP and the hostname, each as 'host' and "
                "'host:*'); the SDK default accepts localhost only and answers "
                "anything else with 421"
            )
        return self

    @model_validator(mode="after")
    def _check_auth(self) -> Settings:
        """The well-known default key must never guard an authenticated service.

        With ``AUTH_ENABLED=true`` leaving ``PAPER_API_KEY=change-me`` means the
        write surface answers to a public literal — so refuse to start. Keys created
        in the database (``scripts/manage_keys.py``) do not lift this: the env value
        keeps working as a bootstrap credential. Set a real env key.
        """
        if self.auth_enabled and self.paper_api_key == "change-me" and not self.bootstrap_keys:
            raise ValueError(
                "AUTH_ENABLED=true refuses the default PAPER_API_KEY 'change-me': "
                "set a real key (PAPER_API_KEY / PAPER_API_KEYS) before enabling auth"
            )
        return self

    @property
    def reads_are_public(self) -> bool:
        """Whether a read endpoint answers without consulting a credential (D2).

        Reports the knob alone; callers check ``auth_enabled`` first, because with
        the master switch off every surface is open regardless of this value.
        """
        return self.auth_read_access == READ_ACCESS_PUBLIC

    @property
    def mcp_allowed_host_list(self) -> list[str]:
        """Comma separated Host allowlist for the MCP transport (may be empty)."""
        return [item.strip() for item in self.mcp_allowed_hosts.split(",") if item.strip()]

    @property
    def bootstrap_keys(self) -> dict[str, str]:
        """``prefix -> key`` from ``PAPER_API_KEYS`` (invalid entries dropped).

        The left half of each ``prefix:key`` pair *is* the key's prefix — the same
        identifier ``scripts/manage_keys.py`` takes, so a bootstrap key and a
        database key are named the same way.
        """
        pairs: dict[str, str] = {}
        for item in self.paper_api_keys.split(";"):
            label, separator, key = item.partition(":")
            label = label.strip()
            key = key.strip()
            if separator and label and key:
                pairs[label] = key
        return pairs

    @property
    def database_url(self) -> str:
        """DSN used by SQLAlchemy / Alembic (psycopg 3 driver kept as-is)."""
        return self.postgres_dsn

    @property
    def local_roots(self) -> list[Path]:
        """Whitelisted roots for ``/ingest/dir`` (empty list = endpoint off)."""
        return parse_local_roots(self.ingest_local_roots)

    @property
    def health_timeout_map(self) -> dict[str, float]:
        """``HEALTH_TIMEOUT_OVERRIDES`` as ``{dependency: seconds}``."""
        return parse_timeout_overrides(self.health_timeout_overrides)

    @property
    def health_cache_ttl_map(self) -> dict[str, float]:
        """``HEALTH_CACHE_TTL_OVERRIDES`` as ``{dependency: seconds}``."""
        return parse_seconds_overrides(
            self.health_cache_ttl_overrides, env="HEALTH_CACHE_TTL_OVERRIDES"
        )

    @property
    def archive_tmp_dir(self) -> Path:
        """Directory the archive service extracts into (system temp by default)."""
        raw = (self.ingest_archive_tmp_dir or "").strip()
        return Path(raw) if raw else Path(tempfile.gettempdir())


def parse_local_roots(value: str | None) -> list[Path]:
    """Split ``INGEST_LOCAL_ROOTS`` into normalized absolute paths.

    Accepts ``;``, ``,`` and ``os.pathsep`` as separators so the same value works
    on Windows and Linux. Every entry is ``realpath``-ed (symlinks and ``..``
    resolved) because the containment check in ``app.services.local_scan``
    compares real paths -- a whitelist entry that is itself a symlink would
    otherwise never match.
    """
    text = str(value or "")
    for separator in (";", ",", os.pathsep):
        text = text.replace(separator, "\n")
    roots: list[Path] = []
    seen: set[str] = set()
    for line in text.splitlines():
        entry = line.strip().strip('"').strip("'")
        if not entry:
            continue
        resolved = os.path.realpath(os.path.expanduser(entry))
        key = os.path.normcase(resolved)
        if key in seen:
            continue
        seen.add(key)
        roots.append(Path(resolved))
    return roots


def parse_seconds_overrides(
    value: str | None, *, env: str = "HEALTH_TIMEOUT_OVERRIDES"
) -> dict[str, float]:
    """Parse a ``name=seconds`` override list (``HEALTH_TIMEOUT_OVERRIDES``,
    ``HEALTH_CACHE_TTL_OVERRIDES``).

    Accepts ``,`` and ``;`` as separators, ignores empty items, and rejects a
    malformed pair or a non-positive number outright: a typo here would
    otherwise silently leave a probe on the wrong timeout or cache TTL.
    """
    overrides: dict[str, float] = {}
    text = str(value or "").replace(";", ",")
    for chunk in text.split(","):
        item = chunk.strip()
        if not item:
            continue
        name, separator, raw_seconds = item.partition("=")
        name = name.strip()
        if not separator or not name:
            raise ValueError(f"{env} entry {item!r} is not 'name=seconds'")
        try:
            seconds = float(raw_seconds.strip())
        except ValueError as exc:
            raise ValueError(
                f"{env} entry {item!r} has a non-numeric value"
            ) from exc
        if seconds <= 0:
            raise ValueError(f"{env} entry {item!r} must be positive")
        overrides[name] = seconds
    return overrides


def parse_timeout_overrides(value: str | None) -> dict[str, float]:
    """Parse ``HEALTH_TIMEOUT_OVERRIDES`` (``name=seconds`` pairs)."""
    return parse_seconds_overrides(value, env="HEALTH_TIMEOUT_OVERRIDES")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings singleton."""
    _, overrides = runtime_config.read()
    return Settings(**{key.upper(): value for key, value in overrides.items()})


settings = get_settings()
