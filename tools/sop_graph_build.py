#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_graph_build.py — 全量构建 SOP 步骤图 + 告警索引 (一键重建)。

输出:
  tools/sop_graph/<SOP文件名>.json   每份 SOP 的步骤图 (schema 见 sop_parser.py docstring)
  tools/sop_graph/alarm_index.json   告警代码 → SOP 步骤图 反向索引

校验: 未解析分支句 / 悬空目标 必须为 0, 否则非零退出。

用法: python3 sop_graph_build.py
"""

import json
import re
import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_SOP_DIR = _ROOT / "OTN告警性能知识库/06-告警处理流程SOP"
_OUT_DIR = _ROOT / "tools/sop_graph"

sys.path.insert(0, str(_ROOT / "tools"))
from sop_parser import parse_sop, parse_frontmatter, normalize_severity  # noqa: E402


def _expand_we(tokens):
    """「X_W/E」简写展开 (与 sop_parser.parse_frontmatter 同口径, 2026-08-28):
    单字母 E/W 段展开为前码方向尾缀 (RING_FORCE_SW_W/E → RING_FORCE_SW_W +
    RING_FORCE_SW_E), 不产生独立「E」键 —— 否则展开码无 severity, G7 超基线。"""
    out = []
    for tok in tokens:
        if re.fullmatch(r"[EWe w]", tok) and out and "_" in out[-1]:
            stem, _, suf = out[-1].rpartition("_")
            if suf in ("W", "E"):
                out.append(f"{stem}_{tok.upper()}")
                continue
        out.append(tok)
    return out


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sop-dir", default=None, help="SOP 目录 (默认 OTN 库; FonsWeaver 传其 SOP 目录)")
    ap.add_argument("--out-dir", default=None, help="输出图目录 (默认 tools/sop_graph)")
    ap.add_argument("--all", action="store_true",
                    help="全库重建: OTN 图 + FW 图 + 同库索引合并 (推荐日常入口)")
    args = ap.parse_args()
    if args.all:
        import subprocess
        fw_sop = _ROOT / "FonsWeaver告警性能知识库/06-告警处理流程SOP"
        fw_out = _ROOT / "tools/sop_graph_fw"
        ct_sop = _ROOT / "CiTRANS600告警性能知识库/06-告警处理流程SOP"
        ct_out = _ROOT / "tools/sop_graph_ct"
        r800_sop = _ROOT / "CiTRANSR800告警性能知识库/06-告警处理流程SOP"
        r800_out = _ROOT / "tools/sop_graph_r800"
        import os as _os
        _env = dict(_os.environ, SOP_GRAPH_BUILD_ALL="1")
        for label, cmd in [
            ("OTN 图构建", [sys.executable, __file__]),
            ("FW 图构建", [sys.executable, __file__, "--sop-dir", str(fw_sop), "--out-dir", str(fw_out)]),
            ("CT 图构建", [sys.executable, __file__, "--sop-dir", str(ct_sop), "--out-dir", str(ct_out)]),
            ("R800 图构建", [sys.executable, __file__, "--sop-dir", str(r800_sop), "--out-dir", str(r800_out)]),
            ("同库索引合并", [sys.executable, str(_ROOT / "tools/fw_integrate_index.py")]),
        ]:
            print(f"\n===== {label} =====", file=sys.stderr)
            subprocess.run(cmd, check=True, env=_env)
        return
    global _SOP_DIR, _OUT_DIR
    if args.sop_dir:
        _SOP_DIR = Path(args.sop_dir)
    if args.out_dir:
        _OUT_DIR = Path(args.out_dir)
    _otn_default = (_OUT_DIR.resolve() == (_ROOT / "tools/sop_graph").resolve())
    files = sorted(_SOP_DIR.glob("SOP-*.md"))
    assert files, f"未找到 SOP 文件: {_SOP_DIR}"
    _OUT_DIR.mkdir(parents=True, exist_ok=True)

    # P1: 流程图页白名单 (剔除「流程图对应」行里的节点文字, 只保留真实页名)
    is_fw = any("FonsWeaver" in p for p in _SOP_DIR.parts)
    is_ct = any("CiTRANS600" in p for p in _SOP_DIR.parts)
    is_r800 = any("CiTRANSR800" in p for p in _SOP_DIR.parts)
    if is_r800:
        r800_codes = set()
        for f in files:
            r800_codes |= set(parse_frontmatter(f.read_text(encoding="utf-8").split("\n")))
        known_pages = {"R800 使用说明", "R800 告警索引-字母序"}
        known_pages |= {f"R800-{c}-主流程" for c in r800_codes}
        known_pages |= {f"R800-{f.stem}-主流程" for f in files}
    elif is_ct:
        ct_codes = set()
        for f in files:
            ct_codes |= set(parse_frontmatter(f.read_text(encoding="utf-8").split("\n")))
        known_pages = {"CT 使用说明", "CT 告警索引-字母序"}
        known_pages |= {f"CT-{c}-主流程" for c in ct_codes}
        known_pages |= {f"CT-{f.stem}-主流程" for f in files}
    elif is_fw:
        fw_codes = set()
        for f in files:
            fw_codes |= set(parse_frontmatter(f.read_text(encoding="utf-8").split("\n")))
        known_pages = {"FW 使用说明", "FW 告警索引-字母序"}
        known_pages |= {f"FW-{c}-主流程" for c in fw_codes}
        # fw_flow_gen 无代码时按 sop_id 回退命名 (如 SOP-MON1～6 → FW-SOP-MON1～6-主流程)
        known_pages |= {f"FW-{f.stem}-主流程" for f in files}
    else:
        from flows import PAGES as _FP_PAGES  # OTN 图集注册表页名
        known_pages = {name for _, name, _ in _FP_PAGES} | {"场景入口", "告警索引-分层", "告警索引-字母序"}
    KEEP = {"fw_compare.json", "netops_operations.json",   # 非图产物, 重建不清
            "audit_report.json"}                             # 审查报告(由 sop_audit 维护)
    for old in _OUT_DIR.glob("*.json"):
        if old.name not in KEEP:
            old.unlink()

    total = {"files": 0, "steps": 0, "subflows": 0, "table_rows": 0, "branches": 0,
             "unresolved": 0, "dangling": 0, "escalate_ok": 0}
    alarm_map, sop_map = {}, {}
    # 知识库别名条目 (短名 → frontmatter 代码名)
    ALIASES = {"MMG": "ETH_MMG", "UNM": "ETH_UNM", "UNP": "ETH_UNP"}
    problems = []
    for f in files:
        g = parse_sop(f, known_pages=known_pages)
        (_OUT_DIR / (g["meta"]["sop_id"] + ".json")).write_text(
            json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
        st = g["stats"]
        total["files"] += 1
        total["steps"] += st["steps"]
        total["subflows"] += st["subflows"]
        total["table_rows"] += st["table_rows"]
        total["branches"] += st["branches"]
        total["unresolved"] += len(st["unresolved_clauses"])
        total["dangling"] += len(st["dangling_targets"])
        total["escalate_ok"] += 1 if g["escalate"]["condition"] else 0
        for c in st["unresolved_clauses"]:
            problems.append(f"{f.name}: 未解析 [{c[:60]}]")
        for d in st["dangling_targets"]:
            problems.append(f"{f.name}: 悬空 {d}")
        # 步骤 id 冲突 (步骤间重复 / 步骤∩子流程同名) → 计入硬性失败 (引擎 _goto 优先步骤, 2026-08-21)
        for cid in st.get("same_id_conflicts") or []:
            problems.append(f"{f.name}: 步骤 id 冲突 [{cid}] (重复步骤/与子流程同名, 引擎 _goto 只达其一; 改步骤或子流程 id)")
        # 步骤内同条件不同去向 → 计入硬性失败 (向导选项只显示条件, 用户无法区分, 2026-08-21)
        for amb in st.get("ambiguous_branches") or []:
            problems.append(f"{f.name}: 分支歧义 {amb} (同条件不同去向; 按原文区分条件措辞)")
        # 索引
        step_ids = [s["id"] for s in g["steps"] if s["id"].startswith("4")]
        sop_map[g["meta"]["sop_id"]] = {
            "alarms": g["meta"]["alarms"], "title": g["meta"]["title"],
            "flow_pages": g["meta"]["flow_pages"],
            "first_step": step_ids[0] if step_ids else None,
            "steps": st["steps"], "entry_routing": g["entry"]["routing"],
        }
        for a in g["meta"]["alarms"]:
            alarm_map.setdefault(a, []).append(g["meta"]["sop_id"])
    for alias, target in ALIASES.items():
        if target in alarm_map and alias not in alarm_map:
            alarm_map[alias] = list(alarm_map[target])

    # P1: 告警级别受控词表 (知识库笔记 frontmatter 为权威; SOP frontmatter 缺失时回退此处)
    _vault_name = ("FonsWeaver告警性能知识库" if is_fw else
                   "CiTRANSR800告警性能知识库" if is_r800 else
                   "CiTRANS600告警性能知识库" if is_ct else
                   "OTN告警性能知识库")
    note_dir = _ROOT / _vault_name / "02-告警处理"
    severity_map = {}
    if note_dir.is_dir():
        for p in note_dir.glob("*.md"):
            head = p.read_text(encoding="utf-8")[:400]
            m = re.search(r"^告警级别:\s*(.+)$", head, re.M)
            if not m:
                continue
            lv = normalize_severity(m.group(1).strip())
            keys = [p.stem]
            nm = re.search(r"^名称:\s*(.+)$", head, re.M)
            if nm:  # 合并/变体笔记 (如 OTN_LOF/OTU_LOF) 名称按斜杠展开覆盖每个代码
                keys += _expand_we([k.strip() for k in nm.group(1).split("/") if k.strip()])
            for k in keys:
                severity_map.setdefault(k, lv)

    # P1: 归一键 → 原始键 预计算查找表 (sop_wizard.lookup O(1) 快路径)
    lookup_map = {}
    for k in alarm_map:
        lookup_map.setdefault(k.upper().replace("_", ""), []).append(k)

    # 笔记名 → 告警名 映射 (02-告警处理 笔记 frontmatter「名称」字段; 供 to_sop 跨SOP引用归一)
    # 2026-08-21 修正: 原硬编码 OTN 目录 —— FW 构建时误读 328 个 OTN 笔记且 FW 自身
    # 笔记不进 note_map, FW SOP 全文双链无法归一到 FW 告警名 (relations 数据弱化)
    note_map = {}
    for p in note_dir.glob("*.md"):
        m = re.search(r"^名称:\s*(.+)$", p.read_text(encoding="utf-8")[:200], re.M)
        if m:
            note_map[p.stem] = m.group(1).strip()

    # 告警 → 伴随告警集 (SOP 全文双链, 经笔记名归一; 方案C根因评分的关联数据)
    relations = {}
    alarm_to_sop = {}
    for sop_id, meta in sop_map.items():
        for a in meta["alarms"]:
            alarm_to_sop[a] = sop_id
    for f in files:
        txt = f.read_text(encoding="utf-8")
        links = set(re.findall(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]", txt))
        related = []
        for l in links:
            name = note_map.get(l, l)
            if name in alarm_to_sop:
                related.append(name)
        for a in (sop_map.get(f.stem) or {}).get("alarms", []):   # 复用已解析 meta, 不回读自身产物
            if a in alarm_to_sop:
                relations[a] = {"sop": alarm_to_sop[a],
                                "related": sorted(x for x in set(related) if x != a)}

    # 中文名 → 告警代码 (SOP title 变体; 供自然语言按告警全称/简称提取, 如「ODU帧丢失告警」→ ODU_LOF)
    #   names.full : 代码 → [全名变体] (去空格/按/拆分/去「告警」后缀, 精确优先)
    #   names.short: 中文共享短词 → [代码] (title 去掉字母数字后剩余, 如「帧丢失」; 仅全名无命中时兜底)
    # 段↔告警对应: 段数==告警数时按序 zip (如「主时钟失效 / 备用时钟失效」), 否则族 SOP 全体分配
    #   (同族扩展可接受, 跨族误报靠变体最短长度≥3 过滤, 如「过高」残段不参与 full)
    names_full, names_short = {}, {}
    for _sop_id, meta in sop_map.items():
        segs = [s for s in meta["title"].split("/") if s.strip()]
        al = meta["alarms"]
        pairs = list(zip(segs, al)) if len(segs) == len(al) and al \
            else [(s, a) for s in segs for a in al]
        for seg, a in pairs:
            norm = re.sub(r"[\s\u3000]+", "", seg)
            if not norm:
                continue
            variants = {norm}
            if norm.endswith("告警"):
                variants.add(norm[:-2])
            if norm.endswith("告警处理"):
                variants.add(norm[:-4])
            variants = {v for v in variants if len(v) >= 3}
            if variants:
                names_full.setdefault(a, set()).update(variants)
            cn = re.sub(r"[A-Za-z0-9]+", "", seg)
            cn = cn.replace(" ", "").rstrip("告警处理").rstrip("告警")
            if len(cn) >= 3:
                names_short.setdefault(cn, set()).add(a)
    names_full = {k: sorted(v) for k, v in names_full.items()}
    names_short = {k: sorted(v) for k, v in names_short.items()}

    (_OUT_DIR / "alarm_index.json").write_text(json.dumps(
        {"alarms": alarm_map, "sops": sop_map, "notes": note_map,
         "relations": relations,
         "names": {"full": names_full, "short": names_short},
         "lookup": lookup_map, "severity": severity_map,
         "coverage": {"alarm_codes": len(alarm_map), "sops": len(sop_map)}},
        ensure_ascii=False, indent=1), encoding="utf-8")

    # P1: 本库规模统计 (确定性; fw_integrate_index 合并为 tools/sop_graph/stats.json)
    (_OUT_DIR / "stats.json").write_text(json.dumps({
        "files": total["files"], "steps": total["steps"], "subflows": total["subflows"],
        "table_rows": total["table_rows"], "branches": total["branches"],
        "unresolved": total["unresolved"], "dangling": total["dangling"],
        "escalate_ok": total["escalate_ok"],
        "alarm_codes": len(alarm_map), "sops": len(sop_map),
        "severity_covered": len([c for c in alarm_map if c in severity_map]),
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    # 指纹速查 (flows/fingerprint.py ROWS, 29 条组合指纹) → 结构化 JSON
    from flows import fingerprint as fp_mod
    from flows import PAGES as FP_PAGES
    page_names = {k: n for k, n, _ in FP_PAGES}
    TOKEN_RE = re.compile(r"[A-Z][A-Z0-9_/·]{2,}")

    def expand_token(t):
        """RS_ES·SES·UAS_LIMIT 类简写 → [RS_ES_LIMIT, RS_SES_LIMIT, RS_UAS_LIMIT]."""
        if "·" not in t:
            return [t]
        head, tail = t.split("·")[0], t.split("·")[-1]
        fam = head.rsplit("_", 1)[0] + "_" if "_" in head else ""
        suf = tail[tail.index("_"):] if "_" in tail else ""
        codes = [head[len(fam):]] + t.split("·")[1:-1] + [tail[:len(tail) - len(suf)]]
        out = [fam + c + suf for c in codes]
        return out or [t]

    fingerprints = []
    for biz, items in fp_mod.ROWS:
        for cust, trib, line, fix, keys in items:
            entry = {"biz": biz.split(" ")[0], "cust": [], "trib": [], "line": [],
                     "fix": fix, "pages": [page_names.get(k, k) for k in keys]}
            for pos, cell in (("cust", cust), ("trib", trib or ""), ("line", line)):
                for t in TOKEN_RE.findall(cell or ""):
                    for seg in t.split("/"):
                        for v in expand_token(seg):
                            entry[pos].append(v)
            fingerprints.append(entry)
    (_OUT_DIR / "fingerprints.json").write_text(json.dumps(
        {"entries": fingerprints, "count": len(fingerprints)},
        ensure_ascii=False, indent=1), encoding="utf-8")

    print(json.dumps(total, ensure_ascii=False))
    if problems:
        print("\n".join(problems[:30]))
        print(f"...共 {len(problems)} 个问题")
        sys.exit(1)
    print("校验通过: 未解析 0 / 悬空 0")

    # 合并索引守卫 (2026-08-29 走查事故固化, 置于全部本库产出写回之后): OTN 默认
    # 输出目录即合并索引所在 (tools/sop_graph/{alarm_index,stats}.json), 单库构建
    # 会把合并索引/合并统计覆盖成本库扁平值 (692告警/1054SOP → 218/218, 并行会话
    # 当日两次踩坑: audit 只审 218 SOP / unittest diagnose 断言失败)。此处断言
    # 合并覆盖, 缺失即自动重跑同库索引合并恢复 (恢复后 OTN 本库扁平值由合并包裹
    # 的 otn 子块承载, fw_integrate_index 读取兼容)。
    if _otn_default and os.environ.get("SOP_GRAPH_BUILD_ALL") != "1":
        # --all 流程内跳过恢复: --all 末步的 fw_integrate 会用四库扁平索引重建合并;
        # 若此处恢复, 合并结果会写回 OTN 输入槽, 最终合并把 1054 当 OTN 扁平值
        # 吞入 (OTN 1054/同码 500 放大, 2026-08-29 ILS 改造实测)。恢复仅供单库日常构建。
        import subprocess as _sp
        chk = _sp.run([sys.executable, str(_ROOT / "tools/check_merged_index.py")])
        if chk.returncode != 0:
            print("\n⚠ 合并索引被本库构建覆盖, 自动重跑同库索引合并恢复 …", file=sys.stderr)
            _sp.run([sys.executable, str(_ROOT / "tools/fw_integrate_index.py")], check=True)
            chk2 = _sp.run([sys.executable, str(_ROOT / "tools/check_merged_index.py")])
            if chk2.returncode != 0:
                sys.exit("✗ 合并索引恢复失败 —— 手动运行 python3 tools/sop_graph_build.py --all")


if __name__ == "__main__":
    main()
