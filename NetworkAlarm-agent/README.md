# NetOps Agent · 诊断 Harness 与模拟网管

基于 v0.3 设计的网络故障诊断工作台：React + TypeScript + FastAPI + LangGraph StateGraph + PostgreSQL。诊断在独立 Worker 中执行；现场检查通过原会话反馈恢复同一个 Run。当前网管连接对象为本地有状态模拟器。

**当前本机已启用真实 DeepSeek `deepseek-flash`；工具侧仍是模拟网管。** Fake 保留为明确的工程测试模式，默认模板仍可在无 Key 时演示。真实运行发现的问题、修复、轨迹与已实现功能清单见 [真实模型复核与功能验收](docs/phase2a-acceptance.md)。HTTP Stub 和 Fake 的测试结果不能代替真实模型效果。

最新增量：[Phase 2E Harness 原型与真实对照](docs/phase2e-harness-delivery.md)、[六个开源项目源码研究与固定版本](docs/phase2e-open-source-review.md)。192 项工程测试及前端构建通过。三种决策策略、最多三个独立工具的顺序批次、合法行动空间、末轮终止、失败结果管理及离线 Judge 已实现。默认仍为 `PLANNER_STRATEGY=current`、`TOOL_BATCH_SIZE=1`，轻量与批量需显式启用。真实原型共 52 次诊断请求，未通过质量门禁；Judge 也出现算术错误，未完成人工校准，未扩大固定测试。

上一阶段数据与工程记录：[模拟网管与诊断可靠性交付](docs/phase2d-simulator-evaluation-delivery.md)、[数据说明](evals/README.md)。14 类 / 48 场景、200 条新版检索候选、60 个诊断任务保留，原 160 项覆盖继续运行；以下 131 项及 3/3 流程数字为历史记录。

初始工程交付记录保留于 [第二阶段 A 交付记录](docs/phase2a-delivery.md)；第一阶段结果保留于 [第一阶段交付记录](docs/phase1-delivery.md)。本期增量见 [Context 交付](docs/phase2b-context-delivery.md) 与 [GPU RAG 交付及验收限制](docs/phase2c-rag-delivery.md)。2026-12-03 账户恢复后已完成真实复验：131 项工程测试通过，最终 20K 配置下普通报障流程 3/3 通过，附加知识问题组 0/3 完成全部验收；模型报告仍有质量缺陷，阶段整体不判通过。完整结果、修复、204 次真实调用用量及全部失败记录见 [账户恢复后的复验](docs/phase2c-real-model-revalidation.md)。

## 填写 DeepSeek Key 并启用真实模式

项目根目录的 `.env` 已配置以下参数，数据库和 Conda 环境保持原部署。只需填写 Key 并把 `MODEL_MODE` 改成 `openai`：

```dotenv
MODEL_MODE=openai
MODEL_BASE_URL=https://api.deepseek.com
MODEL_NAME=deepseek-flash
MODEL_API_KEY=
MODEL_TIMEOUT_SECONDS=45
MODEL_REQUEST_ATTEMPTS=2
MODEL_MAX_TOKENS=4096
MODEL_THINKING=false
MAX_MODEL_CALLS=60
PLANNER_STRATEGY=current
TOOL_BATCH_SIZE=1
```

`.env` 已被 Git 忽略，本机权限为 `0600`；不要把 Key 填入 `.env.example`、命令行、前端或交付文档。配置通过 Pydantic `SecretStr` 读取；请求与审计不保存 Authorization、原始模型输出或 reasoning。此版本使用非思考模式的 Chat Completions JSON Output，Schema 放在系统提示中，本地再由 Pydantic 严格校验；JSON 合法不代表 Decision 合法。没有实现第二套 Function Calling 框架。官方依据：[JSON Output](https://api-docs.deepseek.com/guides/json_mode/)、[Chat Completions 参数](https://api-docs.deepseek.com/api/create-chat-completion/)。

```bash
conda run -n netops-agent python scripts/check_model.py
conda run -n netops-agent python scripts/check_model.py --probe
scripts/stop.sh
scripts/start.sh
```

配置检查只读本地文件，不发模型请求；Key 缺失或仍为 Fake 时返回退出码 `2`。真实模式缺 Key 会阻止启动；401/403/400 直接结束本次诊断并标为证据不足，不回退 Fake。超时、429、408 和选定 5xx 最多尝试两次，含重试的每次 HTTP 请求计数；模型 Schema/行动错误由原 `decide` 节点反馈具体错误，连续两次非法输出后有界终止。填 Key 后必须 stop/start，重复 start 不会替换正在运行的进程。

`--probe` 会额外向官方 DeepSeek `/models` 发送一次 GET 认证检查，不生成模型内容、不输出 Key 或响应正文。只有本地格式检查通过不能证明 Key 有效；探测返回 401 时需在 [DeepSeek 开放平台](https://platform.deepseek.com/) 核对或创建 API Key。认证通过也不等于真实模型诊断验收通过。更换 Key 后先检查认证，再重启服务并新建诊断；已生成的失败报告会保留原结果。

切换模式、版本或生成参数后应新建会话验证。历史会话与报告保留可查询，但旧版本未完成 Run 仍按既有机制拒绝跨版本/跨模型恢复；不修改 Checkpoint 或版本号绕过此限制。

## 真实模型效果实验（填写 Key 后执行）

先打开页面新建诊断，检查右上角显示“真实模型 · deepseek-flash”。然后可运行以下浏览器实验，依次通过**已有前端**提交三个相同初始报障、选取不同模拟网管状态，并提交各场景的模拟实测反馈：

```bash
# 本机浏览器依赖第一阶段已准备；重建时先运行 scripts/setup-browser.sh
conda run --no-capture-output -n netops-agent python scripts/real_model_acceptance.py
```

该命令会实际调用并产生 DeepSeek 费用，并在第一个人工等待点停止/重启项目服务，验证原 request_id 和同一个 Run 恢复；运行时请避免其他人同时操作该实例。`--no-restart` 可跳过重启，`--scenario fiber|module|config` 可单独运行，`--partial-feedback` 在首场景先提交“未现场测量”以检查继续澄清。无 Key、API 仍为 Fake、API 模型与本地配置不同均拒绝执行。证据已足够时允许模型合法自动结束；不必要地强求所有场景人工等待会误判动态诊断。证据不足、缺少模型 FINALIZE、无限追问及提供商终止均保留失败；最多提交三轮模拟反馈，不编造额外测量值。

每轮实验写入独立 `artifacts/real-model-<UTC时间>/`，包含三个场景 JSON、完整业务消息/决策事件/证据/计划/报告、等待与报告截图及汇总。还需人工比较实际工具路径、假设反证和重新规划质量，轨迹中的 `effectiveness_review` 默认 `PENDING_MANUAL_REVIEW`。流程通过不等于诊断准确率通过，报告中的领域数值规则也不能独自证明 LLM 决策有效。

每次 HTTP 调用的用途、请求次数、状态、延迟、finish_reason 及提供商返回的 Token 计数保存在 `RunEvent(kind=model_call)`。`GET /api/runs/{id}` 的 `model_usage` 返回聚合统计；界面显示次数、输入/输出 Token 和累计请求延迟。失败或缺失 usage 标记未知，不记成零 Token；金额字段保留 `null`，需结合实验时账户价格、缓存用量和提供商账单核算。进程在响应与审计落库之间退出时，可能存在账单已计费但本地没有记录的请求，不宣称物理 exactly-once。

## 本机已安装与访问

- Conda：`netops-agent`，Python **3.12.16**。
- 数据库：项目用户目录中的 **PostgreSQL 14.24 + pgvector 0.8.1**，`127.0.0.1:5432`。
- 前端：<http://127.0.0.1:5173>。
- API 文档：<http://127.0.0.1:8000/docs>。
- API 健康检查：<http://127.0.0.1:8000/api/health>。

服务器上的回环地址需通过 SSH 转发访问。VS Code Remote SSH 的 **Ports / 端口** 面板添加 `5173`，打开其本地地址即可。Vite 把 `/api` 转发到后端，通常无需单独转发 8000；调试 API 文档时再添加 `8000`。保持端口可见性为 Private。也可从 Mac 执行：

```bash
ssh -L 5173:127.0.0.1:5173 -L 8000:127.0.0.1:8000 ubuntu@你的服务器
```

## 安装

```bash
cd /home/ubuntu/Mumu/告警故障处理系统/NetworkAlarm-agent
conda env create -f environment.yml
conda activate netops-agent
python -m pip install -r requirements.lock
python -m pip install -e . --no-deps --no-build-isolation
npm --prefix web ci
cp .env.example .env  # 首次安装时使用；不要覆盖已有配置
```

或运行 `scripts/setup.sh`，会检查/创建 `netops-agent` 并安装锁定依赖。不要克隆 base，不在 base 运行 Python 项目命令。

管理边界：Conda 只管理解释器、pip 与基础原生库；`requirements.lock` 锁定包括开发工具在内的 Python 包，pip 统一安装；`pyproject.toml` 定义项目依赖范围；`conda-linux-64.lock` 固定本机已验证的 Conda 原生依赖；`web/package-lock.json` 固定前端包。Python 项目安装使用 `--no-deps`，避免二次解析覆盖锁定版本。

如果要严格重建本机 Conda 原生环境：

```bash
conda create -n netops-agent --file conda-linux-64.lock
```

当前服务器继承过指向 `127.0.0.1:10809` 的失效代理。无需修改系统或用户全局配置，可对下载命令临时清除代理；npm 还需要覆盖已有 npm 代理配置。例如：

```bash
env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u http_proxy -u https_proxy -u all_proxy \
  npm --proxy=null --https-proxy=null --prefix web ci
```

需要代理时，在单次安装命令中设置当前实际可用的 HTTP/HTTPS 代理，并同时检查大小写变量。不要把代理凭证写入仓库。

## 数据库初始化

`.env` 的 `DB_MODE` 可选 `external`、`docker` 或 `user`。所有模式使用 PostgreSQL；业务表由 Alembic 迁移，官方 Checkpointer 表由 `AsyncPostgresSaver.setup()` 管理。

已有数据库服务时，配置本项目专用数据库的 `DATABASE_URL` 并设置 `DB_MODE=external`。数据库角色需要创建业务表及安装已提供的 vector 扩展；扩展权限不足时由数据库管理员在本项目数据库执行 `CREATE EXTENSION vector;`，不操作其他项目数据库。

Docker 可实际运行容器时：

```bash
# .env 中设置 DB_MODE=docker；默认数据库名/角色均为 netops
# 根据实际需要更改 POSTGRES_PASSWORD，并同步 DATABASE_URL
docker compose up -d db
conda run -n netops-agent python -m alembic upgrade head
conda run -n netops-agent python scripts/init_db.py
```

本机 Docker 镜像解包遇到 overlay mount 的 permission denied，因此已采用任务允许的用户级部署，未修改 Docker 守护进程。重建用户级部署（仅适用于本机已验证的 Ubuntu 22.04 x86_64，需 `curl/dpkg-deb/cc/tar`）：

```bash
# 首先将 .env 的 DB_MODE 设为 user，并配置回环 DATABASE_URL
scripts/setup-user-postgres.sh
conda run -n netops-agent python -m alembic upgrade head
conda run -n netops-agent python scripts/init_db.py
```

安装脚本按 `scripts/postgres-downloads.lock` 校验 PostgreSQL 软件包及 pgvector 源码；只解包到 `.runtime/postgres`，编译扩展，初始化 `.runtime/pgdata`。不执行 sudo 或系统软件安装。数据库仅监听回环地址，使用 SCRAM 密码认证。`.env.example` 的密码仅用于本地演示，实际配置保存在被忽略的 `.env` 中。

## 启动、停止与日志

```bash
scripts/start.sh
scripts/status.sh
scripts/stop.sh
```

`start.sh` 检查端口和数据库、执行必要迁移，依次启动 API、单 Worker、Vite。重复执行会识别现有进程；端口冲突报错，不停止其他服务。服务默认绑定 `127.0.0.1`。脚本保存 PID、进程启动时间、命令与工作目录，停止前再次核验身份；没有宽泛的 killall/pkill。立即重启的端口检查支持 TIME_WAIT 复用，仍拒绝占用中的监听端口。Worker 另有 PostgreSQL session advisory lock，第二个 Worker 拒绝启动。

`stop.sh` 停止本项目 API/Worker/Web，保留数据库以便重启。Worker 会先结束当前有界执行片段。等待超过约 55 秒会提示检查，保留 PID，不盲目强杀。

```bash
tail -f .runtime/logs/worker.log
tail -f .runtime/logs/api.log
tail -f .runtime/logs/web.log
tail -f .runtime/logs/postgres.log
```

显式停止本机用户级数据库（先停止应用）：

```bash
LD_LIBRARY_PATH="$PWD/.runtime/postgres/usr/lib/x86_64-linux-gnu" \
  .runtime/postgres/usr/lib/postgresql/14/bin/pg_ctl -D "$PWD/.runtime/pgdata" -m fast -w stop
```

Docker 模式使用 `docker compose stop db`。不要删除数据卷或 `.runtime/pgdata`，否则历史会话会丢失。

## 演示

1. 打开前端，点击“新建诊断”，选择模拟网管场景。
2. 输入：`RO002/P1 出现 RLOS 告警，部分业务中断，请查询关联设备并协助排查。`
3. Agent 查询型号、当前告警、拓扑、配置和双端光功率，精确加载适用 SOP，形成候选根因。
4. 等待“现场反馈”时可以刷新、关闭网页，也可以运行 `scripts/stop.sh` 后 `scripts/start.sh`；重新打开同一历史会话继续。
5. 根据所选模拟场景提交对应的演示现场观测：

| 模拟场景 | 可直接粘贴的反馈 |
|---|---|
| 光纤线路异常 | `本端ODF接收 -48 dBm，对端ODF发送 1 dBm，连接器检查正常，OTDR 63.5 km处异常终止。` |
| 光模块异常 | `本端ODF接收 -48 dBm，对端ODF发送 -42 dBm，连接器检查正常。` |
| 门限配置异常 | `本端ODF接收 -18 dBm，对端ODF发送 1 dBm，连接器检查正常。` |

以上是**模拟验收数据**，实际使用必须填写实际观测。现场解析支持本端/本侧/这边、对端/对站等自然表达，例如“本侧光纤配线架收光实测负48 dBm，对站ODF发光为1 dBm”。结合待观测请求和已查拓扑消歧；没有明确位置、单位、端点，或者近似/历史/冲突值时保留未知。网管端口读数始终不能代替 ODF。原消息、request_id、原文字符片段和结构化观测保持关联。此解析是有界的光传输规则，不能宣称支持任意自然语言；模型仍可根据近期原消息提出澄清。

实际观测时间可在消息 API 通过带时区的 `observed_at` 提供。未提供时结构化测量时间为 `UNKNOWN`，自然语言时间原文保留，不猜日期/时区；业务 Evidence 的接收时间用于当前基础 TTL，报告会注明此限制。历史或模糊的读数不投影为可用于领域判断的精确数值。未说明检查连接器时该字段为 `null`，不表示已检查或正常。

完成后报告包含证据来源、根因状态、维修建议、前置条件、风险、回退与回检要求。未经领域审核的根因规则最高输出 `SUSPECTED`；Run `SUCCEEDED` 仅表示诊断报告生成，Incident 仍为 `AWAITING_REPAIR` 或 `OPEN`，不会标记真实故障已恢复。

## 配置

| 变量 | 用途 |
|---|---|
| `DATABASE_URL` / `DB_MODE` | PostgreSQL 连接与启动方式；连接串不写入日志 |
| `POSTGRES_USER/PASSWORD/DB`、`DB_PORT` | Docker 数据库初始化与端口；已有库更改这些变量不会重置角色密码 |
| `API_HOST/PORT`、`WEB_HOST/PORT` | 服务地址；开发脚本限制回环绑定，冲突时更换端口 |
| `MODEL_MODE` | `fake` 或 `openai`，界面和报告均显示模式 |
| `MODEL_BASE_URL/API_KEY/NAME` | OpenAI-compatible `/chat/completions` 接口；真实模式需 Key 与模型名，支持 JSON 输出的服务 |
| `KNOWLEDGE_ROOT` | 原知识库根目录，默认 `..`，相对当前项目目录解析 |
| `MAX_DECISIONS/MAX_ACTIONS` | 每 Run 逻辑预算；人工等待不消耗执行时间 |
| `MODEL_TIMEOUT_SECONDS/TOOL_TIMEOUT_SECONDS` | 模型和只读工具的单次超时 |
| `MODEL_REQUEST_ATTEMPTS` | 每个决策的 HTTP 暂时失败重试上限，默认 2，允许 1–3 |
| `MODEL_MAX_TOKENS/MODEL_THINKING` | 单次输出上限与思考模式，默认 4096 / false |
| `MAX_MODEL_CALLS` | 每 Run 实际 HTTP 请求上限，默认 60，失败重试也计数 |
| `EVIDENCE_TTL_SECONDS` | 历史兼容配置；当前按观测类型采用 120/600/900 秒、人工观测 1800 秒，有效期与测量时刻分开 |
| `WORKER_POLL_SECONDS` | Job 轮询间隔，默认 0.5 秒 |
| `EMBEDDING_MODEL_PATH/RERANKER_MODEL_PATH` | 完整本地模型快照目录，惰性加载；禁止运行时自动下载 |
| `INFERENCE_DEVICE/CUDA_DEVICE/CUDA_DEVICE_UUID` | cpu/cuda、PyTorch 逻辑卡号和 UUID 校验；不会静默换卡或降到 CPU |
| `RAG_MODE/RAG_INDEX_VERSION` | exact/bm25/dense/hybrid/hybrid_rerank；非 exact 指定不可变 READY 版本 |
| `MODEL_CONTEXT_WINDOW/CONTEXT_INPUT_CAP/CONTEXT_SAFETY_MARGIN` | 模型窗口、输入估算上限、安全余量；默认 1M/20000/1024，另留输出 4096 |

每个 Run 固定模型模式、模型名、Prompt/schema、工具定义、知识哈希和预算版本。改变这些配置或知识资产后，旧的未完成 Run 可能需要人工核对；不要为了续跑旧 Run 删除版本校验。

## 已有 BGE-M3 权重

实际可复用目录：

```text
/home/ubuntu/.cache/huggingface/hub/models--BAAI--bge-m3/snapshots/5617a9f61b028005a4858fdac845db406aefb181
```

此完整快照已成功加载为 1024 维 BGE-M3 Dense Encoder，权重没有重新下载。Reranker 使用固定版本本地目录：

```text
/home/ubuntu/.cache/netops-agent/models/bge-reranker-v2-m3/e099d4b9cdbd291b1569d416f19aaa6523570bc3
```

只在 `netops-agent` 安装 PyTorch 2.6.0（包内 CUDA 12.4）、Sentence Transformers 3.4.1、Transformers 4.48.3。未改驱动、系统 CUDA 或 base。基础依赖锁仍为 `requirements.lock`，本机完整 GPU 环境锁为 `requirements-rag.lock`，两者已有依赖版本相容。

```bash
# 可选 GPU 环境；基础 exact 模式不要求安装完整 GPU 依赖
conda run -n netops-agent python -m pip install -r requirements-rag.lock
conda run -n netops-agent python -m pip install --no-deps -e .
conda run -n netops-agent python -m pip check
# 仅缺少 Reranker 时下载，固定 revision 并校验每个文件 SHA256
conda run -n netops-agent python scripts/download_reranker.py
conda run -n netops-agent python scripts/gpu_probe.py
conda run -n netops-agent python -m alembic upgrade head
conda run -n netops-agent python -m netops.knowledge.indexing --report artifacts/rag/new-index.json
```

构建命令只发布新 READY 版本，不覆盖旧索引、不自动激活。把输出版本填入 `.env` 的 `RAG_INDEX_VERSION`，设置 `RAG_MODE=hybrid_rerank` 后 stop/start。本机当前索引、设备 UUID、实际耗时见本期交付记录。明确告警码/SOP/节点/章节走直接访问；只有 Agent 选择 `RETRIEVE knowledge_kind=text` 的语义问题才运行混合检索。Composer 只按引用读数据，没有隐藏检索或模型调用。

```bash
conda run -n netops-agent python scripts/evaluate_retrieval.py
# 此命令付费调用真实 DeepSeek；先确认账户可调用，失败也保留产物
conda run -n netops-agent python scripts/real_model_acceptance.py --knowledge-gap --partial-feedback
```

原 20 条候选集 `evals/retrieval-candidates.json` 与新版 200 条 `evals/retrieval-candidates-v2.json` 均未经领域专家复核。短文档大多 Child=Parent，不能据此宣称父子切分普遍优于整篇检索。长文档按完整流程回取；超预算时展示结构目录，显式回取章节。完整最低必要上下文仍放不下时安全退出，不按字符截断。

## 核心代码

| 文件 | 责任 |
|---|---|
| `src/netops/agent/graph.py` | initialize / decide / execute_tool / retrieve / wait_human / observe / finalize 七节点 |
| `agent/actions.py`、`planner.py`、`context.py`、`model.py` | 结构化决策、计划依赖/证据/SOP 校验、上下文与模型适配 |
| `domain/observations.py`、`diagnosis.py` | 带原文来源的自然反馈抽取、未知/冲突保护与保守报告门禁 |
| `knowledge/service.py` | 复用原 `kb_registry.py`、`alarm_index.json`、`sop_diagnose.py`；完整图/步骤/跨 SOP 引用 |
| `tools/gateway.py`、`simulator/` | 六个只读查询、数据驱动多设备/端口快照、明确隔离的 Fake Model |
| `runtime/service.py`、`worker.py`、`recovery.py` | 事务式接入、PostgreSQL 队列、单 Worker、Interrupt/Resume 与对账 |
| `storage/models.py`、`repository.py`、`migrations/` | 业务持久化、稳定逻辑键及迁移；不写官方 checkpoint 内部表 |
| `api/app.py`、`web/src/` | 异步 API 和三栏 React 工作台 |

旧父仓库的四类知识库、SOP、离线工具和未提交修改均保留。原始 1054 份 SOP 可精确访问，**不代表这些 SOP 都已自动化执行**。

## 测试

```bash
scripts/test.sh
```

脚本创建/复用独立 `netops_test` 数据库，执行 Alembic 与官方 Saver setup，再运行 Python 测试和前端构建。只清理明确指定的测试库业务数据，通过 Saver 公共接口清理测试 thread；不会清理实际 `netops` 数据库。数据库角色需有创建测试数据库权限；没有权限时由管理员准备独立测试库，设置 `TEST_DATABASE_URL` 后在 `netops-agent` 环境运行 pytest。

真实浏览器验收（会重启本项目 API、Worker、Web，请避免其他人同时使用该实例）：

```bash
scripts/setup-browser.sh  # Ubuntu 22.04 x86_64，测试依赖也只解包到项目目录
conda run -n netops-agent python scripts/browser_smoke.py
```

第一阶段兼容性验收产物在 `artifacts/`，包含等待/报告截图和 Run 身份记录；此脚本只接受 Fake 模式。第二阶段确定性测试还导出 `artifacts/engineering-phase2a/{fiber,module,config}.json`，明确标记 `DETERMINISTIC_HTTP_STUB_NOT_REAL_LLM`，其中 Token 为合成测试值，不能记入真实调用成本。历史工程交付见 [第二阶段 A 交付记录](docs/phase2a-delivery.md)，最新真实模型结果见 [复核与功能验收](docs/phase2a-acceptance.md)。

## 恢复与故障处理

- `WAITING_HUMAN` 没有活动 Job，Worker 可以空闲或处理其他诊断。原会话反馈在一次事务中保存消息、RESUME Job 并更新 Run；`thread_id=run_id`。
- 消息与反馈请求有唯一约束；相同幂等键且内容相同返回原结果，内容不同或旧请求返回 409。
- 已保存的工具结果、Evidence 和 Report 在节点重执行时复用。官方图状态是执行位置、计划、预算和消费标记的权威来源。
- 服务重启后，START 使用 checkpoint 选择首次输入、`None` 续跑或补齐等待/终态；已消费 RESUME 不重复投递。
- 中断恢复的 pending writes 窗口、请求不匹配或版本不一致进入 `RECOVERY_REQUIRED`，禁止盲目重放。保留 Run/Job 和日志，由维护者核对原 Job；可取消尚未运行的 Run。没有自动接管管理员 API。同一 Job 最多领取 3 次，超过后停止自动推进。
- 第二个 Worker 拒绝启动：检查 `scripts/status.sh` 与 Worker 日志，确认旧进程完全停止后再启动。advisory lock 只防误启动，不承诺网络分区下的分布式 fencing。
- 数据库失联：Worker 停止领取、取消当前执行并退出，保留对账记录；修复连接、确认旧进程停止后启动。
- HTTP 409：通常是正在运行、旧 request_id 或重复标识内容不同；重新加载会话，不创建替代 Run 绕过限制。
- 页面连接失败：确认 `scripts/status.sh`，检查 5173 转发、API 健康检查及 `.runtime/logs`。端口更改后同步 `.env`，重启 Vite 以刷新代理配置。
- 全量知识发生变化：保留旧版本资产或核对受影响 Run，不能静默把新知识当作原快照继续。

## 范围与后续

测试数据的格式、覆盖范围、样本示例及结果文件位置见 [测试集与评估数据说明](evals/README.md)。原 20 条保留，新增 200 条检索候选与独立的 60 个诊断任务；48 个网管场景及现场观测分开保存，均待领域审核。

保留七节点、官方 PostgreSQL Saver、单 Worker、幂等与版本校验。新增完整请求输入预算、L0–L4 视图压缩、时效复用、版本化知识单元，以及 BM25/BGE-M3/RRF/Reranker/父块回取。SOP Markdown 和 JSON 不参与混合索引，JSON 按结构访问。原知识、Evidence、消息与 Checkpoint 不被压缩结果覆盖。

历史 GPU 实测见 [GPU RAG 交付](docs/phase2c-rag-delivery.md)；当前工程、数据、36 次真实开发调用及未通过项见 [阶段 2D 交付](docs/phase2d-simulator-evaluation-delivery.md)，领域评审仍待完成。未实施真实设备写操作、MCP、Multi-Agent、多 Worker、独立 Memory、FAISS、GraphRAG 或经验演进模块；到此停止扩展。
