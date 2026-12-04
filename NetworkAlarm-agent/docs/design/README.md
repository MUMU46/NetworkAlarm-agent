# NetOps Agent v0.3 — Codex 阅读与实施入口

本目录为 v0.3 当前基线。2026-12-03 的新版 04 已合并原 04 与 04a，以新版 04 为唯一知识检索设计；05 为 Context Engineering 与 Memory 实施依据。不混用旧 HumanTask 或多 Worker lease 方案。

## 阅读顺序

1. [00-product-requirements.md](00-product-requirements.md)：产品范围与验收。
2. [01-system-architecture.md](01-system-architecture.md)：总体架构及技术栈。
3. [02-harness-kernel.md](02-harness-kernel.md)：七节点、五类 Action、结构化决策、PendingObservation。
4. [03-managed-runtime.md](03-managed-runtime.md)：数据库、会话、单 Worker、Job、事务、恢复与故障测试。
5. [04-knowledge-sop-rag.md](04-knowledge-sop-rag.md)：双知识通道、完整 SOP 与 RAG。
6. [05-context-memory.md](05-context-memory.md)：证据选择、Token Budget、L0–L4 压缩与恢复边界。

## 给 Codex 的实施要求

采用 LangGraph StateGraph + 官方 PostgreSQL Checkpointer；业务数据及持久化任务队列使用 PostgreSQL，单 Worker 串行执行，用户原会话反馈后恢复同一 Run。删除独立 HumanTask 系统，不做多 Worker 自动接管、租约/心跳调度、Kafka/Redis、Multi-Agent、Skill Evolution、GraphRAG、复杂 Control Plane 或自研图引擎。知识、工具和领域逻辑与 Harness/Runtime 解耦。优先简单函数、类型化数据和明确事务，不批量生成空模块。

已完成的 02A 及 Runtime 不重复建设。当前先按 05 独立验收 Context，再按统一 04 实施 GPU Agentic RAG。每阶段提供实际测试、失败项与限制；本期不实施 MCP、Multi-Agent 或长期经验记忆。真实设备接口未确认，禁止未经授权设备操作。不要把设计目标写成已完成的指标。当前目录已无废弃 04a 文件。

## v0.3 变更

- 删除 HumanTask 实体及 prepare_human_task 节点，保留 PendingObservation 与 LangGraph interrupt；反馈走原会话。
- 单 Worker 串行执行，短事务队列；取消多 Worker 租约自动抢占。重启仅在旧进程已停止后恢复，歧义进入 RECOVERY_REQUIRED。
- 业务消息、Job、等待状态发布的事务及图恢复判定正式明确；图 checkpoint 是执行状态权威来源，业务事件不用于重放。
- 数据库 schema 和 API 为逻辑契约；锁定版本的恢复行为、故障注入结果、证据/工具详细 schema、检索参数仍需实际验证。

实施与实测记录：[Context 阶段](../phase2b-context-delivery.md)、[GPU RAG 阶段](../phase2c-rag-delivery.md)。工程通过与真实模型质量验收分开记录。

最新部署与真实模型状态：[账户恢复后的复验](../phase2c-real-model-revalidation.md)。

后续模拟器、候选数据与真实诊断可靠性实测：[阶段 2D](../phase2d-simulator-evaluation-delivery.md)、[评估数据说明](../../evals/README.md)。

2026-12-04 Harness 增量原型：[源码与设计取舍](../phase2e-open-source-review.md)、[交付与失败实测](../phase2e-harness-delivery.md)。保留七节点，批量是可选 Action 封装；三策略共用 Runtime。当前与轻量协议的效果尚未验收，默认 current + 单工具，不能将对照目标当成已验证架构结论。
