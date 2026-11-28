#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
r800_review.py — CiTRANS R800 库逐告警四层复核 (2026-08-28)。

对 285 个告警逐个执行四层交叉复核 (只读, 不改产物):
  L1 笔记↔SOP   : 02-告警处理 原文步骤 ↔ 06 SOP 步骤/分支 双向覆盖
                  (动作子句归一包含 + 分段结构 + 升级步 + 无需处理 + 可能原因残片)
  L2 SOP↔JSON   : SOP 步骤/分支 ↔ sop_graph_r800 JSON 一致性
                  + **答案覆盖** (手册「是：/否：➔步骤N」双条件在选项里必须有可应答去向,
                    现有门禁盲区: 否向被 by_tgt 同目标去重吞掉后无路径可走但不悬空, audit 不报)
                  + 选项标签 44 字硬截断 (cond[:44] 断在词中间)
  L3 规范符合   : drawio 页对照《智能体SOP流程图设计规范（建议）.pdf》:
                  单一开始节点 / 节点种类白名单 / 判定网关完整谓词 /
                  双结束出口 (处理完成+升级兜底 [+无需处理]) / 高危红框与 JSON risk 一致 /
                  全节点从开始可达 (无孤岛) / 图号残片不进节点
  L4 引擎走查   : WizardEngine 全分支 BFS, 每 SOP 记录死卡(0选项)/异常/终态覆盖/超深

用法:
  python3 tools/r800_review.py [--only CODE,...] [--json-out /tmp/r800_review.json]
                               [--md-out /tmp/r800_review.md] [--skip-l4]
"""

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "tools"))

_VAULT = _ROOT / "CiTRANSR800告警性能知识库"
_NOTE_DIR = _VAULT / "02-告警处理"
_SOP_DIR = _VAULT / "06-告警处理流程SOP"
_GRAPH = _ROOT / "tools/sop_graph_r800"
_DRAWIO = _VAULT / "05-流程图/CiTRANSR800告警处理流程图集.drawio"

# ── 归一化: 去全部空白 (PDF 断行不断词), 全角标点统一, 剥生成标记 ──────────────
_MARK_RE = re.compile(r"`\[[^\]]*\]`|\[运维补充\]|\[结构推进\]|\[结构入口[^]]*\]|\[手册[^]]*\]|\[\[|\]\]")


def norm(s: str) -> str:
    s = _MARK_RE.sub("", s or "")
    s = re.sub(r"[Ａ-Ｚａ-ｚ０-９]", lambda m: chr(ord(m.group(0)) - 0xFEE0), s)
    s = re.sub(r"\s+", "", s.replace("＞", ">").replace("→", ">").replace("➔", ">"))
    # PDF 子弹残片归一: 笔记「-」/原文「4/u」项目符在句读符后等价, 双侧消除
    s = re.sub(r"(?<=[。：；，>-])[4u-](?=[^\s\d.、)])", "", s)
    s = re.sub(r"^[4u-]+(?=[^\s\d.、)])", "", s)
    return s


def _clean_txt(s: str) -> str:
    """较松的归一 (保留句读), 用于条件头匹配。"""
    return re.sub(r"\s+", "", _MARK_RE.sub("", s or ""))


# ── 笔记解析 (02-告警处理/<code>.md) ─────────────────────────────────────────
def parse_note(path: Path):
    md = path.read_text(encoding="utf-8")
    out = {"segments": [], "may_reasons": "", "no_proc": False, "md": md}
    m = re.search(r"## 处理步骤\s*\n(.*?)(?=\n## |\n---\s*\n>|$)", md, re.S)
    if not m:
        return out
    body = m.group(1)
    segs, cur_name, cur = [], None, []
    for ln in body.split("\n"):
        sm = re.match(r"^【(处理步骤[^】]*)】\s*$", ln.strip())
        if sm:
            if cur:
                segs.append((cur_name, "\n".join(cur)))
            cur_name, cur = sm.group(1), []
        else:
            cur.append(ln)
    if cur:
        segs.append((cur_name, "\n".join(cur)))
    for name, text in segs:
        if not text.strip():
            continue
        steps = []
        for lm in re.finditer(r"^(\d+)[.、)]\s*(.*)$", text, re.M):
            steps.append((int(lm.group(1)), lm.group(2)))
        if not steps:                       # 无编号: 整段一步
            steps = [(1, text.strip())]
        out["segments"].append({"name": name, "steps": steps,
                                "raw": text, "n_raw": norm(text)})
    out["no_proc"] = bool(re.search(r"无需处理|不需要处理", body))
    rm = re.search(r"## 可能原因\s*\n(.*?)(?=\n## |\n---\s*\n>|$)", md, re.S)
    out["may_reasons"] = rm.group(1) if rm else ""
    return out


def first_clause(text: str) -> str:
    """动作主句: 首个句号前 (剥 是：/否： 子句与 goto 尾巴)。"""
    t = re.split(r"[。；;]", text)[0]
    t = re.sub(r"[。；;]?$", "", t)
    t = re.split(r"[是否][：:]", t)[0]
    t = re.sub(r"[，,]?\s*[>➔→]\s*步骤\s*\d+$", "", t)
    t = re.sub(r"[，,]?\s*(若|如)告警[^，,]*$", "", t)
    return t


# ── SOP 解析 ────────────────────────────────────────────────────────────────
def parse_sop(path: Path):
    md = path.read_text(encoding="utf-8")
    out = {"steps": [], "esc71": "", "md": md, "nop": "无需处理" in md}
    sec4 = re.search(r"## 4\. 核心排查流程\s*\n(.*?)(?=\n## 5\. )", md, re.S)
    body = sec4.group(1) if sec4 else ""
    for hm in re.finditer(
            r"^### 步骤 (4-[A-Z])：(.+?)【([^】]*)】\s*`?\[([^\]]*)\]`?\s*$",
            body, re.M):
        sid, title, pos, marks = hm.group(1), hm.group(2), hm.group(3), hm.group(4)
        blk_m = re.search(
            rf"^### 步骤 {re.escape(sid)}：.*?$\n(.*?)(?=^### 步骤 4-|\Z)", body,
            re.S | re.M)
        blk = blk_m.group(1) if blk_m else ""
        am = re.search(r"\*\*操作内容\*\*[：:]\s*\n((?:\s+\d+\..*\n?)+)", blk)
        actions = [a.strip() for a in re.findall(r"^\s+\d+\.\s*(.+)$", am.group(1), re.M)] \
            if am else []
        cm = re.search(r"\*\*判断标准\*\*[：:]\s*(.+)$", blk, re.M)
        # 分支行: 「- **分支**：」 行内剩余 或 其后缩进子弹; 每行/行内再按 ；拆
        # 多分支 (「已消除 → 处理结束；未消除 → 进入4-C」是两条)
        brs = []
        bm = re.search(r"\*\*分支\*\*[：:][ \t]*(.*)$", blk, re.M)
        if bm:
            rest = bm.group(1).strip().lstrip("-").strip()
            blk_tail = blk[bm.end():]
            units = [rest] if rest else []
            units += [ln.strip().lstrip("-").strip()
                      for ln in re.findall(r"^\s+-\s+(.+)$", blk_tail, re.M)]
            for u in units:
                for part in re.split(r"[；;]", u):
                    part = part.strip().rstrip("。").strip()
                    if part and ("→" in part or "➔" in part):
                        brs.append(part)
        out["steps"].append({
            "id": sid, "title": title.strip(), "pos": pos, "marks": marks.strip(),
            "actions": actions, "criteria": (cm.group(1).strip() if cm else ""),
            "branches": brs,
            "risk": "高危" in pos or "高危" in marks,
        })
    e71 = re.search(r"### 7\.1 升级条件\s*\n\s*\n?(.*?)(?=\n### |\n## )", md, re.S)
    out["esc71"] = e71.group(1).strip() if e71 else ""
    return out


# ── 分支句解析: 「cond → 去向」 ──────────────────────────────────────────────
_TO_RE = re.compile(r"^(.*?)\s*[➔→]+\s*(.+)$")


def split_branch(line: str):
    m = _TO_RE.match(line)
    if not m:
        return None
    cond, to = m.group(1).strip(), m.group(2).strip()
    to_n = norm(to)
    if "转入" in to_n and "[[" in to:
        tgt = "TO_SOP"          # 跨告警引用路由化 (2026-08-28): 转入他告警 SOP
    elif "第7节" in to_n or "升级兜底" in to_n:
        tgt = "END_ESCALATE"
    elif "处理结束" in to_n or "结束" == to_n[-2:]:
        tgt = "END_OK"
    elif "无需处理" in to_n:
        tgt = "END_NOP"
    else:
        tm = re.search(r"步骤\s*(4-[A-Z])", to)
        if tm:
            tgt = tm.group(1)
        elif re.match(r"^(解除|按|执行|协调|继续)", to) and "步骤" not in to_n:
            tgt = "ACTION"            # 引擎动作回检型分支 (SOP 去向是动作短语)
        else:
            tgt = "OTHER:" + to[:12]
    return cond, tgt, to


NEG_ANS_RE = re.compile(r"^(否|不|未|无|仍存在|环回后告警仍存在|处置后仍存在)")
POS_ANS_RE = re.compile(r"^(是|已消除|消除|正常|存在|在|有|环回后告警消失|处置后消除)")
# 引用型侧从句 (是/否：参照X…处理): 由「转入 [[X]] 处理」路由选项承载 (2026-08-28)
REF_CLAUSE_RE = re.compile(r"(参照|参见|按照?)[A-Z_一-龥]{1,24}(处理|排除|清除|告警步骤)")


# ══════════════════════════ L1 笔记 ↔ SOP ══════════════════════════════════
def check_l1(code, note, sop):
    issues = []
    if not sop["steps"] and note["segments"]:
        issues.append(("L1-FATAL", "SOP 无步骤但笔记有处理步骤"))
        return issues
    sop_all = _clean_txt(" ".join(a for st in sop["steps"] for a in st["actions"]))
    sop_all_n = norm(sop_all)

    # 1. 笔记每段每步的动作主句必须出现在 SOP 操作内容中
    # 1. 笔记每段每步的动作主句必须出现在 SOP 操作内容中
    ESC_STEP_RE = re.compile(
        r"^.{0,16}?(请|若|如|则|并)?[^。]{0,14}?(汇总|收集|整理|联系|拨打|反馈|寻求)"
        r".{0,26}(售后|维护工程师|技术支持|烽火)")
    n_covered = 0
    for seg in note["segments"]:
        for no, text in seg["steps"]:
            if ESC_STEP_RE.match(text):
                continue                     # 升级步 → 7.1 覆盖检查
            head = norm(first_clause(text))
            if len(head) >= 6 and head not in sop_all_n:
                issues.append(("L1-MISS-SOP",
                               f"笔记[{seg['name'] or '单段'} 步骤{no}] 动作主句未进 SOP: "
                               f"{first_clause(text)[:36]}"))
            else:
                n_covered += 1
    # 2. SOP 每个内容步 (非结构入口/推进) 的动作主句必须来自笔记
    #    (处理步骤小节优先; build_kb 误把尾部步骤切进「含义」的泄漏场景
    #     允许全笔记溯源 — r800_sop_gen._recover_leaked_steps 回收同源)
    note_all_n = norm(note["md"])
    for st in sop["steps"]:
        if "结构入口" in st["marks"]:
            continue
        for a in st["actions"]:
            head = norm(first_clause(a))
            ok = (len(head) >= 6 and
                  (any(head in seg["n_raw"] for seg in note["segments"])
                   or head in note_all_n))
            if not ok and len(head) >= 6:
                issues.append(("L1-NO-SRC",
                               f"{st['id']} 操作内容主句在笔记中找不到: "
                               f"{first_clause(a)[:36]}"))
    # 3. 升级步 → 7.1
    esc_src = [text for seg in note["segments"] for no, text in seg["steps"]
               if ESC_STEP_RE.match(text)]
    for text in esc_src:
        head = norm(first_clause(text))
        if head and head not in norm(sop["esc71"]):
            issues.append(("L1-ESC-71",
                           f"手册升级步未落入 7.1: {first_clause(text)[:30]}"))
    # 4. 多分段: SOP 分流步选项须覆盖全部段名
    seg_names = [seg["name"] for seg in note["segments"] if seg["name"]]
    if len(seg_names) >= 2:
        disp = next((st for st in sop["steps"] if "结构入口" in st["marks"]), None)
        if disp is None:
            issues.append(("L1-NO-DISPATCH", f"笔记 {len(seg_names)} 段但 SOP 无分流首步"))
        else:
            joined = _clean_txt(" ".join(disp["branches"]))
            for nm in seg_names:
                if _clean_txt(nm) not in joined:
                    issues.append(("L1-SEG-MISS", f"分流步缺段选项: {nm}"))
    # 5. 无需处理告警
    if note["no_proc"] and not sop["nop"]:
        issues.append(("L1-NOP-LOST", "笔记含无需处理但 SOP 无 END_NOP 分支"))
    # 6. 操作内容图号残片: 孤立「图N-M」行/题注混入 (如图N所示/见图N 为合法引用)
    for st in sop["steps"]:
        for a in st["actions"]:
            if re.search(r"(^|[\s。；,，])图\s*\d+\s*[-––]\s*\d+([\s。；,，]|$)", a) and \
                    not re.search(r"[如见参]图", a):
                issues.append(("L1-FIG-LEAK", f"{st['id']} 操作内容混入孤立图号: "
                               f"{a[:30]}…"))
    return issues


# ══════════════════════════ L2 SOP ↔ JSON + 答案覆盖 ═══════════════════════
def check_l2(code, sop, g):
    issues = []
    jsteps = {s["id"]: s for s in g["steps"]}
    # 1. 步骤集合一致
    sop_ids = [st["id"] for st in sop["steps"]]
    json_ids = [s["id"] for s in g["steps"]]
    if sop_ids != json_ids:
        miss = set(sop_ids) - set(json_ids)
        extra = set(json_ids) - set(sop_ids)
        if miss:
            issues.append(("L2-STEP-MISS", f"JSON 缺步骤: {sorted(miss)}"))
        if extra:
            issues.append(("L2-STEP-EXTRA", f"JSON 多步骤: {sorted(extra)}"))
        if not miss and not extra:
            issues.append(("L2-STEP-ORDER", f"步骤顺序不一致: {sop_ids} vs {json_ids}"))
    # 2. 逐步分支一致 + 答案覆盖 + 截断
    for st in sop["steps"]:
        jst = jsteps.get(st["id"])
        if not jst:
            continue
        jb = [b for b in jst.get("branches", [])
              if (b.get("to") and set(b["to"]) != {"NEXT"}) or b.get("action")
              or b.get("to_sop")]
        sb = [split_branch(b) for b in st["branches"]]
        sb = [x for x in sb if x and not x[1].startswith("OTHER")]
        sb_act = [x for x in sb if x[1] == "ACTION"]
        sb_goto = [x for x in sb if x[1] not in ("ACTION", "TO_SOP")]
        sb_xref = [x for x in sb if x[1] == "TO_SOP"]
        jb_act = [b for b in jb if b.get("action")]
        jb_goto = [b for b in jb if not b.get("action") and not b.get("to_sop")]
        jb_xref = [b for b in jb if b.get("to_sop")]
        # 2a. 数量粗校 (SOP 行 ↔ JSON 非criteria分支; to_sop 转入行单列对齐)
        if len(sb_goto) != len(jb_goto) or len(sb_act) != len(jb_act) \
                or len(sb_xref) != len(jb_xref):
            issues.append(("L2-BR-COUNT", f"{st['id']} SOP {len(sb_goto)}+{len(sb_act)}(act)"
                           f"+{len(sb_xref)}(xref) 分支 vs JSON {len(jb_goto)}+{len(jb_act)}"
                           f"+{len(jb_xref)} (SOP: {[x[0][:12] for x in sb]})"))
        # 2b. 目标一致性 (ACTION 型按动作短语头匹配)
        jtgts = sorted(str(t) for b in jb_goto for t in (b.get("to") or []) if t != "NEXT")
        stgts = sorted(t for _, t, _ in sb_goto)
        if len(jtgts) != len(stgts) or jtgts != stgts:
            issues.append(("L2-BR-TGT", f"{st['id']} 分支去向不一致 "
                           f"SOP={stgts} JSON={jtgts}"))
        for b in jb_act:
            head = norm(b.get("action", ""))[:10]
            if not any(head in norm(t) for _, _, t in sb_act):
                issues.append(("L2-ACT-MISS", f"{st['id']} JSON action 分支无 SOP 行: "
                               f"{b.get('action', '')[:24]}"))
        # 2c. 答案覆盖: 操作内容里的「否：…➔步骤N」型显式反侧条件须有可应答选项
        content = _clean_txt(" ".join(st["actions"]))
        neg_clauses = re.findall(r"否[：:]\s*([^。；]{0,60}?)[，。]?(?:➔|>)步骤\d+", content)
        pos_clauses = re.findall(r"(?<![未不])是[：:]\s*([^。；]{0,60}?)[，。]?(?:➔|>)步骤\d+",
                                 content)
        # 场景条件双答 (「时钟状态为X：…若告警仍存在➔N」型, 非是否句式);
        # 过滤与生成器 A2 同口径: 弹头符/纯是否/含动作观察词的误捕获
        scene_conds = re.findall(
            r"([^。；：]{2,28})[：:](?:.{0,120}?)(?:操\s*作\s*后[，,]?)?若告警仍存在"
            r"[，。]?(?:➔|>)步骤\d+", content)
        conds = [_clean_txt(c) for c, _, _ in sb if c]
        for sc in scene_conds:
            sc = re.sub(r"^[¡4u\s]+", "", sc.strip())
            if len(sc) < 4 or re.fullmatch(r"[是否]", sc) or \
                    re.search(r"修改|观察|查看|注意|检查|更换|清除|如图|见图|如下图", sc):
                continue
            sc_n = _clean_txt(sc)
            if not any(sc_n and sc_n in _clean_txt(c) for c in conds):
                issues.append(("L2-SCENE-COVERED", f"{st['id']} 场景条件「{sc[:24]}」"
                               f"无可应答选项"))
        for cl in neg_clauses:
            head = _clean_txt(cl)[:8]
            covered = any(NEG_ANS_RE.match(c) or (head and head in c) for c in conds)
            if not covered:
                issues.append(("L2-NEG-COVERED", f"{st['id']} 手册「否：{cl[:24]}…➔」"
                               f"无对应可应答选项 (现有: {[c[:14] for c in conds]})"))
        for cl in pos_clauses:
            head = _clean_txt(cl)[:8]
            covered = any(POS_ANS_RE.match(c) or (head and head in c) for c in conds)
            if not covered:
                issues.append(("L2-POS-COVERED", f"{st['id']} 手册「是：{cl[:24]}…➔」"
                               f"无对应可应答选项"))
        # 2d. 选项条件 44 字硬截断 (cond[:44] 断在词中): 条件在操作内容原文中
        #     必须能完整落位 (其后紧跟句读/箭头), 否则视为截断
        content_n = norm(" ".join(st["actions"]))
        for c, _, _ in sb:
            if len(c) < 40 or re.search(r"[。；，）)]$", c):
                continue
            if re.search(r"(仍存在|仍然存在|已消除|告警|故障|正常|一致|合理|正确|异常|消失)$", c):
                continue          # 复合条件的完整收尾 (LAG_DOWN 型), 非截断
            cn = norm(c)
            pos = content_n.find(cn)
            if pos < 0:
                # 复合条件整串不在原文 (fw 拼装): 尾词在原文中紧邻句读/箭头 = 完整收尾
                tail = cn[-10:]
                tpos = content_n.find(tail) if len(tail) >= 6 else -1
                tnext = content_n[tpos + len(tail): tpos + len(tail) + 1] if tpos >= 0 else ""
                if tnext and tnext in "。；，：:）)>":
                    continue
                issues.append(("L2-LABEL-CUT", f"{st['id']} 选项条件疑似 44 字硬截断: "
                               f"…{c[-12:]}"))
                continue
            nxt_ch = content_n[pos + len(cn): pos + len(cn) + 1]
            if nxt_ch and nxt_ch not in "。；，：:）)>":
                issues.append(("L2-LABEL-CUT", f"{st['id']} 选项条件截断于词中 "
                               f"(原文后续「{nxt_ch}」): …{c[-12:]}"))
        # 2e. risk 一致 (SOP 高危 ↔ JSON risk)
        if st["risk"] != bool(jst.get("risk")):
            issues.append(("L2-RISK-DIFF", f"{st['id']} SOP 高危={st['risk']} "
                           f"JSON risk={bool(jst.get('risk'))}"))
    # 3. 全图: END 覆盖 (有 END_OK 路径 / END_ESCALATE 或末步兜底 / NOP)
    has_ok = any(t == "END_OK" for st in sop["steps"]
                 for _, t, _ in filter(None, map(split_branch, st["branches"])))
    if g["steps"] and not has_ok:
        issues.append(("L2-NO-ENDOK", "全流程无 END_OK 出口"))
    return issues


# ╀─ L3 drawio 规范符合 ───────────────────────────────────────────────────────
_ST_SIG = [
    ("START", "ellipse;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;fontSize=13"),
    ("END_OK", "ellipse;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;fontSize=12"),
    ("END_BAD", "ellipse;whiteSpace=wrap;html=1;fillColor=#f8cecc;strokeColor=#b85450"),
    ("ACTION", "rounded=1;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;fontSize=12;"),
    ("HIGH_RISK", "rounded=1;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#b85450;strokeWidth=2"),
    ("DECISION", "rhombus;whiteSpace=wrap;html=1;fillColor=#fff2cc;strokeColor=#d6b656"),
    ("JUMP", "shape=process;whiteSpace=wrap;html=1;fillColor=#e1d5e7;strokeColor=#9673a6"),
    ("WARN", "rounded=1;whiteSpace=wrap;html=1;fillColor=#ffe6cc;strokeColor=#d79b00"),
    ("TITLE", "text;html=1;strokeColor=none;fillColor=none;align=center"),
    ("NOTE", "text;html=1;strokeColor=none;fillColor=none;align=left"),
]
_PRED_RE = re.compile(r"(是否|属于|存在|为[^了]|告警|消除|消失|一致|支持|正常|匹配|上报)")


def _style_kind(style: str):
    for kind, sig in _ST_SIG:
        if (style or "").startswith(sig):
            return kind
    return "UNKNOWN"


def load_drawio_pages():
    tree = ET.parse(_DRAWIO)
    pages = {}
    for dia in tree.getroot().iter("diagram"):
        verts, edges = [], []
        root = dia.find(".//root")
        kids = list(root) if root is not None else []
        edge_ids = {c.get("id") for c in kids if c.tag == "mxCell" and c.get("edge") == "1"}
        for c in kids:
            if c.tag == "UserObject":
                # UserObject 包装节点 (高危/链接/返回索引): label+link 在 wrapper
                mc = c.find("mxCell")
                if mc is None or mc.get("vertex") != "1":
                    continue
                verts.append({"id": c.get("id"), "style": mc.get("style") or "",
                              "value": c.get("label") or "",
                              "link": c.get("link") or ""})
            elif c.tag == "mxCell" and c.get("vertex") == "1" and c.get("id"):
                if c.get("parent") in edge_ids:
                    continue                           # 边标签子单元格
                verts.append({"id": c.get("id"), "style": c.get("style") or "",
                              "value": c.get("value") or ""})
            elif c.tag == "mxCell" and c.get("edge") == "1":
                edges.append(c)
        pages[dia.get("name")] = {"verts": verts, "edges": edges}
    return pages


def _cell_style(c) -> str:
    return c["style"]


def _cell_value(c) -> str:
    return c["value"]


def check_l3(code, g, page, sop):
    issues = []
    if page is None:
        return [("L3-NO-PAGE", f"drawio 缺页 R800-{code}-主流程")]
    verts = page["verts"]
    kinds = {}
    for c in verts:
        kinds.setdefault(_style_kind(_cell_style(c)), []).append(c)
    for c in kinds.get("UNKNOWN", []):
        issues.append(("L3-NODE-KIND", f"非规范节点样式: "
                       f"{_cell_style(c)[:40]} | {_cell_value(c)[:16]}"))
    # 单一开始节点
    n_start = len(kinds.get("START", []))
    if n_start != 1:
        issues.append(("L3-START", f"开始节点 {n_start} 个 (规范: 有且仅有 1)"))
    # 双结束出口
    if g["steps"]:
        if not kinds.get("END_OK"):
            issues.append(("L3-END-OK", "缺「处理完成」结束节点"))
        if not kinds.get("END_BAD"):
            issues.append(("L3-END-BAD", "缺「升级兜底」结束节点"))
    # 判定网关完整谓词 (规范 2.3: 禁止动作句+? / 模糊问)
    for c in kinds.get("DECISION", []):
        v = re.sub(r"<[^>]+>", "", _cell_value(c)).strip()
        if not v.endswith("?") and not v.endswith("？"):
            issues.append(("L3-DIA-NOPRED", f"判定节点非问句: {v[:24]}"))
        elif not _PRED_RE.search(v[:-1]):
            issues.append(("L3-DIA-VAGUE", f"判定节点非完整谓词: {v[:24]}"))
        if re.search(r"图\s*\d+\s*[-–]\s*\d+", v):
            issues.append(("L3-FIG-LEAK", f"节点混入图号: {v[:20]}"))
    # 高危红框与 JSON risk 一致 (按节点文本首 token 步骤号对齐)
    risk_ids = {s["id"] for s in g["steps"] if s.get("risk")}
    hr_nodes = {re.sub(r"<[^>]+>", "", _cell_value(c)).strip()[:4]
                for c in kinds.get("HIGH_RISK", [])}
    for rid in risk_ids:
        if not any(v.startswith(rid) for v in hr_nodes):
            issues.append(("L3-RISK-NORED", f"{rid} JSON risk=true 但无红框节点"))
    # 返回索引跳转节点 (对齐 OTN return_node 规范, 2026-08-28 用户要求)
    if not any("page_r800_index" in (c.get("link") or "") for c in verts):
        issues.append(("L3-NO-RETURN", "缺「返回 R800 告警索引-字母序」跳转节点"))
    # 图连通: 从开始节点 BFS, 非注释节点须全可达 (无孤岛)
    adj = {}
    for e in page["edges"]:
        s, t = e.get("source"), e.get("target")
        if s and t:
            adj.setdefault(s, set()).add(t)
    start_ids = [c.get("id") for c in kinds.get("START", [])]
    seen, stack = set(start_ids), list(start_ids)
    while stack:
        for nx in adj.get(stack.pop(), ()):
            if nx not in seen:
                seen.add(nx)
                stack.append(nx)
    for c in verts:
        if _style_kind(_cell_style(c)) in ("TITLE", "NOTE"):
            continue
        # 返回索引跳转节点是导航节点 (无边, 对齐 OTN return_node 规范), 不算孤岛
        if "page_r800_index" in (c.get("link") or ""):
            continue
        if c.get("id") not in seen:
            issues.append(("L3-ORPHAN", f"孤岛节点: "
                           f"{re.sub(r'<[^>]+>', '', _cell_value(c))[:20]}"))
    return issues


# ── L4 引擎走查 ──────────────────────────────────────────────────────────────
def check_l4(g, index):
    from sop_wizard import WizardEngine
    issues, stats = [], {"paths": 0, "END_OK": 0, "END_ESCALATE": 0,
                         "END_NOP": 0, "other": 0}
    sop_id = g["meta"]["sop_id"]
    _root = f"{sop_id}|__ROOT__"
    queue = [(None, [])]
    seen_states = set()
    n = 0
    while queue:
        cur_view, choices = queue.pop(0)
        n += 1
        if n > 4000:
            issues.append(("L4-BUDGET", "走查超预算 (状态爆炸)"))
            break
        eng = WizardEngine(g, [], index)
        ok = True
        view = None
        for ch in choices:
            try:
                view, _term = eng.answer(ch)
            except Exception as ex:
                issues.append(("L4-ENGINE", f"answer({ch!r}) 异常: {ex}"))
                ok = False
                break
        if not ok:
            continue
        try:
            view = eng.peek()
        except Exception as ex:
            issues.append(("L4-ENGINE", f"peek 异常: {ex}"))
            continue
        _term = getattr(eng.active(), "finished_term", None) if hasattr(eng, "active") \
            else eng.finished_term
        if view.get("step") is None:
            stats["paths"] += 1
            t = eng.active().finished_term if hasattr(eng, "active") else None
            t = t or eng.finished_term
            stats[t if t in stats else "other"] = stats.get(
                t if t in stats else "other", 0) + 1
            if t not in ("END_OK", "END_ESCALATE", "END_NOP"):
                issues.append(("L4-BAD-TERM", f"异常终态: {t}"))
            continue
        opts = view.get("options") or []
        if not opts:
            issues.append(("L4-DEAD-ASK", f"死卡 (0 选项) @ "
                           f"{view['step'].get('id')}"))
            continue
        st = view["step"]
        _sig = f"{sop_id}|{st.get('id')}|{st.get('group') or ''}"
        for i in range(1, len(opts) + 1):
            nxt = choices + [str(i)]
            if len(nxt) > 40:
                issues.append(("L4-TOO-DEEP", "路径超 40 步未到终态"))
                continue
            key = f"{sop_id}|{st.get('id')}|{i}"
            if key in seen_states:
                continue
            seen_states.add(key)
            queue.append((None, nxt))
    if stats["paths"] == 0:
        issues.append(("L4-NO-TERM", "无可达终态路径"))
    return issues, stats


# ══════════════════════════ 主流程 ══════════════════════════════════════════
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None)
    ap.add_argument("--json-out", default="/tmp/r800_review.json")
    ap.add_argument("--md-out", default="/tmp/r800_review.md")
    ap.add_argument("--skip-l4", action="store_true")
    args = ap.parse_args()

    data = json.loads((_ROOT / "_kb_data_r800.json").read_text(encoding="utf-8"))
    entries = {e["name"]: e for e in data["alarm_entries"]}
    pages = load_drawio_pages()
    index = None
    if not args.skip_l4:
        from sop_wizard import load_index
        index = load_index()

    want = set(args.only.split(",")) if args.only else None
    report = {}
    for code in sorted(entries):
        if want and code not in want:
            continue
        r = {"code": code, "issues": [], "stats": {}}
        # 斜杠双码条目 (HP_PLM/HP_SLM 等): 文件名一律斜杠转下划线, 再兜底逐码
        alt_codes = [code, code.replace("/", "_")] + \
            [c for c in code.split("/") if c]
        note_p = next((_NOTE_DIR / f"{c}.md" for c in alt_codes
                       if (_NOTE_DIR / f"{c}.md").exists()), None)
        sop_base = None
        for c in alt_codes:
            for cand in (f"SOP-{c}-R800.md", f"SOP-{c}.md"):
                if (_SOP_DIR / cand).exists():
                    sop_base = cand
                    break
            if sop_base:
                break
        jp = None
        for c in alt_codes:
            for cand in (f"SOP-{c}-R800.json", f"SOP-{c}.json"):
                if (_GRAPH / cand).exists():
                    jp = _GRAPH / cand
                    break
            if jp:
                break
        page_name = None
        for c in alt_codes:
            if f"R800-{c}-主流程" in pages:
                page_name = f"R800-{c}-主流程"
                break
        note = parse_note(note_p) if note_p else None
        if note is None:
            r["issues"].append(("L1-NO-NOTE", "缺笔记"))
            report[code] = r
            continue
        if sop_base is None:
            r["issues"].append(("L1-NO-SOP", "无 SOP (手册无处理步骤)"))
            report[code] = r
            continue
        sop = parse_sop(_SOP_DIR / sop_base)
        g = json.loads(jp.read_text(encoding="utf-8")) if jp else None
        if g is None:
            r["issues"].append(("L2-NO-JSON", "缺步骤图 JSON"))
            report[code] = r
            continue
        r["issues"] += check_l1(code, note, sop)
        r["issues"] += check_l2(code, sop, g)
        r["issues"] += check_l3(code, g, pages.get(page_name), sop)
        if not args.skip_l4:
            l4, stats = check_l4(g, index)
            r["issues"] += l4
            r["stats"] = stats
        report[code] = r

    # ── 汇总 ──
    by_type = {}
    n_clean = 0
    for code, r in report.items():
        if not r["issues"]:
            n_clean += 1
        for t, msg in r["issues"]:
            by_type.setdefault(t, []).append(f"{code}: {msg}")
    summary = {t: len(v) for t, v in sorted(by_type.items())}
    out = {"total": len(report), "clean": n_clean, "summary": summary,
           "by_type": by_type, "alarms": report}
    Path(args.json_out).write_text(json.dumps(out, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
    # markdown
    lines = ["# R800 逐告警四层复核报告", "",
             f"- 复核告警: {len(report)} / 干净: {n_clean} / 命中问题: "
             f"{len(report) - n_clean}", "", "## 问题分布", ""]
    for t, n in sorted(summary.items(), key=lambda kv: -kv[1]):
        lines.append(f"- **{t}**: {n}")
    lines += ["", "## 明细", ""]
    for t, items in sorted(by_type.items()):
        lines.append(f"### {t} ({len(items)})")
        lines += [f"- {i}" for i in items[:400]]
        lines.append("")
    Path(args.md_out).write_text("\n".join(lines), encoding="utf-8")
    print(f"复核 {len(report)} 告警: 干净 {n_clean}, 问题 "
          f"{sum(summary.values())} 条 / {len(summary)} 类")
    for t, n in sorted(summary.items(), key=lambda kv: -kv[1]):
        print(f"  {t}: {n}")


if __name__ == "__main__":
    main()
