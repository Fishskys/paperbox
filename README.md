# paperbox

## 1. 项目简介

paperbox 是一个论文知识服务：把 PDF 变成可编程调用的检索与元数据能力，提供 REST API、可选 MCP 和独立启停的 WebUI。亮点：① 五种导入入口（URL/单文件/批量/目录/zip），自动解析、切块、向量化、建索引；② 混合检索：关键词与向量双路融合、交叉编码器精排，按论文聚合并附证据块；③ 元数据三层模型 + 标识符去重，可合并、修正与回滚；④ 可运维：导入进度、失败归因、三端对账与快照备份。

### WebUI 预览

**智能检索（浅色）**：按论文浏览检索结果，查看相关性得分和命中片段。

![Paperbox 智能检索：时间数字转换器相关论文和命中证据](docs/images/webui-search.png)

**原文阅读（深色）**：从命中证据跳转到 PDF 对应页，阅读图文并复制引用。

![Paperbox 阅读器：示例论文的原文、时序图和引用工具栏](docs/images/webui-reader.png)

> [!CAUTION]
> $\color{red}{\text{Paperbox 0.11.0 起弃用 MinIO，0.10.0 及更早版本升级前请确认存储位置。}}$
>
> [MinIO 上游仓库](https://github.com/minio/minio)已于 2026 年 4 月 25 日归档并转为只读。为降低长期维护风险，减少单机部署需要管理的服务，Paperbox 新安装默认使用本地文件系统，旧部署仍可暂时使用 MinIO。
>
> **迁移适用范围**：使用 MinIO 的 `0.10.0` 及更早版本论文库，升级到 `0.11.0` 并准备切换本地存储时，请按[文件存储迁移](UPGRADING.md#文件存储迁移)复制、停写并校验，再切换后端。更早版本还须依次完成[升级指引](UPGRADING.md)中的版本迁移。**升级不会自动复制文件，校验前不要删除原桶或直接复用 MinIO 数据目录。** 新建论文库无需迁移。

## 2. 单机安装（新建独立论文库）

### 安装内容

`./paperbox init` 创建配置和实例凭证。首次执行 `./paperbox start` 时，系统拉取或从离线包加载镜像，初始化数据库和检索索引，默认启动以下四个容器：

| 服务 | 用途 | 默认访问方式 |
|---|---|---|
| Paperbox WebUI（Nginx） | 网页工作台和 API 反向代理 | `127.0.0.1:8089` |
| Paperbox API | 导入、PDF 解析、检索和后台任务 | `127.0.0.1:8077` |
| PostgreSQL 15.2 | 论文元数据、任务和业务记录 | 仅容器内网 |
| OpenSearch 3.6.0 | 全文与向量索引 | 仅容器内网 |

初始化时可选装 `local-onnx`，需 Git 和网络。首次启动构建推理容器、创建模型缓存卷，从服务清单选取向量与精排模型，实测维度及精排结果后自动配置尚未接入的提供商。默认不安装推理服务、MinIO 或 Docling 服务。Bash 和容器引擎需自行安装。

### 安装步骤

从 [GitHub Releases](https://github.com/Fishskys/paperbox/releases) 选择对应版本的 `paperbox-版本-linux-架构-online.tar.gz` 或 `-offline.tar.gz` 和 `SHA256SUMS`。`x86_64` 对应 `amd64`，`aarch64` 对应 `arm64`；以该版本实际提供的附件为准。放到空目录运行 `sha256sum --ignore-missing -c SHA256SUMS`，确认所选文件显示 `OK` 后解压并进入 `online/` 或 `offline/`。

准备 Linux、Bash、Docker Compose v2 或 Podman + podman-compose。建议 16 GB 内存。离线安装使用含 `deploy/images.tar` 的同架构安装包。在线包依赖已发布的 GHCR 镜像；源码部署可先运行 `bash scripts/build_images.sh`。详见[用户手册](UserManual.md#单机安装包)。

```bash
./paperbox init
./paperbox start          # 等同于 start local，仅本机
```

访问 <http://127.0.0.1:8089>，API 在 `127.0.0.1:8077`。已有服务占用端口时，先改 `deploy/.env`。默认仅本机访问；需要局域网访问时执行 `./paperbox start lan`，鉴权设置不变。

在线新装选择 `local-onnx` 时，首次启动自动配置向量和精排模型。也可留空启动，之后到「系统管理 → 系统配置 → 模型提供商」接入服务并检测维度。导入 PDF 并完成向量索引需要可用的向量服务。详见[用户手册](UserManual.md)。已有论文库按[升级指引](UPGRADING.md)维护。

局域网访问使用 `./paperbox start lan`，API 和 WebUI 绑定 `0.0.0.0`。**不会修改鉴权**，关闭鉴权时任何可访问者都有管理员权限，请先限制访问来源。`./paperbox start local` 可恢复仅本机访问。

`./paperbox doctor` 检查运行状态，`./paperbox logs api` 查看日志，`./paperbox stop` 停止服务并保留数据卷。API 默认同时写入 `logs/app/paperbox.log`，容器使用独立 `logs` 卷。保留期和轮转限制见[单机维护](UserManual.md#单机维护)。不要删除 `deploy/.state`，其中包含卷归属和访问凭证。

### PDF 原件和解析产物存在哪里？

文件保存在运行 API 的机器上，源码部署默认使用 **API 运行账户** 的用户数据目录。下表列出存储根目录，原件和解析产物存入根目录下以 `MINIO_BUCKET` 命名的子目录（默认 `paperbox`）。

| 部署方式 | 默认位置 |
|---|---|
| Linux，直接运行源码 | `~/.local/share/paperbox/storage/` |
| Windows，直接运行源码 | `%LOCALAPPDATA%\paperbox\storage\`（未设置 `LOCALAPPDATA` 时使用 `%USERPROFILE%\AppData\Local\paperbox\storage\`） |
| Linux，Docker 或 Podman 单机包 | `files` 卷，对应 API 容器内的 `/srv/data/storage/`。用 `docker volume ls` 找到本实例的 `<项目名>_files`，再用 `docker volume inspect <卷名>` 查看 `Mountpoint`。Podman 将命令中的 `docker` 换成 `podman`。 |
| Windows，WSL 2 中使用 Docker Desktop 运行 Linux 单机包 | 在 Docker Desktop 的 **Volumes** 中打开 `<项目名>_files`。卷位于 Docker 管理的 Linux 环境内，不在 Windows 安装目录中。 |

源码运行时可用 `STORAGE_LOCAL_PATH` 指定桶目录的父目录。单机包还会创建 `database`、`search` 和 `settings` 卷，分别保存数据库、索引和运行配置。**`./paperbox backup` 不含原件和解析产物，请另行备份整个存储目录或 `files` 卷。**

管理员可在 **系统管理 → 备份与恢复** 创建或定时保存[业务备份](UserManual.md#业务备份与恢复)，包含解析产物及全文和向量索引，不含 PDF 原件。误删论文可在 **系统清理 → 回收站** 恢复，默认保留 30 天。

## 3. 源码开发

可选 WebUI 位于 `frontend/`，使用 React + TypeScript + Vite，独立于 Python API 运行：

```bash
cd frontend
npm ci
npm run dev
```

浏览器访问 `http://localhost:5173`，默认代理至 `http://127.0.0.1:8077`。
Node.js 版本、页面范围与验证方式见 [WebUI](docs/architecture/13-webui.md)。只运行 API 无需 Node.js。

历史记录与缓存的保留策略、软删论文永久删除和历史索引归属管理见 [系统清理](docs/architecture/14-system-cleanup.md)。新增历史自动清理默认关闭。
生产部署使用独立 Nginx 容器：在仓库根执行 `docker compose --profile webui up -d --build --force-recreate webui`，访问 `http://localhost:8089`。
API 在宿主机运行时设置 `WEBUI_API_UPSTREAM=http://host.docker.internal:8077`；容器部署通过页面连接设置提供 API Key，不继承 Vite 的本机代理凭证。

### 源码启动

Paperbox 不预设模型或向量维度。根 `.env` 中的 `EMBEDDING_PROVIDERS` 和 `RERANK_PROVIDERS` 可分别添加多个提供商，通过 `EMBEDDING_PROVIDER`、`RERANK_PROVIDER` 按名称选用。列表默认空，精排单独启用。见[配置示例与换模](docs/architecture/04-embedding.md#提供商列表)。

**时区**：全栈统一 `Asia/Shanghai`（2026-10-10 起）。应用在导入期执行
`os.environ.setdefault("TZ", "Asia/Shanghai")` + `time.tzset()`；`infra/docker-compose.yml`
的各服务各带 `TZ`（Postgres 另带 `PGTZ`），`cp infra/.env.example infra/.env` 时即可见。
`timestamptz` 里存的是**绝对时刻**，改 `TZ` 只改渲染口径、不动数据；接口一律返回带偏移的
ISO 串（UTC），浏览器自己转本地。要换成别的时区，改 `.env`/`infra/.env` 的 `TZ` 后
重启应用与容器（`docker compose up -d`）。

依赖 [Docker](https://docs.docker.com/engine/install/) 与 [uv](https://docs.astral.sh/uv/)。

```bash
# 1) 依赖服务：PostgreSQL / OpenSearch
git clone https://github.com/Fishskys/paperbox.git && cd paperbox
cp infra/.env.example infra/.env
cd infra && docker compose up -d && cd ..

# 2) Python 环境（按 uv.lock 建 .venv 并装依赖）
uv sync

# 3) 应用配置
cp .env.example .env

# 4) 建表结构与检索索引（幂等，可重复执行）
uv run alembic upgrade head
uv run python scripts/create_index.py

# 5) 启动 API（AUTH_ENABLED=false 时读写均免鉴权，只在可信环境使用）
uv run uvicorn app.main:app --host 127.0.0.1 --port 8077
```

另开一个终端自检：`uv run python scripts/healthcheck.py`（五个依赖 + 应用 + 检索管道逐项检查，依赖就绪看 `degraded`），交互式接口文档在 <http://127.0.0.1:8077/docs>。

### 单元测试

测试只守 API/MCP/CLI 的可观察行为及数据完整性，选择标准见[测试行为边界](docs/architecture/testing-policy.md)。
运行完整单元测试使用 `uv run pytest`；测试不连接真实依赖服务。

> **已有部署升级**：从旧版本升到当前版本请读 [升级指引](UPGRADING.md)——按顺序覆盖 schema 迁移、破坏性配置变更（如 API key 标识改 `prefix`）与检索索引换代。

> 只解析 PDF 时无需额外服务：默认解析后端 docling 是可选的独立服务，未配置地址时会自动降级为内置的 pymupdf 解析，> 并把降级原因记进账本。Windows 开发机上依赖服务跑在 WSL2 里，把第 1 步换成
> `wsl -e bash -lc "cd /mnt/<盘>/.../paperbox/infra && docker compose up -d"` 即可。

### 可选：让 Agent 通过 MCP 接入

REST 之外，同一个进程还对外提供 MCP 端点 `/mcp`（Streamable HTTP）：10 个工具（检索、读块与上下文、元数据、取原件、导入、删除、重建索引）与 REST **共用同一套业务实现、密钥与审计**，所以数字和权限
口径一致。默认关闭，启用三步（需要改三项配置）：

```bash
# 1) 发一把密钥（角色 read < write < admin；库内只存 sha256，明文只在创建时打印一次）
uv run python scripts/manage_keys.py create --prefix hermes --role admin

# 2) 打开开关；Host 白名单必填，写客户端实际访问用的主机名（含端口通配）
#    .env:  MCP_ENABLED=true
#           AUTH_ENABLED=true
#           MCP_ALLOWED_HOSTS=127.0.0.1,127.0.0.1:*,localhost,localhost:*

# 3) 重启应用后自检（只读面 37 项断言，EXIT=0 即通过）
PAPER_API_KEY=<第 1 步打印的密钥> uv run python scripts/acceptance_mcp.py
```

客户端侧把 URL 指向 `http://<主机>:8077/mcp`、密钥放进 `Authorization: Bearer` 头即可，例如 Codex：

```toml
# ~/.codex/config.toml
[mcp_servers.paperbox]
url = "http://127.0.0.1:8077/mcp"
bearer_token_env_var = "PAPERBOX_MCP_TOKEN"
```

写工具（导入 / 删除 / 重建索引 / 改元数据）默认**不注册**（`tools/list` 里看不到），要显式打开
`MCP_WRITE_ENABLED` 与对应的 `MCP_ALLOW_*`；删除与重建即使开了也默认先跑 `dry_run`。工具契约、错误码、四个客户端的接入片段与排障见 [MCP 契约](docs/architecture/11-mcp-agent-interface.md)。

> 只开 `MCP_ENABLED` 而不开 `AUTH_ENABLED` 时，MCP 面等同匿名 admin（与 REST 同一套开关），> 适合本机自用；只要监听地址不止本机，就应当把 `AUTH_ENABLED` 一起打开并按上面发密钥。

具体部署（服务器形态、数据目录、备份迁移）与全部配置项、接口参数、使用示例，参考[用户手册](UserManual.md)。

## 4. 项目架构

```
调用方（Hermes / codex / 其他程序）
      │  HTTP + Bearer                                        （REST：/api/**）
      │  MCP Streamable HTTP + Bearer                          （agent：/mcp，默认关闭）
      ▼
  paperbox API（FastAPI，同一进程）
      │
      ├─ 导入流水线：上传 → 解析 → 切块 → 向量化 → 索引
      ├─ 检索：双路召回 → 融合 → 折叠 → 精排 → 证据聚合
      └─ MCP 端点：10 个工具（读 6 + 写 4）直调同一套 service 层
      ▼
PostgreSQL（元数据）  文件系统（PDF 原件与解析产物，可选旧 MinIO）  OpenSearch（全文 + 向量）  外部向量与精排接口
```

MCP 端点与 REST **同进程、共用配置/鉴权/日志**：检索与读正文走的是同一份实现，所以同一查询在两条路径上的 `total` 与排序逐位相同。契约见
[docs/architecture/11-mcp-agent-interface.md](docs/architecture/11-mcp-agent-interface.md)。

| 环节 | 做什么 | 用什么实现 |
|---|---|---|
| 采集与上传 | 五种入口接收 PDF、算指纹判重、落 staging | FastAPI 路由 + 进程内优先级队列（`app/workers/queue.py`），单 worker 跑流水线 |
| 解析 | PDF → 结构化 markdown（页码 / 章节 / 表格） | 远端 **docling-serve**（主）与内置 **pymupdf**（降级）双后端，产物缓存到文件存储 可重放 |
| 图片 | figure 图号、图注、预览与原生区域 PDF | **PDFFigures2 + PyMuPDF**，后台显式提取，自动结果需要复核；[部署与接口](docs/architecture/12-paper-figures.md) |
| 切块 | 切成约 400 token 的块，带页码与章节标题 | 定长与「语义低谷」两种策略（`app/parsing/chunking.py`） |
| 向量化 | 文本编码 | 外部 `POST /v1/embeddings`，维度与索引一致 |
| 精排 | 查询与候选重排 | 可选的外部 `POST /v1/rerank` |
| 索引 | 块级文档进检索库（全文 + 向量） | OpenSearch，CJK bigram 分词 + kNN；别名切换做迁移 |
| 检索 | 双路召回 → 融合 → 按论文折叠 → 精排 → 聚合证据 | **引擎侧 RRF(k=60) + collapse**（默认，`app/search/native.py`）；可切回应用侧双路融合 + 聚合（`app/search/hybrid.py`） |
| 元数据 | 论文 / 来源记录 / 字段级账本三层模型，标识符去重 | PostgreSQL + SQLAlchemy + Alembic 迁移 |
| 给 agent 的接口 | 把检索 / 读正文 / 导入维护暴露为 **10 个 MCP 工具**（读 6 + 写 4），带页码与章节引用、统一信封、结构化审计 | `app/mcp/`（传输 / 鉴权 / 审计 + 工具定义），工具直调 service 层；默认关闭，写工具再单独受开关约束 |
| 服务与运维 | REST API、检索日志、一致性对账、健康检查、快照 | FastAPI + `scripts/` 下的运维脚本 |

## 5. 目录结构

```
paperbox/
├─ app/           应用代码：api（路由）· services（业务）· search（检索）· parsing（解析与切块）
│                · workers（进程内队列与流水线）· db（模型）· schemas（契约）· core（配置与日志）
│                · mcp（MCP 端点与工具）· eval（指标）
├─ infra/         依赖服务的 docker compose（PostgreSQL / OpenSearch）+ docling 镜像
├─ migrations/    Alembic 数据库迁移
├─ scripts/       运维与验收脚本（建索引 / 批量导入 / 评测 / 对账 / 快照 / 健康检查 / 真机验收）
├─ tests/         单元测试（不连真机依赖）
├─ docs/          设计文档：architecture · progress · examine · old
├─ evals/         人工定标评测集与评测报告
├─ logs/          运行日志：app · eval · codex
├─ pyproject.toml uv 依赖与工具配置（另有 uv.lock / .python-version）
├─ Dockerfile     应用镜像；docker-compose.yml 只用它编排应用本身
└─ .env.example   应用配置模板（依赖服务的模板是 infra/.env.example，两份都要复制）
```

## 6. 能力一览

> **给 agent 用**：paperbox 也能作为 **MCP 服务**被 codex / Claude Code / Hermes 等直接调用
> （检索 + 读正文 + 导入/维护，默认关闭，需配 `MCP_ENABLED` 与白名单）。接入片段与排障见
> `UserManual.md` [#1.7](UserManual.md#17-mcp-接入让-agent-直接查读论文) 与 `docs/architecture/11-mcp-agent-interface.md` [#10](docs/architecture/11-mcp-agent-interface.md#10-客户端接入)。

所有接口都在 `/api/**` 下。鉴权是**四档模型**：`public`（无凭据）+ 三档密钥 `read < write < admin`。**读接口默认免鉴权**：检索、论文/作业/元数据查询、一致性对账、检索日志与原文下载都不需要凭证（缺 key 或 key 写错都照答 200）；把 `AUTH_READ_ACCESS` 改成 `key` 就变成**读也要 key**（缺凭证 401、凭证不匹配 403），`read` 档密钥因此重新有意义。`AUTH_ENABLED=true` 时**写接口**（导入/重试/单篇重建/元数据改动/**删除**）要 `Authorization: Bearer <key>` 且档位不低于 `write`，**只有批量/整库重建**需要 `admin`（`scripts/manage_keys.py` 分发），日志记密钥前缀。`/mcp` 同理：读工具跟读门走，写工具要 key + `write` 档。详见 `UserManual.md` [#1.3.7.1](UserManual.md#1371-密钥分发auth_enabledtrue-时) 与 [#2.1.1](UserManual.md#211-端点--最低密钥档位auth_enabledtrue-时)。

| 分组 | 方法 | 端点 | 说明 |
|---|---|---|---|
| 服务 | GET | `/` | 服务名与版本 |
| 服务 | GET | `/health` | 应用存活 + 五个依赖（PG / OpenSearch / embedding / rerank / docling）的状态：`degraded` 表示是否有**必需**依赖不 ok，`dependencies` 带每项详情；每项结论按 `HEALTH_PROBE_CACHE_TTL` 复用（默认 5 分钟），**探测只按需**（启动一次 + 调本端点），没有定时器 |
| 服务 | GET | `/api/consistency` | 三端（数据库 / 对象存储 / 检索库）只读对账 |
| 导入 | POST | `/api/papers/ingest` | 按 URL 导入 |
| 导入 | POST | `/api/papers/ingest/file` | 上传单个 PDF |
| 导入 | POST | `/api/papers/ingest/files` | 一次上传多个 PDF |
| 导入 | POST | `/api/papers/ingest/dir` | 导入服务器本机目录（零传输） |
| 导入 | POST | `/api/papers/ingest/compressed` | 导入 zip 压缩包 |
| 论文 | GET | `/api/papers` | 论文列表（支持过滤与分页） |
| 论文 | GET | `/api/papers/{paper_id}` | 论文详情 |
| 论文 | DELETE | `/api/papers/{paper_id}` | 删除论文（软删） |
| 论文 | GET | `/api/papers/{paper_id}/chunks` | 该论文的切块 |
| 论文 | GET | `/api/papers/{paper_id}/file` | 下载 PDF 原件，文件名依次采用 DOI（`/` 换为 `_`）、标题、原文件名 |
| 图片 | GET | `/api/papers/{paper_id}/figures`、`/figures/{figure_id}` | 图片列表、图注、页码与预览地址 |
| 图片 | GET | `/api/papers/{paper_id}/figures/{figure_id}/file` | 原生区域 PDF、PNG 或缩略图 |
| 图片 | GET | `/api/papers/{paper_id}/figures/download` | 整篇图片 ZIP，附图注与清单；从未提取时需 write，自动排队返回 202，完成后重试下载 |
| 图片 | POST | `/api/papers/{paper_id}/figures/extract` | 后台提取，force 重提取 |
| 图片 | DELETE | `/api/papers/{paper_id}/figures`、`/figures/{figure_id}` | 整批或单图删除 |
| 论文 | GET | `/api/papers/{paper_id}/degradations` | 该论文的解析降级记录 |
| 论文 | POST | `/api/papers/reindex` | **批量/整库重建**（自动检测换模型、换解析器、未决降级、缺 chunk；默认只报告） |
| 论文 | POST | `/api/papers/{paper_id}/reindex` | 重建该论文的切块与向量 |
| 检索 | POST | `/api/search` | 检索（关键词 / 语义 / 混合，可精排、可出过滤面） |
| 检索 | GET | `/api/search-logs` | 历史检索日志（复盘用） |
| 作业 | GET | `/api/jobs` | 导入作业列表 |
| 作业 | GET | `/api/jobs/queue` | 队列状态（在跑 / 排队 / 并发上限） |
| 作业 | GET | `/api/jobs/{job_id}` | 单个作业的进度与失败归因 |
| 作业 | POST | `/api/jobs/{job_id}/retry` | 重试失败的作业 |
| 元数据 | GET | `/api/papers/{paper_id}/metadata` | 论文元数据与字段来源账本 |
| 元数据 | PATCH | `/api/papers/{paper_id}/metadata` | 手动修正元数据 |
| 元数据 | POST | `/api/papers/{paper_id}/metadata/rollback` | 裁决「采纳被拒值」：回滚到某个历史主张 |
| 元数据 | POST | `/api/papers/{paper_id}/metadata/conflicts/dismiss` | 裁决「保留现值」：值不动，只关掉这条分歧 |
| 元数据 | GET | `/api/metadata/review` | 待复核清单（冲突 / 歧义） |
| 元数据 | POST | `/api/metadata/import` | 导入外部元数据（IEEE raw / CSL / 通用结构，支持 JSON 和 JSONL） |
| 鉴权 | GET | `/api/auth/context` | 当前有效身份、角色与权限能力；无效凭证明确拒绝，不返回密钥 |
| 元数据 | POST | `/api/metadata/apply` | 提交复核决定 |
| 元数据 | POST | `/api/metadata/sources/{source_id}/attach` | 把来源记录挂到指定论文 |
| **agent** | **POST** | **`/mcp`** | **MCP Streamable HTTP 端点**（10 个工具；默认关闭，需 `MCP_ENABLED` + Host 白名单；**不在 `/docs` 里**，见架构文档 11） |

## 7. 声明

本项目基于 [MIT License](LICENSE) 开源，版权归 Fishskys 所有；当前版本 **0.12.0**，变更历史见 [CHANGELOG.md](CHANGELOG.md)。

使用中遇到问题或有想法，欢迎提 [Issue](https://github.com/Fishskys/paperbox/issues) 与 Pull Request；
如果它对你的工作有帮助，欢迎点一个 ⭐ [Star](https://github.com/Fishskys/paperbox)。
