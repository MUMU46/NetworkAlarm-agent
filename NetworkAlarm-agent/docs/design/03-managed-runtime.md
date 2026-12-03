# NetOps Agent — Managed Runtime 详细设计

> v0.3 | 当前设计基线 | 前置：00、01、02；知识访问见 04。本文为实施契约，不是已经实现或压测的代码。锁定 LangGraph/驱动版本后须用真实 PostgreSQL 验证恢复行为。

## 1. 目标与非目标

Runtime 负责一次诊断如何启动、等待、继续、结束和从进程故障中恢复，而非决定如何诊断。用户可在同一个会话中多次提交现场观测，无需人工任务页面、任务分派或独立 HumanTask 表。聊天、图状态、观测和工具调用分别持久化。

采用 FastAPI + PostgreSQL + 独立 asyncio Worker + LangGraph 官方 AsyncPostgresSaver。只部署一个 Worker 进程，串行运行 Job；等待人工不占用 Worker。API 不直接调用图推进诊断。不是分布式高可用 Runtime：不引入 Kafka、Redis、Celery、Temporal、自研 Checkpoint/Replay、租约抢占、心跳调度、通用事件总线或调度平台。单 Worker 吞吐量有限是主动选择，不宣称网络分区下的安全自动接管或 exactly-once。

## 2. 架构与代码组织

```mermaid
flowchart TD
    UI[React 会话与诊断面板] --> API[FastAPI]
    API --> S[Runtime Service]
    S --> DB[(PostgreSQL 业务表)]
    W[单 Worker] --> DB
    W --> R[Recovery 判定]
    R --> G[Harness / LangGraph]
    G --> CP[AsyncPostgresSaver]
    CP --> DB
    G --> ST[Evidence / Tool / Report Repository]
    ST --> DB
    API -->|状态和事件查询| DB
```

```text
src/netops/runtime/
  service.py       # 新诊断、消息路由与入队、取消、状态查询
  worker.py        # 领取、执行、重试、发布等待/终态
  recovery.py      # Checkpoint / Job 对账，选择启动/继续/恢复/停止
src/netops/storage/
  database.py      # SQLAlchemy async engine、事务作用域
  models.py        # ORM 数据模型
  repositories/    # 按真实需要组织，队列和消息写入不重复造 ORM
src/netops/api/routes/  # HTTP/SSE，组合依赖
```

三个 Runtime 文件足够；队列 SQL 放 repository，worker.py 负责轮询，不另建 Scheduler、EventBus、SessionManager。图内部无需了解 Job、SQLAlchemy 或 HTTP。模型、工具、存储通过既有接口注入；不引入第二套 Agent 框架。

## 3. 业务对象与状态机

MVP 一个 Incident 对应一个主 Session；一个 Incident 同时至多一个活动 Run；诊断完成后可以在同一 Session 明确发起复诊/修复验证新 Run。`thread_id = str(run_id)`，不等于 session_id；一个 Run 可跨多个用户回合、多个 Job、多个 Checkpoint。Job 表示一次后台执行片段（从启动/反馈到下一中断、终态或可重试故障），不是每个 LLM 调用一个 Job。等待人时没有活动 Job。

| 对象 | 状态或语义 |
|---|---|
| Incident | OPEN、DIAGNOSING、AWAITING_REPAIR、RESOLVED、CLOSED；是否等待反馈由 Run 展示。未确认/升级的报告保持 OPEN；有可执行修复建议且待修复则 AWAITING_REPAIR；只有实际恢复证据通过验证才 RESOLVED。取消 Run 不等于关闭 Incident。 |
| Run | QUEUED、RUNNING、WAITING_HUMAN、SUCCEEDED、FAILED、CANCELLED、RECOVERY_REQUIRED。SUCCEEDED 表示报告正常产生，报告可为 CONFIRMED/SUSPECTED/INCONCLUSIVE/ESCALATED，不表示故障已解决。RECOVERY_REQUIRED 阻止新 Run 或自动执行，需核对后恢复或取消。 |
| Job | READY、RUNNING、DONE、FAILED、CANCELLED。重试使用 READY + available_at，不另建 RETRY_WAIT 状态；kind=START/RESUME。恢复是对既有 Job 的处理模式，不制造第二个重复 Job。 |

```mermaid
stateDiagram-v2
    [*] --> QUEUED
    QUEUED --> RUNNING: Worker领取
    RUNNING --> WAITING_HUMAN: interrupt并发布
    WAITING_HUMAN --> QUEUED: 反馈入队
    RUNNING --> QUEUED: 暂时失败退避
    RUNNING --> SUCCEEDED: 报告持久化
    RUNNING --> FAILED: 不可恢复错误或重试耗尽
    RUNNING --> RECOVERY_REQUIRED: 状态不一致或恢复不明确
    QUEUED --> CANCELLED
    WAITING_HUMAN --> CANCELLED
    RECOVERY_REQUIRED --> QUEUED: 人工核对后重试原Job
    RECOVERY_REQUIRED --> CANCELLED
```

MVP 支持取消尚未领取或已等待的 Run；运行中的取消返回 409/提示等待当前执行片段结束，不承诺强制终止远程请求。若后续确需运行时取消，采用协作式取消并测试副作用边界。恢复时不得推进已 CANCELLED 的 thread。Incident 的修复验证以明确的新 Run（mode=verify，读取先前报告引用并查询当前状态）或经验证的业务操作完成，不重开已完成的旧图；具体验证规则由 domain 定义。

## 4. PostgreSQL 数据模型（逻辑 schema）

使用 UUID 主键（事件序号除外）、timestamptz UTC、FK 和显式事务；状态可用受 CHECK 约束的字符串；灵活观测使用 JSONB。下面是最小字段集，SQLAlchemy 迁移补全类型、索引和检查约束，不为了通用平台再造多张映射表。

| 表 | 最小字段 | 约束与用途 |
|---|---|---|
| incidents | id, title, report_text, target_hint(jsonb), status, created_at, updated_at | 故障生命周期 |
| sessions | id, incident_id, created_at, updated_at | UNIQUE(incident_id)；原会话入口 |
| runs | id, incident_id, session_id, mode, status, initial_message_id, agent_version, knowledge_version, error_code, created_at, updated_at | 活动 Run 部分唯一索引；thread_id 由 id 派生，不重复存；mode diagnose/verify |
| messages | id, session_id, run_id(nullable), role, kind, content, request_id(nullable), client_message_id(nullable), dedup_key(nullable), created_at | 用户请求 UNIQUE(session_id,client_message_id)，服务端生成消息 UNIQUE(dedup_key)；请求和回复均为消息；progress/QA 不推进图 |
| jobs | id, run_id, kind, input_message_id, request_id(nullable), status, attempts, available_at, started_at, finished_at, last_error | UNIQUE(run_id,kind,input_message_id)；活动 Job 部分唯一索引；同一请求只接受一个有效 resume Job |
| tool_calls | id, run_id, action_id, tool_name, arguments(jsonb), status, result(jsonb或引用), observed_at, error, created_at | UNIQUE(run_id,action_id)，重跑已持久化终态直接读取；暂时错误允许受控重试 |
| evidence | id, run_id, source_type, source_ref, source_item_key, entity_id, observation_type, value(jsonb), observed_at, collected_at, valid_until, verification_status | UNIQUE(run_id,source_type,source_ref,source_item_key)；不覆盖旧事实，完整语义见05 |
| diagnosis_reports | id, run_id, outcome, content(jsonb), created_at | UNIQUE(run_id)；单 Run 一个终态报告，复诊新 Run；保存时幂等 |
| run_events | run_id, seq, kind, payload(jsonb), created_at | PK(run_id,seq)，业务进度/审计；不重放图，不另建 event store |

Checkpointer 内部表由官方库 setup/migrations 管理（同一 PostgreSQL，独立连接角色或 schema 按实测配置）；禁止业务代码写其内部表。文档索引、pgvector 在 knowledge 中单独管理，不参与 Runtime 队列。

关键索引示例（名称/类型可随迁移调整）：

```sql
CREATE UNIQUE INDEX one_active_run ON runs(incident_id)
WHERE status IN ('QUEUED','RUNNING','WAITING_HUMAN','RECOVERY_REQUIRED');
CREATE UNIQUE INDEX one_active_job ON jobs(run_id)
WHERE status IN ('READY','RUNNING');
CREATE UNIQUE INDEX one_resume_per_request ON jobs(run_id,request_id)
WHERE kind='RESUME';
CREATE INDEX ready_jobs ON jobs(available_at, id) WHERE status='READY';
```

`request_id` 对 RESUME 必填，START 必为空；同一请求的重复回复不能创建第二个 Job。前端再次提交相同 client_message_id 且内容/请求不同返回 409。重试沿用原 Job，不创建新的 resume 记录。跨对象 FK 及归属检查保证 run/session/incident 一致。用户访问必须做归属校验，MVP 可采用单测试用户而非完整多租户。

### 唯一事实来源

- 图内部计划、假设、action_id、预算、pending_observation、last_consumed_message_id 和执行位置：LangGraph Checkpoint。
- 业务生命周期、输入消息、Job、工具结果、证据、报告：业务表。Run 状态是业务投影，不能反向覆盖图状态。
- 用户可见待反馈信息：从已确认的 interrupt 产生的 assistant 消息，携带 request_id；不是第二份待办状态机。读取等待状态时通过匹配的提问及必要的 checkpoint 检查得到当前 request_id。
- run_events 为展示/审计；不能用它重放 Agent 或替代 Job。任何派生视图均可重建，不另建 Session Memory Store。

## 5. API 与会话协议

| API（示意） | 语义 |
|---|---|
| POST /incidents | 保存初始报障、创建 Incident/Session/Run/START Job；返回 202 与 id；创建请求具备 client_request_id 幂等（可复用初始消息键加唯一入口键） |
| GET /sessions、GET /sessions/{id}/messages | 恢复历史会话；消息分页 |
| GET /runs/{id} | 当前 Run 状态、最新已持久化计划/假设/证据摘要、当前待观测请求；只读，不调用图推进 |
| POST /sessions/{id}/messages | 提交用户消息；client_message_id、content、可选 request_id；反馈符合当前等待请求才入队；知识问答和进度查询走只读旁路 |
| GET /runs/{id}/events?after_seq=... | 增量进度，先轮询即可；需要实时体验时同一事件源 SSE |
| POST /runs/{id}/cancel | QUEUED/WAITING_HUMAN/RECOVERY_REQUIRED 且无执行者时取消；RUNNING 返回 409 |
| POST /incidents/{id}/runs | 明确发起复诊或修复验证，保留 Session；不自动重开旧 Run |

用户看见“等待你的现场检查结果”后直接回复，不需要点击恢复。前端在回复时自动携带当前 request_id，不要求用户输入 ID。明确的进度查询/知识咨询即使发生在等待状态，也不作为反馈。自然语言歧义时请求澄清，不自动消耗请求；MVP 用显式 UI 意图或规则优先，必要时 LLM 分类，分类结果不具有推进权。RUNNING 时其他诊断输入返回 409/提示稍后提交；进度查询始终可读。API 不长时间占住诊断 HTTP 连接；202 后轮询或 SSE，断线不取消任务。

## 6. 启动与等待反馈的事务边界

```mermaid
sequenceDiagram
    participant U as 用户/前端
    participant A as API
    participant D as PostgreSQL
    participant W as Worker
    participant G as LangGraph
    U->>A: 报障
    A->>D: T1 创建会话/消息/Run/START Job
    A-->>U: 202
    W->>D: T2 领取并提交
    W->>G: 初始输入 + thread_id
    G->>D: 保存工具证据与同步 Checkpoint
    G-->>W: interrupt(PendingObservation)
    W->>D: T3 发布提问/WAITING_HUMAN/Job DONE
    Note over U,W: 用户离开，Worker执行其他Job或空闲
    U->>A: 原会话回复 + request_id + client_message_id
    A->>D: T4 保存消息/RESUME Job/QUEUED
    A-->>U: 202
    W->>D: T5 领取
    W->>G: Command(resume=request_id,message_id)
    G->>D: 消费标记/证据/Checkpoint
    G-->>W: 下一次中断或完成
    W->>D: T6 发布等待或终态/Job DONE
```

T1/T4：消息和 Job 在同一业务事务内提交，避免消息已保存但无恢复任务。先锁 Run 行（统一锁顺序 Run → Job；创建时锁 Incident），确认当前等待 request_id、归属和状态。重复提交先查幂等键，再决定是否返回已接受结果。一个请求只允许一条正式反馈，部分回复经 observe 后可以发起新的 request_id。旧 request_id 或已接受另一条反馈返回冲突，不能误投到下一次 interrupt。

T3/T6：先读最新已提交 checkpoint，验证确实中断或终态，再在同一业务事务发布提问/报告消息、更新 Run 状态、完成当前 Job、追加事件。提问用 `dedup_key=run_id:request_id:question`，终态消息用 `run_id:report_id:report`。发布前 UI 不暴露可提交的请求；若客户端提前或使用旧请求提交，返回 409，不创建正式反馈。图已中断但 T3 未提交时，重启对账完成发布，避免用户看见一个无法恢复的提问。LLM 与工具调用均在短事务之外。

## 7. Job Queue 与 Worker

单 Worker 串行领取 READY Job（available_at<=now），行锁短事务内变更为 RUNNING、attempts+1，并同步 Run 状态。避免 API 取消与领取死锁：先读候选 ID，再按 Run → Job 固定锁顺序取得行锁并重新校验状态。无需为单消费者特意做 SKIP LOCKED；如使用也仅用于候选竞争，不作为跨执行互斥证明。

```python
# 逻辑伪代码，不是完整实现
async def worker_loop():
    async with singleton_worker_guard():
        await recover_unfinished_jobs()  # 旧进程已确认终止的部署前提
        while not stopping():
            job = await claim_ready_job()  # 短事务，提交后返回
            if job is None:
                await asyncio.sleep(poll_interval)
                continue
            try:
                snapshot = await graph.aget_state(config(job.run_id))
                operation = classify_checkpoint(job, snapshot)
                await execute_or_reconcile(job, operation)
            except TransientInfrastructureError:
                await retry_or_fail(job)  # 同一 job，指数退避及上限
            except AmbiguousRecoveryError:
                await mark_recovery_required(job)  # 停止自动推进
```

建议轮询 0.5–1s、每 Job 最多 3 次执行尝试（含首次），退避如 1s/4s，可配置；工具与模型的内部重试单独有界并计量，避免重试乘法。人工等待不计作活跃执行时间，不能使用固定 session TTL 删除尚未完成的任务。业务不可确认应正常输出未确认报告，而不是技术 FAILED。

部署固定一个 Worker 副本，禁止滚动重叠和跨节点自动接管。可采用专用 PostgreSQL 连接上的 session advisory lock（固定全局 key、非池化会话）阻止误启动第二 Worker；仅作防误启动，不是 fencing。连接丢失时停止领取、尝试取消当前图并退出进程；由部署/操作人员确认旧进程彻底停止再启动新 Worker，不因锁释放或超时自动认定旧执行已停止。单机进程崩溃重启场景可由进程监督器保证旧进程已退出后重启；数据库失联、旧进程是否仍在执行不明确时 fail closed，人工核对。无需 lease、heartbeat、分布式 fencing 或锁服务。API 不具有图写入能力。数据库事务期间不等待 LLM。

## 8. Checkpoint 与恢复协议（核心）

使用官方 `AsyncPostgresSaver`（`langgraph-checkpoint-postgres`、psycopg 3），启动迁移时 `setup()`；保持 saver/连接池生命周期覆盖 compiled graph 使用期。`thread_id=run_id`，从 `aget_state` 获取最新 snapshot，禁止通过旧 checkpoint_id 回退式恢复。`durability="sync"` 或锁定版本等价同步持久化语义是 MVP 验收前置条件，确保 decide 已接受 Action 后再执行副作用。不得仅靠示例代码声称恢复正确。

```python
cfg = {"configurable": {"thread_id": str(run_id)}}
# 仅首次，确定不存在已启动的 checkpoint
await graph.ainvoke(initial_state, cfg, durability="sync")
# 仅确认当前仍为目标 interrupt 且该反馈未消费时
await graph.ainvoke(Command(resume={"request_id": request_id,
                                   "message_id": message_id}), cfg, durability="sync")
# 已开始、无等待中断且有待执行节点的故障续跑（须验证锁定版本）
await graph.ainvoke(None, cfg, durability="sync")
```

上述是三个不同入口，不是依次调用。LangGraph 中断恢复会重执行中断节点，wait_human 中断前不写数据库、不生成提问、不调用模型。反馈消费标记由 wait_human 返回补丁写入 checkpoint；observe 幂等保存证据。`last_consumed_message_id` 保留直到下一次实际消费。不能仅根据 `runs.status`、`jobs.status` 或非空 state 判定 resume；要检查 snapshot 的存在性、pending tasks、interrupt payload/id、next、outcome、输入/消费标记和当前 Job 关联。对错误 snapshot 或尚未确认的 pending writes 语义，必须以锁定版本测试；不确定时进入 RECOVERY_REQUIRED。

| 恢复时观测 | 决策 |
|---|---|
| START Job，确认无已启动 checkpoint | 传 initial_state 一次 |
| START Job 已初始化、有待执行节点、无未解决 interrupt | 续跑 None，不重复提交报障；确认尚未初始化但已存在 input checkpoint 的情况也需测试 |
| START Job 已有有效 interrupt | 不推进图；执行 T3 补发提问/WAITING_HUMAN/DONE |
| RESUME Job，checkpoint 仍停在同 request_id，未消费消息 | 仅在确认该版本 pending writes/interrupt 恢复语义支持安全重试时发送同一 Command；否则 RECOVERY_REQUIRED |
| RESUME Job，last_consumed_message_id 与 Job 匹配，仍有后续节点、无未解决 interrupt | None 续跑，不再次提交 resume |
| RESUME Job，已消费且出现新 request_id 的 interrupt | 只发布新提问、标记旧 Job DONE |
| 任意 Job，已到合法终态且报告可读取 | 只补齐 T6；不再次执行图 |
| 版本不匹配、错误 request、checkpoint/业务不一致、无法证明是否消费 | RECOVERY_REQUIRED；保留记录，禁止猜测、自动重放或开启新活动 Run |

异常重启：已确认旧进程停止后扫描 RUNNING Job，对账后继续或补齐提交；若 Run 显示 WAITING_HUMAN 且 Job 已 DONE，无需执行。READY Job 正常领取。对账不会把等待中的 Run 变成新的 START。对于标记 RECOVERY_REQUIRED 的 Job 可置 FAILED 保留信息，明确管理员核对原 Job 再改为 READY；无自动重试。

## 9. 幂等、异常及可观测性

幂等的目标是同一逻辑操作只产生一份可见业务结果，不承诺模型或远程接口物理调用只有一次。

| 场景 | 稳定键/处理 |
|---|---|
| 用户重复发送反馈 | (session_id,client_message_id) + (run_id,request_id) 唯一；校验相同请求内容 |
| Worker 已保存工具结果，未保存图状态 | (run_id,action_id) 唯一；重跑先读已完成结果 |
| 工具已调用、未保存结果 | 只读查询允许受控重试；记录新观测时间，不假设同一值；禁止真实写入工具 |
| Evidence 已写入、observe 重跑 | source_ref + source_item_key 幂等，模型提取结果若已经保存则复用；同一来源的候选解析需先固定批次/稳定序号，不能按随机 LLM 输出重新编号覆盖 |
| 模型决策 checkpoint 前崩溃 | 允许重调用，尚未接受的 Action 不执行；统计真实调用和成本 |
| 报告已保存、终态未 checkpoint | finalize 重跑先读已有报告，确保 outcome 与引用一致，再提交状态；不能生成新版本覆盖 |
| 用户回复间隔数小时 | 重新检查证据有效期，刷新关键实时指标，不把旧观测直接当作当前事实 |

事件可记录 job_started、tool_completed、plan_changed、waiting_human、resumed、report_ready、failed 等，含 run_id/action_id、时间及引用，不记录密钥或长思维链。SSE 可由 API 查询持久事件并用 Last-Event-ID 重连；每 Run 事件 seq 在业务事务内持 Run 行锁分配，避免提交顺序反转跳过事件，唯一键防重复。先实现轮询，SSE 只是传输优化；前端始终以服务端持久化状态为准。Trace/OTel 与业务事件不是同一事实来源，不依赖遥测成功才能恢复任务。

## 10. 依赖与验收

S0 锁定依赖版本、数据库连接配置、官方 saver setup 及持久化/interrupt/resume 小测试；S1 先接入假模型和模拟工具的七节点图；S2 增量实现业务表、API、Worker、恢复和现场反馈；S3/S4 接入知识和工具完整能力、可视化、评估。测试优先真实 PostgreSQL 容器而非用 SQLite 模拟事务。通过故障注入在关键语句后杀死 Worker 进程，再由监督器或手动确认退出后启动新进程；测试不可仅 mock graph。

| 用例 | 通过标准 |
|---|---|
| 关闭网页/重新打开、等待期间重启 API 和 Worker | 原消息、计划、假设、证据及请求保留；同 thread 正常继续 |
| START 消息与入队事务失败 | 不出现半完成业务记录；相同请求重试可返回原结果 |
| 中断 checkpoint 已保存、等待发布前 kill | 恢复后只出现一次提问，Run 等待，Job DONE |
| 反馈已提交、Worker 领取前 kill | 重启后继续原 Job；不丢反馈 |
| RESUME 已消费、Job 未确认前 kill | 不把反馈投递到下一请求；继续节点或补齐状态 |
| resume 写入 pending writes 与 wait_human checkpoint 之间 kill | 用锁定版本验证恢复语义，无法证明则 RECOVERY_REQUIRED，不盲目继续 |
| 工具/证据/报告已持久化、对应 checkpoint 前 kill | 不重复生成逻辑结果；只读远程调用允许有限重试 |
| 双击反馈、不同反馈竞争、过期 request_id | 只有一条反馈正式消费；重复返回同结果或明确 409 |
| 重试耗尽、DB/模型/工具超时 | 有界重试或明确失败/核对状态；不编造观测 |
| 两个 Worker 误启动、锁连接异常 | 第二个拒绝启动；失锁停止；仅旧进程确认停止后接管，不宣称分区安全 |
| 用户查询进度/知识 | 不消耗 pending request、不推进或重启图 |
| 过期证据、部分人工反馈、修复后仍有告警 | 正确刷新、澄清或继续；不错误标记 RESOLVED |

参考官方资料（实现时按锁定版本核验）：[LangGraph Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)、[Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)、[Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)、[Fault tolerance](https://docs.langchain.com/oss/python/langgraph/fault-tolerance)、[PostgreSQL Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html)。这些资料支持框架机制，本文的队列、事务与对账是项目设计，尚未运行故障测试。

## 11. Codex 实现约束

只实现本期单 Worker 模式，不将租约/心跳/多执行者抢占提前加入；不要再创建 HumanTask、human_feedback 表、独立任务页面或状态机。不得用 FastAPI BackgroundTasks 替代持久化 Job；不得将会话历史作为唯一恢复依据；不得假定 Checkpoint 与业务 SQL 在同一事务。优先用真实数据库小测试确定 API 和恢复语义，再逐步实现服务。记录不能自动恢复的场景，不把设计目标写成实测结果。任何进一步的复杂度必须对应具体失败测试或业务需求。
