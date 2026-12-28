# paperbox 用户手册

适用版本：**0.12.0**。已有论文库请先读[升级指引](UPGRADING.md)，不要用新实例初始化已有数据卷。

| 你要做什么 | 从哪里开始 |
|---|---|
| 第一次安装，选择本机或局域网 | [单机安装包](#单机安装包) |
| 导入 PDF、查找和阅读论文 | [日常使用](#日常使用) |
| 修改模型、日志和队列 | [系统配置](#系统配置) |
| 查看卷、停机或更新 | [单机维护](#单机维护) |
| 从仓库运行或查环境变量 | [源码部署](#1-详细部署教程)、[应用配置](#13-应用配置根-env) |
| 接入应用或 Agent | [REST API](#2-api)、[MCP](#17-mcp-接入让-agent-直接查读论文) |
| 请求失败、导入停滞或查不到论文 | [常见问题](#3-常见问题) |

## 单机安装包

下载与校验见 [安装步骤](README.md#安装步骤)。在线包从 GHCR 拉取固定版本应用镜像，并拉取 PostgreSQL 和 OpenSearch。离线包包含这四张镜像，不含 Docling、MinIO、local-onnx 或模型权重。离线安装不要选择联网安装模型，已有 MinIO 部署另须保留原镜像。可以先不配置模型启动；导入 PDF 并完成向量索引需要可达的向量提供商。离线环境可连接内网中已部署的服务。

支持更新检查的启动脚本可用 `./paperbox update check` 查看最新版，用 `./paperbox update download online` 或 `./paperbox update download offline` 下载本机架构安装包，需要 curl 和网络。下载先验证 SHA256，不覆盖同名文件，不更换运行程序或数据。旧版脚本没有这些命令时，直接下载 Release 附件。

在 Linux 上准备 Bash、Docker Compose v2 或 Podman 与 podman-compose。建议至少 16 GiB 内存，`vm.max_map_count` 不低于 262144。在安装目录运行命令，不必另装 Python、Node.js 或数据库。手动运行源码请跳到[详细部署教程](#1-详细部署教程)。

```bash
./paperbox init
./paperbox start
./paperbox doctor
```

`init` 创建实例标识及配置。首次 `start` 校验主机、端口和应用参数，启动 PostgreSQL、OpenSearch，初始化数据库、索引和检索管道，然后启动 API 和 WebUI。打开 <http://127.0.0.1:8089>，API 默认位于 `127.0.0.1:8077`。若端口冲突，调整 `deploy/.env` 的 `PB_WEB_PORT` 或 `PB_API_PORT`。不需要手动改 IP。

### 访问范围

| 命令 | API 和 WebUI 的宿主机绑定 | 适用场景 |
|---|---|---|
| `./paperbox start` 或 `./paperbox start local` | `127.0.0.1` | 仅本机，默认模式 |
| `./paperbox start lan` | `0.0.0.0` | 其他设备用 `http://服务器局域网地址:8089` 访问 |

切换前等任务结束。`restart`、`config apply` 沿用当前模式，重新执行无参数 `start` 回到本机模式。数据库、检索及本地模型端口不向宿主机发布。

> [!WARNING]
> `lan` 监听全部 IPv4 网卡，不会自动开启鉴权或限制来源网段。默认关闭鉴权时，能访问服务的人都有管理员权限。请先配置网络访问控制，必要时按[密钥分发](#1371-密钥分发auth_enabledtrue-时)配置鉴权。

### 本地向量和精排

新建实例时可在 `init` 提示中选择安装，也可使用 `./paperbox init --local-onnx`。此选项需要 Git 和网络。首次启动构建附加服务，在创建索引前从 `http://local-onnx:8091/v1/models` 获取清单，按顺序选取首个向量和首个精排模型。系统运行短文本推理，核对实测维度和精排结果，成功后将提供商、模型、维度与选择写入 `settings` 卷并启用精排。已有连接的类型不自动替换。

首次下载权重可能耗时。失败时查看 `./paperbox logs local-onnx`，检查网络和磁盘，修复后重新 `start`。已初始化的库不会自动换模型。没有选装时，提供商可留空，后续在[系统配置](#系统配置)中添加；已有论文需要按新模型重新计算向量。

## 日常使用

1. **导入**：从「导入」选择 PDF、ZIP 或 URL。查看处理队列和单项报告，遇到失败先查看错误码和解析降级原因。仅有元数据时可粘贴 JSON 或上传元数据文件，先预览再应用。
2. **检索**：常规检索按题名、作者等元数据筛选。智能检索可按关键词查正文；接入向量模型后可进行语义或混合检索。精排需要已启用的提供商。
3. **阅读**：在结果行查看命中片段，展开证据点击页码跳转原文。可复制引用、下载 PDF。下载文件名优先使用 DOI（斜杠替换为下划线），再用标题或原始文件名。

## 系统配置

**系统管理 → 系统配置**：管理员可按中文名称或环境变量名查找配置，跨分类修改后统一保存。标记「重启 API 后生效」的项目在下次启动时加载，独立安装可在任务结束后运行 `./paperbox restart`。其余配置由后续调用读取，不追溯已有数据。恢复部署值会删除该项的 WebUI 覆盖。鉴权、端口、存储和文件访问权限仍在部署侧管理。关闭鉴权时，能访问 API 的人拥有管理员权限，请限制网络访问。

「模型提供商」集中展示向量与精排连接，两类列表独立选择，均可留空。部署侧的单连接以只读方式展示，命名提供商可新增、编辑或移除。「导入与队列」包含压缩包限制与临时文件清理。

添加向量提供商时填写服务根地址和模型，按需输入密钥，点击「自动检测」会发起一次短文本推理，可能产生费用。返回的维度只回填到表单，也可手动填写。确认后选择要使用的提供商，再保存。更换名称或地址需重新输入密钥。不指定时沿用部署的单连接配置（若有）。切换模型前先检查索引兼容性；维度冲突会阻止 API 启动，同维度不同模型也可能需要重建索引。

WebUI 保存的配置优先于环境变量，不修改 `.env`。源码运行使用 `data/settings/runtime.json`，Compose 使用 `settings` 卷。镜像以非 root 用户运行，写入目录限于运行数据、日志、用户目录和临时空间。配置文件及 `./paperbox backup` 中的 `runtime.json` 可能含明文服务密钥，请限制访问。如因配置无法启动，停止 API 后将该文件移出配置目录以回退到部署值，或从备份恢复并保持原属主及 `0600` 权限。

论文图片功能需先迁移数据库并准备 Java 21/JAR，部署、配置及预览消费契约见[论文图片](docs/architecture/12-paper-figures.md)。默认显式提取，自动候选标为需要复核；区域 PDF 保留原生质量但不是脱敏文件。图片修改接口需要 write 权限。

删除论文后，管理员可在「系统管理 → 系统清理 → 回收站」恢复或预览并提前永久删除。原件、解析产物和索引在保留期内保留，重复导入造成冲突时恢复不会覆盖新论文。系统配置 → 清理与保留中的 `TRASH_RETENTION_DAYS` 默认 30 天，修改会影响已有回收站条目。到期后随清理周期自动永久删除，不受普通历史清理开关控制。历史删除记录不支持恢复或自动过期。详见[系统清理](docs/architecture/14-system-cleanup.md)。

「系统管理 → 数据与日志」包含状态与日志两个标签页。状态卡片显示服务、依赖、后端内存及可读取的本地容器内存；无法采集时明确显示不可用。日志支持级别、时间、模块、请求 ID 和关键词筛选及 JSON 导出，默认读取 `logs/app/paperbox.log`；默认只扫描最近 8 MiB，超出范围会提示，导出包含该窗口内全部筛选结果。配置及接口见[数据与日志](docs/architecture/15-data-and-logs.md)。

## 单机维护

| 任务 | 命令或入口 |
|---|---|
| 版本、运行状态、健康诊断 | `./paperbox version`、`./paperbox status`、`./paperbox doctor` |
| 最近的容器输出 | `./paperbox logs api` 或 `./paperbox logs webui` |
| 改部署配置 | `deploy/.env` 管端口和时区，`deploy/advanced.env` 管应用参数。先 `./paperbox config check`，排空任务后 `./paperbox config apply` |
| 重启或停止 | `./paperbox restart` 重启已有容器，不重读环境文件；`./paperbox stop` 停止并保留数据卷 |
| 备份与卸载 | `./paperbox backup` 保存配置、实例凭证及数据库，不含原件和索引。`./paperbox uninstall` 默认保留卷。切勿丢弃 `deploy/.state` |
| 升级和回滚 | 保持旧实例运行，排空任务，先 `./paperbox upgrade --dry-run`。仅在数据库版本兼容时允许应用切换，详见[升级指引](UPGRADING.md#单机安装包) |

### 持久化位置

每个实例的命名卷由项目名区分。不要把同一份 `.state/identity` 用于第二个实例。

| 卷 | 内容 | 容器路径 |
|---|---|---|
| `files` | PDF、解析缓存、论文图片和隐藏元数据 | `/srv/data/storage` |
| `settings` | WebUI 配置和提供商 | `/srv/data/settings` |
| `logs` | API 文件日志 | `/srv/logs/app` |
| `database` | PostgreSQL 数据 | `/var/lib/postgresql/data` |
| `search` | OpenSearch 索引 | `/usr/share/opensearch/data` |
| `model-cache` | 选装推理服务的模型权重 | `/models` |

源码和容器的 API 都默认写标准输出和 `logs/app/paperbox.log`。首次跨日写入或达到 50 MiB 时轮转；默认最多保留 5 份历史文件，每天首次写入按修改时间清理超过 30 天的轮转记录，份数限制可能更早淘汰日志。要保留更多天，须同时考虑每日写入量和份数。在 WebUI「系统配置 → 清理与保留」配置日志天数，在「同步与监控」配置单文件大小与份数。容器引擎收集的标准输出独立轮转。

## 1. 详细部署教程

以下章节用于**源码部署**。根 `.env` 供 API 使用，`infra/.env` 供数据库等依赖容器使用。两处 PostgreSQL 凭证应一致，勿在单机安装目录照搬这些配置。嵌入与精排均为可选服务。

### 1.1 源码部署前准备

| 项 | 要求 | 说明 |
|---|---|---|
| Docker + Docker Compose | 必需 | 跑 PostgreSQL / OpenSearch 两个容器 |
| [uv](https://docs.astral.sh/uv/) | 必需 | 管理 Python 环境（`uv sync` 按锁文件建 `.venv`），不要用 `pip install` |
| 系统内存 | ≥ 8 GB（推荐 16 GB） | 按索引规模调整 |
| 磁盘 | ≥ 10 GB | 含容器镜像（OpenSearch ~1 GB）与数据目录 |
| 可选：docling-serve | 非必需 | 第二解析后端，用来更好地处理双栏/表格论文；不部署则自动降级为内置 pymupdf 解析 |

### 1.2 源码部署步骤

```bash
# 1) 取代码
git clone https://github.com/Fishskys/paperbox.git
cd paperbox

# 2) 复制两份配置模板
cp infra/.env.example infra/.env     # 容器配置
cp .env.example .env                 # 应用配置

# 3) 按需在根 .env 配置外部向量和精排接口（地址、模型、维度和凭证）。
# 起依赖容器（postgres / opensearch；旧 MinIO 加 --profile legacy-minio，本机 docling 加 --profile local-docling）
cd infra && docker compose up -d && cd ..

# 4) Python 环境（按 uv.lock 建 .venv）
uv sync

# 5) 建数据库表结构与检索索引（两步都幂等，可重复执行）
uv run alembic upgrade head
uv run python scripts/create_index.py

# 6) 启动 API
uv run uvicorn app.main:app --host 127.0.0.1 --port 8077
```

每步的验证方式：

| 步骤 | 如何确认成功 |
|---|---|
| 3) 容器 | `docker compose -f infra/docker-compose.yml ps` 确认数据库和检索服务均 `healthy`；`curl http://127.0.0.1:9200` 有响应 |
| 5) 建表/索引 | `uv run python scripts/create_index.py` 回显索引名、字段与分词器；重复执行不报错 |
| 6) 启动 | 日志出现 `paperbox 0.12.0 starting`；`curl http://127.0.0.1:8077/health` 确认必需依赖正常， `degraded` 为 `false`（`docling` 报 `disabled` 只说明 `DOCLING_URL` 为空，不算降级） |

一键自检（推荐）：

```bash
uv run python scripts/healthcheck.py
```

它会逐项检查五个依赖（未配 `DOCLING_URL` 时 docling 那行显式 `skip`）、应用健康接口、索引文档数与检索管道，最后打印 `RESULT: all dependencies reachable`。

> **Windows 开发机**：依赖容器跑在 WSL2 里，第 3 步换成
> `wsl -e bash -lc "cd /mnt/<盘>/.../paperbox/infra && docker compose up -d"`；
> 若从 Windows 访问容器端口不通，需要在 WSL 里放行端口（`wsl -e -u root bash -lc "ufw allow 9200/tcp"`，9000/5432 同理）。
> 地址一律写 `127.0.0.1`，不要写 `localhost`（见 [#3.5](#35-使用中会遇到的问题) Q8）。

### 1.3 应用配置（根 `.env`）

#### 1.3.1 数据库 / 检索库 / 对象存储

| 变量名 | 作用 | 默认值 | 可选值 / 说明 |
|---|---|---|---|
| `TZ` | 进程时区 | `Asia/Shanghai` | 应用日志、`.env` 里不带偏移的时间戳、依赖容器的解释口径都看它；见 [时区](#138-时区) |
| `POSTGRES_HOST` | PostgreSQL 主机 | `127.0.0.1` | 任意主机名/IP；容器化时用 `host.docker.internal` 或服务名 |
| `POSTGRES_PORT` | PostgreSQL 端口 | `5432` | 1–65535 |
| `POSTGRES_USER` | 数据库用户 | `postgres` | 需与容器初始化时的用户一致 |
| `POSTGRES_PASSWORD` | 数据库口令 | `change-me-postgres` | **必须与 `infra/.env` 的 `POSTGRES_PASSWORD` 相同** |
| `POSTGRES_DB` | 数据库名 | `paperbox` | |
| `POSTGRES_DSN` | 完整 SQLAlchemy 连接串 | `postgresql+psycopg://postgres:change-me-postgres@127.0.0.1:5432/paperbox` | **权威值**，设置后覆盖上面 5 项（Alembic 也用它） |
| `OPENSEARCH_URL` | 检索库地址 | `http://127.0.0.1:9200` | 带 scheme；本机部署无鉴权、无 TLS |
| `OPENSEARCH_INDEX` | 物理索引名 | `paper_chunks_v3` | 换分词器/向量维度时必须新建索引再切别名 |
| `OPENSEARCH_ALIAS` | 读写别名 | `paper_chunks_current` | 应用只读写别名，索引重建对调用方无感 |
| `STORAGE_BACKEND` | 文件后端 | `local` | `minio` 用于旧实例，以下连接参数仅该模式需要 |
| `STORAGE_LOCAL_PATH` | 持久目录 | Linux `~/.local/share/paperbox/storage`；Windows `%LOCALAPPDATA%\paperbox\storage` | 指向桶的父目录。容器使用 `files` 卷，挂载到 `/srv/data/storage` |
| `MINIO_ENDPOINT` | 对象存储地址 | `127.0.0.1:9000` | `host:port`，**不带** `http://` |
| `MINIO_ACCESS_KEY` | 对象存储用户名 | `paperbox` | **必须与 `infra/.env` 的 `MINIO_ROOT_USER` 相同** |
| `MINIO_SECRET_KEY` | 对象存储口令 | `change-me-minio` | **必须与 `infra/.env` 的 `MINIO_ROOT_PASSWORD` 相同** |
| `MINIO_SECURE` | 是否走 HTTPS | `false` | `true` / `false` |
| `MINIO_BUCKET` | 存储桶名 | `paperbox` | 不存在时会自动创建 |

#### 1.3.2 向量与精排

| 变量名 | 作用 | 默认值 | 可选值 / 说明 |
|---|---|---|---|
| `EMBEDDING_PROVIDERS` | 向量提供商列表 | `[]` | 每项填写名称、服务地址、模型和维度，见[新增提供商](docs/architecture/04-embedding.md#提供商列表) |
| `EMBEDDING_PROVIDER` | 当前向量提供商 | 空 | 按名称选择，留空使用单服务字段 |
| `EMBEDDING_URL` | 推理根地址 | 空 | 不带 `/v1` |
| `EMBEDDING_MODEL` | 请求模型 | 空 | 对应外部服务模型 ID |
| `EMBEDDING_DIMENSION` | 向量维度 | 空 | 必须与索引 `knn_vector.dimension` **和外部模型的实测输出维度**一致；启动时三方对账，不符拒绝启动（见 [#3.5](#35-使用中会遇到的问题) Q19） |
| `EMBEDDING_TEXTS_PER_REQUEST` | 每次请求条数 | `16` | 不超过服务限制 |
| `EMBEDDING_SEND_TITLE` | 传递文档标题 | `true` | 由模型前缀决定是否使用 |
| `EMBEDDING_HEALTH_MODE` | 探针模式 | `container` | 检查模型 ID、类型与维度 |
| `EMBEDDING_API_KEY` / `RERANK_API_KEY` | 两个客户端的 Bearer 凭证 | 空 | 启用鉴权时设置 |
| `EMBEDDING_TIMEOUT` | 单批等待秒数 | `300` | 含排队 |
| `EMBEDDING_MAX_RETRIES` | 每批额外重试次数 | `2` | 退避 `0.5 × 2^n` 秒 |
| `RERANK_ENABLED` | 是否具备精排能力 | `false` | 设为 `false` 时精排请求直接跳过（`rerank=true` 也无效） |
| `RERANK_PROVIDERS` | 精排提供商列表 | `[]` | 每项填写名称、服务地址和模型，不需要维度 |
| `RERANK_PROVIDER` | 当前精排提供商 | 空 | 按名称选择，留空使用单服务字段 |
| `RERANK_MODEL` | 精排模型 | 空 | 对应外部服务模型 ID |
| `RERANK_URL` | 精排服务地址 | 空 | 可与向量服务不同 |
| `RERANK_TIMEOUT` | 精排超时 | `60` | 超时降级为一阶段排序 |
| `RERANK_CANDIDATES` | 精排候选过取倍数 | `5` | 合法值 ≥1；候选池 = `top_k × 此值`，同时决定 native 路径每篇进精排的块数上限 |

#### 1.3.3 检索行为

| 变量名 | 作用 | 默认值 | 可选值 / 说明 |
|---|---|---|---|
| `SEARCH_BACKEND` | `hybrid` 模式的融合后端 | `native` | `native`（引擎侧融合 + 按论文折叠）/ `python`（应用侧双路融合，基线与降级路径）；单次请求可用请求体 `backend` 覆盖，只影响 `mode=hybrid` |
| `RRF_KEYWORD_WEIGHT` | 关键词腿在融合中的权重 | `1.0` | `0` 即废掉该腿；实验结论是保留等权 |
| `RRF_SEMANTIC_WEIGHT` | 向量腿在融合中的权重 | `1.0` | 同上 |
| `QUERY_REWRITE_ENABLED` | 查询改写总开关 | `false` | `true` 时必须同时配好 `URL` / `MODEL` / `API_KEY`，否则**启动即报错** |
| `QUERY_REWRITE_URL` | LLM 服务基址（OpenAI 兼容） | 空 | 例 `https://api.example.com/v1` |
| `QUERY_REWRITE_API_KEY` | LLM 凭证 | 空 | 只放 `.env`，不要提交 |
| `QUERY_REWRITE_MODEL` | 请求体 `model` | 空 | 例 `deepseek-flash` |
| `QUERY_REWRITE_TIMEOUT` | 单次改写超时（秒） | `10` | 超时自动退回原查询（仍 200） |
| `QUERY_REWRITE_MAX_CHARS` | 触发改写的输入长度上限 / 输出截断上限 | `300` | 必须为正 |
| `QUERY_REWRITE_MAX_TOKENS` | 单次改写 token 预算 | `512` | **别调小**：推理模型先耗 token 在隐藏推理上，`64` 会得到空答案 |
| `QUERY_REWRITE_TARGET_LANGUAGE` | 目标语言 | `en` | 当前无代码读取（预留） |
| `SEARCH_LOG_ENABLED` | 是否记录检索日志 | `true` | 关掉即不写检索日志表 |
| `SEARCH_LOG_RESULTS_LIMIT` | 每条日志最多记多少篇结果 | `20` | |

#### 1.3.4 导入与上传

| 变量名 | 作用 | 默认值 | 可选值 / 说明 |
|---|---|---|---|
| `INGEST_DOWNLOAD_TIMEOUT` | URL 导入的下载超时（秒） | `120` | |
| `INGEST_MAX_FILE_MB` | 单个 PDF 大小上限 | `100` | 超限 → 该文件 `rejected` / 单文件请求 422 |
| `INGEST_CONCURRENCY` | 同时运行的导入流水线数 | `2` | `>0`；多出来的上传停在 `QUEUED`；embedding 是瓶颈，本机别调大 |
| `INGEST_ALLOW_PRIVATE_HOSTS` | SSRF 闸的私网白名单（主机名或 CIDR，逗号分隔） | 空 | **空 = URL 导入只允许公网**；主机名条目整体信任，CIDR 只放行命中网段的地址。下载连接已校验的 IP，保留域名和 HTTPS 证书校验，逐跳校验重定向；不使用环境 HTTP 代理。命中闸 → 400 `SSRF_BLOCKED` |
| `INGEST_UPLOAD_CONCURRENCY` | 在途上传请求上限 | `2` | 超出返回 `429 + Retry-After: 2` |
| `INGEST_QUEUE_HIGH_WATERMARK` | 处理队列深度阈值 | `50` | 达到后**只拒多文件**请求（429）；`0` 关闭该限制 |
| `INGEST_MAX_FILES_PER_REQUEST` | 单请求文件数上限 | `20` | 超出 422 |
| `INGEST_MAX_REQUEST_MB` | 单请求总字节上限 | `200` | 超出 413（此时尚未写 staging） |
| `INGEST_LOCAL_ROOTS` | 目录导入白名单根，`;` 或 `,` 分隔 | 空 | **空 = `/api/papers/ingest/dir` 关闭（404）**；越界 403 |
| `INGEST_ARCHIVE_MAX_MB` | zip 压缩包本体上限 | `500` | 超出 422 |
| `INGEST_ARCHIVE_MAX_FILES` | 解包条目数上限 | `2000` | zip bomb 防护 1/3 |
| `INGEST_ARCHIVE_MAX_UNCOMPRESSED_MB` | 解压总量上限 | `5000` | 防护 2/3 |
| `INGEST_ARCHIVE_MAX_RATIO` | 压缩比上限 | `100` | 防护 3/3；`0` 关闭该限制 |
| `INGEST_ARCHIVE_TMP_DIR` | 临时解包目录 | 空（系统 temp） | |
| `INGEST_ARCHIVE_TTL_HOURS` | 解包目录保留时长（小时） | `24` | 由清理任务回收 |
| `INGEST_GC_INTERVAL_S` | 清理任务间隔（秒） | `300` | 启动时必跑一次 |

#### 1.3.5 解析

| 变量名 | 作用 | 默认值 | 可选值 / 说明 |
|---|---|---|---|
| `PARSER_BACKEND` | 解析后端 | `docling` | `docling` / `pymupdf`；docling 不可达时**自动降级**为 pymupdf 并写降级账本 |
| `PARSER_CONCURRENCY` | 并发解析数 | `1` | `>0`；docling 是 CPU 密集型，保持 1 |
| `PARSER_CACHE` | 解析产物是否缓存到对象存储 | `true` | `true`/`false`；命中即重放（不重复调用解析服务） |
| `PARSER_MAX_PAGES` | 只解析前 N 页 | `0`（整篇） | `>0` 时仅作用于 docling，且该次解析**不进缓存**，降级账本记 `pagination_truncated` |
| `DOCLING_URL` | docling-serve 地址 | 空 | **空 = 关闭 docling 后端**（立即降级 pymupdf，不会等待超时） |
| `DOCLING_TIMEOUT` | 客户端读超时（秒） | `660` | **必须大于** `DOCLING_DOCUMENT_TIMEOUT` |
| `DOCLING_DOCUMENT_TIMEOUT` | 服务端单文档超时（秒） | `600` | 服务端默认无期限，会让一篇论文长时间占满 CPU |
| `DOCLING_MAX_RETRIES` | 瞬时失败重试次数 | `1` | 只对 5xx/超时/空 body 重试；4xx 不重试 |
| `DOCLING_OCR` | 是否开启 OCR | `false` | 电子版 PDF 无需 OCR；开启后吞吐显著下降 |
| `DOCLING_TABLE_MODE` | 表格识别模式 | `accurate` | `accurate` / `fast` |
| `DOCLING_FORMULA_ENRICHMENT` | 公式转 LaTeX | `false` | 最贵的一项（数倍耗时）；开启需同时配 preset 且镜像含公式模型；**该值属于解析缓存身份** |
| `DOCLING_FORMULA_PRESET` | 公式模型预设名 | `codeformulav2` | 公式开启时必填，否则服务端 404 |
| `DOCLING_PAGE_BREAK` | 页分隔标记字面量 | `<!-- page-break -->` | 两侧使用的同一份方言，数量恒为「页数 − 1」 |
| `DOCLING_IMAGE_TAG` | 镜像 tag 兜底版本 | 空（取不到服务端版本时元数据记空） | 仅当 docling 端点不暴露 `/version` 时才需要设 |

#### 1.3.6 分块

| 变量名 | 作用 | 默认值 | 可选值 / 说明 |
|---|---|---|---|
| `CHUNK_MODE` | 切块策略 | `length` | `length`（按 token 预算）/ `semantic`（按句子相似度低谷切） |
| `CHUNK_SEMANTIC_THRESHOLD` | 语义模式的低谷阈值（余弦） | `0.80` | 仅 `CHUNK_MODE=semantic` 生效 |
| `CHUNK_SEMANTIC_MIN_TOKENS` | 低谷处允许切块的最小累积 token | `200` | 仅语义模式生效，避免切出碎片 |

#### 1.3.7 服务与日志

| 变量名 | 作用 | 默认值 | 可选值 / 说明 |
|---|---|---|---|
| `AUTH_ENABLED` | 鉴权总开关 | `false` | `false` = 所有调用方都是匿名 admin（日志记 `key=anonymous`），读与写全放行；`true` = **写接口**（导入/重试/单篇重建/元数据改动/删除）要 Bearer key，读接口按 `AUTH_READ_ACCESS` 决定。为 `true` 时拒绝 `change-me` 默认密钥、且库/env 一把 key 都没有时拒绝启动 |
| `AUTH_READ_ACCESS` | 读门策略 | `public` | `public` = 读接口**不读凭证**：缺 key 或 key 写错都照答 200，调用者按匿名 read 身份记日志；`key` = 读接口与写接口同一套规矩（缺凭证 401、凭证不匹配 403），`read` 档密钥因此重新有意义。**只在 `AUTH_ENABLED=true` 时有作用对象**：为 `false` 时本键无效，属合法组合、**启动不告警**；取值非法（不是这两个之一）则启动即报错。无论取哪个值，写接口与批量重建的表现完全一致（见 [#2.1.1](#211-端点--最低密钥档位auth_enabledtrue-时)） |
| `PAPER_API_KEY` | 引导管理员密钥（Bearer，prefix `default`） | `change-me` | `AUTH_ENABLED=true` 时**务必换掉**；启动时会被 upsert 成 `api_keys` 表里 `source=env` 的 admin 行；改了要重启应用 |
| `PAPER_API_HOST` | 监听地址 | `0.0.0.0` | 只对本机开放可写 `127.0.0.1`；`AUTH_ENABLED=false` 且非回环地址时启动打 WARNING |
| `PAPER_API_PORT` | 监听端口 | `8077` | |
| `HEALTH_HTTP_TIMEOUT` | 每个依赖探针的超时（秒） | `10` | **统一一个值，不按"本机/外部"分档**；PG 的检查也走这个预算（超时判 `error`，不让 `/health` 无限等） |
| `HEALTH_TIMEOUT_OVERRIDES` | 单个依赖的超时覆盖 | 空 | `name=seconds`，逗号或分号分隔（如 `docling=30,embedding=5`）；覆盖优先于统一默认值，写错直接报错 |
| `HEALTH_PROBE_RETRIES` | 探针失败后的额外尝试次数 | `1` | 只作用于 HTTP 探针（PG 由客户端自己重连） |
| `HEALTH_PROBE_CACHE_TTL` | 每个依赖探针结论的复用时长（秒） | `300`（5 分钟） | **对所有依赖生效**（本地也缓存：批量上传期间 `/health` 被反复调用，不该每次都重探整个栈）。它同时就是"新鲜度"上限：依赖挂掉后最多这么久才会被改口 |
| `METADATA_SYNC_INTERVAL_S` | 元数据索引同步重试周期（秒） | `5` | 大于 0；只更新快照，不重算向量 |
| `METADATA_SYNC_BATCH_SIZE` | 每批同步论文数 | `20` | 范围 1–200；失败任务持久保留并轮转重试 |
| `HEALTH_CACHE_TTL_OVERRIDES` | 单个依赖的缓存时长覆盖 | 空 | `name=seconds`，逗号或分号分隔（如 `opensearch=30,embedding=900`）；语法与超时覆盖一致，写错直接报错 |
| `HEALTH_PROBE_ON_STARTUP` | 启动时把每个依赖探一次并写日志 | `true` | 失败只告警、不拦启动；结论同时落缓存。**探测只按需（这一次 + 每次调 `/health`），没有定时器** —— 周期探第三方 API 逐次计费；不想要这次启动探测就设 `false` |
| `LOG_LEVEL` | 日志级别 | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `LOG_FILE` | API 文件日志 | `logs/app/paperbox.log` | 只能写入 `logs/app` 直接子文件，设为空只写标准输出 |
| `CLEANUP_LOG_DAYS` | 日志保留天数 | `30` | 正整数；API 轮转日志按天过期，不需要开启自动历史清理 |
| `LOG_MAX_BYTES` | 单文件字节上限 | `52428800` | 至少 1024 字节 |
| `LOG_BACKUP_COUNT` | 轮转文件数上限 | `5` | 1 至 100，不含当前文件 |

> **改完根 `.env` 必须重启应用**：配置在启动时读入，`--reload` 不会重读。

#### 1.3.7.1 密钥分发（`AUTH_ENABLED=true` 时）

密钥表 `api_keys` 只存 `sha256(完整密钥)`，完整密钥只在创建时打印一次。权限共 **4 级**：`public`（无凭据）
与三档密钥 `read < write < admin`。

- **`read`**：读接口**全部**可用。读门为 `public`（默认）时它与不带 key 等价；把
  `AUTH_READ_ACCESS` 设为 `key` 之后，它就是唯一能读的档位（此时不带 key 会被 401 挡住）。
- **`write`**：上面那些加上**全部增删改** —— 导入、重试、单篇重建索引、元数据改动（含回滚与裁决）、删除。
- **`admin`**：上面那些加上**批量/整库重建索引**（`POST /api/papers/reindex`，小时级、打满 embedding）。
  它是 `admin` 唯一的专属端点（2026-10-12 起删除并入 `write`）。

MCP 写工具按同一套档位判定，四个写工具都要求 `write`（含 `paper_delete`；MCP 不提供批量重建，
所以 MCP 面上暂时没有 `admin` 专属工具），且仍受 `MCP_WRITE_ENABLED`/`MCP_ALLOW_*` 服务端开关约束。
每条请求日志、检索日志（`search_queries.key_prefix`）与 MCP 审计行都记录密钥**前缀**（归因用，永不落完整密钥）；
读门为 `public` 时无凭证请求记 `anonymous`，读门为 `key` 时记 `-`。

```bash
uv run python scripts/manage_keys.py create --prefix hermes --role write
uv run python scripts/manage_keys.py list
uv run python scripts/manage_keys.py revoke hermes --yes
```

**一把钥匙只有一个名字：`prefix`**（2026-10-12 起）。它就是创建时填的那一个值，同时承担三个角色：日志归因
（请求日志 `[key=<prefix>]`、`search_queries.key_prefix`）、MCP 审计标签（`Envelope.meta.agent` 与
`mcp_call` 行的 `agent` 字段），以及你在管理层面上指的「哪把钥匙」。规则：`[a-z0-9_-]{2,32}`、
全局唯一、不能改（要改就是重发一把）；32 位宽度足够 `owner-agent` 甚至 `env-owner-agent` 这类命名。

**重发（换一把钥匙、保留同一个 prefix）**：对同一个 prefix 再跑一次 `create` 即可 —— 脚本先打印库里那一行
（档位 / 来源 / 创建时间 / 备注），然后问 `replace '<prefix>' and issue a new key? [y/N]`：

- 答 `y` → **硬删旧行 + 同一事务里建新钥匙**：旧密钥立刻失效，持有它的人被锁在外面，没有宽限期；
- 答 `n` 或直接回车 → 什么也不改，退出码 1；
- **非交互**（stdin 不是终端）→ 不替你做决定，直接拒绝并提示用 `--yes` 表达「就是要替换」（占位脚本/自动化用这个）。

`source=env` 的引导行**永远不会**被替换或吊销（下次启动会被 env 重新写回），要从 `.env` 移除并重启。
注意：`prefix` 不能改 —— 想换标识就是换一把新钥匙（`prefix` 是唯一标识，也是日志归因的依据）。

**吊销 = 删除**（2026-10-12 起）：`revoke <prefix> --yes` 直接把那一行从库里删掉，立即生效
（下一次请求即 403），**没有 tombstone、不可恢复**。留一行退役记录只会占着 `prefix`、让人以为「还能找回来」；
一把钥匙真正退役时的动作是**重发**（见上），那条路会把这一行替换掉。

**密钥丢失 / 忘记了的恢复**（2026-10-12 补）：

| 情况 | 怎么办 |
|---|---|
| 记得前缀、忘了密钥值 | **找不回来**（库里只有 sha256，不可逆）。用 `list` 确认前缀，然后**重发**：同 prefix 再 `create`，确认替换 → 旧密钥立刻失效、新密钥打印一次 |
| 引导密钥 `PAPER_API_KEY` 忘了 | 它明文写在仓库根 `.env`（`AUTH_ENABLED=true` 时非 `change-me`），本机可读；`.env` 也丢了就**写一个新的值**并重启 —— 启动时会 upsert 成 `source=env` 的 admin 行，**不需要知道旧值** |
| 一把能用的钥匙都没有（进不去） | ① 首选：在 `.env` 写一个新的 `PAPER_API_KEY`（或 `PAPER_API_KEYS=前缀:key`）并重启，离线、不需要旧值；② 或者用 `manage_keys.py create --prefix rescue --role admin` 从库里新建一把（需要能连 Postgres）；③ 应急：临时 `AUTH_ENABLED=false` 重启（读写全放行，只在紧窗口用，用完改回） |
| 改/重发了钥匙之后 | **客户端不会自动更新**：在 WebUI 连接设置中提供新密钥；本机 Vite 代理则更新 `frontend/.env.local` 的 `PAPERBOX_API_KEY` 并重启前端。Hermes 的 `mcp_servers.paperbox.headers.Authorization`（以及 codex 若接入）也要各自更新，否则一直 403 |

#### 1.3.8 时区

API 与依赖容器默认采用 `Asia/Shanghai`；WebUI 将接口时间按浏览器本机时区显示：

| 位置 | 怎么设 | 影响什么 |
|---|---|---|
| 应用进程（API） | `app/core/config.py` 导入期 `os.environ.setdefault("TZ", "Asia/Shanghai")` + `time.tzset()`，可用 `.env` 的 `TZ` 覆盖 | 日志时间戳（形如 `2026-10-10T21:54:44+0800`）、不带偏移的时间戳、`datetime.now()` |
| 依赖容器 | `infra/docker-compose.yml` 每个服务的 `TZ`（Postgres 另加 `PGTZ` 给容器内客户端） | 容器日志；**`docker exec ... psql` 看到的时间** |
| WebUI | React 使用浏览器本机时区；Nginx 访问日志使用容器时区，默认镜像为 UTC | 页面显示与访问日志可能采用不同偏移；对齐时比较绝对时刻 |

```bash
# 自查：三处都该显示同一时刻（UTC+8）
date                                            # 宿主
docker exec paperbox-postgres date              # 容器
docker exec paperbox-postgres psql -U postgres -d paperbox -tAc "show timezone; select now();"
```

两条容易踩的：

- **`timestamptz` 存的是绝对时刻**。改 `TZ` 不改任何已存数据，只改"怎么解释/渲染"；
  所以历史时间戳不需要迁移。
- **两个时间戳别混**（2026-10-10 起）：`decided_at` = 这条声明**写入账本**的时刻（`server_default`），`decision_at` = 人类**裁决**它的时刻（`NULL` = 没有人类碰过）。`decision_at`（迁移 `a41f7c2d9b30`）
  由三个裁决入口（`conflicts/dismiss`、`metadata/rollback`、手工 PATCH）写入。
  记录该列之前入库的裁决行不含 `decision_at`；要用访问日志补历史值，跑
  `uv run python scripts/backfill_decision_times.py`（默认试运行，`--apply` 才写）。

### 1.4 容器配置（`infra/.env`）

#### 1.4.1 依赖容器总览

| 容器名 | 镜像 / 构建 | 端口（宿主→容器） | 数据目录变量 | 健康检查 | 起不来的典型原因 |
|---|---|---|---|---|---|
| `paperbox-postgres` | `postgres:15.2-alpine` | `5432` | `POSTGRES_DATA_DIR` | `pg_isready` | `POSTGRES_PASSWORD` 未设（必填） |
| `paperbox-opensearch` | `opensearchproject/opensearch:3.6.0` | `9200` | `OPENSEARCH_DATA_DIR` + `OPENSEARCH_BACKUP_DIR` | `_cluster/health` | 内存不足；改了 `path.repo` 未重建容器 |
| `paperbox-minio`（仅 `legacy-minio` profile） | `minio/minio:RELEASE.2025-07-23T15-54-02Z-cpuv1` | `9000`（API）、`9001`（控制台） | `MINIO_DATA_DIR` | `/minio/health/live` | `MINIO_ROOT_USER/PASSWORD` 未设（必填） |
| `paperbox-docling`（可选） | 官方 `quay.io/docling-project/docling-serve-cpu`（tag 见 compose 注释） | `8091→5001` | `DOCLING_DATA_DIR` | `/health` | 只带 `--profile local-docling` 才启动；内存上限给小了会被 OOM-kill |

**时区**：依赖服务统一 `TZ=${TZ:-Asia/Shanghai}`（缺省即 `Asia/Shanghai`，见 [#1.3.6](#136-分块)）。
Postgres 额外设 `PGTZ`，容器内的 `psql` 才不会退回 UTC。**MinIO 镜像里没有 tzdata**，只给 `TZ` 会打印成 `13:53 Asia`（名字认了、偏移仍是 0）—— 所以它的 compose 里把宿主的
`/usr/share/zoneinfo/Asia/Shanghai` 同时挂到 `/etc/localtime` 与同名 zoneinfo 路径上。

#### 1.4.2 凭据与端口

| 变量名 | 作用 | 默认值 | 可选值 / 说明 |
|---|---|---|---|
| `POSTGRES_PASSWORD` | PostgreSQL 口令 | `change-me-postgres` | **必填**；要与根 `.env` 的 `POSTGRES_PASSWORD` / `POSTGRES_DSN` 一致 |
| `MINIO_ROOT_USER` | MinIO 用户名 | `paperbox` | 仅旧 MinIO 部署必填；要与根 `.env` 的 `MINIO_ACCESS_KEY` 一致 |
| `MINIO_ROOT_PASSWORD` | MinIO 口令 | `change-me-minio` | 仅旧 MinIO 部署必填；要与根 `.env` 的 `MINIO_SECRET_KEY` 一致 |
| `PAPERBOX_BIND_IP` | 依赖容器端口绑定地址 | `0.0.0.0` | 服务器上可设 `127.0.0.1`，只让本机应用访问依赖 |
| `OPENSEARCH_ADMIN_PASSWORD` | OpenSearch 初始管理员口令 | `ChangeMe-Initial-Admin-2026!` | 当前安全插件被禁用，**不参与校验**；将来启用时必须改成强口令 |

#### 1.4.3 数据目录（改这里才能搬家）

| 变量名 | 作用 | 默认值 | 可选值 / 说明 |
|---|---|---|---|
| `POSTGRES_DATA_DIR` | 数据库数据目录 | `./data/postgres` | 服务器建议绝对路径，如 `/srv/paperbox/data/postgres` |
| `OPENSEARCH_DATA_DIR` | 检索库数据目录 | `./data/opensearch` | |
| `OPENSEARCH_BACKUP_DIR` | 快照仓库落点 | `./data/opensearch-backups` | 挂到容器 `/mnt/backups`，与 `-Epath.repo` 一致 |
| `MINIO_DATA_DIR` | 对象存储数据目录 | `./data/minio` | |
| `DOCLING_DATA_DIR` | docling 缓存目录（可选容器） | `./data/docling` | 模型在镜像里，这里只放缓存 |

> 改数据目录后必须 `docker compose up -d --force-recreate <服务>`（**只 `restart` 不生效**，挂载在创建时就固定了），> 且换目录前请先停容器并把旧目录整体复制过去。

#### 1.4.4 可选：docling 解析容器

| 变量名 | 作用 | 默认值 | 可选值 / 说明 |
|---|---|---|---|
| `DOCLING_MEM_LIMIT` | 容器内存上限 | `3000m` | 同时作为 swap 上限（禁止用 swap，防止拖垮整机） |
| `DOCLING_CPUS` | CPU 配额 | `4` | 给太多会让同机其他容器饿死 |
| `DOCLING_DATA_DIR` | docling 缓存目录 | `./data/docling` | 挂 `/var/lib/docling`，只放缓存 |

启动本机 docling（默认**不启动**，只在需要时按 profile 起）：

```bash
cd infra && docker compose --profile local-docling up -d docling
# 然后在根 .env 里把 DOCLING_URL 指过去，并重启应用
```

镜像用官方 `docling-serve-cpu`，开箱即用（无公式识别）。**需要公式/代码识别**时，
把 CodeFormulaV2 模型目录挂进容器（官方镜像一律不自带该模型），取法与挂载点见
`infra/docker-compose.yml` 的 docling 段注释。

### 1.5 部署到服务器

两种形态，按需要选：

| 形态 | 做法 | 适用 |
|---|---|---|
| A. 应用直跑宿主（推荐） | 依赖容器（postgres / opensearch，另可按需 `--profile local-docling` 起 docling）跑 docker，应用用 `uv run uvicorn` 或 systemd 托管，依赖地址填 `127.0.0.1` | 单机部署、最省事 |
| B. 应用也容器化 | `docker compose -f docker-compose.yml up -d --build`（根目录那份 compose 只打包应用） | 要统一编排时 |

形态 B 的两个要点：依赖地址要么指向宿主网关 `host.docker.internal`（根 compose 已配 `extra_hosts`），要么把两份 compose 加进同一张 external 网络、地址直接写服务名（`postgres:5432` / `opensearch` / `minio`）。

**安全建议**：`infra/.env` 设 `PAPERBOX_BIND_IP=127.0.0.1`，只暴露应用端口（8077，或经反代走 443）；
`PAPER_API_KEY` 换成强口令；依赖服务不要直接暴露公网。

### 业务备份与恢复

管理员打开侧栏「系统管理 → 备份与恢复」。仅支持本地文件存储，和独立安装脚本的 `./paperbox backup` 是两种格式，不能互相导入。

- **新建备份**：保存 PostgreSQL 业务表（含切块、元数据及历史记录）、WebUI 运行配置、`extracted` 与 `figures` 目录中的非 PDF 文件，以及活动索引的映射、文档和向量。恢复索引不需重新解析或调用模型。**不包含 PDF 原件、部署环境变量、鉴权表、日志、其他物理索引和模型文件。**
- **进度**：提交后显示当前阶段和累计耗时。数据库、解析产物、索引分别按表、目录、文档计算阶段百分比。`GET /api/admin/backups` 返回 `operation`、`elapsed_seconds` 及 `progress`（`completed`、`total`、`unit`，无计数时为空）。校验通过后才显示完成。
- **定时备份**：默认关闭；开启后按服务器时间每日执行一次，默认 03:00，保留最近 7 份（可设 1 至 365）。当天错过时间会在 API 运行后补做。成功生成新包后才轮换定时备份，不清理手动、导入及恢复前备份。
- **导出与导入**：备份列表显示时间、类型、版本、索引文档数和大小。导入 `.pbbackup`（最多 128 GiB）只加入列表，不立即恢复。导出包经过签名但未加密，可能含模型服务密钥和论文正文，请限制访问。关闭鉴权时所有可访问 API 的人都是管理员。
- **删除**：确认后永久移除选中的服务器备份文件，不影响论文库和已导出的副本。删除当天的定时备份不会触发当天补做。管理员接口 `DELETE /api/admin/backups/{id}` 成功返回 204，备份不存在返回 404，备份或恢复执行中返回 409。
- **保存位置**：源码运行在 `data/settings/backups/`，容器使用 `settings` 卷内的 `backups/`。务必单独安全保存其中的 `instance.key`；仅同一实例签名、应用版本和数据库迁移版本匹配的备份可恢复，丢失密钥无法重新导入。原件需另行保护。
- **恢复**：先确认原件卷正确挂载，留足安全备份、解析产物和新索引所需空间。输入 `RESTORE` 确认后先自动创建安全备份，再写入独立索引并核对数量，恢复同名解析文件和业务表，切换活动别名。旧物理索引保留；如原索引已丢失，安全备份的索引为空。完成后重启 API 加载配置。恢复不会清除额外的文件，也不能找回已永久删除的 PDF；请运行一致性检查。

请在无导入任务时操作。单进程 API 在备份和恢复时暂停普通业务访问，独立脚本和外部写入须自行停止。异常时检查页面和服务日志；发生断电等中断时，数据库、文件和索引并非跨系统原子提交，应检查三者并按需使用安全备份恢复。

管理员 API 前缀 `/api/admin/backups`：`GET` 列出计划、任务状态和历史，`POST` 新建；`POST /schedule` 接收 `enabled`、`time`（HH:mm）、`keep`；`POST /import` 使用 `application/octet-stream`；`GET /{id}/export` 下载；`POST /{id}/restore` 接收 `{"confirm":"RESTORE"}`。新建和恢复返回 202 后轮询列表；冲突返回 409，签名或输入无效返回 422。

**整机备份与迁移**（三处要一起搬，别重算向量）：

| 数据 | 备份/迁移方式 |
|---|---|
| 元数据（PostgreSQL） | `pg_dump` / `pg_restore` |
| 原件与解析产物 | 停写后备份完整文件目录或 `files` 卷（含隐藏文件）；旧 MinIO 使用 `mc mirror` |
| 检索索引（OpenSearch） | 快照仓库（`uv run python scripts/setup_snapshots.py`）或 `scripts/create_index.py --migrate-from` 服务端复制 |

### 1.6 常用运维命令

| 命令 | 用途 |
|---|---|
| `uv run python scripts/healthcheck.py` | 依赖 + 应用 + 索引 + 检索管道一键自检 |
| `uv run python scripts/create_index.py` | 幂等创建索引与别名；`--migrate-from <旧索引>` 服务端复制文档 |
| `uv run python scripts/refresh_index_metadata.py` | 只刷新索引里的元数据快照（秒级，不重算向量） |
| `POST /api/papers/reindex` | **批量/整库重建索引**：自动检测"为什么要重建"（换 embedding 模型 / 换解析器 / 未决降级 / 缺 chunk），默认 `dry_run=true` 只报告；确认后带 `dry_run=false` 才排队。整库是小时级操作 |
| `POST /api/papers/{paper_id}/reindex` | 重建某篇论文的切块与向量（较慢） |
| `uv run python scripts/check_consistency.py` | 三端（数据库/对象存储/索引）只读对账 |
| `uv run python scripts/setup_snapshots.py` | 建/核对快照仓库与定时快照策略；`--restore-check` 做恢复演练 |
| `uv run python scripts/cleanup.py --paper-id UUID` | 为指定软删论文生成永久删除预览；也可用 `--deleted-before ISO时间` 选择不超过 100 篇 |
| `uv run python scripts/cleanup.py --apply-preview JOB_ID` | 执行固定预览；覆盖关联行、记录过的对象桶和已登记索引文档，失败后用 `--retry-job JOB_ID` |
| `uv run python scripts/eval.py` | 对运行中的服务跑定标集评测（检索质量） |
| `uv run python scripts/bulk_ingest_dir.py <目录>` | 批量导入一个目录（同机零传输） |
| `uv run python scripts/acceptance_mcp.py [--with-writes]` | MCP 端点一键验收：传输/鉴权/十工具/异常路径，**自带清理**（只读模式 38 项；`--with-writes` 多一节写工具验收，需要 `MCP_WRITE_ENABLED=true` 才有内容） |

**升级已有部署到新版本**（顺序别换）：

> 升级到 **0.12.0** 请先读专门的 [升级指引](UPGRADING.md)；从 0.5.x 等旧部署升级还需核对历史迁移——
> 里面有 API key 标识改 `prefix`、吊销即删除的迁移、以及“检索索引停在旧一代映射”的可操作性
> 步骤。下面是通用顺序：

```bash
# 0) 备份（schema 迁移不可逆）
docker exec paperbox-postgres pg_dump -U postgres paperbox > backup-$(date +%F).sql
# 1) 停服：迁移期间别让旧代码碰新 schema（旧代码 + 新库会报 UndefinedColumn）
# 2) 换上新代码，先迁移、再起服务
uv run alembic upgrade head
uv run python scripts/manage_keys.py list    # 钥匙还在、prefix 未变即为正常
```

要点：**代码与 schema 必须一起换** —— 旧代码 + 新库、新代码 + 旧库都会报错（前者选列失败、后者插入缺列）。
迁移中的破坏性动作会在升级日志里打印（例：`api_keys: removed 2 retired key(s) whose rows would have
resurrected them: old-a, old-b`），看到它就说明旧版那些「已吊销但留档」的行被清掉了 —— 这是刻意的：
新版本没有这个状态，留着它们会让本该失效的钥匙**恢复访问**。

### 1.7 MCP 接入（让 agent 直接查/读论文）

paperbox 自带一个 **MCP（Model Context Protocol）端点**，让 codex / Claude Code / Hermes / 自研 harness
这类 agent 把论文库当成「检索 + 阅读」工具用，无需写 HTTP 代码。**默认关闭**，需要显式开两个配置：

| 配置 | 作用 | 默认 | 说明 |
|---|---|---|---|
| `MCP_ENABLED` | 是否挂载 `/mcp` | `false` | 打开时**必须**同时给白名单，否则**启动报错** |
| `MCP_ALLOWED_HOSTS` | 允许访问的 `Host` 白名单 | 空 | 逗号分隔；**每个 agent 访问用的 IP 与主机名都要写**，且各写 `host` 与 `host:*` 两种（客户端发的是 `Host: host:port`） |
| `PAPER_API_KEYS` | 引导管理员多 key（`prefix:key` 分号分隔） | 空 | 启动时 upsert 成 `api_keys` 表的 admin 行（左边那半就是该钥匙的 prefix，日志与审计都用它）；空则回落到 `PAPER_API_KEY`（prefix = `default`）。给 agent 分发**带档位**的 key 用 `scripts/manage_keys.py`（见 [#1.3.7.1](#1371-密钥分发auth_enabledtrue-时)） |
| `MCP_WRITE_ENABLED` | 写工具总闸 | `false` | 关闭时 4 个写工具**不存在**（不出现在工具列表，按名字也调不到） |
| `MCP_ALLOW_DELETE` / `MCP_ALLOW_REINDEX` / `MCP_ALLOW_METADATA_WRITE` | 三个写工具分开关 | `false` | 受总闸约束；导入工具只受总闸管 |
| `MCP_MAX_CHARS` / `MCP_MAX_CHARS_CEILING` | 单次正文预算 / 上限 | `8000` / `32000` | 超上限**报错不裁剪** |
| `MCP_WAIT_SECONDS` | 写工具等待作业完成的秒数 | `120` | 客户端 per-tool timeout 要 ≥ 它 |
| `MCP_PUBLIC_BASE_URL` | 下载链接的对外基地址 | 空 | 仅 stdio 兜底用：正常情况下链接按 agent 实际访问的 host 拼 |

起服务（示例，把 `<IP>` 换成 agent 会访问的地址）：

```bash
# .env 里加上：
#   MCP_ENABLED=true
#   MCP_ALLOWED_HOSTS=127.0.0.1,127.0.0.1:*,192.168.0.20,192.168.0.20:*,my-host,my-host:*
#   PAPER_API_KEYS=hermes:<key1>;codex:<key2>
uv run uvicorn app.main:app --host 127.0.0.1 --port 8077 --workers 1
# 启动日志会打印生效白名单（排查 421 的第一手材料）
```

**10 个工具**（只读 6 个默认可用；写工具 4 个默认关闭）：

| 类型 | 工具 | 作用 |
|---|---|---|
| 读 | `paper_search` | 自然语言检索（中文/英文），返回论文 + 证据块，每条都带页码与章节 |
| 读 | `paper_get` | 单篇元数据 + 字段来源（provenance）+ 解析降级记录 |
| 读 | `paper_get_chunks` | 按阅读顺序读正文，带字符预算与续读游标 |
| 读 | `paper_get_context` | 取某个证据块的前后文（把结论放回上下文） |
| 读 | `paper_get_file` | 给 PDF 原件的下载链接（`/api/papers/{id}/file`，公开、无签名、不过期） |
| 读 | `paper_job_status` | 跟踪导入/重建作业 |
| 写 | `paper_import` | 导入一篇（URL 或服务器上的 PDF 路径） |
| 写 | `paper_reindex` | 重建某篇的切块与向量（默认 `dry_run=true` 只报影响面） |
| 写 | `paper_delete` | 删除某篇（默认 `dry_run=true`，软删） |
| 写 | `paper_update_metadata` | 改元数据，返回「旧值 → 新值」 |

四个客户端的配置片段、以及 401/403/421 的排障速查，见 `docs/architecture/11-mcp-agent-interface.md` [#10](docs/architecture/11-mcp-agent-interface.md#10-客户端接入)。
**已真机验收通过：Hermes、codex**（codex 非交互跑要给 `--dangerously-bypass-approvals-and-sandbox`，因为 codex 对 MCP 调用走自己的审批策略）；Claude Code（本机未装）与自研 harness 的片段**未验证**。
**想区分 agent 就各发一把 key**：`AUTH_ENABLED=true` 时推荐 `scripts/manage_keys.py create --role <档位>`（MCP 与 REST 共用，审计记 key 前缀）；env 引导 key 按值认身份，共用一把 key 的 agent 在审计里会同名。
自检：`hermes mcp test paperbox`（Hermes）或直接 `curl` 一次 `initialize` 握手。

---

## 2. API

### 2.1 通用约定

| 项 | 约定 |
|---|---|
| 基址 | `http://<host>:8077`（默认端口 8077） |
| 鉴权 | **四档模型**：`public`（无凭据）与三档密钥 `read < write < admin`，详见 [#2.1.1](#211-端点--最低密钥档位auth_enabledtrue-时)。默认（`AUTH_READ_ACCESS=public`）读接口**不读凭证**：不带 key 直接 200，带了无效 key 也照答 200；改为 `key` 后读接口与写接口同一套规矩（缺凭证 401、凭证不匹配 403）。`AUTH_ENABLED=true` 时写接口要 `Authorization: Bearer ***、凭证不匹配 403、档位不足 403（detail 含 `insufficient role`）。key 来自 `api_keys` 表（`scripts/manage_keys.py`）或 env 引导密钥，MCP 与 REST 共用同一套 |
| 请求体 | JSON（`Content-Type: application/json`），上传类接口用 `multipart/form-data`；元数据导入另支持 JSONL 请求体，见[元数据](#27-元数据) |
| 交互式文档 | `GET /docs`（OpenAPI 3.1，可直接试调）；**MCP 端点 `/mcp` 不在里面**（挂载而非路由，见 [#1.7](#17-mcp-接入让-agent-直接查读论文)） |
| 错误体 | `{"detail": "..."}`（422 校验错误为 FastAPI 默认结构，含 `loc`/`msg`/`type`） |
| 幂等性 | 建索引、建快照、清理解包目录等运维接口可重复执行 |
| 长任务 | 导入类接口返回 `202` + `job_id`，进度用作业接口轮询 |

#### 2.1.1 端点 → 最低密钥档位（`AUTH_ENABLED=true` 时）

四档：`public`（无凭据）< `read` < `write` < `admin`。「读门」= `AUTH_READ_ACCESS`，**只**影响第一行，
写与 admin 两行在任何读门取值下表现完全一致。

| 档位 | 端点 |
|---|---|
| **public** | `GET /health`、`GET /`、`GET /docs`、`/redoc`、`/openapi.json`（框架/运维端点，任何策略下都不校验凭证） |
| **read** | `POST /api/search`；`GET /api/papers`（列表/详情/file/chunks/degradations/metadata）；`GET /api/consistency`；`GET /api/search-logs`；`GET /api/jobs*`；`GET /api/metadata/review`、`/api/metadata/sources/{source_id}`。读门 `public`（默认）时**不读凭证**：缺 key、key 写错都照常 200（调用者记匿名 read 身份）；读门 `key` 时缺凭证 401、key 写错 403、`read` 档 key 通过 |
| **write** | 五个 `ingest*`；`POST /api/jobs/{id}/retry`；`POST /api/papers/{id}/reindex`（单篇）；`PATCH /api/papers/{id}/metadata`、rollback、`conflicts/dismiss`；`POST /api/metadata/import`、`/sources/**`（含匹配预览与确认）、`/apply`；**`DELETE /api/papers/{paper_id}`** |
| **admin** | **只有** `POST /api/papers/reindex`（批量/整库重建：小时级、打满 embedding） |

### 2.2 服务与自检

| 方法 | 端点 | 说明 | 参数 |
|---|---|---|---|
| GET | `/` | 服务名、版本、文档地址 | 无 |
| GET | `/health` | 应用存活 + 五个依赖（PG、OpenSearch、embedding、rerank、docling，向量和精排均可选）的状态，免鉴权；`degraded` 汇总必需依赖是否就绪，`dependencies` 带每项详情（状态、延迟、原因）；docling 未配 `DOCLING_URL` 时报 `disabled` 且不影响 `degraded` | 无 |
| GET | `/api/consistency` | 三端只读对账：逐篇核对「文件记录 ↔ 对象存储对象」「切块记录 ↔ 索引文档」；响应另含两份普查 `parser_backends`（解析后端）与 `embedding_models.{chunks,documents}`（切块与索引文档各按 embedding 模型计数，`unknown` = 记录该列之前入库的） | `limit`（默认 200，1–1000）、`parser_papers`（默认 `false`，为 `true` 时附上每个解析后端下的存活论文清单） |

### 2.3 导入（五个入口）

| 方法 | 端点 | 说明 | 参数 |
|---|---|---|---|
| POST | `/api/papers/ingest` | 按 URL 导入 PDF | body `source`（**必填**，HTTP(S) 的 PDF 地址）、`source_type`（默认 `url`） |
| POST | `/api/papers/ingest/file` | 上传单个 PDF（`/files` 的封装） | form `file`（**必填**） |
| POST | `/api/papers/ingest/files` | 一次上传多个 PDF（1–20 个） | form `files`（**必填**，可重复） |
| POST | `/api/papers/ingest/dir` | 导入服务器本机目录（**零传输**） | body `root`（**必填**，绝对路径，必须落在 `INGEST_LOCAL_ROOTS` 内）、`glob`（默认 `**/*.pdf`）、`recursive`（默认 `true`）、`limit`（默认 2000）、`dry_run`（默认 `false`，只回清单不建作业） |
| POST | `/api/papers/ingest/compressed` | 上传 zip 压缩包批量导入（**仅 zip**） | form `file`（**必填**） |

五个入口都返回 `202` + 作业信息；`/ingest/files` 逐文件返回 `accepted` / `duplicate` / `rejected`，互不影响。

```bash
# URL 导入
curl -X POST http://127.0.0.1:8077/api/papers/ingest \
  -H "Authorization: Bearer $PAPER_API_KEY" -H 'Content-Type: application/json' \
  -d '{"source": "https://arxiv.org/pdf/1706.03762"}'

# 多文件上传
curl -X POST http://127.0.0.1:8077/api/papers/ingest/files \
  -H "Authorization: Bearer $PAPER_API_KEY" \
  -F "files=@a.pdf" -F "files=@b.pdf"
```

### 2.4 论文

| 方法 | 端点 | 说明 | 参数 |
|---|---|---|---|
| GET | `/api/papers` | 论文列表（读数据库当前值，支持过滤与分页） | `limit`（默认 20）、`offset`（默认 0）、`status`、`q`（标题子串，不区分大小写）、`venue`（可重复）、`year_from`、`year_to`、`paper_type`（可重复）、`tag`（可重复） |
| GET | `/api/papers/{paper_id}` | 论文详情（含文件列表） | `paper_id`（路径，**必填**） |
| DELETE | `/api/papers/{paper_id}` | 删除论文（软删，返回 204） | `paper_id`（路径，**必填**） |
| GET | `/api/papers/{paper_id}/chunks` | 该论文的切块列表 | `paper_id`（**必填**）、`limit`（默认 50）、`offset`（默认 0） |
| GET | `/api/papers/{paper_id}/file` | 下载 PDF 原件（需 API key） | `paper_id`（**必填**） |
| GET | `/api/papers/{paper_id}/degradations` | 该论文的解析降级记录 | `paper_id`（**必填**）、`include_resolved`（默认 `false`） |
| POST | `/api/papers/{paper_id}/reindex` | 重建该论文的切块与向量（返回 202） | `paper_id`（**必填**） |

### 2.5 检索

| 方法 | 端点 | 说明 | 参数 |
|---|---|---|---|
| POST | `/api/search` | 检索：关键词 / 语义 / 混合，可选精排与过滤面 | 请求体见下表 |
| GET | `/api/search-logs` | 历史检索日志（复盘 Bad Case） | `limit`（默认 50）、`since`（时间下界）、`mode` |

`POST /api/search` 请求体：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `query` | string | — | **必填**，自由文本（中英文均可） |
| `mode` | string | `hybrid` | `keyword`（BM25）/ `semantic`（向量）/ `hybrid`（双路融合） |
| `top_k` | int | `10` | 期望返回的论文数（1–50） |
| `filters` | object | 无 | 见下表 |
| `rerank` | bool | `false` | `true` 时用交叉编码器对候选重排（更准，更慢） |
| `backend` | string | 跟随 `SEARCH_BACKEND` | `native` / `python`，只影响 `mode=hybrid` |
| `facets` | bool | `false` | 同时返回各过滤键在当前过滤条件下的可选值与论文数 |

`filters` 字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `year_from` / `year_to` | int | 发表年份区间 |
| `authors` | string[] | 作者名 |
| `venue` | string[] | 会议/期刊名 |
| `venue_year` | string[] | 会议/期刊**那一届**的年份（与论文自身年份是两回事） |
| `paper_type` | string[] | 论文类型（如 journal / conference） |
| `doi` / `arxiv_id` | string | 精确标识符 |
| `identifier` | string[] | `<scheme>:<值>`，如 `doi:10.1109/...`；未知 scheme 直接 422 |
| `tag` | string[] | 标签（四个来源的并集） |
| `ieee_terms` / `author_terms` / `dynamic_index_terms` / `source_tags` | string[] | 按来源分类的索引词，可分别过滤 |
| `include_references` | bool（默认 `false`） | 默认把参考文献 section（`References`/`Bibliography`）从检索中**排除**——文献条目充满作者名/期刊名/关键词，对普通查询虚高命中；引文类查询设 `true` 放行 |

`POST /api/search` 响应体：

| 字段 | 类型 | 说明 |
|---|---|---|
| `query` | string | 原始查询（恒为请求值） |
| `rewritten_query` | string \| null | 实际用于检索的改写后查询（改写未生效时为 `null`） |
| `mode` | string | 实际使用的检索模式 |
| `backend` | string | 实际使用的融合后端（单腿模式恒为 `python`） |
| `total` | int | 当前过滤条件下命中的**论文**总数（真值） |
| `candidates` | int | 实际喂进聚合的**切块**候选数（解释「为什么返回的论文比候选少」） |
| `took_ms` | number | 本次检索耗时（毫秒） |
| `rerank` | object | `{enabled, applied, model, took_ms}`；降级时 `model`/`took_ms` 为 `null` |
| `rewrite` | object | `{enabled, applied, model, took_ms}` |
| `facets` | object \| null | `facets=true` 时给出各过滤键的取值与论文数；失败为 `null` |
| `results` | array | 论文级结果，见下表 |

`results[]` 每条：

| 字段 | 说明 |
|---|---|
| `paper_id` / `title` / `authors` / `year` | 论文基本信息 |
| `doi` / `arxiv_id` / `venue` / `venue_year` / `paper_type` / `volume` / `issue` / `pages` / `publication_date` | 元数据（缺失为 `null`） |
| `score` | 最终排序分（0–1 相对分） |
| `relevance` | 分档：`high`（≥0.9）/ `medium`（≥0.6）/ `low` |
| `retrieval_score` | 一阶段（召回）分；未精排时为 `null` |
| `rerank_score` | 精排原始分；未精排或精排降级时为 `null` |
| `evidence` | 证据块数组：`chunk_id`、`page`、`section`、`text`（默认最多 3 条/篇） |

```bash
# 混合检索 + 精排 + 过滤面
curl -X POST http://127.0.0.1:8077/api/search \
  -H "Authorization: Bearer $PAPER_API_KEY" -H 'Content-Type: application/json' \
 -d '{"query":"low power SRAM leakage reduction""mode":"hybrid""top_k":5
       "rerank":true,"facets":true,
 "filters":{"year_from":2020"paper_type":["journal"]}}'
```

### 2.6 作业

| 方法 | 端点 | 说明 | 参数 |
|---|---|---|---|
| GET | `/api/jobs` | 作业列表 | `limit`（默认 20）、`offset`（默认 0）、`stage`、`paper_id` |
| GET | `/api/jobs/queue` | 队列状态：在跑数、高/低优先级排队数、并发上限 | 无 |
| GET | `/api/jobs/{job_id}` | 单个作业的阶段、进度与失败归因 | `job_id`（路径，**必填**） |
| POST | `/api/jobs/{job_id}/retry` | 重试失败作业（返回 202） | `job_id`（路径，**必填**） |
| GET | `/api/papers/{paper_id}/figures` | 图片列表，含图注、页码、parts、预览与下载 URL | `limit`、`offset`、可选 `generation_id`；批次变化 409 |
| GET | `/api/papers/{paper_id}/figures/{figure_id}` | 当前批次图片详情 | 论文和图片 UUID |
| GET | `/api/papers/{paper_id}/figures/{figure_id}/file` | 原生 PDF、PNG、缩略图，支持 ETag | `variant=native/preview/thumbnail`、`part=1`、`disposition=inline/attachment` |
| GET | `/api/papers/{paper_id}/figures/download` | 整篇图片 ZIP，包含图注和图号/页码清单 | `variant=native/preview/thumbnail/all`，默认 native；可选 generation_id；从未提取时需 write，返回 202 任务信息，完成后重试 download_url；失败或删除历史不自动重试 |
| POST | `/api/papers/{paper_id}/figures/extract` | 后台提取，202；当前结果可复用则 200 | JSON `force=false`；无 PDF 409，缺工具/队列未启动 503 |
| DELETE | `/api/papers/{paper_id}/figures`、`/figures/{figure_id}` | 全部或单图删除，write 权限 | 支持 `dry_run=true`；存储不可用时返回 cleanup_pending，可重试 |

作业阶段（`stage`）按顺序为：`RECEIVED` → `QUEUED` → `DOWNLOADING` → `STORED` → `PARSING` → `CHUNKING` → `EMBEDDING` → `INDEXING` → `COMPLETED`，任一步失败变 `FAILED` 并带 `error_code` / `error_message`。

### 2.7 元数据

| 方法 | 端点 | 说明 | 参数 |
|---|---|---|---|
| GET | `/api/papers/{paper_id}/metadata` | 元数据 + 每个字段的来源账本（谁在何时写入） | `paper_id`（**必填**） |
| PATCH | `/api/papers/{paper_id}/metadata` | 手动修正元数据 | `paper_id`（**必填**）；body 可含 `title`、`abstract`、`language`、`year`、`venue`、`venue_year`、`volume`、`issue`、`pages`、`paper_type`、`publication_date`、`doi`、`arxiv_id`、`authors`、`tags`、`url`（只提交要改的字段） |
| POST | `/api/papers/{paper_id}/metadata/rollback` | 裁决「采纳被拒值」：把某字段回滚到那条历史主张（即当前被顶掉的值） | `paper_id`（**必填**）；body `field`（**必填**）、`provenance_id`（**必填**，来自 GET metadata 的账本或 `/api/metadata/review`） |
| POST | `/api/papers/{paper_id}/metadata/conflicts/dismiss` | 裁决「保留现值」：值不动，只把这条分歧标成已裁决，从此不进复核清单 | `paper_id`（**必填**）；body `field`（**必填**）、`provenance_id`（**必填**） |
| GET | `/api/metadata/review` | 待复核清单（冲突 / 歧义） | `status`（可重复）、`limit`（默认 50） |
| POST | `/api/metadata/import` | 导入外部题录（IEEE raw / CSL / 通用结构，支持 JSON 和 JSONL） | `source_type`（默认 `import_file`）、`dry_run`（默认 `true`，只看不写）、`apply`、`limit` |
| POST | `/api/metadata/apply` | 提交复核决定 | body `entries`（复核条目）、`mode`（`fill` 默认 / `overwrite`）、`fields`（限定字段） |
| POST | `/api/metadata/sources/{source_id}/attach` | 把待复核来源挂到指定论文，检查强身份冲突 | `source_id`（路径，**必填**）；body `paper_id`（**必填**）、`revision`（建议填写） |
| GET | `/api/metadata/sources/{source_id}` | 来源导入值、候选、匹配原因、版本及处理历史 | `source_id`（路径，**必填**） |
| POST | `/api/metadata/sources/{source_id}/rematch` | 重新匹配，默认只预览 | body `apply`（默认 false）；写入需 `revision`、`expected_paper_id`（无匹配时 null） |
| POST | `/api/metadata/sources/rematch` | 批量重新匹配，最多 50 条，逐条报告失败 | body `items: [{source_id, revision?, expected_paper_id?}]`、`apply`（默认 false） |
| POST | `/api/metadata/sources/{source_id}/create-paper` | 独立创建等待文件的论文，保留原始来源 | body `revision`（必填）；已有标识符不能重复入库，无需填写原因 |
| POST | `/api/metadata/sources/{source_id}/reject` | 拒绝未归属来源；重导入不会自动恢复 | body `revision`（必填），无需填写原因 |
| POST | `/api/metadata/sources/{source_id}/restore` | 将已拒绝来源恢复为待匹配 | body `revision`（必填） |

导入支持直接发送 JSON，或通过 multipart 的 `file` 字段上传 `.json` / `.jsonl` / `.ndjson` 文件。
直接发送 JSONL 使用 `Content-Type: application/x-ndjson`、`application/ndjson` 或 `application/jsonl`。
每行必须是一个论文元数据对象；支持 UTF-8 BOM、CRLF 和空行，末行不要求换行。
JSONL 解码成记录列表后复用 IEEE、CSL 和通用记录的解析流程。语法错误或非对象记录返回 422 并标明物理行号，
整份文件校验完才开始导入，因此此类错误不会留下部分写入；字段语义错误仍按逐条失败记录在导入报告中。

命令行导入同样支持 JSONL，默认预览：

```bash
uv run python scripts/import_metadata.py tests/metadata/ieee_metadata_example.jsonl
uv run python scripts/import_metadata.py tests/metadata/ieee_metadata_example.jsonl --apply
```

> 过滤读的是索引里的元数据快照。元数据修改和清空在同一数据库事务登记同步任务，后台自动更新快照，短暂延迟或索引不可用时会重试；不会重算正文和向量。
> 手动补偿可运行 `uv run python scripts/refresh_index_metadata.py`；需要重新解析、切块或重算向量才用 `reindex`。

---

## 3. 常见问题

### 3.1 HTTP 状态码

| 状态码 | 含义 | 常见触发与处理 |
|---|---|---|
| 200 | 成功 | — |
| 202 | 已受理 | 导入/重试/重建索引类接口：返回的是作业，用 `/api/jobs/{job_id}` 轮询进度 |
| 204 | 成功且无响应体 | `DELETE /api/papers/{paper_id}` |
| 400 Bad Request | 入站 URL 被安全闸拒绝 | URL 导入指向私网地址且未在 `INGEST_ALLOW_PRIVATE_HOSTS` 白名单内（`SSRF_BLOCKED`）；放行办法见 [#1.3.4](#134-导入与上传) 该键说明 |
| 401 Unauthorized | 要凭据的接口没带（或带了格式不对的）凭证：`AUTH_ENABLED=true` 时的**写接口**，以及 `AUTH_READ_ACCESS=key` 时的**读接口** | 缺 `Authorization: Bearer *** 档位不够的 key 打写接口也是 401（视为「你还能带一把更强的 key 进来」）；响应头带 `WWW-Authenticate: Bearer`。读门为 `public`（默认）时读接口**不会** 401 |
| 403 Forbidden | 凭证不匹配，或档位不足 | key 不对（detail 为 `Invalid API key`）；或 key 有效但**档位低于该端点要求**（detail 含 `insufficient role` 并写明差哪一档，见 [#2.1.1](#211-端点--最低密钥档位auth_enabledtrue-时)）；改了 `.env` 后忘了重启应用也会 403。读门为 `public`（默认）时读接口上无效 key **不会** 403 |
| 404 Not Found | 路径不存在或功能未开启 | `/api/papers/ingest/dir` 在 `INGEST_LOCAL_ROOTS` 为空时**就是 404**（功能关闭，不是路径写错） |
| 409 Conflict | 状态冲突 | 重试非 `FAILED` 作业、同篇论文已有活跃导入/重建任务时再次重建或重试、处理中的论文被请求删除，以及维护预览或来源版本失效等；根据 `detail` 刷新状态后操作 |
| 413 Request Entity Too Large | 单请求总字节超限 | 超 `INGEST_MAX_REQUEST_MB`（默认 200 MB）；拆分请求或调大该值 |
| 415 Unsupported Media Type | 文件类型不支持 | 非 PDF 上传；或压缩包不是 zip（7z / rar / tar 一律 415，会把支持格式写在响应里） |
| 422 Unprocessable Entity | 参数校验失败 | 字段类型/取值非法；响应体含 `loc`/`msg`/`type`，对照定位。常见：单文件超 `INGEST_MAX_FILE_MB`、文件数超 `INGEST_MAX_FILES_PER_REQUEST`、`identifier` 的 scheme 不认识 |
| 429 Too Many Requests | 被准入限流 | 在途上传请求超 `INGEST_UPLOAD_CONCURRENCY`，或多文件请求遇上队列水位；**按响应头 `Retry-After` 退避重试**（秒） |
| 500 Internal Server Error | 服务端异常 | 看应用日志；多为外部依赖返回了非预期响应 |
| 503 Service Unavailable | 依赖暂不可用 | 检查外部向量服务、检索索引、对象存储或删除清理任务，退避后重试 |

### 3.2 作业错误码（`error_code`）

出现在 `GET /api/jobs/{job_id}` 与作业列表里，表示**这次导入为什么失败**。

| 错误码 | 含义 | 处理 |
|---|---|---|
| `NO_TEXT_LAYER` | PDF 没有文本层（扫描件） | 当前不支持 OCR；换成有文本层的 PDF，或先自行 OCR |
| `ENCRYPTED_PDF` | PDF 有密码/加密 | 去掉密码后重新导入 |
| `CORRUPT_PDF` | PDF 损坏或不是有效文档 | 重新下载/换源 |
| `DOWNLOAD_FAILED` | URL 下载失败或超时 | 检查 URL 可公开访问、网络可达；必要时调大 `INGEST_DOWNLOAD_TIMEOUT` |
| `OVERSIZED` | 文件超 `INGEST_MAX_FILE_MB` | 拆分或调大上限 |
| `UNSUPPORTED_TYPE` | 类型不支持或内容为空 | 只支持 PDF（压缩包只支持 zip） |
| `DUPLICATE_FINGERPRINT` | 同一篇论文已存在（指纹重复） | 不是错误：库里去重生效。要强制重导先删除原论文 |
| `PARSE_BACKEND_UNAVAILABLE` | 指定的解析后端不可达且**不允许降级** | 只出现在「明确要求某后端且禁止回退」的调用（如验收脚本）；正常流水线会降级并记账 |
| `PARSE_FAILED` | 解析失败 | 看 `error_message` 细节；换解析后端（`PARSER_BACKEND`）再试 |
| `EMBEDDING_FAILED` | 向量化失败 | 检查 外部向量接口与 `EMBEDDING_TIMEOUT`（排队过久会表现为批次失败） |
| `INDEX_FAILED` | 写索引失败 | 检查 OpenSearch 是否健康、索引映射是否匹配（未声明字段会被 `strict` 拒绝） |
| `STORAGE_FAILED` | 文件读写失败 | 检查持久化卷、目录权限及可用空间，旧实例检查 MinIO |
| `INTERRUPTED` | 进程重启打断了作业 | 用 `POST /api/jobs/{job_id}/retry` 重试 |
| `INTERNAL` | 未归类的内部错误 | 看应用日志与 `error_message` |

### 3.3 解析降级码（`degraded_reason` / `GET .../degradations`）

表示**这次导入成功了，但某个环节打了折扣**——不阻塞使用，但要知道结果可能不完整。

| 降级码 | 含义 | 影响 |
|---|---|---|
| `docling_unavailable` | 指定的 docling 后端不可达，已用内置 pymupdf 解析 | 双栏/表格论文的阅读顺序与结构可能不如 docling |
| `docling_rejected` | docling 服务端以 4xx 拒绝请求（401/404/413、preset 未开等）——是**配置错误**而非宕机，已用内置 pymupdf 解析 | 与 `docling_unavailable` 同，但排障方向不同：检查 `DOCLING_*` 配置与镜像能力，而不是网络 |
| `formulas_as_text` | 公式未转 LaTeX（开关关闭，或服务端在公式上失败后自动去掉公式重试） | 正文里的公式以纯文本形式出现 |
| `table_structure_lost` | 表格未能保持结构 | 表格内容仍在正文，但行列表格结构丢失 |
| `reading_order_unverified` | 阅读顺序未经校验（降级解析侧） | 双栏论文可能出现段落顺序错乱 |
| `pagination_truncated` | 只解析了前 N 页（`PARSER_MAX_PAGES > 0`） | 后续页未进入索引；该次解析不进缓存 |
| `section_title_too_long` | 章节标题过长，已降级为正文 | 文本不丢，但不再作为章节标题参与切块与检索 |
| `semantic_fallback` | 语义切块失败，该章节退回定长切块 | 切块边界不如语义模式理想 |
| `parse_degraded` | 解析层其它降级（兜底标记） | 结合 `degraded_reason` 文本判断 |

### 3.4 响应里的「空值」符号

| 现象 | 含义 |
|---|---|
| `rerank.model = null` 且 `rerank_score = null` | **精排静默降级**了：超时（`RERANK_TIMEOUT` 太小）或服务不可用；结果仍是「能搜到但没重排」 |
| `rewrite.enabled = false` | 查询改写开关关闭（`QUERY_REWRITE_ENABLED=false`） |
| `rewrite.applied = false` | 开关开着但本次没改写（纯英文查询，或重写失败降级） |
| `keyword_score` / `semantic_score` 为 `null` | 正常：引擎侧融合只给出一个融合分（`backend=native` 时恒如此） |
| `retrieval_score = null` | 该论文没经过精排（一阶段分的回填只在精排时发生） |
| `facets = null` | 聚合失败只记 warning、不返回 503；`total` 同一纪律：计数失败退回候选池大小 |
| `total >> len(results)` | `total` 是命中的**论文总数**（真值），`results` 只是本次返回的前 `top_k` 篇 |
| `evidence` 少于 3 条 | 该论文命中的块少于 3，或命中的块被判为噪声（页眉/参考文献等）后不足 |

### 3.5 使用中会遇到的问题

**Q1 检索结果顺序没变化、也没有 `rerank_score`？**
多半是精排降级（见 [#3.4](#34-响应里的空值符号)）。候选数 = `top_k × RERANK_CANDIDATES`，多语言档每候选约 0.06–0.3 秒，`top_k=10` 就可能是几十秒；把 `RERANK_TIMEOUT` 调到 `60` 再看日志里有没有 `rerank request failed`。

**Q2 检索报 503？**
检查外部服务地址、凭证和请求限制，必要时降低并发或减小每批条数。

**Q3 导入一直停在 `QUEUED`？**
`INGEST_CONCURRENCY` 是同时跑的流水线数（默认 2），排队是正常行为；用 `GET /api/jobs/queue` 看队列深度。
若前面有大压缩包在跑，等它结束即可。

**Q4 上传报 429 / 413 / 415 / 422？**
分别对应：准入限流（按 `Retry-After` 退避）、单请求总字节超限、文件类型不支持（非 PDF，或压缩包不是 zip）、参数校验失败（单文件超限/文件数超限/非法过滤器）。对照 [#3.1](#31-http-状态码) 与 `.env` 里的 `INGEST_*` 上限。

**Q5 刚导入的论文搜不到？**
① 先确认作业已完成（`stage=COMPLETED`）；② `GET /api/consistency` 对账，看是「有行无文档」还是索引没建；
③ 确认索引别名指向正确（`uv run python scripts/create_index.py` 会回显当前索引与别名）。

**Q6 改了元数据（PATCH / 导入 / 合并），按新值过滤却查不到？**
过滤读的是索引里的**快照**，数据库提交后由后台自动同步，短暂延迟属正常。查看论文元数据响应中的 `index_sync` 状态；失败会保留任务重试，必要时用 `uv run python scripts/refresh_index_metadata.py` 手动补偿。只有重新解析、切块或重算向量才用 `reindex`（较慢）。

**Q7 `facets` 里没有某个 venue，但它确实存在？**
取值的 top-N 上限是 50 —— **上限之外是「没列」不是「没有」**。收窄过滤条件后再看。

**Q8 服务是好的，但每个请求都像卡了几秒？**
地址写成了 `localhost`。Windows 上 `localhost` 优先解析到 IPv6 回环，而 WSL2 的镜像网络不转发 IPv6 回环，每次连接先撞约 8 秒超时才退回 IPv4。**所有地址一律写 `127.0.0.1`**。

**Q9 Windows 上 `curl` 容器端口不通（连接超时）？**
WSL2 里的依赖端口要在 WSL 的防火墙里放行：`wsl -e -u root bash -lc "ufw allow 9200/tcp"`（9000/5432 同理）。
放行后 `uv run python scripts/healthcheck.py` 应全绿。

**Q10 解析一篇论文很慢（几十秒到几分钟）？**
先看是不是开着公式转 LaTeX（`DOCLING_FORMULA_ENRICHMENT=true` 会数倍增加耗时）；
再确认 `DOCLING_URL` 是否指向一个真实运行的 docling 服务 —— 指向了不存在的主机会等待超时后才降级，把地址留空则**立即**降级为 pymupdf。

**Q11 中文检索效果不好？**
中文最大的瓶颈在检索前的查询改写。开启 `QUERY_REWRITE_ENABLED=true`（需配好 `QUERY_REWRITE_URL` / `MODEL` / `API_KEY`）
可以让中文查询先改写成英文检索式，实测中文定标集 Hit Rate@1 从 0.30 提到 0.90。
另外确认索引用的是 CJK 分词（`paper_chunks_v3` 及之后的索引）。

**Q12 应用启动直接报错退出？**
看日志首行。最常见是 `QUERY_REWRITE_ENABLED=true` 但 `QUERY_REWRITE_URL` / `MODEL` / `API_KEY` 有缺（这是刻意的
「不许静默失效」）；其次是 `PARSER_BACKEND` / `SEARCH_BACKEND` 填了非法值（只接受 `docling|pymupdf` 与 `native|python`）。

**Q13 想换精排模型或向量模型？**
精排：在 `RERANK_PROVIDERS` 新增条目，修改 `RERANK_PROVIDER` 并启用 `RERANK_ENABLED` 后重启应用。单服务配置也可继续使用。
向量：换模型必须**新建索引**并切换别名（向量维度/空间不可原地替换），然后重算向量（`reindex`）。

**Q14 机器内存吃紧 / 容器被 OOM-kill？**
降低导入并发，调整 `EMBEDDING_TEXTS_PER_REQUEST` 控制单次请求条数。

**Q15 客户端连 MCP 报 421 / "Invalid Host header"？**
客户端的 `Host` 不在 `MCP_ALLOWED_HOSTS` 里。把**该客户端实际访问用的 IP/主机名**加进去 ——
每个地址都要写 `host` 与 `host:*` 两种（客户端发的是 `Host: host:port`，只写主机名会漏），改完**重启应用**。
启动日志会打印生效白名单，是排查 421 的第一手材料。注意这是**裸文本** 421，不是 JSON。

**Q16 MCP 调工具报 `FORBIDDEN` / 连不上？**
2026-10-12 起 `/mcp` **不再返回 401/403**：传输层对谁都应答，能不能用由工具层决定，失败以
`FORBIDDEN` 出现在 JSON-RPC 信封里（HTTP 仍是 200）。**先看失败文本**：`insufficient role` = 档位问题
（写工具没带 key，或 key 档位不够——四个写工具都要求 `write`）；`reads are gated` = 读门关着
（`AUTH_READ_ACCESS=key` 时读工具也要 key）。排查顺序：① `tools/list` 里有没有这个工具（没有 = 被 `MCP_WRITE_ENABLED`/`MCP_ALLOW_*` 关了，不是鉴权问题）；② key 是不是 `write` 档（MCP 没有 `admin` 专属工具）；③ 读工具报错就查 `AUTH_READ_ACCESS`
（`scripts/manage_keys.py list`）；③ key 写错会只打 WARNING 后按匿名处理，日志关键字 `unknown bearer token`。
**不支持 `?key=` 查询参数**。想区分是谁在调，就给每个 agent **各发一把 key**（`manage_keys.py create`）：
审计按 key 的**值**认身份，两把相同的 key 在审计里会同名。

**Q17 agent 的工具列表里没有写工具？**
设计如此：`MCP_WRITE_ENABLED` 或对应的 `MCP_ALLOW_*` 关掉时，写工具**根本不注册**（不在 `tools/list`，按名字猜也调不到）。要开就开总闸 + 分开关并重启，然后用 `tools/list` 确认，别只看文档。

**Q18 怎么确认 MCP 是好的？会不会把我库里的论文弄坏？**
一条命令：`uv run python scripts/acceptance_mcp.py [--with-writes]`（脚本见 [#1.6](#16-常用运维命令)）。
它自带清理：导入一份**每次运行内容都不同**的合成 PDF，跑完按快照 diff 删掉**自己新建的那篇**，并断言既有论文一篇没少；探针必须落在 `INGEST_LOCAL_ROOTS` 内。
带写模式因产品删除是软删，会留一条 `deleted` 状态的探针记录。需要时用 `scripts/cleanup.py --paper-id UUID` 预览，再用 `--apply-preview JOB_ID` 永久删除该探针。旧 `purge_deleted.py --hard` 不再允许无预览删除全部软删论文。

**Q19 启动时报 embedding 维度不一致（`RuntimeError ... EMBEDDING_DIMENSION`）？**
应用启动时会做三方对账：外部模型的**实测输出维度** ↔ `.env` 的 `EMBEDDING_DIMENSION` ↔ 活索引
`knn_vector` 的 dimension。报错说明三处至少有一处与另两处不符，改完重启即可：
换过模型就同步 `EMBEDDING_DIMENSION`；索引是旧维度就指向新索引并整库重嵌。
**换 embedding 模型 = 整库重嵌（同维度也一样）**，完整步骤见 `docs/architecture/04-embedding.md` [#9](docs/architecture/04-embedding.md#9-换-embedding-模型-runbook)。
`GET /v1/models/{id}` 返回已加载模型的 `dimension`，冷模型返回 `dimension_configured`。

**Q20 怎么确认库里没有「换模型换一半」的残留？**
`GET /api/consistency`（或 `scripts/check_consistency.py`）看 `embedding_models.{chunks,documents}`：
应只有一个模型名加若干 `unknown`（`unknown` = 记录该列之前入库的旧数据，不是错误）。
若出现两个模型名，说明上次换模型只重嵌了一部分；单篇论文两侧模型不一致会直接报
`embedding_model_mismatch` 问题。修复方式：对名单里的论文跑 `reindex` 重嵌。

**Q21 `docker exec ... psql` 里看到的时间比本地早 8 小时 / 日志时间对不上？**
看的是**不同层的时区**，不是数据写错了。全栈口径见 [#1.3.6](#136-分块)：容器与进程都统一
`TZ=Asia/Shanghai`（缺省即此值），Postgres 另设 `PGTZ`。两条相关的语义值得先记住：

- `timestamptz` 存的是**绝对时刻**，`psql` 输出成什么样只取决于会话时区；跨层对时间时显式写
  `select decided_at at time zone 'Asia/Shanghai'`，别拿两层的裸字符串直接比。
- 两个时间戳别混：`decided_at` 是**声明写入账本**的时刻，`decision_at` 才是**人类裁决**的时刻
  （0.5.1 起；`NULL` = 没裁决过）。账本（`GET /api/papers/{id}/metadata` 的 `provenance`）两个都返回，所以"谁在什么时候裁决的"直接读接口即可。记录该列之前入库的裁决行不含 `decision_at`，要补历史值就用 `uv run python scripts/backfill_decision_times.py`。

**Q22 所有密钥都忘了 / 进不去怎么办？**
不会锁死。首选在仓库根 `.env` 里写一个新的 `PAPER_API_KEY`（**不需要知道旧值**）并重启 —— 启动时它会被
upsert 成 `source=env` 的 admin 行；也可以直接用 `uv run python scripts/manage_keys.py create --prefix rescue
--role admin` 从库里新建一把（需要能连 Postgres）。应急手段是临时 `AUTH_ENABLED=false` 重启（读写全放行，
用完必须改回）。两件要记住的事：**已发出的密钥值找不回来**（库里只有 sha256，非对称不可逆），要换就重发
（同 prefix 再 `create`）；**换完钥匙客户端不会自动更新** —— WebUI 连接设置中的密钥（本机 Vite 代理使用 `frontend/.env.local` 的 `PAPERBOX_API_KEY`）、Hermes 的
`mcp_servers.paperbox.headers.Authorization` 都要各自换，否则一直 403。完整流程见
[#1.3.7.1](#1371-密钥分发auth_enabledtrue-时)。

**Q23 `/health` 报 `degraded: true`，或者第三方 embedding 的 key 失效了会怎么表现？**
每一项依赖都有自己的判据，`dependencies` 里能看到状态、延迟、检查时刻与原因。embedding 在
`EMBEDDING_HEALTH_MODE=openai_compatible` 下会真发一次 `POST /embeddings`（探针文本固定一条），key 错或过期
→ 401 → 该项 `error`，但向量和精排均为可选依赖，单独异常不会令 `degraded` 变成 `true`（看 `/health` 或 `scripts/healthcheck.py`；本项目**故意不给 api 容器
设定时 healthcheck**，见下）。
判据不是"有应答就算好"：**401 / 404 / 429 / 3xx 都是 `error`**（旧实现只按「<500 即活」判，会把它们当成
健康）。**要看实时结果用 `uv run python scripts/healthcheck.py`** —— 它总是一次真探（绕开缓存），逐项打印状态、
延迟与失败原因，并给出退出码。
**探测频率：只按需，没有定时器** —— 启动时探一次（`HEALTH_PROBE_ON_STARTUP`，结论进日志）、之后调 `/health` 时才探。
服务端**不会**周期性地自己去探：本地部署无所谓，接了第三方 API 就是逐次计费，所以宁可让健康状态"在你问的时候
够新"，也不要"没人问也在花钱"。**代价是新鲜度**：每个依赖的结论都按 `HEALTH_PROBE_CACHE_TTL`（默认 **300s / 5 分钟**）
复用，所以依赖在某时刻挂掉，`/health` 最多 5 分钟后才会改口（响应里带 `cached: true` 与原始 `checked_at`，一眼能看出
这个结论有多旧）；要更实时就调小 TTL，或按依赖单独设（`HEALTH_CACHE_TTL_OVERRIDES`）。这样批量上传期间反复调
`/health` 不会每次都重探整个依赖栈。
`EMBEDDING_HEALTH_MODE` 只影响探针。未启用的可选服务返回 `disabled`，
不影响 `degraded`。
