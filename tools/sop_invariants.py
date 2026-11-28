#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sop_invariants — 六轮彻查口径固化的不变量门禁 (2026-08-21)。

背景: 2026-08 IOP_LOW/IOP_HIGH 合并表串行 bug 引发六轮全库彻查, 累计修复
3 个合并表拆分 / LINK_LOS 路由静默丢弃 / LOC 正常分支跳层 / MS_RDI 附录
不可达 / GID_MISMATCH 首问丢失 (解析器编号根因) / FW 39 图多 SOP 联动落空。
本工具把这些口径固化为常驻门禁, 任一不变量被破坏即非零退出。

不变量 (静态, 破坏 = 新引入合并表/丢行/引用漂移):
  A1 合并块信号: 子流程中间行兜底/售后、低-高反义行同表分居、换盘/售后动作 ≥2
  A2 子流程内 5/6 级物理子表头 (合并表的物理结构特征)
  A3 子流程内行号 no 重复 (引擎行伪 id 冲突)
  A4 行分支跨子流程行级跳转
  A5 分支链 to 数组同时含 -L/-H (跨场景串链)
  A6 行分支「第 N 项」远跳 (距离 >2 或倒跳)
  A7 成对拆分基准 id 的无后缀残留引用 (同行含 -L/-H 者豁免)
  A8 3.2 路由行引用现存目标却未进 routing_opts (静默丢弃)
  A9 markdown 表行数 ≠ 图行数 / ### 级与附录子流程不进图 (解析丢行)
  A10 第 3 节含表小节无编号无关键词未落任何槽 (GID 型丢失)
  A11 阴性判断分支 (正常/否/…) to 空且无 fallback (action 型顺推跳内容)

行为级:
  B  过低/过高子流程隔离走查: 引擎逐行推进, 行序不越界 + 对侧独有措辞
     零交叉 + 到达终态 (按标题语义识别, 不依赖 -L/-H 命名)

联动:
  C  step_loc: FW 全图首步定位非空 + 过低/过高子流程落 pub_low/pub_high

已知豁免见 WHITELIST (六轮甄别的显式分支定位表, 附原因; 若重构对应 SOP
请同步删除豁免项)。

用法: python3 tools/sop_invariants.py [--ci] [--only A1,B ...]
"""
import argparse
import json
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "tools"))

OTN_DIR = _ROOT / "tools/sop_graph"
FW_DIR = _ROOT / "tools/sop_graph_fw"
CT_DIR = _ROOT / "tools/sop_graph_ct"   # 2026-08-27: 三库门禁 —— 此前 CT 318 图不在任何门禁内
R800_DIR = _ROOT / "tools/sop_graph_r800"   # 2026-08-28: 四库门禁
SOP_MD_DIR = _ROOT / "OTN告警性能知识库/06-告警处理流程SOP"

# ---------------------------------------------------------------- 信号词
LOW_RE = re.compile(r"过低|偏低|偏小|过小|不足|小于")
HIGH_RE = re.compile(r"过高|偏高|偏大|过大|超限|大于")
REPLACE_RE = re.compile(r"更换告警机盘|更换机盘|更换光模块|更换对端盘|更换本端盘")
AFTER_RE = re.compile(r"联系(?:烽火|厂家|设备厂商)?售后|售后维护|升级售后|报修")

# IOP 两侧独有措辞 (走查黑名单; 「是否过大」两义不可用 —— 衰减器衰耗过大属低功率成因)
HIGH_SIDE = ["过高门限", "增加适量衰减"]
LOW_SIDE = ["不足门限", "是否过低；是则调高"]

WHITELIST = {
    # 2026-08-21 六轮彻查甄别: 显式分支定位表, 行分支列完整给出去向, 非默认推进跨块
    ("SOP-MS_RDI-复用段远端缺陷指示告警处理.json", "4-A-1"): "环回定位链, 消失/未消失显式分支",
    ("SOP-MS_RDI-复用段远端缺陷指示告警处理.json", "4-C-1"): "环回定位链②③, 显式分支",
    ("SOP-FLEXO_LOF-FlexO帧丢失告警处理.json", "4-E-2"): "监控信道/放大盘表, 行分支自含条件",
    ("SOP-LOS-信号丢失告警处理.json", "4-E-2"): "监控信道/放大盘表, 行分支自含条件",
    ("SOP-ODU_LOF-ODU帧丢失告警处理.json", "4-E-A-2"): "监控信道/放大盘表, 行分支自含条件",
    ("SOP-ODU_LOM-ODU复帧丢失告警处理.json", "4-E-A-2"): "监控信道/放大盘表, 行分支自含条件",
    ("SOP-OPU_MSIM-OPU复用结构指示丢失.json", "4-F-2"): "监控信道/放大盘表, 行分支自含条件",
    ("SOP-OSC_BER-光监控信道误码告警处理.json", "4-E-2"): "监控信道/放大盘表, 行分支自含条件",
    ("SOP-OTU_LOF-OTU帧丢失告警处理.json", "4-E-2"): "监控信道/放大盘表, 行分支自含条件",
    ("SOP-OTU_LOM-OTU复帧丢失告警处理.json", "4-E-2"): "监控信道/放大盘表, 行分支自含条件",
    ("SOP-PM_LOM-OSU通道PM_TCMi复帧指示丢失告警处理.json", "4-F-2"): "监控信道/放大盘表, 行分支自含条件",
    ("SOP-RLOS-光信号丢失告警处理.json", "4-B-4-2"): "监控信道/放大盘表, 行分支自含条件",
    ("SOP-SW_FAIL-倒换失败告警.json", "4-2-A-2"): "监控信道/放大盘表, 行分支自含条件",
}


def _load_graphs():
    out = {}
    for d in (OTN_DIR, FW_DIR, CT_DIR, R800_DIR):
        for f in sorted(d.glob("SOP-*.json")):
            out[f.name] = (str(d), json.loads(f.read_text(encoding="utf-8")))
    return out


# ---------------------------------------------------------------- 静态不变量
def check_merged_blocks(graphs):
    """A1: 同一子流程表内出现独立场景块的合并信号 (合并表 bug 的直接形态)。"""
    v = []
    for fname, (_d, g) in sorted(graphs.items()):
        for sid, sf in (g.get("subflows") or {}).items():
            rows = sf.get("rows") or []
            if not rows:
                continue
            if (fname, sid) in WHITELIST:
                continue
            acts = [str(r.get("action", "")) for r in rows]
            brcs = [str(r.get("branch", "")) for r in rows]
            n = len(rows)
            for i in range(n - 1):
                if "兜底" in brcs[i] or AFTER_RE.search(acts[i]):
                    v.append(f"{fname} :: {sid} 第{i + 1}行兜底/售后但后续还有{n - i - 1}行 (A1 合并块)")
            li = [i for i, t in enumerate(acts) if LOW_RE.search(t)]
            hi = [i for i, t in enumerate(acts) if HIGH_RE.search(t)]
            if li and hi and (min(hi) > max(li) or min(li) > max(hi)):
                v.append(f"{fname} :: {sid} 低功率行{li}+高功率行{hi}同表分居 (A1 合并块)")
            if len(REPLACE_RE.findall("\n".join(acts))) >= 2:
                v.append(f"{fname} :: {sid} 换盘类动作 ≥2 次 (A1 合并块)")
            if len(AFTER_RE.findall("\n".join(acts))) >= 2:
                v.append(f"{fname} :: {sid} 联系售后 ≥2 次 (A1 合并块)")
    return v


def check_physical_subtables(graphs):
    """A2: markdown 子流程节内出现 5/6 级标题 = 多块物理子表结构。"""
    v = []
    for f in sorted(SOP_MD_DIR.glob("SOP-*.md")):
        cur = None
        for i, ln in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.match(r"^####\s+子流程\s+\S", ln):
                cur = ln
                continue
            if re.match(r"^#{1,4}\s", ln):
                cur = None
                continue
            m5 = re.match(r"^#{5,6}\s+(.+)$", ln)
            if m5 and cur:
                v.append(f"{f.name}:{i} 子流程[{cur[:30]}] 内物理子表头 → {m5.group(1)[:40]} (A2)")
    return v


def check_row_ids(graphs):
    """A3+A4+A6: 行号重复 / 跨子流程行跳 / 第N项远跳。"""
    v = []
    for fname, (_d, g) in sorted(graphs.items()):
        sfs = g.get("subflows") or {}
        for sid, sf in sfs.items():
            rows = sf.get("rows") or []
            nos = [str(r.get("no", "")) for r in rows]
            for no in sorted({x for x in nos if nos.count(x) > 1 and x}):
                v.append(f"{fname} :: {sid} 行号 {no} 重复 (A3 行伪 id 冲突)")
            for ri, r in enumerate(rows):
                br = str(r.get("branch", ""))
                for m in re.finditer(r"第\s*(\d+)\s*项", br):
                    dist = int(m.group(1)) - (ri + 1)
                    if dist > 2 or dist < 0:
                        v.append(f"{fname} :: {sid} 行{ri + 1} 远跳「第{m.group(1)}项」(A6)")
                for m in re.finditer(r"(\S+?)#\d+", br):
                    if m.group(1) in sfs and m.group(1) != sid:
                        v.append(f"{fname} :: {sid} 行{ri + 1} 跨子流程行跳 {m.group(1)} (A4)")
    return v


def check_chain_mixing(graphs):
    """A5: 分支链 to 数组同时含 -L 与 -H 目标。"""
    v = []
    for fname, (_d, g) in sorted(graphs.items()):
        for st in g.get("steps", []):
            if not isinstance(st, dict):
                continue
            for b in st.get("branches", []):
                to = b.get("to") or []
                if isinstance(to, list) and len(to) > 1 \
                        and any(str(t).endswith("-L") for t in to) \
                        and any(str(t).endswith("-H") for t in to):
                    v.append(f"{fname} :: 步骤{st.get('id')} 链混串 L+H: {to} (A5)")
    return v


def check_split_pair_unbranched(graphs):
    """G8: 分流对未分支化 — 步骤操作内容含 无/有 或 单波/多波 分流语对且
    lane 冒号标记在场, 但分支条件零承载 (ILS 4-B 型向导塌缩: 整条分流链打包进
    单卡, 文本保真但交互粒度塌缩, 2026-08-29 实测)。现象总入口聚合分发 SOP
    (无单一笔记真相源) 设计使然浅分流, 豁免表仅对 OTN 手写库生效。
    2026-08-30 起四库纳管: FW/CT/R800 生成链同逻辑实测 0 命中 (生成器已展开),
    纳入门禁防生成器回退; 生成库命中即修生成器, 不加白名单。"""
    EXCLUDE = {
        "SOP-MCOMFAIL-管理NE通信中断告警处理.json",
        "SOP-业务中断处理.json",
        "SOP-保护倒换异常处理.json",
        "SOP-光路中断处理.json",
        "SOP-单盘异常光模块激光器处理.json",
        "SOP-单盘脱管通信异常处理.json",
        "SOP-时钟同步异常处理.json",
        "SOP-电源风扇温度处理.json",
        "SOP-误码性能劣化处理.json",
    }
    PAIRS = [("无输入光", "有输入光"), ("单波", "多波"), ("无告警", "有告警")]
    v = []
    for fname, (d, g) in sorted(graphs.items()):
        d_norm = d.replace("\\", "/").rstrip("/")
        is_otn = d_norm.endswith("tools/sop_graph")
        if not is_otn and fname in EXCLUDE:
            continue  # 豁免表仅 OTN 手写库生效 (现象总入口聚合分发设计使然)
        for s in g.get("steps", []):
            content = " ".join(str(a) for a in (s.get("actions") or []))
            cond = " ".join(str(b.get("if", "")) for b in (s.get("branches") or []))
            for lo, hi in PAIRS:
                if lo not in content or hi not in content:
                    continue
                if lo in cond or hi in cond:
                    continue
                # lane 冒号标记: 分流语后跟「：/依次」才认定为打包的处置链
                lane_mark = re.search(lo + r"[^。\n]{0,24}[：:]|"+hi + r"[^。\n]{0,24}[：:]", content) or                             ("依次" in content)
                if not lane_mark:
                    continue
                v.append(f"{fname} [{s.get('id')}] 分流对「{lo}/{hi}」仅存在于操作内容, "
                         f"分支条件零承载 (G8): {content[:60]}")
                break
    return v


def check_stale_refs(graphs):
    """A7: 已拆 -L/-H 的基准 id 仍被无后缀引用 (同行含后缀引用的集合表述豁免)。
    仅 L/H 成对才算拆分基准 (LOC「4-B-L」Layer 表无 4-B-H, 基名是真实步骤 id)。"""
    v = []
    for f in sorted(SOP_MD_DIR.glob("SOP-*.md")):
        txt = f.read_text(encoding="utf-8")
        ls, hs = set(), set()
        for m in re.finditer(r"^#{4,6}\s+子流程\s+(\S+?)-L[：:，,\s]", txt, re.M):
            ls.add(m.group(1))
        for m in re.finditer(r"^#{4,6}\s+子流程\s+(\S+?)-H[：:，,\s]", txt, re.M):
            hs.add(m.group(1))
        lines = txt.splitlines()
        for base in sorted(ls & hs):
            for i, ln in enumerate(lines, 1):
                if (base + "-L") in ln or (base + "-H") in ln:
                    continue
                for m in re.finditer(re.escape(base) + r"(?![-\w])", ln):
                    v.append(f"{f.name}:{i} 基准 id [{base}] 无后缀残留 (A7): …{ln[max(0, m.start() - 15):m.end() + 15]}…")
                    break
    return v


def check_routing_drop(graphs):
    """A8: 3.2 路由行引用现存步骤/子流程却没进 routing_opts (静默丢弃首问选项)。"""
    v = []
    for fname, (_d, g) in sorted(graphs.items()):
        ent = g.get("entry") or {}
        opts = ent.get("routing_opts") or []
        steps = {s.get("id") for s in g.get("steps", []) if isinstance(s, dict)}
        sfs = set(g.get("subflows") or {})
        for row in (ent.get("routing") or []):
            if not isinstance(row, list) or len(row) < 3:
                continue
            refs = [t for t in list(steps) + list(sfs)
                    if re.search(r"\b" + re.escape(t) + r"\b", str(row[-1]))]
            if refs and not any(str(o.get("to")) in refs for o in opts):
                v.append(f"{fname} :: 路由行被丢弃: {str(row[0])[:30]} | refs={refs} (A8)")
    return v


def check_md_graph_rows(graphs):
    """A9: markdown 表行数 vs 图行数; ### 级与附录子流程不进图。"""
    v = []
    for f in sorted(SOP_MD_DIR.glob("SOP-*.md")):
        base = f.name.replace(".md", ".json")
        if base not in graphs:
            continue
        g = graphs[base][1]
        gsf = g.get("subflows") or {}
        txt = f.read_text(encoding="utf-8")
        # 附录子流程不进图
        m = re.search(r"^##\s*附录.*$", txt, re.M)
        if m:
            for sid in re.findall(r"^#{3,6}\s+子流程\s+(\S+?)[：:，,\s]", txt[m.start():], re.M):
                if sid not in gsf:
                    v.append(f"{f.name} :: 附录子流程 [{sid}] 未进图 (A9)")
        # ### 级子流程标题不在图 (MS_RDI 旧 4-D/4-E 形态)
        for sid in re.findall(r"^###\s+子流程\s+(\S+?)[：:，,\s]", txt, re.M):
            if sid not in gsf:
                v.append(f"{f.name} :: ### 子流程 [{sid}] 不在图内 (A9)")
        # 表行数
        cur, md_rows = None, {}
        for ln in txt.splitlines():
            m4 = re.match(r"^#{4,6}\s+子流程\s+(\S+?)[：:，,\s]", ln)
            if m4:
                cur = m4.group(1)
                md_rows.setdefault(cur, 0)
                continue
            if re.match(r"^#{1,3}\s", ln):
                cur = None
                continue
            if cur and ln.startswith("|"):
                cells = ln.strip().strip("|").split("|")
                if cells and re.match(r"^\s*\d+\s*$", cells[0]):
                    md_rows[cur] = md_rows.get(cur, 0) + 1
        for sid, cnt in md_rows.items():
            grown = len((gsf.get(sid) or {}).get("rows") or [])
            if cnt != grown:
                v.append(f"{f.name} :: {sid} markdown {cnt} 行 vs 图 {grown} 行 (A9 解析丢行)")
        for sid in gsf:
            if sid not in md_rows and len(gsf[sid].get("rows") or []) > 0:
                v.append(f"{f.name} :: {sid} 图有行但 markdown 未识别 (A9)")
    return v


def check_sec3_tables(graphs):
    """A10: 第 3 节含表小节无编号无关键词 → 表无处落 (GID 型首问丢失)。"""
    v = []
    for f in sorted(SOP_MD_DIR.glob("SOP-*.md")):
        base = f.name.replace(".md", ".json")
        if base not in graphs:
            continue
        g = graphs[base][1]
        txt = f.read_text(encoding="utf-8")
        m3 = re.search(r"^##\s*3\..*?(?=^##\s*4\.)", txt, re.M | re.S)
        if not m3:
            continue
        for sub in re.split(r"^###\s+", m3.group(0), flags=re.M)[1:]:
            header = sub.splitlines()[0].strip()
            body = sub.split("\n", 1)[1] if "\n" in sub else ""
            tbl = [ln for ln in body.splitlines()
                   if ln.startswith("|") and not re.match(r"^\|[-\s:|]+\|\s*$", ln)]
            if len(tbl) < 2:
                continue
            head0 = [c.strip() for c in tbl[0].strip("|").split("|")][0]
            in_routing = any(isinstance(r, list) and r and r[0].strip(" *") == head0
                             for r in (g["entry"].get("routing") or []))
            kw = any(k in header for k in ("分叉", "确认", "定位", "记录"))
            num = re.match(r"\d+\.\d+", header)
            if not in_routing and not kw and not num:
                v.append(f"{f.name} :: 「### {header[:36]}」含表未落任何槽 (A10)")
            elif not in_routing and num and num.group(0) != "3.2" and not kw:
                v.append(f"{f.name} :: 「### {header[:36]}」编号 {num.group(0)} 表未落槽 (A10)")
    return v


def check_negative_empty(graphs):
    """A11: 阴性判断分支 to 空且无 fallback (action 型顺推跳内容, LOC 形态)。"""
    v = []
    neg = {"正常", "否", "无", "满足", "正常范围", "在正常范围内"}
    for fname, (_d, g) in sorted(graphs.items()):
        for st in g.get("steps", []):
            if not isinstance(st, dict):
                continue
            for b in st.get("branches", []):
                if str(b.get("if", "")).strip() in neg and not (b.get("to") or []) \
                        and not (b.get("to_sop") or []) and not b.get("fallback"):
                    v.append(f"{fname} :: 步骤{st.get('id')} 分支[{b.get('if')}] to空 (A11)")
    return v


# ---------------------------------------------------------------- 行为级
def _iop_subflows(g):
    """按标题语义识别过低/过高处理子流程 (不依赖 -L/-H 命名)。"""
    low, high = [], []
    for sid, sf in (g.get("subflows") or {}).items():
        t = str(sf.get("title") or "")
        if "光功率" not in t and "IOP" not in t:
            continue
        if "过低" in t or "IOP_LOW" in t:
            low.append(sid)
        elif "过高" in t or "IOP_HIGH" in t:
            high.append(sid)
    return low, high


def check_isolation_walk():
    """B: 过低/过高子流程引擎逐行走查 —— 行序不越界 + 对侧措辞零交叉 + 终态。"""
    import sop_wizard
    v = []
    for f in sorted(OTN_DIR.glob("SOP-*.json")):
        g = json.loads(f.read_text(encoding="utf-8"))
        m = g.get("meta") or {}
        alarms = m.get("alarms") or []
        if not alarms:
            continue
        low, high = _iop_subflows(g)
        if not low and not high:
            continue
        for sid, blocked in [(s, HIGH_SIDE) for s in low] + [(s, LOW_SIDE) for s in high]:
            g2 = sop_wizard.load_sop(f.stem)
            eng = sop_wizard.WizardEngine(g2, [], sop_wizard.load_index())
            parent = next((s["id"] for s in g2.get("steps", [])
                           for b in s.get("branches", [])
                           if sid in (b.get("to") or [])),
                          g2["steps"][0]["id"] if g2.get("steps") else sid)
            eng._routing = False
            eng.sub = {"id": sid, "row": 0, "parent": parent, "after": []}
            ids, crossed = [], []
            for _ in range(30):
                pk = eng.peek()
                st = pk.get("step")
                if st is None:
                    break
                rid = str(st.get("id", ""))
                ids.append(rid)
                text = " ".join(st.get("actions") or []) + " " + str(st.get("title", ""))
                crossed += [(rid, mk) for mk in blocked if mk in text]
                labels = [o["label"] for o in pk["options"]]
                pick = next((str(i + 1) for i, lb in enumerate(labels)
                             if lb.startswith("仍存在")), None) or "1"
                eng.answer(pick)
                if eng.finished_term:
                    break
            row_ids = [i for i in ids if "#" in i]
            if not row_ids or not all(i.startswith(sid + "#") for i in row_ids):
                v.append(f"{f.name} :: {sid} 行序越界: {row_ids[:6]} (B)")
            if crossed:
                v.append(f"{f.name} :: {sid} 串入对侧内容: {crossed[:3]} (B)")
            if not eng.finished_term:
                v.append(f"{f.name} :: {sid} 走查未达终态 (B)")
    return v


def check_step_loc():
    """C: FW 全图首步定位非空 + 过低/过高子流程行1 落 pub_low/pub_high。"""
    from flow_mermaid import _step_loc
    v = []
    for f in sorted(FW_DIR.glob("SOP-*.json")):
        g = json.loads(f.read_text(encoding="utf-8"))
        m = g.get("meta") or {}
        a = (m.get("alarms") or [None])[0]
        steps = [s.get("id") for s in g.get("steps", []) if isinstance(s, dict)]
        if a and steps and _step_loc(a, steps[0]) is None:
            v.append(f"{f.name} :: FW 首步 {steps[0]} 定位 None (C)")
    for f in sorted(OTN_DIR.glob("SOP-*.json")):
        g = json.loads(f.read_text(encoding="utf-8"))
        m = g.get("meta") or {}
        a = (m.get("alarms") or [None])[0]
        if not a:
            continue
        low, high = _iop_subflows(g)
        for sid, want in [(s, "pub_low") for s in low] + [(s, "pub_high") for s in high]:
            loc = _step_loc(a, sid + "#1")
            pages = (loc or {}).get("pages") or []
            if want not in pages:
                v.append(f"{f.name} :: {sid}#1 定位 {pages} 未落 {want} (C)")
    return v


# ---------------------------------------------------------------- 可达性/空壳/双库 (2026-08-22 P0)
# G0 可达性白名单: 引擎 BFS 实测不可达、但人工甄别为「设计使然」的存量豁免。
# 每条附原因; 对应 SOP 重构(分发步骤改可路由/指针步内容化)时应删除豁免项。
REACH_WL = {
    # 指针/变体步骤: 3.2 首问已承载其语义, 引擎组直通 (无操作内容, 展示无增益)
    ("SOP-FORCE_MANUAL_LOCK_EXERCISE-保护倒换控制命令族告警处理.json", "4-1"):
        "定位步, 3.2 首问已分流 (routing 直达 4-2/4-3)",
    ("SOP-GFP_RDI-GFP远端缺陷指示告警处理.json", "4-1"):
        "指针型步骤(定位已在3.1完成), 无操作内容, 引擎组直通语义正确",
    ("SOP-M_主备配置不同步族-主备EMU盘配置不同步告警处理.json", "4-1'"):
        "M_BSWITCHDIF_N 专用变体步, 8.1 表已注明(步骤 4-1' 变体)",
    # 现象入口调度族: 3.2 直达类别分发组节点, 4-A/4-B 为上下文说明步;
    # 分发清单的行级 to_sop 化属 P1 改造
    ("SOP-业务中断处理.json", "*"): "现象入口调度页, 3.2 直达分发组节点",
    ("SOP-保护倒换异常处理.json", "*"): "现象入口调度页, 3.2 全量跨SOP分发",
    ("SOP-光路中断处理.json", "*"): "现象入口调度页, 3.2 直达分发组节点",
    ("SOP-单盘异常光模块激光器处理.json", "*"): "现象入口调度页, 3.2 直达类别分发组节点",
    ("SOP-单盘脱管通信异常处理.json", "*"): "现象入口调度页, 3.2 直达类别分发组节点",
    ("SOP-时钟同步异常处理.json", "*"): "现象入口调度页, 3.2 直达类别分发组节点",
    ("SOP-电源风扇温度处理.json", "*"): "现象入口调度页, 3.2 直达类别分发组节点",
    ("SOP-误码性能劣化处理.json", "*"): "现象入口调度页, 3.2 直达分发组节点",
}


def _is_group_step(s):
    """与引擎 _is_group 同口径: 无分支/动作/观察/高危/升级 = 组标题直通节点 (展示型)。"""
    return (not s.get("branches") and not s.get("actions") and not s.get("criteria")
            and not s.get("risk") and not s.get("escalate"))


def _reach_bfs(graph, max_states=2000, max_path=100):
    """引擎真实规则可达性 BFS (重放 answer, 不重实现路由)。
    返回 (visited_ids, truncated)。跨SOP child 不下降 (目标 SOP 自身 BFS 已覆盖)。"""
    import copy
    from sop_wizard import WizardEngine, load_index
    global _REACH_INDEX
    try:
        _REACH_INDEX
    except NameError:
        _REACH_INDEX = load_index()   # 真实索引: _sub_alarm 逃脱口(sub_done)依赖 notes 映射
    def make():
        return WizardEngine(copy.deepcopy(graph), [], _REACH_INDEX)
    def sig(e):
        sub = e.sub and (e.sub["id"], e.sub["row"],
                         tuple(e.sub.get("after") or []), e.sub.get("parent"))
        return (e._routing, e.cur, sub, bool(e.child),
                bool(getattr(e, "_pending_action", None)),
                bool(getattr(e, "_pending_row_act", None)))
    root = make()
    visited = set()
    if root.finished_term or root.done:
        return visited, False
    seen = {sig(root): []}
    queue = [sig(root)]
    while queue:
        s = queue.pop(0)
        path = seen[s]
        if len(path) > max_path:
            continue
        eng = make()
        ok = True
        for c in path:
            _, term = eng.answer(c)
            if term:
                ok = False
                break
        if not ok or eng.child is not None or eng.finished_term or eng.done:
            continue
        pk = eng.peek()
        st = pk.get("step")
        if st:
            visited.add(st["id"])
            if st.get("group"):
                visited.add(st["group"]["id"])
        if getattr(eng, "_pending_action", None) is not None or \
                getattr(eng, "_pending_row_act", None) is not None:
            answers = [{"action_clear": True}, {"action_clear": False}]
        else:
            opts = pk.get("options") or []
            answers = [str(i) for i in range(1, len(opts) + 1)]
        for c in answers:
            eng2 = make()
            ok2 = True
            for cc in path:
                _, term = eng2.answer(cc)
                if term:
                    ok2 = False
                    break
            if not ok2:
                continue
            _, term2 = eng2.answer(c)
            if term2 or eng2.child is not None:
                continue
            s2 = sig(eng2)
            if s2 not in seen:
                seen[s2] = path + [c]
                queue.append(s2)
                if len(seen) > max_states:
                    return visited, True
    return visited, False


def check_reachability(graphs):
    """G0: 引擎真实规则下, 步骤/子流程行必须可达 (不可达 = 向导黑洞步骤)。
    2026-08-22 S1: TF 4-G..4-K 含 2 个高危换盘步整链不可达(过早升级)即本门禁拦截目标。"""
    v = []
    for fname in sorted(graphs):
        _d, g = graphs[fname]
        wl_ids = {p for (f, p) in REACH_WL if f == fname and p != "*"}
        if any(f == fname and p == "*" for (f, p) in REACH_WL):
            continue
        steps = {s["id"]: s for s in g.get("steps", [])}
        sub_rows = []
        for sid, sf in (g.get("subflows") or {}).items():
            if not sf.get("rows"):
                sub_rows.append(sid)
            else:
                for i, r in enumerate(sf["rows"]):
                    sub_rows.append(f"{sid}#{r.get('no') or i + 1}")
        visited, trunc = _reach_bfs(g)
        if trunc:
            v.append(f"{fname} :: BFS 状态超限 (疑似环路, G0)")
            continue
        for sid, s in steps.items():
            if sid in visited or _is_group_step(s) or sid in wl_ids:
                continue
            v.append(f"{fname} :: 步骤 {sid} 不可达 (G0)")
        for rid in sub_rows:
            base = rid.split("#")[0]
            if rid in visited or base in visited or rid in wl_ids:
                continue
            v.append(f"{fname} :: 子流程行 {rid} 不可达 (G0)")
    return v


def check_empty_shell(graphs):
    """G1: 空壳步骤 — 有分支但既无操作内容也无判断标准 (向导渲染零上下文)。
    2026-08-27 扩: 无分支的全空步骤同样违规 —— 纯分组头 (有直接子步, 引擎组直通)
    合法放行; 无子步的全空叶子说明 SOP 正文有内容但解析未落入任何标签 (RLOS 4-A
    样板), 必须修 SOP 标签行或解析器, 不得留零上下文卡。"""
    v = []
    for fname, (_d, g) in sorted(graphs.items()):
        ids = {s.get("id") for s in g.get("steps", [])}
        for s in g.get("steps", []):
            acts = [a for a in (s.get("actions") or []) if str(a).strip() and str(a) != "None"]
            crit = [c for c in (s.get("criteria") or []) if str(c).strip() and str(c) != "None"]
            sid = s.get("id") or ""
            has_kids = any(i != sid and str(i).startswith(sid + "-")
                           and "-" not in str(i)[len(sid) + 1:] for i in ids)
            if has_kids:
                continue  # 纯分组头: 引擎 _is_group 直通, 合法
            if (s.get("branches") or []) and not acts and not crit:
                v.append(f"{fname} :: 步骤 {sid} 空壳 (有分支无操作无判据, G1)")
            elif not (s.get("branches") or []) and not acts and not crit:
                v.append(f"{fname} :: 步骤 {sid} 空壳 (无分支无操作无判据, 零上下文卡, G1)")
    return v


def check_dual_lib(graphs):
    """G4: 三库 (OTN/FW/CT) 步骤图 sop_id (文件名) 交集必须为空 — 同名会致 load_sop
    回退链加载遮蔽 (registry 回退序 OTN>FW>CT, 前库同名即吞后库)。"""
    v = []
    by_name = {}
    for fname, (d, _g) in graphs.items():
        by_name.setdefault(fname, []).append(d)
    for fname, dirs in sorted(by_name.items()):
        if len(dirs) > 1:
            v.append(f"{fname} :: 双库同名 ({' 与 '.join(dirs)}, G4)")
    return v


def check_risk_semantic(graphs):
    """G3: 高危语义漏标 — 动作含高危动词(换盘/环回/拔插/光缆抢修等)但 risk=False。
    与 flowlib HIGH_RISK_RULES 同源的动词表; 条件从句(若…则/参见)不算本步高危(硬性规则10-8)。"""
    RX = re.compile(r"更换(?:告警)?机盘|更换光模块|更换激光器模块|更换支路盘|更换电源盘|更换ACU盘"
                    r"|更换故障光盘|更换对端(?:站点)?(?:线路盘|光盘|机盘)|更换本端(?:光模块|机盘)"
                    r"|光缆抢修|拔插(?:机盘|光盘|单盘|光模块)|用尾纤环回|光纤环回|硬环回")
    WL = {  # wrapper 步: 操作内容为表引用说明, 高危实际由子流程行承载
        ("SOP-GFP_LFD-GFP帧定界丢失告警处理.json", "4-A"): "表6-1 逐层 wrapper, 环回高危在子流程行",
        ("SOP-GFP_SD-GFP信号劣化告警处理.json", "4-A"): "表6-2 逐层 wrapper, 环回高危在子流程行",
    }
    v = []
    for fname, (_d, g) in sorted(graphs.items()):
        for s in g.get("steps", []):
            if s.get("risk"):
                continue
            if (fname, s.get("id")) in WL:
                continue
            txt = (s.get("title") or "") + " " + " ".join(str(a) for a in (s.get("actions") or []))
            m = RX.search(txt)
            if m:
                v.append(f"{fname} :: 步骤 {s['id']} 动作含高危词「{m.group(0)}」但未标 risk (G3)")
    return v


def check_edge_coverage(graphs):
    """G5: 分支边渲染覆盖 — 可达步骤的每条非 yn 分支必须产出至少一个引擎选项
    (防解析/引擎层静默丢边; A8 拦 3.2 路由丢边, 本检查拦步骤级)。"""
    from sop_wizard import step_options
    v = []
    for fname in sorted(graphs):
        if any(f == fname and p == "*" for (f, p) in REACH_WL):
            continue
        _d, g = graphs[fname]
        visited, _trunc = _reach_bfs(g)
        if _trunc:
            continue
        for s in g.get("steps", []):
            if s.get("id") not in visited or _is_group_step(s):
                continue
            nonyn = [b for b in (s.get("branches") or []) if not b.get("yn")]
            if not nonyn:
                continue
            targets = set()
            for b in nonyn:
                if b.get("to"):
                    targets.add(("to", b["to"][0]))
                elif b.get("to_sop"):
                    targets.add(("sop", b["to_sop"][0]))
                elif b.get("action"):
                    targets.add(("action", str(b.get("if") or b.get("action"))[:20]))
            opts = step_options(s)
            got = {(("to", o["target"]) if o["kind"] in ("goto", "term") else
                    ("sop", o["target"]) if o["kind"] == "sop" else
                    ("action", str(o.get("cond") or o.get("label"))[:20])) for o in opts}
            missing = targets - got
            if missing:
                v.append(f"{fname} :: 步骤 {s['id']} {len(missing)} 条分支边未进引擎选项 (G5)")
    return v


def check_row_action_loss(graphs):
    from sop_parser import find_refs
    """A12: 子流程行分支处置动作丢失 — 行分支列含「条件 → 处置动词句」条款,
    但与渲染共用的行级解析 (sop_wizard.parse_row_branch) 未产出动作回检选项,
    即向导里该处理动作全程不可见 (OTU_LOF 4-E-1 用户实测缺陷家族, 2026-08-27
    引擎交互化后本门禁防复发; 覆盖口径同时拦『解析器将来退化为不再识别』)。"""
    from sop_wizard import parse_row_branch, ROW_ACT_VERB_RE
    # 存量豁免: (文件名, 子流程id 或 行伪id) → 原因 (当前无; 新增须附原因)
    WL = {}
    v = []
    for fname, (_d, g) in sorted(graphs.items()):
        steps = {s["id"] for s in g.get("steps", [])}
        subs = set(g.get("subflows") or {})
        all_rows = {f"{s0}#{r0.get('no') or k0 + 1}"
                    for s0, sfd in (g.get("subflows") or {}).items()
                    for k0, r0 in enumerate(sfd.get("rows") or [])}
        targets = steps | subs | all_rows
        for sid, sf in (g.get("subflows") or {}).items():
            rows = sf.get("rows") or []
            for i, r in enumerate(rows):
                rb = str(r.get("branch", "") or "")
                verb_clauses = [c for c in re.split(r"[；;]", rb)
                                if "→" in c and ROW_ACT_VERB_RE.search(c)
                                and not any(t in targets for t in find_refs(c))]
                if not verb_clauses:
                    continue
                rid = f"{sid}#{r.get('no') or i + 1}"
                if any(k[0] == fname and k[1] in (sid, rid) for k in WL):
                    continue
                acts = [e for e in parse_row_branch(sid, rows, i, targets)
                        if e["t"] == "act"]
                if len(acts) >= len(verb_clauses):
                    continue
                v.append(f"{fname} :: {rid} "
                         f"{len(verb_clauses) - len(acts)} 条处置动词条款未交互化"
                         f" (A12): {rb[:52]}")
    return v


def check_risk_action_preview(graphs):
    """A13: 高危换盘动作预览截断 (2026-09-03 P1, 走查簇2 M3 防复发) —
    action 文本 (步骤级分支 action / 行级处置条款) 含高危换盘词元 (更换机盘/
    光模块/线路盘/支路盘…), 但判词预览 (_ACTION_NAME cap=56, 与 answer 判词
    同参) 未完整包含该词元 → 报告判词里处置动词丢失 (曾致 OSC/MS/RS/OTU 误码
    族 HIGH 71 / MED ~410)。词元表在 sop_wizard._RISK_VERB_RE, 与引擎共用。"""
    from sop_wizard import _ACTION_NAME, _RISK_VERB_RE, parse_row_branch
    v = []

    def _chk(fname, where, raw):
        # 与引擎判词同清洗 (剥 **/` 与空白) 再匹配, 防词元带格式符在预览中找不到的假阳性
        raw2 = re.sub(r"\s+", "", str(raw or "")).replace("**", "").replace("`", "")
        hits = list(_RISK_VERB_RE.finditer(raw2))
        if not hits:
            return
        prev = _ACTION_NAME(raw2, cap=56)
        for m in hits:
            if raw2[m.start():m.end()] not in prev:
                v.append(f"{fname} :: {where} 高危动作预览截丢词元"
                         f" [{raw2[m.start():m.end()]}] (A13): {raw2[:60]}")
                return

    for fname, (_d, g) in sorted(graphs.items()):
        steps = {s["id"] for s in g.get("steps", [])}
        subs = set(g.get("subflows") or {})
        all_rows = {f"{s0}#{r0.get('no') or k0 + 1}"
                    for s0, sfd in (g.get("subflows") or {}).items()
                    for k0, r0 in enumerate(sfd.get("rows") or [])}
        targets = steps | subs | all_rows
        for st in g.get("steps", []):
            for b in st.get("branches") or []:
                if b.get("action"):
                    _chk(fname, f"步骤{st['id']}", b["action"])
        for sid, sf in (g.get("subflows") or {}).items():
            rows = sf.get("rows") or []
            for i, r in enumerate(rows):
                rb = str(r.get("branch", "") or "")
                if not (_RISK_VERB_RE.search(re.sub(r"\s+", "", rb))):
                    continue
                for e in parse_row_branch(sid, rows, i, targets):
                    if e["t"] == "act" and _RISK_VERB_RE.search(
                            re.sub(r"\s+", "", e["act"])):
                        _chk(fname, f"{sid}#{r.get('no') or i + 1}", e["act"])
    return v


SEV_VOCAB = {"紧急", "主要", "次要", "提示",
             "通信中断"}   # CiTRANS600 D05 源手册属性表原印级别值 (CARD_ABSENT/COMFAIL/
                          # MCOMFAIL/NECOMFAIL 4条, 忠实收录不归级改写; 备案
                          # docs/CiTRANS600数据抽查备案.md §二)
SEV_BASELINE_MISSING = 48   # 手册原文未标注级别的告警数(备案 docs/A2-告警级别补全清单.md), 只许减不许增


def check_severity_index(graphs):
    """G7: severity 索引完整性 — 值必须落在受控词表(空值=数据损坏); 缺键数不得超基线
    (存量 48 为 B08/FW 手册原文未标注, A2 清单备案; 新增告警必须带级别)。"""
    idx = json.loads((OTN_DIR / "alarm_index.json").read_text(encoding="utf-8"))
    sev = idx.get("severity") or {}
    alarms = set(idx.get("alarms") or {})
    v = []
    for a in sorted(sev):
        if sev[a] not in SEV_VOCAB:
            v.append(f"alarm_index :: {a} severity={sev[a]!r} 不在受控词表 (G7)")
    n_miss = len(alarms - set(sev))
    if n_miss > SEV_BASELINE_MISSING:
        v.append(f"alarm_index :: 缺 severity 键 {n_miss} > 基线 {SEV_BASELINE_MISSING} (G7, 新增告警必须带级别)")
    return v


def report_auto_endok(graphs):
    """[INFO 非门禁] 引擎自动追加 END_OK 出口的步骤占比 (P2 监控项, 基线 OTN 31%)。"""
    from sop_wizard import _has_diag_clear_branch, _is_diag_step
    agg = {}
    for fname, (d, g) in graphs.items():
        lib = ("FW" if "sop_graph_fw" in d else
               "CT" if "sop_graph_ct" in d else
               "R800" if "sop_graph_r800" in d else
               "OTN")
        a = agg.setdefault(lib, [0, 0])
        for st in g.get("steps", []):
            if not (st.get("branches") or st.get("escalate")):
                continue
            a[0] += 1
            if not st.get("escalate") and not _has_diag_clear_branch(st) and not _is_diag_step(st):
                a[1] += 1
    return {lib: (n, round(100 * k / n, 1)) for lib, (n, k) in agg.items()}


CHECKS = [
    ("A1", "合并块信号", check_merged_blocks),
    ("A2", "子流程内物理子表头", check_physical_subtables),
    ("A3/A4/A6", "行号/行跳", check_row_ids),
    ("A5", "链混串", check_chain_mixing),
    ("A7", "旧 id 残留", check_stale_refs),
    ("A8", "路由静默丢弃", check_routing_drop),
    ("A9", "markdown↔图行数", check_md_graph_rows),
    ("A10", "第3节含表小节归属", check_sec3_tables),
    ("A11", "阴性空去向分支", check_negative_empty),
    ("A12", "行分支处置动作丢失", check_row_action_loss),
    ("A13", "高危动作预览截断", check_risk_action_preview),
    ("G0", "向导可达性(引擎BFS)", check_reachability),
    ("G1", "空壳步骤(有分支无内容)", check_empty_shell),
    ("G4", "双库同名遮蔽", check_dual_lib),
    ("G3", "高危语义漏标", check_risk_semantic),
    ("G5", "分支边渲染覆盖", check_edge_coverage),
    ("G7", "severity索引完整性", check_severity_index),
    ("G8", "分流对未分支化(向导密度)", check_split_pair_unbranched),
    ("B", "隔离走查(行为级)", check_isolation_walk),
    ("C", "step_loc 联动", check_step_loc),
]


def main():
    ap = argparse.ArgumentParser(description="六轮彻查口径固化的不变量门禁")
    ap.add_argument("--ci", action="store_true", help="CI 模式 (静默进度, 仅输出违例)")
    ap.add_argument("--only", default=None, help="只跑指定检查 (逗号分隔编号, 如 A1,B)")
    args = ap.parse_args()
    only = set(args.only.split(",")) if args.only else None
    graphs = _load_graphs()
    total = 0
    for code, name, fn in CHECKS:
        if only and code not in only and not any(code.startswith(o) or o in code for o in only):
            continue
        if not args.ci:
            print(f"  [{code}] {name} ...", file=sys.stderr)
        if fn is check_isolation_walk or fn is check_step_loc:
            viol = fn()
        else:
            viol = fn(graphs)
        total += len(viol)
        for line in viol:
            print(f"✗ [{code}] {line}")
        if not args.ci:
            print(f"  [{code}] {name}: {len(viol)} 违例", file=sys.stderr)
    if total:
        print(f"\n✗ 不变量门禁未过: {total} 违例 (详见上方; WHITELIST 见 tools/sop_invariants.py)")
        sys.exit(1)
    print("✓ 不变量门禁全绿 (六轮彻查口径)")
    for _lib, (_n, _pct) in sorted(report_auto_endok(graphs).items()):
        print(f"  [INFO] {_lib}: 自动END_OK出口 {_pct}% ({_n} 步无显式消除侧分支, 监控基线 OTN≈31%)")


if __name__ == "__main__":
    main()
