#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_logic_audit.py — SOP 步骤图语义/逻辑 LLM 审计通道 (2026-09-13, 只报不改)。

与确定性门禁的分工:
  sop_audit / sop_invariants  管「对不对」——可达性/悬空/丢动作/句式 (规则, 已归零)
  本工具                     管「顺不顺/清不清晰」——选项歧义/复合条件/顺序/冗余
                                (语义层, LLM 只输出 findings, 永不进数据)

链路: 步骤图 JSON → 紧凑序列化 (带步骤/行定位 id) → LLM 审查 (结构化 JSON
findings) → 确定性后处理 (kind/severity 归一 + 定位幻觉过滤 + 设计使然豁免)
→ docs/ 审计底账 (raw + 过滤后 + 汇总报告)。裁决与修复走老路:
人工逐条裁决 → 改 SOP 源数据 → sop_graph_build --all → 双门槛归零。

用法:
  python3 tools/sop_logic_audit.py OTU_LOF                # 单份 (前缀)
  python3 tools/sop_logic_audit.py --all --lib OTN        # 整库
  python3 tools/sop_logic_audit.py --all --lib OTN --effort high
产物: docs/SOP语义审计-<date>/<库>_findings.json + _raw.json + 报告.md
"""

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kb_registry
from sop_expr_gen import _chat

# 审查类型枚举 (prompt 与后处理共用; LLM 输出枚举外归 other)
KINDS = {
    "option_ambiguous": "选项歧义 (孤词/孤立是否/条件不明确)",
    "compound_cond": "复合条件 (一个选项承载多个条件未拆分)",
    "no_recheck": "回检缺失 (处置动作后无告警回检)",
    "order": "步骤顺序不当",
    "link_break": "衔接疑点 (步骤间缺前提/跳跃)",
    "redundant": "冗余重复 (相邻步骤或行重复)",
    "row_order": "子流程行序问题",
    "semantics": "语义矛盾 (操作与判断/去向矛盾)",
    "other": "其他",
}

_DESIGN_NOTE = """已知设计约定 (报这些算误报, 请勿列入):
- 单分支判断步 (只有「仍存在→下一节点」一路) 是忠实手册原文的设计, 不是缺出口;
- 选项标签里的「[结构推进]」「本项完成 → 第 N 项」「仍存在 → 第 N 项」是引擎为防
  死路/行推进自动补充的机制选项, 不是数据缺陷;
- 环回诊断行的「消失→按原文继续」、组标题直通、3.2 首问是引擎机制;
- 步骤可达性/悬空引用/动作丢失/分支句式已有确定性门禁全覆盖, 不归你审;
- 表格 (tables) 内容忠实原文, 勿报排版问题。"""

PROMPT_TMPL = """你是资深光传输网络 (OTN/POTN) 运维流程审查员。下面是一份告警处理 SOP
的步骤图 (引擎可执行形态, 含步骤/子流程/选项与去向)。请审查它的**语义与逻辑质量**,
只输出问题清单, 不改写内容。

审查维度 (kind 只能取以下枚举):
{kind_lines}

{design_note}

要求:
1. 每条 finding 必须给 where = 精确定位: 步骤 id (如 4-A) / 子流程行 id (如 4-B-1#2) /
   entry (入口分叉) / escalate (升级节);
2. severity: HIGH=疑似逻辑错误或严重歧义(会误导执行), MED=明显可优化, LOW=建议级;
3. desc 引用原文短语说明问题; suggest 给出改法方向 (不要求逐字);
4. 宁缺毋滥: 拿不准的不报; 没有问题的 SOP 输出空数组;
5. 只输出 JSON: {{"findings": [{{"where": "...", "kind": "...", "severity": "...",
   "desc": "...", "suggest": "..."}}]}}, 不要输出任何其他文字。

待审查步骤图:

{graph}"""


def _bstr(x):
    return str(x or "").replace("\n", " ⏎ ").strip()


def serialize_sop(g):
    """步骤图 JSON → 紧凑审查文本 (带定位 id, 分支展开为「条件→去向」)。"""
    meta = g.get("meta") or {}
    out = [f"SOP: {meta.get('sop_id')}  告警: {','.join(meta.get('alarms') or [])}"
           f"  标题: {meta.get('title')}"]
    entry = g.get("entry") or {}
    if entry.get("routing"):
        out.append("\n[入口 3.2 分叉]")
        for row in entry["routing"][1:]:
            cells = [str(c) for c in row]
            out.append("  - " + " | ".join(c.replace("\n", " ")[:110] for c in cells))
    if entry.get("confirm"):
        out.append("[入口确认] " + _bstr(entry["confirm"])[:300])
    steps = {s.get("id"): s for s in (g.get("steps") or [])}
    out.append("\n[步骤]")
    for sid, st in steps.items():
        pos = "/".join(st.get("position") or [])
        flag = ("·高危" if st.get("risk") else "") + ("·升级兜底" if st.get("escalate") else "")
        out.append(f"[{sid}] {st.get('title', '')} ({pos}{flag})")
        for a in (st.get("actions") or [])[:14]:
            out.append("  操作: " + _bstr(a)[:200])
        for c in (st.get("criteria") or [])[:6]:
            out.append("  判断: " + _bstr(c)[:160])
        for b in (st.get("branches") or []):
            to = ",".join(b.get("to") or [])
            if not to and b.get("to_sop"):
                to = "→SOP:" + ",".join(b.get("to_sop") or [])
            if b.get("action"):
                # 动作回检型选项: 执行动作→回检, 仍存在按 fallback/引擎续走
                to = "[动作回检] " + _bstr(b.get("action"))[:130] + \
                     (f" ; 仍存在=>{to}" if to else "")
            out.append(f"  选项: {_bstr(b.get('if'))[:110]} => {to}")
    out.append("\n[子流程]")
    for sid, sub in (g.get("subflows") or {}).items():
        out.append(f"[{sid}] {sub.get('title', '')} ({len(sub.get('rows') or [])} 行)"
                   f"  溯源: {_bstr(sub.get('source'))[:100]}")
        for i, r in enumerate(sub.get("rows") or []):
            no = r.get("no") or i + 1
            pos = "/".join(r.get("position") or [])
            out.append(f"  #{no} ({pos}) {_bstr(r.get('action'))[:180]}"
                       f" | 行分支: {_bstr(r.get('branch'))[:80]}")
    esc = g.get("escalate") or {}
    if esc.get("condition"):
        out.append("\n[升级] " + _bstr(esc.get("condition"))[:220])
    return "\n".join(out)


def build_prompt(g):
    kind_lines = "\n".join(f"- {k}: {v}" for k, v in KINDS.items())
    return PROMPT_TMPL.format(kind_lines=kind_lines, design_note=_DESIGN_NOTE,
                              graph=serialize_sop(g))


# ---------------- 确定性后处理 ----------------

_ID_RE = re.compile(r"(\d+(?:-\d+)*-[A-Z0-9]+(?:-\d+)*)#?(\d+)?")
_ROW_CN_RE = re.compile(r"(\d+(?:-\d+)*-[A-Z0-9]+(?:-\d+)*).*?(?:第\s*(\d+)\s*[行项])")
_CN_ALIAS = (({"入口", "分叉", "3.2", "首问"}, "entry"),
             ({"升级", "售后", "兜底"}, "escalate"))
_SEV = {"HIGH": "HIGH", "MED": "MED", "MEDIUM": "MED", "LOW": "LOW",
        "高": "HIGH", "中": "MED", "低": "LOW"}


def _known_ids(g):
    ids = {"entry", "escalate"}
    for s in g.get("steps") or []:
        ids.add(s.get("id"))
    for sid, sub in (g.get("subflows") or {}).items():
        ids.add(sid)
        for i, r in enumerate(sub.get("rows") or []):
            ids.add(f"{sid}#{r.get('no') or i + 1}")
    return ids


def _norm_where(where, g):
    """LLM 定位串 → 已知步骤/行 id; 解析不到返回 None (定位幻觉)。"""
    w = str(where or "").strip()
    if not w:
        return None
    known = _known_ids(g)
    if w in known:
        return w
    low = w.lower()
    for k in known:
        if low == k.lower():
            return k
    for words, target in _CN_ALIAS:      # 中文别名: 入口/分叉/3.2, 升级/售后
        if any(word in w for word in words) and target in known:
            return target
    mc = _ROW_CN_RE.search(w)          # 「子流程 4-A-1 第 2 行」中文行引用优先
    if mc:
        cand = mc.group(1) + f"#{mc.group(2)}"
        if cand in known:
            return cand
    m = _ID_RE.search(w)
    if m:
        cand = m.group(1) + (f"#{m.group(2)}" if m.group(2) else "")
        if cand in known:
            return cand
    if m and m.group(1) in known:
        return m.group(1)
    for k in known:
        if len(k) > 2 and k in w:
            return k
    return None


def _is_structural_push(g, vid):
    """where 指向的步骤分支全为引擎机制 (结构推进/行推进) → 断链/回检类不报。"""
    if "#" in vid or vid in ("entry", "escalate"):
        return False
    st = next((s for s in g.get("steps") or [] if s.get("id") == vid), None)
    if not st:
        return False
    br = st.get("branches") or []
    return bool(br) and all("[结构推进]" in str(b.get("if") or "") for b in br)


def postprocess(sop_id, findings, g):
    """原始 findings → 归一 + 过滤。返回 (保留列表, 丢弃列表带原因)。"""
    kept, dropped = [], []
    for f in findings if isinstance(findings, list) else []:
        if not isinstance(f, dict):
            continue
        vid = _norm_where(f.get("where"), g)
        if vid is None:
            dropped.append({**f, "_sop": sop_id, "_drop": "定位无法解析(幻觉)"})
            continue
        kind = str(f.get("kind") or "").strip().lower()
        if kind not in KINDS:
            kind = "other"
        sev = _SEV.get(str(f.get("severity") or "").strip().upper())
        if not sev:
            sev = "LOW"
        if kind in ("link_break", "no_recheck") and _is_structural_push(g, vid):
            dropped.append({**f, "_sop": sop_id, "_drop": "结构推进设计使然"})
            continue
        desc = str(f.get("desc") or "").strip()
        if not desc:
            dropped.append({**f, "_sop": sop_id, "_drop": "无描述"})
            continue
        kept.append({"sop": sop_id, "where": vid, "kind": kind, "severity": sev,
                     "desc": desc[:400],
                     "suggest": str(f.get("suggest") or "").strip()[:300]})
    return kept, dropped


def parse_findings(text):
    if not text:
        return None
    s = re.sub(r"```(?:json)?|```", "", str(text)).strip()
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        return None
    try:
        out = json.loads(s[i:j + 1])
    except Exception:
        return None
    return out.get("findings") if isinstance(out, dict) else None


# ---------------- 主流程 ----------------

def audit_one(tag, sop_id, path, timeout, effort, concurrency_unused=None):
    g = json.loads(path.read_text(encoding="utf-8"))
    resp = _chat(build_prompt(g), timeout, max_tokens=8000, effort=effort)
    raw = parse_findings(resp)
    if raw is None:
        return sop_id, None, [], [{"_sop": sop_id, "_drop": "LLM 返回不可解析",
                                   "raw": str(resp)[:200]}]
    kept, dropped = postprocess(sop_id, raw, g)
    return sop_id, len(raw), kept, dropped


def write_report(out_dir, lib_tag, kept, dropped, raw_counts, files_n, secs):
    """人工裁决用汇总报告 md: 分布 + HIGH 全列 + 按 SOP 分组索引。"""
    by_kind, by_sev = {}, {}
    for k in kept:
        by_kind[k["kind"]] = by_kind.get(k["kind"], 0) + 1
        by_sev[k["severity"]] = by_sev.get(k["severity"], 0) + 1
    sop_cnt = {}
    for k in kept:
        sop_cnt[k["sop"]] = sop_cnt.get(k["sop"], 0) + 1
    lines = [f"# {lib_tag} 库 SOP 语义审计报告",
             f"- 生成: {time.strftime('%Y-%m-%d %H:%M')} | 工具: sop_logic_audit.py",
             f"- 规模: {files_n} 份 SOP | LLM 原始 {sum(v or 0 for v in raw_counts.values())} 条"
             f" | 保留 {len(kept)} | 丢弃 {len(dropped)} | 耗时 {secs:.0f}s",
             f"- 严重级: HIGH {by_sev.get('HIGH', 0)} / MED {by_sev.get('MED', 0)} / LOW {by_sev.get('LOW', 0)}",
             "", "## 审查类型分布", ""]
    for kind, n in sorted(by_kind.items(), key=lambda x: -x[1]):
        lines.append(f"- {kind} ({KINDS.get(kind, kind)}): {n}")
    lines += ["", "## HIGH findings (全列, 优先裁决)", ""]
    for k in [x for x in kept if x["severity"] == "HIGH"]:
        lines.append(f"### {k['sop']} · {k['where']} · {k['kind']}")
        lines.append(f"- 问题: {k['desc']}")
        lines.append(f"- 建议: {k['suggest'] or '—'}")
        lines.append("")
    lines += ["## MED findings (按 SOP 分组)", ""]
    for sop in sorted(sop_cnt):
        items = [k for k in kept if k["sop"] == sop and k["severity"] == "MED"]
        if not items:
            continue
        lines.append(f"### {sop}")
        for k in items:
            lines.append(f"- `{k['where']}` {k['kind']}: {k['desc'][:150]}")
        lines.append("")
    lines += ["## 裁决口径", "",
             "- LLM 只报不改; 每条 finding 需人工对照 SOP 原文/流程图裁决;",
             "- 确认的问题走: 改 SOP 源数据 → sop_graph_build --all → 双门槛归零;",
             "- 原文忠实的设计 (如入口分流顺序) 即使「不顺」也应标注「原文如此」后关闭;",
             "- 已知设计约定见工具 prompt (_DESIGN_NOTE); 定位/结构推进类已在后处理丢弃。"]
    (out_dir / f"报告-{lib_tag}.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="SOP 语义/逻辑 LLM 审计 (只报不改)")
    ap.add_argument("codes", nargs="*", help="SOP 前缀 (如 OTU_LOF); 省略须配 --all")
    ap.add_argument("--lib", default="OTN", help="库 (OTN/FW/CT/R800, 默认 OTN)")
    ap.add_argument("--all", action="store_true", help="整库")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=5)
    ap.add_argument("--effort", default="high", choices=["low", "high", "max"],
                    help="思考档 (审计判断任务, 默认 high)")
    ap.add_argument("--timeout", type=float, default=120)
    args = ap.parse_args()
    if not args.codes and not args.all:
        ap.error("请给出 SOP 前缀, 或用 --all 整库")
    lib = kb_registry.lib_by_tag(args.lib)
    if not lib:
        ap.error(f"未知库 {args.lib}")
    files = sorted(kb_registry.graph_dir_path(lib).glob("SOP-*.json"))
    if args.codes:
        files = [p for p in files
                 if any(p.stem.upper().startswith(f"SOP-{c.upper()}") for c in args.codes)]
    if args.limit:
        files = files[:args.limit]
    out_dir = Path(__file__).resolve().parent.parent / "docs" / \
        f"SOP语义审计-{time.strftime('%Y%m%d')}"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"{args.lib} {len(files)} 份; effort={args.effort}, 并发 {args.concurrency}")
    raw_all, kept_all, drop_all = {}, [], []
    t0 = time.time()

    def _run(p):
        try:
            return audit_one(args.lib, p.stem, p, args.timeout, args.effort)
        except Exception as e:
            return p.stem, None, [], [{"_sop": p.stem, "_drop": f"异常: {e}"}]

    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as ex:
        for sop_id, n_raw, kept, dropped in ex.map(_run, files):
            raw_all[sop_id] = n_raw
            kept_all.extend(kept)
            drop_all.extend(dropped)
            if kept:
                hi = sum(1 for k in kept if k["severity"] == "HIGH")
                print(f"  {sop_id[:44]}: {len(kept)} 条 (HIGH {hi})", flush=True)
    (out_dir / f"{args.lib.lower()}_raw.json").write_text(
        json.dumps({"raw_counts": raw_all, "dropped": drop_all},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / f"{args.lib.lower()}_findings.json").write_text(
        json.dumps(kept_all, ensure_ascii=False, indent=1), encoding="utf-8")
    write_report(out_dir, args.lib, kept_all, drop_all, raw_all, len(files),
                 time.time() - t0)
    # 汇总
    by_kind, by_sev = {}, {}
    for k in kept_all:
        by_kind[k["kind"]] = by_kind.get(k["kind"], 0) + 1
        by_sev[k["severity"]] = by_sev.get(k["severity"], 0) + 1
    print(f"\n合计: {len(files)} 份 | LLM 原始 {sum(v or 0 for v in raw_all.values())} 条"
          f" | 保留 {len(kept_all)} (HIGH {by_sev.get('HIGH', 0)} / MED {by_sev.get('MED', 0)}"
          f" / LOW {by_sev.get('LOW', 0)}) | 丢弃 {len(drop_all)} | 耗时 {time.time()-t0:.0f}s")
    print("按类型:", json.dumps(by_kind, ensure_ascii=False))
    print(f"底账: {out_dir}")


if __name__ == "__main__":
    main()
