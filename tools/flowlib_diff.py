#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
flowlib_diff.py — 比对 drawio 文件与 py 生成预期, 报告"手动改动" (只读, 不改任何文件)。

用途(方案 D): 在重生成/sync 之前, 让用户清楚知道 drawio 里哪些页、哪些节点被手动改过,
避免无感知覆盖。也是 sync 工具(方案 A)的核心引擎。

匹配机制:
  - 顶点(cell): 按 cell id 匹配。py 生成的 id = <pagekey>_<序号>(由 Page.nid() 按调用顺序分配);
    drawio 里同名 id = 上次从 py 生成时的同一节点。
    id 两边都有 → 比较坐标/文字/样式/link/attrs; 仅 drawio 有 → 用户新增; 仅 py 有 → 用户删除。
  - 边(edge): 按 (source_id, target_id) 端点对匹配(比按 edge id 稳定)。
  - 索引页(告警索引-分层/字母序)自动重建, 不纳入 diff。

用法:
  python3 flowlib_diff.py              # 全量扫描, 报告所有有改动的页
  python3 flowlib_diff.py <页key>      # 只看指定页(详细)
  python3 flowlib_diff.py --all        # 列出全部页(含无改动的)
退出码: 有改动=1, 无改动=0 (便于脚本判断)
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# 项目根目录加入 sys.path (tools/ 下运行也能 import flowlib / flows)
_TOOLS_DIR = Path(__file__).resolve().parent   # tools/ (含 flowlib.py + flows/)
_PROJ_ROOT = _TOOLS_DIR.parent
for _p in (str(_TOOLS_DIR), str(_PROJ_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import gen_flow_library as G  # 注入 PAGE_IDS/PAGE_NAMES 到 flowlib
from flows import PAGES

# 注入公共子流程调用方 (公共页返回区由 CALLERS 生成, 与 gen 保持一致)
import flows.public as _pub
_pub.CALLERS = G.collect_public_callers()

DRAWIO = _PROJ_ROOT / "OTN告警性能知识库/05-流程图/告警处理流程图集.drawio"
INDEX_IDS = {"page_index", "page_index_alpha", "page_scene_index"}  # 自动重建页, 不纳入 diff
COORD_TOL = 1.0  # 坐标差 < 此值视为未变 (px)


# ============================================================
# cell 解析 (兼容 UserObject 包装 与 独立 mxCell 两种形式)
# ============================================================
def parse_cells(diag):
    """从 <diagram> 解析顶点与边。
    返回 (verts, edges):
      verts: {id: {text, style, x, y, w, h, link, attrs}}
      edges: {(src_id, tgt_id): {label, style, points}}
    """
    # 建 mxCell -> 父 UserObject 映射 (拿 label/link/attrs/id)
    uo_of = {}
    for uo in diag.findall(".//UserObject"):
        for mc in uo.findall("mxCell"):
            uo_of[id(mc)] = uo

    verts = {}
    edges = {}

    # 先收集 edgeLabel 虚拟节点 (独立边标签): {边id: 标签文字}
    edge_label_of = {}
    for mc in diag.findall(".//mxCell[@vertex]"):
        if (mc.get("style") or "").startswith("edgeLabel;"):
            parent = mc.get("parent")
            if parent:
                edge_label_of[parent] = mc.get("value") or ""

    for mc in diag.findall(".//mxCell"):
        if mc.get("vertex") == "1":
            # 忽略 edgeLabel 虚拟节点 (边标签, 不是真顶点; 已在上面收集)
            if (mc.get("style") or "").startswith("edgeLabel;"):
                continue
            g = mc.find("mxGeometry")
            if g is None:
                continue
            uo = uo_of.get(id(mc))
            cid = mc.get("id") or (uo.get("id") if uo is not None else None)
            if cid is None:
                continue
            text = (uo.get("label") if uo is not None else None) or mc.get("value") or ""
            attrs = {}
            if uo is not None:
                for k, v in uo.attrib.items():
                    if k not in ("label", "link", "id"):
                        attrs[k] = v
            link = (uo.get("link") if uo is not None else None) or mc.get("link")
            verts[cid] = {
                "text": text,
                "style": mc.get("style", ""),
                "x": float(g.get("x", 0)), "y": float(g.get("y", 0)),
                "w": float(g.get("width", 0)), "h": float(g.get("height", 0)),
                "link": link, "attrs": attrs,
            }
        elif mc.get("edge") == "1":
            s, t = mc.get("source"), mc.get("target")
            if not s or not t:
                continue
            pts = []
            arr = mc.find(".//mxGeometry/Array")
            if arr is not None:
                for pt in arr.findall("mxPoint"):
                    pts.append((float(pt.get("x", 0)), float(pt.get("y", 0))))
            # 标签: 边自身 value 优先; 无则取独立 edgeLabel 节点(parent 指向本边)
            label = mc.get("value", "") or edge_label_of.get(mc.get("id"), "")
            edges[(s, t)] = {
                "label": label,
                "style": mc.get("style", ""),
                "points": tuple(pts),
            }
    return verts, edges


def _style_role(style):
    """从 style 串推断节点角色名 (用于报告)。"""
    s = style or ""
    if "shape=process" in s or "fillColor=#e1d5e7" in s:
        return "JUMP"
    if "rhombus" in s:
        return "DECISION"
    if "ellipse" in s and "fillColor=#f8cecc" in s:
        return "END_BAD"
    if "ellipse" in s and "fillColor=#d5e8d4" in s:
        return "END/START"
    if "strokeColor=#b85450" in s and "strokeWidth=2" in s:
        return "HIGH_RISK"
    if "fillColor=#dae8fc" in s:
        return "ACTION"
    if "fillColor=#ffe6cc" in s:
        return "WARN"
    if "text;" in s and "strokeColor=none" in s:
        return "TEXT"
    return "?"


def _id_sort_key(cid):
    """排序: 按 pagekey + 数字后缀。'otu_main_12' -> ('otu_main', 12)。"""
    parts = cid.rsplit("_", 1)
    if len(parts) == 2 and parts[1].isdigit():
        return (parts[0], int(parts[1]))
    return (cid, 0)


# ============================================================
# 单页 diff
# ============================================================
def diff_page(name, builder, actual_diag):
    """比对 py 预期(builder 重建) 与 drawio 实际页, 返回 (changes, counts)。
    changes: [(类型, 描述), ...]; counts: {类型: 数量}。"""
    expected = builder().build()
    ev, ee = parse_cells(expected)
    av, ae = parse_cells(actual_diag)

    changes = []

    # ---- 顶点 ----
    all_v = sorted(set(ev) | set(av), key=_id_sort_key)
    for cid in all_v:
        if cid in ev and cid in av:
            e, a = ev[cid], av[cid]
            txt = (e["text"] or "").replace("\n", "↵")[:20]
            # 坐标
            moved = []
            for k, lbl in (("x", "x"), ("y", "y"), ("w", "w"), ("h", "h")):
                if abs(e[k] - a[k]) > COORD_TOL:
                    moved.append(f"{lbl}:{e[k]:.0f}→{a[k]:.0f}")
            if moved:
                changes.append(("坐标", f"{cid} '{txt}'  {' '.join(moved)}"))
            # 文字
            if (e["text"] or "") != (a["text"] or ""):
                ot = (e["text"] or "").replace("\n", "↵")
                nt = (a["text"] or "").replace("\n", "↵")
                # 头部相同(截断会看不到差异)时显示尾部
                if ot[:24] == nt[:24]:
                    ot, nt = "..." + ot[-20:], "..." + nt[-20:]
                else:
                    ot, nt = ot[:24], nt[:24]
                changes.append(("文字", f"{cid}  '{ot}' → '{nt}'"))
            # 样式 (需人工确认, 不自动改)
            if e["style"] != a["style"]:
                changes.append(("样式(需人工)", f"{cid} [{_style_role(e['style'])}→{_style_role(a['style'])}]  "
                                  f"py:{e['style'][:30]}...  drawio:{a['style'][:30]}..."))
            # link
            if (e["link"] or "") != (a["link"] or ""):
                changes.append(("link", f"{cid}  {e['link']} → {a['link']}"))
            # attrs (risk_level 等)
            if e["attrs"] != a["attrs"]:
                changes.append(("属性", f"{cid}  {e['attrs']} → {a['attrs']}"))
        elif cid in av:
            a = av[cid]
            txt = (a["text"] or "").replace("\n", "↵")[:24]
            changes.append(("新增节点", f"{cid} [{_style_role(a['style'])}]  '{txt}'"))
        else:
            e = ev[cid]
            txt = (e["text"] or "").replace("\n", "↵")[:24]
            changes.append(("删除节点", f"{cid} [{_style_role(e['style'])}]  '{txt}'"))

    # ---- 边 (按端点对) ----
    all_e = sorted(set(ee) | set(ae), key=lambda p: (_id_sort_key(p[0]), _id_sort_key(p[1])))
    for pair in all_e:
        s, t = pair
        if pair in ee and pair in ae:
            e, a = ee[pair], ae[pair]
            diffs = []
            if (e["label"] or "") != (a["label"] or ""):
                diffs.append(f"标签'{e['label']}'→'{a['label']}'")
            if e["style"] != a["style"]:
                diffs.append("样式/锚点变")
            if e["points"] != a["points"]:
                diffs.append(f"waypoint变 ({len(e['points'])}→{len(a['points'])}点)")
            if diffs:
                ss = s.rsplit("_", 1)[-1]
                tt = t.rsplit("_", 1)[-1]
                changes.append(("边改", f"{ss}→{tt}  {' '.join(diffs)}"))
        elif pair in ae:
            a = ae[pair]
            changes.append(("新增边", f"{s.rsplit('_',1)[-1]}→{t.rsplit('_',1)[-1]}  '{a['label']}'"))
        else:
            e = ee[pair]
            changes.append(("删除边", f"{s.rsplit('_',1)[-1]}→{t.rsplit('_',1)[-1]}  '{e['label']}'"))

    counts = {}
    for typ, _ in changes:
        counts[typ] = counts.get(typ, 0) + 1
    return changes, counts


# ============================================================
# 主流程
# ============================================================
def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    show_all = "--all" in sys.argv
    # --file <path>: 指定 drawio 文件 (测试用, 默认主文件)
    file_override = None
    if "--file" in sys.argv:
        fi = sys.argv.index("--file")
        file_override = sys.argv[fi + 1] if fi + 1 < len(sys.argv) else None
        args = [a for a in args if a != file_override]
    drawio_path = Path(file_override) if file_override else DRAWIO
    single = args[0] if args else None

    if not drawio_path.exists():
        print(f"✗ drawio 文件不存在: {drawio_path}")
        return 2

    tree = ET.parse(drawio_path)
    actual = {d.get("id"): d for d in tree.getroot().findall("diagram")}

    # 决定扫描哪些页
    pages = []
    missing = []
    for key, name, fn in PAGES:
        did = G.PAGE_IDS.get(key)
        if did in INDEX_IDS:
            continue
        if did not in actual:
            missing.append(name)
            continue
        pages.append((key, name, fn, did))

    print("flowlib_diff — 比对 drawio 与 py 生成预期 (只读)")
    print(f"drawio: {drawio_path}")
    if missing:
        print(f"⚠ drawio 缺失页面(仅 py 有): {missing}")
    print(f"扫描 {len(pages)} 个内容页 (索引页自动重建, 不纳入)...\n")

    if single:
        pages = [(k, n, f, d) for k, n, f, d in pages if k == single or n == single]
        if not pages:
            print(f"✗ 未找到页面: {single}")
            return 2

    total_counts = {}
    changed_pages = []
    for key, name, fn, did in pages:
        changes, counts = diff_page(name, fn, actual[did])
        for k, v in counts.items():
            total_counts[k] = total_counts.get(k, 0) + v
        if changes:
            changed_pages.append((name, key, changes))

    # 输出
    if changed_pages:
        print(f"━━━ 有手动改动的页面: {len(changed_pages)} ━━━\n")
        for name, key, changes in changed_pages:
            print(f"【{name}】({key}) {len(changes)} 处")
            for typ, desc in changes:
                print(f"  {typ:<10} {desc}")
            print()
    else:
        print("✅ 未发现手动改动 (drawio 与 py 生成预期完全一致)")

    if show_all and not changed_pages:
        # --all 且无改动时也列页数
        pass

    print("━━━ 汇总 ━━━")
    print(f"有改动页面: {len(changed_pages)} / {len(pages)}")
    if total_counts:
        order = ["坐标", "文字", "新增节点", "删除节点", "样式(需人工)", "link", "属性", "边改", "新增边", "删除边"]
        parts = [f"{total_counts[k]}{k}" for k in order if k in total_counts]
        print(f"改动: {', '.join(parts)}")
    return 1 if changed_pages else 0


if __name__ == "__main__":
    sys.exit(main())
