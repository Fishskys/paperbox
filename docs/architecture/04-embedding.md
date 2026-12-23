# 向量与重排序服务

Paperbox 负责切块、选择模型和提供上下文；独立的 local-onnx 负责模型加载、前缀、分词、池化、归一化及推理调度。应用无需安装模型推理依赖。

## 部署与配置

1. 在独立的 local-onnx 源码目录执行 `docker build -t local-onnx/server .`，也可以在 `infra/.env` 指定 `LOCAL_ONNX_IMAGE`。检查 `/info` 中向量模型的 `normalization` 为 `l2`。
2. [服务配置](../../infra/.env.example) 通过 `MODEL_CATALOG` 挂载[模型清单](../../infra/models.yaml)，权重目录 `EMBEDDING_MODELS_DIR` 默认持久化在 `infra/data/embedding-models`。首次加载需要可用的权重缓存或下载源。执行 `docker compose -f infra/docker-compose.yml up -d --force-recreate embedding`。
3. [应用配置](../../.env.example) 的 `EMBEDDING_URL` 和 `RERANK_URL` 使用根地址，不带 `/v1`。本机默认 `http://127.0.0.1:8090`，同一容器网络可用 `http://embedding:8090`。服务默认仅向宿主机回环地址发布。启用 `LOCAL_ONNX_API_KEY` 时分别设置 `EMBEDDING_API_KEY` 与 `RERANK_API_KEY`。
4. 在根 `.env` 设置 `EMBEDDING_MODEL`、`EMBEDDING_DIMENSION` 和 `RERANK_MODEL`，覆盖[默认配置](../../app/core/inference.toml)。重启 API。`EMBEDDING_BATCH_SIZE` 不得超过服务 `MAX_BATCH`（本部署均为 16），模型的 `batch_size` 独立控制单次前向条数。

## CPU 与内存

Paperbox 的推理容器默认 `ORT_THREADS=4`，与请求并发 `INFERENCE_WORKERS=2` 分开设置。`INFERENCE_BLAS_THREADS=1` 和 `INFERENCE_TOKENIZERS_PARALLELISM=false` 分别限制 OpenBLAS 和分词器的额外线程池。默认清单要求支持 `max_batch_tokens` 的 local-onnx 镜像。两个模型均在单个请求内按长度排序，每次前向最多 8 条、填充后预算为 512 个 token，单条超出预算时单独推理，不额外截断。HTTP 输入上限独立设置。自定义 `MODEL_CATALOG` 时以挂载的清单为准。

`INFERENCE_MALLOC_ARENA_MAX=4` 映射为容器内的 `MALLOC_ARENA_MAX`，限制 glibc 分配池数量，不是内存上限。比较不同配置时分别测量单条查询、批量请求和空闲卸载后的 RSS。默认空闲期为 86400 秒，验证回收时可在独立容器中缩短 `IDLE_TTL_SECONDS`。

## 调用契约

- `POST /v1/embeddings` 传 `model`、`input`、`input_type`。查询为 `query`，切块为 `document`。仅文档且 `EMBEDDING_SEND_TITLE=true` 时传可用标题。服务按清单展开前缀，不含 `{title}` 就忽略标题。默认 E5 无前缀，mean 池化后输出 1024 维 L2 单位向量。应用校验返回模型、顺序、条数与维度。
- `POST /v1/rerank` 传 `model`、`query`、`documents` 和可选 `top_n`。默认 `hindsight-ai/hs-rerank-1`，失败时保留一阶段排序。更换精排不需要重算向量。
- `GET /v1/models/{id}` 不加载权重。健康探针检查类型与模型 ID，嵌入还检查维度。冷模型读 `dimension_configured`，已加载模型读 `dimension`。启动时还与 OpenSearch 映射对账。登记成功不代表权重可用，部署后应实际调用两个接口。
- `/health` 的 `queue` 显示排队与超时，`loaded_models` 显示驻留状态。由 local-onnx 管理并发、空闲回收和容量淘汰。

## 9. 换 embedding 模型 runbook

**从未归一化的 E5 索引切换时**，模型名和维度不变，启动检查及 `--auto` 无法发现尺度变化。暂停读写，在独立目标索引中全量重建。执行 `uv run python scripts/reindex.py --dry-run` 确认覆盖全库，再去掉 `--dry-run`。核验文档向量范数和检索结果后切换索引并重启 API 清空查询缓存。不要混用新旧向量。

更改向量模型、权重、池化、归一化或文档前缀时，即使维度不变也要重新编码。更改标题传递策略时，如果模型使用标题，也要重算。仅改变精排模型不影响索引。

1. 在清单登记权重、维度和前缀，重建服务容器并确认模型可用。
2. 在根 `.env` 选择模型与维度。暂停写入，准备目标索引，重启应用，避免新旧向量混用。
3. **索引**：维度没变 → 不用动索引；维度变了 → `knn_vector` 不可原地改，先
   `uv run python scripts/create_index.py --index paper_chunks_vN+1`（新物理索引；**不要**用
   `--migrate-from`，它现在会在维度不同时拒绝——`_reindex` 原样拷贝向量，跨维度必然是错的），并把 `OPENSEARCH_INDEX` 指过去。
4. **整库重嵌**（三条路等价，选顺手的）：
   * **API/界面**：`POST /api/papers/reindex`（WebUI 是论文库里的「重建全库索引」按钮）。
     先 `dry_run=true`（默认）看"选几篇、为什么"，确认后带 `dry_run=false` 才排队 ——
     整库是小时级操作，不能挂在一次请求上。换模型时它自己会报
     `embedding_model_changed`（整库范围），不用你记着"这次该全跑"。
   * **脚本**：`uv run python scripts/reindex.py --auto --dry-run` 先看清单（同一套检测），去掉 `--dry-run` 真跑（按 `--parser-backend` 戳或 `--degraded` 收窄的用法见 [03-parsing-chunking.md](03-parsing-chunking.md)）。
   * 界面/API 与脚本**共用同一份选择与检测实现**（`app/services/reindex_service.py`），只有执行方式不同：脚本在本进程同步跑（可 Ctrl-C），端点按论文入队。
   每篇论文重走 chunk→embed→index，解析产物有缓存，开销主要在 embedding。
5. **验收**：`GET /api/consistency` 看 `embedding_models.{chunks,documents}`——重嵌完成后应只剩一个
   模型名；没重嵌完的论文若两侧模型不一致，会以 `embedding_model_mismatch` 出现在 problems 里。
6. **SRW 旁路**：`paper_repr` 的向量与 connector 的 `model` 参数都是旧模型的，重跑
   `uv run python scripts/srw_setup.py build` 幂等刷新（详见 `docs/architecture/10-eval-ops.md` [#9](10-eval-ops.md#9-srw-评测旁路)）。
7. **评测**：换模型后旧基线作废，重跑 `scripts/eval.py` 出新基线再谈指标。

## 查询向量复用

`embedding_service.embed_text` 对无标题的 query 使用进程内 LRU，`QUERY_VECTOR_CACHE_SIZE` 默认 256，范围 0～4096，0 同时关闭缓存和并发合并。键包含端点、模型、维度及原始查询的 SHA-256，不保存查询原文。相同键的并发请求共享一次推理，失败不缓存；返回独立列表。能无损表示时使用 float32，否则保留 float64。1024 维时默认满载向量数据约 1～2 MiB，另有少量键和容器开销。文档、搜索结果和权限判断不缓存。若原地替换同名模型权重或检索前缀，需重启 API 进程清空缓存。
