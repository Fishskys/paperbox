# 升级指引

## 0.11.0 → 0.12.0

本次无需数据库迁移、存储搬迁或索引重建。先排空任务，保留原来的文件路径或卷、模型配置和旧版程序。不要重新初始化实例。

1. **独立安装包**：使用新版启动脚本，按[单机安装包](#单机安装包)操作。升级自动保存的是配置快照，不含数据库、索引或 PDF。需要数据库备份时，在替换程序前用旧版执行 `./paperbox backup`。
2. **源码或 Compose**：源码部署执行 `uv sync --locked`，在 `frontend/` 执行 `npm ci` 和 `npm run build`，更新静态资源并重启 API。Compose 部署同步更新 API、WebUI 和卷挂载，确认文件卷仍指向原数据。
3. **验收**：确认 `/health` 返回 `0.12.0` 且 `degraded=false`，抽查旧论文下载、检索和访问范围。管理员可在本地存储实例中创建首份[业务备份](UserManual.md#业务备份与恢复)，定时备份默认关闭。升级前已删除的论文无法通过回收站恢复。

## 0.10.0 → 0.11.0

此次没有新增数据库迁移。只升级应用不要求搬迁原件或重建索引。请先排空导入和维护任务，保留旧程序、镜像、配置及存储连接参数。

1. **确认文件位置**。继续使用 MinIO 时显式设置 `STORAGE_BACKEND=minio`；若由 `infra/docker-compose.yml` 管理，启动时加 `--profile legacy-minio`。切换到本地文件系统须按[文件存储迁移](#文件存储迁移)校验后再改配置。容器要挂载实际迁移目标，不能用空卷替代。
2. **核对模型**。原本依赖内置推理服务的部署需独立运行 `local-onnx` 或接入外部服务，保留原模型、维度及接口配置。未使用向量检索时可留空。
3. **更新应用**。源码部署执行 `uv sync --locked`，在 `frontend/` 执行 `npm ci` 和 `npm run build`，更新静态资源并重启 API。容器部署更新 API 和 WebUI 到 `0.11.0`；独立安装包按[单机安装包](#单机安装包)操作。
4. **验证**。确认 `/health` 返回 `0.11.0` 且 `degraded=false`，移除对 `storage` 或 `minio` 字段的监控。实际下载既有论文、检查全文检索；已配置模型时单独核对向量与精排状态。

## 文件存储迁移

新安装使用 `local`，文件在 `STORAGE_LOCAL_PATH` 下按桶名和原对象键保存。已有 `MINIO_ENDPOINT` 或 MinIO 凭据且未指定后端的源码部署仍使用 MinIO。旧安装包保留原 `.state/identity` 和 `objects` 卷，使用 `legacy-minio.yaml`，离线升级需保留原 MinIO 镜像。不要手改身份文件或复用 MinIO 数据目录。

源码部署默认使用运行 API 的账户的用户数据目录。若文件已在项目下的 `data/storage`，升级前将 `STORAGE_LOCAL_PATH` 显式设为该目录的绝对路径即可继续使用，程序不会自动搬迁文件。已有自定义路径的部署无需修改。

以下命令仅适用于从 MinIO 迁移当前桶的可见对象（不迁移历史版本、策略或未完成的分段上传）。示例为 Linux，Windows PowerShell 请把目标路径换为 `"$env:LOCALAPPDATA\paperbox\storage"`。使用与 API 相同的系统账户执行。

1. 保留源连接参数，选用空的私有持久目录。执行 `uv run --locked python -m scripts.migrate_storage ~/.local/share/paperbox/storage`；中断后仅可在同一迁移目录用 `--resume` 续传。
2. 排空队列，停止所有写入端，执行 `uv run --locked python -m scripts.migrate_storage ~/.local/share/paperbox/storage --verify`。核对键集合、源 ETag、修改时间、大小及目标 SHA-256。若源已变动，保持旧配置并重新复制到新目录。
3. 校验通过后设置 `STORAGE_BACKEND=local`，自定义路径用 `STORAGE_LOCAL_PATH` 指向桶的父目录，保持 `MINIO_BUCKET` 不变。重启 API，抽查 PDF 下载和解析缓存，`/health` 不再探测存储。无需重建索引。
4. 保留原桶。在新端尚未写入时，可切回 `STORAGE_BACKEND=minio` 后重启；已有新增或删除时必须先对账并同步差异。

`paperbox backup` 不包含文件。独立备份整个存储目录或 `files` 卷，包含 `.pb-*` 元数据，并与 PostgreSQL 备份保持时间一致。

模型配置可以留空。已接入外部服务的部署请保留自己的地址、模型、维度和凭证；项目不提供回退值。单机安装使用 `deploy/advanced.env`（见[接口模板](deploy/advanced.env.example)），源码部署使用根 `.env`。更换向量模型即使维度不变也需要整库重嵌。

## 单机安装包

**数据库兼容检查**：保持原 API 和 PostgreSQL 运行。`upgrade --dry-run` 检查原镜像的 Alembic head 与数据库记录是否一致；`--apply` 还会读取目标镜像的 head，三者必须相同。升级期间不要执行外部迁移。若版本不同、无法读取或有多个 head，脚本中止，不会自动迁移、降级或覆盖数据库。

应用切换失败时，脚本先确认数据库仍与升级前记录和回退镜像兼容，才允许恢复旧配置和镜像。手动回滚也执行相同检查。若检查失败，不要强启旧版 API。先停止写入，保留现有库和 `.state`，使用匹配当前数据库版本的程序恢复服务。未来涉及数据库变更的版本必须提供专用迁移和恢复步骤，不能复用此应用升级流程。

仅适用于已有 `deploy/.state/installed` 的独立安装，不接管源码部署。`v0.10.0` 官方源码不含独立安装器，源码用户请走源码升级步骤。独立安装只允许启动脚本中逐一列出的版本对，包括 `0.11.0 → 0.12.0`；不跨版本自动迁移数据库。

1. 从 Release 取包并校验，或在支持的启动脚本中运行 `./paperbox update download online`（离线包改用 `offline`）。下载不会自动应用。保留旧安装包，解压新版到空目录，不要覆盖安装目录中的 `deploy/.env`、`advanced.env` 和 `.state`。
2. 仅替换旧目录的程序和部署模板。离线包连同 `images.tar`、`images.sha256`、`platform` 整组替换，改回在线时将旧三件移出安装目录。移除指向旧版本的镜像覆盖。保持原服务运行，执行 `./paperbox upgrade --dry-run`，在线安装再执行 `./paperbox pull`。
3. 排空任务后执行 `./paperbox upgrade --apply`，自动备份配置、重建 API 和 WebUI 并检查服务；不迁移存储。需要回退应用时执行 `./paperbox rollback --apply`，并恢复原版本的安装程序。

## 0.9.3 → 0.10.0

新版 WebUI 兼容 `0.9.3` API，无需迁移数据库或重建索引。从更早版本升级仍须完成下文对应迁移。

1. 仅更新 WebUI 时，在 `frontend/` 执行 `npm ci && npm run build` 并替换静态资源，或重建并部署 WebUI 镜像。保留旧 API 时，`/health` 仍显示后端版本 `0.9.3`。
2. 完整升级时，API 与 WebUI 镜像标签均为 `0.10.0`。源码部署在项目根目录执行 `uv sync --locked`。等待在途任务结束后再重启 API，确认 `/health` 返回版本 `0.10.0`。

## 0.9.2 → 0.9.3

本次修复 URL 导入安全、同篇任务竞争、元数据清空与检索排序，无新增数据库迁移，不自动改写存量论文或重算向量。

1. 备份数据库与对象存储，等待在途导入和维护任务结束后停止 API。在项目根目录执行 `uv sync --locked`、`uv run alembic upgrade head`，再冷启动 API；确认 `/health` 返回版本 `0.9.3`。从更早版本升级仍须完成下文对应迁移。
2. 在 `frontend/` 执行 `npm ci && npm run build` 并更新静态资源，或重建 WebUI 镜像。API 与 WebUI 镜像标签为 `0.9.3`。
3. URL 下载不再使用 `HTTP_PROXY`、`HTTPS_PROXY` 等环境代理；目标连接固定到校验通过的 IP，并保留 TLS 主机身份。私网下载来源使用 `INGEST_ALLOW_PRIVATE_HOSTS` 显式放行。
4. 同篇已有活跃导入或重建任务时，再次重建、重试或删除返回 REST 409 或 MCP `CONFLICT`；等待原任务结束后再操作，批量重建报告会列出跳过原因。
5. 向量化服务接收 `input_type=query|document`，正文建索引时同时接收论文标题；自定义服务须核对兼容性并避免重复添加模型前缀。仅升级客户端不要求全库重建；若同时更换模型、前缀或维度，须使存量文档向量与查询向量保持一致，并重建对应索引。

元数据清空会可靠同步完整过滤快照，索引暂时不可用时保留任务重试；此前已经产生的旧快照可用 `uv run python scripts/refresh_index_metadata.py` 手动补偿，无需重新解析正文或重算向量。同步状态见论文元数据响应的 `index_sync`。

## 0.9.1 → 0.9.2

本次新增迁移 `c419a74e6310`，创建清理候选、请求回执、索引归属和协调锁四张辅助表，不改写既有论文或元数据，也不要求重建或重命名索引。

1. 备份数据库与对象存储，等待运行中的任务结束后停止 API，执行 `uv sync --locked`、`uv run alembic upgrade head`，再冷启动 API；确认 `/health` 返回版本 `0.9.2`。
2. 在 `frontend/` 执行 `npm ci && npm run build` 并更新静态资源，或重建 WebUI 容器，管理员进入「系统管理 → 系统清理」。API 与 WebUI 镜像标签为 `0.9.2`；容器日志轮转声明只在容器重新创建后生效。
3. 原生文件日志可设置 `LOG_FILE=logs/app/paperbox.log`，默认单文件 50 MiB、5 份备份。旧的 stdout 重定向文件不会自动转为轮转日志，须由部署方管理。
4. `CLEANUP_AUTO_ENABLED` 默认关闭；上传暂存 GC 继续独立运行，图片失效对象会定期重试。启用普通保留策略前先人工预览；永久删除、解析缓存、孤立对象与索引淘汰不自动执行。
5. 论文永久删除先运行 `uv run python scripts/cleanup.py --paper-id UUID`，再用 `--apply-preview JOB_ID` 执行固定范围。旧 `purge_deleted.py --hard` 无预览执行已禁用；已有索引须明确确认归属并保留回滚副本。

元数据/重索引维护和清理预览默认有效 24 小时，过期需重新预览。任务报告被保留策略裁剪后返回 410，轻量回执仍阻止旧请求重放。来源、字段历史及人工决定不按普通缓存过期。完整策略见[系统清理](docs/architecture/14-system-cleanup.md)。

原「运行状态」合并到「系统管理 → 数据与日志」，旧 `/system/status` 地址兼容跳转。日志页读取 `LOG_FILE` 及其轮转文件；未配置时明确显示不可用，不自动接入容器 stdout。查询与导出默认仅扫描最近 8 MiB，超出窗口明确提示截断。

内存展示由后端执行受限的本机采集。Linux 原生部署需有本地 Docker/Podman 及进程读取权限；更改容器名时同步 `SYSTEM_CONTAINER_NAMES`。默认 API 容器仅能读取自身内存，不自动获得宿主机权限；远程依赖或无法确认本地身份的地址不显示虚构数值。迁机与容器部署边界见[数据与日志](docs/architecture/15-data-and-logs.md)。

## 0.9.0 → 0.9.1

本次更新后台维护任务、导入判重审计、引用导出、批量维护及 WebUI 交互；无新增数据库迁移，也不要求全库重建。既有 PDF、元数据来源和人工决定不会被自动回填或重写。

1. 等待在途导入与维护任务结束，再停止 API。已经开始执行的任务若被重启打断，会保留报告并标记中断；检查结果后重新预览，不直接重复提交应用。
2. 在项目根目录执行 `uv sync --locked` 和 `uv run alembic upgrade head`，然后冷启动 API；确认 `/health` 返回版本 `0.9.1`。
3. 在 `frontend/` 执行 `npm ci && npm run build` 并更新静态资源，或重新构建并启动 WebUI 镜像。前端可以独立更新，停止前端不取消已被后端接收的任务。
4. 刷新后凭证仍须重新输入；使用同一身份进入维护页面，可恢复任务编号和报告。收藏、批注、同步只有设计说明，本次不需要创建账户或个人数据表。

API 与 WebUI 镜像标签为 `0.9.1`。低版本升级仍须完成以下对应的历史迁移。

## 0.8.x → 0.9.0

备份数据库与对象存储后停止应用，执行以下命令，再冷启动 API：

```bash
uv sync --locked
uv run alembic upgrade head
```

本版有 6 个迁移：图片账本、存活论文状态索引、元数据查询索引、模型普查索引、元数据质量与索引同步队列、来源复核审计。迁移不自动修改存量 PDF 元数据，不自动提取图片，也不要求全库重建。

WebUI 与 API 独立启停。使用前端时在 `frontend/` 执行 `npm ci && npm run build`，或运行 `docker compose --profile webui up -d --build webui`；设置 `WEBUI_API_UPSTREAM` 指向实际 API。开发环境使用 Vite 代理，密钥不写入浏览器构建产物。

### 图片功能

停应用并备份后执行 `uv sync --locked`、`uv run alembic upgrade head`。迁移 `f2a8c7d9e401` 新增图片批次、图片、资产表和论文 revision，不改已有 PDF/正文。安装 Java 21 后运行 `uv run python scripts/build_pdffigures2.py`；Docker 镜像随附 JRE/JAR。默认只显式提取，不自动回填。降级前先删除图片对象，避免删除账本后留下孤儿对象。配置与 API 见[图片架构](docs/architecture/12-paper-figures.md)。

### 本地 PDF 后端更新

执行 `uv sync --locked` 安装 PyMuPDF；Docling 继续作为默认解析后端，本地降级改为 PyMuPDF。
建议将显式 `PARSER_BACKEND=pypdf` 改为 `pymupdf`；旧值仍兼容，新产物记录真实的 `pymupdf` 版本。
`PDF_PROCESS_TIMEOUT=120` 限制单次本地处理；原始 PDF 与历史来源不改写，正文缓存版本更新为 4。
无需为该后端切换迁移数据库。需要更新既有正文时显式运行重索引，旧 `pypdf` 来源过滤仍保留。
PyMuPDF 的发布许可为 AGPL 或商业许可，部署分发应采用适用的授权。

## 0.5.x → 0.7.1 历史迁移

以下面向尚未完成历史迁移的已有部署；升级到 0.9.0 时也须检查。全新部署见 [`README.md`](README.md) 与
[`UserManual.md` §1](UserManual.md#1-详细部署教程)。

> **为什么单独写这份**：0.5.2 → 0.7.1 之间有几处**会让人踩坑的破坏性变更**（API key
> 标识改 `prefix`、吊销即删除的迁移、论文级 ISSN 数据清理、`.env` 索引名仍钉在旧代），以及一个**只在旧索引上
> 才会触发的对账器 bug**（0.7.0 已修）。这些分散在各版本 CHANGELOG 里，按升级顺序集中
> 成一份，照着做即可。

---

## 0. 一页速查（最短路径）

```bash
# 1) 备份（schema 迁移不可逆）
docker exec paperbox-postgres sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup-$(date +%F).sql

# 2) 停服（迁移期间别让旧代码碰新 schema）
#    停掉 uvicorn / 应用容器即可，依赖容器（pg/opensearch/minio）不用停

# 3) 换新代码，装依赖，迁移
uv sync
uv run alembic upgrade head

# 4) 关键：核对/修正 .env
#    - OPENSEARCH_INDEX 若要升到新映射，先看第 3 节（不要盲目改成 v3）
#    - PAPER_API_KEYS 的条目必须是 prefix:key（见第 2 节），否则引导钥匙不生效

# 5) 起服务，逐项自检
uv run python scripts/healthcheck.py          # 六依赖 + 应用 + 索引 + 检索管道
uv run python scripts/manage_keys.py list      # 钥匙还在、prefix 未变即正常
uv run python scripts/check_consistency.py     # 三端只读对账，problems=0 最好（尤其看 errors）
```

**务必按顺序**：`0)` 备份 → `1)` 停服 → `2)` 迁移 → `3)` 起服务。代码与 schema 必须
一起换：旧代码 + 新库、新代码 + 旧库都会报错（前者选列失败、后者插入缺列）。

---

## 1. 数据库迁移（`alembic upgrade head`）

0.5.2 → 0.7.1 之间有 4 个迁移，包含不可逆的结构和数据清理，不能跳过：

| 迁移 | 内容 | 影响 |
|---|---|---|
| `abc44f6` → 迁移 `9c1d4b7a2e01` | 删除 `api_keys.name`、`prefix` 上限 16 → 32 | 见第 2 节（key 标识改为 prefix） |
| `23ff052` → 迁移 `8b4f0c2d6a17` | **吊销即删除**：去掉 `revoked_at` 列 | ⚠️ 迁移会**先删除所有 `revoked_at IS NOT NULL` 的行**，否则旧版“已吊销但留档”的钥匙会在升级后**复活可认证**。升级日志会打印 `api_keys: removed N retired key(s) …`，看到它属正常 |
| `407581f` | 修上面那个迁移“会复活旧钥匙”的缺陷 | — |
| `8b4f0c2d6a17` → 迁移 `c6e1a4b92f70` | 删除错误存入 `paper_identifiers` 的论文级 ISSN 及其来源声明 | **数据清理，不改表结构**；`venues.issn` 保留。日志会打印删除数量，删除的数据不会在 downgrade 时恢复 |

> 若你的库是从很老版本一路升上来，迁移链会自动补齐中间缺失项；先 `alembic current`
> 看一眼起点，再 `alembic upgrade head`。

---

## 2. 破坏性变更：API key 标识改为 `prefix`（0.5.3 起）

- **一把钥匙只有一个标识符：`prefix`**（`api_keys.name` 已删）。日志归因（`[key=<prefix>]`）
  与 MCP 审计（`meta.agent`）都用它。
- **`.env` 的 `PAPER_API_KEYS` 条目格式变为 `prefix:key`**（旧格式 `名字:key` 里的“名字”
  本来就是标识，现在直接当 `prefix`）。例：

  ```ini
  # 旧（<=0.5.1）
  PAPER_API_KEYS=hermes:<key1>;codex:<key2>
  # 新（>=0.5.3）—— 左半就是 prefix，别改右半的 key
  PAPER_API_KEYS=hermes:<key1>;codex:<key2>
  ```

  形状没变，但语义变了：左半会被当作该钥匙的 `prefix` 写入 `api_keys` 表。**既有钥匙的
  `prefix` 值不变**，客户端无需改动；只要你原来的“名字”就是想要的 `prefix`，`.env` 不用动。
- `scripts/manage_keys.py`：`create` **去掉了 `--name`**（只填 `--prefix`）；对已存在的
  `prefix` 再 `create` 会先展示库里那行并询问是否**替换**（同事务删旧行 + 签发新钥匙，
  旧密钥立即失效）；非交互调用默认拒绝，需 `--yes`。
- `revoke` 改为**硬删除**该行（不可恢复；钥匙真正退役的动作是“重发”）。

**升级后核对**：`uv run python scripts/manage_keys.py list` —— 钥匙还在、`prefix` 未变即正常。

---

## 3. 检索索引：别让你的部署“停在旧一代映射”上

这是**本次最容易忽略、也最要命**的一节。0.7.0 修复的三端对账器 bug 只在**旧索引**上才会
触发，而升级代码**不会**自动重建索引。

### 3.1 现象与根因

- 旧索引（例如 `paper_chunks_v2`，`dynamic: true` 时代建的）里，`parser_backend` /
  `embedding_model` 被动态映射成了 **`text`**（附一个 `.keyword` 子字段）。
- 旧版对账器 `GET /api/consistency` / `scripts/check_consistency.py` 直接对**裸字段**做
  `terms` 聚合，`text` 不可聚合 → OpenSearch 返回 **400**（“Text fields are not optimised
  for … aggregations … use a keyword field instead”）。
- 旧版把这次失败**吞成“索引侧为空”**，于是**每一篇论文都被判成 `missing_index`**，
  `documents_os=0`，满屏假漂移。
- 0.7.0 已修：按**实际 mapping** 选可聚合字段（`keyword` 用裸字段，`text` 用
  `.keyword` 子字段），并且**读失败不再当空**（记为 `errors`、跳过索引侧比较，不伪造
  `missing_index`）。所以 0.7.0 的对账器在旧索引上也能跑出**正确结论**。

### 3.2 升级后怎么做（二选一或都做）

- **只要对账结论正确**：直接升到 0.7.0 即可，对账器已能兼容旧索引，`errors` 应为空、
  `problems` 反映真实情况。
- **想彻底摆脱旧映射（推荐）**：重建到当前映射（`keyword` 字段 + `dynamic: "strict"`）。
  当前代码默认 `OPENSEARCH_INDEX=paper_chunks_v3`，但**你的 `.env` 若显式钉着旧名
  （`paper_chunks_v2`），升级不会改它**——这是关键：升级后先确认
  `grep OPENSEARCH_INDEX .env`，别让应用继续指着旧索引。

### 3.3 重建到新映射的操作与**前置风险**

```bash
# 0) 先把 .env 的 OPENSEARCH_INDEX 改成目标名（例如 paper_chunks_v3），否则
#    create_index.py 无参会去建 .env 里那个旧名
# 1) 预演：把旧索引复制到一个临时索引，验证在 strict 映射下不会有“未声明字段”
uv run python scripts/create_index.py --index paper_chunks_v3_tmp --migrate-from paper_chunks_v2
#    这一步会：比对 embedding 维度（不同则拒绝，需整库重嵌，不能 copy）→
#    服务端 _reindex 拷贝文档（不重算向量）→ 文档数必须逐一对上，否则非零退出且不动别名
# 2) 确认临时索引文档数正确后，正式切到 paper_chunks_v3（同样的命令，目标名换成正式名）
uv run python scripts/create_index.py --index paper_chunks_v3 --migrate-from paper_chunks_v2
#    旧索引默认保留，可回滚；确认无误后再手动 drop
```

⚠️ **strict 重索引的一个坑**：旧索引是 `dynamic: true`，可能自动长出了当前 `build_mapping()`
里**没声明**的字段。把文档复制进 `dynamic: "strict"` 的 `paper_chunks_v3` 会因“未声明字段”
直接报 400。所以**第 1 步的临时索引预演必须通过**再切正式名；若报未声明字段，先把它补进
`app/search/mappings.py` 的 `build_mapping()` 再重试。

> 若 embedding 维度/模型也变了，`--migrate-from` 会拒绝 copy（向量不同维不可贴），此时
> 必须走整库重嵌（`POST /api/papers/reindex`，小时级），不是本文档范畴。

---

## 4. 其它会感知到的变化

| 版本 | 变化 | 你要做什么 |
|---|---|---|
| 0.5.2 | 读接口默认免鉴权（`AUTH_READ_ACCESS=public`），写接口仍要 `write`/`admin` | 如需读也要凭证，设 `AUTH_READ_ACCESS=key` |
| 0.5.2 | 退役签名下载路由 `GET /api/downloads/{id}`，改走 `GET /api/papers/{id}/file` | 有客户端在用旧路由的需改 |
| 0.5.2 | MCP `paper_get_file` 返回不带凭证的直链，不再发签名短链 | — |
| 0.6.0 | `/health` 增 `degraded` / `dependencies`；依赖探针“只按需”（无定时器）；应用容器**不再声明 compose healthcheck** | 健康看 `/health` 或 `scripts/healthcheck.py`，别再靠 `docker ps` 的 healthy 字样 |
| 0.6.0 | `PARSE_CACHE_VERSION` 2→3 | 旧解析缓存失效，老论文首次会重新解析一遍（无害，慢一次） |
| 0.6.1 | 修精排 ORT 线程（容器线程 41→34） | 若用仓库自带 embedding/rerank 镜像，**重建镜像**才生效 |
| 0.6.2 | docling 改官方镜像 `quay.io/docling-project/docling-serve-cpu:v1.35.0` | 若用自带 docling 镜像：换仓库 compose 或改镜像地址；公式/代码识别需另挂 CodeFormulaV2 |
| 0.6.2 | 删除 `infra/docling/` 构建目录；compose 头部不再引用不入库的 `docker-compose.local.yml` | 以仓库 compose 内注释为准 |
| 0.6.2 | `POST /api/search` 默认排除参考文献（`filters.include_references`，默认 `false`） | 引文类查询需要时置 `true` |
| 0.7.0 | 三端对账器按 mapping 选可聚合字段、读失败不再当空（本次修复） | 见第 3 节；升级后 `check_consistency.py` 的 `errors` 应为空 |
| 0.7.1 | 元数据精确匹配、覆盖与 dry-run 一致性修复；ISSN 回归 venue 层级 | 执行 `uv run alembic upgrade head` 清理历史论文级 ISSN；无需重建检索索引 |

---

## 5. 升级后自检清单

- [ ] `alembic upgrade head` 退出码 0；日志若有 `api_keys: removed N retired key(s) …` 属正常。
  0.7.1 还会打印 `metadata: removed N paper-level ISSN identifier(s) ...`，这是预期的数据清理。
- [ ] `manage_keys.py list`：钥匙还在、`prefix` 未变。
- [ ] `grep OPENSEARCH_INDEX .env`：确认它指向你**期望**的那一代索引（别停在旧名）。
- [ ] `healthcheck.py`：六依赖 + 应用 + 索引 + 检索管道全绿（`degraded=false`；`docling`
      报 `disabled` 只说明 `DOCLING_URL` 为空，不算降级）。
- [ ] `check_consistency.py`：**先看 `errors` 是否为空**；再看 `problems`。
      - 旧索引 + 0.7.0：`errors` 应为空、`problems` 为真实值（不再是满屏 `missing_index`）。
      - 若 `errors` 里有 `opensearch: …`，说明索引根本没读通（地址/权限/索引名），先解决它，
        此时报告里的 `documents_os` 不代表真实文档数为 0。
- [ ] 抽查一次检索与一次上传导入，确认写链路正常。

---

## 6. 回滚

- **代码/schema**：迁移不可逆（尤其 `8b4f0c2d6a17` 删了 `revoked_at`），回滚靠 `0)` 的备份
  还原数据库 + 换回旧代码。
- **索引**：`create_index.py` 切别名时**旧索引默认保留**，把别名切回旧索引即可回滚。
## 独立安装的恢复边界

应用升级前保留旧程序包并排空任务。升级会记录运行镜像和配置，启动检查失败自动回退；手工执行 `./paperbox rollback --apply` 可恢复上一次应用升级前的镜像及设置。回退后换回对应版本的程序包再启停。该路径不跨数据库迁移。

`./paperbox restore backup-ID --apply` 只接受本实例同版本的可信备份，校验后先备份现状，再停应用并在单事务中恢复 PostgreSQL 和恢复配置。它不恢复 PDF 或索引，恢复后须检查三端一致性。`./paperbox uninstall` 仅移除容器和网络；`./paperbox uninstall --purge PROJECT` 将永久删除该实例的卷，包括论文原件。实例名见 `status`。两者均保留本地配置与备份。
