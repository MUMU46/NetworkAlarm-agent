# 第二阶段 A：真实模型决策准备与 Harness 强化

日期：2026-12-01（Asia/Shanghai）。基于第一阶段源码、交付记录与 `docs/design/` v0.3 增量开发。

后续已使用有效 Key 开展真实诊断与修复验收，当前功能清单、问题与结果见 [真实模型复核与功能验收](phase2a-acceptance.md)。以下记录保留各次交付时的历史状态。

**状态：工程实现与确定性回归通过，真实 DeepSeek 验收待 API Key。** 本次没有发出真实模型请求；不得把下面的 HTTP Stub 测试、合成 Token 或 Fake 浏览器结果写成真实模型效果。

以上为工程交付时状态。后续用户已填写 Key 并启动真实模式，但认证检查返回 401，真实决策验收仍未通过；详见文末认证排查记录。

## 保留的部署和架构

- 继续使用 Conda `netops-agent`、Python 3.12.16、现有用户级 PostgreSQL 14.24 + pgvector 0.8.1。
- 七节点 `initialize / decide / execute_tool / retrieve / wait_human / observe / finalize` 不变。仍使用官方 PostgreSQL Saver、同步 durability、同 Run Interrupt/Resume、单 Worker 和既有业务事务。
- 无新增数据库表/迁移，无依赖新增，无 Multi-Agent、Reflection、独立 Replanner、RAG、Rerank、MCP 或 GPU 推理模块。
- Fake 保留为显式测试模式；现有知识库、父仓库工具及原有未提交修改保留。

## 实际修改

| 部位 | 增量行为 |
|---|---|
| `.env` / `.env.example` / `config.py` | 默认端点 `https://api.deepseek.com`，模型 `deepseek-flash`；Key 留空，本机 `.env` 权限 0600；显式模式、超时、尝试次数、输出长度、思考模式、每 Run 请求上限配置 |
| `agent/model.py` / `actions.py` | 仅保留 Chat Completions JSON Output 路径；五类 Action 与嵌套 SOP 身份的 Pydantic Schema 校验，空白/截断/拒绝/格式错误不作为有效决策 |
| `agent/graph.py` | 原 decide 内有界纠错；返回可操作的字段/行动错误，最多连续两次非法后升级；Provider 永久失败或重试耗尽后证据不足结束；无 Fake 回退 |
| `agent/planner.py` | 有效旧证据优先复用；同查询刷新需原因及更晚观测；稳定行动签名不受步骤改名和刷新措辞影响；支持支持/反对/冲突根因状态，保留完成步骤并替换未执行步骤 |
| `domain/observations.py` / `diagnosis.py` | 光传输自然反馈的有界解析：端点/位置/类型/值/单位/时间原文/来源；保留 source span、unknown、conflicts；新旧人工读数冲突时不输出线路数值指示；刷新后的配置取最新读数；报告最高 SUSPECTED |
| `agent/context.py` | 当前目标、假设、计划、最新相关工具证据、仍需显示的人工证据、历史证据引用、一个当前完整 SOP、已取 SOP 身份、工具 Schema、待观测请求及最近六条相关反馈；不重复注入所有旧工具正文和所有完整 SOP |
| `repository.py` / `runtime/service.py` | 反馈保存 PendingObservation 来源；Evidence 对应原消息；每次模型 HTTP 尝试审计、Run 聚合次数/Token/延迟；实际模型名从 Run 固定版本清单读取 |
| 前端 | 显示选中 Run 的实际模式与模型名，真实模式显示请求次数/Token/累计延迟和未知用量次数；保留原有历史与反馈流程 |
| `scripts/check_model.py` | 默认只检查本地配置；后续新增 `--probe` 可选官方 `/models` 认证检查。两种方式均不输出 Key；失败返回 2 |
| `scripts/real_model_acceptance.py` | 等待 Key 后通过实际前端跑三场景，原会话反馈、首场景真实进程重启、轨迹/截图/失败样本导出；效果复核单列，不把流程通过当准确率 |

## 模型配置与失败处理

本机 `.env` 已预置端点、模型和所有运行参数，仍为 `MODEL_MODE=fake`，`MODEL_API_KEY` 为空。用户填写 Key 后设置 `MODEL_MODE=openai`，执行：

```bash
conda run -n netops-agent python scripts/check_model.py
scripts/stop.sh
scripts/start.sh
conda run --no-capture-output -n netops-agent python scripts/real_model_acceptance.py
```

默认非思考模式、每请求 45 秒、最多 2 次 HTTP 尝试、输出 4096 Token、每 Run 最多 60 次 HTTP 请求。暂时失败重试仅针对超时/传输错误、408、429、500、502、503、504，带短有界退避；不对 Key/权限/请求参数错误进行盲目重试。网络未知用量保留未知，不发送原始错误正文给模型。Schema/行动校验失败由 Harness 的下轮 decide 带错误纠正，避免适配器和 Harness 各实现一套结构纠错循环。

JSON Output 只保证 JSON 形态，不能替代本地 Decision、工具白名单、参数、证据和 SOP 校验。官方当前接口支持 `deepseek-flash` 和 JSON Output，因此沿用一种实现，不添加未经使用的框架：[JSON Output 文档](https://api-docs.deepseek.com/guides/json_mode/)、[Chat Completions 文档](https://api-docs.deepseek.com/api/create-chat-completion/)。真实可调用性仍必须以填写 Key 后的请求结果为准。

## 确定性工程验证

实际运行 `scripts/test.sh -q`：**77 项通过（58 单元 + 19 PostgreSQL 集成）**，包含原有 24 项测试。前端 TypeScript + Vite 构建、Ruff 检查和 pip check 通过，未改变依赖锁。测试只清理 `netops_test`，不清理实际业务库。

新增覆盖：

1. 真实适配器的五类 Action JSON 响应解析、嵌套 Schema、非法字段、截断/拒绝输出及调用统计。
2. 429/503/网络超时有界重试；400/401/403 不重试、不回退；调用上限、缺失或部分 usage、异常响应 envelope。
3. 三种相似初始报障按可见观测产生不同路径；模块场景反证初始线路假设，旧待执行步骤 SUPERSEDED，已完成步骤保留。
4. 自然反馈的同义端点、光纤配线架、Unicode 负号、单位、原文时间及来源片段；缺单位/位置/对象、错端口、模糊/示例/历史/范围读数及冲突保护。
5. 未注册工具、非法参数、伪造证据引用、无依据重复查询、无新证据的重复行动及预算终止。
6. `MODEL_MODE=openai` 下关闭应用与数据库连接后，由官方 Saver 加载同一个人工等待点，原会话恢复同一 Run。这里的 HTTP 是 Stub，不是 DeepSeek；验证的是适配器与 Runtime 工程契约。

工程轨迹导出到 `artifacts/engineering-phase2a/`，标记 `DETERMINISTIC_HTTP_STUB_NOT_REAL_LLM`，不计为真实模型轨迹：

| 场景 | 自动查询数 | Stub HTTP 请求数 | 分歧和人工步骤 | 结果 |
|---|---:|---:|---|---|
| fiber | 6 | 9 | 双端网管功率后请求 ODF，保留 line-check | SUSPECTED |
| module | 7 | 10 | 对端功率异常后查对端告警；线路假设有反证，转 check-transmit | SUSPECTED |
| config | 5 | 8 | 门限观测改变计划，转 check-config | SUSPECTED |

上表行为由明确的测试策略产生，只证明 Harness 能接受和执行这些决策变化；不能证明 LLM 已学会这些路径。策略仅存在测试文件，不进入 Agent 核心。报告的光传输数值指示为保守领域规则，也不是模型效果评估。

## 当前服务与浏览器兼容性

实际运行现有 `scripts/browser_smoke.py` 通过：八次工具查询 → WAITING_HUMAN → 页面刷新 → 停止并启动 API/Worker/Web → 原 request_id 提交反馈 → 同一 Run 生成报告 → 再次刷新，JavaScript 异常为 0。

- 本轮 Session：`3d49d44d-0414-40c2-b619-22905d16df25`
- 本轮 Run：`8037983b-55fd-46a9-ba41-447518422607`
- 模式：Fake；结果 SUSPECTED，九条证据，Incident AWAITING_REPAIR。
- 记录：`artifacts/browser-acceptance.json`；截图：`artifacts/waiting.png`、`artifacts/report.png`。
- 第一阶段 Run `488ab639-97a3-414a-a927-4c1a9a34c59a` 实际查询仍返回 200 / SUCCEEDED；原会话、报告和 Checkpoint 未清除。
- 当前前端 `http://127.0.0.1:5173`，API `http://127.0.0.1:8000/docs`，服务保持运行。

以上是兼容性回归，**不是通过前端完成的真实模型演示**。真实 Key 未提供，真实演示及至少三条真实模型诊断轨迹目前均未取得。真实实验命令已验证在当前 Fake 模式下拒绝执行；未来实验限定官方 DeepSeek 端点，并要求轨迹中存在模型接受的 FINALIZE，不能把 Provider 失败后由领域规则生成的报告算作通过。

## 调用成本与验收未完成项

本轮真实模型调用次数为 **0**，没有本轮 DeepSeek 模型请求费用。工程 Stub 的 Token 为合成计数，不能当成真实 Token。

填写 Key 后每个 Run 的 `model_usage` 与 `model_call` 事件可用于核查请求次数、提供商 Token 和累计请求延迟。失败请求的用量可能未知，金额 `cost=null`，需要结合当时价格、账户与账单核算；不硬编码未经验证的单价。响应完成后、审计提交前发生进程退出时，本地计数可能少于提供商账单，不承诺外部调用物理 exactly-once。

仍待真实提供商完成：JSON 输出稳定性、真实自主工具选择/假设更新/路径差异、反证后的重规划、实际人工等待/恢复、三条前端轨迹及其人工质量复核、真实 Token/延迟/金额记录。真实实验脚本保留失败，不用 Stub、Fake、脚本策略或领域报告规则补成通过。

## 已知限制和结束边界

- 自然反馈解析限于现有光传输数值观测、常见相对端点和位置表达；不支持任意领域或任意自然语言。未识别内容保留原文给决策模型，请求澄清优于猜测。当前没有另建 LLM 抽取 Agent。
- 未提供带时区观测时间时，结构化时间 UNKNOWN，自然语言时间只保留原文；基础 TTL 使用接收时间。没有时区推断、完整事件时间处理或时间实体归一化。
- 本期只做最小上下文选择和 100,000 字符安全上限。不会截断 SOP 分支；超限显式结束/升级。没有 tokenizer 预算、历史压缩或 Memory 策略；多条未解决人工反馈仍可能使上下文变大。
- 领域规则未正式审核，最高 SUSPECTED；不执行修复，不标记 RESOLVED。模型建议单独标注，不作为观测事实。
- 新版 `phase2a-v1` 固定端点/模型、Prompt/Schema、生成参数和预算清单；旧版本未完成 Run 不跨版本续跑。修改 Key 本身不改变版本；切换模式/参数需要新建实验会话，不能删除版本校验。
- 第一阶段 pending writes 歧义、完整 OS kill 矩阵、单 Worker 与无分布式 fencing 的限制继续有效。
- 本阶段工程工作到此为止。等待用户配置 Key 后的真实验收，以及后续 Context Engineering / RAG 专项设计，不自行扩展其他模块。

## 后续认证排查：401

用户填写 Key 并重启后的实查结果：

- API 与 Worker 的实际进程均为 `MODEL_MODE=openai`，端点 `https://api.deepseek.com`，模型 `deepseek-flash`。
- 两进程加载的 Key 与当前 `.env` 一致；未发现重复配置项、额外空白或 Bearer 前缀。未记录或输出 Key。
- 绕过 Agent，直接以当前 Key 请求官方 `GET /models` 仍返回 HTTP 401，类型为 `authentication_error`。此请求不生成模型内容。
- 认证失败发生在诊断推理前，当前需用户在官方开放平台核对或重新创建 API Key；程序无法修复已被提供商拒绝的凭据。真实决策效果仍未验收。

现有配置脚本新增 `--probe`，默认行为仍只做本地检查；新模式向官方端点发一次模型列表认证请求，不打印异常原文、响应正文或任何密钥片段。用户更新 `.env` 后可先运行：

```bash
conda run -n netops-agent python scripts/check_model.py --probe
```

本轮针对认证探测与现有适配器运行 27 项测试，全部通过，包含 5 项新测试，覆盖认证成功、无指定模型、401、402、网络异常及密钥不泄露。未因本次 CLI 增量重跑完整 PostgreSQL 套件，也未重启正在供用户操作的服务。此前 77 项全量回归结果保持为交付基线记录。

只有认证检查成功后才重启服务、新建诊断；旧 INCONCLUSIVE 报告仍保留其原始失败结果。官方错误码说明区分 [401 认证失败与 402 余额不足](https://api-docs.deepseek.com/zh-cn/quick_start/error_codes/)。
