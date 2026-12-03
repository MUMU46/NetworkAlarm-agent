# 原 20 条候选集的历史说明

以下为扩充前的数据说明，保留原始语境和当时的评估口径。最新数据、正确的 Hit/Recall 定义及运行命令以 [当前数据说明](README.md) 为准。

# 测试集与评估数据说明

当前独立构建的数据文件是 **20 条知识检索候选集**，用于比较检索方法。它由开发者参照已有手册拟定，**尚未经过领域工程师审核，不是正式金标准，也不是模型训练数据**。另有三类模拟故障的诊断输入和现场反馈，保存在浏览器验收脚本中；两者分别评估知识检索与完整诊断流程。

本说明按 2026-12-03 的实际文件和评估脚本编写，没有新增或改写测试样本。

## 1. 文件位置

本机项目根目录：

```text
/home/ubuntu/Mumu/告警故障处理系统/NetworkAlarm-agent
```

| 内容 | 相对项目根目录的路径 |
|---|---|
| 本说明 | `evals/README.md` |
| 检索候选集原始 JSON | `evals/retrieval-candidates.json` |
| BM25 / Dense / Hybrid / Rerank 评估脚本 | `scripts/evaluate_retrieval.py` |
| 整篇与 Parent-Child 的受控 BM25 对照脚本 | `scripts/evaluate_structure.py` |
| 已运行的检索评估结果及逐条排名 | `artifacts/rag/retrieval-evaluation-v2.json` |
| 已运行的结构对照结果及逐条排名 | `artifacts/rag/structure-evaluation.json` |
| 三类模拟报障、现场反馈及真实浏览器验收逻辑 | `scripts/real_model_acceptance.py` |
| 供工具查询的模拟告警、设备、功率、配置与拓扑 | `simulator/environment.py` |
| 工具注册、参数校验、结果复用与执行入口 | `src/netops/tools/gateway.py` |
| 最终普通报障的三条真实模型轨迹 | `artifacts/real-model-20261203T062345190682Z/` |
| 最终附加知识问题组的三条真实模型轨迹 | `artifacts/real-model-20261203T063008568324Z/` |
| 账户恢复后全部实验汇总 | `artifacts/rag/account-restored-revalidation.json` |
| 真实模型复验介绍与失败分析 | `docs/phase2c-real-model-revalidation.md` |

原始知识根目录为 `/home/ubuntu/Mumu/告警故障处理系统`。样本中的 `gold_sources` 相对于知识根目录，不是相对于 `evals/`。实际运行由 `KNOWLEDGE_ROOT` 配置解析。`artifacts/` 是本机运行产物目录，受 Git 忽略；数据集和本说明属于项目源码文件。

## 2. 数据长什么样

以下为原文件中的两条样本节选；原文件共 20 条：

```json
{
  "status": "DRAFT_REQUIRES_DOMAIN_HUMAN_REVIEW",
  "created": "2026-12-03",
  "notes": "开发者根据源文档拟定，单一目标来源，尚未穷尽同义相关文档；禁止作为正式准确率。测试查询不含告警码。",
  "queries": [
    {
      "id": "OTN-RLOS",
      "library": "OTN",
      "query": "接口收不到光，哪些原因和影响需要逐项排查？",
      "gold_sources": [
        "OTN告警性能知识库/02-告警处理/RLOS.md"
      ],
      "split": "test"
    },
    {
      "id": "OTN-D-线路故障排查",
      "library": "OTN",
      "query": "整条链路业务中断和多波通道误码的排查流程有何不同？",
      "gold_sources": [
        "OTN告警性能知识库/04-附录/D-线路故障排查.md"
      ],
      "split": "test",
      "long_flow": true
    }
  ]
}
```

第一条期望检索到 OTN 库的 `RLOS.md`；第二条期望检索到包含完整排查流程的附录 D。数据只标记“应找哪篇来源”，没有写入标准诊断答案、维修动作或标准回复。

### 字段含义

| 字段 | 含义与实际用途 |
|---|---|
| `status` | 整体审核状态；当前为待领域人工审核，评估报告保留该状态 |
| `created` | 候选集创建日期 |
| `notes` | 标注来源和使用限制 |
| `queries` | 待评估样本数组 |
| `id` | 样本唯一标识，用于关联结果；可以含告警码，但不作为检索输入 |
| `library` | 检索适用知识库；脚本将其直接传入元数据过滤，未测试从未知设备自动判断知识库 |
| `query` | 实际发送给检索器的自然语言问题，当前查询文本不直接包含目标告警码 |
| `gold_sources` | 开发者拟定的候选相关来源列表；当前每条仅一个来源，仍待专家确认 |
| `split` | 当前全部为 `test`；评估脚本遍历全部 `queries`，尚未实现按此字段筛选 |
| `long_flow` | 部分附录/信号流的长流程样本标记；缺省视为未标记，当前脚本不根据此字段改变评分 |

检索调用仅使用 `query` 和 `library`。`id`、`gold_sources` 和 `long_flow` 不用于生成检索查询，不向诊断 Agent 注入标准答案。

## 3. 覆盖范围

| 知识库代码 | 对应目录 | 样本数 |
|---|---|---:|
| `OTN` | `OTN告警性能知识库` | 8 |
| `FW` | `FonsWeaver告警性能知识库` | 5 |
| `CT` | `CiTRANS600告警性能知识库` | 3 |
| `R800` | `CiTRANSR800告警性能知识库` | 4 |
| 合计 | 四个设备库 | 20 |

内容分布为告警 MD 12 条、附录 MD 5 条、信号流 MD 3 条，其中 8 条带 `long_flow=true`。20 个样本使用 **8 种不同查询文本**；重复问题用于检查同一症状在不同设备库下的适用性过滤，不能当作 20 个相互独立的问题。

| 查询主题 | 涉及库 | 样本数 |
|---|---|---:|
| 接口收不到光 | OTN、FW、CT、R800 | 4 |
| 对端发送激光器失效 | OTN、FW、CT、R800 | 4 |
| 机框风扇异常 | OTN、FW、R800 | 3 |
| 设备温度超过上限 | OTN | 1 |
| 保护倒换触发条件 | OTN、FW | 2 |
| 自动激光器关断及恢复条件 | OTN、FW | 2 |
| 线路中断与多波通道误码流程 | OTN | 1 |
| 分组告警传播、检测周期与使能条件 | OTN、CT、R800 | 3 |

本次文件检查确认：20 个样本 ID 无重复，全部候选来源文件存在。

当前候选集没有性能 MD 样本、无答案查询、未知设备库、带噪声/歧义报障或对抗性查询。SOP MD / SOP JSON 不在混合检索评估目标内；它们的精确访问、结构导航与引用校验由工程测试覆盖。

## 4. 如何评估与查看结果

`evaluate_retrieval.py` 对同一批样本分别执行 BM25、Dense、BM25 + Dense + RRF、Hybrid + Rerank，并保存整篇 Parent 的 BM25 对照。`evaluate_structure.py` 另做相同库、元数据、分词，并统一取 20 个去重 Parent 的受控结构比较。

当前评分以返回 Parent 的 `source_path` 是否匹配 `gold_sources` 为依据：

- `parent_recall_at_5/20`：前 K 个返回来源中是否命中至少一个候选来源，再对问题平均。当前单目标标注下相当于命中率；若以后标多个相关来源，该实现仍是“至少命中一个”，不是所有相关来源的完整 Recall。
- `mrr_at_20`：第一个命中候选来源的排名倒数，未命中计 0，再对问题平均。
- `wrong_library_rate`：返回父块中设备库不匹配的比例，不能代替同库内具体型号的全面适用性评价。
- `returned_parent_exact_integrity`：父块正文与清洗后的源文件全文一致；它不是流程技术正确性或条件分支正确理解的人工评分。
- 延迟与 GPU 指标：分别记录检索耗时、冷暖加载和推理显存等运行信息。

结果文件的 `ablations` / `metrics` 存汇总，`traces` 按方法保存逐题 ID、候选来源、实际返回来源、耗时等；检索报告另有父子命中及版本化引用、`gpu_inference` 和限制说明。可以用样本 `id` 对照 JSON 数据逐项复核。

复跑命令如下，本次只编写说明，未重新启动评估或调用模型：

```bash
cd /home/ubuntu/Mumu/告警故障处理系统/NetworkAlarm-agent

# 需要现有 PostgreSQL、READY 索引和正确的本地模型/GPU 配置。
# 使用新的报告名，保留既有实测文件；这些检索脚本不调用 DeepSeek。
conda run --no-capture-output -n netops-agent python scripts/evaluate_retrieval.py \
  --dataset evals/retrieval-candidates.json \
  --report artifacts/rag/retrieval-evaluation-review.json

conda run --no-capture-output -n netops-agent python scripts/evaluate_structure.py \
  --dataset evals/retrieval-candidates.json \
  --report artifacts/rag/structure-evaluation-review.json
```

## 5. 供工具查询的模拟网管数据

**已有模拟网管数据，且真实模型模式也通过工具查询这些数据。** 数据定义在 `simulator/environment.py` 的 `SCENARIOS` 和 `seed(scenario)`，不是上面的检索候选集，也不是人工 ODF 反馈。当前没有单独维护的模拟告警 JSON/CSV 文件。

新建 Incident 时，Runtime 根据场景生成一份独立快照，保存到 PostgreSQL 的 `simulator_instances.state`（JSONB），以 `incident_id` 关联。工具执行时，ToolGateway 从该 Incident 的快照创建 `NetworkEnvironment` 并查询，结果保存到 `tool_calls`，之后由 observe 节点转换为证据。因此服务重启后仍读取原故障的快照，不会重新随机生成场景。

### 可查询对象与工具

当前模拟两个设备 `RO002/P1`、`RO001/P1`，型号均为 `FONST 3000 OTN`、受管状态为 true；链路 `L1` 连接两端 P1，全长 64 km。

| 工具 | 可返回的模拟数据 |
|---|---|
| `query_alarms` | 设备当前告警码列表，如 `RLOS`、`ILS`、`LASER_TF` 或空列表 |
| `query_device_status` | 设备型号、受管状态及端口 |
| `query_optical_power` | 设备端口 RX/TX 光功率，单位 dBm，以及 `device_port` 测量位置和方向 |
| `query_config` | 当前收无光门限、批准参考门限、激光器 ON 配置 |
| `query_topology` | 链路 ID、两端设备/端口映射及链路长度 |

两端批准参考门限均为 -30 dBm，激光器配置均为 ON；RO002 发送功率固定 1 dBm，RO001 接收功率固定 -18 dBm。随场景变化的数据如下：

| 场景 | RO002 告警 | RO002 RX | RO002 当前门限 | RO001 TX | RO001 告警 |
|---|---|---:|---:|---:|---|
| `fiber` | RLOS、ILS | -48 dBm | -30 dBm | 1 dBm | 无告警 |
| `module` | RLOS、ILS | -48 dBm | -30 dBm | -42 dBm | LASER_TF |
| `config` | RLOS | -18 dBm | -15 dBm | 1 dBm | 无告警 |

例如在 `module` 场景执行：

```json
{
  "tool_name": "query_alarms",
  "arguments": {"device_id": "RO001", "port": "P1"}
}
```

模拟器返回：

```json
{
  "status": "OK",
  "entity_id": "RO001",
  "port": "P1",
  "data": {"alarms": ["LASER_TF"]},
  "source": "simulator:sim-v1"
}
```

设备/端口不存在时返回 `NO_DATA`；快照中设备不受管时返回 `UNAVAILABLE`；已知受管设备没有告警时是 `OK` 加空列表，三者区分处理。ToolGateway 另外执行工具白名单、参数、拓扑授权、超时及幂等/有效证据复用检查。

场景选择是测试人员设定模拟环境的入口，场景名和预设根因不出现在工具查询结果中。真实模型必须通过工具获得观测；界面提前选择场景不代表用户已经提供根因。

### 当前模拟数据的范围

这是三组有限的固定快照，正常运行时不会自动产生告警流、性能曲线或维修后状态变化；未接真实网管，没有修改设备或执行维修的工具。告警数据目前只有告警码列表，不是带发生/清除时间、级别、流水号的完整告警事件库。执行/证据采集时间由网关与持久化流程记录，不能当作原始告警发生时间。

ODF 实测、连接器检查、OTDR 结果仍由下一节的人工反馈提供；设备端口工具不会返回或冒充这些现场测量。

## 6. 三类诊断测试输入与轨迹

完整诊断流程使用的模拟数据在 `scripts/real_model_acceptance.py`，没有另一个人工标注诊断数据集 JSON。三例初始报障均为：

> RO002/P1 出现 RLOS 告警，部分业务中断，请查询关联设备并协助排查。

现场反馈由脚本的 `FEEDBACK` 提供，提交时附带明确标注的模拟测量时间：

| 模拟场景 | 本侧 ODF 收光 | 对站 ODF 发光 | 额外观测 |
|---|---:|---:|---|
| `fiber` | -48 dBm | 1 dBm | 连接器正常；OTDR 从 RO001 向 RO002，在 63.5 km 处异常终止，链路全长 64 km |
| `module` | -48 dBm | -42 dBm | 连接器正常 |
| `config` | -18 dBm | 1 dBm | 连接器正常 |

场景选择仅控制模拟网管数据；场景标识和预设根因不注入模型上下文。模型需要根据实际工具返回和用户反馈决策，不能将该表视为真实现场测量。

脚本另支持附加知识问题、不完整反馈和首例服务重启验证。三轮可用反馈后，如果模型仍需要测试未提供的观测，保留等待状态并将该次完整流程验收记为未通过，不编造现场值。真实模型流程通过也不代表领域诊断准确率通过。

每个真实运行目录包含 `fiber.json`、`module.json`、`config.json`、`summary.json` 及实际生成的等待/报告截图。单例 JSON 保留报障/反馈消息、事件、工具与知识访问、最终 Run 视图、模型 usage、失败原因和待人工评审状态。已有失败轨迹没有删去或改为成功。

`artifacts/engineering-phase2a/` 中同名三例属于确定性 HTTP Stub 工程轨迹，明确标记 `DETERMINISTIC_HTTP_STUB_NOT_REAL_LLM`，不能与真实提供商实验混合统计。

## 7. 人工审核时应补什么

领域工程师后续需要确认每题适用设备库、查询语义和候选来源，补充其他同义相关来源，并对长流程的必要条件、跳步、关键数值、否定词和跨步骤引用给出审核依据。还需增加当前缺失的性能、无答案和歧义样本，并划分独立开发/验收集。

目前没有独立盲测集，候选来源未穷尽，开发调试已经使用过这些问题。现有数值均为开发侧暂定结果，不能作为正式检索准确率、诊断准确率或生产效果承诺。
