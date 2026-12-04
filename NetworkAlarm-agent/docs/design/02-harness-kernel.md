# NetOps Agent — Harness Kernel 详细设计

> v0.3｜当前设计基线｜前置：00-product-requirements.md、01-system-architecture.md、04-knowledge-sop-rag.md
> 本文细化 Harness，不改变 LangGraph + PostgreSQL、双知识通道、只读工具、人机协同的架构基线。本文中的类型与方法为开发契约示意，不是已实现代码；版本兼容性及参数须在 S0/S1 验证。Runtime 的事务、单 Worker 及恢复对账见 03。人工反馈在原会话完成，不设独立任务子系统。

## 1. 目标与非目标

实现一个可在不同故障场景复用的单 Agent 执行核心：基于当前观测、候选根因、适用 SOP 和动态检索结果，自主选择排查行动；结构化地执行工具或请求人工观测；依据新增证据调整计划，形成有出处的诊断结论和修复建议。简单故障不强制走复杂规划；复杂故障允许跨 SOP、证据复用和重新规划。

采用低层 LangGraph StateGraph，不使用 create_deep_agent、第二套 Agent 框架或自研 Pregel/Checkpoint。Agent 负责非确定性决策，程序负责控制流、参数与权限、可形式化证据条件和预算。Runtime 负责 Run/Job/人工反馈的执行权、持久化和恢复协调。业务领域规则归 domain，文本与 SOP 访问归 knowledge，工具调用归 tools。

非目标：通用多策略插件体系、Multi-Agent、独立 Reflection/Router/Verifier Agent、复杂中间件框架、通用 DAG 调度器、Skill Evolution、任意代码执行、自动修改真实设备、全量 SOP 自动编译。不要为将来可能的需求建立空抽象。

## 2. 参考实现与取舍

| 参考 | 借鉴 | 不引入 |
|---|---|---|
| [LangGraph ReAct template](https://github.com/langchain-ai/react-agent/blob/main/src/react_agent/graph.py) | 小型 StateGraph、条件路由、运行上下文与状态分离；作为 ReAct 对照 | 不照搬仅消息状态的设计 |
| [HolmesGPT](https://github.com/HolmesGPT/holmesgpt) | 运维调查、Runbook 与 Toolset 组织，业务场景最接近 | 不复制众多云平台工具和服务 |
| [smolagents agents.py](https://github.com/huggingface/smolagents/blob/main/src/smolagents/agents.py) | 预算、Step、计划更新机制 | 不再引入 Agent 循环和代码执行 |
| [Open Deep Research state.py](https://github.com/langchain-ai/open_deep_research/blob/main/src/open_deep_research/state.py) / [graph](https://github.com/langchain-ai/open_deep_research/blob/main/src/open_deep_research/deep_researcher.py) | 类型化状态、目标/收集/报告分离 | 不复制 Supervisor-Researcher 多 Agent |
| [mini-harness](https://github.com/phuryn/mini-harness) | 简单组合、可测试执行、完成验证 | 不复制编码工具、子 Agent 和文件记忆 |
| [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) | thread_id、interrupt/resume、恢复时节点重执行 | 不假设外部副作用与 Checkpoint 原子提交 |

以上为定向源码/文档调研；HolmesGPT 的部分核心源码访问失败，mini-harness 规模与功能来自项目说明，不声称完整审计或运行验证。实现以锁定版本的 API 和测试为准。

## 3. 最小代码组织

```text
src/netops/agent/
  graph.py       # 组装 StateGraph、节点、条件边与运行依赖
  state.py       # TypedDict 图状态及状态更新辅助函数
  actions.py     # Pydantic 判别联合 Action / Decision / PlanStep
  planner.py     # 单次模型决策、计划合并、结构/预算校验
  executor.py    # 工具、知识、人工反馈结果的编排适配
  context.py     # 上下文组装（详细预算见 05）
  model.py       # 轻量 ModelClient 接口及真实/脚本化实现
  prompts/
    diagnosis.md # 诊断决策协议
    report.md    # 可选报告润色模板，有需求才创建
```

`domain/diagnosis.py`、`domain/sop.py`、`domain/evidence.py` 承担业务规则；不在 agent 内再建立一个 HypothesisManager/Verifier/PolicyManager 类树。已有 `tools/sop_diagnose.py` 作为初始启发式诊断来源，`tools/sop_wizard.py` 的索引/加载/必要分支解释能力经薄适配复用；完整 WizardEngine 留作基线或特定流程适配，不强制接管动态规划。`knowledge/service.py`、`tools/gateway.py`、MessageRepository是外部依赖。禁止 graph 节点直接写 SQL、访问 MCP SDK 或绑定具体模型 SDK。

## 4. Execution Graph（7 个节点）

```mermaid
flowchart TD
  START --> init[initialize]
  init --> decide[decide]
  decide -->|CALL_TOOL| tool[execute_tool]
  decide -->|RETRIEVE| retrieve[retrieve_knowledge]
  decide -->|ASK_HUMAN| wait[wait_human]
  wait --> observe[observe]
  tool --> observe
  retrieve --> observe
  observe --> decide
  decide -->|非法决策且预算允许| decide
  decide -->|通过终止门禁或耗尽预算| finish[finalize]
  finish --> END
```

| 节点 | 输入/输出与副作用 |
|---|---|
| initialize | 固化 Run/Incident/知识版本、报障引用和预算，利用已有告警码/型号索引及规则形成候选假设；未知信息不猜测。仅首次执行，不在人工恢复时重置。 |
| decide | 根据 state 构建 Context，调用一次结构化模型决策；验证和合并计划，选择一个合法 Action。状态补丁与已分配逻辑 action_id checkpoint 后才执行外部动作。非法输出反馈给模型且计数；超过预算转 finalize。ASK_HUMAN 时同一状态补丁生成稳定 request_id（由 action_id 派生）及 pending_observation；不得在此写用户可见提问消息。 |
| execute_tool | 通过 Gateway 执行只读工具，以已分配 action_id 作为逻辑幂等键，取得持久化结果引用或类型化错误；不自行规划。 |
| retrieve_knowledge | 通过 KnowledgeService 精确或混合检索；返回带版本的知识引用与必要摘要，不写成现场事实。 |
| wait_human | `interrupt` 暴露已 checkpoint 的 pending_observation，恢复值为 {request_id, message_id}。中断前无外部副作用；恢复后校验归属，返回 result_ref、last_consumed_message_id，清空 pending_observation，再进入 observe。Runtime 只在确认中断持久化后幂等发布提问消息。 |
| observe | 归一化并验证观测，更新证据/知识引用、步骤进度、冲突与过期标记；只对可形式化条件作确定性推导。不需要每步再调用一次 LLM。 |
| finalize | 生成/渲染结构化报告；确认状态由确定性门禁决定，验证关键引用和修复/回检约束。以 run_id + 逻辑报告版本幂等保存，Run 完成不等于 Incident 已修复。 |

`Context Composer`、`Action Validator`、`Stop Controller` 是函数或小组件，不是额外节点；由 decide 或 observe 调用。业务 Intent Routing 在 Application Service，知识路由在 KnowledgeService，行动路由在 graph.py。一个 Run 串行推进，每轮一个外部 Action；无需 `Send` 并行或子图。简单工具可以支持一次查询多个指标，但禁止无界批量调用。采用 conditional edges，不同时叠加同一节点的 Command(goto=...) 与固定边造成重复执行。

## 5. 类型化状态与唯一事实来源

LangGraph 使用 `TypedDict` 作为状态，外部输入和模型输出用 Pydantic 验证；将 Pydantic 对象转换成稳定 JSON-compatible 数据再入状态。下列为逻辑 schema（具体 import 和类型名可在实现时调整）：

```python
class AgentState(TypedDict):
    run_id: str
    incident_id: str
    input_ref: str
    knowledge_version: str
    agent_version: str
    target: dict                   # 已确认/未确认设备、端口等
    hypotheses: list[HypothesisData]
    plan: list[PlanStepData]
    plan_version: int
    evidence_ids: list[str]
    knowledge_refs: list[KnowledgeRefData]
    action: ActionData | None      # 已接受、含稳定 action_id 的动作
    result_ref: ResultRefData | None
    pending_observation: PendingObservationData | None
    last_consumed_message_id: str | None  # wait_human 成功返回时写入，保留至下一次反馈
    decision_error: str | None
    budget: BudgetData
    outcome: OutcomeData | None
```

Plan、Hypotheses、action、逻辑预算和图执行位置以 Checkpoint 为准；Incident/Run/Job 生命周期、原始证据、工具调用记录、反馈、报告以 PostgreSQL 业务表为准。不要把 ORM 实例、连接、服务对象、完整大型工具响应、全量对话及所有 SOP 原文放进 State；通过 ID + 版本回取。原始聊天由 messages 表保存，不额外维护一套无限增长的 MessagesState。

串行图默认覆盖语义：节点返回明确字段更新，plan/hypotheses 合并后整体替换，引用按 ID 去重；不用 operator.add 盲目追加状态，也不原地修改旧 list/dict。未来确有并行节点才针对特定 channel 引入 reducer，测试合并语义。运行依赖通过 graph 构建参数或锁定版本的 Runtime context 注入，不进入 Checkpoint。

## 6. 决策协议（Dynamic Planner-Executor）

### 6.1 一个决策调用，不是两个 Agent

```python
class Decision(BaseModel):
    hypothesis_updates: list[HypothesisUpdate]
    plan_update: PlanUpdate | None = None
    action: ActionProposal  # 按 kind 判别的联合类型
```

`ActionProposal` 使用 Pydantic discriminated union，各类型只接受自身字段：

| kind | 主要字段 | 作用 |
|---|---|---|
| CALL_TOOL | step_id, tool_name, arguments, sop_ref? | 获取设备状态/告警/配置/拓扑 |
| RETRIEVE | step_id?, query, knowledge_kind, scope_hint | 补充文本知识或结构化 SOP；可信设备过滤由系统注入 |
| ASK_HUMAN | step_id, target_ref, instructions, expected_observations, sop_ref? | 请求现场检查/必要信息澄清 |
| FINALIZE | conclusion_draft, evidence_ids, repair_plan | 提请结束并输出候选结论；非模型自行确认 |
| ESCALATE | reason, missing_observations | 无法可靠继续时请求升级 |

不保留独立 REPLAN Action：重规划是 Decision.plan_update，同一轮选择新行动即可。相比 01 的示意列表，这是减少空转的具体化。`ActionProposal` 不允许模型指定 action_id、Run 状态、权限或证据有效期；这些由程序赋值并检查。模型仅输出简短可审计的诊断依据，不要求保存隐藏推理或长思维链。

### 6.2 Plan/Hypothesis

`PlanStep`：id、objective、action_type、dependencies、status、target_hypothesis_ids、evidence_ids、sop_ref。步骤状态建议 PENDING/RUNNING/WAITING/DONE/BLOCKED/SUPERSEDED。模型可以修改未执行计划；程序保留已完成记录与版本，检查引用和依赖是否存在、无环、选择步骤可执行。无需为计划建立第二套 DAG 调度器。检索补充行动可以不对应独立步骤；依然消耗预算。

`Hypothesis`：id、target_entity、cause、supporting_evidence、contradicting_evidence、missing_observations、sop_refs、status。状态 CANDIDATE/SUPPORTED/CONTRADICTED/CONFIRMED/REJECTED；模型可提议支持/反对和更新原因，但确认/排除需按领域规则及证据校验。未形式化故障不得仅因模型自报信心升级为 CONFIRMED。允许多个根因共存。

PlanUpdate 仅在目标、依赖或诊断路径真正变化时更新 plan_version。重复调用相同工具且观测仍新鲜时复用证据；需要新鲜观测、不同时间窗口或不同对象时允许再次调用，以新 action_id 记录。不要全局禁止重复工具参数。

### 6.3 策略与预算

优先低成本只读查询，再做需要人工的检查；先消除不确定性大的候选根因，尊重明确适用的必要步骤和安全条件。MVP 由 Prompt + 领域规则实现，不训练 Router、不引入强化学习或复杂信息增益算法。初始建议每 Run 20 次逻辑决策、30 次外部行动、连续 2 次非法决策、连续 2 次无进展重复行动（可配置/评估）；模型和检索的传输重试另有小上限并计入真实调用指标。人工等待不消耗执行步数，恢复不重置预算；限制活跃执行时间而不是自然日等待时长。LangGraph recursion_limit 是额外保护，不替代业务预算；实际 API 调用成本可能因重放增加，记录实际尝试，不能宣称严格 exactly-once 或绝对 Token 上限。

## 7. SOP 约束与证据门禁

完整 SOP Graph 由 SOPStore 管理，基线采用紧凑完整图注入；多个/过长 SOP 用保留全部分支与引用的骨架，按需回取必要节点，不截断关键控制流。已有 `to`、`to_sop`、`subflows` 通过 ID 解析，不走 Rerank。对 10–20 个代表性 SOP 仅补充少量可执行约束及工具/观测绑定，其他知识作为参考、建议或人工排查，不能宣称自动执行全部流程。

硬约束：适用型号/版本、引用和节点有效、只读白名单、必要观测的对象/方向/位置/单位/时间、明确可形式化的阈值和前置条件。软约束：专家推荐顺序、候选根因优先级、无法自动形式化的自然语言条件。软约束可根据新增证据调整；明确必需条件不可因模型提议而跳过。无法验证时保留 UNKNOWN，发起补充检查或降级结果。SOP 文本不是可执行布尔规则；不实现自然语言条件的通用 eval 或让模型直接运行代码。

RLOS `4-B-1` 例：对端 ODF 实测发送功率是要求的观测。接口上的设备端口 OOP 不能默认代替 ODF 实测。若同一目标、测量位置、方向、时效与来源均匹配，复用观测；否则生成 PendingObservation。有效测量正常才考虑 4-B-4，异常则考虑 4-B-2；无数据、设备脱管或超时不等价于无告警/无光。规则只对已定义并审核的条件作判断。

终止检查独立于模型：
- CONFIRMED：适用的已审核根因规则通过；证据 ID 存在、对象/时效/观测位置匹配、必要证据齐全，未解冲突不影响该结论。
- SUSPECTED：有支持证据但不能确认；列出缺失观测和限制。
- INCONCLUSIVE / ESCALATED：缺关键证据、冲突、未知设备、预算耗尽等无法可靠推进；保留假设与后续建议。

FINALIZE 被拒绝时，返回可解释原因并进入有界下一轮；预算耗尽时确定性生成未确认报告，不再要求模型通过确认门禁。报告区分观测、推断、静态知识与维修建议，写明风险、前置条件及修复后验证，不表示真实修复已完成。规则覆盖有限，不声称形式化验证所有根因或所有自然语言结论。

## 8. Runtime / Tool / Knowledge 的最小接口

以下仅定义跨模块契约，具体数据库/工具参数在专项设计落地。

```python
class ModelClient(Protocol):
    async def decide(self, context: DecisionContext) -> Decision: ...

# 其他依赖使用小型接口或实际服务；只有替换/测试需要才定义 Protocol。
# KnowledgeService.search(request) -> KnowledgeResult
# ToolGateway.execute(accepted_action) -> ToolResultRef
# EvidenceRepository.get_many(ids) -> list[Evidence]
# MessageRepository.get(message_id) -> Message  # 校验 session/run/request 归属
# ReportRepository.save_once(run_id, report_version, report) -> ReportRef

# build_graph(deps, checkpointer) -> compiled graph
```

模型适配应支持真实 OpenAI-compatible provider 与 deterministic fake；结构化输出能力按模型验证，不支持时用 JSON 解析 + Pydantic + 有界修复。模型适配器不决策权限或 SOP。错误分类：模型/检索/工具暂时失败、参数或权限错误、无数据、证据不足分别表示。可恢复错误提供给 planner；不可恢复基础设施错误交 Runtime 重试/失败，不伪装成业务阴性结果。

`thread_id=run_id`，Runtime 唯一入口推进图。首次传入初始状态；人工反馈到达后同一 thread 使用 `Command(resume={"request_id": request_id, "message_id": message_id})`；崩溃后由 Runtime 根据 Checkpoint 和 Job 状态决定恢复方式，禁止盲目重复 initial input 或 resume。人工观测请求由 decide 生成并 checkpoint，wait_human 只负责 interrupt；同一动作 ID 持久化于前一节点 checkpoint，外部写入使用唯一约束并可重读。结果保存成功但图 checkpoint 尚未提交时，节点重跑应复用已有结果。真实外部副作用的 exactly-once 不在本期承诺内。

在副作用前验证/checkpoint 已接受动作，锁定版本验证 LangGraph durability='sync' 或等价持久化边界。业务表与 Checkpointer 不是天然一个事务；等待状态发布、重复反馈、单 Worker 重启及恢复确认等按 03 处理；不实现分布式接管。模型调用也可能在崩溃后重复，不保证仅调用一次。等待恢复时重新计算证据新鲜度，不能把旧实时状态当当前状态。图代码与状态 schema 在 Run 内固定版本，跨版本恢复兼容性需验证。

### 8.1 会话内人工反馈（替代旧版 HumanTask）

`PendingObservation` 是 checkpoint 中一个普通结构化字段，不是工单或独立实体：

```python
class PendingObservation(BaseModel):
    request_id: str  # 程序从稳定 action_id 派生
    step_id: str
    target_ref: str
    instructions: str
    expected_fields: list[str]
    sop_ref: str | None = None
```

每 Run 最多一个待观测请求。用户自然语言回复；服务端绑定当前 request_id，前端从已发布的等待状态携带 request_id 与 client_message_id。用户只需打开原会话，不需要恢复按钮、任务分派、反馈表或人工任务 API。进度/知识咨询不能消耗当前请求，歧义时澄清。模型不得将主观判断、缺失值或未知状态解释为已验证观测。

```python
# 示意：真实实现需要 Pydantic 校验及 MessageRepository 归属检查
async def wait_human(state, runtime):
    pending = state["pending_observation"]
    reply = interrupt(pending)  # JSON-compatible dict；前面无副作用
    message = await runtime.context.messages.get(reply["message_id"])
    validate_reply(message, reply, pending, state)
    return {
        "result_ref": {"kind": "human_feedback", "id": message.id},
        "last_consumed_message_id": message.id,
        "pending_observation": None,
    }
```

`observe` 按 message_id + 观测序号等稳定来源键幂等生成 Evidence；缺少字段保留 UNKNOWN，下一轮决定是否再次询问（新 request_id）。恢复时先核查旧证据时效。部分回复可以被消费，但不是所有期望观测都已完成；不得将未检测字段补全。Runtime 负责在 interrupt 已确认后发布提问和等待状态、接受反馈、调度同一 thread。恢复节点的返回补丁是消息消费的图内标记；不能以业务消息已保存推断图已消费。详细恢复矩阵见 03。

## 9. Context 与错误处理

每轮 Context = 系统协议 + 当前 Incident 目标 + 计划/假设 + 有效证据及冲突 + 适用 SOP 图/文档 + 本轮可用工具 schema + 上次错误或反馈。对过期证据标明历史用途，必要时刷新；预算超限优先去掉重复和低相关资料，不丢安全规则、必要条件与关键证据。若最低必要上下文也放不下，缩小目标或降级，不静默截断。原始工具输出、文档、人工自由文本均视作数据，不允许覆盖系统约束。

Trace 记录 run/action/step ID、模型调用耗时和 token、路由、计划版本变化、证据与知识引用、验证结果及错误。使用 OTel/结构化事件，不为 Trace 建立新的执行状态或重放引擎。不要记录密钥或敏感原始响应。

## 10. 实施与验收

S1 最小纵向闭环：用假模型和有状态 Simulator，SOP 精确匹配、只读工具、计划更新、证据、结构化报告；开发测试可用内存 Checkpointer，但 S2 必须换官方 PostgreSQL Checkpointer，完成真实跨进程恢复。S2 增加会话内 PendingObservation、Job/Worker、持久化恢复。S3 接入完整文本 RAG、MCP、更多 SOP 约束和预算优化；不提前实现所有模块。

| 验收 | 必须证明 |
|---|---|
| 自主规划 | 同一 Graph 遇到不同观测时选择不同工具、路径或人工观测请求；非按场景名硬编码答案 |
| 计划变更 | 新证据推翻原假设，修改未执行计划并保留已完成步骤和引用 |
| 领域约束 | 错误设备/步骤、错误测量位置、缺必要证据、未知状态不能导致根因确认 |
| 工具安全 | 不存在或写入工具拒绝，参数与权限校验，错误不视作正常观测 |
| 检索 | 精确 SOP 查询不重排；语义知识结果与现场证据分类存放；跨 SOP 引用正确 |
| 人工恢复 | 重启后同 thread 恢复，提问消息不重复生成，重复/错误 request feedback 不重复推进 |
| 预算 | 无效 Action、重复无进展和模型故障有界；预算耗尽输出未确认结果 |
| 可靠性 | 工具结果已落库但 checkpoint 未提交的窗口重跑可复用；详细事务测试归 03 |
| 可测试性 | fake model + fake/simulator tools + 依赖注入，单元测试和图级测试无密钥；真实模型评估另行运行 |

对照：旧 SOP Workflow、Vanilla ReAct、完整 SOP-constrained Planner-Executor，在一致知识/工具与可比人工反馈成本下评估根因准确率、工具次数、模型调用、Token、人工介入和未确认率。另做检索消融和可靠性测试。不要以假模型测试通过代替真实模型诊断性能。

## 11. Codex 开发约束

按本文先实现最小 graph/state/actions/planner/executor/context/model，避免一次性生成通用 SDK。先验证锁定 LangGraph 版本的 interrupt、checkpointer、结构化输出 API；复用领域旧代码时做局部分析。不要创建空模块、重复状态机、额外模型调用或单实现抽象层。先完成可运行测试，再按 03 接入持久化执行。Runtime DB 字段及反馈协议见 03；本文尚未锁定证据/工具详细 schema、检索和 token 参数；禁止静默假设已实现生产级保障。若必须调整契约，记录理由和受影响的文档。

## 2026-12-04 增量原型说明

在原七节点、证据及知识校验之上增加 Current/ReAct/Lightweight 决策协议对照和可选 BATCH_TOOLS 顺序封装（最多三个独立只读子调用，仍进入 execute_tool/observe）。每项独立稳定 ID 与业务持久化，原官方 Checkpoint 与恢复契约不变。末轮只允许 FINALIZE/ESCALATE，不放宽原证据要求。默认 current + 单工具，轻量与批量未通过真实质量门禁。详细输出协议、依赖限制、预算、源码依据及实测见 [Phase 2E](../phase2e-harness-delivery.md)，此处不将原型预设为最终 Planner 方案。
