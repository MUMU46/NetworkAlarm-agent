#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_netops_extract.py — 网管操作归拢提取 (只读)。

从全部 SOP 步骤图中提取所有涉及【网管】的操作, 归一化原文并分类归纳,
输出 (按 --graph-dir 对应目录, OTN/FW 各一套):
  docs/网管接口需求清单.md                人读清单 (能力归拢 + 详细明细)
  tools/sop_graph/netops_operations.json  结构化数据 (供后续网管接口对接)
  FW 侧: docs/网管接口需求清单-FW.md + tools/sop_graph_fw/netops_operations.json

提取规则 (防编造: 只取原文有的操作, 菜单/操作名照抄原文, 不臆造):
  - 步骤 position 含「网管」, 或其 actions 行内含【网管】标记
  - 跳过分支/判断描述行 (- **消除** → …)、空行、标签行
  - 行内【网管】标记剥离, 加粗 ** 与 [原文 N] 引用去除后归一

用法:
  python3 tools/sop_netops_extract.py                       # OTN (tools/sop_graph)
  python3 tools/sop_netops_extract.py --graph-dir tools/sop_graph_fw   # FonsWeaver
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_GRAPH = _ROOT / "tools/sop_graph"
_SOP_DIR = _ROOT / "OTN告警性能知识库/06-告警处理流程SOP"

# 分支/判断描述行: - **消除** → 进入第 6 节 / - **仍存在** → …
_BRANCH_RE = re.compile(r"^\s*-\s*\*\*.*?→")
_LABEL_RE = re.compile(r"^\s*-\s*(操作位置|操作内容|判断标准|分支|高危提示|对应流程图|适用|流程)")
_REF_RE = re.compile(r"`\[[^`]*\]`")          # [原文 N] / [原文 步骤N]
_MARK_RE = re.compile(r"【网管[^】]*】")        # 【网管】/【网管+下站】 标记
_BOLD_RE = re.compile(r"\*\*|\*")

# 操作分类 (动词关键词, 顺序即优先级; 分类仅供归纳, 原文保留)
CATS = [
    ("验证/观察", ["回检", "刷新", "等待告警", "持续观察", "观察", "确认消除", "核实", "确认告警已消除"]),
    ("查询/查看", ["查询", "查看", "检查", "核对", "确认", "获取", "了解", "读取", "检索", "分析", "判断", "定位", "进入"]),
    ("配置修改", ["修改", "设置", "配置", "调整", "更改", "下发", "使能", "启用", "关闭", "取消", "恢复", "对齐", "调节"]),
    ("命令下发/控制", ["倒换", "环回", "复位", "重启", "切换", "主备", "插拔", "激光器", "发送", "测试", "清除"]),
]
DEFAULT_CAT = "其他"

_TABLE_RE = re.compile(r"^\s*\|")
_NO_RE = re.compile(r"^[\s\d\-.、()（）]+")
_WATCH_RE = re.compile(r"观察.*是否(消失|消除|恢复|复发|仍在|存在)")
# 尾部跳转引用: 「，➔步骤3」/「，→ 结束」 (FW 原文 PDF 换行残留)
_JUMP_TAIL_RE = re.compile(r"[，,。;；]?\s*[➔→➜]\s*(步骤\s*[\dA-Za-z\-]+|结束|第\s*\d+\s*节).*$")
# 悬垂条件: 跳转剥离后句尾残留的「，若告警仍存在」(结论已随跳转剥离, 条件悬空无意义)
_DANGLING_IF_RE = re.compile(r"[，,；;]\s*(若|如果)[^，。;；]{0,30}$")
# 中文间空格: PDF 换行残留 (「信 毽」类), 仅压 CJK-CJK 之间的空格不动英文
_CJK_SPACE_RE = re.compile(r"(?<=[\u4e00-\u9fff，。；：、])\s+(?=[\u4e00-\u9fff，。；：、])")

MIN_LEN = 5   # 过短条目无网管语义

# 告警查询: 查询/查看/观察/确认 的对象是告警本身 (是否消除/告警信息/告警定位等)
# 排除「告警机盘/告警端口/告警光口」修饰硬件的配置/性能查询
_ALARM_Q = [
    re.compile(r"告警是否(消失|消除|恢复|仍在|存在|出现)"),
    re.compile(r"(查看|查询|观察|确认|核实)\S{0,12}(当前告警|告警(信息|记录|清单|列表|状态))"),
    re.compile(r"(进入|确认|定位).{0,16}(告警所在|产生该告警|上报告警|告警的)"),
    re.compile(r"(是否有|是否存在|是否出现|是否产生|是否上报).{0,10}(再生段)?告警"),
    re.compile(r"查询.*告警(信息|是否|消除|消失|状态)"),
]


def classify(text):
    if any(r.search(text) for r in _ALARM_Q):
        return "告警查询"
    if _WATCH_RE.search(text):
        return "验证/观察"
    for cat, kws in CATS:
        if any(k in text for k in kws):
            return cat
    return DEFAULT_CAT


# 判断语义句 (2026-09-14 §10.0 批次一 1.3): 现象分流/组合判定/伴随推断 —— 是 SOP 判断
# 语义而非网管接口能力, 归入判断域; 能力聚拢时排除, detail 保留 cat 标签供判定规则表取材
_JUDGE_RE = re.compile(r"现象\s*\d|判定为|根据告警组合|告警组合|常伴")


def is_judgment_line(t):
    return bool(_JUDGE_RE.search(t))


def cat_of(t):
    return "判断语义" if is_judgment_line(t) else classify(t)


def norm_op(text):
    """归一化操作文本: 剥标记/引用/加粗/序号/表格/尾部跳转, 压空白。"""
    t = _MARK_RE.sub("", text)
    t = _REF_RE.sub("", t)
    t = _BOLD_RE.sub("", t)
    t = _NO_RE.sub("", t)
    t = _JUMP_TAIL_RE.sub("", t)
    t = _DANGLING_IF_RE.sub("", t)
    t = t.strip().strip("：:。,， ").strip()
    t = _CJK_SPACE_RE.sub("", t)
    t = re.sub(r"\s+", " ", t)
    return t


def is_netop_line(line):
    """是否网管操作行: 含【网管】标记, 或行内标【下站】则非网管。"""
    if _BRANCH_RE.match(line) or _LABEL_RE.match(line) or _TABLE_RE.match(line):
        return False
    if "【下站" in line and "【网管" not in line:
        return False
    return "【网管" in line


def is_netop_text(t):
    if not t or len(t) < MIN_LEN or _TABLE_RE.match(t) or "|" in t:
        return False
    if t.startswith("原文") or t.startswith("见 "):   # 注释/引用说明行
        return False
    return True


def collect(graph):
    ops = []          # {sop, step, title, text, cat}
    n_step = n_sub = 0
    for p in sorted(graph.glob("SOP-*.json")):
        g = json.loads(p.read_text(encoding="utf-8"))
        sop_id = g["meta"]["sop_id"]
        alarm = "/".join(g["meta"]["alarms"])
        n_step += len(g.get("steps", []))
        n_sub += len(g.get("subflows") or {})
        # 步骤
        for st in g.get("steps", []):
            pos = "".join(st.get("position") or [])
            for a in (st.get("actions") or []):
                line = str(a)
                if not line.strip():
                    continue
                if "【网管" in line:
                    if not is_netop_line(line):
                        continue
                    t = norm_op(line)
                    if is_netop_text(t):
                        ops.append({"sop": sop_id, "alarm": alarm, "step": st["id"],
                                    "title": st["title"], "text": t,
                                    "cat": cat_of(t)})
                elif "网管" in pos and "【下站" not in line:
                    # 步骤位置含网管但行内无标记: 视为网管操作 (保守提取)
                    t = norm_op(line)
                    if is_netop_text(t) and not _BRANCH_RE.match(line):
                        ops.append({"sop": sop_id, "alarm": alarm, "step": st["id"],
                                    "title": st["title"], "text": t,
                                    "cat": cat_of(t)})
        # 子流程行
        for sid, sub in (g.get("subflows") or {}).items():
            pos = "".join(sub.get("position") or [])
            for row in sub.get("rows", []):
                act = str(row.get("action") or "")
                if "【网管" in act:
                    t = norm_op(act)
                    if is_netop_text(t):
                        ops.append({"sop": sop_id, "alarm": alarm, "step": f"{sid}#{row.get('no') or ''}",
                                    "title": sub["title"], "text": t, "cat": cat_of(t)})
                elif "网管" in pos and act.strip() and "【下站" not in act:
                    t = norm_op(act)
                    if is_netop_text(t):
                        ops.append({"sop": sop_id, "alarm": alarm, "step": f"{sid}#{row.get('no') or ''}",
                                    "title": sub["title"], "text": t, "cat": cat_of(t)})
    return ops, len(list(graph.glob("SOP-*.json"))), n_step, n_sub


def dedup_key(op):
    """去重键: 操作文本去具体告警名/步骤号后 (同一网管能力不同告警复用)。"""
    t = re.sub(r"[A-Z0-9_]{3,}", "X", op["text"])   # 告警代码→X
    t = re.sub(r"\d+", "N", t)
    return t


def main():
    ap = argparse.ArgumentParser(description="网管操作归拢提取 (OTN/FW 步骤图)")
    ap.add_argument("--graph-dir", default=None,
                    help="步骤图目录 (默认 tools/sop_graph; FW 用 tools/sop_graph_fw)")
    args = ap.parse_args()
    graph = Path(args.graph_dir).resolve() if args.graph_dir else _GRAPH
    if not graph.is_dir():
        sys.exit(f"步骤图目录不存在: {graph}")
    tag = ("FW" if graph.name.endswith("_fw")
           else "CT" if graph.name.endswith("_ct")
           else "R800" if graph.name.endswith("_r800") else "OTN")   # 四库 (2026-08-28)

    ops, n_sop, n_step, n_sub = collect(graph)
    print(f"[{tag}] 提取网管操作条目: {len(ops)} (涉及 SOP {len({o['sop'] for o in ops})} 份)")

    # 能力归拢: 去重 (按文本归一) + 频次 + 涉及告警; 判断语义句不入能力清单 (判断域)
    cap = {}
    for o in ops:
        if o["cat"] == "判断语义":
            continue
        k = dedup_key(o)
        c = cap.setdefault(k, {"count": 0, "cats": Counter(), "sops": set(),
                               "alarms": set(), "sample": o["text"], "steps": []})
        c["count"] += 1
        c["cats"][o["cat"]] += 1
        c["sops"].add(o["sop"])
        c["alarms"].add(o["alarm"])
        if len(c["steps"]) < 3:
            c["steps"].append(f"{o['sop'].split('-')[1]}:{o['step']}")
    caps = sorted(cap.values(), key=lambda c: -c["count"])

    # 结构化输出
    out = {
        "_meta": {"source": f"{n_sop} SOP 步骤图", "tag": tag,
                  "extracted": len(ops), "sops": len({o['sop'] for o in ops}),
                  "capabilities": len(caps),
                  "judgment": sum(1 for o in ops if o["cat"] == "判断语义")},
        "capabilities": [
            {"text": c["sample"], "cat": c["cats"].most_common(1)[0][0],
             "count": c["count"], "sops": len(c["sops"]),
             "alarms": sorted(c["alarms"])[:8],
             "steps": c["steps"]} for c in caps],
        "detail": ops,
    }
    (graph / "netops_operations.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    # 人读清单
    _LIB_NAME = {"OTN": "OTN", "FW": "FonsWeaver", "CT": "CiTRANS600", "R800": "CiTRANSR800"}
    _MD_NAME = {"OTN": "docs/网管接口需求清单.md",
                "FW": "docs/网管接口需求清单-FW.md",
                "CT": "docs/网管接口需求清单-CT.md",
                "R800": "docs/网管接口需求清单-R800.md"}
    md_path = _ROOT / _MD_NAME[tag]
    lib = _LIB_NAME[tag]
    L = []
    L.append(f"# 网管接口需求清单（{lib}，从 SOP 归拢）\n")
    L.append(f"> 来源：{lib} {n_sop} 份 SOP 步骤图（{n_step} 步骤 + {n_sub} 子流程）自动提取（`tools/sop_netops_extract.py`）\n")
    L.append(f"> 提取：**{len(ops)}** 条网管操作条目，去重归拢为 **{len(caps)}** 项网管能力，涉及 **{len({o['sop'] for o in ops})}** 份 SOP\n")
    L.append("> 说明：操作名/菜单路径均照抄 SOP 原文（防编造）；同能力不同告警去重合并；分类供归拢参考。\n")
    L.append("---\n")
    cat_order = ["告警查询", "查询/查看", "配置修改", "命令下发/控制", "验证/观察", "其他"]
    for cat in cat_order:
        items = [c for c in caps if c["cats"].most_common(1)[0][0] == cat]
        if not items:
            continue
        L.append(f"\n## {cat}（{len(items)} 项能力）\n")
        L.append("| # | 网管操作（原文归一） | 频次 | 涉及 SOP | 示例告警 | 来源步骤 |")
        L.append("|---|----------------------|-----|---------|---------|---------|")
        for i, c in enumerate(items, 1):
            L.append(f"| {i} | {c['sample'][:56]} | {c['count']} | {len(c['sops'])} | "
                     f"{'、'.join(sorted(c['alarms'])[:3])} | {c['steps'][0]} |")
    L.append("\n---\n")
    L.append("## 接口分组建议（按能力归拢）\n")
    L.append("> 以下按操作类型归纳接口分组；每组列出高频能力样例（原文归一），接口设计时可按组规划北向能力。\n")
    GROUP = [
        ("告警查询", ["查询", "查看", "观察", "确认消除", "进入网管系统查看告警", "当前告警", "告警是否"]),
        ("性能查询", ["光功率", "误码", "BER", "性能", "趋势", "历史"]),
        ("配置查询", ["配置", "门限", "业务类型", "FEC", "交叉", "维护信号", "协商模式", "交叉盘在位"]),
        ("配置修改", ["修改", "设置", "调整", "更改", "下发", "对齐", "插入", "取消插入", "使能"]),
        ("命令下发/控制", ["倒换", "环回", "主备切换", "复位", "激光器", "切换", "测试", "清除告警"]),
    ]
    for gname, kws in GROUP:
        items = [c for c in caps if any(k in c["sample"] for k in kws)]
        if not items:
            continue
        L.append(f"\n### {gname}（{len(items)} 项能力，合计 {sum(c['count'] for c in items)} 次引用）\n")
        L.append("| 网管操作（原文归一） | 频次 | 示例告警 |")
        L.append("|----------------------|-----|---------|")
        for c in items[:8]:
            L.append(f"| {c['sample'][:64]} | {c['count']} | {'、'.join(sorted(c['alarms'])[:2])} |")
        L.append("")
    L.append("\n---\n")
    L.append("## 明细（按 SOP 分组，前 120 条样例）\n")
    L.append("| 告警 | 步骤 | 操作（原文归一） | 分类 |")
    L.append("|------|------|----------------|------|")
    seen = set()
    shown = 0
    for o in ops:
        key = (o["sop"], o["step"], o["text"])
        if key in seen:
            continue
        seen.add(key)
        L.append(f"| {o['alarm']} | {o['step']} | {o['text'][:80]} | {o['cat']} |")
        shown += 1
        if shown >= 120:
            L.append("| … | … | （完整见 netops_operations.json） | |")
            break
    md_path.write_text("\n".join(L), encoding="utf-8")

    print(f"能力项: {len(caps)}")
    for c in caps[:15]:
        print(f"  [{c['cats'].most_common(1)[0][0]}] ×{c['count']:3} {c['sample'][:52]}")
    print(f"\n清单已写入: {md_path.relative_to(_ROOT)}")
    print(f"数据已写入: {(graph / 'netops_operations.json').relative_to(_ROOT)}")


if __name__ == "__main__":
    main()
