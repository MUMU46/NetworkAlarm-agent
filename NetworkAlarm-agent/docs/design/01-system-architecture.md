# NetOps Agent — 系统总体架构

> v0.3 | 当前设计基线 | 前置：[产品需求](00-product-requirements.md) | 知识设计：[04-knowledge-sop-rag.md](04-knowledge-sop-rag.md)
>
> 本版替代 v0.1 中自研图执行器、双重 Checkpoint/Event Replay、复杂 Skill Compiler 和 Evolution 的方案。下文是目标设计，不是已实现功能。接口名称及参数为逻辑契约，详细签名及数据库迁移在专项设计中确定。

## 1. 目标与技术决策

项目定位为基于 LangGraph 的知识约束型动态诊断 Agent 与长周期人机协同 Runtime。以网络运维作为真实应用场景，重点建设决策 Harness、可靠执行及领域感知 RAG；不做通用 Agent 平台。保留原有知识资产和确定性诊断规则，新增系统独立组织。

| ADR | 决策 | 理由 |
|---|---|---|
| 01 | 单 Agent + Dynamic Planner-Executor + SOP 约束 | 多告警、未知根因、跨流程排查及动态观测需要自主规划；确定性控制保留 |
| 02 | LangGraph StateGraph + 官方 PostgreSQL Checkpointer | 复用图执行、中断恢复和状态持久化，不重复实现 Pregel、通用调度器或 Checkpoint |
| 03 | PostgreSQL + 轻量 Application Runtime | 业务任务、人工反馈、后台队列及执行治理；无需 Kafka/Redis |
| 04 | 文本 RAG + 完整 SOP Store | 文档召回与结构化流程访问分开，保留分支、跨 SOP 引用及来源 |
| 05 | 类型化顺序计划 | 有步骤身份、依赖及版本，先不开发通用 DAG 调度或多 Agent |
| 06 | 原生工具与 MCP 接入统一 Gateway | 工具执行、安全和诊断策略分离；真实设备默认只读 |
| 07 | 模块化单体 API + 独立 Worker + Simulator | 明确进程边界，避免不必要微服务 |
| 08 | 可复现评估与 Trace | 证明诊断价值、检索质量和恢复可靠性；不做 Skill Evolution、复杂 Control Plane |

## 2. 原仓库复用与迁移

原仓库 README 统计 692 个统一告警代码、1054 份 SOP，覆盖 OTN、FonsWeaver、CiTRANS600、CiTRANSR800。旧系统是知识库 + 确定性向导，非自主工具调用 Agent。旧代码仅在实际接入模块时进行局部分析，不要求再次做全面源码审计。

| 资产 | 新系统处理 |
|---|---|
| `tools/kb_registry.py`、`alarm_index.json` | 复用知识库与设备型号匹配、告警精确索引 |
| `tools/sop_diagnose.py` | 告警抑制及启发式候选根告警评分，作为初始假设先验，不作为最终根因 |
| `tools/sop_wizard.py` | 复用 lookup、load、分支选项及必要解释逻辑；完整 WizardEngine 保留为基线/选择性适配，不成为整个 Agent 执行中心 |
| `tools/sop_parser.py`、`sop_graph_build.py` | 维护已有知识到步骤图转换，不重写 |
| `tools/sop_netops_extract.py` | 参考操作清单设计工具绑定；清单不等于已存在 API |
| `tools/sop_assistant.py` | 选择性复用告警归一化、实体提取；新建轻量 Model Adapter |
| `tools/sop_api.py`、`sop_web.py` | 旧系统独立保留，不继承进程内 `_SESSIONS` 或全局锁 |
| `tools/sop_audit.py`、`sop_invariants.py`、`sop_expr.py` | 复用领域结构和文本校验，新增行为/可靠性评估 |
| 四类知识库、旧 `skills/` | 保留原目录与原文；不自动演化权威 SOP |

## 3. 总体架构

```mermaid
flowchart TD
    UI[React 诊断工作台] --> API[FastAPI / Application Service]
    API --> IR[Intent Router]
    IR --> QS[知识咨询 / 进度查询]
    IR --> RT[Application Runtime]
    RT --> WK[Job Worker]
    WK --> AG[Agent Harness / LangGraph StateGraph]
    AG --> MD[Model Adapter]
    AG --> CT[Context Composer]
    AG --> PL[Dynamic Planner / Action Validator]
    PL --> DM[NetOps Domain / Evidence Rules]
    AG --> TG[Tool Gateway]
    TG --> MC[MCP / Native Adapter]
    MC --> SIM[Network Simulator]
    AG --> HT[PendingObservation / Interrupt]
    HT --> RT
    CT --> KN[Knowledge Service]
    QS --> KN
    KN --> TX[Text RAG]
    KN --> SOP[Structured SOP Store]
    CT --> EV[Evidence Repository]
    RT --> DB[(PostgreSQL)]
    EV --> DB
    TX --> DB
    AG --> CP[LangGraph PostgreSQL Checkpointer]
    CP --> DB
    SOP --> FILES[原 SOP JSON / 索引 / MD]
    AG -.Trace.-> OBS[Observability / Evaluation]
    RT -.Trace.-> OBS
    TG -.Trace.-> OBS
```

`Application Runtime` 管理业务任务与执行权；`LangGraph` 管理图内部执行位置与状态；`Harness` 管理 Agent 行为；`Domain` 管理网络领域规则。Knowledge Service 对上提供统一访问接口，但内部两种知识访问方式不混同。

## 4. 核心模块及职责

| 模块 | 应负责 | 不应负责 |
|---|---|---|
| API/Application | Incident、Session、Message API；SSE/轮询；显式操作路由 | 直接执行长任务或绕过 Worker 推进图 |
| Agent Harness | 图节点、模型适配、规划、Action 校验、Context、预算与终止 | 自研 Checkpoint；实现数据库查询细节 |
| Application Runtime | Run/Job 生命周期、领取、恢复、重试、去重、并发控制 | 决定 RLOS 的具体诊断步骤 |
| Domain | 候选根因、证据规则、SOP 适用性及必要约束、修复计划验证 | 依赖 FastAPI、MCP SDK 或 LangGraph 内部实现 |
| Knowledge | 原文导入、精确匹配、混合检索、重排、流程引用解析 | 把相关性分数当根因概率 |
| Context & Evidence | 证据存取、来源/时效性、按诊断目标构建模型上下文 | 重复保存整份聊天或原始工具输出到图状态 |
| Tool Gateway | 工具注册、Schema、权限、超时、结果归一化、MCP Adapter | 让模型直接访问设备凭证或任意执行 |
| Simulator | 隐藏故障、设备/端口/链路及观测状态，提供独立接口 | 把 gold 根因泄漏给 Agent |
| Evaluation/Observability | Trace、检索评估、诊断基准、可靠性/安全测试 | 自动修改 SOP/Prompt 或建设发布平台 |

## 5. Harness：执行图、动态计划与路由

### 5.1 三种图的边界

- SOP Graph：专家定义的诊断控制流，完整保存在已有 JSON，含自然语言判断及引用。
- LangGraph Execution Graph：开发者定义的通用执行控制图，所有故障复用同一图，不为每份 SOP 创建新图。
- Diagnosis Plan：每个 Run 动态生成的类型化排查列表，可调整未执行步骤；MVP 顺序执行，保留依赖字段，不需要 DAG 调度器。

```mermaid
flowchart TD
    A[初始化或恢复] --> C[构建 Context]
    C --> P[Planner: 更新假设 / 计划 / 下一行动]
    P --> V[Action 校验与条件路由]
    V -->|工具| T[执行 Tool]
    V -->|知识| K[检索 Knowledge]
    V -->|人工| H[写入 PendingObservation]
    H --> I[interrupt]
    I --> R[resume 并校验反馈]
    T --> E[处理观测]
    K --> E
    R --> E
    E --> G{证据与预算是否满足终止条件}
    G -->|继续| C
    G -->|证据充分| F[诊断报告与修复计划]
    G -->|无法推进| X[不确定结论 / 升级]
    V -->|申请结束或升级| G
    V -->|不合法| C
```

不合法行动反馈需有界，避免无限重试。`FINALIZE` 是模型提出的意图，必须通过独立终止检查。RAG 返回的是静态知识而非实时观测，Observation Processor 对两者分类处理。

### 5.2 三层路由

| 层 | 机制 | 示例 |
|---|---|---|
| Intent Routing | 显式 API 操作、Incident/Session 上下文优先，歧义时 LLM 结构化分类 | 新报障、继续诊断、现场反馈、知识咨询、进度查询、修复反馈、取消 |
| Knowledge Routing | 可信设备型号/版本硬过滤；未确定时软候选或澄清；精确 ID 优先 | 告警码 → SOP；模糊报障 → Hybrid RAG；明确跨 SOP 引用 → 直接读取 |
| Action Routing | LLM 生成类型化 Action，程序验证，LangGraph conditional edges 分派 | CALL_TOOL、RETRIEVE、ASK_HUMAN、FINALIZE、ESCALATE |

无需三个独立 Router Agent。进度查询不触发新 Run；知识咨询默认不修改诊断状态。普通聊天消息不直接视为现场观测。

### 5.3 逻辑数据契约

`AgentState` 保存 run_id、incident_id、版本引用、候选根因、计划及其版本、当前行动、evidence_ids、知识引用、pending_observation、last_consumed_message_id、预算和终止状态。状态内使用可序列化类型，不存数据库连接、模型实例、原始大型结果。

`Action` 需要稳定逻辑 ID、类型、目标、参数、前置条件及状态/计划版本。`PlanStep` 至少有 id、objective、action_type、dependencies、status、evidence_ids、sop_ref。`Hypothesis` 包含目标实体、候选原因、支持/反对证据、缺失观测及状态。`Observation` 区分 tool/human/document/derived/system，含来源和必要的时间/设备标识。上述字段是逻辑要求，非最终 Python 签名。

模型提出行动，程序校验结构、权限、证据、SOP 约束与预算，LangGraph 执行。已知数值判断和引用解析用程序；语义推理使用 LLM。原 `sop_diagnose` 作为先验，不能把衍生告警过滤等同于根因确认。

### 5.4 Context Engineering

每轮按当前诊断目标组装系统规则、Incident 状态、假设及计划、有效证据、相关 SOP/MD 与允许调用的工具。保留必需证据与流程约束，限制 Token，去重，区分静态知识、实时观测、历史经验和模型推断。过期指标保留历史但不得作为当前事实；恢复时按目标重新查询。初始完整紧凑 SOP 注入，局部按需加载作为有成本收益时的后续优化。

## 6. Runtime 与数据设计原则

### 6.1 唯一事实来源

| 数据 | 权威位置 |
|---|---|
| 图内部执行位置、诊断计划、假设、预算 | LangGraph State / 官方 Checkpointer |
| Incident/Session/Message、Run 生命周期 | PostgreSQL 业务表 |
| 用户反馈消息、原始观测、工具调用记录 | PostgreSQL 业务表 |
| 队列执行状态及重试时间 | jobs / Runtime 业务表 |
| 审计业务事件与报告 | run_events / diagnosis_reports |
| 静态知识及完整 SOP | 版本化原始文件；索引是可重建派生数据 |

不再建设自研图状态快照或完整 Event Sourcing Replay；业务事件用于审计与前端进度，不是恢复命令来源。Run 状态与图 Checkpoint 分属不同职责，恢复时需要对账。建议 `thread_id=run_id`，同一 Incident 可有多个历史 Run，本期至多一个可推进 Run。

建议表：incidents、sessions、messages、runs、jobs、evidence、tool_calls、run_events、diagnosis_reports。Checkpointer 自有表由官方组件管理；具体 schema 隔离和迁移方式需验证实际版本。应用层不得手工改写 Checkpointer 内部表。

### 6.2 人工等待、恢复及幂等

```mermaid
sequenceDiagram
    participant U as 工程师
    participant A as API
    participant D as PostgreSQL
    participant W as Worker
    participant G as LangGraph
    U->>A: 提交报障
    A->>D: 事务创建 Incident/Run/Job
    W->>D: 领取 Job
    W->>G: 启动 graph(thread_id=run_id)
    G->>D: 保存工具结果/证据及 Checkpoint
    G->>D: checkpoint PendingObservation
    G-->>W: interrupt，持久化图状态
    W->>D: 事务发布提问、WAITING_HUMAN、结束 Job
    Note over U,W: 关闭页面、Worker 退出或服务重启
    U->>A: 原会话发送现场反馈（request_id）
    A->>D: 事务保存 Message、创建 Resume Job、更新 Run
    W->>D: 领取恢复 Job，核对图与 Job 状态
    W->>G: Command(resume={request_id,message_id})
    G->>D: 处理反馈、重新查询过期证据、继续诊断
    G-->>W: 报告或再次挂起
```

`interrupt()` 恢复会重执行中断节点；decide 先 checkpoint PendingObservation，wait_human 中断前无副作用。Runtime 仅在确认中断已持久化后事务发布用户提问与等待状态。业务表和 Checkpointer 非同一事务；通过 03 的 Job 对账、稳定消息键、消费标记处理崩溃窗口。禁止盲目重复初始输入或 resume。

### 6.3 PostgreSQL Job Queue（不用 Kafka）

在短事务中选择 READY Job 并原子更新为 RUNNING、增加 attempt 后提交；使用 FOR UPDATE，SKIP LOCKED 可选。LLM/工具调用不持有行锁事务。采用唯一逻辑操作 ID、有界重试/退避及单 Worker 串行执行。只读工具未保存结果时允许受控重试，已持久化逻辑调用结果优先复用。不宣称 exactly-once。

MVP 固定单 Worker 进程、全局串行推进图；专用数据库会话 advisory lock 防止误启动第二个 Worker，但不是分布式 fencing。仅在确认旧进程停止后重启并恢复；数据库连接失效时停止领取、停止图执行并退出，不自动跨节点抢占。不实现租约过期自动接管、心跳调度和多 Worker 扩容。详见 03-managed-runtime.md。

Kafka 适合高吞吐告警流、多消费者与历史重放，当前用户报障驱动的任务队列不需要。保留结构化业务事件，不部署 Broker，不引入 Redis、Temporal 或额外消息系统。

## 7. 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python 3.12（兼容性验证后锁定）、FastAPI、Pydantic、asyncio |
| Agent | LangGraph StateGraph、官方 PostgreSQL Checkpointer、必要的 LangChain Core；OpenAI-compatible 模型适配及 fake adapter |
| 数据 | PostgreSQL + pgvector、SQLAlchemy 2.x、Alembic；Checkpointer 按官方驱动/API 管理 |
| RAG | BM25 中文分词/专业词典、BGE-M3 Dense、RRF、BGE Reranker v2-m3；模型适配可替换 |
| Tool | MCP Python SDK、原生接口 Adapter、独立有状态 Simulator |
| 观测 | OpenTelemetry + 结构化日志；Langfuse 可选，不影响核心正确性 |
| UI | React + TypeScript，故障列表、会话、计划/证据与报告 |
| 测试部署 | pytest、Docker Compose、CI、pyproject.toml、锁定依赖（可用 uv） |

NetworkX 按需用于拓扑遍历；不用 Neo4j/GraphRAG。版本兼容性、推理性能、实际 Tokenizer 与索引参数需要实验，不预先宣称性能提升。

## 8. 参考开源项目（借鉴思想，不叠加依赖）

| 仓库 | 关注点 |
|---|---|
| [LangGraph](https://github.com/langchain-ai/langgraph) | StateGraph、Pregel、checkpoint-postgres、interrupt/resume；实际采用 |
| [Deep Agents](https://github.com/langchain-ai/deepagents) | Harness 组件装配、middleware、backend 解耦 |
| [Open Deep Research](https://github.com/langchain-ai/open_deep_research) | 长任务图组织、规划、检索、结构化输出与上下文压缩 |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai) | 类型化模型/工具接口、依赖注入；不再引入完整框架 |
| [DBOS Python](https://github.com/dbos-inc/dbos-transact-py) | PostgreSQL 持久化队列与恢复机制 |
| [Temporal Python Samples](https://github.com/temporalio/samples-python) | 外部信号、活动、长任务可靠性语义；不引入 Temporal |

参考为前面讨论的定向调研，不是完整源码审计。本期实现前以实际锁定版本的官方文档、测试及源码为准。

## 9. 目录及依赖原则

```text
src/netops/
  api/                  # HTTP routes / schemas / app wiring
  agent/                # graph.py, state.py, actions.py, planner.py, executor.py, context.py, model.py, prompts/
  runtime/              # service.py, worker.py, recovery.py
  domain/               # incident.py, diagnosis.py, hypothesis.py, evidence.py, sop.py
  tools/                # registry.py, gateway.py, policy.py, adapters/
  knowledge/            # schemas.py, ingestion.py, indexing.py, retrieval.py, sop_store.py, service.py
  storage/              # database.py, models.py, repositories/
  observability/        # tracing.py
  config.py
simulator/              # environment.py, mcp_server.py, scenarios/
evaluation/             # datasets/, evaluators.py, benchmark.py
tests/                  # unit/, integration/, recovery/, security/
web/                    # light UI
migrations/
docs/design/
tools/                  # 旧离线知识工具链，不与 src/netops/tools 混同
skills/                 # 旧开发 Skill
原有知识库目录/
pyproject.toml
.env.example
docker-compose.yml
```

目录示意不要求创建全部空模块。依赖方向：API/Worker 组合根注入 Runtime 与 Graph 及服务，Agent 节点依赖明确的模型、知识、工具、消息读取和领域接口；外部适配器实现契约。领域规则不依赖数据库 ORM/SDK/HTTP。简单纯逻辑优先函数，只有真实外部依赖或替换需求才建立 Protocol；禁止大量单实现 Factory/Manager、循环 import、全局可变会话和重复的事件/状态系统。新代码与旧代码之间使用薄适配。

## 10. 实施与验收

| 阶段 | 范围 | 门槛 |
|---|---|---|
| S0 | 锁定依赖、原仓库基线、首批案例、配置与模拟环境 | 不使用真实密钥，记录旧测试问题，明确接口和知识版本 |
| S1 | 最小 LangGraph Harness、SOP 精确访问、只读工具、证据、报告 | 自主完成一个故障，从报障到根因和修复计划；模型可替换测试 |
| S2 | PostgreSQL、官方 Checkpointer、Job Worker、会话内 PendingObservation | 等待释放 Worker，反馈、服务重启、重复反馈与崩溃窗口通过 |
| S3 | 文本 RAG、Rerank、型号路由、Context、MCP、权限、代表性 SOP 约束 | 模糊报障、跨 SOP、观测冲突与知识来源正确；只读安全 |
| S4 | Trace、检索/诊断/可靠性评估、工作台与部署 | 可复现运行演示和基准报告，不以硬编码答案冒充智能体 |

首批 5–8 类故障、10–20 份重点 SOP、8–12 个工具是建议范围而非覆盖承诺。评估对照包括原 SOP Workflow、Vanilla ReAct 和完整方案；检索对照、故障注入详见知识设计与后续评估文档。

## 11. 后续详细设计及开发约束

- `02-harness-kernel.md`：图节点、状态 reducer、Action/Plan/Observation、重规划、终止和领域约束。
- `03-managed-runtime.md`：状态转换、Checkpointer 接入、DB Schema、队列、反馈恢复、幂等和互斥/故障窗口。
- `04-knowledge-sop-rag.md`：本次提供的知识与 SOP 设计基线，后续可细化索引 schema 和实现参数。
- `05-context-memory.md`：证据 schema、时效、上下文预算及可选案例记忆。
- `06-tool-mcp-security.md`：工具 Schema、模拟器接口、权限与错误协议。
- `07-evaluation-observability.md`：评估数据、指标、故障注入和 Trace。

当前文档不授权一次性实现全部模块。按 02 与 03 的最小契约实施；每次只做一个纵向阶段，局部分析旧代码，提供测试和变更记录。Skill Evolution、完整 Control Plane、Kafka、Redis、Multi-Agent、复杂 Sandbox、自研图引擎均不在本期范围内。
