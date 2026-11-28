#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_llm_diff.py — R800 SOP 差分对照工具 (LLM 差分测试, 2026-08-29)。

把「py 生成链 SOP」与「LLM 独立编写 SOP」两侧各过一遍 sop_parser, 再与
知识库笔记原文三方对照, 产出逐告警分歧 JSON:

1. 步骤对齐: 笔记 ## 处理步骤 的编号步骤 (段名+步骤号) 为基准键, 两侧 SOP 步骤
   按归一化文本相似度贪心一对一匹配 (实现无关, 不依赖字母 id 或溯源标签格式)。
2. 原文覆盖率 (确定性忠实性检查): 笔记每个手册步骤的句子, 归一化后在两侧 SOP
   全文中做子串/高频碎片检查 —— py 缺而 LLM 有 = py 丢句强信号 (截断/吞动作族)。
3. 边集对比: 对齐步骤的出边目标归一 (段内下一手册步=SEQ / 跳步=KEY:n / 终态
   END_* / ACTION / SOP:跨告警), 结构推进脚手架边 (AGENTS 9c) 跳过。
4. 高危对比: 对齐步骤的 risk 标记双向差异 (词表漏标/误标候选, 由分诊按操作语义裁定)。

用法:
  python3 tools/sop_llm_diff.py --py-dir <py SOP目录> --llm-dir <LLM SOP目录> \
      --note-dir <笔记目录> --out <报告目录>
  python3 tools/sop_llm_diff.py --self-test   # py vs py, 应零分歧 (工具自检)
  python3 tools/sop_llm_diff.py --fidelity-only --py-dir <SOP目录> --note-dir <笔记目录> \
      --out <报告目录>     # 单边忠实性认证 (零 LLM): 笔记##处理步骤句 ⊆ SOP全文
"""

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "tools"))
from sop_parser import parse_sop  # noqa: E402

_CJK_ALNUM = re.compile(r"[^\u4e00-\u9fffA-Za-z0-9]")
_FIG_RE = re.compile(r"^图\s*\d+\s*[-–—]\s*\d+$")
_SEG_RE = re.compile(r"^【(处理步骤[^】]*)】\s*$")
# 「步骤N」引用归一: py 多分段跨段连续重编号 (步骤8→步骤14) 是设计行为 (AGENTS 9c),
# 跳错号缺陷由边集对比覆盖, 文本层归一到占位符防误报
_STEPNUM_RE = re.compile(r"步骤\s*\d+")


def norm(text):
    """归一化: 只留 CJK/字母/数字 (去空白/标点/全半角差异/箭头变体); 步骤号引用占位化。"""
    return _CJK_ALNUM.sub("", _STEPNUM_RE.sub("步骤N", text or ""))


def shingle_cover(needle, hay):
    """子串失败后的碎片覆盖检查: needle 的 6-gram 至少 0.6 出现在 hay。"""
    if len(needle) < 12:
        return False
    grams = [needle[i:i + 6] for i in range(0, len(needle) - 5)]
    hit = sum(1 for g in grams if g in hay)
    return hit / len(grams) >= 0.6 if grams else False


# ---------- 笔记解析: ## 处理步骤 → [(seg_idx, seg_name, step_no, content)] ----------

def parse_note_steps(note_path):
    lines = Path(note_path).read_text(encoding="utf-8").split("\n")
    sec, in_sec = [], False
    for ln in lines:
        if re.match(r"^##\s+处理步骤\s*$", ln.strip()):
            in_sec = True
            continue
        if in_sec and ln.startswith("## "):
            break
        if in_sec:
            sec.append(ln)
    steps, segs = [], []          # segs: [(seg_idx, seg_name)]
    seg_idx, seg_name = 0, None   # 无分段标记时整体一段
    cur_no, buf = None, []

    def flush():
        if cur_no is not None:
            txt = "\n".join(buf).strip()
            if txt:
                steps.append((seg_idx, seg_name, cur_no, txt))

    pre = []                      # 段前引导句 (无编号散行)
    last_was_fig = False
    for ln in sec:
        s = ln.strip()
        m = _SEG_RE.match(s)
        if m:
            flush()
            cur_no, buf = None, []
            seg_idx += 1
            seg_name = m.group(1)
            segs.append((seg_idx, seg_name))
            last_was_fig = False
            continue
        s = re.sub(r"^[34](?=\s+[^\s\d.、)])", "", s)   # PDF 子弹残片 (同 r800_preprocess)
        s = re.sub(r"^[u¡](?=\s*\S)", "", s)
        if _FIG_RE.match(s):
            last_was_fig = True
            continue
        if s.startswith(">") or re.fullmatch(r"-{3,}", s):
            continue                      # 尾注/分隔线不入步骤缓冲
        # 图号行的紧随短题注 (无句读 ≤24 字): py r800_preprocess 成对剥离, 此处同口径
        if last_was_fig and len(s) <= 24 and not re.search(r"[。；;！？]", s):
            last_was_fig = False
            continue
        last_was_fig = False
        if not s:
            continue
        m = re.match(r"^(\d+)[.、)]\s*(.*)$", s)
        if m:
            no = int(m.group(1))
            if cur_no is None or no == cur_no + 1:       # 守卫: 嵌套子枚举并入当前步
                flush()
                cur_no, buf = no, [m.group(2)]
                continue
            buf.append(s)
            continue
        if cur_no is not None:
            buf.append(s)                                # 是/否子弹、提示、1)2)3) 全并入
        elif seg_name or not segs:
            pre.append(s)                                # 分段引导句
    flush()
    return steps, segs, "\n".join(pre)


def note_step_key(seg_idx, no):
    return f"{seg_idx}-{no}"


# ---------- 句子切分 (覆盖率检查用) ----------

def split_sentences(step_text):
    out = []
    for ln in step_text.split("\n"):
        ln = re.sub(r"^[-·•]\s*", "", ln.strip())
        if not ln or _FIG_RE.match(ln):
            continue
        for sent in re.split(r"[。；;]", ln):
            n = norm(sent)
            if len(n) >= 8:
                out.append(sent.strip())
    return out


# ---------- SOP 步骤 ↔ 笔记步骤 匹配 ----------

def sop_step_text(st):
    parts = [st.get("title", "")]
    parts += st.get("actions") or []
    parts += st.get("criteria") or []
    for b in st.get("branches") or []:
        parts += [b.get("if") or "", b.get("action") or ""]
    return norm(" ".join(parts))


def cover_score(needle, hay):
    """needle 的 6-gram 在 hay 中的覆盖率 (0~1)。py 忠实转换下笔记步骤文本
    几乎被对应 SOP 步骤全文包含, 覆盖率对长短文本不对称免疫 (ratio 阈值会误拒短步骤)。"""
    if not needle:
        return 0.0
    grams = [needle[i:i + 6] for i in range(0, max(1, len(needle) - 5))]
    if not grams:
        grams = [needle]
    return sum(1 for g in grams if g in hay) / len(grams)


def match_steps(note_steps, sop_steps, skip_idx=()):
    """贪心一对一: 主分=笔记步骤 6-gram 对 SOP 步骤全文覆盖率 (≥0.55),
    副分=SequenceMatcher ratio 决胜负。skip_idx = 段末售后步 (归第 7 节, 不参与)。"""
    cands = []
    for i, (seg, name, no, text) in enumerate(note_steps):
        if i in skip_idx:
            continue
        nt = norm(text)
        for st in sop_steps:
            if not (st["id"].startswith("4")):
                continue
            stt = sop_step_text(st)
            cov = cover_score(nt, stt)
            if cov >= 0.55:
                cands.append((cov, difflib.SequenceMatcher(None, nt, stt).ratio(),
                              i, st["id"]))
    cands.sort(reverse=True)
    used_steps, assign = set(), {}
    for cov, r, i, sid in cands:
        if i in assign or sid in used_steps:
            continue
        assign[i] = (sid, cov)
        used_steps.add(sid)
    return assign


# ---------- 出边归一 ----------

TERMINAL = {"END_OK", "END_NOP", "END_ESCALATE", "VERIFY", "SECTION5", "NEXT"}


def norm_edges(sop_steps, assign, note_steps, order):
    """对齐步骤的出边 → {note_key: sorted([归一目标...])}。SEQ=段内顺序推进。"""
    sid2key = {sid: note_step_key(*note_steps[i][0:1], note_steps[i][2]) for i, (sid, _) in assign.items()}
    key_next = {}
    for a in range(len(order) - 1):
        key_next[order[a]] = order[a + 1]
    by_sid = {st["id"]: st for st in sop_steps}
    out = {}
    for i, (sid, _) in assign.items():
        st = by_sid[sid]
        key = sid2key[sid]
        edges = []
        for b in st.get("branches") or []:
            if "结构推进" in (b.get("if") or ""):
                continue                       # py 引擎脚手架 (AGENTS 9c), 非内容
            tos = b.get("to") or []
            if not tos and (b.get("action") or b.get("to_sop")):
                if b.get("to_sop"):
                    for c in b["to_sop"]:
                        edges.append(f"SOP:{c}")
                else:
                    edges.append("ACTION")
                fb = b.get("fallback") or []
                for t in fb:
                    edges.append("fb:" + _norm_one(t, sid2key, key, key_next, by_sid))
                continue
            for t in tos:
                edges.append(_norm_one(t, sid2key, key, key_next, by_sid))
        out[key] = sorted(set(edges))
    return out


def _norm_one(t, sid2key, cur_key, key_next, by_sid):
    if t == "NEXT":                        # 顺序推进终端 = 段内下一手册步
        return "SEQ"
    if t in TERMINAL:
        return t
    if t in sid2key:                          # 目标步骤 → 其笔记键
        tk = sid2key[t]
        return "SEQ" if key_next.get(cur_key) == tk else f"KEY:{tk}"
    return f"?{t}"


# ---------- 主流程 ----------

def diff_one(code, py_md, llm_md, note_path):
    note_steps, segs, pre = parse_note_steps(note_path)
    # 段末「联系售后/升级」步: 契约归第 7 节不建步骤 (两侧同规则), 不参与匹配/边对比
    skip_idx = set()
    for i, (seg, name, no, text) in enumerate(note_steps):
        nxt = note_steps[i + 1] if i + 1 < len(note_steps) else None
        seg_end = nxt is None or nxt[0] != seg
        if seg_end and re.search(r"售后|维护工程师|技术支持", text):
            skip_idx.add(i)
    g_py = parse_sop(py_md)
    g_llm = parse_sop(llm_md)
    order = [note_step_key(s, n) for s, _, n, _ in note_steps]

    a_py = match_steps(note_steps, g_py["steps"], skip_idx)
    a_llm = match_steps(note_steps, g_llm["steps"], skip_idx)

    # 覆盖率: 笔记句 → 在哪侧出现
    py_all = norm(Path(py_md).read_text(encoding="utf-8"))
    llm_all = norm(Path(llm_md).read_text(encoding="utf-8"))
    py_missing, llm_missing, both_missing = [], [], []
    for seg, name, no, text in note_steps:
        for sent in split_sentences(text):
            n = norm(sent)
            in_py = n in py_all or shingle_cover(n, py_all)
            in_llm = n in llm_all or shingle_cover(n, llm_all)
            rec = {"key": note_step_key(seg, no), "seg": name, "no": no, "sent": sent[:70]}
            if in_py and not in_llm:
                llm_missing.append(rec)
            elif in_llm and not in_py:
                py_missing.append(rec)
            elif not in_py and not in_llm:
                both_missing.append(rec)

    # 高危对比 (对齐步骤)
    py_risk = {note_step_key(*ns[0:1], ns[2]): sid for i, (sid, _) in a_py.items()
               for ns in [note_steps[i]] if next(s for s in g_py["steps"] if s["id"] == sid)["risk"]}
    llm_risk = {}
    for i, (sid, _) in a_llm.items():
        st = next(s for s in g_llm["steps"] if s["id"] == sid)
        if st["risk"]:
            seg, _, no, _ = note_steps[i]
            llm_risk[note_step_key(seg, no)] = sid
    ph_ll = [{"key": k, "py_step": py_risk[k],
              "text": _step_snippet(g_py, py_risk[k])} for k in sorted(set(py_risk) - set(llm_risk))]
    pl_lh = [{"key": k, "llm_step": llm_risk[k],
              "text": _step_snippet(g_llm, llm_risk[k])} for k in sorted(set(llm_risk) - set(py_risk))]

    # 边集对比
    e_py = norm_edges(g_py["steps"], a_py, note_steps, order)
    e_llm = norm_edges(g_llm["steps"], a_llm, note_steps, order)
    edge_diff = {}
    for k in order:
        p, l = e_py.get(k), e_llm.get(k)
        if p is None and l is None:
            continue
        if p != l:
            edge_diff[k] = {"py": p, "llm": l}

    # 未对齐步骤 (结构性步骤/合并/拆分线索)
    un_py = [st["id"] for st in g_py["steps"] if st["id"].startswith("4")
             and st["id"] not in {s for s, _ in a_py.values()}]
    un_llm = [st["id"] for st in g_llm["steps"] if st["id"].startswith("4")
              and st["id"] not in {s for s, _ in a_llm.values()}]
    unmatched = {k: {"py": None, "llm": None} for k in order}
    for i, k in enumerate(order):
        if i in skip_idx:
            continue
        if i not in a_py:
            unmatched[k]["py"] = "缺"
        if i not in a_llm:
            unmatched[k]["llm"] = "缺"
    unmatched = {k: v for k, v in unmatched.items() if v["py"] or v["llm"]}

    return {
        "code": code,
        "note_steps": len(note_steps), "segments": len(segs),
        "py_stats": g_py["stats"], "llm_stats": g_llm["stats"],
        "coverage": {"py_matched": len(a_py), "llm_matched": len(a_llm)},
        "unmatched_note_steps": unmatched,
        "structural_steps": {"py_only": un_py, "llm_only": un_llm},
        "fidelity": {"py_missing": py_missing, "llm_missing": llm_missing,
                     "both_missing": both_missing},
        "risk": {"py_high_llm_low": ph_ll, "py_low_llm_high": pl_lh},
        "edges": edge_diff,
        "entry": {"py_opts": len(g_py["entry"].get("routing_opts") or []),
                  "llm_opts": len(g_llm["entry"].get("routing_opts") or [])},
        "nop": {"py": any("END_NOP" in (b.get("to") or []) for s in g_py["steps"]
                          for b in s.get("branches") or []),
                "llm": any("END_NOP" in (b.get("to") or []) for s in g_llm["steps"]
                           for b in s.get("branches") or [])},
    }


def _step_snippet(g, sid):
    st = next((s for s in g["steps"] if s["id"] == sid), None)
    if not st:
        return ""
    t = " ".join(st.get("actions") or [])[:80]
    return f"{sid} {st.get('title', '')[:24]} | {t}"


# ---------- 单边忠实性认证 (--fidelity-only, 2026-08-29 FW/CT) ----------

def _sop_to_note_code(stem, note_stems):
    """SOP 文件名 → 笔记代码。剥 -R800/-CT/-FW 后缀 (撞码防护后缀, CT 混布);
    FW 文件名带 -<中文名> 尾巴 (SOP-AIS-告警指示信号 → AIS), 逐段剥至命中笔记名。"""
    code = stem
    for suf in ("-R800", "-CT", "-FW"):
        if code.endswith(suf):
            code = code[:-len(suf)]
            break
    if code in note_stems:
        return code
    parts = code.split("-")
    for k in range(len(parts) - 1, 0, -1):
        cand = "-".join(parts[:k])
        if cand in note_stems:
            return cand
    return None


# ---------- OTN 手写库配对 (2026-08-29 OTN LLM 差分审计) ----------
# OTN SOP 文件名带中文后缀且族名与笔记名不一致, 文件名配对不可靠 —— 改由
# frontmatter「告警代码」首码解析: 「 / 」分族取第一段剥（…）注, 依次尝试
# 直接命中 / 「/」→「_」 / ASCII 括注为前缀 / 别名表。现象入口聚合页 (无码或
# 「等/大类」) 与无笔记告警返回 None, 不入差分 (与 pairing.py 同口径)。
_OTN_ALIAS = {"MS_LIMIT": "MS_SES_LIMIT_MS_ES_LIMIT_MS_BBE_LIMIT_MS_UAS_LIMIT",
              "OSC_BER": "OSC_SD"}


def _otn_sop_note_code(sop_path, note_stems):
    head = Path(sop_path).read_text(encoding="utf-8")[:900]
    m = re.search(r"^告警代码:\s*(.+)$", head, re.M)
    if not m:
        return None
    fm = m.group(1).strip()
    if "大类" in fm or fm.endswith("等"):
        return None
    c = fm.split(" / ")[0]
    c = re.sub(r"[（(].*$", "", c).strip()
    c = re.sub(r"\s*等$", "", c).strip()
    for cand in (c, c.replace("/", "_")):
        if cand in note_stems:
            return cand
    p = re.search(r"[（(]([A-Za-z0-9_/]+)[）)]", fm)
    if p and f"{p.group(1)}_{c}" in note_stems:
        return f"{p.group(1)}_{c}"
    if _OTN_ALIAS.get(c) in note_stems:
        return _OTN_ALIAS[c]
    return None


def fidelity_one(sop_path, note_path):
    """笔记 ## 处理步骤 每个手册步骤的句子 ⊆ SOP 全文 (子串或 6-gram 覆盖≥0.6)。
    段末售后步保留在检查内 (归第 7.1 节, 文字应原样在场)。返回 (总句数, 缺失句列表)。
    FW 笔记处理步骤内混入的页眉残片行 (fw_sop_gen preprocess 整行剥离的 B 类噪音,
    SOP 侧有意不在场) 不算缺失 —— 与 fw 生成器同口径剔除。"""
    note_steps, _segs, _pre = parse_note_steps(note_path)
    sop_all = norm(Path(sop_path).read_text(encoding="utf-8"))
    missing, total = [], 0
    for seg, name, no, text in note_steps:
        for sent in split_sentences(text):
            if _NOTE_HEADER_NOISE_RE.search(sent):
                continue
            n = norm(sent)
            total += 1
            if not (n in sop_all or shingle_cover(n, sop_all)):
                missing.append({"key": note_step_key(seg, no), "seg": name,
                                "no": no, "sent": sent[:70]})
    return total, missing


_NOTE_HEADER_NOISE_RE = re.compile(
    r"FonsWeaver\s*780\s*[CD/E\s]*自动交换光网络节点设备告警与性能参考"
    r"|CiTRANS\s*600[^。；]{0,10}告警与性能参考"
    r"|R800\s*/\s*R8000[^。；]{0,10}告警与性能参考"
    r"|OTNPOTN\s*系列产品[^。；]{0,6}告警与性能参考")


def run_fidelity_only(py_dir, note_dir, out_dir, lib="r800"):
    """逐份 SOP 单边覆盖率检查, 报告落 out_dir。返回汇总 dict。"""
    notes = {p.stem: p for p in sorted(Path(note_dir).glob("*.md"))}
    rows, no_note, errs = [], [], []
    sent_total = miss_total = 0
    for f in sorted(Path(py_dir).glob("SOP-*.md")):
        if lib == "otn":
            code = _otn_sop_note_code(f, set(notes))
        else:
            code = _sop_to_note_code(f.stem[4:], set(notes))
        if code is None:
            no_note.append(f.stem)
            continue
        try:
            total, missing = fidelity_one(f, notes[code])
        except Exception as e:  # noqa: BLE001
            errs.append({"sop": f.name, "error": f"{type(e).__name__}: {e}"})
            continue
        sent_total += total
        miss_total += len(missing)
        if missing:
            rows.append({"sop": f.name, "code": code, "note_sentences": total,
                         "missing": missing})
    summary = {"lib_sop_dir": str(py_dir), "sops": len(list(Path(py_dir).glob('SOP-*.md'))),
               "paired": len(list(Path(py_dir).glob('SOP-*.md'))) - len(no_note) - len(errs),
               "no_note_pair": no_note, "errors": errs,
               "note_sentences": sent_total, "missing_sentences": miss_total,
               "alarms_with_missing": len(rows)}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "fidelity_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "fidelity_missing.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--py-dir", default=str(_ROOT / "CiTRANSR800告警性能知识库/06-告警处理流程SOP"))
    ap.add_argument("--llm-dir", default=None, help="LLM SOP 目录 (默认差分工作区 llm_sop)")
    ap.add_argument("--note-dir", default=str(_ROOT / "CiTRANSR800告警性能知识库/02-告警处理"))
    ap.add_argument("--out", default=None, help="报告目录 (默认差分工作区 diff)")
    ap.add_argument("--self-test", action="store_true", help="py vs py 自检, 应零分歧")
    ap.add_argument("--fidelity-only", action="store_true",
                    help="单边忠实性认证 (零 LLM): 笔记处理步骤句 ⊆ SOP 全文")
    ap.add_argument("--lib", choices=["r800", "otn"], default="r800",
                    help="库配对模式: otn=OTN 手写库 frontmatter 首码配对 (默认 r800 文件名配对)")
    args = ap.parse_args()
    work = _ROOT / "docs/R800-LLM差分测试-20260829"
    if args.fidelity_only:
        run_fidelity_only(Path(args.py_dir), Path(args.note_dir),
                          Path(args.out) if args.out else work / "fidelity", args.lib)
        return
    llm_dir = Path(args.llm_dir) if args.llm_dir else work / "llm_sop"
    out_dir = Path(args.out) if args.out else work / "diff"
    if args.self_test:
        llm_dir = Path(args.py_dir)
        out_dir = work / "diff_selftest"
    out_dir.mkdir(parents=True, exist_ok=True)

    py_files = {}
    note_stems = {p.stem for p in sorted(Path(args.note_dir).glob("*.md"))}
    for f in sorted(Path(args.py_dir).glob("SOP-*.md")):
        if args.lib == "otn":
            code = _otn_sop_note_code(f, note_stems)
            if code is None:
                continue                     # 现象入口聚合页 / 无笔记告警
        else:
            code = f.stem[4:]
            if code.endswith("-R800"):
                code = code[:-5]
        if code:
            py_files[code] = f
    def _key(f):
        c = f.stem[4:]
        return c[:-5] if c.endswith("-R800") else c
    llm_files = {_key(f): f for f in sorted(llm_dir.glob("SOP-*.md"))}
    codes = sorted(set(py_files) & set(llm_files))

    summary = {"py_total": len(py_files), "llm_total": len(llm_files), "compared": len(codes),
               "py_missing_pairs": sorted(set(py_files) - set(llm_files)),
               "cat": {"py_missing_sent": 0, "llm_missing_sent": 0, "both_missing_sent": 0,
                       "risk_py_high_llm_low": 0, "risk_py_low_llm_high": 0,
                       "edge_diff_steps": 0, "unmatched_py": 0, "unmatched_llm": 0,
                       "alarms_with_edge_diff": 0, "alarms_with_py_sent_loss": 0,
                       "nop_mismatch": 0, "entry_mismatch": 0}}
    alarms = []
    for c in codes:
        try:
            r = diff_one(c, py_files[c], llm_files[c],
                         Path(args.note_dir) / f"{c}.md")
        except Exception as e:  # noqa: BLE001
            alarms.append({"code": c, "error": f"{type(e).__name__}: {e}"})
            continue
        (out_dir / f"{c}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
        f = r["fidelity"]
        cat = summary["cat"]
        cat["py_missing_sent"] += len(f["py_missing"])
        cat["llm_missing_sent"] += len(f["llm_missing"])
        cat["both_missing_sent"] += len(f["both_missing"])
        cat["risk_py_high_llm_low"] += len(r["risk"]["py_high_llm_low"])
        cat["risk_py_low_llm_high"] += len(r["risk"]["py_low_llm_high"])
        cat["edge_diff_steps"] += len(r["edges"])
        cat["unmatched_py"] += sum(1 for v in r["unmatched_note_steps"].values() if v["py"])
        cat["unmatched_llm"] += sum(1 for v in r["unmatched_note_steps"].values() if v["llm"])
        cat["alarms_with_edge_diff"] += 1 if r["edges"] else 0
        cat["alarms_with_py_sent_loss"] += 1 if f["py_missing"] else 0
        if r["nop"]["py"] != r["nop"]["llm"]:
            cat["nop_mismatch"] += 1
        if r["entry"]["py_opts"] != r["entry"]["llm_opts"]:
            cat["entry_mismatch"] += 1
        alarms.append({"code": c, "error": None,
                       "py_sent_loss": len(f["py_missing"]),
                       "llm_sent_loss": len(f["llm_missing"]),
                       "edge_diff": len(r["edges"]),
                       "risk_diff": len(r["risk"]["py_high_llm_low"]) + len(r["risk"]["py_low_llm_high"]),
                       "unmatched": len(r["unmatched_note_steps"])})
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    (out_dir / "alarms.json").write_text(json.dumps(alarms, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    bad = [a for a in alarms if a["error"]]
    if bad:
        print(f"解析异常 {len(bad)}: {[b['code'] for b in bad][:20]}")


if __name__ == "__main__":
    main()
