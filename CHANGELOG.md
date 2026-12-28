# Changelog

本文件记录 paperbox 论文知识服务的所有重要变更。
格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/)，
版本号遵循 [语义化版本 SemVer](https://semver.org/lang/zh-CN/)。

## [0.12.0]

从 0.11.0 升级无需迁移数据库、搬迁 PDF 或重建索引。独立安装请保留原配置和 `deploy/.state`，使用新版脚本先执行 `./paperbox upgrade --dry-run`。升级时自动保存配置，不会自动创建业务备份。

### Added

- **备份与恢复**：管理员可在独立侧栏页创建、导入、导出、删除和恢复业务备份，查看进度与耗时。可按日执行并设置保留份数。备份包含业务数据、运行配置、解析产物及活动索引和向量，不含 PDF 原件；仅支持本地文件存储和同实例同版本恢复。
- **论文回收站**：新删除的论文排在最前，默认保留 30 天，期间可恢复或提前永久删除。保留天数可配置，到期自动清理。
- **启动模式**：`./paperbox start` 默认仅本机访问，`./paperbox start lan` 对局域网开放，不改变鉴权设置。
- **模型接入**：新安装选择 `local-onnx` 后自动发现模型、实测嵌入维度并配置向量与精排提供商。未选择时仍可留空启动。

### Changed

- **日志与文件**：API 默认同时输出到终端和文件，支持按日和大小轮转、设置保留天数。容器分别持久化 API 日志和论文文件。
- **升级与回滚**：切换前核对数据库和应用镜像的迁移版本，无法确认兼容时停止。支持按架构下载更新包，下载后需手动应用。
- **发布与安装**：提供 Linux amd64 和 arm64 在线、离线安装包、镜像摘要与 SHA-256 校验清单。发布前验证安装、重启和 amd64 升级回滚，回读校验附件后发布，再更新 GHCR 稳定版标签。

## [0.11.0]

### Added

- **独立安装包**：提供 API 和 WebUI 镜像构建、在线拉取、离线镜像归档与校验。标签工作流构建 Linux amd64 安装包并发布对应版本的镜像。
- **安装与诊断**：`./paperbox` 支持初始化、`start`、`stop`、重启、状态、日志、版本和诊断。安装前检查主机环境、端口及应用配置，失败时标明阶段；可用 `config check` 校验、`config apply` 重建应用容器。
- **备份与升级**：支持校验配置和数据库备份、同实例同版本恢复、升级预览、应用镜像回滚和默认保留数据的卸载。永久删除卷须确认项目名。
- **WebUI 系统设置**：按用途分组管理并持久化运行配置。压缩包选项归入导入与队列；模型提供商页统一列出向量与精排服务，支持新增提供商、填写模型和自动检测嵌入维度。
- **本地文件迁移**：提供从 MinIO 复制当前桶、断点续传和停写后校验的工具，保留原对象键和源数据。
- **性能评测**：增加并发检索延迟基准、SSD 快照、全文检索与量化向量检索对照工具。

### Changed

- **存储**：新安装默认将 PDF 原件和解析产物写入本地文件系统。源码部署默认使用 Linux 的 `~/.local/share/paperbox/storage` 或 Windows 的 `%LOCALAPPDATA%\paperbox\storage`，容器使用 `files` 卷。MinIO 仅供已有部署兼容使用。
- **模型接入**：推理服务独立为 `local-onnx`，可在安装时选择拉取并一起编排，也可后续接入外部服务。Paperbox 不预设模型或向量维度；客户端控制每次发送的文本数，服务端负责输入上限、线程与 Token 预算组批。
- **健康检查**：启动检查、`/health`、命令行和数据与日志页移除存储探测及内存采集。向量和精排服务为可选依赖，异常单独显示，不触发整体降级。
- **下载原文**：API 和 WebUI 默认以 DOI 命名 PDF，将 `/` 替换为 `_`。无 DOI 时依次使用论文标题、原文件名和通用文件名，兼容中文并限制文件名长度。
- **检索与推理**：稳定 OpenSearch 原生混合检索召回，合并并发相同检索和重复查询推理，统一缓存查询向量与精排分数，对向量进行无损压缩。
- **常规检索**：复用关键词匹配结果，合并分页与筛选统计，使用有内存预算的只读元数据快照。
- **资源占用**：导入复用已上传原件，减少解析缓存读取和内存驻留；限制单节点 OpenSearch 堆、处理器与内存分配池，按页缓存状态后台预热活动索引。
- **构建与仓库**：API 镜像限制非 root 进程的可写目录，减少虚拟环境层复制并验证源码可读性与导入；统一忽略本机配置、数据、日志和部署产物。

### Fixed

- 修复 PDF 字体映射缺失导致的乱码，按字宽校验并恢复 Identity-H 双字节映射，在解析缓存和切块阶段拦截乱码。
- 修复未配置向量模型时无法初始化论文索引的问题，保留已有索引归属检查。
- 修复端口预检误报本实例服务冲突的问题，同时校验项目与服务标签。

### Upgrade

- 从 `0.10.0` 升级无新增数据库迁移。保留原存储和模型配置时无需重建索引。升级不会自动搬迁文件，`paperbox backup` 不包含 PDF 和解析产物，须独立备份。更换向量模型需重算存量向量。详见[升级指引](UPGRADING.md)。

## [0.10.0] - 2026-12-22

**WebUI 整体改版**：检索、阅读、导入和管理页面采用统一的工作台布局，重新设计导航、控件、结果列表和明暗主题。

### Added

- **最近入库**：智能检索在未输入查询时展示最近入库的最多 8 篇论文，并提供查看全部论文的入口。
- **检索结果排序与跳页**：智能检索支持按发表年份降序排列当前页或恢复后端顺序，不改变召回范围和分页；结果首尾均可跳转页码。
- **命中证据**：智能检索结果直接展示首条命中片段，可展开其余证据；有页码时可定位到原文对应页。
- **论文预览**：无需离开智能检索结果即可查看元数据和摘要，并按当前显示顺序浏览上一篇或下一篇。
- **元数据粘贴导入**：支持直接粘贴 JSON、JSONL 或 NDJSON。文件与粘贴内容分别保留，切换输入方式后需重新预览。
- **混合文件导入**：支持同时选择或拖入 PDF 和 ZIP，按扩展名分流并在上传前核对文件头。每个压缩包保留独立的处理统计、逐文件报告和任务链接。
- **加载重试**：论文预览、阅读器元数据、处理队列和任务详情加载失败时可单独重试。

### Changed

- **导航与布局**：收窄可折叠侧栏，固定品牌图标，设置入口移至左下角。主工作区独立滚动，精简论文库和阅读器工具栏，改善窄屏布局。
- **配色与控件**：统一中性灰底色、无边框控件、分隔线和状态卡片，调整字重与对比度。浅色、深色和跟随系统三种外观覆盖首屏、日期选择器和日志筛选栏。
- **检索与管理页面**：智能检索和常规检索统一结果表格与上下分页，检索按钮内嵌输入框；重排导入与报告工作区，对齐论文库和任务列表的筛选控件。
- **论文引用**：WebUI 中的 BibTeX 和 RIS 由文件下载改为预览和复制，保留普通文本复制；REST API 仍支持下载引用文件。
- **日志查询**：首次查询和重置均采用浏览器本地时间，从七天前零点到今天结束；分页和导出沿用已提交的筛选条件。

### Fixed

- 修复智能检索翻页失败后重试可能使用未提交条件的问题，重试沿用失败页的查询参数和页码。
- 修复切换任务时可能短暂显示上一任务详情的问题。
- 修复保存或清除元数据后错误提示必须重建索引的问题，明确检索结果将自动同步。

### Upgrade

- 新版 WebUI 兼容 `0.9.3` API。从 `0.9.3` 升级无需迁移数据库或重建索引，部署步骤见[升级指引](UPGRADING.md)。

## [0.9.3] - 2026-11-16

### Added

- 新增本地 HTTPS 传输与隔离 PostgreSQL 任务安全验收脚本，覆盖 TLS 主机身份、重定向、DNS 重绑定、并发任务登记、删除持锁、冷启动和 HTTP 闭环；测试数据与临时资源自动清理。

### Changed

- 向量化请求按用途传递 `input_type=query|document`，正文建索引时附带论文标题；模型前缀由推理服务按角色施加，客户端不重复添加。
- 统一元数据存储与同步说明：PostgreSQL 是事实源，OpenSearch 保存展示和过滤快照；普通元数据修改通过事务 outbox 自动同步并重试，手动刷新用于补偿，完整重建用于重新解析、切块或重算向量。

### Fixed

- **URL 导入安全**：传输层连接已校验的 IP，保留原始 Host、HTTPS SNI 和证书校验；逐跳校验重定向，禁用环境 HTTP 代理及跨域 TLS 连接复用，阻止 DNS 重绑定绕过地址限制。
- **同篇任务互斥**：重建、重试、批量维护和文件归并共用论文行锁内的任务登记边界，避免重复内容任务覆盖分块与索引；单篇冲突返回 REST 409 或 MCP `CONFLICT`，批量任务逐篇记录跳过原因。
- **删除与后台任务竞争**：活跃内容任务期间拒绝删除，图片任务取消不提前提交删除事务；流水线在索引发布和失败补偿前重新检查论文，防止已删除论文重新写入索引或被失败处理改回可见状态。
- **清空元数据后的索引残留**：清空字段和关系时同步登记完整快照更新，刷新已加载的关系缓存；索引失败保留任务重试，未提交事务不调用索引，保留正文和向量。
- **精排与原始分混排**：论文聚合优先保留已精排结果，评分预算外候选按第一阶段顺序置后，避免原始 BM25/kNN 分数压过归一化精排分，并保持分页顺序一致。

### Upgrade

- 从 0.9.2 升级无新增数据库迁移，也不要求全库重建。备份后等待在途任务结束，停止 API，执行 `uv sync --locked`、`uv run alembic upgrade head`，再冷启动；API 与 WebUI 镜像标签统一为 `0.9.3`。
- 使用 WebUI 时在 `frontend/` 执行 `npm ci && npm run build` 并更新静态资源，或重建 WebUI 镜像。
- URL 下载不再使用环境 HTTP 代理；私网来源须显式设置 `INGEST_ALLOW_PRIVATE_HOSTS`。自定义推理服务应核对角色和标题字段的处理；更换模型、前缀或维度后需重建对应向量。详见[升级指引](UPGRADING.md)。

## [0.9.2] - 2026-11-06

### Added

- **系统清理**：新增管理员专用页面与后台任务，提供保留策略概览、分类盘点、固定候选预览、执行记录、失败重试及完整报告下载，刷新后可恢复任务范围；执行前检查候选版本，发生变化时跳过并报告。
- **永久删除与索引淘汰**：软删论文可跨页选择并在确认后永久删除，覆盖关联记录、对象存储与已登记索引中的论文文档；旧索引按物理身份登记归属，受活动别名和独立回滚副本保护，不按名称或版本后缀自动删除。
- **保留策略与日志轮转**：新增可选的普通历史保留调度和失效图片对象周期重试；应用文件日志与应用容器日志支持轮转。新增历史自动清理默认关闭，元数据来源、字段历史、人工决定及轻量幂等回执持续保留。
- **数据与日志**：系统管理新增状态、日志两个标签页。状态卡片展示后端与依赖健康及可获取的 RSS/PSS 内存，同一容器的向量与重排服务合为 Embedding，PDF 解析显示为 Docling；无法采集时明确说明原因。
- **日志检索与导出**：支持关键词、级别、模块、请求 ID 和时间筛选，上下同步分页及页码跳转，导出整个有界扫描窗口的筛选结果；多行消息保持完整，敏感值脱敏，扫描截断明确提示。

### Changed

- 一级导航组默认折叠，侧栏收起后仅显示一级图标，点击图标展开对应菜单；二级菜单去掉前置圆点，菜单和侧栏增加过渡动画，并尊重系统减少动态效果设置。
- 侧栏开关移至左下角并使用 PanelLeft 图标，API 连接状态与设置依次移至右上角，删除“个人研究空间”；点击 Paperbox 品牌入口跳转至常规检索，手机端同步关闭导航抽屉。
- 原“运行状态”合并到“数据与日志”，旧地址保留兼容跳转；普通任务查询及 MCP 不向非管理员暴露清理任务。

### Fixed

- 清理盘点先过滤过期和无引用记录，避免窗口被已使用数据占满；底层扫描不完整时禁止执行预览。完整报告使用创建时固定的候选，后续调小批次上限不会截断历史结果。
- 旧索引淘汰必须另有已登记、无别名的独立回滚副本，活动索引不计入；迁移后仍有其它别名的旧索引继续受保护。
- 修复 MCP 鉴权单测误连真实 PostgreSQL 的隔离缺口，数据库拦截覆盖 libpq 连接路径；单测隔离本机文件日志与清理调度，补齐公共 PDF 下载链接在空凭证和固定凭证下的验证。

### Upgrade

- 本版新增迁移 `c419a74e6310`，创建清理候选、请求回执、索引归属和协调锁四张表。备份后等待在途任务结束，停止 API，执行 `uv sync --locked`、`uv run alembic upgrade head`，再冷启动；不要求重建检索索引或改写存量元数据。
- 在 `frontend/` 执行 `npm ci && npm run build` 并更新静态资源，或重建 WebUI 镜像。日志页需配置 `LOG_FILE`；内存展示受本机运行时和进程权限限制，默认 API 容器不采集宿主机依赖内存。
- `CLEANUP_AUTO_ENABLED` 默认关闭。永久删除、解析缓存、孤立对象与索引淘汰须手动预览，旧 `purge_deleted.py --hard` 无预览执行已禁用。详见[升级指引](UPGRADING.md)。

## [0.9.1] - 2026-11-04

### Added

- 管理员可在论文库管理选择至多 100 篇论文，预览后批量重新提取元数据或重建索引，下载逐项结果及子任务链接；补充收藏、批注与同步的身份和存储设计边界。
- 只读论文入口新增引用复制及 BibTeX/RIS 导出，按当前元数据生成、保留作者顺序并省略缺项；导出使用独立解析器验证转义与记录边界。
- 导入任务新增判重审计，展示哈希、身份匹配、版本关联和指纹冲突证据及文件处置；目录与 ZIP 重复项也保留可查询任务，清理失败如实记录。
- 新增前后端 CI、浏览器流程、TypeScript/OpenAPI 契约检查和迁移回环检查；单元测试入口禁止 TCP 连接，真实迁移验证使用独立数据库并清理临时 schema。
- 元数据维护与三端对账新增持久化后台任务、进度及报告下载；支持刷新恢复、请求编号去重、固定预览范围与变更检查，执行中断保留报告并禁止自动重复应用。

### Fixed

- 修复切换检索或定位字段后立即搜索可能沿用旧字段的问题，保留当前筛选和分页重置行为。

- 论文信息抽屉统一检索与阅读入口的标题、作者、出版信息及摘要层级，补齐字段标识；引用操作显示“复制引用”“导出引用”文字并适配窄屏。

- WebUI 删除重复的工作区英文标语，统一浅色与深色主题的辅助文字、占位文字、操作及状态颜色，补充各页面的桌面和移动端对比度检查。

- PDF 文字层缺少标题时不再把作者行或其后的地址作为标题，已有内嵌标题保持独立。

- 引用复制兼容未提供 Clipboard API 的普通 HTTP 部署，复制失败时明确反馈。

- 元数据编辑新增撤销和未保存离开保护，覆盖抽屉关闭、切换论文、导航及浏览器刷新，失败时保留输入。

- PDF 元数据提取排除下载水印年份、参考文献和卷期页眉；清理标题展示标签与常见公式符号，歧义年份保持空值，保留原始来源和人工决定。

### Upgrade

- 从 0.9.0 升级无新增数据库迁移，也不要求全库重建或自动改写历史元数据。等待在途任务结束后停止 API，执行 `uv sync --locked`、`uv run alembic upgrade head`，再冷启动；执行中被重启打断的任务须检查报告后重新预览。
- WebUI 在 `frontend/` 执行 `npm ci && npm run build` 并更新静态资源，或重新构建 WebUI 镜像；API 与 WebUI 可独立启停。维护任务恢复需刷新后重新输入同一身份的凭证。
- 收藏、批注和跨设备同步仅包含设计决定，未提供功能接口。自动验证工作流随代码发布，分支保护需仓库管理员另行启用。

## [0.9.0] - 2026-11-04

### Added

#### 新 WebUI

- **独立前端与权限分区**：仓库内新增 React / TypeScript / Vite WebUI，采用左侧导航与右侧工作区；检索、阅读、导入、论文管理和系统管理按 read/write/admin 能力开放。支持移动端、外观设置、会话内凭证及 `GET /api/auth/context` 身份查询；提供独立 Nginx 镜像，前后端可分别启停。
- **双检索入口**：常规检索提供不调用向量模型的元数据查询、字段选择、分面过滤、排序和上下分页；智能检索支持关键词、语义、混合模式及召回、重排、改写，默认召回 10 篇并排除参考文献。查询与筛选保存在 URL，证据可定位原文页。
- **连续 PDF 阅读**：支持上下连续滚动、视口附近渲染、页码跳转、缩放、目录、懒加载缩略图和文内查找；保留本机阅读位置与检索记录，返回检索时恢复查询及滚动位置，PDF 资源随构建产物提供。
- **导入与元数据复核闭环**：支持 PDF 上传队列、URL、ZIP、服务端目录导入及任务跟踪；元数据文件可预览后应用并下载报告。来源复核支持单条/批量匹配预览、手动归属、独立入库、拒绝和恢复；字段冲突可保留现值或采纳候选，无需填写原因。
- **论文库与系统管理**：按状态定位空壳、失败和处理中论文，支持补传原文、元数据编辑与历史、重建、重提取、清除和删除；提供队列诊断、错误重试、健康状态、三端对账、标识符检查及索引和元数据维护。

#### 图片提取

- **提取与下载 API**：使用 PDFFigures2 定位、PyMuPDF 导出原生区域 PDF、PNG 和缩略图，保留图号、完整图注、页码及多页分部；提供后台提取、列表/详情、强制重提取、单图与整批删除，自动结果保留 `needs_review` 标记。
- **版本化任务与存储**：新批次完整上传后原子发布，失败保留旧批次；删除和重提取协调在途任务，持久化重试对象清理，并限制进程时间、渲染像素与临时文件预算。图片操作不改写原 PDF、正文或向量。
- **整篇 ZIP 与按需提取**：支持原生文件、预览图、缩略图或全部资源打包，包含图注和清单，重复图号按独立目录保存。首次请求未提取论文的 ZIP 时，以写权限排队并返回 202 与重试地址；普通查询不触发提取，失败或删除历史不会被下载请求自动重跑。
- **WebUI 与部署工具**：阅读页只读浏览、定位和下载附图，论文库管理提供提取、重新提取及删除；提供 Java 21 构建脚本、随附 JAR/JRE 的应用镜像、批量 dry-run 命令与隔离验收，对账单独统计已登记图片对象。导入后自动提取默认关闭。

### Changed

- **本地 PDF 后端改为 PyMuPDF**：Docling 仍为主解析器，降级路径在有时限的独立进程中读取文本、Info/XMP、字体和版式；保留自定义 IEEE 标识和历史 pypdf 来源，旧配置值兼容但新产物记录真实后端。正文缓存版本更新为 4，不自动重解析已有论文。
- **元数据质量与审计**：PDF 内部候选按质量选择，未选值保留历史，不再要求逐篇处理内部差异；外部导入可以纠正 PDF 字段，人工裁决和外部同级分歧受保护。新增质量审计、历史修复预览及可重试的索引元数据同步，不重新计算向量。
- **查询与维护性能**：新增存活论文状态、元数据查询和模型普查索引；复核证据在筛选后加载，维护按 ID 与原因在数据库中限定范围，减少全库扫描和列表延迟。
- **凭证边界**：本机 Vite 代理可复用服务端密钥，显式凭证优先且不进入前端产物；手动认证刷新后不会自动恢复代理管理员身份，凭证切换清理受保护状态及待传队列。

### Fixed

- **检索分页与返回状态**：分页沿用已提交的召回数和页大小，避免编辑未提交参数影响结果；阅读返回不再破坏浏览器历史，旧论文库与任务链接保留筛选及定位参数。
- **元数据编辑与标题展示**：保存按钮移到表单顶部并随滚动保持可见；外部元数据中的干净等价标题可以替换 HTML 实体或排版标签，保留历史和人工保护，并同步检索索引。
- **PDF 字段误提取与误报冲突**：改善作者区块边界、缩写及拼写变体判断，排除机构和非作者文本；保留摘要中的有效数字行，避免跨参考文献页误取 DOI，已按规则解决的历史差异不再反复进入字段复核。
- **状态与错误反馈**：区分 API 离线和代理可达、服务异常和结果截断，补充部署构建检查、长请求等待与任务完成刷新，避免把不完整检查展示为正常。

### Upgrade

- 升级前备份并停止应用，执行 `uv sync --locked` 和 `uv run alembic upgrade head`，再冷启动；本版包含图片账本、元数据质量/索引同步/来源审计及查询索引共 6 个迁移。
- 使用 WebUI 时在 `frontend/` 执行 `npm ci && npm run build`，或构建并启动 compose 的 `webui` profile；前端启停不影响后端已接收任务。
- 本地图片提取需 Java 21，并执行 `uv run python scripts/build_pdffigures2.py`；应用镜像已随附运行环境。默认不回填存量图片或重解析已有论文，升级不要求全库重建。详见[升级指引](UPGRADING.md)。

## [0.8.0] - 2026-10-28

### Added

- **元数据导入支持 JSONL/NDJSON**：API 文件上传、JSONL 请求体和 CLI 文件导入按行读取论文对象，
  复用现有 IEEE/CSL/通用记录解析、预览、匹配和去重流程；支持 BOM、空行和 CRLF，
  语法错误与非对象行在写入前拒绝，并报告具体行号。

### Changed

- **测试以用户可观察行为为边界**：删除 ORM 声明、内部对象身份、常量互相比对、重复模型序列化等实现细节测试；
  权限检查通过实际 HTTP 响应验证，保留去重、回滚、解析、检索、错误与数据保护场景。
- **测试隔离真实应用后台服务**：健康路由和请求体限制测试不启动生产 lifespan，启动探针测试使用依赖替身，
  避免单测触及真实服务并阻塞退出。测试选择标准见[测试行为边界](docs/architecture/testing-policy.md)。

## [0.7.1] - 2026-10-24

### Added

- **元数据自动匹配结果可解释**：导入报告为每条记录返回匹配原因、采用的证据、否决冲突与候选列表，
  可以直接区分 DOI、文章号、文件名 DOI、标题/作者/年份等证据如何参与最终决定。
- **严格 PDF 文件名标识符进入统一账本**：从规范文件名提取 DOI，写入带来源声明的
  `paper_identifiers`，后续元数据导入可复用；对于文件系统损失 `/` 等字符的 DOI 形式，仅在标题等证据
  同时成立时使用，不把模糊子串当作精确身份。
- **历史元数据壳论文整理工具**：新增 `scripts/reconcile_metadata_shells.py`，默认只生成 dry-run 计划；
  可把来源重放并合并到唯一匹配的已有 PDF 论文，删除无文件、chunk 与作业的剩余空壳，异常依赖项会跳过。

### Changed

- **精确匹配的结构化元数据可以覆盖 PDF 元数据**：DOI、arXiv ID、IEEE article number 或严格文件名身份
  唯一命中后，导入值按来源优先级替换 PDF 内嵌/启发式字段，同时保留字段声明与被替换历史；弱匹配仍只补空缺。
- **ISSN 回归出版物层级**：ISSN 只保存在 `venues.issn`，不再作为论文身份写入或查询
  `paper_identifiers`；升级迁移会删除历史论文级 ISSN identifier 及其来源声明，但保留 venue ISSN。
  升级到 0.7.1 后需要执行 `uv run alembic upgrade head` 完成数据清理。
- **dry-run 与实际导入使用同一批内状态**：试运行在数据库 SAVEPOINT 中按真实顺序模拟新增、合并和标识符更新，
  最终整体回滚；已导入来源通过有界批量查询直接报告 `unchanged`，不加载原始 JSON，减少重复导入的查询开销。
- **验收脚本动态探测语料规模**：元数据验收不再写死论文数量，按当前有效论文数建立基线，避免库规模变化造成误报。
- 开发环境加入 `init_your_proj` 的 pre-commit 敏感信息检查。

### Fixed

- **弱证据和冲突标识符不再误合并论文**：自动匹配要求唯一最高候选；已有结构化 DOI 等身份冲突时直接否决，
  IEEE article number 的子串命中必须再通过精确标题校验。
- **dry-run 与 apply 对同一批记录给出不同结果**：后续记录现在能看到本批前序记录拟创建的 shell、来源和标识符；
  dry-run 报告也不再返回回滚后不存在的临时 shell UUID，已存在的 shell 来源不会误报成“将创建壳论文”。
- **PDF 日期污染出版日期**：PDF 创建/修改时间不再作为论文 `publication_date` 的结构化来源，避免文件生成时间
  阻止权威外部元数据写入。
- **IEEE 描述性期号无法写入**：`"1: Single-Photon Technologies and Applications"` 等值会提取规范期号，
  原始文本仍完整保留在来源记录中。
- **标识符来源丢失或镜像不一致**：文件名 DOI 与导入标识符保留正确 `source_id`，`papers.doi` 等兼容镜像继续由
  `paper_identifiers` 刷新，不再产生无法追溯的身份声明。

## [0.7.0] - 2026-10-20

### Added

- **按作者筛选论文**：论文列表接口支持按作者过滤（多个作者取“同时满足”），并按相关度排序结果。
- **单独清除一篇论文的元数据**：可只清空某篇论文的题录信息（标题、作者、DOI、年份、摘要、标签等），
  **保留论文本体、正文切块和原始 PDF**；支持先预览再执行。
- **对已入库论文重新提取元数据**：支持单篇或全库“重新提取”，只补空缺字段、**不覆盖已有或人工确认的值**；
  提供预览（dry run）与命令行脚本，可选择是否顺带刷新检索索引里的元数据快照。
- **数据质量只读审计**：新增 DOI 镜像一致性、作者/会议归一化质量（拼接名、空名、占位符、重复等）的只读
  检查，便于发现数据问题而不改动任何数据。

### Fixed

- **“三端对账”在旧检索索引上误报全库“索引缺失”**：在较老的检索索引上，一致性对账会把整个库误判为
  “论文都丢了索引”、统计文档数为 0。现在能按索引实际情况正确统计；当索引本身读不通时按“未知”处理并
  明确报错，不再伪造全库缺失。
- **论文标题匹配漏配 / 误配**：导入或上传时按标题匹配已有论文，长标题可能漏配、超长词或常见词会造成误配和
  候选过多；改为按整句分词逐一匹配后，长标题与常见词都能正确命中。
- **论文列表搜索查不到**：论文列表的搜索由“整串当子串”改为按词匹配（空格/连字符分隔、词序无关），
  `test search for` 这类多词查询不再查不到。
- **部分 IEEE 论文元数据解析不全**：修复单条 IEEE 记录被当作通用格式而导致字段缺失；补充读取 PDF 中的
  IEEE 文章号；从首页/次页以及“主题”信息中更稳地识别 DOI。
- **PDF 内嵌的劣质标题盖过真实标题**：修正标题的优先级（人工 > 结构化来源 > PDF > 文件名），PDF 里不可靠的
  标题不再覆盖正确标题。
- **含上标等 HTML 标签的标题匹配不上**：这类标题此前规范化后与库内对不上，导致重复入库或匹配失败；现已能
  正确归一化。
- **首页没印 DOI 的论文识别率低**：DOI 识别扩展到前两页（第 1 页优先）。

### Changed

- `.gitignore` 忽略本机专用配置 `init_your_proj.toml`，避免把机器相关设置带进仓库。
- 新增 `UPGRADING.md` 升级指引（按顺序覆盖数据库迁移、破坏性配置变更与检索索引换代）；README 与
  用户手册补充入口；`scripts/create_index.py` 示例与检索文档同步到当前索引代。

## [0.6.2] - 2026-10-19

### Changed

- **检索默认排除参考文献**：`POST /api/search` 现在默认把 `References` /
  `Bibliography` section 的切块从结果中排除（新增 `filters.include_references`
  开关，默认 `false`；引文类查询可设 `true` 放行）。文献条目充满作者名、期刊名
  与关键词，对普通查询虚高命中；`Abstract` 不受影响。`total` 论文计数与结果
  同步排除，native 与 python 两条融合路径行为一致。
- **docling 改用官方镜像**：compose 里 docling 服务从自建
  `paperbox-docling-cpu` 镜像改为官方
  `quay.io/docling-project/docling-serve-cpu`，clone 即可用；`infra/docling/`
  构建目录删除；需要公式/代码识别时按 compose 内注释挂载 CodeFormulaV2 模型
  （任何官方镜像都不自带该模型）。compose 头部不再引用不入库的
  `docker-compose.local.yml`，配置说明以文件内注释为准。

### Fixed

- `tests/test_net_guard.py` 的私网示例不再与真实部署网段同段
  （改用 RFC 5737 TEST-NET-3 地址）。

## [0.6.1] - 2026-10-15

### Fixed

- **精排会话漏传 `ORT_THREADS`，ONNX Runtime 按容器可见核数自建线程池**（2026-10-14）：
  `get_model()` 给嵌入会话传了 `threads=ORT_THREADS`，`get_reranker()` 却什么都没传 ——
  fastembed 只在 `threads is not None` 时才写 `SessionOptions.intra_op_num_threads / inter_op_num_threads`，
  留空等于让 ORT 自己选，而它选的是**容器可见的 CPU 数**（本机 12 逻辑核、容器无 cgroup 限额）。
  实测：嵌入会话 +3 条 OS 线程、精排会话 +11 条，容器线程总数 41 条里精排独占最大一份。
  现在两个会话都显式用 `ORT_THREADS`，代码默认 2→4（与 compose 的 `${ORT_THREADS:-4}` 对齐），
  容器重建后 41 → **34** 条，逐项账目闭环（见 `docs/architecture/04-embedding.md` 第 12/12b 行）。
  顺带修掉三处过期文档说法：「embedding 与 rerank 共用一个 ORT 线程池」（实际两个会话各有各的池，
  都由 `ORT_THREADS` 设定）、「本机 6 vCPU」（现机器 12 逻辑核 / 6 物理核）、
  以及新增对两条**不受 `ORT_THREADS` 管**的核数级池的说明
  （numpy/OpenBLAS 与 HF tokenizers 的 rayon，压它们的键是 `OPENBLAS_NUM_THREADS` 与 `RAYON_NUM_THREADS`）。

## [0.6.0] - 2026-10-14

### Added

- **依赖健康检查改成声明式探针**（2026-10-14）：每个依赖一条 `ProbeSpec`（`app/services/health_service.py`），
  自带成功判据（白名单状态码 + body 语义）、鉴权来源、超时/重试、是否必需、以及计费探针的结论缓存 TTL。
  `/health` 因此多了 `degraded`（必需依赖是否就绪）与 `dependencies`（每项状态 / 延迟 / 检查时刻 / 原因，
  失败原因经凭据脱敏后才回显），`services` 与顶层 `status` 保持不变。新增 rerank 探针（可选项，
  `RERANK_ENABLED=false` 报 `disabled`）与 embedding 的"答得上话 ≠ 能干活"判定（容器模型未加载 ⇒ `unknown`）。
- **第三方 embedding 的探针契约**：`EMBEDDING_HEALTH_MODE=openai_compatible` 时探针改打
  `POST {EMBEDDING_URL}/embeddings`（Bearer 来自 `EMBEDDING_API_KEY`，固定一条极短探针文本），判据是
  200 且向量宽度等于 `EMBEDDING_DIMENSION` —— key 错（401）、模型名错（404）、换了个别的宽度的模型，
  都会如实报 `error`。**只影响判定**：客户端仍打容器的 `POST /embed`。
- 探针配置键：`HEALTH_HTTP_TIMEOUT`、`HEALTH_TIMEOUT_OVERRIDES`、`HEALTH_PROBE_RETRIES`、
  `HEALTH_PROBE_CACHE_TTL`、`HEALTH_CACHE_TTL_OVERRIDES`、`HEALTH_PROBE_ON_STARTUP`、
  `EMBEDDING_HEALTH_MODE`、`EMBEDDING_API_KEY`（`.env.example` 有中英注释）。
- **每个依赖的探针结论都缓存，默认 5 分钟，可按依赖覆盖**（2026-10-14）：以前只有计费探针（第三方 embedding）
  带 TTL，本地依赖每次 `/health` 都真探。按需探测下这没意义 —— 批量上传期间 `/health` 会被反复调用，每次都重跑
  `SELECT 1` + 集群健康查询 + 桶存在性检查。现在本地依赖同样缓存，`HEALTH_PROBE_CACHE_TTL` 默认 300s，
  `HEALTH_CACHE_TTL_OVERRIDES`（`opensearch=30,embedding=900`）按依赖调。**新鲜度上限就是 TTL**：依赖挂掉后
  `/health` 最多 5 分钟才改口，响应里的 `cached: true` 与原始 `checked_at` 表明这个结论有多旧；
  `scripts/healthcheck.py` 走 `use_cache=False`，运维要实时结果时永远真探。
- **应用容器不再声明 compose healthcheck**（2026-10-14）：compose 的 healthcheck 是**定时轮询**（原为 20s），与
  "只按需探测"直接冲突 —— 接了第三方 embedding API 就是定时计费。（先改成解析 `degraded` 的那一版因此被这一步取代：
  依赖挂了不再由 `docker ps` 显示，而是由 `/health` 的 `degraded` 如实表达。）`docker ps` 因此不再显示 healthy
  字样；健康看 `/health` 或 `scripts/healthcheck.py`（`restart: unless-stopped` 仍在，进程死了照样被拉起来）。
  `tests/test_health.py` 有一条守卫用例钉住这个决定，免得有人"顺手补一个健康检查"。
- **启动时探一次依赖并写进日志**（2026-10-14，`HEALTH_PROBE_ON_STARTUP`，默认开）：失败只 `warning`、不拦启动
  （进程可以先于容器起来，真正必须拦的是维度对账）。**探测策略定为"只按需"**：这一次 + 之后每次调 `/health`，
  **没有定时器** —— 周期探第三方 API 是逐次计费的，本地部署无所谓，接了第三方就承受不起。启动那次结论同时落缓存，
  所以紧跟着的第一次 `/health` 不会为同一个答案付两次钱。

### Changed

- **探针超时不按"本机/外部"分档，统一 `HEALTH_HTTP_TIMEOUT`（默认 10s）**（2026-10-14）：预算回答的是"一次探针最多等多久"，
  而不是"目标在哪儿"，需要不同预算的依赖用 `HEALTH_TIMEOUT_OVERRIDES`（`docling=30`）单独指定。PG 与对象存储的检查
  也纳入同一预算（`asyncio.wait_for`）：以前它们没有任何超时，连接真挂住会让 `/health` 一直等 —— 现在超预算即判
  `error`（`timed out after Ns`），端点总能给出答复。
- **4xx 不再算健康**（2026-10-14）：探针的成功判据从「`status < 500` 即活」改成白名单 + body 语义。
  旧判据会把 401（key 失效）、404（接口改名）、429（限流）都报成健康，第三方依赖下这是最危险的假阳性。
- **`EMBEDDING_BATCH_SIZE` 代码默认值 32 → 16**（2026-10-14）：与 `.env` / `.env.example` 早已采用的值一致，
  且低于第三方 embedding API 的单请求上限（实测 25 条以上直接 400）。
- **`scripts/healthcheck.py` 复用同一份探针注册表**（2026-10-14）：删掉自带的一套 `check_tcp`/`check_http`
  （两套实现会互相漂移），只保留探针表达不了的部分（API 进程自身、索引文档数、检索管道漂移）；退出码语义
  改为"必需依赖不 ok 即 1"，可选依赖失败只警告。

### Fixed

- **docling 解析路径漏删控制字符**（2026-10-13）：丢控制字符这件事原本只在 `app/parsing/pdf.py` 的
  `normalize_page_text()` 里做，那只覆盖 pypdf 侧。docling 会把 PDF 文本层的 NUL 原样带进它返回的
  markdown，于是字形被编码成 `0x00` 的 PDF（实测某 IEEE 会议论文有 21 个）整条 ingest 死在
  `INSERT INTO paper_chunks`：`DataError: PostgreSQL text fields cannot contain NUL (0x00) bytes`。
  现在清单与剔除**只有一份**（新增 `app/parsing/text.py` 的 `strip_control_chars()`），三条入口共用：
  pypdf 逐页文本、内嵌元数据（`/Title` 与 XMP 是同一个坑的另一扇门，此前也未清）、两后端共用的
  markdown 方言 `normalize_markdown()`。`PARSE_CACHE_VERSION` 2→3 —— 旧缓存里的脏 markdown 会被
  原样重放（`_load_cached_bundle` 不二次归一化），必须重新解析。
  回归用例：`tests/test_parsing.py`、`tests/test_pdf_embedded.py`、`tests/test_markdown_fallback.py`、
  `tests/test_parser_service.py`。

## [0.5.3] - 2026-10-12

### Changed

- **吊销就是删除**（2026-10-12）：`manage_keys.py revoke` 从「写 `revoked_at` 的软删」改为**硬删那一行**
  （迁移 `8b4f0c2d6a17` 去掉 `revoked_at` 列），立即生效、不可恢复。留一行退役记录只会占着 `prefix`
  （导致同前缀无法重发，除非手写 SQL）并让每次鉴权多过滤一个几乎恒为 `NULL` 的列；钥匙真正退役时的
  动作是重发。同时 `live_key_count()` 改名 `key_count()`（每一行都是可用钥匙），`list` 去掉 status 列。
  `source=env` 的引导行照旧拒绝删除（从 `.env` 移除并重启）。
- **重发一把钥匙 = 复用同一个 `prefix`**（2026-10-12）：对已存在的 `prefix` 再跑
  `manage_keys.py create` 时，脚本先打印库里那一行（档位/来源/创建时间/备注）并询问是否替换，确认后**同一事务里
  删除旧行、签发新钥匙**（旧密钥立刻失效）。非交互调用（stdin 不是终端）默认拒绝并提示 `--yes`，避免脚本误换钥匙；
  `source=env` 的引导行永不替换（下次启动会被 env 写回）。缺少终端时的默认答案是「什么都不做」。
- **一把钥匙只有一个标识符：`prefix`**（2026-10-12）：去掉 `api_keys.name`（唯一约束 `uq_api_keys_name`
  与列一起删，迁移 `9c1d4b7a2e01`）。原来创建一把钥匙要起两个名字（`--name` 与 `--prefix`），而 `name`
  只在 MCP 侧的 `Envelope.meta.agent` 与 `mcp_call` 审计行出现，REST 侧完全不可见 —— 一个字段的存在
  理由不足以支撑它的维护成本。现在 `prefix` 同时承担日志归因（`[key=<prefix>]`、`search_queries.key_prefix`）
  与审计标签（`meta.agent`）两个角色，创建时只需填一个值。
- `prefix` 上限由 16 位放宽到 **32 位**（同一次迁移）：16 位连 `alice-hermes-laptop` 都装不下，
  多用户/多机命名被迫缩写，而日志归因最怕缩写歧义。既有钥匙的 `prefix` 值不变，客户端无需改动。
  `PAPER_API_KEYS` 的条目相应从 `名字:key` 变成 `prefix:key`（左边那半本来就是该钥匙的标识）。
- **读门策略化 + 四档档位**（2026-10-12）：新增 `AUTH_READ_ACCESS`（`public` | `key`，默认 `public`），
  把「读要不要凭证」从一个代码事实变成一个配置项 —— 默认值与今天逐项一致（唯一差异：匿名请求的
  日志/检索归因由空串变为 `anonymous`），设为 `key` 则读端点与写端点同一套规矩，`read` 档密钥
  重新有意义。`AUTH_ENABLED` 只管凭据面、`AUTH_READ_ACCESS` 只切读门：**写与 `admin` 端点的表现在
  两种取值下完全一致**（门先判 `is_anonymous`，匿名碰写门恒为 401）。
- **档位重排**：权限定为 4 级（`public` + `read < write < admin`），删除从 `admin` 并入 `write`，
  `admin` 只留给**批量/整库重建**（`POST /api/papers/reindex`）。MCP 侧四个写工具统一 `write`
  （`paper_delete` 不再要 `admin`），MCP 面上因此暂时没有 `admin` 专属工具。
- `AUTH_ENABLED=false` 与 `AUTH_READ_ACCESS=key` 的组合不再打启动 WARNING（该键此时没有作用对象，
  属合法组合）；取值非法仍启动即报错。`scripts/probe_public_reads.py` 改为**策略自适应**
  （先探测两个开关，再断言对应矩阵，两态真机均全绿）。

### Fixed

- **删除 `revoked_at` 的迁移会让旧版「已吊销」的钥匙复活**（2026-10-12）：旧版本把吊销写成
  `revoked_at`（软删、行留档），而新版本的 `authenticate()` 不再过滤该列 —— 直接 `drop column` 的话，
  那些本该失效的钥匙会在升级后**重新通过认证**（已复现）。迁移 `8b4f0c2d6a17` 现在先删除所有
  `revoked_at IS NOT NULL` 的行，并把被删的 prefix 打进升级日志（`api_keys: removed N retired key(s) …`）：
  「吊销=删除」是新语义，留痕的唯一位置就是那行日志。同版本还补了 `UserManual` 的「升级已有部署」步骤
  （备份 → 停服 → `alembic upgrade head` → 起服务 → `manage_keys.py list` 核对）。
- `scripts/acceptance_auth.py` 读放开之后**误判服务端鉴权状态**：它拿 `GET /api/papers` 当探针，
  而该端点现在无论如何都返回 200，于是脚本走进「AUTH_ENABLED=false」分支，只跑 5 项就报通过。
  探针改为打在**有门的端点**（`POST /api/jobs/{uuid}/retry`，不存在的作业 → 401/404 都无副作用），
  401/403 语义、read 档能力、吊销即时生效三项同样改到有门端点观察（公开读上看不出凭证是否有效）；
  MCP 小节的下限从「无凭证 401」改为「无凭证可握手 + 读工具可用」（写工具注册时再断言匿名
  `FORBIDDEN`）。真机 12/12。

## [0.5.2] - 2026-10-12

### Changed

- **读接口免鉴权，写接口仍要凭据**（2026-10-12）：13 个不改库的读端点不再挂载任何档位依赖 ——
  检索（`POST /api/search`）、论文/作业/元数据查询、一致性对账、检索日志、原文流式下载，
  以及 `GET /health` 与签名下载；请求里带不存在或过期的 key 也照答 200，凭证不参与判定。
  写端点（5 个导入入口、重试、单篇/整库重建索引、元数据 PATCH/rollback/conflicts dismiss、
  元数据导入三件套）从此要求 `write` 档，`DELETE /api/papers/{paper_id}` 要求 `admin` 档；
  缺凭证 401、凭证不匹配 403、档位不足 403（`insufficient role`）的语义不变。
- **`/mcp` 不再在传输层拒绝请求**（2026-10-12）：6 个读工具免凭证；写工具在工具层做档位检查，
  匿名或缺档位时报 `ToolFailure(FORBIDDEN)`（HTTP 200，错误在 JSON-RPC 信封里），
  凭证不匹配只记 WARNING 后按匿名处理。Host 白名单（421）现在对所有调用方生效。
- 删除了 read 档的单例依赖 `app/core/security.py::require_api_key`：读端点不挂依赖，
  留着这个名字只会让「以为还在鉴权」的回归隐身（`tests/test_public_reads.py` 钉住整张路由表）。
- **MCP 的 `paper_get_file` 不再发签名短链**：改成返回 `GET /api/papers/{paper_id}/file` 的绝对
  地址 —— 与 REST 读面同一个路由、同一套机制（无凭据、无签名、不过期）。`FileData` 去掉
  `expires_at`，`paper_get_file` 不再依赖 `download_signing`（签名密钥缺失这条失败路径一并消失），
  信封 `warnings` 明说链接不含凭据也不过期（签名路由随即退役，见下一条）。
- 修正 `app/main.py` 里那句说反的中间件注释（原文写「MCP auth runs outermost」，实际最外层是
  `AuthContextMiddleware`；顺带说明两个身份中间件作用面不重叠）。
- **退役签名下载路由** `GET /api/downloads/{paper_id}`：读面公开后它保护的正是任何人都拿得到的
  东西（`/api/papers` 可枚举 + `/api/papers/{id}/file` 免鉴权），而 MCP 已不再发它。删除
  `app/api/downloads.py` 与 `app/services/download_signing.py`（`disposition()` / `stream_original()`
  搬进 `app/api/papers.py`，成为**唯一**下载路径）、配置键 `MCP_DOWNLOAD_SECRET` /
  `MCP_DOWNLOAD_TTL_SECONDS` 与其校验、以及 `lifespan` 里「缺签名密钥」的 WARNING。
  端点数 30 → 29；公开端点 15 → 14。

### Added

- `tests/test_public_reads.py`：逐条断言 30 个端点的档位归属（谁有门、谁没有），
  以及「读档单例已删除」；`tests/test_auth_rest.py` 重写为「读免鉴权 / 写要档位」语义。

## [0.5.1] - 2026-10-10

**这一版把"时间"这件事收干净**：全栈时区统一 `Asia/Shanghai`，以及一个被真机排查逼出来的
数据模型缺口 —— `decided_at` 名字像裁决时刻，实际上只在声明写入账本时赋值，于是"这几条冲突
什么时候被裁决的"只能去翻访问日志。

### Added

- **`paper_field_provenance.decision_at`**（迁移 `a41f7c2d9b30`）：人类**裁决**这一行的时刻。
  `NULL` = 没有任何人类碰过它。三个裁决入口都会盖：`conflicts/dismiss`（保留现值）、
  `metadata/rollback`（被顶掉的那条 + 被扶正的那条）、手工 `PATCH` 元数据（新写的那条 claim）。
  新增助手 `record_human_decision()` 与 `set_field(human=True)` 把"`decided_by` 与 `decision_at`
  一起写"变成默认路径 —— 此前只写前者，才有这次排查。
  刻意**不按 `decided_by` 猜**：合并引擎在导入一份人工来源时也写 `decided_by='manual'`，那是
  归属不是裁决，用猜的会把导入时刻冒充成裁决时刻（有用例钉住这一条）。
  接口与 MCP 一并透出：`GET /api/papers/{id}/metadata` 的账本、复核清单条目、
  `paper_get` 的来源视图都带 `decision_at`。
- **`scripts/backfill_decision_times.py`**：按**应用访问日志**回填历史裁决时刻（默认 dry-run）。
  只认"时间戳 + `POST .../metadata/{conflicts/dismiss,rollback}` + 2xx"的行，且要求某篇论文的
  请求数与待回填行数相等才一一对上，否则整篇跳过 —— 拿不到证据就留空，不拿 `decided_at` 冒充。

### Changed

- **全栈时区统一 `Asia/Shanghai`**（此前一处都没设：四个容器是 UTC，compose 与 `.env` 模板
  都没提，应用日志的 `+0800` 只是"碰巧宿主是 CST"）：
  - API 进程：`app/core/config.py` 导入期 `os.environ.setdefault("TZ", "Asia/Shanghai")` + `time.tzset()`；
  - `infra/docker-compose.yml` 五个服务各带 `TZ=${TZ:-Asia/Shanghai}`，**Postgres 另带 `PGTZ`**
    （就是它让容器内 `psql` 不再回退 UTC）；**MinIO 镜像没有 tzdata**，只给变量会打印
    `13:53 Asia`（名字认了、偏移仍是 0），所以额外把宿主 zoneinfo 同时挂到 `/etc/localtime`
    与同名 zoneinfo 路径；
  - WebUI 进程同口径；两仓库的 `.env.example` / `infra/.env.example` 都写明。
  - 语义不变：`timestamptz` 存绝对时刻，改的是解释口径、不动数据；接口一律返回带偏移的 ISO 串
    （UTC），浏览器自己转本地。
  - 新测试 `tests/test_timezone.py`：钉住进程偏移（日志时间戳带 `+0800`），并**静态守卫每个
    compose 服务都必须声明时区** —— 漏掉的那个服务就是下次的排查对象。

### Fixed

- **文档不再把 `decided_at` 当裁决时刻**：`UserManual` [#1.3.6](docs/architecture/08-metadata.md#1-数据模型总览) 与 Q21、`08-metadata.md` 的字段表、
  `metadata-architecture.md` 的字段说明都改成两个时间戳的分工，并补上"`psql` 看到的时间比本地
  早 8 小时"的排查路径（会话时区 vs 绝对时刻）。

## [0.5.0] - 2026-10-10

**这一版把两件「只能在终端里做」的事交给了 API 与界面**：整库重建索引，以及字段冲突的人工裁决。
另外把解析后端的健康纳入总检查，并修掉五处真机数据问题（含一处会静默漏文件、一处会让整份 IEEE
批次被拒收）。

- **整库重建索引有了端点**（`POST /api/papers/reindex`）：换 embedding 模型、从 pypdf 换 docling
  这两种真场景，端点自己检测得出来，不必靠人记住"这次该全跑"。
- **复核清单终于能清空**：每个冲突条目带 `provenance_id`，配两个裁决动词
  （「采纳被拒值」= rollback、「保留现值」= dismiss），裁决过的分歧退出清单。
- **`/health` 五依赖**：新增 `docling` 探针；只用 pypdf 的部署报 `disabled`，不算故障。
- **真机数据修复**：IEEE 日期区间、glob 大小写、PDF 启发式作者名、弱来源不得盖过结构化来源。
  最后一项让 30 篇语料里 23 篇的作者名单立刻变干净（回归 0）。

paperbox-webui 同步发布 0.5.0（论文库的「重建全库索引」按钮、冲突操作列、导入报告分页）。

### Added

- **批量/整库重建索引的端点**（`POST /api/papers/reindex`、`app/services/reindex_service.py`）。
  两种真实场景驱动它：**换了 embedding 模型**（旧向量与新查询不可比 → 整库重嵌）与
  **从 pypdf 换成 docling**（不重新解析就吃不到新产物）。调用时自动检测"为什么要重建"：

  | 理由码 | 含义 | 范围 |
  |---|---|---|
  | `embedding_model_changed` | 索引里的 chunk 用别的模型嵌的 | 整库 |
  | `parser_backend_changed` | 论文解析戳与当前 `PARSER_BACKEND` 不一致 | 命中的那些 |
  | `open_degradations` | 上次流水线让步过且未解决 | 命中的那些 |
  | `missing_chunks` | 还没有 chunk | 命中的那些 |

  检测做成 `DETECTORS` 注册表：加一条新理由只要加一个函数，端点和脚本自动带上。
  选择逻辑与 `scripts/reindex.py` **共用**同一份实现（脚本加 `--auto` 走同一套检测），
  差别只在执行 —— 脚本在本进程同步跑，端点按论文入队后立即返回（整库是小时级操作）。
  `dry_run` 默认 **true**（与元数据导入一致）：先看"选几篇、为什么、跳过了什么"，确认后再写。
  响应区分 `reasons`（本次采纳）与 `skipped_reasons`（检测到但没采纳），方便排查
  "为什么它说不用重建"。真机验证：`--auto` 在语料上命中 2 篇未决降级；单篇写路径排队后
  作业跑完（EMBEDDING→INDEXING→COMPLETED），重建后 `consistent=True problems=0`。

- **字段冲突有人工出口了**（`app/services/provenance_service.py`、`app/services/metadata_manual.py`、
  `app/api/papers.py`）。此前 `GET /api/metadata/review` 会列出库内字段冲突，但**只能看不能动** ——
  真机上就这样挂着 10 条。现在每个冲突条目带下落败声明的 `provenance_id`，并新增
  `POST /api/papers/{id}/metadata/conflicts/dismiss`（「保留现值」：把那条标 `decided_by='dismissed'`）；
  与既有的 `metadata/rollback`（「采纳被拒值」）配对。两条路都**不删任何声明**，值/来源/时间都留着，
  所以裁决之后照样能回滚（第 8 节 规则 5）。配套两条语义：
  **人工裁决过的字段不再进冲突清单**（清单是"未决分歧"队列，否则点了按钮行还挂在那儿，永远清不空），
  以及**回滚也会关掉分歧**（否则回滚只是把分歧翻个面：新现值 vs 旧现值）。

- **`/health` 增加解析后端 docling 探针**（`app/api/health.py`、`scripts/healthcheck.py`）。`services`
  从四项变五项：`postgres` / `opensearch` / `minio` / `embedding` / `docling`。docling **走 HTTP 探**，
  因为生产上解析后端跑在 NAS 上、并不在本机 docker 里；判据是 `{DOCLING_URL}/health` 返回 **200**
  —— 与两份 compose（`infra/docker-compose.yml`、`infra/docling/fnos/docker-compose.yml`）的容器
  healthcheck 是同一个端点、同一个口径（要求 200 而非"小于 500 就算活着"：404 说明那个端口上站的
  不是 docling）。`DOCLING_URL` 为空时该项报 `"disabled"` —— 只用 pypdf 解析的部署没有坏掉，
  `/health` 的 `status` 也不因此变脸。`scripts/healthcheck.py` 同步：配了才探，没配打印
  `skip docling` 一行说明原因。WebUI（paperbox-webui）状态条增加 `docling` 一格，并把 `disabled`
  渲染成中性色 —— 此前前端只有"绿 = ok / 红 = 其它"，会把"没配"误报成故障。

- **新增 `scripts/repair_heuristic_authors.py`**：把上面那个规则缺口已经造成的落库结果按修好的
  规则重放一遍。默认 dry-run，`--apply` 才写库；只处理"当前作者声明来自弱来源、且有结构化备选"
  的论文，并且**两重证据门槛**——当前名单确实含形状不合法的项，且备选值本身干净（真机上见过
  内嵌值是 `msi`、而启发式那份是 14 个真名，硬修过去就是毁数据）。跑完在
  `logs/app/repair-heuristic-authors.json` 落一份报告，含"维持原判"与"需人工复核"两栏。

### Fixed

- **PDF 启发式不再把标题碎片与摘要句子当成人名**（`app/services/metadata_service.py`）。
  真机语料 30 篇里有 8 篇的作者名单被污染（`Collaborative Platform`、`for Social`、
  `we propose an automated`、`Additional Key Words`…），根因是两条：① **标题跨两行**时
  "整标题在某一行里"的探测失败，标题尾行落进了姓名切分器，而该分支对偶数个词的行走
  "按词对切人名"（正好把 `A Human-AI Collaborative Platform for Social Science Automation`
  切成 `Collaborative Platform` / `for Social` / `Science Automation`）；② 形状判定太松，
  任何"首字母大写的词对"都算人名。现在补两道门：标题碎片（内容词全部出现在标题里）直接跳过；
  候选人必须**每个词首字母大写或姓名字**（`van`/`de`/`la`…），且不含 `for`/`from`/`we`/`the`
  一类功能词与论文学术名词（`platform`/`group`/`member`…）。首字母判定改用 Unicode 感知的
  `str.isupper()`，`Łukasz` 这种拉丁扩展字符不再被误杀；单字母中间名（`Frans A. Oliehoek`）
  也不再与英文冠词 `a` 撞车。实测：语料 30 篇逐篇对照，**改进 23 篇 / 不变 5 篇 / 回归 0 篇**。

- **合并规则 4 的"更长者胜"不再让弱来源赢过结构化来源**（`app/services/metadata_merge.py`）。
  规则 2 原先只写了"结构化来源可以覆盖弱来源"，没写反过来 —— 于是 PDF 启发式的错读列表
  （10 项，含标题碎片）靠"最长列表"盖住了 PDF 内嵌元数据里的干净 7 个人名，同一篇的 `title`
  却是内嵌的赢（那里没有字段特例，走"保现值"）。现在补上镜像的一支：弱来源对结构化值 → 保留现值、
  登记冲突（`a weak source cannot outgrow a structured one`）；弱来源对弱来源 → 同样保留现值
  （否则修好的抽取器重新解析也救不回来：旧的垃圾更长，永远赢）。规则 4 只在结构化来源之间生效。

- **元数据导入：单条解析失败不再让整批 422**（`app/services/metadata_import.py`、`app/schemas/metadata.py`、
  `scripts/import_metadata.py`）。回执从"一个总数"变成三层数字：
  `detected`（检测到的条目数）／`total`（成功进入匹配的）／`failed`（读不出来的，明细在 `failures[]`：
  记录序号、尽力取到的标识、异常类型与原因），另有 `skipped`（被 `limit` 截断的）；CLI 直接打印
  「检测到元数据条目 N 条，导入成功 M 条，失败 K 条」并逐条列出失败原因。严格版 `parse_records`
  保持抛异常，供 attach/apply 单条读取已存记录用。

- **目录导入的 glob 匹配在所有平台都大小写不敏感**（`app/services/local_scan.py`、
  `scripts/bulk_ingest_dir.py`）。口径原本依赖 `fnmatch` + `os.path.normcase`，而后者只在 Windows
  折叠大小写 —— 同一份 `**/*.pdf` 在 Windows 能匹配 `d.PDF`、到 Linux 就匹配不到，`INGEST_LOCAL_ROOTS`
  目录里的大写扩展名文件会被静默漏掉。现在两边都显式 `fnmatchcase` + `casefold`，并加了一条测试断言
  「服务端与脚本两份匹配器必须给出同一结论」。

- **IEEE 元数据导入：会议日期区间不再让整份文件被拒收**（`app/services/metadata_import.py`）。
  真实 IEEE 批次的 `publication_date` 写的是区间（`"17-19 Oct. 2025"`、`"18-20 June 2014"`），
  而解析器在认出月份后把这串里的**所有数字拼起来**当年份（`17192025`、`18202014`），
  `date()` 于是抛 `ValueError: year … is out of range`，整个载荷被 422 拒收。
  实测 `ieee_tools` 的两份数据分别有 750/1103、3808/5933 条会踩到。
  现在年份只认那个**独立的四位数字**（新助手 `_year_in_text`，先认 1900–2199 再退回 1000–2999），
  月份表也补上了 IEEE 实际使用的**缩写**（`Oct.` / `Sept.` / `Nov.` / `Feb.`）—— 此前缩写记录会
  静默丢掉月份，还会被 `digits[:4]` 取成 `1719` 这种假年份。`_year_from` 同样改用该助手，
  所以日期串里没有 `publication_year` 时也能读出年份。
  验证：新增 4 个回归用例（`tests/test_ieee_import.py`，共 34 个）；真机干跑两份真实数据
  从 422 变为 `HTTP 200 / total=1103`、`HTTP 200 / total=5933`（`dry_run=true`，未写库）。

## [0.4.1] - 2026-10-08

### Added

- **向量维度不再写死，embedding 模型可更换**：
  - 容器 `/info`、`/health` 上报**实测**输出宽度 —— 模型加载时用一条探针文本测一次并缓存，加载前报 `null`，不再使用固定维度；`/embed` 行为不变。
  - **启动期三方对账**（`embedding_service.check_dimension_consistency`，lifespan 里、作业队列启动前）：
    容器实测维度 ↔ `EMBEDDING_DIMENSION` ↔ 活索引 `knn_vector` mapping。**只有"实测到"的不一致才拒绝启动**，
    错误信息直接写出修复路径；容器/索引不可达、模型未加载、索引不存在都只 WARN 放行（应用可以先于容器启动，
    写侧 `validate_dimension` 仍是兜底）。读 mapping 的纯函数 `mapping_embedding_dimension` 放在 `app/search/opensearch.py`，与迁移脚本共用一份。
  - `scripts/create_index.py --migrate-from` 增加**维度护栏**：新旧索引 dimension 不同时，在创建任何索引之前以退出码 2 拒绝，
    并提示正确路径是整库重嵌（`scripts/reindex.py`）而非 `_reindex` 拷贝（拷贝只能逐字节搬向量，跨维度必然出事）。
  - `/api/consistency` 新增 **embedding 模型普查** `embedding_models.{chunks,documents}`（PG 切块行 vs 索引文档各按模型计数，
    无记录 = `unknown`）与问题码 `embedding_model_mismatch`（单篇论文跨两个已知模型 = "换模型只换一半"的现场）；CLI 输出与 schema 同步。
- 文档同步：`04-embedding` 第 5 节b（三方对账）、第 9 节（**换模型 runbook**：重建容器镜像 → 重启 uvicorn → 维度变了就换新索引 →
  整库重嵌 → 用普查验证 → 重跑 `srw_setup.py build`）、`UserManual` Q19/Q20、
  `.env.example` 中英注释、MVP-SPEC；SRW 口径补「换模型后 `paper_repr` 作废」。

### Tests

- 新增 `tests/test_dimension_startup_check.py`、`tests/test_create_index_guard.py`，`test_consistency.py` 扩 6 例，
  容器侧维度断言（`test_embedding_server_queue.py`、`test_embedding_rerank_model.py`）；全量 pytest exit 0。

## [0.4.0] - 2026-10-07

### Added

- **鉴权体系 v1（`AUTH_ENABLED` 全开全关 + 三档密钥 + 前缀审计）**：REST 30 个端点与 `/mcp` 10 个工具
  共用一套密钥（`api_keys` 表只存 sha256；`read < write < admin`；env 值作启动引导 admin 行）；
  缺凭证 401、不匹配 403、档位不足 403（`insufficient role`）；日志/审计/检索日志只记 key 前缀；
  `scripts/manage_keys.py create|list|revoke` 管理密钥；签名下载仍只认 HMAC。真机双态验收通过。
- **`scripts/acceptance_auth.py`**：鉴权真机验收（关态 5 项 / 开态 13 项，含 MCP 面与吊销即时生效）。
- **README 第 2 节 增加「让 Agent 通过 MCP 接入」**：发密钥 → 开 `MCP_ENABLED` + `AUTH_ENABLED` + Host 白名单
  → 重启自检三步，附 Codex 侧配置片段与写工具默认不注册的说明。

### Changed

- **审查修复（2026-10-05 全项目审查的 P0–P3）**：事务边界（P1-1 savepoint、P1-2 两段 flush、P1-3 采纳检查点、
  P1-4 chunk 快照/恢复）、数据生命周期（P1-5 staging GC 年龄保护、P1-6 软删属主、P2-20 孤儿原件 24 h）、
  正确性（P1-7 `_PDF_SUFFIX` 正则、P1-8 过滤器归一化、P1-9 CJK token 计权、P1-10 身份整值声明、
  P1-11 非 UUID 预检、P1-17 单测重建部分唯一索引）、健壮性（P1-12 docling 连接级超时、P1-13
  `docling_rejected` 账本码、P1-14 `submit_or_fail`）、P2 19/20 与 P3 文档对账项。
- **`.env.example` 注释改为中英对照**（每条注释中文一行、英文一行；91 个键值行逐字节未动）：模板原先是
  中英混杂，现在同一份文件内每种语言都能读懂全部配置，不必在中文注释和英文注释之间跳。
- **测试不再继承本地 `.env`**：`tests/conftest.py` 固定 `MCP_ENABLED=false` / `AUTH_ENABLED=false`
  （MCP SDK 的 session manager 每进程只能进一次，第二个 `TestClient` 会启动失败；单测要 MCP 的
  case 自行显式打开）。

- **新增 `scripts/repair_heuristic_authors.py`**：把上面那个规则缺口已经造成的落库结果按修好的
  规则重放一遍。默认 dry-run，`--apply` 才写库；只处理"当前作者声明来自弱来源、且有结构化备选"
  的论文，并且**两重证据门槛**——当前名单确实含形状不合法的项，且备选值本身干净（真机上见过
  内嵌值是 `msi`、而启发式那份是 14 个真名，硬修过去就是毁数据）。跑完在
  `logs/app/repair-heuristic-authors.json` 落一份报告，含"维持原判"与"需人工复核"两栏。

### Fixed

- **P1-16 收尾：`Content-Length` 之外的路也封了**。JSON 请求体现在由 `BodyLimitMiddleware`
  按上限（8 MB）缓冲后回放给应用，**chunked 或谎报长度的请求无法再让 `request.json()` 无界缓冲**，
  超限一律 413 且不执行路由；multipart 无声明长度仍走流式（业务层自有限制）。

## [0.3.0] - 2026-10-05

paperbox 从"只有 REST 接口"变成"REST + MCP 双面服务"：agent 可以直接把论文库当检索与阅读工具用。

### Added

- **MCP 端点（Streamable HTTP，默认关闭）**：在自身进程里挂载 `/mcp`，与 REST **共用**配置、鉴权、
  日志与 service 层 —— 同一查询在两条路径上的 `total` 与排序**逐位相同**。
  开启必须显式给出 `MCP_ALLOWED_HOSTS`（白名单为空则**启动报错**，不使用 SDK 的 localhost 默认值；
  白名单要同时写 `host` 与 `host:*`），白名单外的 `Host` 返回 **421**；
  `/mcp` 不带尾斜杠也一次命中（服务端内部改写路径，不回 307）。新增配置键：`MCP_ENABLED`/`MCP_ALLOWED_HOSTS`/`MCP_WRITE_ENABLED`/`MCP_ALLOW_DELETE`/
  `MCP_ALLOW_METADATA_WRITE`/`MCP_ALLOW_REINDEX`/`MCP_MAX_CHARS`/`MCP_MAX_CHARS_CEILING`/
  `MCP_WAIT_SECONDS`/`MCP_DOWNLOAD_TTL_SECONDS`/`MCP_TOOLSET`/`PAPER_API_KEYS`。
- **MCP 读工具全部可用（6 个）**：`paper_search`（默认开精排，带 `filters`/`facets`）、`paper_get`
  （元数据 + 字段来源 + 降级记录）、`paper_get_chunks`（按阅读顺序分页，带字符预算与续读游标）、
  `paper_get_context`（取检索命中前后文，目标块标 `primary`）、`paper_get_file`、`paper_job_status`（有界等待）。
  每个工具都返回统一的 `Envelope{data,meta,warnings,citations}`，`citations[]` 带 `paper_id`/页码/章节/
  `chunk_id`/≤200 字原文片段 —— agent 可以直接写"该结论见第 7 页 III-B 节"。检索/读取逻辑走
  `app/services/search_pipeline.py` 与 `app/services/chunk_service.py`（REST 与 MCP 共用同一实现，
  同查询 total 与排序逐位相同）。
- **短期签名下载链接**：`paper_get_file` 返回 `GET /api/downloads/{paper_id}?exp=&sig=`（HMAC 覆盖
  `paper_id`+过期时间，默认 300 s，`MCP_DOWNLOAD_TTL_SECONDS` 可调）。链接**不含长期凭据**，
  过期或签名被改一律 403，对象存储仍经应用代理、桶保持私有。
- **脚本化验收 `scripts/acceptance_mcp.py`**：一条命令跑完传输 + 鉴权（401/403/421）+ 六读工具（含真的下载 PDF）
  + 四写工具全链路 + 异常路径，**只读面 37 项 / 带写面 50 项**，退出码即结论。自带清理：导入**每次运行唯一字节**的合成 PDF，跑完按**语料快照
  diff** 删除自己新建的那篇，拒绝触碰任何运行前已存在的论文，并断言"既有论文一篇没少"。
- **用户手册（`UserManual.md`）**：完整的部署与配置说明（应用 + 四个容器，按变量逐项列出作用/默认值/可选值）、
  全部接口的说明与参数、以及排障清单（状态码、作业错误码、解析降级码与常见问题）。

### Changed

- **补上 MCP 的接入文档**：`UserManual.md` 新增「[#1.7](UserManual.md#17-mcp-接入让-agent-直接查读论文) MCP 接入」（开关表、10 个工具、起服务示例），
  `docs/architecture/11-mcp-agent-interface.md` [#10](docs/architecture/11-mcp-agent-interface.md#10-客户端接入) 重写为**四客户端片段**（**Hermes ✅ 与 codex ✅ 均已端到端验收**、
  Claude Code ⚪ 未安装、自研 harness ⚪ 含 `curl` 最小握手）+ 跨客户端排障速查。
  **codex 的两个坑**也写进了契约 [#10](docs/architecture/11-mcp-agent-interface.md#10-客户端接入)：`codex mcp add` 报成功不等于落盘、codex 对 MCP 调用走自己的审批策略。

- **README 精简为概览**（简介 / 快速开始 / 架构 / 目录 / 端点一览 / 声明）：配置项、接口参数、使用示例与服务器部署
  迁入用户手册；旧版 README 归档到 `docs/old/README-20261004.md`。
- **仓库根 `.env.example` 的默认凭据与 `infra/.env.example` 对齐**（PostgreSQL 口令、MinIO 用户名/口令），
  两份模板可直接复制使用；`DOCLING_URL` 默认留空（关闭 docling 后端、立即降级为内置 pypdf），
  不再指向私网地址。

- **MCP 写工具（4 个，默认全部关闭）**：`paper_import`（URL 或服务端 PDF 路径，带 sha256 去重）、
  `paper_reindex`、`paper_delete`、`paper_update_metadata`。开关：`MCP_WRITE_ENABLED` 总闸 +
  `MCP_ALLOW_DELETE`/`MCP_ALLOW_REINDEX`/`MCP_ALLOW_METADATA_WRITE` 分开关 —— **关掉的工具根本不注册**，
  不出现在 `tools/list`、按名字也调不到。删除与重建默认 `dry_run=true`（只报影响面：块数/对象数/是否已有作业在跑），
  显式 `false` 才执行；`paper_update_metadata` 返回"字段旧值→新值"并给出 REST 回滚入口。
- **入站 URL 安全闸**（`app/services/net_guard.py`）：只允许 http(s)；解析出的**每个**地址都要是公网地址
  （回环/私网/link-local/云元数据 169.254.169.254/多播/未指定一律拒绝）；**重定向逐跳校验**
  （`follow_redirects=False` 手工跟跳）；`INGEST_ALLOW_PRIVATE_HOSTS`（默认空）按主机名或 CIDR 放行。
  REST `/ingest` 与 MCP `paper_import` 都在建作业前先过闸（400 / `SSRF_BLOCKED`），下载路径再校验一次。

### Security

- **MCP 端点强制鉴权**：`/mcp` 现在只接受 `Authorization: Bearer <key>`（`PAPER_API_KEYS` 里的命名 key，
  或回落到共享的 `PAPER_API_KEY`）。缺凭证 401（带 `WWW-Authenticate: Bearer`）、凭证不匹配 403、
  **`?key=` 不支持**（key 进 URL 会落进代理与 shell 历史）。调用方身份（agent 名）进 `Envelope.meta.agent`
  与审计日志 `agent` 字段。鉴权跑在传输层之前：未鉴权的请求即使 Host 不在白名单也先得 401，
  不向未通过鉴权的调用方透露本机接受哪些 Host；已鉴权请求的白名单外 Host 仍是 421。
  `MCP_ENABLED=true` 但一个凭据都没配 → **启动报错**。

- **新增 `scripts/repair_heuristic_authors.py`**：把上面那个规则缺口已经造成的落库结果按修好的
  规则重放一遍。默认 dry-run，`--apply` 才写库；只处理"当前作者声明来自弱来源、且有结构化备选"
  的论文，并且**两重证据门槛**——当前名单确实含形状不合法的项，且备选值本身干净（真机上见过
  内嵌值是 `msi`、而启发式那份是 14 个真名，硬修过去就是毁数据）。跑完在
  `logs/app/repair-heuristic-authors.json` 落一份报告，含"维持原判"与"需人工复核"两栏。

### Fixed

- **`POST /mcp` 被 307 重定向到 `/mcp/`**：Starlette 的 `Mount("/mcp")` 正则要求尾斜杠，而文档与所有客户端
  配置用的都是不带斜杠的 URL —— 每个 MCP 请求都多一次往返，且**不重放 `Authorization` 的客户端会直接失败**。
  现在服务端内部完成路径改写（`app/mcp/server.py::McpMountPathMiddleware`），两种写法都一次命中。
  （Hermes 真机验收时发现；回归测试用 `follow_redirects=False` 断言，第一版被 TestClient 自动跟随掩盖。）
- **非 ASCII 文件名导致下载 500**：`Content-Disposition: attachment; filename=<中文名>.pdf` 被 Starlette
  按 latin-1 编码，抛 `UnicodeEncodeError` —— 任何文件名含中文的论文都下不下来（REST 与 MCP 共用的
  流式下载路径）。改为 RFC 6266 双段头（ASCII 回退名 + `filename*=UTF-8''<百分号编码>`）。
- **`GET /api/jobs/{job_id}` 传入非 UUID 的 id 会 500**：作业 id 是 UUID 列，非法字符串直接
  落到 PostgreSQL 触发 `DataError`。现在在服务层就判为"查不到"，REST 返回 404、MCP 返回
  `NOT_FOUND`（MCP 验收时发现，两条路径一起修好）。

### 验收（可复现）

- **Hermes 真机任务式验收**：①"找出 3 篇关于 X 的论文 + 页码引用"；②"读指定论文的 Method 部分并给页码"
  —— 两段会话都走 `paper_search → paper_get → paper_get_chunks（翻页）→ paper_get_context`，
  引用带页码与章节，**全程零 curl/REST 兜底**。证据 `docs/examine/mcp-hermes-acceptance-20261004/`。
- **codex 端到端**：`codex exec` 调 `paper_search` + `paper_get` 答出《Attention Is All You Need》
  并给出 p.1 / p.2 引文。
- **脚本化**：只读 **37/37**、带写 **50/50**，`EXIT=0`；语料 30 → 31 → **30**；全量 pytest `EXIT=0`；
  三端一致性 `problems=0`（30 live / 2302 块，孤儿对象与孤儿文档均为 0）。
- **未验证**：Claude Code（本机未安装）与自研 harness 的接入片段；SSRF 闸残留 DNS rebinding 风险。
  **未做**：速率限制，以及四个细化项（审计字段 / 错误码 / 预算翻页 / 作业等待语义）—— 见契约 第 12 节。

## [0.2.0] - 2026-10-01

检索质量收口 + 原生融合后端定档 + 精排轻量化。本版的核心变化是**默认检索路径换了实现**，
但对外契约（请求/响应字段、`total`/`candidates`/evidence 规则）保持一致。

### Added

- **原生 hybrid 检索后端**：`mode=hybrid` 现在由 OpenSearch 侧一次请求完成两路融合并把候选折叠成**论文**
  （每篇附带若干证据块），取代此前「两条查询 + 应用内融合 + 应用内聚合」。它已是**默认**实现，
  请求体 `backend: "python"` 可逐次切回旧实现，响应回显实际使用的后端。性能：同一批查询 p50 快 17.8%。
- **过滤面（facet）**：`facets=true` 时一次检索同时返回每个过滤键的可用取值
  （`venue` / `paper_type` / `year` / 三类索引词等），按**论文数**统计，与 `GET /api/papers` 的等价过滤计数一致。
- **精排模型可替换**：任意 ONNX 交叉编码器只要换两个环境变量即可上线（不需要改代码），
  便于按机器规格在中英质量/速度之间取舍。
- **评测报告对撞工具**：把同一批查询的两个后端路径逐查询配对，做 bootstrap 95% 置信区间对比，
  并给出「同深度指标」（消除「返回列表长短」对 Recall@10/NDCG@10 的天然偏袒）与 p50/p95 延迟。
- **评测旁路（Search Relevance Workbench）**：第二套独立工具链交叉验证检索结论。
- **OpenSearch 快照运维**：一条命令幂等创建快照仓库 + 定时快照策略，支持取基线快照与**恢复演练**
  （还原到临时索引、比对文档数后自动清理），不污染线上索引。
- 检索响应新增 `candidates`（实际喂进聚合的候选块数）、`backend`（实际使用的融合后端）、
  `facets`、`rewrite`（查询改写信息）字段。

### Changed

- **`total` 的口径**：从「候选池大小」改为**论文数真值**（独立聚合统计，失败只降级不影响检索），
  新增 `candidates` 承接旧数字，避免「为什么返回的论文比候选少」这类困惑。
- **精排默认档换成 int8 量化多语言交叉编码器**：单次 50 候选 13.8s → **3.2s**，精排自身内存 1742 → **824 MiB**；
  **代价是中文**：中文定标集 HR@1 0.800 → 0.700（英文 50 条持平）。内存/CPU 宽裕的机器可一行配置换回原档。
- **索引 `dynamic` 由 `true` 收紧为 `strict`**：写入未声明字段此前会静默变成全文可搜字段，现在直接报错。
  索引物理名更新为 `paper_chunks_v3`（别名 `paper_chunks_current` 不变，调用方无感）。
- **解析侧省钱开关默认关**：docling 的公式转 LaTeX（实测 5 页 5.9s → 39.2s，正文最坏 252s）默认关闭，
  需要时按部署打开；语义切块模式同样默认关闭。
- 工作目录与数据落位从 D: 盘迁到 C:（D: 盘已弃用），OpenSearch/MinIO/模型缓存目录一并迁移并逐字节核对。

- **新增 `scripts/repair_heuristic_authors.py`**：把上面那个规则缺口已经造成的落库结果按修好的
  规则重放一遍。默认 dry-run，`--apply` 才写库；只处理"当前作者声明来自弱来源、且有结构化备选"
  的论文，并且**两重证据门槛**——当前名单确实含形状不合法的项，且备选值本身干净（真机上见过
  内嵌值是 `msi`、而启发式那份是 14 个真名，硬修过去就是毁数据）。跑完在
  `logs/app/repair-heuristic-authors.json` 落一份报告，含"维持原判"与"需人工复核"两栏。

### Fixed

- 原生后端：**截断按论文计数**（此前按底层片段计数，`top_k=10` 可能只返回 3 篇，并切断某篇的证据）。
- 原生后端：**精排池按论文内的片段展开**（此前每篇只有融合赢家那一个片段进交叉编码器，
  导致「最佳片段不是融合赢家」的论文排不上去，`ndcg@1` 比旧实现低 0.10）。
- 超长章节标题不再让整篇论文导入失败（章节列放宽为长文本；超长标题降级为正文并记降级码，信息不丢）。
- 手动修正论文标识符后，论文主表里的镜像列与去重指纹现在会同步跟随（此前只写新行，可能继续指向被否定的旧值）。
- 三端一致性检查不再把「解析产物缓存」误报为孤儿对象（但在已删除论文上的同类对象仍算残留）。
- 索引名与配置默认值统一收口到 v3，修掉几处因历史重建遗留的指向漂移。
- 评测定标集按当前语料重写（60 条查询 / 142 条标注），并修正几处过期文档引用。

## [0.1.0] - 2026-09-29

首个可发布版本：论文知识服务的完整 MVP + P1 能力。

### Added

- 论文导入（URL / 单文件 / 多文件 / 服务器目录 / zip 压缩包），原件入对象存储、元数据入 PostgreSQL、
  切块带页码与章节、向量化后入 OpenSearch。
- 双解析后端：**docling**（主，含远端 docling-serve 部署）与 **pypdf**（降级），解析产物可缓存、可重放。
- 两种切块模式：定长（默认）与语义低谷切分。
- 检索：关键词（BM25，CJK bigram 分词）/ 语义（kNN）/ 混合（RRF），两阶段交叉编码器精排，
  论文级聚合与证据块回显，可选查询改写。
- 元数据三层模型（论文 / 来源记录 / 字段级账本）+ 标识符去重骨架 + 合并规则与手动修正、回滚。
- 运维：任务队列与阶段进度、失败归因、失败重试、上传准入与清理、三端一致性对账。
- 题录导入（IEEE raw / CSL-JSON / 通用 JSON）、解析后端真机验收脚本、量化评测闭环。
