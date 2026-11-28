#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_api.py — 智能向导 JSON API (非交互, 供网管程序/其他 agent 调用)。

引擎层: 诊断/向导/助手全部 JSON 进出, 无 print/input。路由全走确定性步骤图
(WizardEngine), LLM 只做输入理解与解读 (sop_assistant)。

接口:
  diagnose(alarms: list[str]) -> dict
      告警组 → 抑制过滤/分层视图/指纹匹配/根因候选
  wizard_new(alarm_code: str, choice: int = 1) -> dict
      告警代码 → 会话 (含 SOP meta/入口 3.1~3.3/首步 peek); 多命中时返回 choices
  wizard_answer(session_id, choice) -> dict
      选择 (1..N / "b" 返回 / "q" 中止 / {"action_clear": bool}) → 新 peek / 终态
  assistant(text: str) -> dict
      自然语言 → 告警提取 + diagnose (+ ai_summary, LLM 可用时)

会话状态: 进程内存 (_SESSIONS dict, session_id → WizardEngine); 跨进程部署时
仅需替换存储层, 接口签名不变。

CLI 调试: python3 sop_api.py diagnose "OTU_LOF,ODU_AIS"
          python3 sop_api.py wizard OCD --steps 2,1
          python3 sop_api.py assistant "支路盘报 ODU_AIS ..."
"""

import json
import os
import sys
import time
import uuid
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_GRAPH_DIR = _ROOT / "tools/sop_graph"
sys.path.insert(0, str(_ROOT / "tools"))

from sop_wizard import (WizardEngine, load_index, load_sop, lookup,  # noqa: E402
                        finish_data)
from sop_diagnose import (normalize_alarm, parse_alarms, diagnose as _diag,  # noqa: E402
                          match_fingerprints, layer_rank)
from sop_expr import apply_expr  # noqa: E402  AI 表述缓存 overlay (路由字段不动)
from kb_registry import lib_of_graph, resolve_lib  # noqa: E402  型号先验消歧 (B3)

_INDEX = None
_SESSIONS = {}

# 会话治理: TTL 过期回收 + 数量上限 (长时间运行不泄漏内存; 跨进程部署仍只需替换存储层)
_SESSION_TTL = 1800     # 30 分钟
_SESSION_MAX = 1000


def _purge_sessions(now=None):
    """惰性清理: 过期的向导会话。"""
    now = now or time.time()
    for sid in [s for s, v in _SESSIONS.items()
                if now - v.get("created", now) > _SESSION_TTL]:
        _SESSIONS.pop(sid, None)


def _new_session(eng, trace, g):
    """新会话登记: 先清过期, 超上限时逐出最旧。"""
    _purge_sessions()
    if len(_SESSIONS) >= _SESSION_MAX:
        oldest = min(_SESSIONS, key=lambda s: _SESSIONS[s].get("created", 0))
        _SESSIONS.pop(oldest, None)
    sid = uuid.uuid4().hex[:12]
    _SESSIONS[sid] = {"eng": eng, "trace": trace, "g": g, "created": time.time(),
                      "prov": []}
    return sid


def _index():
    global _INDEX
    if _INDEX is None:
        _INDEX = load_index()
    return _INDEX


def _load_fingerprints():
    p = _GRAPH_DIR / "fingerprints.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"entries": []}


# ============================================================
# 1) 诊断
# ============================================================
def _sop_lib(sop_id):
    """SOP 所属知识库: 命中多库时按 OTN<FW<CT 序以 / 连接 (2026-08-27 三库注册表化;
    原二元 OTN/FW 判定退役, 字符串兼容: 单命中仍返回 'OTN'/'FW'/…)。"""
    if not sop_id:
        return ""
    import kb_registry
    hits = [lib["tag"] for lib in kb_registry.LIBS
            if (kb_registry.graph_dir_path(lib) / f"{sop_id}.json").is_file()]
    return "/".join(hits)


def diagnose(alarms):
    """告警组 → 诊断 dict (抑制/分层/指纹/候选)。alarms 为告警名/笔记名/斜杠名混合。
    候选标注 lib (OTN/FW); 同名双库告警 (91 个) 展开为两个候选, 各指向对应库 SOP。"""
    index = _index()
    alarms = [normalize_alarm(index, a) for a in alarms]
    suppressed, scored = _diag(index, alarms)
    sev = index.get("severity", {})
    for r in scored:
        r["severity"] = sev.get(r["alarm"], "未标注")
        r["lib"] = _sop_lib(r.get("sop"))
    # 同名双库: relations.sop 为单值(被覆盖), 按索引 alarms[alarm] 的 SOP 列表补齐另一库候选
    extra = []
    alarms_idx = index.get("alarms") or {}
    for r in scored:
        sops = alarms_idx.get(r["alarm"]) or []
        if len(sops) > 1 and r.get("sop"):
            for sid in sops:
                if sid != r["sop"]:
                    extra.append({**r, "sop": sid, "lib": _sop_lib(sid)})
    scored.extend(extra)
    # 同名双库候选: 得分相同(同告警展开), OTN 优先展示 (2026-08-21 页面优先显示 OTN)
    _LIB_PRI = {"OTN": 0, "OTN/FW": 0, "FW": 1, "": 2}
    scored.sort(key=lambda r: (-r["score"], _LIB_PRI.get(r.get("lib", ""), 2)))
    active = [a for a in alarms if a not in dict(suppressed)]
    layered = sorted(active, key=layer_rank)
    exact, partial = match_fingerprints(_load_fingerprints(), alarms)
    partial = [r for r in partial if len(r["hits"]) >= 2][:5]
    return {
        "alarms": alarms,
        "suppressed": [{"alarm": d, "by": s} for d, s in suppressed],
        "layered": layered,
        "layer_hint": ("根因通常在最上游有告警的层（下游多为下插/回插伴随）"
                       if len(layered) > 1 else ""),
        "fingerprints": {"exact": exact, "partial": partial},
        "candidates": scored,
    }


def diagnosis_text(result):
    """diagnose() 结果 → 人读文本 (CLI/报告用; 与原 print_diagnosis 输出等价)。"""
    lines = [f"输入告警: {result['alarms']}"]
    if result["suppressed"]:
        lines.append("\n[抑制过滤] 以下伴随告警被原发告警抑制，已从候选剔除：")
        for s in result["suppressed"]:
            lines.append(f"  ✗ {s['alarm']}（被 {s['by']} 抑制）")
    if len(result["layered"]) > 1:
        lines.append("\n[分层视图]（上游 → 下游，建议按此顺序逐层定位）")
        lines.append("  " + " → ".join(result["layered"]))
        if result["layer_hint"]:
            lines.append(f"  提示：{result['layer_hint']}。")
    if result["fingerprints"]["exact"]:
        lines.append("\n[指纹精确命中]（组合指纹完整覆盖输入告警集）")
        for r in result["fingerprints"]["exact"]:
            lines.append(f"  ◆ {r['biz']} 业务 | 命中 {', '.join(r['hits'])}")
            lines.append(f"    故障点/处理: {r['fix'].replace(chr(10), ' / ')}")
            lines.append(f"    处理流程页: {', '.join(r['pages'])}")
    if result["fingerprints"]["partial"]:
        lines.append("\n[指纹部分命中]")
        for r in result["fingerprints"]["partial"]:
            lines.append(f"  ◇ {r['biz']} 业务 | 命中 {len(r['hits'])}/{len(result['alarms'])}: "
                         f"{', '.join(r['hits'])} | 故障点: {r['fix'].split(chr(10))[0]}")
    lines.append("\n[根因候选]（按得分降序）")
    for i, r in enumerate(result["candidates"], 1):
        line = f"  {i}. {r['alarm']}"
        if r.get("sop"):
            line += f"  → {r['sop']}"
        line += f"  得分 {r['score']}"
        if r.get("hits"):
            line += f"  伴随命中 {len(r['hits'])}/{r.get('n_related', '?')}: {', '.join(r['hits'])}"
        if r.get("note"):
            line += f"  [{r['note']}]"
        lines.append(line)
    return "\n".join(lines)


# ============================================================
# 2) 向导会话
# ============================================================
def wizard_new(alarm_code, choice=1, model=None):
    """告警代码 → 新向导会话。多 SOP 命中且未选时返回 {"choices": [...]}。
    model: 网元型号先验 (自动化场景, B3) —— 多库同码时经 kb_registry.resolve_lib
    直接定位该库唯一 SOP, 免 choices 问人; 识别不了维持旧行为。"""
    index = _index()
    hits = lookup(index, alarm_code)
    if not hits:
        return {"error": f"未找到告警 [{alarm_code}] 的 SOP", "code": "ALARM_NOT_FOUND"}
    if len(hits) > 1 and model:
        tag = resolve_lib(model)
        if tag:
            in_lib = [h for h in hits if (lib_of_graph(h[0]) or {}).get("tag") == tag]
            if len(in_lib) == 1:
                hits = in_lib
    if len(hits) > 1 and choice is None:
        return {"choices": [{"sop_id": s, "key": k} for s, k in hits]}
    hit = hits[min(choice, len(hits)) - 1] if len(hits) > 1 else hits[0]
    sop_id = hit[0]
    g = load_sop(sop_id)
    trace = []
    eng = WizardEngine(g, trace, index)
    sid = _new_session(eng, trace, g)
    out = {"session_id": sid, **eng.entry_data(), "peek": eng.peek(),
           "terminal": eng.finished_term}
    # AI 表述缓存 overlay (试点): 命中则 actions 换润色文本, 原文存 step.orig;
    # 无缓存/失配原样返回, 引擎与路由完全无感
    apply_expr(g, out.get("peek"))
    # 2026-09-03 P4⑪: 族 SOP frontmatter 级别是复合串 (如「B 类紧急；S 类提示」),
    # 引擎按词表序取首个会把 S 类过报成紧急 —— 索引 severity 以知识库笔记为权威
    # 且按码展开, 会话级别按用户所查告警码解析 (VOLT_HIGH=主要/POWER_HIGH_48V=紧急)
    per_code = (index.get("severity") or {}).get(hit[1])
    if per_code and per_code != "未标注" and per_code != out["meta"].get("severity"):
        out["meta"]["severity"] = per_code
    return out


def wizard_answer(session_id, choice, prov=None):
    """会话推进: choice=选项编号 / "b" / "q" / {"action_clear": bool}。
    prov: 本步应答来源留痕 (trace 一行一应答不变量不动, provenance 为旁挂审计)。"""
    s = _SESSIONS.get(session_id)
    if not s:
        return {"error": f"会话不存在或已过期: {session_id}", "code": "SESSION_EXPIRED"}
    if time.time() - s.get("created", time.time()) > _SESSION_TTL:
        _SESSIONS.pop(session_id, None)
        return {"error": "会话已过期 (30 分钟无活动), 请重新进入向导", "code": "SESSION_EXPIRED"}
    eng, g, trace = s["eng"], s["g"], s["trace"]
    pk, term = eng.answer(choice)
    # provenance 旁挂 (B2): 每次有效应答至多 1 条; 缺省 human:web 保证 Web 旧调用兼容
    prov_entry = prov or {"source": "human:web"}
    s.setdefault("prov", []).append(prov_entry)
    # 2026-08-27: 跨 SOP 跳转后前端需要当前实际 SOP 上下文 (标题/告警码),
    # 否则步骤卡无「已转入 X」提示、右侧流程图仍按原告警定位
    cur = eng.active()
    if pk.get("step"):
        apply_expr(cur.g, pk)      # AI 表述 overlay 按当前活动 SOP 寻址缓存
    out = {"session_id": session_id, "peek": pk, "terminal": term,
           "sop_meta": {"sop_id": cur.g["meta"].get("sop_id"),
                        "title": cur.g["meta"].get("title", ""),
                        "alarms": cur.g["meta"].get("alarms", []),
                        "severity": cur.g["meta"].get("severity", "")}}
    if term:
        out["report"] = finish_data(g if not eng.child else eng.child.g, term, trace)
        out["report"]["provenance"] = s.get("prov", [])
        _audit_log(session_id, g, term, trace, s.get("prov", []))
        _SESSIONS.pop(session_id, None)
    return out


def _audit_log(session_id, g, term, trace, prov=None):
    """终态留痕 (P1): SOP_AUDIT_LOG 环境变量指向 JSONL 文件时追加一条记录 (操作审计)。
    未配置时不写任何文件; 写失败仅告警不阻断会话。provenance 为应答来源旁挂 (B2)。"""
    path = os.environ.get("SOP_AUDIT_LOG")
    if not path:
        return
    try:
        rec = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "session_id": session_id,
            "sop_id": g["meta"].get("sop_id"),
            "alarms": g["meta"].get("alarms"),
            "title": g["meta"].get("title"),
            "terminal": term,
            "steps_visited": len({s for s, _, _ in trace if s}),
            "trace": [{"step": s, "cond": c, "to": t} for s, c, t in trace],
            "provenance": prov or [],
        }
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"  [审计日志写入失败 {path}: {e}]", file=sys.stderr)


def wizard_sessions():
    """当前活动会话 (调试用; 先惰性清过期)。"""
    _purge_sessions()
    return {"sessions": list(_SESSIONS)}


def wizard_peek(session_id):
    """只读取既有会话当前视图 (不推进不落 prov)。"""
    s = _SESSIONS.get(session_id)
    if not s:
        return {"error": f"会话不存在或已过期: {session_id}", "code": "SESSION_EXPIRED"}
    eng = s["eng"]
    cur = eng.active()
    pk = eng.peek()
    if pk.get("step"):
        apply_expr(cur.g, pk)
    return {"session_id": session_id, "peek": pk, "terminal": eng.finished_term,
            "trace": [{"step": a, "cond": b, "to": c} for a, b, c in s["trace"]],
            "sop_meta": {"sop_id": cur.g["meta"].get("sop_id"),
                         "title": cur.g["meta"].get("title", ""),
                         "alarms": cur.g["meta"].get("alarms", []),
                         "severity": cur.g["meta"].get("severity", "")}}


# ============================================================
# 3) 自然语言助手
# ============================================================
def assistant(text):
    """自然语言 → {alarms, diagnosis, ai_summary?}。LLM 无 key 时 ai_summary 缺省。
    解析不出告警代码时, 按现象关键词给出可能的入口/告警候选 (推测, 明确告知)。
    note = 基础引导; hint_note = 层级推测提示 (前端单独一行高亮)。
    diagnosis.input_evidence = 每个输入告警的命中依据 (告警码直查/笔误归正/中文名/
    现网惯用名/LLM 提取, 2026-09-04), 前端悬停输入 chip 可查, 识别结果可复核。"""
    from sop_assistant import (extract_alarms_detail, phenomenon_hints,
                               cause_fallback_hints)
    index = _index()
    detail = extract_alarms_detail(text, index)
    alarms = [d["alarm"] for d in detail]
    if not alarms:
        # 三层兜底 (2026-08-21): 现象关键词 → 症状词→可能原因告警 → 常见根因短清单。
        # 目标: 永远给出可点的候选告警, 不再裸报「未识别到告警代码」。
        hints = phenomenon_hints(text, index)
        note = ("未识别到告警代码：请在输入中包含告警代码"
                "（如 OTU_LOF、ODU_AIS），或直接粘贴网管当前告警列表")
        hint_note = ""
        if hints:
            hint_note = ("以下按你的描述关键词命中的**可能现象/告警**为推测候选"
                         "（非精确解析），请核对网管实际告警后选择，或进入对应现象入口排查")
        else:
            hints = cause_fallback_hints(text, index)
            layer = hints[0].get("layer") if hints else None
            if layer == "symptom":
                hint_note = ("以下按症状关键词推测的**可能原因告警**为候选"
                             "（非精确解析），请核对网管实际告警后选择")
            elif layer == "common":
                hint_note = ("输入未命中任何现象/症状关键词，以下为**常见根因告警**候选，"
                             "请核对网管实际告警列表后选择")
        return {"alarms": [], "note": note, "hint_note": hint_note, "hints": hints}
    result = diagnose(alarms)
    result["input_evidence"] = {d["alarm"]: d["why"] for d in detail}
    return {"alarms": alarms, "diagnosis": result}


# ============================================================
# CLI 调试入口
# ============================================================
def _cli():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    if cmd == "diagnose" and len(sys.argv) > 2:
        r = diagnose(parse_alarms(sys.argv[2]))
        print(diagnosis_text(r))
    elif cmd == "assistant" and len(sys.argv) > 2:
        r = assistant(sys.argv[2])
        if r.get("diagnosis"):
            print(diagnosis_text(r["diagnosis"]))
        if r.get("ai_summary"):
            print(f"\n[AI 解读] {r['ai_summary']}")
        if not r.get("alarms"):
            print(r.get("note", ""))
    elif cmd == "wizard" and len(sys.argv) > 2:
        r = wizard_new(sys.argv[2], choice=None)
        if "choices" in r:
            print(json.dumps(r, ensure_ascii=False, indent=1))
            return
        if "error" in r:
            print(r["error"])
            return
        print(json.dumps({k: r[k] for k in ("session_id", "meta", "peek")},
                         ensure_ascii=False, indent=1))
        steps = []
        if "--steps" in sys.argv:
            steps = sys.argv[sys.argv.index("--steps") + 1].split(",")
        for c in steps:
            rr = wizard_answer(r["session_id"], c.strip() or "1")
            print(f"\n-- answer({c!r}) --")
            print(json.dumps(rr, ensure_ascii=False, indent=1)[:2000])
    else:
        print(__doc__)


if __name__ == "__main__":
    _cli()
