---
name: otn-alarm-wizard
description: 告警故障处理系统（OTN/POTN/FonsWeaver 网管告警智能处理）：多告警根因诊断（抑制过滤/分层视图/指纹匹配）+ 单告警逐步处理向导（确定性路由）+ 自然语言入口。当用户说「网管报了X告警怎么处理」「这几个告警一起出现」「帮我看这批告警」「按SOP走一遍处理流程」或需要把告警处理能力接入程序/agent 时使用。引擎为 tools/sop_api.py（JSON API），CLI 入口 sop_diagnose/sop_wizard/sop_assistant。是 [[otn-alarm-sop]] 与 [[otn-alarm-flowchart]] 的使用侧对应物（建图/建SOP → 用它们处理告警）。
---

# OTN 告警智能处理向导（诊断 + 逐步向导 + 自然语言）

处理网管告警的三步链路，全部基于已生成的 217 份 SOP 步骤图（`tools/sop_graph/`）：

```
告警输入 ──► 根因诊断 (sop_diagnose / api.diagnose)
              抑制过滤 → 分层视图 → 指纹匹配(29条) → 候选评分
           ──► 逐步向导 (sop_wizard / api.wizard_new+wizard_answer)
              定位3.1 → 第一分叉3.2 → 步骤循环(操作/观察/分支选择) → 终态报告
           ◄── 自然语言入口 (sop_assistant / api.assistant)
              LLM 提取告警 + 一句话解读 (无 key 正则回退)
```

## 铁律（先读）

1. **路由全走确定性步骤图引擎**（WizardEngine），LLM/agent 不得自行编造下一步或分支去向——所有步骤、选项、终态只能来自 `peek()` 返回的 options。
2. **高危操作**（选项 label 或 step.risk 标 ⚠️ 高危：环回/换盘/换光模块/光缆抢修）必须向用户显式提示风险并确认后才继续。
3. **防编造**：SOP 步骤之外的操作建议（菜单路径/命令/数值）不得输出；运维补充内容以「[运维补充]」原文呈现。
4. SOP 数据变更后必须先 `python3 tools/sop_graph_build.py --all` 重建步骤图与索引（未解析/悬空非零即失败），再调用本向导。

## 调用方式

### 方式一：CLI（人工/脚本）
```bash
python3 tools/sop_diagnose.py "OTU_LOF, ODU_AIS, SM_BDI, PM_BDI"   # 多告警根因诊断
python3 tools/sop_wizard.py OTU_LOF                                # 单告警逐步向导
python3 tools/sop_assistant.py "支路盘报 ODU_AIS，对端还有 SM_BDI"    # 自然语言
```

### 方式二：Python API（网管程序/其他 agent 推荐）
```python
import sys; sys.path.insert(0, "tools")
import sop_api
r = sop_api.diagnose(["OTU_LOF", "ODU_AIS", "SM_BDI"])      # → dict(候选/指纹/分层)
w = sop_api.wizard_new("OTU_LOF")                            # → {session_id, peek}
a = sop_api.wizard_answer(w["session_id"], "1")              # → {peek|terminal, report}
t = sop_api.assistant("网管报了OTU_LOF和ODU_AIS")               # → {alarms, diagnosis, ai_summary?}
```
完整函数签名与 JSON schema 见 `references/api.md`。

### 方式三：Web 页面（给人用，浏览器点选）

> Windows 环境: 命令用 `py -3` 替代 `python3`; 控制台中文乱码先 `set PYTHONIOENCODING=utf-8`; 本机 CI 用 `tools\ci.bat`。
```bash
python3 tools/sop_web.py            # http://127.0.0.1:8600；--host 0.0.0.0 局域网共享
```
同一 sop_api 引擎的 HTTP 薄壳（标准库 http.server，零依赖）：深/浅色主题、候选行「SOP」抽屉（GET /api/sop/{sop_id} 返回 SOP 全文）、LLM 状态灯（10s 刷新）、双场景回归 `/?selftest=1` 与 `/?selftest=escalate`。

**AI 边界（定版）**：LLM 只做两件事——输入理解（自然语言提取告警）与处理报告的原因总结（/api/report/cause，完成场景调用、结果护栏）；诊断区 AI 解读与 ai_summary 已停用。路由永远走确定性步骤图引擎。

## Agent 使用向导时的分工

- **理解用户输入**（把口语映射到选项编号/回检 y/n）→ agent/LLM 做
- **决定下一步**（步骤图路由）→ 引擎做，agent 只透传 `answer(choice)`
- **呈现步骤**：渲染 peek 的 step（title/position/risk/actions/criteria）与 options 给用户，一次一步
- **终态处理**：terminal 非空时按 report 收尾（END_OK→验证清单+轨迹；END_ESCALATE→售后交付清单；ABORTED→中止）
- **跨 SOP 跳转**（kind=sop）：引擎自动嵌套子向导，agent 无需特殊处理
- **子流程**（step.id 形如 `4-B-1#3`，即 SOP「#### 子流程」表格逐行）：每行固定「消除→结束 / 仍存在→下一行」两选项，走完由引擎按分支链续走（如 →4-C），agent 照常透传编号即可，无需特殊处理

## LLM 配置（sop_assistant 用）

优先级：环境变量（LLM_API_KEY/LLM_BASE_URL/LLM_MODEL）> 配置文件（项目根 `llm_config.json`，已 gitignore）> 无 key 正则回退。`base_url` 填服务根（如 `http://127.0.0.1:1234`）会自动补 `/v1`，OpenAI 兼容端点均可（LM Studio/Ollama/vLLM 等）。

## 关键文件

- `tools/sop_api.py` — JSON API 引擎（diagnose/wizard_new/wizard_answer/assistant）
- `tools/sop_wizard.py` — WizardEngine 路由状态机 + CLI；`tools/sop_diagnose.py` — 诊断 CLI
- `tools/sop_assistant.py` — 自然语言 CLI（LLM 提取/解读）
- `tools/sop_graph/` — 步骤图数据（alarm_index.json 告警索引 + fingerprints.json + 每告警 JSON）
- `tools/sop_graph_build.py` — 数据重建入口（SOP 变更后必跑 `--all`；`tools/ci.sh` 本地 CI 全链）
- `OTN告警性能知识库/06-告警处理流程SOP/` — SOP 原文（步骤图的真相源）

## 边界与已知限制

- 会话状态为进程内存（API 单进程内使用）；跨进程部署需替换 `sop_api._SESSIONS` 存储层，接口签名不变
- 指纹两条并列命中（如「A端支路盘↔客户」vs「C端线路盘↔对端」）是位置信息缺失的预期行为，应提示用户按告警实际位置选择
- 完整抑制关系图（PDF 图 2-1）尚未入库，当前仅文本明确边（OTRX_ABSENT→RLOS→IOPM_HIGH/LOW）
