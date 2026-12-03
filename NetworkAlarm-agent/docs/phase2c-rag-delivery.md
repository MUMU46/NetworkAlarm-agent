# GPU Agentic RAG 增量交付 · 2026-12-03

账户已恢复后的后续结果以 [真实模型复验记录](phase2c-real-model-revalidation.md) 为准；下文 HTTP 402 与 v3 记录为该交付时的历史状态。

以下为账户恢复前的阶段记录。本期以合并后的 04 为唯一检索依据，先完成 [Context 阶段](phase2b-context-delivery.md) 的 109 项工程检查和真实调用验证，再实施 GPU RAG。当时工程与 GPU 验证通过，真实端到端验收未通过；DeepSeek 返回 HTTP 402，使当时修复后的 `phase2c-rag-v3` 未能进行付费模型复验。随后已恢复 HTTP 200 并开展 v5 复验，当前结果见上方链接。没有回退 Fake，也没有把领域规则报告当作 LLM 完成诊断。

原第二阶段 A 已有 JSON Output、Schema 校验、有界纠错、提供商重试、调用预算与审计，均复用。02 Harness / 03 Runtime 的七节点、官方 Saver、单 Worker、PendingObservation、原会话恢复、幂等及版本保护保留。本期增加其 Context 与知识访问边界，不另建 Graph、Repository、数据库或 Memory 系统。修复前后失败轨迹均保留。

## 实际实现

- `domain/evidence.py`、`agent/context.py`、`agent/token_budget.py`：相关设备/端口和假设证据选择、TTL、未知时间和同刻冲突、完整发送请求预算、L0–L4、SOP 条件/风险保护、长父块目录及显式章节加载。原始证据、消息、SOP/知识正文不改写。Composer 只按已有引用读取，不调用模型或语义检索。
- `knowledge/ingestion.py`：四库明确目录白名单，确定性清洗、Markdown 标题和已确认的纯文本流程标题解析。短文档一条 `both`，长文档保留完整流程/文档 Parent，Child 只有排序视图。不可安全拆分的大段生成明确标记的标题视图，不偷偷截断。当前长 Parent 采用完整文档作为保守流程闭包，没有强行推断 PDF 跨步骤边界。
- `knowledge/models.py`：唯一惰性推理适配器，本地完整快照、SHA256 权重身份、明确设备/UUID、FP16、批量推理、OOM 有界减批、超时后拒绝新任务。仅 Worker 主动语义访问和离线 CLI 加载 GPU；API 启动校验本地身份，精确访问不推理。超时不能取消已提交 CUDA 工作，需停止并重启对应 Worker。
- `knowledge/retrieval.py`：设备库先过滤，jieba/BM25 与归一化 BGE-M3 Dense，pgvector 精确 cosine 检索，RRF(k=60)，同父最多 2 个 Child、共 20 个重排候选，Cross-Encoder、按父最大分聚合去重、完整父块回取、版本/源文件/子父关系校验、关联 SOP 引用。不同模式分数不是可比较概率。BM25 分词和统计按库/不可变版本缓存。
- `knowledge/service.py`、原 `retrieve` 节点：RETRIEVE text 语义缺口接入；告警码、SOP ID、节点、Markdown 章节和已有父块引用直接访问。结果为父块及稳定引用，Checkpoint 保存引用与访问结果，不存重复全文。明确 FAILED、NO_MATCH、UNAVAILABLE、SCOPE_REQUIRED、DEGRADED；默认不允许检索降级，显式允许时记录原因。
- `knowledge/indexing.py`：独立 CLI 扫描、清洗、结构化单元、批量 Embedding、持久化、结构/向量/来源校验、READY 发布。新生成版本，不覆盖旧索引或自动激活。失败保留 FAILED。无 FAISS、HNSW 或独立 GPU 服务。
- 前端只增量展示真实检索路线、父/子 ID、索引与来源、上下文估算和证据时效；保留原业务入口。

语料白名单为注册四库中的 `02-告警处理/*.md`、`03-性能处理/*.md`、`01-告警信号流/*.md`、`04-附录/*.md`。不递归扫描全部 Markdown。SOP Markdown 仅直接访问，SOP JSON 完整结构导航，二者包括摘要/独有章节均不向量化、不进 BM25 或 Rerank。跨 SOP 和控制符仍由原确定性接口解析；Markdown 内非结构化引用保留原文，不能把未回取目标当成已读。

## 依赖、数据库与本机模型

仅在原 Conda `netops-agent` 安装可选推理依赖。PyTorch 2.6.0（pip CUDA 12.4）、Sentence Transformers 3.4.1、Transformers 4.48.3、numpy 2.2.2、jieba 0.42.1、rank-bm25 0.2.2、pgvector 0.4.1 等完整固定版本见 `requirements-rag.lock`；基础锁已有包版本保持相容，`pip check` 通过。没有修改 base、驱动、系统 CUDA 或其他项目。

模型路径：

```text
BGE-M3:
/home/ubuntu/.cache/huggingface/hub/models--BAAI--bge-m3/snapshots/5617a9f61b028005a4858fdac845db406aefb181
BGE-Reranker-v2-m3:
/home/ubuntu/.cache/netops-agent/models/bge-reranker-v2-m3/e099d4b9cdbd291b1569d416f19aaa6523570bc3
```

BGE-M3 复用现有完整权重。原代理不可达、Hugging Face 直连失败，缺失的 Reranker 通过 ModelScope 官方 BAAI 镜像的固定 revision 下载，逐文件核对大小/SHA256，保存 `netops-model-manifest.json`。模型来源：[BGE-M3](https://huggingface.co/BAAI/bge-m3)、[BGE-Reranker](https://huggingface.co/BAAI/bge-reranker-v2-m3)、[PyTorch 既有版本](https://pytorch.org/get-started/previous-versions/)。实际使用本地 Sentence Transformers，不增加 FlagEmbedding 等重复框架。

CUDA 逻辑卡号与 nvidia-smi 顺序不同。构建和本节评估时配置 CUDA 逻辑 **2**，UUID `0094af33-aace-02bb-040e-114f7e63cde0`，对应 nvidia-smi **1** 的 A5000；加载前核对 UUID，不自动换卡。曾使用的卡被外部任务占满，构建明确失败，没有杀其他进程。未使用已有忙碌的 Blackwell 卡；当前包不针对该卡推理。账户恢复复验时因空闲量变化改用 CUDA 4，详情见最新复验记录。

新增 Alembic `002_knowledge_index`，只增加 `knowledge_index_versions` / `knowledge_units`。沿用现有 PG/pgvector；业务表、Checkpoint 不迁移。新知识表的 SQLAlchemy metadata 单列，避免冻结的 001 动态 create_all 提前创建后续表；仍为同一数据库/引擎/会话。旧 READY、FAILED 代次全部保留。Run 固定检索模式、索引、模型权重身份与预处理，跨版本旧 Run 拒绝静默恢复；历史报告继续可查询。

## 构建与操作

```bash
conda run -n netops-agent python -m pip install -r requirements-rag.lock
conda run -n netops-agent python -m pip install --no-deps -e .
conda run -n netops-agent python -m alembic upgrade head
# 仅缺失时下载 Reranker；不重复下载 BGE-M3
conda run -n netops-agent python scripts/download_reranker.py
conda run -n netops-agent python scripts/gpu_probe.py
conda run -n netops-agent python -m netops.knowledge.indexing --report artifacts/rag/new-index.json
# 将新 READY ID 手动写入 .env；RAG_MODE=hybrid_rerank，随后 stop/start
scripts/stop.sh
scripts/start.sh
conda run -n netops-agent python scripts/verify_rag.py
conda run -n netops-agent python scripts/evaluate_retrieval.py
conda run -n netops-agent python scripts/evaluate_structure.py
scripts/test.sh -q
```

当前启用 `idx-20261203T041605788688Z`，策略 `md-parents-v2`。1923 篇文档，1735 条 `both`、188 条 Parent、1466 条 Child，共 3389 单元。1055 SOP MD、1054 SOP JSON 均排除混合索引。完整构建约 **80.04 秒**，含本地权重身份校验和冷加载；不是增量刷新耗时。现有全部索引代次的 knowledge_units 关系总占用约 **44.16 MiB**。离线脚本不要与同一张卡上高负载任务同时争抢资源。

## 工程验收与检索实测

`126 passed`（42.50 秒），保留原 95 项；包含真实 PostgreSQL/pgvector、原会话恢复、幂等、版本、非法工具/引用、预算、时效刷新、父子去重和源文件校验。前端构建、Ruff 与 pip check 通过。GPU probe 实际输出 1024 维和有限 Rerank logits，两个模型驻留分配峰值约 2.13 GiB；全索引 Embedding 分配峰值约 1.92 GiB、缓存预留峰值约 4.81 GiB。预留显存和模型分配显存不同，其他项目显存不计为本项目使用。

`verify_rag.py` 对 1923 个 Parent 正文逐一与清洗原文核对，孤立/跨库父子 0、无效向量 0、误入 SOP 0；精确 RLOS 查询 GPU 调用 0。该完整性检查保证来源正文未丢失，不代表领域专家已认可源手册内容或模型诊断。

用户确认当前没有已有专家标注，先交付 `evals/retrieval-candidates.json`：20 条跨四库候选查询，含同症状跨型号和长流程；一个主要目标源，未穷尽所有相关文档。以下**暂定指标不能作为正式检索准确率**。

| 方法 | Parent Recall@5 | Recall@20 | MRR@20 | p50 / p95 ms |
|---|---:|---:|---:|---:|
| BM25 Child | 0.60 | 0.90 | 0.4335 | 45.99 / 1577.07 |
| Dense Child | 0.60 | 0.80 | 0.4875 | 81.08 / 7349.66 |
| BM25 + Dense + RRF | 0.70 | 0.90 | 0.4893 | 84.66 / 106.86 |
| Hybrid + Rerank | 0.85 | 0.90 | 0.5392 | 986.84 / 2406.55 |

包含各模式首个冷请求，Dense p95 含加载。都先限 Child 候选，父块返回数量可能小于 20；默认线上返回 5 个 Parent。所有候选的设备库错误率 0、回取父正文与清洗源一致；这是适用性过滤和正文完整性，不是实际故障准确率。嵌入/重排冷暖调用与显存逐条保存在评估 JSON。

补充同库、同元数据、同分词、去重后均取 20 个 Parent 的纯 BM25 排序对照：Child 视图 Recall@5=0.60、Recall@20=0.90、MRR=0.4335；整篇 Recall@5=0.60、Recall@20=0.80、MRR=0.4274。只计算排序延迟，不能与上表完整回取耗时混用。Recall@5 相同，不能断言父子切分普遍优于整篇。1735 个短文档直接 Child=Parent；没有为了预设优势重复切分。

## 真实模型实验、实际问题及未通过项

Context 阶段浏览器目录 `artifacts/real-model-20261203T034919307743Z/`：线路/模块由真实模型 FINALIZE，线路含重启和不完整反馈澄清；配置场景主动 ESCALATE，效果失败。详细结果见 Context 交付。

RAG 两批真实实验保存在：

- `artifacts/real-model-20261203T041123895099Z/`：首次 3 条轨迹都判为失败，发现选择窗口漏掉高排名 Parent、反复全文请求、纯文本流程标题未识别等问题。保留证据，没有回填成功。
- `artifacts/real-model-20261203T041833285104Z/`：修复后的 3 条轨迹。线路 `d55d5116-c98b-4919-857a-0af1266cf653` 实际 Hybrid/Rerank、人工等待、服务重启、原 request/Run 恢复、不完整反馈澄清均执行；后续模型把 Child ID 当章节 ID，导致 ValueError / RECOVERY_REQUIRED。模块 `75b63b2a-2156-4ee2-a771-5215e83cd5c9` 实际语义检索和人工反馈，随后保守最小视图估算 16442 超过 16000，按 L4 退出；没有模型 FINALIZE，判失败。配置 `cd28a861-8788-4f52-948a-134fa51f0d92` 在第 2 次模型请求遇到 HTTP 402，判失败。

实际修复：检索排名跨人工反馈保持优先；显式 Parent 激活优先；已有全文不能靠重复回取绕过预算；章节目录显式提供，Child ID 与章节 ID 严格分开；非法章节在 decide 内拒绝并有界纠错，知识地址错误返回 FAILED，不冒充 Checkpoint 恢复歧义；原来源真的变更仍安全失败。还补齐了 L2 非关键父块正文裁减，保留当前/最高排名父块及所有导航引用，避免把额外父块当作最低必要内容。上述修复有回归测试；当时最终真实复验因 HTTP 402 未能执行，后续 v5 实际复验见文首链接。旧失败 Run 不改版本或 Checkpoint 强行续跑。

第二批提供商实际用量（不是费用报价）：

| 场景 | HTTP 次数 | 输入 Token | 输出 Token | 累计请求秒 | 结果 |
|---|---:|---:|---:|---:|---|
| 线路 | 8 | 53997 | 4547 | 22.59 | 非法章节，需核对 |
| 模块 | 9 | 70496 | 5126 | 25.34 | L4，缺少模型 FINALIZE |
| 配置 | 2 | 已知 3301 | 已知 661 | 3.81 | HTTP 402，1 次缺 usage |

金额维持未知，需以账户缓存用量、实时单价及账单核算；缺失 usage 不视为免费。完整三阶段调用与 Token 汇总、压缩指标、检索轨迹在 `artifacts/rag/diagnosis-verification.json`。线路实际 Context 达 L3，最高输入估算 15237/16000，提供商该轮输入 11127；必要证据完整。压缩减少的是本轮视图，不能据少量非同条件实验声称降低了总体费用或提升诊断准确率。

这批 RAG 初始报障显式增加自然语言知识问题，用于验证主动 RETRIEVE 的集成，不证明无检索意图提示下同样有效。这项当时待办已在账户恢复后实际执行，普通报障与附加知识问题分组记录，结果以最新复验记录为准；领域审阅仍待完成。没有隐藏追加摘要模型调用。

## 产物与边界

`artifacts/rag/` 内包含 `index-build-v2.json`、`gpu-probe.json`、`integrity-verification.json`、`retrieval-evaluation-v2.json`、`structure-evaluation.json`、`diagnosis-verification.json`，均为本机实际产物，Git 忽略大体积产物。API/前端仍为 8000/5173，历史报告和知识来源有只读浏览器检查产物 `history-verification.json` / `history-knowledge.png`。

保留限制：输入 Token 为明确标记的保守估算，不是 DeepSeek 官方 tokenizer 保证；不可安全压缩的必要观测/流程会 L4 退出。长 PDF 段落的标题视图可能降低召回；图像信号流未转换出的信息仍是知识缺失。未实现自动语义摘要、跨故障长期记忆、完整 PDF 图表理解或跨文档隐含引用推断。没有 MCP、Skill Evolution、多 Agent、多 Worker、FAISS、PageIndex、GraphRAG、独立 GPU 微服务或管理平台。工具始终是只读模拟网管，真实设备恢复未执行。
