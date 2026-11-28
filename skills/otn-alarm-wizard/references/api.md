# sop_api 函数签名与 JSON Schema

引擎：`tools/sop_api.py`（纯 JSON 进出，无 print/input）。导入方式：
```python
import sys; sys.path.insert(0, "tools")   # 或把 tools 加入 PYTHONPATH
import sop_api
```

## diagnose(alarms: list[str]) -> dict

输入告警名/笔记名/斜杠名（自动归一）。

```json
{
  "alarms": ["OTU_LOF", "ODU_AIS", "SM_BDI", "PM_BDI"],
  "suppressed": [{"alarm": "RLOS", "by": "OTRX_ABSENT"}],
  "layered": ["OTU_LOF", "SM_BDI", "ODU_AIS", "PM_BDI"],
  "layer_hint": "根因通常在最上游有告警的层（下游多为下插/回插伴随）",
  "fingerprints": {
    "exact":  [{"biz": "OTN", "hits": ["..."], "fix": "故障点/处理", "pages": ["RLOS-主流程"]}],
    "partial": [{"biz": "GE", "hits": ["..."], "fix": "...", "pages": [...]}]
  },
  "candidates": [
    {"alarm": "OTU_LOF", "sop": "SOP-OTU_LOF-OTU帧丢失告警处理",
     "hits": ["ODU_AIS", "PM_BDI", "SM_BDI"], "score": 0.842,
     "n_related": 3, "note": ""}
  ]
}
```
- `candidates` 按得分降序；`score = 伴随覆盖0.7 + 上游层先验0.15 + 关联集大小0.15`
- 辅助：`diagnosis_text(result) -> str`（人读文本，与 CLI 输出一致）

## wizard_new(alarm_code: str, choice: int = 1) -> dict

```json
{
  "session_id": "a1b2c3d4e5f6",
  "confirm": "3.1 定位文本", "routing": [["分支","判断","去向"]], "record": ["□ ..."],
  "meta": {"sop_id": "...", "alarms": [...], "title": "...", "severity": "...",
           "source": "...", "flow_pages": [...]},
  "peek": {"step": {...}, "options": [...]},
  "terminal": null
}
```
- 多 SOP 命中且 `choice=None` 时返回 `{"choices": [{"sop_id", "key"}]}`，选后再调
- `peek.step == null` 表示已到终态（见 terminal）

## peek 结构（wizard_new / wizard_answer 共用）

```json
{
  "step": {
    "id": "4-1", "title": "软复位", "position": ["网管"], "risk": false,
    "source": "[原文 步骤2-3]", "escalate": false,
    "actions": ["操作内容行..."], "criteria": ["观察句..."],
    "group": {"id": "4-A", "title": "端口配置一致性检查"}
  },
  "options": [
    {"label": "复位后告警消除 → ✅ 处理完成", "kind": "term", "target": "END_OK", "cond": "..."},
    {"label": "仍存在 → 步骤 4-2", "kind": "goto", "target": "4-2", "cond": "..."},
    {"label": "过低 → 步骤 4-B-1（然后 4-C）", "kind": "goto", "target": "4-B-1", "chain": ["4-C"], "cond": "..."},
    {"label": "过高 → 转入 IOP_HIGH_IOPM_HIGH", "kind": "sop", "target": "...", "cond": "..."},
    {"label": "不一致 → 修改为一致", "kind": "action", "target": null, "cond": "..."}
  ]
}
```
- kind 语义：`term` 终态 / `goto` 路由 / `sop` 跨SOP(引擎自动嵌套) / `action` 动作回检 / `next` 顺序
- `goto.chain`：顺序链剩余目标（原文「先 4-B-1 → 回检 → 仍存在 → 4-C」合并单选项），由引擎在链首走完后自动续走，调用方无需处理
- `peek.ask` 出现（无 step/options）时为动作回检提问，用 `{"action_clear": true|false}` 应答
- `step.group`（可选）：SOP 组标题节点（无分支/动作/观察的纯分组，如「4-A 端口配置一致性检查」）不占一步——引擎自动顺延到组内首个实际步骤并携带此分组上下文；渲染时作为分节标签展示即可

### 子流程行步骤（step.id 含 `#`）

goto 目标为子流程（SOP「#### 子流程 4-X-N」表格）时，引擎进入**逐行模式**：
- step.id 形如 `"4-B-1#3"`（子流程 id#行号），title 带「第 N/M 项」，actions 为该行操作
- 每行固定两选项：`告警已消除 → END_OK` / `仍存在 → 下一行|链尾目标|兜底升级`
- **sub_done 第三选项**：子流程 source 的 `[[笔记]]` 可归一出异名目标告警时（如 IOP_LOW 族子流程内嵌于 OTU_LOF SOP），增加 `{"kind": "sub_done"}` 选项——「子流程目标告警已消除、主告警仍存在 → 本子流程完成」→ 直接走链尾/主流程续接，跳过已无意义的后续行
- 全部行走完：有 chain → 续走链尾（可能是另一子流程或主流程步骤）；末行兜底 → `END_ESCALATE`；无链 → 回主流程父步骤的顺序下一步
- 空 rows 的引用型子流程（复用 pub_* 公共流程未展开）呈现为单步提示节点，`仍存在` 直接走链尾/回主流程
- 步骤 id 与子流程 id 冲突时**步骤优先**（保持既有路由）
- `"b"` 在行间逐行回退、由首行退回父步骤；trace 中行伪 id 原样保留（报告可读）

## wizard_answer(session_id, choice) -> dict

`choice`：选项编号字符串 `"1".."N"` / `"b"` 返回 / `"q"` 中止 / dict `{"action_clear": bool}`。

```json
{"session_id": "...", "peek": {...}, "terminal": null}
{"session_id": "...", "peek": {"step": null, "options": []},
 "terminal": "END_OK",
 "report": {"term": "END_OK", "term_name": "...", "result": "处理完成，告警消除",
            "alarms": [...], "title": "...",
            "trace": [{"step": "4-1", "cond": "...", "to": "END_OK"}],
            "verification": ["□ ..."]}}
```
- terminal 取值：`END_OK`（消除）/ `VERIFY`（第6节验证，含 verification）/ `END_ESCALATE`（升级，含 escalate{condition,handoff[]}）/ `SECTION5`（旁路，含 side_paths）/ `END_NOP` / `ABORTED`
- 终态后 session 自动失效；无效编号返回原 peek（terminal=null），调用方自行提示

## assistant(text: str) -> dict

```json
{"alarms": ["OTU_LOF", "ODU_AIS"], "diagnosis": {同 diagnose}, "ai_summary": "一句话解读"}
```
- `ai_summary` 仅 LLM 可用时存在；告警提取 LLM 失败自动正则回退
- LLM 配置：环境变量 `LLM_API_KEY/LLM_BASE_URL/LLM_MODEL` > 项目根 `llm_config.json` > 回退

## CLI 调试

```bash
python3 tools/sop_api.py diagnose "OTU_LOF,ODU_AIS"
python3 tools/sop_api.py assistant "网管报了 OTU_LOF 和 ODU_AIS"
python3 tools/sop_api.py wizard OCD --steps 2,2,2,1
```

## 错误码 (稳定契约)

所有错误响应形如 `{"error": "...", "code": "<CODE>"}`:

| code | 含义 |
|---|---|
| `UNAUTHORIZED` | 未带/错误 token (401) |
| `BAD_REQUEST` | 参数缺失/请求体非法 (400) |
| `NOT_FOUND` | 未知路径 (404) |
| `ALARM_NOT_FOUND` | 告警无 SOP (wizard_new) |
| `SOP_NOT_FOUND` | SOP 全文不存在 (/api/sop) |
| `SESSION_EXPIRED` | 会话不存在或 30 分钟过期 |
| `PAYLOAD_TOO_LARGE` | 请求体 > 1MB (413) |
| `RATE_LIMITED` | 每 IP 60s 120 次上限 (429) |
| `INTERNAL_ERROR` | 服务端异常 (500) |

完整 OpenAPI 3 描述: `docs/api/openapi.json`。

## P1 数据字段

- `diagnose.candidates[].severity` — 告警级别受控词表 (紧急/主要/次要/提示/未标注), 来自知识库笔记 frontmatter (SOP 缺失时回退)
- `alarm_index.json` 新增 `lookup` (归一键→键 预计算查找表) 与 `severity` (代码→级别)
- `tools/sop_graph/stats.json` — 双库规模统计 (确定性, /api/meta.stats 同步返回)
- 向导终态审计: 环境变量 `SOP_AUDIT_LOG=<jsonl 路径>` 开启, 每条记录含 ts/session_id/sop_id/alarms/terminal/trace

## Web 附加端点（sop_web.py）

- `GET /healthz` → `{status, version, sops, alarms}` — 存活探针（不触发 LLM 探测）
- `GET /api/meta` 新增 `version` 字段；`--token <串>` 启用 Bearer 认证（请求头 `Authorization: Bearer <串>` 或 URL `?token=<串>`）；POST 请求体上限 1MB(413)，每 IP 60s 120 次(429)；向导会话 30 分钟 TTL

- `GET /api/sop/{sop_id}` → `{sop_id, title, alarms, library(OTN/FW), markdown(SOP 全文), flow{file,dir,pages}, source}` — SOP 全文关联查看（页面抽屉数据源；流程图页定位信息，页面不展示）
- `GET /api/meta` → `{sops, alarms, fingerprints, llm{configured, source, model, status, err, age}}` — status 枚举：none(未配置)/untested(已配置未调用)/ok(最近调用成功)/fail(最近调用失败或探测失败)/reachable(探测可达待调用)
- `POST /api/report/cause` → `{cause}` — 处理结论 AI 总结（完成场景；无 key/失败返回 null，前端保留规则结论）；**诊断区 AI 解读已停用**（analyze 不再返回 ai_summary）

## 冒烟场景（回归基线）

| 场景 | 输入 | 断言 |
|---|---|---|
| 风暴根因 | diagnose([OTU_LOF,ODU_AIS,SM_BDI,PM_BDI]) | 候选第一 = OTU_LOF (≈0.84) |
| 一步消除 | wizard OCD → answer("1") | terminal=END_OK，report.trace 含 4-1 |
| 全链升级 | wizard OCD → "2","2","2","1" | terminal=END_ESCALATE，含交付清单 |
| 动作回检 | wizard LINK_DOWN → "1","2","1",{action_clear:true} | ask 出现 → END_OK |
| 子流程逐行 | wizard OTU_LOF → "2","1","2"×8,"2" | peek.step.id 走到 `4-B-1#9`，末行仍存在 → 进入步骤 4-C |
| 子流程消除 | wizard OTU_LOF → "2","1","1" | 行1 即消除 → terminal=END_OK，trace 含 `4-B-1#1` |
| 子流程目标达成 | wizard OTU_LOF → "2","1","2","3" | 行2 选 sub_done（IOP_LOW 消除/OTU_LOF 仍存在）→ 进入步骤 4-C |
| 跨SOP嵌套 | wizard OTP_RLOS → 走 4-1 选[1] | 自动转入 IOP 族向导 |
| 中止 | answer("q") | terminal=ABORTED（不退进程） |
