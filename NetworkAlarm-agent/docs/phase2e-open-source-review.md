# Phase 2E：源码参考与 Harness 原型

2026-12-04。在 Phase 2D 的真实失败记录基础上做局部原型。固定源码与许可证 SHA256 见 [source manifest](phase2e-source-manifest.json)。实际下载并阅读指定源码，未安装这些框架，也没有复制其实现；新增代码由本项目自行实现。今后若直接复制代码，应随分发保留对应版权、许可证及适用 NOTICE。

## 固定版本与采用范围

| 仓库 / commit | 实际阅读路径与机制 | 本项目对应位置 / 不采用的部分 |
|---|---|---|
| HolmesGPT/holmesgpt · `b213f8741f4eee52b5f1a25ef93ab160931c560c` · Apache-2.0 | `holmes/core/tool_calling_llm.py`：stream 循环末轮去掉 tools，响应中多个调用逐项关联结果；工具结果 spill、压缩与重复保护保持关联。`holmes/core/safeguards.py`：同名同参数保护 | `agent/policy.py` 最后决策只给终止动作，`model.py` 收缩 Schema；`gateway.py` 三工具顺序批次。继续使用现有 Evidence 时效与 Context 投影，不复制永久去重、16 线程执行、通用 spill 或摘要调用。过期观测必须允许刷新。 |
| SqueezeAILab/LLMCompiler · `a00c9d35507507da70e8c637eee64efc8c1857ae` · MIT | `src/llm_compiler/task_fetching_unit.py`：只调度依赖满足的任务，依赖结果替换参数；`planner.py`：规划流解析并生成任务、join 收口 | `planner.py` 只接受本轮已有参数、现有依赖均已完成的独立调用。批次不解析 `$id`，不引入流式编译、join Agent、异步 DAG 或额外 Replanner；人工和知识动作仍走原节点。 |
| pydantic/pydantic-ai · `aca91ff2c1d4e9cb87acbcb84810c7de396186e3` · MIT | `docs/output.md` 的 Tool/Native/Prompted output、类型校验；`docs/deferred-tools.md` 的调用 ID 与延迟结果；`pydantic_ai_slim/pydantic_ai/usage.py` 中 request/tool/input/output/total 预算分维度检查 | 继续 DeepSeek JSON Output + Pydantic 本地严格校验，不叠加另一套模型适配。HTTP、逻辑决策、实际工具、Token 和时间分开。延迟结果仍由原 PendingObservation/官方 Saver 同 Run 恢复；不照搬其新 Run/conversation 语义，不替换 LangGraph。累计 Token 只统计，单轮输入预算与调用硬上限沿用，尚无新增累计 Token 金额上限。 |
| cisco-ai-platform/netheal-ai-agent-benchmark · `815dba180bc1f700a978013ce62837f2021285ca` · Apache-2.0 | `netheal/environment/actions.py` 的 `get_valid_actions` / `_is_action_valid` 以已发现设备限制行动；`rewards.py` 分别检查 fault type 与 location 并给局部设备分 | `policy.action_space` 结合已授权且新鲜的拓扑、证据和剩余预算；执行前原 Planner/Gateway 仍校验。离线评分分开 root_cause/localization；不引入 RL reward、网络扫描能力或 NetHeal 环境。 |
| langchain-ai/react-agent · `1aed783f714f37ede61c78101438775e2203a191` · MIT | `src/react_agent/graph.py` 是 call_model → ToolNode → call_model，按是否还有 tool_calls 结束；末步仍有工具则给无法完成答复 | 本项目只对照行动选择协议，`react` 不输出计划或假设，七节点与持久化不变。这里不是该模板原样移植，仍保留 SOP、工具授权、证据来源和终止校验。 |
| Arvo-AI/aurora-lab · `1c3379a595ab096d002b0e831dba2a43fac99925` · Apache-2.0 | `runner/run.py` 每例新身份/环境、保存完整 API timeline 和额外原始行；`runner/grade.py` 对必要发现分项评级并引原句，检查错误主因及修复，保留 human_verdict | `scripts/compare_planners.py` 固定日程、独立 Incident/Session/快照、保存 events/messages/final_view；`evaluation_judge.py` 与 `grade_diagnosis.py` 仅离线读答案。不给正式 Agent 答案；不复用其 Kubernetes、AWS Bedrock、身份系统或原始思维链记录。当前候选真值未经专家审核，不沿用“注入答案必然正确”的假设。 |

各源码与许可证的永久链接都在 manifest，对应路径不是仅参考 README 的推测。

## Planner 是否过度设计

有可检验的负担迹象，尚无足够对照证据可直接删除。Phase 2D 三个 dev Run 各 12 次请求，均没有 FINALIZE；模块例出现 BLOCKED 依赖跳步被拒。耗时还包括多份 SOP 读取、缺失现场条件、人工等待后证据过期，不能全部归因于计划协议。

保留三个策略：

- `current`：假设增量 + 计划增量 + Action，仍验证已完成步骤不变及依赖。
- `react`：模型只选 Action；不发送显式计划/假设，不允许输出这些字段。程序生成仅用于执行账簿的步骤，无诊断路径替模型决定。
- `lightweight`：模型给当前目标、必要的候选更新和 Action；程序分配步骤 ID，维护执行状态，不要求模型写完整计划或依赖。当前复用有引用校验的 HypothesisUpdate，未继续压缩成另一套复杂候选协议。

三者同一模型、工具、知识、模拟器、Operator 和校验，均可选最多三个独立工具；依赖关系需要前轮先取得结果，不能在同批查询尚未发现的对端。新字段进入版本 manifest，旧 Run 不会静默切策略。默认策略暂时保持 current，批量上限默认 1，2/3 仅显式实验启用；最终选择依据真实结果和复核，而非简短协议的直觉。

## 执行与预算原型

一次批次先完整验证，子调用 ID 为 `run:decision:tool:ordinal`；每项复用原 tool_calls 唯一键、结果与证据来源。顺序执行，任何一项失败不伪装成功；进程死亡后从官方 execute_tool checkpoint 继续，已保存项读缓存，只执行缺项。批次结果通过原 observe 逐项转证据；每个步骤独立 DONE/BLOCKED。没有新表或自研 Checkpoint。

行动预算按工具项数计费（不是把三个工具算成一个）。现有 max_actions / max_decisions / max_model_calls、连续非法、无进展及执行时间保护保留；在达到上限之前预留终止决策机会，最后逻辑决策或最后可用 HTTP 仅允许 FINALIZE/ESCALATE。行动余量只剩 1 时也进入终止模式，保留硬终止保护，不消耗最后工具额度。FINALIZE 原证据与适用知识校验继续适用；末轮不是强迫模型给根因。

预算包含系统、输出 Schema、工具参数和行动空间开销；轻量策略移除计划 Schema 与重复状态。原始计划/证据不被压缩覆盖。NO_DATA/失败结果保留在业务 ToolCall，以原始结果引用组装缺失状态和冷却条件，不伪装成测量证据。HTTP 数来自 model_call，逻辑决策来自 checkpoint budget（界面显示），工具数来自独立完成记录，Token 来自提供商 usage，模型/工具/端到端时间分别记录。缺 usage 不猜金额。

## 离线 Judge 边界

确定性工程、词项/数值代理、Judge 语义和人工结论分别保存。Judge 分开根因类型与定位，必要发现 met/partial/missed，检查额外断言、错误根因、修复合理性；程序校验原句确实在报告、证据 ID 存在、必要发现无遗漏。能引用原句不证明语义正确，否定和推测仍须 Judge/人工判断。

Judge 输入隐藏答案只发生在独立离线脚本，不写回 Agent、知识或正式诊断报告。首批 rubric 仅三个 dev 场景，均标候选未审核；无已接受的模型终止草案时直接记 no_answer（FINALIZE 草案与主动 ESCALATE 理由均可离线评分），不靠观察工具轨迹补答案。人工字段初始 null；同模型自评标 SAME_MODEL_UNCALIBRATED，允许显式指定不同 Judge 模型，不声称已完成专家校准。

实测与命令见 [阶段交付记录](phase2e-harness-delivery.md)。
