# 第一阶段交付记录

日期：2026-12-01（Asia/Shanghai）。设计基线为 `docs/design/README.md` 指定的 v0.3；任务环境要求为最新补充。

后续增量见 [第二阶段 A 交付记录](phase2a-delivery.md)。本文件保留第一阶段当时的结果；测试总数、模型适配与反馈能力的当前状态以新记录为准。`artifacts/browser-acceptance.json` 和通用截图会被兼容性回归更新，历史 Session/Run 身份以下文记录为准。

## 环境实测

- Ubuntu 22.04 x86_64，Linux 6.8；128 逻辑 CPU，AMD EPYC 7543；约 503 GiB 内存。检查时根盘余量约 214 GiB，未清理其他项目文件。
- Conda 环境 `netops-agent` 已创建，Python 3.12.16；安装项目及开发依赖，不修改 base 软件包。
- Node.js 22.22.2，npm 10.9.7，Git 2.34.1。
- NVIDIA 驱动 595.91.07，7 张 GPU（6 张 RTX A5000 24 GB、1 张 RTX PRO 5000 72 GB）；检查时 GPU 2/4/5 有显存与计算占用。本期不加载推理模型，不改驱动/CUDA。
- 未发现可复用的运行中 PostgreSQL。Docker 29.0.4 / Compose 2.40.3 可连接，但容器镜像解包因 overlay mount 权限失败。未修改 daemon；转用项目目录 PostgreSQL 14.24 + pgvector 0.8.1，实际初始化并连接成功。
- API 8000、Web 5173、DB 5432 检查时空闲，现由本项目使用；其他服务未停止。
- 下载环境原有无效 10809 代理；依赖使用命令级覆盖/清除代理完成。未改用户或系统代理配置。
- 已定位完整 BGE-M3 缓存快照，详见 README；没有下载/复制模型权重，没有安装 GPU 推理框架。HF_HOME/HF_HUB_CACHE/ModelScope 覆盖未发现。

## 已落实的架构边界与处理决定

1. 使用 LangGraph 1.2.24、checkpoint-postgres 3.2.1、psycopg 3.3.9，依赖固定在 requirements.lock。每次图推进使用 `durability="sync"`。interrupt 前一个节点生成稳定 request_id 并 checkpoint，等待节点中断前无副作用，Runtime 核实后事务发布提问。
2. 真实版本实测：无 checkpoint 的 `aget_state` 返回的 snapshot.config 仍含传入配置，不能凭 config 非空认定已开始；实现检查空 values、无 next 和 created_at。已加入 input checkpoint 续跑测试。
3. 现场规则没有经过领域专家正式审核。只实现有限光传输数值指示与显式反馈格式，不对任意自然语言或全部 SOP 声称形式化验证；报告最高 SUSPECTED。网管功率不作为 ODF 实测。
4. RESUME 的 pending writes 与消费 checkpoint 之间崩溃尚未完成完整故障注入证明。此窗口保守进入 RECOVERY_REQUIRED；不会自动重发 resume。已消费且图有后续节点则 None 续跑；已终态只发布报告。
5. 原知识库、原工具与未提交修改保留；通过薄适配调用原 registry/索引/评分规则，不让旧 WizardEngine 接管 Agent。
6. 知识版本覆盖 SOP JSON、告警 MD、索引和路由/规则；SOP 回取核查内容哈希。模型、Prompt/schema、工具和预算固定为 Run 版本清单。改变版本后不静默恢复旧 Run。
7. PostgreSQL 用户级回退是任务允许的部署方式；仍使用真实 PostgreSQL 与 vector 扩展，无 SQLite 替代。数据库进程和数据均位于项目工作目录。
8. 图与业务 SQL 不共享事务。稳定的工具/证据/报告键、消息去重和 checkpoint/Job 对账实现基础幂等；不宣称外部调用物理 exactly-once。

## 自动化验证

当前 24 项 Python 测试通过：13 项单元测试、11 项真实 PostgreSQL 集成测试。测试库与实际开发库隔离。前端 TypeScript 检查与 Vite 生产构建通过；pip check 和源码静态检查通过。

覆盖：四库同码告警型号路由、完整图/子流程/跨 SOP 引用、哈希校验、计划依赖、工具白名单与参数、未知和过期观测、三类故障的 interrupt/reopen/resume、部分反馈、进度旁路、重复/竞争反馈、取消边界、Worker 单例、等待发布前对账、消费后发布对账、工具保存后节点 checkpoint 前的复用、input checkpoint 续跑及预算终止。

这些测试使用真实数据库和官方图，不使用 SQLite；部分崩溃窗口通过在指定位置抛异常关闭应用资源再重建图测试，不等同于完整 OS kill 矩阵。真实跨进程重启与浏览器验证单独记录。

## 浏览器与服务验证

实际 Chromium 浏览器验收通过。页面提交报障后，独立 Worker 执行八次只读工具查询，加载适用 SOP，进入 WAITING_HUMAN。刷新页面保留八条工具记录；通过正式 stop/start 脚本停止并重启 API、Worker、Web 后，原消息数量和 request_id 不变。原会话提交反馈后，同一个 Run 生成 SUSPECTED 报告，保留九条观测证据，Incident 为 AWAITING_REPAIR。再次刷新仍能加载报告，JavaScript 页面异常为 0。

- Session：`ffda1394-8a09-4658-bcbb-47348b21c96b`
- Run：`488ab639-97a3-414a-a927-4c1a9a34c59a`
- 验收记录：`artifacts/browser-acceptance.json`
- 截图：`artifacts/waiting.png`、`artifacts/report.png`

验证发现并修复了立即重启时端口检查误判 TIME_WAIT 的问题，使用 SO_REUSEADDR 进行可绑定检查；实际仍在监听的其他服务会被拒绝。另修复了长会话导致三栏超出视口的问题，改为各面板内部滚动。测试浏览器缺少 libgbm/Wayland 库，按 apt 索引 SHA256 校验并仅解包到 `.runtime/browser-libs`，未安装系统包。

## 尚未实现与已知限制

- 无真实模型 Key；真实模型接口仅完成类型化适配，未做实际 LLM 调用及准确率评估。Fake Model 是演示策略。
- 本期现场反馈解析只覆盖文档规定的明确格式。没有通用观测语义抽取；用户必须填写实际检测值和正确对象。
- 根因规则未正式审核，不输出 CONFIRMED；没有实际执行修复或验证 RESOLVED。没有修复后 verify Run API。
- 语义 RAG、GPU 推理、Rerank、MCP Server、SSE、完整权限和遥测平台均延后。配置字段不代表这些模块已实现。
- 单 Worker 是串行 MVP；无 lease、自动接管、分布式 fencing。数据库失联停止执行，版本或消费歧义需人工核对。
- 完整故障注入、跨版本迁移和高并发负载尚未验证。首次 schema 迁移是本阶段固定模型基线，后续变更需新增 Alembic revision。

## 官方机制依据

- [LangGraph Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)：interrupt/resume、节点重新执行与 thread_id。
- [LangGraph Checkpoint API](https://reference.langchain.com/python/langgraph/checkpoints)：官方 saver 与 pending writes。

以上官方资料用于核实框架机制；本项目恢复结论以锁定版本的实际测试为准。
