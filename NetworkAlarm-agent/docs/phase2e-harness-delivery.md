# Phase 2E：源码参考、决策协议对照与可靠性原型

2026-12-04。**工程增量已实现；真实模型质量未验收通过，不升级默认 Planner。** 六个参考仓库的实际源码、固定 commit、许可证和采用范围见 [源码研究记录](phase2e-open-source-review.md) 与 [来源指纹](phase2e-source-manifest.json)。没有引入新的 Agent 框架或依赖。

## 实际修改与默认行为

- `agent/policy.py`：Current、Vanilla ReAct、Lightweight 三种输出协议共用原 Graph、工具、知识、人工观测和终止校验。ReAct 只输出 Action；轻量协议输出当前目标、最多三个必要候选更新和 Action。程序生成执行步骤 ID、维护状态；模型不再写完整计划及依赖。
- `agent/model.py` / `context.py`：按策略发送可达的最小输出 Schema，明确授权设备/端口、复用证据、失败结果、就绪依赖和剩余预算。最后逻辑决策或最后可用 HTTP 只提供 FINALIZE/ESCALATE；运输重试也不能消耗为终止保留的最后请求。程序不降低原 FINALIZE 的证据引用、修复建议与适用知识要求。
- `actions.py` / `planner.py` / `gateway.py` / `repository.py` / `graph.py`：BATCH_TOOLS 封装最多三个独立只读调用，先全部校验，再顺序执行。每项有稳定程序 ID、独立 ToolCall、状态、证据来源及恢复缓存。不能在同批依赖尚未完成步骤、猜对端、动态插入前项结果或执行写操作。observe 逐项更新 DONE/BLOCKED，不改官方 Saver 或数据库 Schema。工具计数以独立持久化完成记录为准；进程若在查询后、落库前死亡，只读查询可能重做，不声称外部物理请求严格 exactly-once。
- 失败结果管理：NO_DATA 不成为正常证据，但进入相关工具状态上下文。NO_DATA 冷却 120 秒、UNAVAILABLE/TIMEOUT 冷却 30 秒，之后仍需显式重试理由；不永久封禁可能恢复的观测。成功且新鲜的证据沿用原复用/刷新判断。
- 重复控制：批次和子调用签名剔除 action/step ID，顺序改变也不改变批次身份；逐子调用检查无观测进展的重复，不能换批次绕过。
- 分开统计 HTTP 请求、checkpoint 逻辑决策、实际 ToolCall、提供商 Token、模型耗时、工具阶段耗时及端到端时间。界面增加逻辑决策展示；原消息工具结果、知识来源、报告和历史会话保留。
- 离线 `evaluation_judge.py` / `grade_diagnosis.py`：类型化根因、定位、必要发现、原句、证据 ID、额外断言、错误主因、修复合理性及人工复核槽位。程序校验原句/ID/发现覆盖，并单列同对象同端口的数值事实。隐藏答案只在离线脚本可见，不写回正式 Agent。

最终代码 `phase2e-harness-v3`。**默认 `PLANNER_STRATEGY=current`、`TOOL_BATCH_SIZE=1`**；实验能力使用 `react` / `lightweight` 和批次 2/3 显式启用。原因是批量及轻量协议还没有证明质量收益，不能直接作为默认升级。策略、批量上限、Prompt、Schema 和预算纳入版本 manifest，旧 Run 不会静默切版本；历史结果仍可读，旧未完成 Run 的跨版本推进仍会被保护机制拒绝。

保留七节点、单 Worker、Conda `netops-agent`、PostgreSQL/pgvector、原索引及权重、Incident 独立快照、幂等、PendingObservation 和 Interrupt/Resume。不重建知识库、不新增迁移或依赖锁变更。

## 工程验证

最终完整结果 **192 passed**，见 `artifacts/phase2e/engineering-tests-verified.log`；单测、真实 PostgreSQL 集成测试、官方 Saver 恢复、前端 TypeScript/Vite 构建及 Ruff 均实际运行。原 160 项覆盖保留。Fake 脚本只支持 current，不能伪装成另外两种策略的能力对照；配置会在打开数据库前明确拒绝。三项旧纠错测试的预算由 2 改成 3，保留非法字段/非法工具修正及只执行合法工具断言，新增独立末轮 ESCALATE，预期终止相应改为 MODEL_ESCALATION；不是放宽校验。

新增重点：三策略 HTTP Stub 与同 Run 人工中断/关闭重建恢复；批次执行一项后模拟进程死亡，重建后只执行缺项；独立 ID、批内依赖/未发现对象/重复/数量限制；NO_DATA 摘要与逐项 DONE/BLOCKED；冷却后显式重试；默认关闭批量；末轮 Schema 和服务端限制；运输重试保留终止请求；离线引用/原句拒绝及评估模块隔离。

浏览器只读访问第二版三份真实会话，报告、逻辑决策、模型调用和工具记录可见，无 page error：`artifacts/phase2e/ui/verification.json` 及三个截图。没有通过浏览器重新创建付费诊断。

## 固定真实开发实验与失败记录

先跑首个 dev 场景 diag-config × 三策略。每个组合只运行一次，每 Run 独立 Incident/Session/快照，同一 DeepSeek `deepseek-flash`、同一知识与工具、相同初始报障、相同 Operator、12 HTTP / 12 决策 / 24 行动额度 / 最多三次人工反馈，单次运输尝试。所有策略批量上限均为 3，仍执行相同安全校验。

第一版发现真实结果上下文/重复保护缺陷，保留原记录；只修复这些问题后，以第二个明确代码版本做一次同样的 dev 复验。不是在同版本抽样直到成功，不选择性丢弃失败。三种策略均未达质量门禁，停止扩大范围。**对端模块及设备环境的其余六个组合未运行，18 个固定 test 任务也未运行。** 当前 CLI 仅开放三组合原型，默认执行同一有界原型，不直接触发大组实验。

| 代码 / 策略 | HTTP / 逻辑决策 | 实际工具（NO_DATA 数） | 拒绝数 | 输入 / 输出 Token | 结果 |
|---|---:|---:|---:|---:|---|
| v1 Current | 12 / 12 | 17（8） | 3 | 109743 / 6177 | ESCALATED，无 FINALIZE |
| v1 ReAct | 12 / 12 | 23（13） | 1 | 57202 / 1627 | INCONCLUSIVE，末轮缺适用 SOP 被拒 |
| v1 Lightweight | 4 / 4 | 6（0） | 2 | 18763 / 1965 | INCONCLUSIVE，候选数超限及非法 JSON |
| v2 Current | 6 / 6 | 9（1） | 3 | 38022 / 2360 | INCONCLUSIVE，重复/缺失步骤及候选数组类型错误 |
| v2 ReAct | 12 / 12 | 13（1） | 2 | 77870 / 1989 | SUSPECTED；出现一个 FINALIZE，但数值方向错误 |
| v2 Lightweight | 6 / 6 | 9（1） | 3 | 31438 / 2617 | INCONCLUSIVE，复制程序 status 字段被拒 |

全部诊断累计 **52 HTTP、333038 输入 + 16735 输出 = 349773 Token**，模型请求累计 **92.84 秒**。本地业务 SUCCEEDED 仅表示报告已保存，不表示根因正确。没有程序补写正确根因，也没有通过增大输入上限或放宽引用/依赖校验得到成功。

三个第二版完整轨迹：

| 策略 | Run ID | 本地 JSON |
|---|---|---|
| Current | `f6223ae9-307d-4756-a875-72b34bbc6bc2` | `artifacts/planner-comparison-20261204T030921352429Z/01-current-diag-config.json` |
| ReAct | `bf4abc8f-044e-4033-a30f-ca860a672e4e` | `artifacts/planner-comparison-20261204T030921352429Z/02-react-diag-config.json` |
| Lightweight | `a11b2567-fd17-4307-8802-e67a0749adec` | `artifacts/planner-comparison-20261204T030921352429Z/03-lightweight-diag-config.json` |

原始第一版：`artifacts/planner-comparison-20261204T030356116437Z/`。两版都保留 preregistered、summary、完整 events/messages/final_view。汇总不重复计数，见 `artifacts/phase2e/verification.json`。

## Judge 结果与人工校准边界

实际仅调用 **1 次** DeepSeek Judge（上限 3），5219 输入 + 678 输出 = **5897 Token**，3.28 秒。其余两例没有已接受的模型终止草案，直接记录 no_answer。根因和定位分别返回 partial / correct，必要发现 met/met，原句和证据 ID 均可在原始报告及证据中找到，但不能据此宣布正确。

- 原 Agent 将 `-18 dBm` 说成高于 `-15 dBm`；正确关系是 **-18 < -15，同时 -18 > -30**。原词项/数值出现检查无法充分发现这种关系错误。
- Judge 指出了前一项问题，却又称 -18 也低于 -30，**Judge 自己同样算错**。其对两条 RO001 证据 direction 的归属也与实际字段不一致，不能自动采信。
- 保留原 Judge，另存 `artifacts/phase2e/judge-engineering-audit.json` 的确定性关系/证据核查；不修改原诊断、原评分或填写假冒人工意见。

原 Judge：`artifacts/judge-20261204T031149247478Z/summary.json`。标为 SAME_MODEL_UNCALIBRATED，`human_verdict=null`。六条否定、推测、错误对象、额外根因和不安全修复的校准候选在 `evals/judge-calibration-candidates.json`，尚未专家审核，也未运行额外付费校准。首批 rubric 仅三个 dev 场景，不能宣称已经覆盖 60 个诊断任务的语义评分。

诊断 + Judge 总计 **53 HTTP / 355670 Token**。费用未绑定价格表，金额以账单为准；不把未提供的 usage 或费用猜成 0。

## 对 Planner 的判断与保留决策

显式协议确有状态负担。最终 v3 在同一个空观测状态下估算完整序列化输入：Current 7019、ReAct 4258、Lightweight 4690 Token（UTF-8 保守估算，含系统、Schema、工具及上下文）。这说明初始协议可缩小，**不能推出诊断准确率提高**。真实实验只有一个未审核场景，受模型随机性、工具选择及先后缓存影响，不具备正式胜负结论。

当前策略出现步骤/数组维护错误，轻量策略消除了计划 ID 维护但仍复制状态字段，ReAct 能收口却算错数值。因而暂不删除 Planner，也不把“一个 SUSPECTED”当胜利。保留安全及失败结果修正；轻量和批量继续作为显式实验选项。

v3 进一步从轻量输入中移除程序维护的 hypothesis.status，明确更新字段和三个候选上限；默认关闭批量，并补运输重试终止额度保护及离线同端口数值事实。**这些最终修改通过工程验证，未追加付费抽样，不能称最终 v3 已完成真实验收。** 本轮真实原型没有走到 ASK_HUMAN，三策略中断恢复仅由真实 PostgreSQL + HTTP Stub 验证；不宣称已经完成新策略的真实提供商人工恢复验收。根因语义、修复建议、Judge 校准以及更多场景效果仍是明确限制。

## 运行命令

```bash
# 默认服务仍 current + 单工具。显式实验配置写入 .env 后重启；会改变 Run 版本。
# PLANNER_STRATEGY=react          # 或 current / lightweight
# TOOL_BATCH_SIZE=3             # 默认 1；实验最多 3
scripts/test.sh -q

# 先确认无其他用户/活跃任务；仅停止本项目服务，数据库保留。
scripts/stop.sh
conda run --no-capture-output -n netops-agent python scripts/compare_planners.py --prototype
scripts/start.sh

# 离线 Judge；使用新的输出目录，不覆盖旧报告，不写回正式 Agent。
conda run --no-capture-output -n netops-agent python scripts/grade_diagnosis.py \
  --input artifacts/planner-comparison-20261204T030921352429Z/summary.json --call-budget 3
# --judge-model 可显式选择已有提供商支持的其他模型；不在此处放 Key。
```

每次真实命令都会产生新费用；上述是复现入口，本次没有额外重复执行。环境/Key 沿用现有 .env，不打印凭证。没有扩展 MCP、Multi-Agent、Reflection、Compiler DAG、仿真引擎或新的 Memory。
