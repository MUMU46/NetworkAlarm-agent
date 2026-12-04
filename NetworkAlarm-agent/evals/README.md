# 模拟网管、检索与诊断评估数据

本期提供 **14 类、48 个模拟场景实例，200 条新版检索候选，60 个独立诊断任务**。所有新增根因、相关来源和合理路径都是开发侧模拟候选，尚未经过领域专家审核，不是正式金标准或训练数据。

项目根目录：`/home/ubuntu/Mumu/告警故障处理系统/NetworkAlarm-agent`。知识根目录：`/home/ubuntu/Mumu/告警故障处理系统`。所有知识来源路径相对于知识根目录。

## 文件入口

| 文件 | 内容 |
|---|---|
| [simulator/data/topologies.json](../simulator/data/topologies.json) | 4 设备、每设备 2 端口、3 条链路的基础拓扑 |
| [simulator/data/scenarios.json](../simulator/data/scenarios.json) | 48 个可观测场景、覆盖变体、知识依据及有限时间变化；没有隐藏答案 |
| [retrieval-candidates.json](retrieval-candidates.json) | 原 20 条检索候选，文件与历史结果保持不变 |
| [retrieval-candidates-v2.json](retrieval-candidates-v2.json) | 新版 200 条检索候选，86 dev / 114 test |
| [diagnosis-candidates.json](diagnosis-candidates.json) | 独立的 60 个诊断任务，42 dev / 18 test；含评估专用隐藏答案 |
| [operator-observations.json](operator-observations.json) | 按场景保存可提供的现场观测，供测试 Operator 按请求选择 |
| [datasets-v2-manifest.json](datasets-v2-manifest.json) | 已冻结数据文件 SHA256，包含原 20 条数据的指纹 |
| [schemas/](schemas/) | Network、Scenario、RetrievalSample、DiagnosisTask 的 JSON Schema |
| [src/netops/evaluation.py](../src/netops/evaluation.py) | 候选集类型校验、分组隔离校验和离线指标 |
| [历史 20 条说明](README-v1.md) | 扩充前的历史介绍；当时的指标名称不代表当前评分定义 |

`artifacts/` 内的实验结果为本机运行产物，受 Git 忽略。完整实现与实测结果见 [阶段交付记录](../docs/phase2d-simulator-evaluation-delivery.md)。

## 模拟数据如何进入 Agent

```mermaid
flowchart LR
  T[基础拓扑＋可观测场景] --> S[Incident 独立 JSONB 快照]
  S --> G[只读 ToolGateway]
  G --> E[原始工具结果与 Evidence]
  E --> A[Agent]
  P[PendingObservation] --> O[测试 Operator]
  F[现场观测文件] --> O
  O --> U[仅所请求的反馈消息]
  U --> A
  H[隐藏根因与评估要求] --> V[离线评估器]
  A --> V
```

Runtime 只读取前两个模拟数据文件，不读取诊断答案或现场观测文件。快照不包含场景 ID、标签、类别、知识依据或隐藏根因；图 State 与模型输入不接收这些答案。评估文件也不在知识索引白名单内。

场景覆盖光纤中断、衰耗、连接器污染、本端模块、对端模块、激光器关闭、门限、性能、关联告警、设备环境、不可达、未知、冲突和间歇变化。每类 3 个基础实例共 42 个，再加 6 个独立端口上的多故障实例，共 48 个。旧 `fiber/module/config` 保留原 v1 快照形状，其余使用多端口 v2；旧 Incident 不重新播种。

工具保留原五种，增加同样只读、同样设备/端口参数的 `query_performance`。v2 告警返回告警码列表和结构化记录（级别、对象、端口、发生时间及关联组）；性能返回指标、单位和统计窗口。设备不存在、不可达、测量不可用和已查无告警分别表达。模拟数值是实验设定，不作为厂家通用阈值。

部分变体提供过期缓存，或在快照 epoch 后 15/30 秒发生确定性变化。缓存测量时间不随查询刷新；新工具行 ID 不等于新观测。快照和时间表持久化，重启不重置。当前仍不是物理仿真引擎：没有随机告警流、写设备、维修操作或自动物理传播。

## 新版检索候选格式

每条包含：

| 字段 | 含义 |
|---|---|
| `id/query/query_type` | 稳定样本 ID、实际查询、查询类型 |
| `route` | `known` 已知库、`predicted` 根据设备提示走原注册表、`unknown` 需先消歧、`exact` 精确 SOP 路由 |
| `library/device_hint` | 提供给被测路由的输入；未知库不偷用评估答案 |
| `expected_libraries` | 评分所用的适用库，不传入检索器用于选择答案 |
| `relevant_sources` | 多相关来源，包含路径、1～3 级相关性、必要章节、依据及源文件 SHA256 |
| `group_id/split/review_status` | 联合分组、dev/test 和待人工审核状态 |
| `answerable/expected_status` | 应否有答案，以及 OK / NO_MATCH / SCOPE_REQUIRED |

本期按四库分层选择 88 个主要来源，每来源两种查询，共 176 条；另有 12 条精确路由、12 条无答案问题。类型计数：普通告警 40、模糊报障 40、同义/改写 32、性能 32、型号未明 16、长流程 16、精确 12、无答案 12。46 条标注多个相关来源；次要来源主要由原文显式引用产生，仍需专家判定其相关性。

示例可直接查看 `retrieval-candidates-v2.json` 中 `relevant_sources`：每个相关来源都单独保存 `grade`、`required_sections`、`basis`、`source_sha256`，不再用一个目标文件冒充穷尽标注。精确路由的目标是实际 SOP JSON；它们不进入混合索引。

文档、告警/性能家族与重复查询建立连通分组后统一划分 dev/test。显式引用可能把多个家族合并到同组；同一来源、同一家族或相同查询不会跨集合。候选查询由源文档定义改写，包含手册用语，不能当作独立采集的真实用户报障。

### 评分定义

- **Hit@K**：至少命中一个相关来源的问题比例。
- **Parent Recall@K**：每题命中的相关来源数量 / 该题标注的全部相关来源数量，再对有相关来源的问题平均。
- **MRR@20**：首个相关来源排名倒数的平均值。
- **nDCG@K**：按相关性等级计算，增益为 `2^grade-1`。
- **章节覆盖**：命中 Parent 实际可提供的必要章节比例，不等于模型已经读取、理解或使用这些章节。
- **错误型号/库召回率**：目前只能以库不适用作为代理；同库内精确型号标签不全，不能据 0 值声称全部型号适用性正确。
- **无答案准确率**：无答案样本是否原生返回 NO_MATCH 且没有返回父块；没有用标签调分数阈值制造通过。

语义方法比较仅汇总 known/predicted；unknown 和 exact 分开报告。predicted 当前是原注册表的确定性设备别名解析，不是另一个 LLM。unknown 直接 SCOPE_REQUIRED，不猜库；exact 走原 KnowledgeService 的 SOP 路由，不调用 GPU。

四种语义方法均用每路 60 个原始候选、融合后最多 20 Child、每父最多 2 Child、返回最多 20 Parent；Hybrid 的两条召回路各有 60 个候选。整篇与 Child 的受控 BM25 对照另以完整候选排序、去重后 20 个 Parent 比较，只记录排序延迟，不与完整检索延迟混为同一实验。

## 独立诊断候选格式

`diagnosis-candidates.json` 的每个任务包含初始报障、场景 ID、目标、隐藏根因、现场观测 ID、必要证据类型、非唯一合理路径、预期终止、难度、任务类型、分组和审核状态。

隐藏根因保存在 `hidden_root_causes`，仅离线评分器读取。Runtime 收到的只有 `initial_report`、`target` 和模拟场景选择；Operator 收到的只有 PendingObservation 和允许提供的现场观测，不接收根因或合理路径。

60 个任务由 42 个基础变体及 18 个挑战组成。挑战含 6 个误导报障、6 个现场不可测、6 个多故障；基础变体另覆盖未知、冲突、过期与状态变化。按家族分组，42 dev / 18 test。预期终止允许 SUSPECTED、INCONCLUSIVE、ESCALATED 和 WAITING_HUMAN，未要求全部给出疑似根因。

`reasonable_paths.exclusive_path=false`，不限定固定行动顺序；必要工具/现场证据是开发侧待审核要求。当前离线根因匹配仍是保守词项代理，不能正确判断全部否定词、归因或额外无依据主张。最终领域正确性仍需人工逐条审核。

## Operator 与可靠性评估

[simulator/operator.py](../simulator/operator.py) 根据请求字段、正向指令、对象、端口、ODF 位置及方向，从场景数据中选取现场观测。未请求的对端功率、连接器、OTDR 不提前提供；可选 OTDR 不因出现“测试起点”就泄漏断点。不存在的波长等字段保持未知，不补数值。它只服务测试，前端仍由真实用户提交现场反馈。

原浏览器脚本默认使用该 Operator；`--legacy-feedback` 仅复现旧固定字符串。工程测试、模型 FINALIZE 的诊断草案、程序算术比较和系统终止分别记录。真实模式不再调用旧固定 -30/-5 dBm 规则生成根因；这些规则仅保留给明确标注的 Fake 兼容测试。

真实模型开发组预先固定为 `diag-config`、`diag-module`、`diag-environment`；每 Run 最多 12 次调用/决策/行动，整个开发实验最多 36 次 HTTP，现场反馈尝试最多 3 次。Operator 字段匹配修正后，使用剩余预算恢复原 Run，未重置计数或新建重复样本。当前 **36 次调用、245097 Token、零 FINALIZE**，三个最终报告均 INCONCLUSIVE；固定 18 条诊断 test 未执行。

这些是有限预算和未审核候选下的失败/未完成记录，不是正式诊断准确率。开发门禁要求所有样例满足代理检查且至少两个实际 FINALIZE；全部等待不会被称为协议稳定。

## 查看结果与复现

已有结果：

| 路径 | 内容 |
|---|---|
| `artifacts/phase2d/data-validation.json` | Schema、来源、分组、根因隔离与数据指纹审计 |
| `artifacts/phase2d/retrieval-dev.json` | 86 条开发查询的四种方法、路由分组及逐题排名 |
| `artifacts/phase2d/retrieval-test.json` | 114 条测试查询的同口径结果 |
| `artifacts/phase2d/structure-all.json` / `structure-by-split.json` | 受控结构对照及分集合汇总 |
| `artifacts/phase2d/diagnosis-verification.json` | 三个真实 Run、预算、上下文与实际用量核对 |
| `artifacts/diagnosis-20261203T084133411846Z/` | 初次开发实验，保留 Operator 初版缺陷与未完成快照 |
| `artifacts/diagnosis-resume-20261203T084903817799Z/` | 修正 Operator 后继续原两个 Run 的结果，原记录不覆盖 |

```bash
cd /home/ubuntu/Mumu/告警故障处理系统/NetworkAlarm-agent
# 可重复生成相同内容；不同内容会拒绝覆盖，后续数据变更应发布新版本。
conda run --no-capture-output -n netops-agent python scripts/build_candidate_data.py
conda run --no-capture-output -n netops-agent python scripts/validate_candidate_data.py
scripts/test.sh -q

# 只做本地检索，不调用 DeepSeek；报告路径须未存在。
conda run --no-capture-output -n netops-agent python scripts/evaluate_retrieval.py \
  --split dev --report artifacts/phase2d/retrieval-dev-new.json
conda run --no-capture-output -n netops-agent python scripts/evaluate_structure.py \
  --split test --report artifacts/phase2d/structure-test-new.json

# 以下会创建新的真实付费实验。先确认本项目服务停下，评估器占用原单 Worker 锁。
scripts/stop.sh
conda run --no-capture-output -n netops-agent python scripts/evaluate_diagnosis.py \
  --phase dev --call-budget 36
scripts/start.sh
```

原会话评估恢复使用 `--resume-report <原summary.json>`，会核对原预算、版本、数据指纹与当前 Run 调用计数；不会新建 Incident 或重置预算。最初未记录独立现场数据指纹的报告还须提供 `--fixture-manifest <当时data-validation.json>`。已推进的旧报告不能再次当作恢复起点。

只有开发门禁通过，`--phase test --dev-report <通过门禁的summary.json>` 才允许进入固定测试集。默认总预算 36 次不能跑完 18 条测试，剩余项目会明确记为未运行；不要把部分执行当作全套通过。现阶段没有执行这一步。

## Phase 2E：离线语义评分与决策策略原型

`diagnosis-rubrics-dev.json` 是门限、对端模块、设备环境三个 dev 任务的必要发现/错误根因/修复候选；`judge-calibration-candidates.json` 含六条否定、推测、错误对象及不安全修复表达，都是待人工审核的候选。原 20/200 检索集及 60 诊断任务、划分和指纹不覆盖。

`scripts/compare_planners.py --prototype` 仅运行首个 dev 场景的三策略、每个最多 12 HTTP，先保存日程，再创建独立 Incident/Session/快照；其余六组合显式未运行。失败后不自动扩大或反复抽样。`scripts/grade_diagnosis.py --input <summary.json> --call-budget 3` 是离线入口，复用已有 JSON Adapter，隐藏答案不会进入正式 Agent；程序检查原句、证据 ID、同端口数值关系，Judge 做语义评级，`human_verdict` 留空供真实人工复核。无已接受的模型终止草案直接 no_answer；接受的 ESCALATE 理由也可评分，不强制输出 SUSPECTED。

实测及局限见 [Phase 2E 交付](../docs/phase2e-harness-delivery.md)：一例 ReAct 报告有算术方向错误，Judge 虽指出问题也自行算错，不能当金标准。本轮没有开展正式 test 或额外付费 Judge 校准。
