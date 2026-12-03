# NetOps Agent — Context Engineering & Memory 详细设计

版本：v0.3 增量修订（2026-12-03，补充上下文压缩与父子回取契约）。依赖 02、03、04；本文件细化而非替换其核心架构。实施顺序：真实模型阶段 02A → 本文 02B → 04 GPU RAG。若 02A 尚未完成，先通过真实模型最小闭环；无 Key 时可以开发确定性功能，但真实验收不得标为通过。

依据：v0.3 原始设计文档与用户提供的第一阶段交付记录。新版仓库源码未随交付记录提供，本文类型名/字段为逻辑契约；Codex 必须先检查现有实现，优先复用，不重复建立 Repository、状态或配置。第一阶段报告所述 Python 3.12.16、PG14.24/pgvector0.8.1、LangGraph 1.2.24、单 Worker、同步持久化与版本固定均应保留，除非实际兼容性问题有记录。所有数值是初始配置，不是实测效果。

## 1. 范围与职责

Context 是一次模型调用的临时输入视图；Memory 是可恢复的信息来源；Knowledge 是版本化静态领域知识；Evidence 是有出处的本次观测。RAG 找知识，不替代 Evidence，不负责拼 Prompt。模型输出是推断，不能写作设备观测。既有七节点、五 Action、PendingObservation、Runtime 事务/恢复契约不变。不做独立 Memory 服务、Mem0/Zep、向量化聊天、跨用户记忆、自动经验写回、Skill Evolution、反思 Agent。

```mermaid
flowchart TD
    S[Checkpoint: State] --> C[Context Composer]
    M[Messages] --> C
    E[Evidence] --> C
    K[Knowledge / SOP Store] --> C
    T[Allowed Tool Registry] --> C
    C --> V[Select / Freshness / Dedup / Budget]
    V --> P[DecisionContext]
    P --> L[Model Adapter]
    L --> A[Validate Decision]
    A --> X[Existing action routing]
```

## 2. Memory：复用四种来源，不重复持久化

| 信息 | 唯一权威来源 | 读取策略 |
|---|---|---|
| Working memory | LangGraph Checkpoint | 当前 run 的目标、计划、假设、引用、预算、待观测与消费标记 |
| Conversation memory | messages | 当前 session/run 的初始报障、已消费反馈、近期诊断相关消息；独立进度/QA 不影响图 |
| Evidence memory | evidence / tool_calls | 当前 run 已接受观测，原始结果与来源保留 |
| Domain knowledge | 版本化文件、SOP Store、04 派生索引 | 静态知识按引用读取，不当作现场事实 |

不新增 memory 表，不使用 LangGraph Store 再保存相同历史，不在 checkpoint 存整份 Prompt/全量 messages/原始工具 JSON。若将来需要跨 Run 复诊，必须显式关联、标记历史且重新核查时效；本阶段不自动继承其他 Run 证据，也不检索历史案例。报告库仍保留用于用户回看。

Conversation selection：总是保留初始报障和目标、与当前行动相关的最后已消费用户反馈（必要时连同对应 request 的问题）、尚未解析的明确用户补充（仅经现有入口接收并固定到本轮）；其他最近诊断相关消息初始 4–6 条/受预算约束。按稳定消息序列或 created_at+id 排序；从 Run 当前已接受消息边界读取，不能把排队中未来反馈、其他 run 或进度/QA 旁路消息误作已消费输入。优先原文短消息，超长时按句/字段选取并引用消息 ID，不能静默删掉否定、数值、对象。用户可见历史始终完整存储。已结构化的观测不必重复注入整段对话；原文仍可按 ID 追溯。当前计划/假设/证据本身就是任务摘要，无需另一次 LLM 总结。只有在长期会话实测需要时再引入带来源的有界摘要；摘要为派生缓存、不是证据或恢复权威，本阶段不做。

## 3. 观测 Evidence 语义与生命周期

沿用 03 evidence 表及 tool_calls/messages。检查实际字段，优先用现有 JSONB value/metadata 扩充，查询/约束确需时才通过新增 Alembic revision 加列；不得改写首期迁移。逻辑契约：

| 字段 | 约束 |
|---|---|
| id, run_id, source_type, source_ref, source_item_key | 稳定身份与幂等唯一键沿用 Runtime；source_type 为 tool/human/derived 等，静态知识走 knowledge_refs |
| entity_id / target_ref | 明确设备、板、端口或链路；未知保留 null/UNKNOWN，不能默认同对象 |
| observation_type, value, unit | 类型化值；布尔 false/数值 0 不是缺失；no_signal 与仪表低于检测下限分开表示 |
| measurement_point, direction | 区分设备端口、ODF、线路及 TX/RX；只有经审核等价映射才可替代 |
| observed_at, collected_at, valid_until | UTC aware；真实测量时刻未知不可用收到消息时间冒充；时间来源及精度明确 |
| verification_status | 结构合法/未知/歧义/无效等沿用现有枚举；通过格式检查不等于现场真实性得到独立验证 |
| source excerpt / derived_from | 原始消息片段或工具记录引用；派生量需可复算，保留原值/原单位 |

来源约束：human 是用户声称的现场观测，tool 是接口实际返回；模型可以抽取，不可以编造字段。相对表达“刚刚”可以保存相对于消息接收时间的估计/区间和精度；无法可靠推定则 UNKNOWN。接口超时、脱管、无返回是查询失败/未知，不能解释为无告警或无光。工具查询成功但空列表仅在接口语义明确且范围完整时表示该范围无当前告警。告警发生时间和查询快照时间区分。不得把 `< -45 dBm` 当精确 -45 dBm；保留比较符与检测下限。

### 3.1 Freshness 与冲突

每次 compose 及执行前/终止校验时，用同一领域函数在当前时刻计算 `FRESH / STALE / UNKNOWN`，不依赖模型判断或定时更新数据库。历史观测保留，不覆盖，不因过期删除。状态与有效期分离：一个结构有效的证据可能已过期。时效只针对“当前事实”的使用；历史时间点上的事实仍有意义。

初始模拟 TTL（仅配置默认，非厂家标准）：当前告警/光功率/设备在线状态 120 秒；配置 600 秒；拓扑 900 秒。现场测量 1800 秒仅在有可信时间、匹配对象且无维修/拓扑变更时用于当前推理；现场历史记录保留。OTDR、物理检查也可能因维修改变；不能默认永久有效。优先沿用已审核工具 TTL/现有测试参数，调整须记录；由程序赋值，模型不得设 TTL。恢复后只刷新当前决策必需且可查的过期观测，不批量刷新所有历史工具。

对比同对象/观测种类/测量位置/方向/时间范围兼容的证据；显式冲突、来源不明、相互矛盾的值保留两个 ID 及时间，不做最后写入覆盖。不同时间变化可能是状态变化而非冲突；不同测量点不能直接比较。无审核阈值时不要自动判定微小数值差异为冲突。冲突判定范围只覆盖明确规则和显式矛盾，复杂冲突交 Planner 进一步验证；不能宣称自动识别所有冲突。维修或配置变更事件可使相关旧快照失效（本阶段仅显式反馈或已知事件，不自动推断）。

### 3.2 选择与复用

先限定 run 和可信目标（当前相关链路的两端可纳入，非简单单端口过滤）。优先：本轮新增证据、当前步骤所需、活跃假设的支持/反对证据、已发现的未解冲突、用于安全/终止规则的关键证据。其次最近的相关观测；历史只作为对照并标明时刻。逻辑重复通过稳定 ID 去重；不同时间同值不等于同条记录。相同查询参数且已有新鲜、范围一致的结果时，可复用；过期/变化/不同时间范围/强制验证时允许重新查询，新 action_id；崩溃重放则沿用原 action_id，不能与业务主动复查混淆。无进展检测不能简单按同名工具禁止重查。所有证据仍可由程序校验；本轮模型只看到允许使用的引用。若必须引用未注入的证据，应先将它回取或拒绝该决策，不让模型凭空引用。终止门禁读取原始证据再验，而非信任摘要。现阶段规则未正式审核，报告最高 SUSPECTED。

## 4. Context Composer 具体设计

只增强 agent/context.py，领域时效/冲突函数放 domain/evidence.py，消息和证据查询使用现有 storage 接口。若 token 计算逻辑明显增多再拆一个小 token_budget.py；不新增 ContextManager/MemoryManager。依赖由现有 graph assembly 注入。建议逻辑接口：

```python
async def compose(state: AgentState) -> DecisionContext: ...
# DecisionContext: messages（system/data 分离）, visible_evidence_ids,
# visible_knowledge_refs, allowed_tool_names, budget_usage, diagnostics
```

DecisionContext 是进程内临时对象，不进 checkpoint。`compose` 读取已有引用，不执行设备查询或隐式写入，不调用 LLM、不默认执行语义 RAG。语义检索由已接受 RETRIEVE Action 进入现有 retrieve 节点，结果写入版本化 knowledge_refs 后再回到 decide；initialize 可确定性精确匹配，模糊报障由 Planner 请求检索。避免每轮无条件检索。读取与渲染可测试分离。必要的观测抽取由 02A 已有适配器负责，compose 不再抽取一遍。

### 4.1 Prompt 固定顺序与信任边界

1. System：任务协议、只读限制、证据/SOP 规则、允许未知、结构化 Decision、终止约束、剩余执行预算。不可裁剪。系统内容来自受控 Prompt，不拼外部文档。
2. Incident/target：初始报障、已确认/未确认对象及当前目标；用户原文置于数据消息。
3. Working state：计划与依赖、当前步骤、候选根因、支持/反对引用、待观测与上次错误；保留已完成步骤的简洁摘要、必要依赖，不需要全量计划版本历史。
4. Observation: 本次新增/有效/历史/未知/冲突分别呈现，含 ID、对象、类型、值/单位、方向、位置、时间、来源及状态。静态知识另区。不要把 LLM 推断放进观察事实区。
5. Knowledge: 匹配的完整紧凑 SOP、检索文本单元及来源，区分适用与探索候选；草案/运维补充标明。
6. Tool Schema: 当前权限允许的相关工具；保留可发现性（必要只读通用工具如告警、拓扑、设备状态不因相关性筛选而不可达），完整参数 Schema 不截断；工具白名单是程序执行门禁，不靠 Prompt。
7. Relevant recent conversation/error: 必需反馈、最新错误及少量相关消息；不要重复初始报障。输出协议由模型适配器提供一次，不重复堆 schema。

所有文档、工具返回和自由文本均为不可信数据（可有注入指令）。使用结构化字段/明确边界，程序控制权限、查询范围、引用及终止。不能宣称分隔符可完全防止注入。原始响应过大时先结构化投影；重要数值、否定、异常项、冲突、范围完整性/截断标记不可丢失。禁止把隐藏模拟根因或评估标签暴露给模型。Trace 不保存密钥、全量私密 Prompt 或隐藏思维链。

### 4.2 SOP Context：完整图优先

程序始终访问完整 JSON。单个适用 SOP 预算允许时完整紧凑注入：仅移除明确展示/统计冗余，保留 meta/source、entry、步骤/操作/条件、to/to_sop、subflows、risk、NEXT 等特殊语义、回检、side_paths、verification、escalate。不要让 LLM 重新总结控制流；用确定性序列化并测试边与来源等价。跨 SOP 引用按 ID 回取，不无限递归展开。多个图或过长时保留所有节点标识、控制流边/条件、外部引用和终态的骨架，附当前及必要前后节点、子流程和风险说明；未展开的操作标记需 RETRIEVE 回取，不能直接执行或作为依据。不能表示完整最低必要流程时缩小诊断范围或请求明确目标，不截断必要条件。对 LOS `➔步骤4`、NBR_DOWN 跨 SOP、RLOS `4-B-1` ODF 实测等做回归用例。详细修复说明按 SOP MD 原文回取，草案不冒充厂家审核规范。

## 5. Token Budget：单轮输入与 Run 执行预算分开

模型上下文上限必须从实际 provider/model 配置或官方文档确认；不能假设所有模型支持 128K。初始 input_cap=12000 tokens（可配置），output_reserve=2048（按实际 Decision 大小调整），安全余量=1024（或模型窗口约 5%，取较大）。

`input_limit = min(input_cap, model_context_window - output_reserve - safety_margin)`。

计数覆盖 system、messages、角色/封装开销、结构化输出 schema 和 tool schema；使用匹配的 tokenizer 或 provider 的计数接口，无法精确时使用明确标记的保守估算并用实际 usage 校准，不能保证绝对 token 上限。未知上下文窗口须配置后启用真实模式，不能仅用字符数代替。发送前检查完整输入，provider context overflow 不盲目重复原请求。逻辑 decision/action 预算及实际调用计数沿用 02/03，恢复不重置。

初始软分配（input_limit 内，含系统开销）：系统/输出协议 15%，任务及计划 15%，Evidence 25%，SOP/文本知识 30%，工具 10%，近期历史 5%。按需借用空闲额度，不要求严格百分比，不因为某区超额直接截断。先为不可裁剪内容分配实际成本（协议、当前目标、关键证据和冲突、必要 SOP 条件与合法工具 schema、最后已接受关键反馈），再填充软配额。压缩顺序：去除重复对话/原始结果 → 删除低相关文本及陈旧非关键观测 → 缩短已完成步骤显示/减少探索候选 → 完整图转保留结构的视图并按需加载。最低必要内容仍超限：返回明确 ContextBudgetExceeded，缩小任务或安全地结束为未确认结果；不得硬裁安全规则、条件或数值。所有步骤用确定性函数，第一版不默认调用 LLM 摘要。

### 5.1 Context Compression：确定性、多级、预算驱动（本期实现）

压缩对象是本轮临时输入，不改变 messages、evidence、SOP、索引或 checkpoint 的权威记录。区分 Context Selection（选择哪些信息）、Context Compression（缩短所选信息的表示）和 Parent-Child Retrieval（检索粒度与回取粒度）；父文档完整回取并不等于无条件全文注入。默认不使用 LLM summarizer、LLMLingua 等额外模型，不做固定 token 截断。压缩优先保真、可逆回取和有界成本。

| 层级 | 方法 | 保留要求 |
|---|---|---|
| L0 常态选择 | Selective History + Evidence-aware Selection：当前 Run、目标、近期反馈、活跃假设、相关知识，去重 | 初始报障、已消费关键反馈、证据来源与冲突 |
| L1 确定性结构投影 | 工具原始 JSON 转类型化观测，已完成计划缩为 ID/目标/状态/证据引用，知识正文去展示冗余 | 数值、单位、对象、方向、时间、缺失/检测下限、否定及截断标记；不得改写事实 |
| L2 预算驱动裁减 | 按相关性/时效/必要性移除非关键历史、低相关父块、重复说明和探索候选；按完整单元删除，非字符截断 | 关键证据及冲突双方、必要条件、合法工具 schema、系统指令均硬保护 |
| L3 结构化按需加载 | SOP 全图转控制流骨架+当前/必要前后节点；长父 MD 返回安全主题/引用闭包的结构投影，保留已省略范围与可回取 ID | 不遗漏当前必要条件、分支、风险、来源、数值、表格语义；未展开部分不能假装已读或作为依据 |
| L4 安全兜底 | 最低必要上下文仍超限时 ContextBudgetExceeded，缩小范围、按需读取或安全结束 | 不降低必要证据要求，不擅自确认根因 |

触发：每次 compose 先执行 L0/L1（即使预算充足也避免重复原始记录）；计算完整模型输入的实际或保守估计 Token。超过 input_limit 或软额度且无剩余可借用时按 L2→L3 逐步减少，每次重新计算；仍超限走 L4。不按固定轮数定时压缩。优先选择整个父单元；仅在必要时按明确结构投影，记录实际可见 child/parent/section refs 与 omitted refs，保留可回取入口。对于条件依赖无法安全投影的父文档，保留完整最小流程或不注入该父块并明确限制；禁止让 LLM 把只命中的子块当成完整流程。不得使用 ranking_text 替代证据或原文。知识引用和观测引用分别校验；仅可见且适用的引用用于本轮决策，终止门禁再读取原始证据验证。

### 5.2 最小实现与可观测性

`context.py` 内使用少量纯函数（示意 `select_context`, `project_observations`, `compact_plan`, `pack_context`），由既有 compose 编排。用结构化 ContextUnit/等价现有数据结构记录 ref、类别、priority、mandatory、token cost 和投影内容；不必新增类层级。先构建硬保护单元，剩余额度按软配额与稳定排序填充；每次溢出按上述级别处理。所有排序与裁减在固定输入和时钟下确定，模型不可自行更改预算或 TTL。最小 diagnostics 记录压缩前后 token（估计或实测区分）、压缩级别、各区保留/省略引用数、触发原因、必要单元是否完整、构建耗时。压缩率 `1 - after/before` 仅在 before>0 时统计，before 是同一轮未压缩候选输入的计数而非历史总存储；不得将估计与实际 usage 混用。对照测试用相同模型、场景、预算和可用知识，记录 token、延迟、证据覆盖、错误引用与诊断结果；不只追求压缩率。可选 Rolling Summary/LLM 压缩仅当长对话实测需要时另做对照，输出须附来源并保留原文，不作为事实或恢复状态；本期不实现。

## 6. 与 Runtime、版本及前端的边界

不改 Job、interrupt、resume、消费标记及已验证的恢复逻辑。compose 不发布用户消息；从当前 checkpoint 和已固定的消息输入重建视图。时效会随恢复时间变化，这是有意行为；同一固定时刻和输入的选择/排序应稳定。工具结果、知识 refs、报告仍用已有稳定键。只读进度 API 不推进图、不调用模型/GPU。新增 context 策略或 Prompt/schema 的变更纳入现有 Run 版本清单；旧 Run 按当前实现的版本保护，不能静默用新版恢复，禁止为升级删除旧 checkpoint 或消息；可查看旧报告，明确新 Run 或按已有兼容机制继续。

最小观测指标沿用 run_events / trace：run/action/plan_version、context policy version、各区 estimated token 与实际 usage（区分）、入选/省略 refs、fresh/stale/unknown/conflict 数、budget reason、构建/模型耗时。不要每轮写整份 Prompt。前端继续现有三栏，仅增加证据来源、测量位置/时间、新鲜/过期/未知标记和可展开引用；无需独立 Memory 页面。

## 7. 实施与验收（02B）

先阅读现有 context、model、evidence、repo、observe、planner 及测试，确认 02A 实际状态，列最小改动清单。用受控时钟/fake model 验证；真实模型验证另列。无需 GPU 即可完成。

| 测试 | 预期 |
|---|---|
| 会话关闭/重启/恢复 | 原 Run/请求不变，已消费反馈可见，预算不重置 |
| 进度/QA 与其他 Run | 不污染正在运行的诊断；未接受消息不被读入 |
| 新鲜、过期、未知时间及负数/0/false/检测下限 | 保留值语义；过期只作历史，必要时刷新 |
| ODF vs 端口、双端、冲突 | 不错误替代；必要冲突两侧可见 |
| 重复查询/主动刷新 vs 崩溃重放 | 新鲜复用，过期合理新 action；原重放仍幂等 |
| 大工具结果/长会话 | Prompt 有界，数值和缺失/截断标记保留 |
| 父块回取与超预算 | 父块不重复，结构化投影可回溯，跳转/风险及必要证据不丢，最低必要超限安全退出 |
| 压缩分级与幂等读取 | L0/L1 常态执行，L2/L3 仅在预算需要时触发；原始记录不变，压缩前后及省略引用可追踪 |
| 多 SOP/跨 SOP/超预算 | 控制流完整，需回取的步骤标明，最低必要超限安全退出 |
| Prompt injection / 模型虚构引用 | 程序拒绝越权或未授权引用，不泄露隐藏根因 |
| 同样输入与固定时钟 | 选取、排序、预算结果稳定；无新增模型调用 |

做小规模对照：相同模型、场景、输入和预算，现有简单上下文 vs 新 composer；记录输入 token、LLM 调用、工具重复次数、路径/必要证据覆盖、未确认率、端到端诊断结果。若效果未提升如实报告。保留所有第一阶段测试、PG 集成、前端 build 及至少一次浏览器等待/恢复。不得因缺真实 Key 假称真实诊断验收。下一阶段按照 04 接入 GPU RAG，不在 02B 提前扩展 MCP/Memory 框架。
