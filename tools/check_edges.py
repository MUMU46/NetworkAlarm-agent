#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_edges.py — drawio 连线遮挡深度检查（补充内置校验的盲区）。

检测四类问题:
  A. 连线段穿入「自身源/目标节点」内部（内置校验会跳过源/目标, 故漏检）
     —— 典型: 汇聚通道 x 坐标落在结束节点内部, 竖线穿过节点本体
  B. 边与边的共线重叠（两段在同一直线上且有重叠区间, 长度>阈值）
  C. 边标签(近似位置) 落在某个非源/目标节点矩形内
  X. 边穿过第三方节点 (与 gen_flow_library 内置校验同模型同口径: L/S 正交建模路径)

标签锚点建模 (C 类专用, 对齐 drawio orthogonalEdgeStyle 语义):
  - 无 waypoint 的正交边按 L/S 形路由建模 (先沿出口方向, 再沿入口方向;
    出口/入口方向相同时走中点 2 折), 不再按直线近似
  - 标签位置按 style 的 labelPosition (缺省 0.5) 沿路径总长取锚点, 不再取最长段中点
A/B 仍用原路径模型 (A 仅检查带 waypoint 的边, 路径确定; B 阈值 15px)。

输出每个问题的: 页面名 / 边端点节点 / 涉及节点或边 / 位置
退出码: A / C / X 任一类 >0 则非零 (B 仅报告, 不改变退出码)

用法: python3 tools/check_edges.py [--file <drawio路径> | --lib <OTN|FW|CT|R800> ...]
  缺省按 kb_registry 四库 (OTN/FW/CT/R800) 逐一检查 (CI 第 9 步口径)。
"""
import xml.etree.ElementTree as ET
import re
import sys
import argparse
from pathlib import Path

# 项目根目录 (工具在 tools/ 下, 从任意目录运行都能定位 drawio 文件)
_PROJ_ROOT = Path(__file__).resolve().parent.parent
DRAWIO = _PROJ_ROOT / "OTN告警性能知识库/05-流程图/告警处理流程图集.drawio"

# ---------- 几何工具 ----------
def segs_of(path):
    """把 [(x,y)...] 折线拆成 [(x1,y1,x2,y2)...] 段列表"""
    return [(path[i][0], path[i][1], path[i+1][0], path[i+1][1]) for i in range(len(path)-1)]


def _side_dir(st, which):
    """从 style 提取出口/入口方向: 'h'(水平) / 'v'(垂直) / None(无法判定)。
    which: 'exit' 或 'entry'。角点锚点(如 entryX=0;entryY=0)按边所在边判定:
    出口角点 → exitX∈{0,1} 取 'h', 否则 exitY∈{0,1} 取 'v';
    入口角点 → entryY∈{0,1} 优先取 'v'(自顶/底进入), 否则 entryX∈{0,1} 取 'h'。"""
    m = re.search(r'%sX=([\d.]+);%sY=([\d.]+)' % (which, which), st)
    if not m:
        return None
    x, y = float(m.group(1)), float(m.group(2))
    if y == 0.5 and x in (0, 1):
        return "h"
    if x == 0.5 and y in (0, 1):
        return "v"
    # 角点 (x,y ∈ {0,1}×{0,1})
    if which == "exit":
        return "h" if x in (0, 1) else ("v" if y in (0, 1) else None)
    return "v" if y in (0, 1) else ("h" if x in (0, 1) else None)


def label_model_path(ex, ey, ix, iy, st, waypoints):
    """C 类标签锚点用的路径模型 (对齐 drawio orthogonalEdgeStyle 近似语义)。

    - 有 waypoint: 原样使用 (exit + points + entry)
    - 无 waypoint 且出入口方向可判定: L/S 形正交路由
        exit h + entry v: (ex,ey)->(ix,ey)->(ix,iy)
        exit v + entry h: (ex,ey)->(ex,iy)->(ix,iy)
        exit h + entry h (不同行): 中点 2 折 S 形 (对穿边)
        exit v + entry v (不同列): 中点 2 折 S 形
        同行/同列退化为直线
    - 其余: 直线近似 (旧行为)
    """
    if waypoints:
        return [(ex, ey)] + list(waypoints) + [(ix, iy)]
    ed, nd = _side_dir(st, "exit"), _side_dir(st, "entry")
    if ed == "h" and nd == "v":
        return [(ex, ey), (ix, ey), (ix, iy)]
    if ed == "v" and nd == "h":
        return [(ex, ey), (ex, iy), (ix, iy)]
    if ed == "h" and nd == "h":
        if abs(ey - iy) < 0.5:
            return [(ex, ey), (ix, iy)]
        mx = (ex + ix) / 2
        return [(ex, ey), (mx, ey), (mx, iy), (ix, iy)]
    if ed == "v" and nd == "v":
        if abs(ex - ix) < 0.5:
            return [(ex, ey), (ix, iy)]
        my = (ey + iy) / 2
        return [(ex, ey), (ex, my), (ix, my), (ix, iy)]
    return [(ex, ey), (ix, iy)]


def label_anchor(path, st):
    """标签锚点: style 的 labelPosition (缺省 0.5) 沿路径总长的位置。"""
    pos = 0.5
    m = re.search(r'labelPosition=([\d.]+)', st)
    if m:
        pos = min(1.0, max(0.0, float(m.group(1))))
    segs = segs_of(path)
    if not segs:
        return path[0]
    total = sum(((s[0] - s[2]) ** 2 + (s[1] - s[3]) ** 2) ** 0.5 for s in segs)
    want = total * pos
    acc = 0.0
    for s in segs:
        ln = ((s[0] - s[2]) ** 2 + (s[1] - s[3]) ** 2) ** 0.5
        if ln <= 0:
            continue
        if acc + ln >= want:
            t = (want - acc) / ln
            return (s[0] + (s[2] - s[0]) * t, s[1] + (s[3] - s[1]) * t)
        acc += ln
    return (segs[-1][2], segs[-1][3])

def is_h(seg):  # 水平段
    return abs(seg[1]-seg[3]) < 0.5

def is_v(seg):  # 垂直段
    return abs(seg[0]-seg[2]) < 0.5

def point_in_rect(px, py, rx, ry, rw, rh, pad=0):
    return (rx - pad) <= px <= (rx + rw + pad) and (ry - pad) <= py <= (ry + rh + pad)

def seg_cross_rect(seg, rx, ry, rw, rh):
    """段(端点采样 40 点)是否进入矩形内部(严格内部, 留 1px 余量)"""
    x1, y1, x2, y2 = seg
    for i in range(40):
        t = i / 39
        px = x1 + (x2-x1)*t; py = y1 + (y2-y1)*t
        if rx+1 < px < rx+rw-1 and ry+1 < py < ry+rh-1:
            return True
    return False

def overlap_len(s1, s2):
    """两段共线时的重叠长度; 不共线返回 0"""
    if is_h(s1) and is_h(s2):
        y = s1[1]
        if abs(s2[1]-y) > 3:  # y 不同(容差3px)不算共线
            return 0
        a1, a2 = sorted([s1[0], s1[2]]); b1, b2 = sorted([s2[0], s2[2]])
        lo = max(a1, b1); hi = min(a2, b2)
        return max(0, hi-lo)
    if is_v(s1) and is_v(s2):
        x = s1[0]
        if abs(s2[0]-x) > 3:
            return 0
        a1, a2 = sorted([s1[1], s1[3]]); b1, b2 = sorted([s2[1], s2[3]])
        lo = max(a1, b1); hi = min(a2, b2)
        return max(0, hi-lo)
    return 0

def node_center(x, y, w, h):
    return (x+w/2, y+h/2)

# ---------- 主流程 ----------
def check_file(fp):
    """检查单个 drawio 文件; 返回退出码 (A/C/X >0 则 1, 否则 0)。"""
    tree = ET.parse(fp)
    root = tree.getroot()
    problems = []

    for d in root.findall("diagram"):
        name = d.get("name", "?")
        # 收集节点几何 (兼容 mxCell 形式 与 UserObject 包装形式)
        rects = {}  # id -> (x,y,w,h, cell, is_text, text)
        for el in d.iter():
            vcell, vid, txt = None, None, None
            if el.tag == "mxCell" and el.get("vertex") == "1" and el.get("id"):
                vcell, vid, txt = el, el.get("id"), el.get("value", "")
            elif el.tag == "UserObject":
                mc = el.find("mxCell")
                if mc is not None and mc.get("vertex") == "1":
                    vcell, vid, txt = mc, el.get("id"), el.get("label", "")
            if vcell is None:
                continue
            g = vcell.find("mxGeometry")
            if g is None:
                continue
            st = vcell.get("style", "")
            is_text = ("text;" in st and "strokeColor=none" in st)
            rects[vid] = (float(g.get("x", 0)), float(g.get("y", 0)),
                          float(g.get("width", 0)), float(g.get("height", 0)),
                          vcell, is_text, txt or "")

        # 收集边
        edges = []  # dict: id, source, target, value, style, path[(x,y)...], segs[]
        for c in d.findall(".//mxCell[@edge]"):
            sid, tid = c.get("source"), c.get("target")
            st = c.get("style", "")
            if sid not in rects or tid not in rects:
                continue
            sx, sy, sw, sh, _, _, _ = rects[sid]
            tx, ty, tw, th, _, _, _ = rects[tid]
            se = re.search(r'exitX=([\d.]+);exitY=([\d.]+)', st)
            te = re.search(r'entryX=([\d.]+);entryY=([\d.]+)', st)
            ex, ey = (sx+float(se.group(1))*sw, sy+float(se.group(2))*sh) if se else (sx+sw/2, sy+sh)
            ix, iy = (tx+float(te.group(1))*tw, ty+float(te.group(2))*th) if te else (tx+tw/2, ty)
            path = [(ex, ey)]
            arr = c.find(".//mxGeometry/Array")
            waypoints = []
            if arr is not None:
                for pt in arr.findall("mxPoint"):
                    wp = (float(pt.get("x")), float(pt.get("y")))
                    waypoints.append(wp)
                    path.append(wp)
            path.append((ix, iy))
            edges.append({
                "id": c.get("id"), "source": sid, "target": tid,
                "value": c.get("value", ""), "style": st,
                "path": path, "segs": segs_of(path),
                # C 类标签锚点专用路径 (正交路由建模 + labelPosition)
                "label_path": label_model_path(ex, ey, ix, iy, st, waypoints),
                "src_txt": rects[sid][6][:14],
                "tgt_txt": rects[tid][6][:14],
            })

        # ====== A. 穿入自身源/目标节点 ======
        # 仅检查有 waypoint 的边(路径确定); 无 waypoint 的边由 drawio 自动正交布线, 直线采样会误判
        for e in edges:
            if len(e["path"]) <= 2:  # 无 waypoint (只有 exit+entry 两点)
                continue
            sx, sy, sw, sh, _, _, _ = rects[e["source"]]
            tx, ty, tw, th, _, _, _ = rects[e["target"]]
            for seg in e["segs"]:
                # 跳过首段(连源锚点)和末段(连目标锚点)的最末端采样, 检查段中段是否深入
                x1, y1, x2, y2 = seg
                # 对该段采样, 看是否有内部点(排除贴近锚点的端点)
                pts = []
                for i in range(1, 39):
                    t = i / 39
                    pts.append((x1+(x2-x1)*t, y1+(y2-y1)*t))
                for px, py in pts:
                    in_src = (sx+1 < px < sx+sw-1) and (sy+1 < py < sy+sh-1)
                    in_tgt = (tx+1 < px < tx+tw-1) and (ty+1 < py < ty+th-1)
                    if in_src:
                        problems.append(("A", name, e, f"穿入源节点 '{e['src_txt']}' 内部 @({px:.0f},{py:.0f})"))
                        break
                    if in_tgt:
                        problems.append(("A", name, e, f"穿入目标节点 '{e['tgt_txt']}' 内部 @({px:.0f},{py:.0f})"))
                        break

        # ====== B. 边-边共线重叠 ======
        for i in range(len(edges)):
            for j in range(i+1, len(edges)):
                e1, e2 = edges[i], edges[j]
                for s1 in e1["segs"]:
                    for s2 in e2["segs"]:
                        ol = overlap_len(s1, s2)
                        # 仅报告较长重叠(>15px); 短的重叠通常是公共汇聚, 视觉可接受
                        if ol > 15:
                            # 同源或同目标的重叠(汇聚/分发)降级提示
                            same_end = (e1["source"] == e2["source"]) or (e1["target"] == e2["target"])
                            tag = "汇聚同源/同目标(可接受)" if same_end else "独立边重叠(需处理)"
                            problems.append(("B", name, (e1, e2),
                                             f"共线重叠 {ol:.0f}px [{tag}] seg1={s1} seg2={s2}"))
                            break

        # ====== C. 边标签压在非端点节点上 ======
        for e in edges:
            if not e["value"]:
                continue
            if not e["label_path"]:
                continue
            lx, ly = label_anchor(e["label_path"], e["style"])
            for nid, (rx, ry, rw, rh, cell, is_text, ctxt) in rects.items():
                if is_text:
                    continue
                if nid in (e["source"], e["target"]):
                    continue
                if point_in_rect(lx, ly, rx, ry, rw, rh, pad=2):
                    problems.append(("C", name, e,
                        f"标签'{e['value']}' 压在节点 '{ctxt[:14]}' 上 @({lx:.0f},{ly:.0f})"))
                    break

        # ====== X. 边穿过第三方节点 (同 gen 内置校验口径) ======
        for e in edges:
            for seg in segs_of(e["label_path"]):
                x1, y1, x2, y2 = seg
                hit = False
                for nid, (rx, ry, rw, rh, cell, is_text, ctxt) in rects.items():
                    if nid in (e["source"], e["target"]):
                        continue
                    if seg_cross_rect(seg, rx, ry, rw, rh):
                        problems.append(("X", name, e,
                            f"边穿过第三方节点 '{ctxt[:14]}' @({(x1+x2)/2:.0f},{(y1+y2)/2:.0f})"))
                        hit = True
                        break
                if hit:
                    break

    # ---------- 汇总输出 ----------
    if not problems:
        print(f"✅ {fp.name}: 未发现连线遮挡问题")
        return 0

    print(f"⚠️ {fp.name}: 发现 {len(problems)} 处潜在遮挡:\n")
    for typ, name, e, desc in problems:
        if typ in ("A", "C", "X"):
            print(f"  [{typ}] {name} | 边 {e['src_txt']}→{e['tgt_txt']}")
            print(f"        {desc}")
        else:
            e1, e2 = e
            print(f"  [B] {name} | {e1['src_txt']}→{e1['tgt_txt']}  与  {e2['src_txt']}→{e2['tgt_txt']}")
            print(f"        {desc}")
    print()
    # 分类计数
    from collections import Counter
    cnt = Counter(p[0] for p in problems)
    print(f"分类: A(穿入端点节点)={cnt.get('A',0)}  B(边边重叠)={cnt.get('B',0)}  "
          f"C(标签压节点)={cnt.get('C',0)}  X(穿第三方节点)={cnt.get('X',0)}")
    return 1 if cnt.get("A",0)+cnt.get("C",0)+cnt.get("X",0) > 0 else 0


def main():
    """按 kb_registry 四库 (OTN/FW/CT/R800) 逐一检查; --file/--lib 可指定子集。
    任一库 A/C/X >0 则退出码非零 (CI 第 9 步: 四库同检)。"""
    ap = argparse.ArgumentParser(description="drawio 连线遮挡深度检查 (四库同检)")
    ap.add_argument("--file", help="只检查指定 drawio 文件")
    ap.add_argument("--lib", action="append", choices=["OTN", "FW", "CT", "R800"],
                    help="只检查指定库 (可多次); 缺省四库全查")
    args = ap.parse_args()

    if args.file:
        paths = [Path(args.file)]
    else:
        sys.path.insert(0, str(_PROJ_ROOT / "tools"))
        import kb_registry
        libs = [kb_registry.lib_by_tag(t) for t in args.lib] if args.lib else kb_registry.LIBS
        paths = []
        for lib in libs:
            p = kb_registry.drawio_path(lib)
            if p.is_file():
                paths.append(p)
            else:
                print(f"⚠️ 缺 drawio 文件: {p}")
    total = 0
    for p in paths:
        total |= check_file(p)
    return total


if __name__ == "__main__":
    sys.exit(main())
