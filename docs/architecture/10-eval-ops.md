# 评测闭环与运维部署

## SSD 检索对照实验

从仓库根目录执行 `uv run --frozen python -m scripts.benchmark_local_search`，只读扫描当前别名对应的单个物理索引。输出系统临时目录下的私有快照路径，包含论文文本与向量，不得分享。完整导出后才产生 `ready.json`。选择没有并发索引更新的时间段，计数检查无法发现等量替换。测试后删除本次快照；清空临时目录不影响服务。

执行 `OPENBLAS_NUM_THREADS=4 uv run --frozen python -m scripts.benchmark_local_search --compare "$SNAPSHOT" --repeat 4`，其中 `SNAPSHOT` 是上述目录。对六条固定中英文查询测论文 Top 10，输出耗时矩阵（行 P50、P95，列 OpenSearch、本地，单位 ms）、交集数与双方返回数之和，以及基准进程累计峰值 RSS（含映射页，不含外部服务）。不含建库、预读、查询向量计算、精排、证据回填、日志和 API 开销。

本地原型使用 FTS5 中文双字与英文词、FP32 全量 L2 最小距离，线上引擎使用标题加权 multi_match 和 kNN，均按论文去重。排名算法并不相同，交集不是相关性指标。本实验不切换生产后端。

在 `--compare` 后加 `--evaluation` 可改用 `evals/queries.jsonl` 的查询，`labels_present` / `labels_total` 是当前快照与 `evals/labels.jsonl` 的论文 ID 覆盖数，不是命中率。脚本拒绝单位向量与非单位向量混用；该检查不能识别同尺度的不同权重。另以相同查询交替测量 `_source` 与 `docvalue_fields` 读取 `paper_id`，后者输出 `docvalues_p50_p95_ms` 和完整排名不一致次数 `docvalues_order_mismatches`。只取 ID 不能直接替代需要证据文本的接口。

### 独立索引对照

`--compare` 将第一轮查询、向量、论文映射和参考排名写入同一快照的 `reference.json` 与 `papers.npy`。只使用自己生成的可信快照，禁止混用不同导出目录的文件。以下命令在 Linux 上分别启动建库和查询进程，`benchmark` 组不随服务安装：

```bash
export OPENBLAS_NUM_THREADS=1
uv run --frozen --group benchmark python -m scripts.benchmark_local_search --compare "$SNAPSHOT" --evaluation --repeat 1
uv run --frozen --group benchmark python -m scripts.benchmark_search_indexes "$SNAPSHOT" text --build
uv run --frozen --group benchmark python -m scripts.benchmark_search_indexes "$SNAPSHOT" vector --build
uv run --frozen --group benchmark python -m scripts.benchmark_search_indexes "$SNAPSHOT" text
uv run --frozen --group benchmark python -m scripts.benchmark_search_indexes "$SNAPSHOT" vector
```

- Tantivy 使用快照预分词、标题权重 2，不存原文。全文 `common / expected` 以 OpenSearch 的论文集合为参照。
- Faiss IVF-SQ8 建库用 4 线程，查询用单线程。从 256 个分区中逐档增加探测数。`-fp32` 对候选分块按原始向量重算 L2，不会补回未入选的候选。向量 `common / expected` 以 FP32 全扫描为参照，`os_common` 为 OpenSearch 在同一参照上的单轮交集数。
- 两路都先取 100 个分块，不足 10 篇时扩大候选集直到取满或耗尽。默认两轮，延迟含论文去重；`returned` 为总返回篇次。峰值 RSS 是所在进程的累计高水位，不含独立的系统文件缓存。`index_mib` 只计索引本体，不含映射和回读所需原始向量。

**实测样本（2026-12-23）**：6,522 篇、165,075 个分块，未归一化的 1,024 维 E5。60 条查询，OpenSearch 使用 doc values 单轮，本地两轮。仅测论文 ID，非 API 端到端。30 个标注论文 ID 均不在快照中，不能据此判定人工相关性。

| 检索 | P50 / P95 (ms) | 对照论文 Top 10 重合率 |
|---|---:|---:|
| OpenSearch 全文 | 19.87 / 31.11 | 全文参照 |
| Tantivy | 2.00 / 3.14 | 43.7% |
| OpenSearch 向量 | 12.90 / 17.72 | 精确 L2 的 80.0% |
| IVF-SQ8 探测 32 | 2.81 / 3.84 | 76.3% |
| IVF-SQ8 探测 64 | 6.71 / 8.11 | 90.7% |
| IVF-SQ8 探测 128 | 16.65 / 18.60 | 97.7% |
| IVF-SQ8 探测 256 + FP32 | 33.65 / 34.33 | 100% |

导出并生成 FTS5 快照耗时 423.79 秒。其后并行建库：Tantivy 6.64 秒、38.69 MiB，Faiss 9.65 秒、163.48 MiB。独立查询进程峰值分别为 78.2 和 216.4 MiB。探测 64 个分区时 FP32 回读没有增加交集，不必为这一档单独保留 644.82 MiB 原始向量副本。

| 项 | 内容 |
|---|---|
| 状态 | 依据 commit `54048a3` 的工作树实测（2026-09-22） |
| 关键文件 | `app/eval/metrics.py`、`scripts/eval.py`、`scripts/compare_backends.py`、`scripts/ensure_search_pipelines.py`、`scripts/build_eval_set.py`、`scripts/build_arxiv_ids.py`、`scripts/healthcheck.py`、`scripts/acceptance.py`、`scripts/reindex.py`、`scripts/purge_deleted.py`、`scripts/bulk_ingest.py`、`scripts/bulk_ingest_dir.py`、`scripts/create_index.py`、`evals/`、`infra/docker-compose.yml`、`docker-compose.yml`、`Dockerfile`、`.env.example`、`logs/` |
| 相关文档 | `AGENTS.md`（协作规范）、`README.md` 第 3.1 节/[#6](../../README.md#6-声明)/第 7 节、`docs/progress/project.md` [#10](../progress/project.md#10-p1-评测基线2026-09-12语料-66-篇--2883-chunks)–[#14](../progress/project.md#14-可移植化改造数据目录--敏感信息--清理2026-09-14)、`evals/README.md`、`docs/architecture/00-overview.md` |

## 1. 职责边界（做什么 / 不做什么）

**做**

- 检索质量的**量化闭环**：纯函数指标 → 定标集 → 对**运行中的服务**跑评测 → JSON/报告落盘（`app/eval/metrics.py`、`scripts/eval.py`）。
- 定标集的**可复现构建**：人工 spec → 解析到真实 `paper_id`（`scripts/build_eval_set.py`）；语料清单生成（`scripts/build_arxiv_ids.py`）。
- **真机运维脚本**：健康检查、端到端验收、批量导入、重建索引、清理已删论文残留、索引迁移（`scripts/*.py`，见 [#2](#2-关键文件与函数文件--函数类--作用) 与 [#5](#5-不变量与踩过的坑) 总表）。
- **部署两形态**的配置与陷阱：本机（WSL Docker + 宿主 app）与 Linux 服务器（宿主直跑或容器化），见 [UserManual.md 部署章](../../UserManual.md#1-详细部署教程)。
- **目录纪律**：运行日志一律进 `logs/{codex,app,eval}/`，仓库根不写 `*.log`（`.gitignore:23-24`）。

**不做**

- 评测**不跑在应用进程里**：`scripts/eval.py` 是独立客户端，只发 `POST /api/search`（`scripts/eval.py`）。
- 单元测试**不碰真机**：pytest 全程不连 PostgreSQL/OpenSearch/MinIO，真机验证只放 `scripts/`（`tests/conftest.py`）。
- 根 `docker-compose.yml` 只打包**应用**，依赖在 `infra/docker-compose.yml`（两份 compose 明确分离，`docker-compose.yml`、`infra/docker-compose.yml`）：postgres / opensearch / minio / embedding 四个常驻，docling 由 `--profile local-docling` 控制（默认不起，生产上跑在 NAS 上，两份 compose 的 healthcheck 都探容器内的 5001 端口、要求 `/health` 返回 200）。
- 不自动删数据：`create_index.py` 只切别名、旧索引保留供回滚（`scripts/create_index.py`）；维度不同的迁移直接在**建任何索引之前**拒绝；`purge_deleted.py` 默认**只**清索引文档与对象、保留 PostgreSQL 行，只有显式 `--hard` 才删 PG 行（`scripts/purge_deleted.py`）。

## 2. 关键文件与函数（文件 → 函数/类 → 作用）

| 文件 | 函数/类 | 作用 |
|---|---|---|
| `app/eval/metrics.py` | `METRIC_NAMES` | 报告顺序 `("hit_rate","recall","mrr","ndcg")` |
| | `_check_k` / `_relevant` / `_top_k` | `k` 必须为正 `int`（`bool` 也拒）；把 `{id: grade}` 归一为 `grade > 0` 子集（值转 `int`，失败跳过）；取前 `k` 项并 `str()` 化 |
| | `hit_rate_at_k` | 命中窗口内任一相关论文 → `1.0`，否则 `0.0` |
| | `recall_at_k` | 命中数 / 标注相关论文数（分母不是 `k`） |
| | `mrr` | 第一个相关论文的倒数排名，**看全量排名** |
| | `ndcg_at_k`（内部 `_dcg` 114-121） | 实际 DCG（截断到 `k`）/ 理想 DCG（标注按 grade 降序取 `k`）；`gain = 2**grade-1`、`discount = log2(rank+1)`；IDCG 为 0 时返回 `0.0` |
| | `aggregate` | 跨查询求均值，返回 `{metric: {"mean","n"}}` |
| `scripts/eval.py` | `load_env` / `load_jsonl` | 极简 `KEY=VALUE` 读取；`.jsonl` 容错读取（空行跳过、非法 JSON 报行号） |
| | `load_queries` / `load_labels` | 校验 `id`/`query`；labels 按 `query_id` 聚成 `{paper_id: grade}` |
| | `parse_k` / `parse_modes` / `rerank_variants` | 命令行解析；`both` → `[False, True]` |
| | `ranked_paper_ids` / `search_once` | 一次 `POST /api/search`（返回 ids / 原始结果 / `took_ms`）；把论文级结果折叠成 best-first **去重** id 列表 |
| | `score_query` | 产出 `mrr`、`hit_rate@k`、`recall@k`、`ndcg@k` |
| | `group_summary` | 按 `mode\|rerank` 分组求均值，**跳过 `error` 行** |
| | `format_markdown` / `format_console` | Markdown 报告（汇总表 + 前 5 明细 + 失败清单）与控制台摘要 |
| | `build_parser` / `main` | CLI 与主流程；退出码 `0` 全成功 / `1` 有失败查询（495） |
| `scripts/build_eval_set.py` | `_docker_argv` / `psql` | 前缀按 `PAPERBOX_DOCKER_PREFIX` > PATH 上的 `docker` > 回退 `wsl -e docker`；`docker exec … psql -t -A -F\| -c` 只读查询，失败抛 `RuntimeError` |
| | `load_corpus` / `resolve` | 取存活 `INDEXED` 论文；按 `arxiv` 或 `title_like` 前缀解析成 `paper_id` |
| | `main` | 读 `queries-spec.json`，写 `queries.jsonl` + `labels.jsonl`，打印 UNRESOLVED |
| `scripts/build_arxiv_ids.py`（50） | 模块级流程 | 5 个主题各 12 条，去重后写 `evals/arxiv_ids.txt`（44-48） |
| `scripts/healthcheck.py` | `api_spec` / `report` / `extras` / `main` | 复用 `/health` 的探针注册表（`app/services/health_service.py`）+ 探 API 进程自身，另打印索引文档数与检索管道漂移；退出码 = 必需依赖是否全 ok；`use_cache=False`：运维的实时检查不吃缓存 |
| `scripts/acceptance.py` | `Checker` | 逐条 `PASS/FAIL/SKIP` 记录与汇总 |
| | `main` | 跑 plan plan 第 38 节 的 8 条（外加 `0 dependencies healthy`，共 9 行输出） |
| `scripts/reindex.py` | `targets` | 未删论文；`--missing` 排除已有 chunks；`--degraded[-stage/-code]` 按账本未解决降级；`--parser-backend` 按 `papers.parser_backend`（`unknown` = 无戳）；三者 AND |
| | `main` | 逐篇 `tasks.reindex_paper`，统计 chunks 与 stage |
| `scripts/purge_deleted.py` | `deleted_papers` | 全部软删论文，按 `deleted_at` 升序 |
| | `count_index_docs` | 指定论文在别名索引里的 chunk 文档数 |
| | `hard_delete_paper` | `--hard`：逐表删该论文的 chunks/files/identifiers/sources/provenance/authors/tags/jobs + `papers` 行，返回各表计数 |
| | `main` | 逐篇删 OpenSearch 文档 + MinIO 前缀；`--dry-run` 只预览；`--hard` 追加删 PG 行 |
| `scripts/check_consistency.py` | `main` | 真机三端对账；有漂移返回 1，`--no-fail` 恒 0，`--parser-papers` 连每个后端戳的论文 id 一起列 |
| `scripts/refresh_index_metadata.py` | `paper_ids_statement` / `build_updates` / `main` | 先 `update_mapping`（除非 `--no-mapping`）再批量 partial update；`--dry-run` / `--paper-id` / `--limit` |
| `scripts/bulk_ingest.py` | `parse_arxiv_list` | 解析 `id<TAB>topic<TAB>title`，忽略 `#`/空行，id 去重 |
| | `fetch_existing_arxiv_ids` / `start_ingest` / `poll_job` | 分页 `GET /api/papers` 收集已有 `arxiv_id`（`--resume`）；`POST /api/papers/ingest` → 轮询 `GET /api/jobs/{id}` 到终态或超时 |
| | `main` | 串行导入，写 `evals/ingest-report.json` |
| `scripts/bulk_ingest_dir.py` | `is_candidate` / `matches_glob` | `.pdf` + 非隐藏/临时文件；`**` 语义的 glob |
| | `collect_files` / `build_manifest` | 遍历（不跟随符号链接）+ 大小预筛，产出 candidates/skipped |
| | `retry_delay` / `parse_retry_after` / `post_with_backoff` | `Retry-After` 优先，否则指数退避 + 抖动，封顶 60s；429 时按此等待重试（默认 6 次） |
| | `summarize` / `completed_paths` | 计数（accepted/duplicate/rejected/completed/failed/skipped）；`--resume` 已完成集合 |
| | `run_server_side` / `run_client_side` | 两条路径：`/ingest/dir` 零传输 或 `/ingest/files` 每请求 1 个文件 |
| | `main` | CLI + 报告落盘 |
| `scripts/create_index.py` | `verify` / `migrate` | 幂等建索引与别名；`--migrate-from` 服务端 `_reindex` 后计数相等才原子切别名 |

## 3. 数据结构（表/字段/索引，或内存结构）

**指标的内存契约**（`app/eval/metrics.py`）

| 名称 | 形状 | 语义 |
|---|---|---|
| `relevance` | `{paper_id: grade}` | `2` 高度相关 / `1` 相关 / `0` 不相关；**未出现的论文视为不相关** |
| `ranked_ids` | `Sequence[str]` | 检索顺序，最好在前；chunk 命中通常由调用方折叠成论文级并保留最佳名次 |

**定标集文件**（`evals/`）

| 文件 | 结构 | 实测规模（本工作树） |
|---|---|---|
| `queries-spec.json` | 顶层 `{note, queries[]}`；每条含 `id`/`query`/`language`/`note`/`labels[{arxiv\|title_like, grade}]` | 50 条查询 |
| `queries.jsonl` | `{"id""query""language""note"}`（`scripts/eval.py`） | 50 行（`en` 40 / `zh` 10） |
| `labels.jsonl` | `{"query_id""paper_id""grade"}`（`scripts/eval.py`） | 77 行（`grade=2` 64 条 / `grade=1` 13 条），覆盖全部 50 个查询 |
| `queries-zh-en.jsonl` | 与 `queries.jsonl` 同形，10 条中文查询的英文改写 | 10 行 |
| `arxiv_ids.txt` | `id<TAB>主题<TAB>标题`，`#` 注释（`scripts/bulk_ingest.py`） | 62 行（含 2 行注释） |
| `arxiv_ids_retry.txt` | 同上，首批失败后的重导清单 | 9 行 |

**评测报告 JSON**（`scripts/eval.py` 的 `main()`）

| 键 | 内容 |
|---|---|
| `generated_at` / `base_url` / `top_k` | 运行元信息 |
| `total` / `success` / `failed` | 总行数 = 查询 × mode × rerank；成功/失败数 |
| `params` | `k`、`modes`、`rerank`、`rerank_variants`、`queries`、`labels`、`metric_names`、`labelled_queries` |
| `summary` | `{"mode\|on": {metric: {"mean""n"}}}`（`scripts/eval.py`） |
| `per_query` | 每行 `query_id/query/mode/rerank/group/ranked_ids/ranked_papers/metrics/took_ms/error/labels/relevance`（`scripts/eval.py`） |

**批量导入报告**

| 脚本 | 报告 | 顶层键 |
|---|---|---|
| `scripts/bulk_ingest.py` | `evals/ingest-report.json` | `started_at/finished_at/base_url/total/completed/failed/skipped/items[]`（`bulk_ingest.py` 的 `main()`） |
| `scripts/bulk_ingest_dir.py` | `evals/ingest-dir-report.json`（`bulk_ingest_dir.py` 的 `DEFAULT_OUT`） | `started_at/finished_at/mode/root/glob/base_url/counts/error/items[]`（`bulk_ingest_dir.py` 的 `main()`） |

## 4. 调用链（从入口到落地，逐跳，带函数名）

**评测一轮**

```
uv run python scripts/eval.py [--modes ...] [--rerank both] [--k 1,3,5,10]
 └─ main (`eval.py` 的 `main()`)
 ├─ load_env → base_url = --base-url > PAPER_API_BASE > PAPER_API_URL > http://127.0.0.1:8077 (`main()`)
 ├─ load_queries / load_labels (`main()`)
 ├─ httpx.Client(base_url, Bearer PAPER_API_KEY) (`main()`)
 └─ 每个 query × mode × rerank：
 search_once → POST /api/search (`search_once()`)
 → ranked_paper_ids（去重）(`ranked_paper_ids()`)
 → score_query → hit_rate_at_k / recall_at_k / mrr / ndcg_at_k (`score_query()`)
 ├─ group_summary (`group_summary()`)
 └─ 写 report-*.json (`main()`) + report-*.md (`main()`) → 退出码 0/1 (`main()`)
```

**定标集重建**

```
scripts/build_eval_set.py → main 
 └─ _docker_argv → docker|wsl -e docker exec <PAPERBOX_PG_CONTAINER> psql -t -A -F| -c … 
 ├─ load_corpus: select arxiv_id,id,title from papers where deleted_at is null and status='INDEXED' 
 ├─ resolve: arxiv 全等匹配 / title_like 前缀匹配 
 └─ 写 evals/queries.jsonl + evals/labels.jsonl，未解析项打印 “UNRESOLVED” 
```

**批量导入**

```
bulk_ingest.py: load_arxiv_list →(--resume) fetch_existing_arxiv_ids → start_ingest
 → poll_job(COMPLETED/FAILED) → chunk_count → ingest-report.json
bulk_ingest_dir.py: collect_files → build_manifest
 → server-side POST /api/papers/ingest/dir ／ --via-http 每文件 POST /api/papers/ingest/files
 → poll_job（429 走 post_with_backoff）→ summarize → ingest-dir-report.json
```

**运维**

```
healthcheck.py: health_service.probe_all(注册表 + api) → 逐项 status/latency/reason → GET <alias>/_count
                → ensure_pipelines(dry_run) 漂移检查 → RESULT（必需依赖非 ok 即 exit 1）
acceptance.py : /health → /api/papers/ingest → /api/jobs/{id} → /api/papers/{id}[/file|/chunks]
 → OpenSearch _count(embedding:*) → /api/search(keyword|semantic|hybrid) → 无鉴权 401
reindex.py : targets → tasks.reindex_paper → 统计 PaperChunk 数
purge_deleted.py: deleted_papers → count_index_docs → opensearch.delete_by_paper_id + object_storage.delete_prefix
create_index.py: ensure_index → _reindex(wait_for_completion=false) → wait_for_task → 计数相等 → update_aliases
```

## 5. 不变量与踩过的坑

| 不变量/坑 | 说明 | 出处 |
|---|---|---|
| `k` 必须为正整数 | `bool` 也被拒（`isinstance(k, bool)` 先判），坏 CLI 参数**报错而不是静默记 0** | `metrics.py` |
| Hit Rate 分母是**查询**、Recall 分母是**标注数** | 无标注的查询命中不了（`0.0`）；Recall 的分母不是 `k`，重复 id 只计一次 | `metrics.py`, 86-97` |
| MRR **不受 `k` 限制** | 看全量排名，`0.0` 表示没有命中 | `metrics.py` |
| NDCG 的 0/0 保护 | `ideal <= 0` 时返回 `0.0` | `metrics.py` 的 `ndcg_at_k()` |
| `aggregate` 跳过脏值 | `bool` 与非数值不计入，`n` 反映实际观测数 | |
| 单个查询失败不中断整轮 | 记 `error` 字符串、指标置全 0，末尾打印 `success/failed` | `scripts/eval.py`, 492` |
| 报告默认带 UTC 时间戳名 | `report-<YYYYmmddTHHMMSSZ>.json`（Markdown 同名换后缀） | `scripts/eval.py`, 396-398` |
| **日志不写仓库根 + 单测不碰真机** | 日志 → `logs/{codex,app,eval}/`（已 gitignore）；pytest 只跑纯函数与内存 SQLite，真机验证放 `scripts/` 且自带清理 | `.gitignore:23-24`、`tests/conftest.py` |
| `extra_hosts` 陷阱 | Linux 的 Docker 引擎**不自带** `host.docker.internal`，根 compose 显式声明 `host-gateway`；不加则容器内四依赖全不可达 | `docker-compose.yml`, 24-26` |
| 容器内 `127.0.0.1` 是容器自己 | 应用容器化时五个依赖地址必须走 `host.docker.internal` 或同网络服务名 | `.env.example` |
| 数据目录变量只认 `infra/.env` | `docker compose` 只读 compose 同目录的 `.env`，写仓库根那份无效 | `.env.example` 的 `DOCLING_PAGE_BREAK` |
| `Dockerfile` 的监听参数 | CMD 用 `sh -c exec` 展开 `PAPER_API_HOST/PORT`；写死会让 compose 传参**被静默忽略** | `Dockerfile`、[project.md](../progress/project.md) |
| 评测脚本不硬编码 WSL | `_docker_argv` 按 `PAPERBOX_DOCKER_PREFIX` → `docker` → `wsl -e docker` 选择，Linux 上可用 | `build_eval_set.py`、[project.md](../progress/project.md) |
| `--resume` 的键是**相对路径** | 报告里 `relative`（或退回 `path`）；`status=skipped` 的行不算已完成 | `bulk_ingest_dir.py` |
| 429 以服务端 `Retry-After` 为准 | 有该头就用它（封顶 60s），没有才指数退避 + 25% 抖动 | `bulk_ingest_dir.py` 的 `retry_delay()` |
| 精排超时会**静默降级** | `RERANK_TIMEOUT` 默认 10 秒撑不住慢档精排（jina 0.276 s/候选，`top_k=10` ≈14s），表现为“能搜到但没重排”（`rerank.model=null`）；现役 int8 档只要 ≈3.2s，但队列单线程时等待由队列决定 | [project.md](../progress/project.md)、`.env.example` |
| `purge_deleted` 只清索引与对象 | `paper_chunks` 行**故意保留**（软删语义），且只处理 `deleted_at` 非空的行 | `purge_deleted.py`, 37-39` |

## 6. 配置项（键 → 默认值 → 作用 → 出处文件:行）

**应用侧（仓库根 `.env`）**

| 键 | 默认值 | 作用 | 出处 |
|---|---|---|---|
| `PAPER_API_BASE` / `PAPER_API_URL` / `PAPER_API_KEY` | `http://127.0.0.1:8077` / 空 | 评测与批量脚本的基址与 Bearer | `scripts/eval.py`, 378-384` |
| `PAPER_API_HOST` / `PAPER_API_PORT` | `0.0.0.0` / `8077` | 监听地址与端口（容器 CMD 也读） | `.env.example`、`Dockerfile` |
| `POSTGRES_DSN` | `postgresql+psycopg://…@127.0.0.1:5432/paperbox` | 权威 DSN，覆盖 `POSTGRES_*` 分项 | `.env.example` |
| `OPENSEARCH_URL` / `OPENSEARCH_INDEX` / `OPENSEARCH_ALIAS` | `http://127.0.0.1:9200` / `paper_chunks_v3` / `paper_chunks_current` | 索引与别名（读写走别名） | `.env.example` |
| `MINIO_ENDPOINT` / `MINIO_BUCKET` | `127.0.0.1:9000` / `paperbox` | 原件存储 | `.env.example` |
| `EMBEDDING_URL` / `EMBEDDING_BATCH_SIZE` | `http://127.0.0.1:8090` / `16` | 向量服务；批量必须与容器 `MAX_BATCH` 一致 | `.env.example` |
| `RERANK_ENABLED` / `RERANK_MODEL` / `RERANK_MODEL_FILE` / `RERANK_MAX_BATCH` / `RERANK_TIMEOUT` / `RERANK_CANDIDATES` | `true` / `temsa/mmarco-mMiniLMv2--H384-v1-onnx-cpu-qint8` / `model.onnx` / `4` / `10`（本机 `.env`=60）/ `5` | 精排开关、模型与 ONNX 文件、限批、超时、候选倍数（换档不用改代码，见 06 篇 [#6](#6-配置项键--默认值--作用--出处文件行)） | `.env.example` |
| `RRF_KEYWORD_WEIGHT` / `RRF_SEMANTIC_WEIGHT` | `1.0` / `1.0` | RRF 融合权重（sweep 结论：保留等权） | `.env.example`、[project.md](../progress/project.md) |
| `QUERY_REWRITE_*` | `false` / 空 / `512` / `300` / `10` | 服务端查询改写（含 CJK 才改写） | `.env.example` |
| `SEARCH_LOG_ENABLED` / `SEARCH_LOG_RESULTS_LIMIT` | `true` / `20` | 检索日志（评测调用同样落库） | `.env.example`、[project.md](../progress/project.md) |
| `INGEST_MAX_FILE_MB` / `INGEST_LOCAL_ROOTS` | `100` / 空（**`/ingest/dir` 关闭，404**） | 上传大小上限（`bulk_ingest_dir.py` 客户端预筛也读它）；目录导入白名单，仅 PDF 与 app 同机时可用 | `.env.example`, 271` |

**容器侧（`infra/.env`，只被 compose 插值读取）**

| 键 | 默认值 | 作用 | 出处 |
|---|---|---|---|
| `POSTGRES_DATA_DIR` | `./data/postgres` | PG 数据卷挂载 | `infra/docker-compose.yml` |
| `OPENSEARCH_DATA_DIR` | `./data/opensearch` | OpenSearch 数据卷 | `infra/docker-compose.yml` |
| `MINIO_DATA_DIR` | `./data/minio` | MinIO 数据卷 | `infra/docker-compose.yml` |
| `EMBEDDING_MODELS_DIR` | `./data/embedding-models` | 模型缓存卷（`FASTEMBED_CACHE_PATH=/models`） | `infra/docker-compose.yml`, 90` |
| `PAPERBOX_BIND_IP` | `0.0.0.0` | 依赖端口绑定地址；服务器可设 `127.0.0.1` | `infra/docker-compose.yml`, 52, 70-71, 102` |
| `POSTGRES_PASSWORD` / `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` | 必填 | 凭据 | `infra/.env.example` |
| `EMBEDDING_MODEL` / `RERANK_MODEL` / `RERANK_MODEL_FILE` / `RERANK_MAX_BATCH` / `ORT_THREADS` / `MAX_BATCH` | 见文件 | 模型与资源（本机 9GB WSL 实测安全值） | `infra/.env.example` |
| `OPENSEARCH_ADMIN_PASSWORD` | `ChangeMe-Initial-Admin-2026!` | 安全插件关闭时**不参与校验**，仅防明文进仓库 | `infra/docker-compose.yml` |

**脚本级环境变量**

| 键 | 默认 | 作用 | 出处 |
|---|---|---|---|
| `PAPERBOX_DOCKER_PREFIX` / `PAPERBOX_PG_CONTAINER` | 自动探测 / `paperbox-postgres` | 覆盖 docker 调用前缀（如 `wsl -e`、`docker -H tcp://…`）；`psql` 运行所在容器名 | `scripts/build_eval_set.py`, 48` |

**运维脚本总表**

| 脚本 | 作用 | 主要参数 | 幂等 | 碰真机数据 | 退出码 |
|---|---|---|---|---|---|
| `healthcheck.py` | 六依赖（含解析后端 docling，未配 `DOCLING_URL` 时报 `disabled`）+ API 健康检查与文档数；**总是真探**（`use_cache=False`，绕开 `/health` 的结论缓存） | 无 | 是（只读） | 只读 | `0` 全通 / `1` 有失败（`healthcheck.py`） |
| `acceptance.py` | plan plan 第 38 节 端到端验收 9 项 | `--api`、`--url` | 否（会真导入一篇 arXiv PDF，判重则复用） | **写**：导入论文 | `0` 全 PASS / `1` 有 FAIL（`acceptance.py`, 118`） |
| `reindex.py` | 重建 chunks/向量/索引 | `<paper_id…>`、`--missing`、`--degraded`（+`--degraded-stage`/`--degraded-code`）、`--degradations`、`--parser-backend`、`--dry-run` | 是（重建同输入同输出） | **写**：删旧 chunks 重写索引（`--dry-run`/`--degradations` 只读不写） | `0` 无失败 / `1` 有失败（`reindex.py`, 228`） |
| `purge_deleted.py` | 清已删论文的索引文档与 MinIO 对象 | `--dry-run` | 是 | **写**：删索引文档 + 对象（PG 行保留） | 无残留 `0`；有失败 `1`；`--dry-run` 恒 `0`（`purge_deleted.py`, 96, 101`） |
| `check_consistency.py` | 三端（PG/MinIO/OpenSearch）只读对账，列出缺失/孤儿/删除残留（解析产物单列 `cache objects`，不算 problem） | `--no-fail`、`--parser-papers` | 是（只读） | 只读 | 有漂移 `1` / 无漂移 `0` / `--no-fail` 恒 `0`（`check_consistency.py`） |
| `refresh_index_metadata.py` | 批量改写已索引文档的元数据快照（不重算向量） | `--dry-run`、`--paper-id`、`--limit`、`--no-mapping` | 是（同元数据同输出） | **写**：`PUT _mapping` + 每个 chunk 一条 partial update | 全成功 `0` / 有失败 `1`（`refresh_index_metadata.py`） |
| `bulk_ingest.py` | 按 arXiv 清单串行导入 | `--file`、`--limit`、`--resume`、`--dry-run`、`--out`、`--timeout`、`--poll-interval`、`--base-url`、`--api-key` | 否（`--resume` 靠 `arxiv_id` 跳过） | **写**：批量导入 | 无失败 `0`；有失败 `1`；`--dry-run` `0`；`--limit<=0` `2`（`bulk_ingest.py`, 289, 393`） |
| `bulk_ingest_dir.py` | 导入一个文件夹 | `--root`(必需)、`--glob`、`--no-recursive`、`--limit`、`--via-http`、`--resume`、`--dry-run`、`--max-file-mb`、`--out`、`--timeout`、`--poll-interval` | 否（`--resume` 按相对路径跳过） | **写**：批量导入 | 无 error 且 `failed=0` 且 `rejected=0` → `0`，否则 `1`；root 非目录 / `--limit<=0` → `2`（`bulk_ingest_dir.py`, 504-506, 592`） |
| `create_index.py` | 幂等建索引/别名；`--migrate-from` 迁移并切别名 | `--index`、`--alias`、`--migrate-from`、`--poll-interval`、`--task-timeout` | 是 | **写**：建索引/切别名（**不删旧索引**） | `verify` `0/1`；`migrate` `0/1/2`（, 246`） |
| `build_eval_set.py` | 由 spec 生成定标集 | `--spec` | 是（同输入逐字节同输出） | 只读（`psql` 只发 select） | 正常 `0`；`psql` 失败抛 `RuntimeError` |
| `build_arxiv_ids.py` | 从 arXiv API 生成语料清单 | 无 | 否（话题/条数为常量，结果随 arXiv 变化） | 否（只打外网 + 写文件） | 正常 `0` |

## 7. 测试位置与覆盖（tests/xxx.py → 覆盖什么）

| 文件 | 覆盖 |
|---|---|
| `tests/test_metrics.py` | 四个指标的正反例、手算 NDCG（`gain=2**grade-1`，`discount=log2(rank+1)`）、`k` 越过结果长度、空排名、`k` 必须为正（`test_metrics.py`）、`aggregate` 的均值/扁平行/空输入/跳过失败查询 |
| `tests/test_bulk_ingest_dir.py` | 客户端纯函数：`.pdf` 预筛（含隐藏/临时后缀）、`**` glob、遍历与 `--limit`、清单拆分与相对/绝对路径、`Retry-After` 优先与封顶、退避增长与抖动、`--resume` 往返、计数、控制台按 `error_code` 分组、`--dry-run` 不发请求、root/limit 用法错误（`test_bulk_ingest_dir.py`） |
| `tests/conftest.py` | 内存 SQLite 会话（`sqlite+pysqlite:///:memory:`）；四个部分唯一索引已用 `sqlite_where` 重建、在单测里真实生效（`conftest.py` 的说明与 `_sqlite_table` 的重建循环）——这是“单测不碰真机”的落地方式 |
| `tests/test_consistency.py` | 三端对账：缺失对象/孤儿对象/缺失索引/缺失 chunk/孤儿文档/删除残留/坏 store（一个挂了另两个照样答）/未传 client |
| `tests/test_index_snapshot.py` | 索引映射与 chunk 文档形状：新字段类型、tag 按 kind 分列、`identifiers` 形状、`embedding` 仍是 1024 维 knn |
| `tests/test_refresh_index_metadata.py` | 快照刷新：每 chunk 一条 partial update（不含 embedding/text）、先 mapping 后文档、跳过软删与无 chunk 论文、`--dry-run`/`--paper-id`/`--no-mapping`、SQL 选择列覆盖 ORDER BY 列 |
| `tests/test_paper_list_filters.py` | `GET /api/papers` 过滤（venue/年份区间/paper_type/tag）+ `PaperOut` 新列序列化 |
| `tests/test_purge_deleted.py` | `purge_deleted.py`：默认只对账不删 PG 行、`--hard` 逐表删净 |

**无单元测试的真机脚本**：`scripts/eval.py`、`scripts/build_eval_set.py`、`scripts/build_arxiv_ids.py`、`scripts/healthcheck.py`、`scripts/acceptance.py`、`scripts/reindex.py`、`scripts/purge_deleted.py`、`scripts/bulk_ingest.py`、`scripts/create_index.py` —— 它们的设计全部依赖真实服务，验收靠实跑（`logs/app/*.log`、`logs/eval/`）。

## 8. 未做 / 已知缺口

- **报告缺语言维度**：`format_markdown` / `group_summary` 只按 `mode|rerank` 分组，`docs/progress/project.md` [#10](../progress/project.md#10-p1-评测基线2026-09-12语料-66-篇--2883-chunks)/[#11](../progress/project.md#11-中文检索修复做了什么量到了什么2026-09-12spec-p1-h-节) 里按 EN/ZH 拆的数字是在报告之外另行聚合的，脚本本身不产出。
- **无指标阈值门禁**：评测退出码只反映“有没有 HTTP 失败”，不反映指标是否达标（`scripts/eval.py` 的 `main()`），回归需要人读报告。
- **评测串行执行**：查询 × mode × rerank 逐次调用（`scripts/eval.py` 的 `main()`），基线 300 次调用、开启精排时单次可达 ≈20–31s（[project.md](../progress/project.md), 488`）。
- **`report-placeholder.*` 仅留档**：那是 6 篇语料时的占位跑，不可与基线直接比较（[README.md](../../evals/README.md)）。
- **日志无轮转**：`logs/app/paperbox-api.log` 已 61 万字节级，仓库没有轮转/清理策略；`logs/` 整体 gitignore（`.gitignore:24`）。
- **数据目录口径不一致（未确认）**：`infra/.env` 实测 `POSTGRES_DATA_DIR=/var/lib/paperbox-data/pg`，而其余三个数据目录变量指向 `<仓库同级>/paperbox-data\{…}`。差异原因未核实（未跑 `docker compose config` 验证解析结果）。
- **`healthcheck.py` 的 DSN 解析未确认**：读到的是 `host_port(env.get("POSTGRES_DSN", …)[-1])`（`scripts/healthcheck.py`），`[-1]` 的语义无法自文本解释——疑似读取工具对凭据片段做了脱敏遮盖，未在真机验证其实际行为。
- **服务器侧动作未执行**（[project.md](../progress/project.md)）：`PAPERBOX_BIND_IP=127.0.0.1` 收敛依赖端口、按服务器内存放大 `ORT_THREADS`/`MAX_BATCH`/`RERANK_MAX_BATCH`/`OPENSEARCH_JAVA_OPTS`、三处数据搬迁（`pg_dump` / `mc mirror` / OpenSearch `_reindex`，**勿重算向量**）。
- **`purge_deleted.py` 的边界 + 标注质量无工具**：前者只处理 `deleted_at` 非空的论文，报告里 `0 chunk doc(s)` 不代表异常；后者靠 `queries-spec.json` 的 `note` 人工把关，仓库没有标注审计工具（[README.md](../../evals/README.md)）。

## 9. SRW 评测旁路

OpenSearch 自带 Search Relevance Workbench（插件 `opensearch-search-relevance` + `opensearch-ubi` 3.6.0；
UI 未部署，只用 REST）。**定位是第二套独立工具，用来交叉验证 `scripts/eval.py` 的结论，不替换它**：
SRW 没有 PG join、没有 EN/ZH 分组、没有 per-query 明细，粒度也只能是"一篇论文一个文档"。

### 9.1 对象与脚本

| 对象 | 名字 | 说明 |
|---|---|---|
| 代表索引 | `paper_repr` | 30 文档，`_id = paper_id`，`title/abstract/text/embedding`（text = 前 3 个 chunk 拼接） |
| 查询集 | `paperbox-{all-60,en-50,zh-10}` | 从 `evals/queries.jsonl` 1:1 导入 |
| 判定集 | `paperbox-labels-{all,en,zh}` | 从 `evals/labels.jsonl` 1:1 导入（论文级 grade 1\|2） |
| 检索配置 | `paperbox-bm25`（title^2+abstract+text）/ `paperbox-knn`（`neural` 走远程模型）/ `paperbox-hybrid-plain`（无管道）/ `paperbox-hybrid-minmax`（管道 `paperbox-norm-minmax`）/ `paperbox-hybrid-rrf60`（管道 `paperbox-rrf60`，`rank_constant=60`） | 应用侧的 hybrid 是**应用里算的 RRF**，SRW 复现不了，只能用 OS 原生管道作近似 |
| 远程模型 | connector `paperbox-fastembed-e5` + 模型 `paperbox-e5-local` | 转发本机 fastembed `/v1/embeddings`，OS 内不加载模型、不动 1GB 堆 |

- `scripts/srw_setup.py build|status|cleanup`：幂等建房。`cleanup` 只删 manifest 登记过的对象（`--with-model`/`--with-index` 才动模型/索引）。
- `scripts/srw_experiments.py run [--optimizer]|collect|compare`：跑实验 → 聚合到 `evals/report-srw.json|md` → 与生产基线对撞（`--baseline`）。
- 本地状态 `evals/srw/`（manifest 记 id、compare 记对撞结果）**不入 git**，与 `evals/report-*.json` 同规矩。

### 9.2 实测（30 篇语料，NDCG@10 / MRR）

点测（每配置 × 每查询一个变体，变体全部 `COMPLETED`）：

| 配置 | all(60) | en(50) | zh(10) |
|---|---|---|---|
| `bm25` | 0.8888 / 0.9069（n=51，**9 条零命中**） | 0.89 / 0.905 | 0.83 / 1.0（**n=1**，9 条零命中） |
| `knn` | 0.9292 / 0.9342 | 0.929 / 0.931 | 0.93 / 0.95 |
| `hybrid_minmax` | 0.9267 / **0.9417** | 0.926 / **0.94** | 0.93 / 0.95 |
| `hybrid_rrf60` | 0.9258 / 0.9408 | 0.925 / 0.939 | 0.93 / 0.95 |

HYBRID_OPTIMIZER（3 归一化 × 3 组合方式 × 权重 0.0→1.0 步长 0.1 = 66 组合；变体 660/3300/3960 **全部 COMPLETED，零 ERROR**）：

| 集合 | 最佳（NDCG@10） | 最差 |
|---|---|---|
| zh | 0.93 `geometric_mean + min_max + [0.3,0.7]`（多组并列 0.93） | **0.539**（任何组合方式的 `[1.0,0.0]` 纯词法） |
| en | **0.9362** `arithmetic_mean + l2 + [0.1,0.9]`（纯语义 0.9292） | 0.885 `[0.9,0.1]` |
| all | 0.9352 `arithmetic_mean + l2 + [0.1,0.9]` | 0.8315 |

en 的权重曲线（`l2 + arithmetic_mean`，`[词法, 语义]`）：
`[0.0,1.0]=0.929 → [0.1,0.9]=0.9362 → [0.3,0.7]=0.9276 → [0.5,0.5]=0.918 → [0.7,0.3]=0.9066 → [1.0,0.0]=0.89`。

**怎么读这两张表**：

1. **配置族排序两边一致**：SRW `knn > hybrid > bm25`，生产 `semantic > hybrid > keyword`（`evals/srw/compare.json` 的 `order_agrees=true`）。
2. **融合的收益/代价两边也一致**：两个工具都是"融合提高 top-1/MRR、降低 NDCG@10 与 recall"。SRW en：`hybrid_minmax` MRR 0.94 > `knn` 0.931，NDCG@10 0.926 < 0.929；生产：hybrid MRR 0.9006 > semantic 0.8611、HR@1 0.85 > 0.767，而 NDCG@10 0.7611 < 0.8106。**只看 NDCG@10 会把融合判成"退步"**。
3. **词法侧权重的最优点在语义端**：score 级融合最佳点是词法 0.1（en 0.9362 / all 0.9352），词法权重再涨就单调掉；中文侧任何语义权重 ≥0.1 都饱和在 0.93，纯词法塌到 0.539。这是调权重的先验，但**不能直接搬**：生产用的是 RRF（秩级），与这里的 score 级归一化融合不是一回事。

### 9.3 交叉验证的**口径**（引用时必带）

两套工具评的是不同表面（生产 = chunk 索引 + 论文聚合；SRW = 合成代表索引 `paper_repr`），所以**绝对值不可比**（SRW 系统性偏高：en 上 bm25 0.89 vs 生产 keyword 0.6396，knn 0.929 vs semantic 0.8106）。

逐查询 NDCG@10 的 Spearman（en 50 条）：`bm25/keyword` 0.405、`knn/semantic` 0.387、`hybrid_rrf60/hybrid` 0.471。
**同工具内部**的参照系：`keyword↔semantic` **0.224**、`semantic↔hybrid` 0.477、`keyword↔hybrid` 0.712 ——
也就是说"两条不同检索路径的逐查询难度排序"本来就不怎么相关，0.4 这个量级是这类指标的常态，不是工具缺陷。**"逐查询相关性 ≥0.8"这种门槛是拍脑袋的，别写进验收**；SRW 能用的是
①配置族排序 ②参数扫描的相对趋势。绝对指标永远看 `scripts/eval.py`。

### 9.4 跑之前必须满足的前提（都是踩出来的）

1. **推理队列要够深**：`INFERENCE_QUEUE_DEPTH` 现为 512（按单次交互检索定得太浅时，参数扫描一次几百个并发神经检索
 瞬间打满 → `/info` 的 `rejected` 累计到 10141、SRW 变体 90% 报 `inference queue full (depth=32, workers=1)`；
 **放远端连接池完全没用，瓶颈在这条队列**；实测扫描期峰值 `waiting=38`，`rejected` 归零，三集合 660/3300/3960 变体零 ERROR）。定值规矩见 `04-embedding.md` [#4](04-embedding.md#4-调用链从入口到落地逐跳带函数名)b。
2. **ml-commons 两个设置**：`trusted_connector_endpoints_regex` 追加本机域（**整列表替换语义**，脚本先读当前生效值再追加，别手写列表）、`connector.private_ip_enabled=true`。
3. **connector 要有 `client_config`**：默认 `max_connection=30 / read_timeout=30 / max_retry_times=0`；改它必须**先退服模型**（否则 400 `models are still using this connector`）。`description` 只能 ASCII、`credential` 不能为空。
4. **创建调用是 PUT**（`query_sets` 的采样变体才是 POST，缺 `ubi_queries` 会 409；其余 POST → 405）；**被实验引用的对象删不掉**，所以 setup 是"同名复用"，重建要先 `cleanup`（先删实验再删对象）。
5. **零命中 ≠ 出错**：某配置对某查询返回 0 命中时 SRW 不落评测结果，`collect` 把它们记进 `no_result_queries`（BM25 对 10 条中文查询 9 条零命中，就是这个现象，不是 bug，也不是"小样本平均"）。
6. **取数要用 scroll**：优化器实验有 `查询数 × 66` 条结果（en 3300 条），写死 `?size=` 会**静默截断**，让报告出现"n=33/50"和"只剩 42 个组合"的假象。`srw_experiments.py::scan()` 用 scroll 并核对 `total`。

### 9.5 缺口

- **LLM-as-a-Judge 未做**：需要一条 LLM connector，而根 `.env` 里目前没有可用的 LLM 凭据（`QUERY_REWRITE_*` 键不存在，只有 `PAPER_API_KEY`）。
- **`paper_repr` 是合成物**：它比真实 chunk 索引好检索，任何来自 SRW 的绝对数字都不进 progress/验收。
- **换 embedding 模型后 `paper_repr` 整体作废**：它的向量与 connector 的 `model` 参数都是旧模型的 ——
 重跑 `uv run python scripts/srw_setup.py build` 幂等刷新（runbook：`docs/architecture/04-embedding.md` [#9](04-embedding.md#9-换-embedding-模型-runbook)）。
- **不支持 `size` 查询参数**（要放 body）、**等待时间不可观测**（只有计数）。

---

## 10. 后端 A/B：native vs python

**为什么要专门一套口子**：`SEARCH_BACKEND` 有两套实现，但两条路径的**出口是同一个** `list[ChunkHit]`，所以可以用同一批标签、同一台服务、逐请求切换后端来对撞 —— 这比"换开关跑两轮"干净，因为机器状态、语料、模型、时间窗口全都相同，只有后端不同。

**怎么跑**（两步，第二步才给结论）：

```bash
uv run python scripts/eval.py --modes hybrid --rerank both --backend python,native \
 --out evals/report-m5-backend-ab.json --markdown evals/report-m5-backend-ab.md
uv run python scripts/compare_backends.py --report evals/report-m5-backend-ab.json \
 --out evals/report-m5-ab-compare.json --markdown evals/report-m5-ab-compare.md
```

- `scripts/eval.py` 的 `--backend` 接受 `default`（**不发该字段**，测部署默认）或逗号分隔的后端名；
 `parse_backends`校验，非法值直接拒。后端名会进 `group`（`mode|rerank|backend`）
 所以**一份报告里同时躺着两条路径的逐查询结果**（`per_query[].group`）。
- `scripts/compare_backends.py`做**配对 bootstrap**：同一 `query_id` 的两条记录配成对
 重采样 10000 次出 95% CI（`bootstrap_ci`），判定词是 `win` / `loss` / `indistinguishable`（`verdict_for` ：**CI 跨 0 一律算无法区分**，不许把"看起来高"当赢）。
 方向固定为 **候选 − 基线**（`BASELINE_BACKEND="python"`），报告头部会写明谁减谁。
- **同深度对比**（`common_depth_metrics`）：每条查询取 `K* = min(两列表长)` 再算 NDCG/recall。
 这条**必须有**：native 折叠后能填满 `top_k`（实测 9.7 篇），python 只聚合命中的 chunk（实测 4.3 篇），不同长度下 `ndcg@10`/`recall@10` 天然偏向列表长的一侧。

**判据**：「**CI 不跨 0 且 |Δ| ≥ 0.01**」；三条主指标同列（`ndcg@10` + `mrr` + `hit_rate@1`）
延迟看 p50/p95 不比基线慢 20% 以上；中文组 n=10（一条查询翻盘即 0.1）只作方向性参考、不作判据。

**结果（60 查询 × 2 后端 = 120 请求，0 失败）**：`hybrid|off` 两条路径**逐位相同**（同深度 Δ 恰好 `+0.0000`、CI 宽度 0）；`hybrid|on` 的 `ndcg@1/3/5`、`mrr`、`hit_rate@1`、同深度 `ndcg@K*` 全部 CI 跨 0，`ndcg@10 +0.0231`（CI `[+0.0042, +0.0431]`）与
`recall@10 +0.0944`、`recall@5 +0.0444` 为 native 胜出，`p50` 6640 → 5458 ms（`−17.8%`）。
**结论：门槛级无回退，`SEARCH_BACKEND` 定档 `native`**（`python` 保留为基线与降级路径）。
数字与修前/修后对照见 `docs/progress/search-native.md` [#8.9](../progress/search-native.md#89-m5原生-hybrid--collapse-的-ab2026-10-01)–[#8.11](../progress/search-native.md#811-定档search_backendnative2026-10-01主人拍板)，契约见本文件 [10. 后端 A/B](#10-后端-abnative-vs-python)。

**工具自身的坑（改它之前先看）**：

- **分组键必须从 group 名里拆 backend**：`--backend a,b` 时 eval 把后端名拼进 `group`，整组名当键分组
 会把两个后端分到两组、配对全空。
- **CI 跨 0 只能说"当前样本量下无法区分"**，不能写成"略好/略差"（表述已在工具里钉死）。
- **`PRIMARY_METRICS` 是判定的唯一入口**，改判定规则改它 + `decide()`，别在下游脚本里另起一套。

**缺口**：中文组样本量不足以做门槛判定（唯一真缺口）；LLM-as-a-Judge 仍缺 `QUERY_REWRITE_*` 凭据，它审计的是**标签**不是系统，两臂共用同批标签时系统性偏差在配平比较中抵消，所以不影响本判定。
