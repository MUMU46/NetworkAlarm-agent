# NetOps Agent — 领域知识、SOP 与 GPU Agentic RAG 统一设计

> v0.3 增量修订 · 2026-12-03。本文完整替代原 04-knowledge-sop-rag.md 与 04a-gpu-rag-implementation.md；04a 不再作为独立设计依据。关联：[总体架构](01-system-architecture.md)、[Harness](02-harness-kernel.md)、[Runtime](03-managed-runtime.md)、[Context](05-context-memory.md)。实施顺序：02A 真实模型基础验证 → 02B Context → 本文 GPU RAG 实施；离线索引测试不依赖真实 LLM Key。
>
> 依据原知识库 ZIP 中的实际 MD/JSON/索引及第一阶段交付记录；厂家 PDF 未随包提供，新版源码未独立审阅。字段和方法是逻辑契约，先检查现有代码再增量实现。参数是初始配置，非实测结果。

**核心方案：Domain-aware Hybrid Retrieval + Parent-Child Retrieval + SOP-aware Structured Navigation + Agent-driven Progressive Retrieval。** 普通 MD 为唯一默认混合检索语料；SOP MD 按 ID/章节回取；SOP JSON 完整保留及确定性导航。保持七节点、五 Action、单 Worker、PostgreSQL Job Queue 与同步 checkpoint。不引入第二套 RAG、FAISS、PageIndex 框架或独立 Memory/检索 Agent。

## 1. 原仓库的知识资产与执行机制

现有系统已经完成从手册知识到结构化控制流的转换，不应重新从 PDF 开始构建全部知识，也不应把所有 JSON 当普通文本进行向量切分。

```mermaid
flowchart TD
    A[设备告警性能参考手册] --> B[提取数据 / 生成知识 MD]
    B --> C[流程图 Draw.io]
    B --> D[详细 SOP Markdown]
    C -.构建与校验.-> D
    D --> E[sop_parser.py / sop_graph_build.py]
    E --> F[完整 SOP JSON]
    F --> G[alarm_index.json / 型号路由]
    G --> H[WizardEngine]
    H --> I[人工检查和选择分支]
```

以上是主要构建关系；OTN 与其他产品库的生成脚本存在差异，JSON 的直接解析来源是 SOP Markdown，而不是 Draw.io。

| 原有数据/代码 | 含义 | 新系统用途 |
|---|---|---|
| `02-告警处理/*.md` | 告警含义、影响、原因、处理步骤 | 主告警检索与引用 |
| `03-性能处理/*.md` | 指标定义、适用设备、异常处理 | 性能知识检索与引用 |
| `01-告警信号流/`、`04-附录/`（以实际库目录为准） | 信号流、关联、公共排查知识 | 完整主题/表格/小节检索 |
| `06-告警处理流程SOP/*.md` 等实际 SOP 目录 | 详细操作、风险、前置条件、回检及来源 | 按 ID/章节直接读取；已有 JSON 对应的 SOP MD 不进入 BM25/Dense/Rerank |
| `tools/sop_graph/`、`sop_graph_fw/`、`sop_graph_ct/`、`sop_graph_r800/` | 完整 SOP 步骤图及索引 | Structured SOP Store |
| `tools/sop_graph_expr/` | 表述改写相关缓存 | 不作为权威流程，不纳入正式 SOP 统计 |
| Draw.io | 可视化流程图 | 可选前端查看，不向量化 |
| `tools/kb_registry.py` | 产品库与型号解析 | 知识路由 |
| `tools/sop_wizard.py` | lookup、加载步骤图、解释分支/子流程、回检 | 薄适配、原流程基线 |
| `tools/sop_diagnose.py` | 告警关联、抑制、候选评分 | 初始根因假设先验 |
| `tools/sop_netops_extract.py` | 从流程提取网管操作 | 工具绑定设计依据，非真实 API 清单 |

原系统没有 Dense/Rerank 检索作为核心匹配机制。先提取/归一化告警码，调用告警关系规则进行候选排序，再按统一告警索引和设备型号选择 SOP。`sop_api.py` 的 `wizard_new` 与 `sop_wizard.py` 的 `lookup` 等是接入点。RLOS 有四个产品库的候选，不应仅根据同名告警选择操作规范。原 WizardEngine 将完整 JSON 加载到内存，由人工检查后选择分支；LLM 不负责全部图执行。

## 2. 实际文档案例与切分风险

### 2.1 OTN RLOS：同一知识的三个表示层次

| 文件 | 内容及用途 |
|---|---|
| `OTN告警性能知识库/02-告警处理/RLOS.md` | 手册衍生告警知识，frontmatter 含章节 6.265、源页码 455；含义为光接口无信号输入；可能原因包括门限、线路、衰耗、本端和对端设备故障；完整 8 步排查 |
| `OTN告警性能知识库/06-告警处理流程SOP/SOP-RLOS-光信号丢失告警处理.md` | 详细展开前置准备、操作位置、风险、具体流程、回检和升级；存在草案及运维补充来源标记 |
| `tools/sop_graph/SOP-RLOS-光信号丢失告警处理.json` | 控制流，包括 meta、entry、steps、subflows、escalate、verification、side_paths、stats；12 个 steps |

RLOS JSON 中 `4-B-1` 为对端 ODF 架发送光功率测试，位置为下站，来源 `[原文 步骤5]`。真实分支摘录（仅选取主要字段，不是完整节点）：

```json
{
  "id": "4-B-1",
  "title": "对端 ODF 架发送光功率测试",
  "position": ["下站"],
  "risk": false,
  "branches": [
    {"if": "对端发送光功率的实测情况", "yn": true, "to": ["NEXT"], "to_sop": []},
    {"if": "对端发送光功率正常", "to": ["4-B-4"], "to_sop": []},
    {"if": "无光功率或光功率过低", "to": ["4-B-2"], "to_sop": []}
  ]
}
```

`NEXT`、自然语言条件、回检和子流程语义仍需流程解释，不能把 JSON 当成已完全形式化、可独立执行的程序。网管端口功率也不能无条件替代 ODF 现场实测功率。`4-0` 门限检查同时包含只读查询及修改门限建议；本期只执行查询，真实写操作不开放。

### 2.2 LOS：MD 的跳步已经由 JSON 结构化

`OTN告警性能知识库/02-告警处理/LOS.md` 的步骤 3：本端 ODF 接收功率无或过低时“➔步骤4”；步骤 4：对端 ODF 发送功率无或过低时“➔步骤5”。如果按固定 512 Token 切分，召回跳转句而缺少目标步骤，就可能生成不完整排查计划。

对应 `tools/sop_graph/SOP-LOS-信号丢失告警处理.json`：

| 原始步骤 | JSON 对应节点 |
|---|---|
| 门限检查 | 4-A |
| 步骤3，本端 ODF 测试 | 4-B |
| 本端功率正常 | 4-B → 4-C |
| 本端无功率/过低，跳步骤4 | 4-B → 4-D |
| 对端发送功率正常 | 4-D → 4-E |
| 对端无功率/过低，跳步骤5 | 4-D → 4-E' |

```mermaid
flowchart TD
    B[4-B 本端 ODF 接收功率] -->|正常| C[4-C 本端排查]
    B -->|无功率或过低| D[4-D 对端 ODF 发送功率]
    D -->|正常| E[4-E 线路故障排查]
    D -->|无功率或过低| F[4-E' 机盘排查]
```

因此诊断流程以现有 JSON 的显式引用为主，原告警 MD 保留完整流程供知识解释与来源核对，不重新对全部 MD 编译跳步关系。

### 2.3 跨 SOP 引用与子流程

`tools/sop_graph/SOP-NBR_DOWN-邻居节点故障告警处理.json` 的 `4-1` 节点：

```json
{
  "id": "4-1",
  "title": "检查相连 OSC 通道",
  "branches": [
    {"if": "发现 OSC 通道问题", "to": [], "to_sop": ["SOP-OSC中断类告警处理"]},
    {"if": "正常/处理后仍存在", "to": ["4-2"], "to_sop": []}
  ]
}
```

跨 SOP 引用用稳定身份直接解析，保留父流程返回与回检语义，不能用相似度召回替代明确跳转。需处理同名 SOP、库范围、缺失引用、循环与递归深度；不盲目递归注入所有引用。旧 WizardEngine 的 `peek()` 可能改变内部状态，若使用其完整执行功能，不得假设是纯读取或直接序列化对象。

### 2.4 性能 MD 同样包含流程

`FonsWeaver告警性能知识库/03-性能处理/OOP.md` 包含光发送功率定义、特定系列手册来源、相关机盘和告警、数值及处理步骤；步骤2有“操作后……仍不正常，➔步骤3”。这些数值不能直接迁移到其他设备型号。该文件夹杂 PDF 页眉和折行；OTN RLOS.md 中也有“➔步\n骤5”一类断行。性能知识不是可以无条件随意切分的纯描述文本。

### 2.5 完整 SOP 的实际文件长度

从上传 ZIP 的四个正式 `tools/sop_graph*` 目录统计 `SOP-*.json`（按 UTF-8 解码字符长度，排除表达缓存及索引）：

| 库 | 数量 | 中位字符数 | 最大字符数 |
|---|---:|---:|---:|
| OTN | 218 | 3379.5 | 17796 |
| FonsWeaver | 235 | 3405 | 9584 |
| CiTRANS600 | 318 | 3063 | 11040 |
| CiTRANSR800 | 283 | 3407 | 9702 |
| 合计 | 1054 | — | — |

字符数不是 Token 数。大部分 SOP 可优先采用完整紧凑注入，实际预算按锁定模型 tokenizer 与上下文窗口决定。多 SOP 或大图不可无上限注入。

## 3. 统一知识架构与访问路径

```mermaid
flowchart TD
    Q[KnowledgeService request] --> R{知识访问类型}
    R -->|明确告警码及适用库| S[Existing exact index / exact MD]
    R -->|SOP ID / step / section| N[Structured SOP Store / direct SOP MD]
    R -->|模糊语义需求| F[Trusted metadata scope / ordinary MD only]
    F --> B[BM25]
    F --> D[BGE-M3 dense / pgvector]
    B --> U[RRF + dedup]
    D --> U
    U --> C[BGE reranker]
    C --> P[Parent lookup / reference closure]
    P --> K[Versioned KnowledgeRefs]
    S --> K
    N --> K
    K --> X[Context Composer]
```

不引入 Elasticsearch、FAISS 第二份向量库、Milvus、Neo4j、GraphRAG、独立检索 Agent、PageIndex 框架或 GPU 微服务。借鉴按需结构导航思想，由现有 Planner 选择读取目标，程序解析明确节点和章节引用；不新增 LLM 逐层树搜索，不把 SOP 控制流强行转换成文档树。仅在业务需要时调用 RETRIEVE，不每轮自动检索。initialize 保留现有精确匹配；模糊输入由 Planner 请求语义检索。明确告警命中后仍可主动检索补充知识。实时设备状态必须走工具。Context Composer 不执行搜索，只根据引用回取和组装。第一版 GPU RAG 用于诊断 Worker；独立知识 QA 若尚在 API 侧，保留现有精确/词法能力并明确标记，不让 API 再加载两套 GPU 模型，也不为此扩展 Job 类型；需要完整语义 QA 时另评估共用推理服务。

## 4. 语料白名单、清洗与父子索引

复用第 1–2 节的原始文档分类、索引和已存在的 SOPStore。首先枚举四库及实际网管故障知识目录，报告每类文件数量、长度分位数、解析失败、重复与缺失引用。不凭文件名猜库；严格使用 registry。原文件只读，清洗为派生索引数据：frontmatter、重复 PDF 页眉页脚、明显软换行（如 `➔步\n骤5`）、Obsidian 引用；保留数值、单位、代码、条件、风险、出处和表格。不要自动用 LLM 改写知识。

| 来源 | 索引文本 | 返回模型的知识单元 |
|---|---|---|
| 告警 MD、短性能 MD | 默认整篇（Child = Parent）+ 标题/代码/库 | 完整文档，及通过映射回取适用 SOP |
| 长信号流/附录等普通 MD（当前业务范围内） | 主题下的完整语义子块/表格/确定性索引视图 | 对应父主题、完整流程与必要引用闭包 |
| 已有对应 JSON 的 SOP MD | 不进入 BM25、Dense 或 Rerank；仅建立确定性的文档/章节引用映射 | 按库 + SOP ID + 章节/步骤引用回取完整相关原文 |
| 无对应 JSON 的 SOP MD（含独立网管故障 SOP） | 默认排除；未来明确扩展业务后单独评估是否按完整流程/章节纳入 | 若业务启用，保留完整流程和必要引用 |
| SOP JSON | 不进入 BM25、Dense 或 Rerank，不做节点向量化 | 原完整 JSON 或 05 的结构化视图 |
| Draw.io、表达缓存、索引 JSON | 不做文本检索 | 原用途 |

### 4.1 语料白名单与直接访问

默认混合检索语料仅包括当前业务支持的普通告警 MD、性能 MD、信号流和附录等普通知识 MD。先根据 registry、目录、文档类型及已有 SOP 映射分类，再生成索引；不能通过递归扫描所有 `.md` 文件直接入库。SOP 目录中的文件逐类识别，不能仅凭名称认定存在对应 JSON。已有 JSON 对应的 SOP MD 全部排除，即使有独有章节也不默认加入语义候选；排除不等于删除或禁止访问。没有 JSON 对应的 SOP MD 本阶段也默认排除。输出按类型的纳入/排除数量、原因和映射缺失报告；不强行使用全部知识资产。

普通 MD 负责发现告警、指标和公共排查知识，SOP JSON 负责完整流程、分支与引用导航，SOP MD 负责补充现场准备、详细操作、风险、回检和来源等 JSON 未必保留的内容。通过原有 alarm_index/registry 解析普通 MD 与 SOP 的关联；对 SOP MD 建立轻量的 `(library, sop_id, section_id)` → 原文路径/章节范围/哈希 映射（复用既有 manifest 或派生字典），不新建检索服务或数据库表。若步骤到章节映射不明确，按已验证章节或完整 SOP MD 回取，不猜测、不静默选同名跨库文档。直接回取也需遵守版本、适用性、出处和 Context Budget；保留草案及运维补充标记。SOP JSON、SOP MD 及映射仍计入来源知识版本保护，但不作为混合索引候选。

### 4.2 粒度与完整性

索引粒度与返回粒度不同。LOS 的步骤3→4→5必须能回到完整处理流程；长文本若无安全拆分边界，索引确定性的标题/原因/完整步骤片段（多视图可选）并映射同一父单元，返回完整流程或按结构显式回取，不按任意字符截断流程。RLOS、OOP、NBR_DOWN 等现有示例作为回归样本。对超过 embedding 或 reranker 输入长度的单元，在构建时生成有界 ranking_text；必要时按完整小节创建多个视图，均指向同一父单元；排序使用该视图，不把截断当完整内容。返回时按父知识单元去重，选择最优匹配视图，保留来源与实际覆盖范围。原文内容回取校验哈希，不将 ranking_text 用作权威原文。第一版优先少量自然单元，勿为所有 JSON 节点建向量。

### 4.3 Parent-Child Retrieval：子块检索、父块返回（正式契约）

父子检索仅用于普通 MD 语料，不用于 SOP JSON 或已排除的 SOP MD。Parent 是可独立理解的完整知识单元（短文档整篇、长文档完整主题/流程），Child 是可用于相关性评分的更小语义单元。父子关系不是 SOP 的条件控制流。短告警/性能 MD 默认 Child=Parent（单一检索视图），避免强制细切；长文档按标题/主题/完整表格/条件-操作单元切分。仅当整篇输入超过实际 tokenizer 预算或离线验证表明子块有益时进一步细分短文档。初始长文 Child 可参考 256–512 tokens、Parent 约 800–2000 tokens 的软目标，实际以语义边界、模型输入上限及完整性优先；不强制固定窗口或 overlap。单个原子流程超限时可用多个有界检索视图指向同一完整父流程，不截断控制流、不补造摘要。Child ranking_text 加入父标题、库、代码、章节路径等确定性元数据；来源正文与排序视图分离，均留哈希和范围。

```mermaid
flowchart LR
    Q[Query + trusted scope] --> B[BM25 child]
    Q --> D[Dense child]
    B --> R[RRF by child ID]
    D --> R
    R --> C[Rerank child views]
    C --> P[Group by parent ID]
    P --> L[Fetch parent and required references]
    L --> X[Context Composer]
```

父子关联由稳定 `(index_version, library, parent_id, child_id)` 表示；SOP 关联独立使用 SOPRef，不把 SOP JSON 当作普通 MD 的向量父块。BM25、Dense、RRF、Rerank 均以 Child/ranking view 为候选；融合后限制同一 Parent 的候选视图数（初始最多 2，参数可调），防止长文霸占重排预算。按父块聚合取其最高子块重排分数（无重排时取最高 RRF 分数），稳定 tie-break；保留命中 child_ids、原始排名、分数和来源锚点。TopK 指不同 Parent 数量，而非子块数量。一次回取每个 Parent，并解析必要的内部跳转/跨文档引用；缺失或不适用引用显式标记，不声称完整。父块可由索引派生正文或版本匹配的原文读取；不让 LLM 根据子块自行补齐正文。检索返回完整父块/引用，最终实际注入由 05 决定：不可安全放入时做结构化投影或按需回取，保留关键条件、风险、数值、来源，记录 omitted refs，不能静默硬截断。

具体回归：LOS 的跳步必须保留目标步骤；OOP 的条件及适用设备不能丢失；同一长附录多个 Child 命中只能产生一个 Parent 结果。短文默认整篇并不是两份重复索引。SOP MD 原文访问继续按库+SOP ID+章节进行，必要时完整回取；禁止让被排除的 SOP MD 通过子块、摘要或派生向量重新进入语义语料。

## 5. 数据 Schema、索引构建与版本

沿用 PostgreSQL SQLAlchemy/Alembic，在新增 revision 中创建最少两个逻辑表（若已有则复用）：

| 表 | 字段与用途 |
|---|---|
| knowledge_index_versions | index_version PK、source_knowledge_version、source_manifest_hash、embedding/reranker revision、embedding dimension、tokenizer/preprocessing/retrieval config hash、status BUILDING/READY/FAILED、counts、created_at |
| knowledge_units | index_version FK、unit_id、parent_id、library、kind、codes、device applicability、relative source_path、section/source_page、content_hash、body_text、ranking_text、sop_refs JSONB、embedding vector(1024)；PK(index_version, unit_id)；record_kind=parent/child/both |

视图 ID 由库+相对路径+结构锚点派生，索引版本/内容哈希区分修订；同名 RLOS 跨库绝不合并。同一 knowledge_units 表区分 parent/child/both；parent-only 行保存正文，无向量、不进入 BM25；child 行保存 ranking_text、embedding 和同版本 parent_id，正文不重复存储；both 行用于短文，parent_id 指向自身或按统一约定解析为自身，只索引一次。父引用必须在同版本/同库存在，验证无孤儿、无跨库映射、来源哈希一致；按实际 ORM 约定使用外键或构建时完整性校验。无需第三张父文档表。词法和向量查询均过滤 record_kind 为 child/both。`body_text` 是清洗派生文本，原文件仍权威；保留完整原文路径、哈希及章节边界，若来源不匹配不得静默继续。未知设备版本标明 unknown，不假设兼容。元数据过滤常用字段建 B-tree 索引。

离线 build CLI：扫描与清洗 → 固定完整 source manifest（包括普通 MD 白名单、排除策略、SOP JSON/MD 及直接引用映射的版本/哈希；仅对白名单生成混合索引）→ 生成单元与词法索引 → 批量 embedding → 校验 parent/child 数量、覆盖、维度/非零有限向量、父引用/哈希、样本检索 → 发布 READY。任何失败不发布部分索引。BM25 以 READY generation 的 DB 派生文本重建内存索引；可选持久化可校验派生缓存，不读不可信 pickle。构建/激活不是服务启动的隐式动作。初期由 CLI/配置显式指定 READY index_version，避免同时维护发布平台和 active 表。API/Worker 的版本一致性由现有版本清单与启动检查保证。

已有 Run 的 knowledge_version 含原知识/规则哈希；新语义索引新增 retrieval/index version（或在现有 run manifest 扩展），明确源知识哈希、embedding/reranker snapshot、分词词典、清洗和排序配置的身份。不要改变旧版本含义或删除旧 checkpoint。新 Run 固定索引版本；旧 Run 保留原 exact 模式/原 manifest 兼容时才续跑，否则沿用现有版本保护、明确新建 Run 或 RECOVERY_REQUIRED，不静默替换。已发布 generation 不可原地覆盖；重建用新版本。检索 refs 包含 index_version、parent_id、命中 child_ids、source hash、来源；读不到原版本则明确失败，不取最新版本代替。先完整重建，后续实测有必要才按 hash 增量 embedding。

## 6. 检索算法、路由及降级

统一 `KnowledgeService.search(request)`，保留现有 exact/SOP 接口；新增语义实现不新增 Action 类型。RETRIEVE 可表达语义查询、直接 SOP/step/section 读取等请求；具体字段复用现有协议，返回统一的版本化 KnowledgeRef，并记录实际访问路径（exact / hybrid / structured / direct_section）。Request 的 query、kind、scope_hint 来自 Planner，可信设备型号/库、版本、当前目标由程序注入，不接受模型扩大已确认范围。显式 SOP ID/步骤/跨引用用直接读取；详细操作、现场准备、风险或回检说明通过适用 SOP 的 MD 章节直接回取，无须 BM25、Embedding 或 Rerank；精确告警码及设备唯一命中走原索引，无 embedding/rerank。型号不明返回适用候选（仅探索），查询工具或人工确认；已确认型号严格过滤，通用知识只有适用性明确才可作为操作依据。缺结果不以错误型号替代。Scope 在 BM25、Dense 和 rerank 前一致执行。

BM25：jieba 中文分词 + 专业词典，大小写归一化用于索引但保留原文代码；RLOS、RLOF、LASER_OFF、CiTRANS600 等作为完整 token，数字与单位保留。建议使用 rank-bm25 或现有等价实现；一次加载 READY corpus、缓存 tokenization/库内索引，按当前范围筛选有效候选。过滤语义须在取 TopK 前执行，不能全局 TopK 后丢掉不适用候选。无词项匹配不作为零分补位；稳定 tie-break by unit_id。无需为小语料自研搜索引擎，候选范围内 BM25 统计方式固定并写入索引配置。

Dense：BGE-M3 输出归一化 float 向量，存 PostgreSQL vector(1024)；query 和 doc 使用同一 revision、预处理/归一化配置。余弦距离 `<=>`，先精确扫描加 metadata filter，暂不加 HNSW。示意 SQL（绑定参数、过滤条件按实际 Schema）：

```sql
SELECT unit_id, embedding <=> :query_vector AS distance
FROM knowledge_units
WHERE index_version = :version AND library = :library
  AND record_kind IN ('child', 'both')
  AND embedding IS NOT NULL
ORDER BY distance, unit_id LIMIT :k;
```

pgvector 默认精确近邻搜索；本语料规模先 `EXPLAIN ANALYZE` 实测，只有瓶颈才添加 HNSW/调参，不能把无 ANN 描述成低级实现。官方参考：https://github.com/pgvector/pgvector/tree/v0.8.1 。

Hybrid：BM25 Top20 + Dense Top20，按稳定 child unit_id 去重，RRF=sum(1/(60+rank))，rank 从1起，未出现在列表贡献0。融合排序后先按父块限制子块候选（初始最多2），选最多20个 child，cross-encoder 对 (query, ranking_text) 批量评分，再按第4.3节聚合并返回 Top3–5 个去重后的父知识单元；尽量保留必要关联 SOP，具体注入数量由 Context 控制。相关性分数不作为根因概率，不做未经验证的固定置信度阈值。多个 ranking view 不应占满候选列表，执行前述同父限制；记录候选与父粒度供评估。稳定同分次序。Rerank 前根据实际 tokenizer 的 query+doc+special tokens 上限检查，使用有界视图、记录覆盖范围，禁止无告知截断流程。检索链路返回结构化 refs 和 scores，不拼 Prompt。

### 6.1 失败与降级

建议新 Run 显式固定模式 exact / bm25 / dense / hybrid / hybrid_rerank（也用于消融）；不启用的模块不加载。生产演示 hybrid_rerank 默认要求 READY 索引和模型可用。可在同一 Run 的已固定策略允许临时故障降级（例如 rerank 失败使用 RRF、dense 失败使用 BM25），每次记录实际分支、错误、候选和 degraded 标识；禁止默默将模式切成假模型或将失败当空知识。若所需索引/模型版本缺失、不兼容或所有渠道失败，则明确不可用/澄清/升级，不能返回不适用 SOP。需要严格比较的 benchmark 禁止降级或单列失败。真实无匹配与失败必须分开。原有 exact 模式仍可在不安装 GPU 依赖的环境运行。

## 7. Structured SOP Store 与直接导航

借鉴 PageIndex 的按需导航思想，但不引入其框架或额外的 LLM 树搜索；文档层级与 SOP 条件控制流不可混同。

完整 JSON 保留在版本化原文件中，按需读取、校验及只读缓存，无需独立图数据库。统一知识接口示意：

```python
class SOPStore:
    def lookup(self, alarm_code: str, library: str | None = None) -> list[SOPRef]: ...
    def get_sop(self, ref: SOPRef) -> SOPGraph: ...
    def get_step(self, ref: SOPRef, step_id: str) -> SOPStep: ...
    def resolve_reference(self, parent: SOPRef, reference: str) -> list[SOPRef]: ...
```

`SOPRef` 至少含 library、sop_id、knowledge_version/content_hash。复用原 `kb_registry`、`lookup`、加载与必要分支解释能力，检查节点、容器、`NEXT`、子流程、终态、回检和跨引用的实际语义。不要重新编译全量 SOP，也不要假设一个字符串条件就是已验证的布尔表达式。

在已有接口上增加 `get_sop_section(ref, section_id)`（或等价直接回取接口）与必要的邻接访问函数，复用既有 RETRIEVE 协议，不新增 Action。SOP MD 映射与哈希规则见第4节。

## 8. SOP 注入与诊断约束

**完整存储/完整加载与完整模型注入是三件不同的事。** 程序能够访问完整图，MVP Planner 优先注入单个适用完整紧凑图（省略仅展示/统计字段时不得损失控制流、来源、风险、操作及分支语义）。多个 SOP 或超预算时，采用带完整分支及引用的骨架、当前步骤与必要前置/后继/子流程，并提供直接读取接口；禁止截断字符串导致分支缺失。

| 阶段 | 上下文策略 |
|---|---|
| 初始规划 | 适用 SOP 的完整紧凑图 + 告警知识 + 初始观测 |
| 局部行动 | MVP 可继续使用完整紧凑图；有成本收益再采用当前节点、必要前置条件、合法分支、相关子流程与已完成证据 |
| 重新规划 | 根据新告警/新假设重新选择适用完整 SOP 或按预算恢复图骨架 |
| 生成修复方案 | 直接回取 SOP MD 中详细操作、风险、来源与回检，不将建议表示为已执行 |

SOP 是领域诊断知识与约束，不是全部任务的固定工作流。Agent 可依据新证据调整排查顺序、复用有效证据、选择其他 SOP；不得绕过明确适用的强制安全及必要验证。对重点 10–20 份 SOP 的必要条件、证据要求及工具绑定进行人工确认和少量结构化补充。对未绑定、歧义或未审核流程，降级为知识参考/人工排查，不声称全自动执行或形式化安全保证。

示例：RLOS 的 `4-B-1` 要求对端 ODF 实测。若已具备同端口、同方向、有效时间、正确测量位置且来源可信的现场观测，可以复用；否则通过 PendingObservation 请求用户现场反馈。若证据支持发送正常，可考虑 `4-B-4` 线路排查；若发送无或过低，考虑 `4-B-2`。不能因为向量检索得分高就选分支。程序验证设备、数据类型、时效、已明确的规则和权限，模型承担不能形式化的综合推理。

## 9. Conda、GPU、Embedding 与 Reranker

复用 netops-agent Conda/Python 3.12.16、现有 PG14.24 + pgvector0.8.1 用户级实例，不重建环境或修改 base/驱动/CUDA/daemon。第一阶段报告已找到完整 BGE-M3 快照；Codex 从实际 README 确认路径、revision、文件访问与完整性，复用原目录，不复制或重复下载。检查 BAAI/bge-reranker-v2-m3 缓存，确实缺失时仅下载该模型到用户级缓存（固定 revision）。不硬编码路径，不提交权重或密钥。

选择一套模型适配：建议 Sentence Transformers `SentenceTransformer` + `CrossEncoder`（已具备 dense 与重排，无需 FlagEmbedding 和 Sentence Transformers 同时作为业务依赖）；如现有环境实测 FlagEmbedding 更兼容，可用 BGEM3FlagModel/FlagReranker 替代，记录原因。两种方案不得混用产生不同 embedding 语义。BGE-M3 dense 输出 1024 维，模型卡标明最大序列长度 8192；不意味着检索或 rerank 必须使用最大长度。按实际 tokenizer 与配置测量，避免静默截断。只用 dense，BM25 做独立词法分支，不额外加入 BGE sparse/ColBERT。官方参考：https://huggingface.co/BAAI/bge-m3 与 https://huggingface.co/BAAI/bge-reranker-v2-m3 。

安装前检查 `nvidia-smi` 当前空闲显存/计算任务，选择用户授权使用的卡（不固定为 0，不抢占其他任务）；依据 PyTorch 官方安装选择器 https://pytorch.org/get-started/locally/ 和驱动兼容性确定 wheel，使用现有锁文件管理方式增量锁定 torch/transformers/sentence-transformers、pgvector Python、jieba、rank-bm25 等实际依赖。建议独立 rag 可选依赖组，基础 fake/exact 测试不强制安装 GPU 依赖；保留已有依赖约束并跑 pip check 和全部回归。禁止无理由整体升级 LangGraph、checkpoint-postgres 或 psycopg。模型缓存完整后使用 local_files_only/离线模式；模型文件不完整须明确报错，不偷偷联网下载。无需 Docker GPU 支持。

建议配置（名称对齐现有 config）：

```dotenv
RAG_MODE=hybrid_rerank
EMBEDDING_MODEL=BAAI/bge-m3
EMBEDDING_MODEL_PATH=
RERANKER_MODEL=BAAI/bge-reranker-v2-m3
RERANKER_MODEL_PATH=
INFERENCE_DEVICE=cuda
CUDA_VISIBLE_DEVICES=  # 实际使用时由用户/部署指定，不用空值启动 CUDA
MODEL_USE_FP16=true
EMBEDDING_BATCH_SIZE=8
RERANK_BATCH_SIZE=4
EMBEDDING_MAX_LENGTH=2048
RERANK_MAX_LENGTH=1024
RAG_LOCAL_FILES_ONLY=true
```

GPU 编号是进程可见编号，CUDA_VISIBLE_DEVICES 指定单个物理卡后进程通常使用 cuda:0；环境变量需在 import torch 前生效。CPU 模式使用 FP32 等实际支持 dtype。使用 eval/inference_mode，批量推理、按进程惰性加载一次、初始化锁；阻塞推理放入有界线程执行或现有隔离机制，不能阻塞 asyncio 事件循环。单 Worker 不新增复杂并行；线程 timeout 不表示底层 CUDA 已取消，超时后不可无限启动新推理，必要时停止该 Worker 并走现有恢复。索引 CLI 与 Worker 不同时加载模型占同一块卡，构建时先停止本项目 Worker 或明确资源隔离。OOM 可一次有界减 batch，仍失败按明确错误处理；不默默切其他 GPU。记录 GPU/CPU、模型 revision、dtype、实际 batch/长度、峰值显存、cold/warm latency；不得预报吞吐指标。参考 PyTorch 官方 CUDA 语义及模型库实际版本测试。

## 10. 最小模块与接口边界

```text
src/netops/knowledge/
  schemas.py       # 复用并扩展 KnowledgeRef / request/result
  ingestion.py     # 清洗、结构单元、来源关联
  indexing.py      # CLI build/validate, manifest, 批量持久化
  retrieval.py     # BM25 / dense SQL / RRF / rerank
  models.py        # 两个惰性推理对象（若已有相应文件则复用）
  sop_store.py     # 已有，不重写；补充 SOP MD 章节映射与回取
  service.py       # 精确/语义路由入口
src/netops/agent/context.py  # 只回取及预算组装
```

KnowledgeService 返回 versioned parent refs、child hit metadata、SOP refs、路由/降级信息；Context Composer 按 05 实现选择与压缩，不在 retriever 内拼 Prompt。仅在外部依赖确需替换测试时定义小 Protocol（encode(texts)->vectors, score(pairs)->scores）；普通融合、清洗、元数据选择用函数。DB 访问使用现有 storage 约定，不能在 graph.py 写 SQL。不要另外创建 RAG graph、向量化服务层、任务调度平台或空目录。现有 retrieve 节点执行只读知识查询，结果为版本化引用；外部资源异常按现有重试/恢复契约，不修改 Checkpoint 内部表。检索重放不保证物理只调用一次，但引用版本固定，必要事件幂等记录，不引入独立向量任务队列。

## 11. 实施顺序、验收与评估

1. 先局部审阅已完成代码、README 模型缓存、版本清单、SOP/知识测试及现有 migrations；记录真实状态，确认 05 的上下文引用契约。
2. 安装可选检索依赖、检查模型快照；CPU/GPU 运行小样本 embedding 与 rerank，验证维度、有限值、长度及显存，确认原依赖回归。缺 GPU/网络权限如实记录；不动 base 或其他服务。
3. 实现离线 ingestion + index build CLI，真实 PostgreSQL 迁移并构建 READY generation，报告实际文档数量、分布、索引时间、错误及空间；不得自动清空业务数据或旧索引。
4. 实现 metadata routing + BM25/dense/RRF/rerank；先离线测试，之后接现有 retrieve/observe/decide 和 Context Composer。
5. UI 最小更新：工具/检索事件展示 actual route、知识来源、文档/步骤引用、降级状态；可展开查看，不建单独 RAG 管理后台。仍能通过原入口启动。

验收：新增语料白名单测试，断言已有 JSON 对应的 SOP MD（包括摘要/章节）和 SOP JSON 均不进入 BM25/Dense/Rerank，独立网管故障 SOP 默认排除；验证普通 MD 命中后可解析适用 SOP、直接回取完整 JSON/步骤及 SOP MD 中独有准备/风险/回检章节，直接访问不触发 GPU；测试同名跨库、缺失映射/章节、原文哈希及版本不符、结构导航不丢条件/分支，确保排除 SOP MD 不等于失去原文访问。已有语义索引如包含被排除的 SOP MD，必须构建新的 READY generation 并切换新 Run，不修改旧 generation 或旧 Run。

真实 GPU 模型不依赖 Fake embedding 来证明性能；fake/CPU 单测用于融合、路由、去重、边界。测试同码跨库、未知设备、精确命中不触发 GPU、词法代码区分、中文模糊报障、LOS 跳转、NBR_DOWN 跨引用、长文输入、空匹配/失败、源 hash 不一致、版本隔离、RAG 降级、重启及旧 Run 保护。原 24 项测试（及后续新增）保留，运行真实 PostgreSQL、前端 build 和完整浏览器诊断一次。

小型离线检索集：建议 40–60 条人工标注 query（实际数量记录），覆盖精确/模糊/跨型号/专业缩写/性能及流程问题；明确 gold unit_id / parent_id、适用库和相关性等级。参数调整使用 dev，保留独立 test，不把查询直接照抄金标准标题冒充泛化。对比 BM25、Dense、Hybrid、Hybrid+Rerank（相同 metadata filter、父子粒度），另做离线无过滤对照和结构回取对照；分别测 Recall@5/20、MRR@5、nDCG@5（有等级标注时）、不适用型号召回率、完整流程/引用覆盖、p50/p95 latency、显存与构建时间。精确通道单列，避免掩盖模糊检索效果。再以相同模型、相同模拟故障/人工反馈对比 exact-only 与 Agentic RAG，记录诊断结果、证据覆盖、工具次数、输入 tokens、成本与延迟；报告真实失败，不承诺必然提升。真实模型未配 Key 时只完成离线检索验收，端到端真实评估标记待完成。

交付 README 实际启动、索引构建/检查命令、模型配置路径（不含密钥）、实际版本和性能记录、已知限制。到此不扩展 MCP、长期记忆、Skill Evolution 或多 Worker。

新增父子检索验收：短文仅一个 both 视图；长文 Child 命中返回正确 Parent；同父多命中不重复正文或占满最终 TopK；未索引 Parent 不直接参与排序；跨版本/跨库/缺失 parent 拒绝；超预算时 05 保护跳转和关键数值。离线对照整篇/主题直接检索与子块检索+父块返回（同语料、模型、metadata、同父级 gold 与输出预算）；同时记录 child 级命中（有标注时）、parent Recall@K/MRR、引用完整性、实际注入 Token 和延迟。短文切分是否有益仅由实验决定，不预设父子模式必然优于整篇。

## 12. Context 与证据边界

Context Composer 按当前诊断目标、计划阶段和预算组装：系统约束、Incident/Plan/Hypotheses、有效 Evidence、相关知识单元与 SOP、允许工具。静态知识引用记录 document_id/path/section/step/version；实时证据记录 entity_id、source_ref、value/unit、observed_at/collected_at、有效期和验证状态。模型推断需引用来源，不作为客观观测写回。

历史案例检索为可选增强，案例只能辅助形成假设，不能取代本次现场或设备证据。恢复任务时对过期实时数据按需重查。外部文本及工具响应不得覆盖系统权限。

父文档不是最终 Prompt；具体上下文压缩、预算、SOP 结构化视图及证据保护以 05 为准。

## 13. 本期非目标

不重新生成全量 SOP、不构建通用 Skill Compiler、不做 Skill Evolution、不做 GraphRAG/Neo4j、不把 1054 个 SOP 变成 1054 个 LangGraph，不把静态知识召回量当作自动化覆盖量。先完成现有知识的正确访问和少量高质量自动诊断场景。真实厂家规范、授权与接口尚待确认，所有演示工具均优先在模拟环境中实现。
