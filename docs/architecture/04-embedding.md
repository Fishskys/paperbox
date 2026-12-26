# 向量与重排序服务

Paperbox 仅通过 HTTP 使用外部向量和精排服务，不安装或管理模型。

## 提供商列表

源码部署编辑根 `.env`，单机安装编辑 `deploy/advanced.env`。两个列表都是单行 JSON 数组，默认 `[]`。以下为示例，模型 ID 和维度以实际服务为准：

```dotenv
EMBEDDING_PROVIDERS=[{"name":"office","url":"https://a.example.org","model":"vector-a","dimension":384},{"name":"lab","url":"https://b.example.org","model":"vector-b","dimension":768}]
EMBEDDING_PROVIDER=office
RERANK_PROVIDERS=[{"name":"office","url":"https://a.example.org","model":"rank-a"},{"name":"lab","url":"https://b.example.org","model":"rank-b"}]
RERANK_PROVIDER=lab
RERANK_ENABLED=true
```

新增时在对应数组末尾追加对象。同一列表内 `name` 必须唯一；同一服务的不同模型可用不同名称。`url` 是 HTTP(S) 根地址，不带 `/v1`，`model` 是服务端模型 ID。向量项必须填写正整数 `dimension`，还可指定 `send_title` 和 `health_mode`（仅用于健康探针）。每项可独立填写 `api_key`；仅保存在本机私有配置中。

两类服务各选一项，互不影响。选择名称后使用该条目的完整配置，不继承单服务密钥。名称留空时沿用下方单服务字段，不自动取列表第一项。精排另受 `RERANK_ENABLED` 控制。修改后重启 API；单机安装执行 `./paperbox stop` 和 `./paperbox start`。新增候选项不改变索引，切换向量空间前按下方换模步骤重建。

## 单服务兼容配置

源码部署编辑根 `.env`，单机安装编辑 `deploy/advanced.env`。模型和维度均无默认值，安装时可留空。后续接入时按需配置：

1. `EMBEDDING_URL` 和 `RERANK_URL` 是 API 进程可访问的服务根地址，不含 `/v1`。容器中的 `127.0.0.1` 指容器自身。
2. `EMBEDDING_MODEL` 和 `EMBEDDING_DIMENSION` 必须与外部服务和索引一致。`EMBEDDING_TEXTS_PER_REQUEST` 默认 16，应符合服务限制。
3. 精排默认关闭。接入时配置 `RERANK_MODEL` 并设 `RERANK_ENABLED=true`。按需分别填写 `EMBEDDING_API_KEY`、`RERANK_API_KEY`。

未指定维度时，新索引不声明向量字段。为已有全文索引接入向量时，需先按目标维度准备索引并重嵌已有文档，单改配置不会补写向量。

## 调用契约

- `POST /v1/embeddings` 传 `model`、`input`、`input_type`。查询为 `query`，切块为 `document`。仅文档且 `EMBEDDING_SEND_TITLE=true` 时传可用标题。应用校验返回模型、顺序、条数与维度。
- `POST /v1/rerank` 传 `model`、`query`、`documents` 和可选 `top_n`。失败时保留一阶段排序。更换精排不需要重算向量。
- `GET /v1/models/{id}` 不加载权重。健康探针检查类型与模型 ID，嵌入还检查维度。冷模型读 `dimension_configured`，已加载模型读 `dimension`。启动时还与 OpenSearch 映射对账。登记成功不代表权重可用，部署后应实际调用两个接口。

## 9. 换 embedding 模型 runbook

**从未归一化的索引切换时**，模型名和维度不变，启动检查及 `--auto` 无法发现尺度变化。暂停读写，在独立目标索引中全量重建。执行 `uv run python scripts/reindex.py --dry-run` 确认覆盖全库，再去掉 `--dry-run`。核验文档向量范数和检索结果后切换索引并重启 API 清空查询缓存。不要混用新旧向量。

更改向量模型、权重、池化、归一化或文档前缀时，即使维度不变也要重新编码。更改标题传递策略时，如果模型使用标题，也要重算。仅改变精排模型不影响索引。

1. 确认外部服务支持目标模型、输入字段和预期维度。
2. 在应用配置中选择模型与维度。暂停写入，准备目标索引，重启应用，避免新旧向量混用。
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

`embedding_service.embed_text` 对无标题的 query 使用进程内 LRU，`QUERY_VECTOR_CACHE_SIZE` 默认 256，范围 0～4096，0 同时关闭缓存和并发合并。键包含端点、模型、维度及原始查询的 SHA-256，不保存查询原文。相同键的并发请求共享一次推理，失败不缓存；返回独立列表。能无损表示时使用 float32，否则保留 float64。缓存用量随向量维度变化。文档、搜索结果和权限判断不缓存。若原地替换同名模型权重或检索前缀，需重启 API 进程清空缓存。
