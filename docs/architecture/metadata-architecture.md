# paperbox 元数据架构（多来源 / 通用格式 / 外部导入）

| 项 | 内容 |
|---|---|
| 状态 | 实现计划见 `.hermes/plans/2026-09-21_201622-metadata-discovery-storage.md`；验收脚本 `scripts/acceptance_metadata.py`（7 项全 PASS），实测数字见 `docs/progress/project.md` [#17](../progress/project.md#17-元数据架构多来源--通用格式--外部导入2026-09-21) |
| 适用对象 | 所有接触元数据、导入流水线、匹配/合并逻辑的开发与 Agent |
| 与其它文档的关系 | `.hermes/plans/2026-09-10_215600-paperbox-master-plan.md` 是需求权威；`AGENTS.md` 是协作规范（跨项目通用条文 + 本项目项目地图）；`docs/architecture/MVP-SPEC.md` 是接口摘要；**本文件是元数据架构的权威**（冲突时以本文件为准，并同步修订本文件） |
| 一句话 | **论文（papers）← 来源记录（paper_sources）← 字段声明（paper_field_provenance）**，标识符（paper_identifiers）作去重骨架，venue 与年份分离存储 |

---

## 1. 目标与约束

**已知约束（来自主人）**

1. 需支持 IEEE、arXiv 等多平台；**平台众多 → 不给每个平台定格式**，用通用格式；
2. DOI 是跨平台"论文身份证"，要重视；**部分论文没有 DOI → 必须有兜底**；
3. 已有 IEEE 批量获取元数据的方式 → 系统要支持**外部导入元数据并与已入库论文匹配**；
4. 论文**可能不止一个来源**（同一篇论文：IEEE 正式版 + arXiv 预印本 + 本地 PDF）；
5. venue 粒度 = **会议 + 年份分开存**，搜索"会议"或"会议+年份"都要能命中；
6. 作者只记名字即可；IEEE `article_number` 要存但归入标识符表。

**元数据后端约束**：不引入 Redis/Celery；API 应用 `--workers 1`，通过既有接口供独立 WebUI 和 Agent 使用；
不改动 `paper_chunks`/`ingestion_jobs`/`search_queries`/`authors` 的表结构；作者关联保存逐篇拼写与顺序，自动质量审计和同步任务使用独立表；零新增 Python 运行依赖。

---

## 2. 设计原则（借鉴 Zotero 的什么、不借鉴什么）

**借鉴**

| Zotero 的做法 | 本项目的落地 |
|---|---|
| 发现分层：本地内嵌 → 通用网页元数据 → 标识符解析 → 站点专用抓取 → 模糊反查 → 外部导入 | 同顺序分层（[#5](#5-发现分层)），但**不做站点专用抓取**（脆且维护成本高）；外部导入是正式通道 |
| 通用 schema + 自由扩展袋（`extra`）承载平台特有 ID | `paper_identifiers`（结构化，比无结构 `extra` 更强）+ `paper_sources.raw`（原样快照） |
| 主键是本地 key，**标识符只是字段** | `papers.id`（UUID）是主键；DOI/arXiv/IEEE 号都在 `paper_identifiers` |
| 去重/合并是交互式的（候选 + 字段级挑选） | 无 UI → 用"自动只填空 + 待复核清单 + 可回滚"等价替代（[#8](#8-合并规则-r2不引入来源权威性排序)、[#9](#9-字段级-provenance-与手动更新)） |
| 交换格式用 CSL-JSON | 导入/导出接受 CSL-JSON（同时支持 IEEE raw JSON 与本项目通用 JSON） |

**不借鉴 / 做得更好**

- 不做站点专用 translator（IEEE Xplore 之类）；平台接入一律走 API（[#14](#14-未做)）。
- **字段级 provenance**：Zotero 基本没有，本项目把"哪个字段、来自哪个来源、何时、置信度、是否被覆盖"全记下来（[#9](#9-字段级-provenance-与手动更新)），这是无 UI 情况下唯一的事后可解释手段。

**三层模型（核心）**

```
papers（论文实体）──1:N── paper_sources（来源记录）──1:N── paper_field_provenance（字段声明）
   │                          └── raw JSONB（来源原样）
   ├──1:N── paper_identifiers（合并后的规范标识符；唯一约束骨架）
   ├──1:N── paper_files（原件；is_primary 决定哪份入库）
   ├──N:M── paper_tags（papers_tags.kind 区分索引词类别）
   ├──N:M── authors（paper_authors.author_order 保序）
   └──N:1── venues ──1:N── venue_editions（年份/地点/日期）
```

**为什么这么分**：`papers` 上的列是**物化的当前值**（供检索与过滤，快），真相与历史在 provenance；
多来源不会把 `papers` 撑成"每来源一组列"，也不会因为合并而丢掉"另一个来源说什么"。

---

## 3. 数据模型

### 3.1 `paper_sources`（新增）

**作用**：记录"这篇论文被哪些来源描述过"；**未匹配上的来源也先落这里**（元数据先到、PDF 后到的场景）。

| 列 | 说明 |
|---|---|
| `id` | UUID 主键 |
| `paper_id` | FK papers，**可空**（NULL = 尚未匹配） |
| `source_type` | `ieee_api` / `arxiv_api` / `crossref` / `pdf_embedded` / `pdf_heuristic` / `import_file` / `manual` |
| `source_ref` | 来源内稳定标识：`doi:…` / `arxiv:…` / `ieee:7065247` / `file:<path>:<sha256>` / `paper:<id>:heuristic` |
| `content_type` | 来源自报类型：journal / conference / preprint / early_access / standard / unknown |
| `raw` | **JSONB，来源原始记录原样**（IEEE 的 article 对象、arXiv Atom entry、CSL-JSON 条目） |
| `match_status` | `matched` / `pending` / `ambiguous` / `rejected` |
| `match_method` / `match_confidence` | 匹配依据与置信度 |
| `fetched_at` / `imported_at` / `importer` | 来源侧时间 / 入库时间 / 导入者标识 |

**约束**：`UNIQUE(source_type, source_ref)` → **幂等**（同一条来源记录重复导入不产生第二行）。
**为什么存 raw**：将来解析逻辑改了可以**重放**，不用重新抓/重新消耗 API 额度。

### 3.2 `paper_identifiers`（新增）

**作用**：合并后的规范标识符集合；**匹配与去重的骨架**；`papers.fingerprint` 的来源。

| 列 | 说明 |
|---|---|
| `paper_id` | FK papers（非空） |
| `scheme` | `doi` / `arxiv` / `ieee_article_number` / `isbn` / `pmid` / `openalex` / `semantic_scholar` / `url` / `sha256`；ISSN 是期刊/会议系列属性，只存 `venues.issn` |
| `value` / `normalized_value` | 原样 + 规范化（复用 `paper_service.normalize_doi` / `normalize_arxiv_id`） |
| `first_source_id` | FK paper_sources（谁最先带来它） |
| `is_primary` | 决定 `papers.fingerprint`（按 `DOI > arXiv > 标题+首作者+年 > sha256`） |

**约束**：`UNIQUE(paper_id, scheme, normalized_value)`；
**`UNIQUE(scheme, normalized_value) WHERE paper_id IS NOT NULL`** ← 一个标识符只属于一篇论文（去重底线）。
多来源声明同一 DOI 时这里只有一行，各来源的主张在 provenance（`field='identifier:doi'`）→ **不需要第三张关联表**。
删除论文时其 `paper_identifiers` 行被物理删除，以释放被占用的标识符（否则墓碑会永久占住 DOI；与 `papers.fingerprint` 的"删除即释放"一致）。

### 3.3 `paper_field_provenance`（新增）

**作用**：字段级账本——谁写的、何时、置信度、是否当前生效、被谁覆盖过。

| 列 | 说明 |
|---|---|
| `field` | `title` / `abstract` / `year` / `venue` / `volume` / `issue` / `pages` / `authors` / `publication_date` / `paper_type` / `identifier:doi` / `tag:ieee_terms` … |
| `value` | JSONB（标量或结构：作者列表、标识符） |
| `source_id` | FK paper_sources（NULL = 系统/人工） |
| `confidence` / `decided_by` | 置信度 / `initial` \| `structured_override` \| `manual` \| `dismissed`（谁定的这个值、或谁裁决的分歧） |
| `decided_at` / `decision_at` | 声明**写入账本**的时刻（`server_default`，渲染账本时间用它）/ 人类**裁决**它的时刻（`NULL` = 没裁决过） |
| `is_current` | 该字段当前生效值 |

**约束**：`UNIQUE(paper_id, field) WHERE is_current`（每字段一个当前值）；**历史行永不删除**（回滚 = 把历史行置回 `is_current=true`）。

### 3.4 `venue_editions`（新增）+ `venues`（复用）

- `venues`：会议/期刊**实体**（`name` / `normalized_name` / `kind`（已有列）/ `publisher` / **`issn`（新增）**）——**不含年份**。
- `venue_editions`：`venue_id` + `year` + `location`（IEEE `conference_location`）+ `dates`（`conference_dates`）+ `publication_number` + `is_number`，`UNIQUE(venue_id, year)`。
- `papers` 侧：`venue_id`（已有）+ `venue_edition_id` + `venue_year`（冗余，供快速过滤）。

**检索语义**：搜"会议"→ 命中 `venues.name`；搜"会议 + 年份"→ `venue_id + venue_year`（或 edition）；**绝不把"会议 2015"拼成一个词条**。

### 3.5 `papers`（改造）

| 变化 | 说明 |
|---|---|
| 新增列 | `volume` / `issue` / `pages`（"631-635"）/ `publication_date`（IEEE 只给到月）/ `paper_type`（journal/conference/preprint/early_access/standard）/ `venue_edition_id` / `venue_year` |
| 新增状态 | **`AWAITING_FILE`**（元数据先到、等 PDF 的壳论文） |
| 保留 | `doi` / `arxiv_id` 作为主标识符的**便捷镜像**；`fingerprint` 语义不变（部分唯一索引）；`external_id` 是死列，暂不清理 |

### 3.6 `paper_files`（改造）

| 变化 | 说明 |
|---|---|
| 新增列 | `source_id`（该 PDF 由哪个来源带来）、**`is_primary`**（唯一入库的那份） |
| kind 取值 | `original` / `arxiv_pdf` / `published_pdf` / `supplement` |
| 约束 | `UNIQUE(paper_id) WHERE is_primary AND deleted_at IS NULL` |

### 3.7 标签与作者

- `papers_tags` 加 `kind ∈ {ieee_terms, author_terms, dynamic_index_terms, source_tag}`：
  IEEE 的三类索引词（官方主题词 / 作者关键词 / 系统扩展词）得以区分与过滤；将来 arXiv categories 或自定义标签共用同一结构。
- `authors` 复用归一化字典；`paper_authors` 写 `display_name` 保存每篇实际拼写和 `author_order` 保序，同名作者不按字典 ID 去重；
  `orcid` / `affiliation` 保留空列**不填**（IEEE 的作者 ID 与机构只留在 `paper_sources.raw`）。

---

## 4. 存储位置与数据分层

| 数据 | 位置 | 理由 |
|---|---|---|
| 结构化元数据当前值、来源记录、provenance、标识符、venue/edition、标签 | **PostgreSQL** | 唯一事实源；需要唯一约束、索引、事务 |
| 来源原始快照 `raw` | **PG 的 JSONB 列** | 体量小（IEEE 一条 ≈8KB，1000 条 ≈8MB）、可用 `jsonb` 操作符查询、**不污染检索索引** |
| PDF 原件（多来源各一份） | **MinIO** | 二进制、大、需要流式与 sha256 去重 |
| 可检索文本 + 向量 + 过滤字段快照 | **OpenSearch** | chunk 保存用于过滤和展示的元数据快照；PostgreSQL 仍为元数据事实源，事务 outbox 驱动快照同步 |

---

## 5. 发现分层

| 层 | 机制 | 状态 |
|---|---|---|
| 1 | **PDF 内嵌元数据**（Info 字典 + XMP：`dc:title`、`prism:doi`…），零网络 | ✅ 做（`source_type='pdf_embedded'`） |
| 2 | 首页文本启发式（现有：字号判标题、作者块、摘要、年份、DOI/arXiv 正则） | ✅ 已有（`source_type='pdf_heuristic'`） |
| 2b | **文件名标识符提示**：`1706.03762__topic.pdf` 的主干给出 arXiv id | ✅ 做（`source_type='filename'`） |
| 3 | **外部导入**（IEEE 批量 JSON / CSL-JSON / 本项目通用 JSON） | ✅ 做（`import_file`） |
| 4 | DOI 内容协商（`Accept: application/vnd.citationstyles.csl+json`） | 未实现（`crossref`） |
| 5 | 平台 API：IEEE Xplore（`article_number`/`doi`）、arXiv API（Atom） | 未实现（`ieee_api` / `arxiv_api`） |
| 6 | 模糊反查（Crossref/OpenAlex 标题检索） | 未实现；**必须带置信度 + 复核** |
| 7 | 人工（单篇手动更新 / 人工归属） | ✅ 预留（`manual`） |

> 关键点：**网络层未实现，但存储模型已经为它们留好位置**——接入时只加一个 importer，不动表。

摄取时管道按 **1 → 2 → 2b** 的顺序跑（`app/workers/tasks.py::_backfill_metadata`，代码注释里称这三步为 layer 1/2/3）：
先读 PDF 自己的说法，再读首页，最后才看文件名。2b 是**最低权威**的一层，理由见 [#6](#6-标识符体系与兜底链) 与 [#8](#8-合并规则-r2不引入来源权威性排序)。

---

## 6. 标识符体系与兜底链

- `scheme` 是**开放枚举**（不是列）：接入新平台只加取值，不改表结构。
- 规范化：DOI（小写、去 `https://doi.org/` 前缀）、arXiv（去版本号）、ISSN（去连字符）等，复用 `paper_service` 已有函数。
- **兜底链**（无 DOI 时）：`DOI > arXiv > 规范化标题 + 首作者 + 年 > 文件 sha256`——这条链存在于 `papers.fingerprint`，输入是 `paper_identifiers` 的主标识符。
- 标识符变更（如导入带来 DOI）→ **指纹升级**，复用既有 `_upgrade_fingerprint` 路径（含 reindex 的 `dedupe=False` 守卫）。
- **文件名给的 id 是最低一档证据**：只在论文还不知道任何 arXiv id 时补空，而且**当这个 id 已属于另一篇活论文时直接丢弃**（不写声明、不写来源行）——
  标识符表本来就会拒绝挂载（`uq` 约束），但声明会被留下来，形成"论文声称自己持有某个不属于它的 id"，回滚时还会被写到 `papers.arxiv_id` 上。
  名称与身份表打架属于**查重信号**，交给五步匹配器（[#7](#7-匹配外部记录--已入库论文) 步 5），不属于元数据填充。

---

## 7. 匹配（外部记录 ↔ 已入库论文）

| 步 | 依据 | 置信度 | 结果 |
|---|---|---|---|
| 1 | 论文级 `scheme + normalized_value`（DOI / arXiv / IEEE article number）命中 `paper_identifiers`；ISSN 不参与论文身份匹配 | 结构化来源 1.0；弱/无来源 0.95 | 结构化命中可自动匹配；弱/无来源还需兼容标题或主文件名支持 |
| 2 | `paper_files.sha256` 命中 | 1.0 | 自动 `matched` |
| 3 | 严格完整 DOI 文件名命中，且候选唯一 | 0.95 | 自动 `matched`；PDF 标题可能损坏，不作为必要条件；并列或结构化 DOI 冲突则 `ambiguous` |
| 4 | DOI 文件名中的输入 IEEE article number + 规范化标题一致，且候选唯一 | 0.9 | 自动 `matched`；并列则 `ambiguous` |
| 5 | 规范化标题 + 首作者 + 年份（三者全中），且最高证据候选唯一 | 0.8 | 自动 `matched`；并列则 `ambiguous` |
| 6 | 仅标题命中 | 0.5 | `ambiguous`（进复核清单，**不自动挂**） |
| 7 | 文件名归一化相等 | 0.5 | `ambiguous` |
| 8 | 都没有 | — | 建**壳论文**（`AWAITING_FILE`）或记为 `unmatched`（`dry_run` 时只报告） |

复核与人工：`GET /api/metadata/review`（pending/ambiguous 来源 + 冲突字段）、`POST /api/metadata/sources/{id}/attach`（人工归属）。

历史壳清理：`scripts/reconcile_metadata_shells.py` 默认 dry-run；它用同一匹配器把唯一命中的来源重放到已有 PDF 论文，硬删除其余没有文件、chunk、作业的空壳。任何带文件、chunk 或 ingestion job 的异常 `AWAITING_FILE` 行都会跳过，不参与自动删除。

正向证据不能覆盖强冲突：主文件名不同 DOI、候选不同结构化 identifier、输入 identifier 分裂到不同论文，以及 DOI 命中但标题明显无关且无文件身份支持，均返回 `ambiguous` 并列出冲突原因。

---

## 8. 合并规则 R2（精确匹配后按来源级别覆盖）

外部记录只有在匹配器返回唯一且无强冲突的 `matched` 论文后才进入合并；`ambiguous` 只入复核队列，不能写论文字段。未命中的记录建立独立 `AWAITING_FILE` 壳论文，不会碰已有论文。

PDF 内嵌标识符与正文提取一样是内部证据，身份判断须有兼容标题或主文件名支持；不能单独否决安全匹配的外部纠正。外部确认和人工标识符仍可否决冲突归属。精确标题与年份匹配时，首作者兼容对应首字母/全名及重音变体；多个候选仍不自动挂接。完整匹配约束见[元数据层](08-metadata.md#44-证据匹配器match_record)。

来源级别从高到低为：

1. `manual`：人工值可强制覆盖。
2. 外部书目：`ieee_api` / `arxiv_api` / `crossref` / `import_file`。精确匹配后可覆盖 PDF 内嵌和弱抽取字段。
3. `pdf_embedded`：通用字段可覆盖弱来源，作者/摘要先执行 PDF 质量策略；不能覆盖外部书目元数据。
4. 弱来源：`pdf_heuristic` / `filename`，只填空，互相矛盾时保留现值。

外部同级来源实质分歧保留复核；不按摘要长度或作者数量选值。PDF 作者/摘要通过共享有效性与正文印证策略自动选择；证据不足保留现值或留空，候选只存历史。人工决定、外部来源保护、自动审计和可重试索引同步以[元数据层](08-metadata.md#43-合并规则-r2现状)为准。标题把两个 PDF 来源视为同级；内部未选值为 `archived`，格式等价为 `unchanged`。

覆盖是字段级替换：标量写回 `papers`；authors 重建顺序；identifier 替换同 scheme 并同步镜像列和指纹；`tag:<kind>` 只替换该 kind 的链接，不与旧值并存，也不影响其他 tag kind。被替换声明仍保留为 `is_current=false`，因此所有自动覆盖都可追溯、可回滚。

人工裁决有两个出口：`POST /api/papers/{id}/metadata/rollback` 采纳历史值，`POST /api/papers/{id}/metadata/conflicts/dismiss` 保留现值。两者都不删除声明，已裁决字段不再进入复核清单。

复核清单排除已由更高优先级现值解决的差异、仅格式差异以及内部提取差异；历史值及原始来源不删除。来源未知、外部同级实质分歧及外部历史值优先级高于现值时仍可复核。论文归属歧义继续使用来源 `match_status`，不增加元数据状态。格式比较、完整的复核口径和分页约束见 [元数据合并与复核](./08-metadata.md#43-合并规则-r2现状)。共享规则在 `metadata_policy.py`，合并和复核查询不各自维护优先级。

---

## 9. 字段级 provenance 与手动更新

| 端点 | 作用 |
|---|---|
| `GET /api/papers/{id}/metadata` | 当前值 + **每字段的来源与历史**（谁写的、何时、被谁覆盖、可回滚候选） |
| `PATCH /api/papers/{id}/metadata` | 手动设字段：建/复用 `source_type='manual'` 来源行，写 `decided_by='manual'` 的 provenance 并**强制覆盖**；标识符变更同步 `paper_identifiers` + 指纹升级 |
| `POST /api/papers/{id}/metadata/rollback` | `{"field": …, "provenance_id": …}` → 回滚该字段到指定历史主张 |
| `POST /api/metadata/apply`（可选批量） | 从报告文件批量应用人工决定（`mode:"overwrite"`, `fields:[…]`） |

**`manual` 是唯一不受 R2 约束的来源**（人工意志优先），但仍写 provenance，因此仍可回滚。
字段变更在同一事务登记 `metadata_index_updates`，后台自动同步 chunk 文档中的展示和过滤快照，失败保留任务重试。清空元数据也走该流程；无需重算向量。手动补偿使用 `scripts/refresh_index_metadata.py`，只有需要重新解析、切块或重算向量时才使用 `POST /api/papers/{id}/reindex`。完整同步契约见[元数据层](08-metadata.md#49-元数据如何传播到检索与读接口)。

---

## 10. 两种导入顺序

**A. PDF 先（现状）**：流水线建 paper（sha256 指纹 + 首页启发式）→ 之后导入元数据时按 [#7](#7-匹配外部记录--已入库论文) 匹配 → 挂 `paper_sources` + 合并 + 升级指纹。

**B. 元数据先（新增）**：
1. 导入匹配不到论文 → 建**壳论文**（`status='AWAITING_FILE'`，字段落库、`fingerprint` 取主标识符、**无 chunks 无文件**）；
2. PDF 到达 → 流水线**先找壳**（sha256 → 内嵌 DOI → arXiv → 标题+年+作者）→ 命中则**复用同一 `paper_id`**（不新建），把 PDF 挂成 `paper_files(kind='original', source_id=…)`，状态转 `PENDING` 继续跑；
3. 壳长期无 PDF：可查（`GET /api/papers?status=AWAITING_FILE`）、housekeeping 报告，**不自动删除**。

---

## 11. 主版本规则（多来源 PDF 只入库一份）

| 规则 | 内容 |
|---|---|
| 优先级 | `published_pdf`（正式发表版） > `original`（首个导入） > `arxiv_pdf`（预印本） |
| 非主版本 | 存 MinIO、`paper_files` 有行（`is_primary=false`、带 `source_id`）、可在 `GET /api/papers/{id}` 列出；**不解析、不进 chunks、不进 OpenSearch** |
| 首个版本 | 直接成为主版本，正常跑完流水线 |
| 更高优先级后到 | 主版本翻牌 → **触发 reindex**（重新 PARSING→INDEXING、替换 chunks、删旧文档 + bulk 重索引） |
| 更低优先级后到 | 只登记文件；作业以 `COMPLETED` + `payload["indexed"]=false, reason="non_primary_version"` 结束，**不触碰已有索引** |
| 主版本被删除 | 按同优先级从剩余文件重选并 reindex；无剩余文件 → 论文转 `FAILED` 并保留索引待人工处理 |

**落地要点**：流水线在 `STORED` 注册文件后**先决定主版本**，再决定是否继续 `PARSING`；
`_run_pipeline` 读的对象必须是**主版本文件**，而不是"本次刚上传的那份"。

---

## 12. IEEE 记录映射（用真实样例逐字段）

| IEEE 字段 | 落点 |
|---|---|
| `doi` | `paper_identifiers(scheme=doi, is_primary)` + `papers.doi` |
| `article_number` | `paper_identifiers(scheme=ieee_article_number)` |
| `issn` | `venues.issn`；同一 ISSN 可被多篇论文复用，不进入全局唯一的 `paper_identifiers` |
| `title` / `abstract` | `papers.title` / `papers.abstract`（+provenance） |
| `publication_year` / `publication_date` | `papers.year` / `papers.publication_date`（月精度）+ `venue_editions.year` |
| `publication_title` | `venues.name`；`kind` 由 `content_type` 推 |
| `content_type` | `papers.paper_type` + `paper_sources.content_type` |
| `volume` / `issue` / `start_page` / `end_page` | `papers.volume` / `.issue` / `.pages` |
| `authors[].full_name` + `author_order` | `authors` + `paper_authors(author_order)`（**机构与作者 ID 不写结构化列**） |
| `index_terms.{ieee_terms,author_terms,dynamic_index_terms}` | `paper_tags` + `papers_tags(kind=对应类别)` |
| `html_url` / `pdf_url` / `abstract_url` | `papers.url`（html_url 优先）+ 全部留 `raw` |
| `publication_number` / `is_number` | `venue_editions.publication_number` / `.is_number` |
| `conference_location` / `conference_dates` | `venue_editions.location` / `.dates` |
| `citing_paper_count` / `download_count` / `insert_date` / `license` / `rank` | **不入结构化列**，只留 `raw` |

**导入通道**：`POST /api/metadata/import`（multipart 文件或 JSON/JSONL 请求体，`dry_run` **默认 true**）+ `scripts/import_metadata.py`；dry-run 先用有界批量查询预取已导入来源并直接报告 `unchanged`（不加载 `raw`），其余记录在数据库 SAVEPOINT 内走与 apply 相同的逐条写入路径，整批完成后回滚，保证同一初始库状态下批内匹配决策和统计一致。
JSONL 每个非空行是一条论文对象；`load_payload` 解码为列表后，复用 JSON 的记录识别、匹配和写入流程。
文件后缀 `.jsonl` / `.ndjson` 或 JSONL 媒体类型用于明确指定逐行读取，单行文件也保留列表语义。
输入规则、媒体类型与错误处理统一见[JSONL 输入](08-metadata.md#jsonl-输入)。
记录格式自动识别：含 `articles`，或带有至少两个 IEEE 专有字段的文章对象 → IEEE raw；
数组含 `DOI`/`type` → CSL-JSON；否则本项目通用 JSON。

### 12.1 三种格式的字段清单（`app/services/metadata_import.py`）

| 格式 | 识别规则（`detect_format`） | 顶层形状 |
|---|---|---|
| `ieee_raw` | `articles` 数组，或文章对象带有至少两个 IEEE 专有字段 | `{"articles": [ {…}, … ]}`、单篇对象或文章数组 |
| `csl_json` | 数组里有元素带 `DOI` 或 `type` | `[ {…}, … ]` |
| `generic` | 其余（对象或数组都行） | `[ {…} ]` 或单个 `{…}` |

**`generic`（本项目通用格式）**：键就是 claim 字段名，值直接给。

- 直接字段：`title` `abstract` `year` `authors` `venue` `volume` `issue` `pages`
  `publication_date` `paper_type` `language` `url`
- 标识符：`identifier:doi` `identifier:arxiv` `identifier:ieee_article_number`
  （**只有这 3 个**走 generic 解析；`pmid`/`openalex`/`semantic_scholar` 等 scheme 只存在于
  `paper_identifiers` 侧，导入时要用 IEEE/CSL 形状或手动 PATCH）
- 标签：`tag:ieee_terms` `tag:author_terms` `tag:dynamic_index_terms` `tag:source_tag`
  （对应 `papers_tags.kind`）
- 别名（`_GENERIC_ALIASES`）：`doi`→`identifier:doi`、`arxiv_id`/`arxiv`→`identifier:arxiv`、`article_number`/`ieee_article_number`→`identifier:ieee_article_number`、`journal`/`conference`→`venue`、`type`/`content_type`→`paper_type`、`start_page`→`pages`、`keywords`→`tag:author_terms`、`tags`→`tag:source_tag`；顶层 `issn`（以及兼容读取的旧 `identifier:issn`）折叠进 venue 对象
- 值形状：`authors` 可以是数组，也可以是 `;` 分隔的字符串；`venue` 可以是字符串（等价
  `{"name": …}`）或对象 `{"name", "year", "content_type", "issn", "publisher", "location",
  "dates", "publication_number", "is_number"}`；`year` 可以是 `2021` / `"2021"` / `"2021-05"` /
  CSL 的 `date-parts`；`paper_type` 取 `journal|conference|preprint|early_access|standard`。
  空值（`null`/`""`/`[]`/`{}`）一律忽略。
- 匹配用元键（**不是** claim 字段）：`filename` `sha256` `path` —— 参与 `source_ref` 与
  文件名/摘要匹配，不会写进 `papers` 列。

**`ieee_raw`**：`doi` `arxiv_id` `article_number` `issn` `content_type` `title` `abstract`
`publication_year` `publication_date`（月精度→`YYYY-MM-01`）`authors[].full_name` + `author_order`
`publication_title`（→venue，`content_type` 推 kind）`volume` `issue` `start_page`/`end_page`（→`pages`）
`html_url`/`abstract_url`/`pdf_url`（→`url`，html 优先）
`index_terms.{ieee_terms,author_terms,dynamic_index_terms}` `conference_location` `conference_dates`
`publication_number` `is_number` `insert_date`/`fetched_at`/`retrieved_at`（→`fetched_at`）。
`content_type` 经 `venue_service.paper_type_for_content_type` 落 `papers.paper_type`。

**`csl_json`**：`DOI` `title` `abstract` `issued`/`published`（→`year`）
`author[].{family,given}` 或 `{literal}` 或字符串 `container-title`（→venue）`type`（→`paper_type`：
`article-journal`/`article-magazine`/`article`→journal，`paper-conference`/`proceedings-article`→conference，`posted-content`→preprint，`standard`→standard）`ISSN` `volume` `issue` `page`（→`pages`）`URL`
`keyword`（字符串按逗号切或数组 →`tag:author_terms`）。

**`source_ref`（去重身份，`_source_ref`）**：`DOI > arXiv > IEEE article_number > 文件(path+sha256)
> record:<sha256(record)[:32]>`；与 `UNIQUE(source_type, source_ref)` 配合，同一记录重复导入计入
`unchanged`，不产生第二行来源。每份记录原文逐字存进 `paper_sources.raw`。

**`source_type`（`metadata_sources.SOURCE_TYPES`）**：`ieee_api` `arxiv_api` `crossref`
`pdf_embedded` `pdf_heuristic` `import_file`（默认）`manual`；未知值 → 422。

---

## 13. 术语表

| 术语 | 含义 |
|---|---|
| 来源（source） | 一份元数据描述从哪来（IEEE API / arXiv API / PDF 内嵌 / 首页启发式 / 导入文件 / 人工） |
| 字段声明（field claim） | 某来源对某字段的一次主张（值 + 置信度 + 时间），存 `paper_field_provenance` |
| 主标识符 | `paper_identifiers.is_primary` 的那条，决定 `papers.fingerprint` |
| 壳论文（shell paper） | 只有元数据、还没有 PDF 的论文（`status='AWAITING_FILE'`） |
| 主版本（primary file） | 该论文唯一入库（解析/索引）的那份 PDF |
| R2 | 合并规则：先填空，再按来源级别覆盖；更低级别只存历史，同级实质分歧待复核 |

---

## 14. 未做

| 项 | 接入方式 |
|---|---|
| IEEE Xplore API | 用 `article_number`/`doi` 拉元数据（需 API key）→ `source_type='ieee_api'` |
| arXiv API | 用 arXiv id 拉 Atom → `arxiv_api` |
| DOI 内容协商 | `Accept: application/vnd.citationstyles.csl+json` → `crossref` |
| Crossref / OpenAlex 标题反查 | 无标识符时的模糊兜底，**必须带置信度 + 复核** |
| RIS / BibTeX 解析 | 只支持 IEEE raw JSON / CSL-JSON / 通用 JSON |
| venue 别名与消歧 | 只做 `normalize_text` 级归一化 |
