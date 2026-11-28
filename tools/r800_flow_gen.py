#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
r800_flow_gen.py — CiTRANS R800/R8000 告警处理流程图自动生成 (阶段4)。

从 tools/sop_graph_r800/*.json 步骤图渲染多页 drawio, 渲染核心与 fw_flow_gen 同源
(垂直主链 / 回检菱形 / goto 分支保真连边 / 高危红框 / 字母序索引), 生成骨架复制
ct_flow_gen (A02 与 D05 同构), 仅换 R800 命名与文档指涉。
页面: 「R800 使用说明」+「R800 告警索引-字母序」+ 每告警一页 R800-{code}-主流程。

输出: CiTRANSR800告警性能知识库/05-流程图/CiTRANSR800告警处理流程图集.drawio
"""

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "tools"))
import flowlib  # noqa: E402
from flowlib import Page, STYLE_JUMP  # noqa: E402
from fw_flow_gen import (gen_alarm_page_common,  # noqa: E402
                         _split_parts, _layout_alpha_columns)

_GRAPH = _ROOT / "tools/sop_graph_r800"
_OUT = _ROOT / "CiTRANSR800告警性能知识库/05-流程图/CiTRANSR800告警处理流程图集.drawio"


def page_key(code):
    return f"r800_{code.lower()}"


_JUMP_PAGE_CODES = None


def _r800_page_link(code):
    """to_sop 目标 → 本图集页 link id (2026-08-28 跨告警引用路由化)。
    目标须在本图集有 SOP 页 (graph 目录扫描), 无则返回 None 不画跳转节点。"""
    global _JUMP_PAGE_CODES
    if _JUMP_PAGE_CODES is None:
        _JUMP_PAGE_CODES = set()
        for f in _GRAPH.glob("SOP-*.json"):
            g = json.loads(f.read_text(encoding="utf-8"))
            for a in (g.get("meta") or {}).get("alarms") or []:
                _JUMP_PAGE_CODES.add(a)
    if code not in _JUMP_PAGE_CODES:
        return None
    return f"page_{page_key(code)}"


def gen_alarm_page(g):
    """一份 R800 步骤图 → 一页 drawio。渲染核心与 FW 同源 (布局见
    fw_flow_gen.gen_alarm_page_common: 菱形内嵌主链/终态列/独立车道),
    来源注记换成 A02。R800 特有: 正文显示净化 (词中不硬切) + 每页
    「返回 R800 告警索引-字母序」跳转节点 (fw 系骨架自拼 XML 绕过 flowlib
    Page.build 的 return_node 逻辑, 在此对齐 OTN 规范补齐)。"""
    meta = g["meta"]
    code = meta["alarms"][0] if meta["alarms"] else meta["sop_id"]
    key = page_key(code)
    p, _ = gen_alarm_page_common(g, key, "CiTRANS R800/R8000 手册 A02",
                                 body_clause_cut=True, page_link_fn=_r800_page_link)
    max_bottom = 60
    for cell in p.cells:
        gc = None
        if cell.tag == "UserObject":
            mc = cell.find("mxCell")
            gc = mc.find("mxGeometry") if mc is not None else None
        elif cell.tag == "mxCell":
            gc = cell.find("mxGeometry")
        if gc is not None:
            try:
                max_bottom = max(max_bottom,
                                 float(gc.get("y", 0)) + float(gc.get("height", 0)))
            except (TypeError, ValueError):
                pass
    p.add_node("返回 R800 告警索引-字母序", STYLE_JUMP, 925, int(max_bottom) + 25,
               225, 36, link="page_r800_index")
    return p, key


def gen_index_pages(codes_cn):
    """R800 使用说明页 + 字母序索引页 (布局对齐 FW/OTN/CT)。"""
    pages = []
    flowlib.PAGE_IDS["r800_readme"] = "page_r800_readme"
    flowlib.PAGE_NAMES["r800_readme"] = "R800 使用说明"
    p0 = Page("r800_readme")
    p0.add_title("CiTRANS R800/R8000 告警处理流程图集")
    p0.add_note("来源: 《CiTRANS R800 R8000 系列产品 告警与性能参考 中文 A02》(R800/R8000 系列, 2023-06, MN000005898)。",
                120, 90, 700, 20)
    p0.add_note("每告警一页 R800-{代码}-主流程: 垂直主链=手册处理步骤顺序; 含回检步骤后接「告警消除?」菱形,",
                120, 118, 700, 20)
    p0.add_note("消除→右侧「处理完成」, 仍存在→下一步; 全部排查完仍存在→「升级兜底」。高危操作红框。",
                120, 146, 700, 20)
    p0.add_note("配套: SOP 在本库 06-告警处理流程SOP/; 向导 python3 tools/sop_web.py (同码告警可跨 OTN/FW/CT/R800 库选择)。",
                120, 174, 700, 20)
    p0.add_node("进入 R800 告警索引-字母序 →", STYLE_JUMP, 120, 220, 260, 40,
                link="page_r800_index")
    pages.append((p0, "r800_readme"))

    flowlib.PAGE_IDS["r800_index"] = "page_r800_index"
    flowlib.PAGE_NAMES["r800_index"] = "R800 告警索引-字母序"
    p1 = Page("r800_index")
    p1.add_title("CiTRANS R800/R8000 告警处理流程图集 (按字母顺序)", x=300, y=12, w=660)
    p1.add_note("全部告警按告警代码字母序排列。点击节点进入对应流程。"
                "告警较多的字母组拆为 1/2、1/3 连续列, 按列号顺序阅读。",
                x=130, y=52, w=860, h=22)
    p1.add_node("← R800 使用说明", STYLE_JUMP, 20, 90, 190, 40, link="page_r800_readme")
    p1.add_node("R800 告警索引-字母序", STYLE_JUMP, 230, 90, 190, 40, link="page_r800_index")
    sorted_items = sorted(codes_cn, key=lambda x: x[0].lower())
    groups, order = {}, []
    for code, cn, key in sorted_items:
        ch = code[0].upper() if code and code[0].isascii() and code[0].isalpha() else "其他"
        groups.setdefault(ch, []).append((code, key))
        if ch not in order:
            order.append(ch)
    parts = _split_parts([(ch, groups[ch]) for ch in order], 10)
    _layout_alpha_columns(p1, parts, codes_cn)
    pages.append((p1, "r800_index"))
    return pages


def main():
    files = sorted(_GRAPH.glob("SOP-*.json"))
    pages = []
    codes_cn = []
    for f in files:
        g = json.loads(f.read_text(encoding="utf-8"))
        code = g["meta"]["alarms"][0] if g["meta"]["alarms"] else g["meta"]["sop_id"]
        key = page_key(code)
        flowlib.PAGE_IDS[key] = f"page_{key}"
        m = re.search(r"[（(]([^）)]+)[）)]", g["meta"].get("title", ""))
        flowlib.PAGE_NAMES[key] = f"R800-{code}-主流程"
        codes_cn.append((code, m.group(1) if m else "", key))
    nav = gen_index_pages(codes_cn)
    pages.extend(nav)

    mx = ET.Element("mxfile")
    mx.set("host", "Electron")
    mx.set("modified", "2026-08-28T00:00:00.000Z")
    mx.set("version", "26.0.0")
    mx.set("pages", str(len(files) + len(nav)))
    order = ["r800_readme", "r800_index"] + [page_key(c) for c, _, _
                                             in sorted(codes_cn, key=lambda x: x[0].lower())]
    by_key = {}
    for f in files:
        g = json.loads(f.read_text(encoding="utf-8"))
        code = g["meta"]["alarms"][0] if g["meta"]["alarms"] else g["meta"]["sop_id"]
        p, key = gen_alarm_page(g)
        by_key[key] = p
    for p0, key in nav:
        by_key[key] = p0
    for key in order:
        p = by_key[key]
        d = ET.SubElement(mx, "diagram")
        d.set("id", flowlib.PAGE_IDS[key])
        d.set("name", flowlib.PAGE_NAMES[key])
        gm = ET.SubElement(d, "mxGraphModel")
        gm.set("dx", "1422"); gm.set("dy", "762"); gm.set("grid", "1")
        gm.set("gridSize", "10"); gm.set("guides", "1"); gm.set("tooltips", "1")
        gm.set("connect", "1"); gm.set("arrows", "1"); gm.set("fold", "1")
        gm.set("page", "1"); gm.set("pageScale", "1")
        gm.set("pageWidth", "1169"); gm.set("pageHeight", "827")
        gm.set("math", "0"); gm.set("shadow", "0")
        root = ET.SubElement(gm, "root")
        r1 = ET.SubElement(root, "mxCell"); r1.set("id", "0")
        r2 = ET.SubElement(root, "mxCell"); r2.set("id", "1"); r2.set("parent", "0")
        for c in p.cells:
            root.append(c)
    ET.indent(mx, space="  ")
    _OUT.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(mx).write(_OUT, encoding="utf-8", xml_declaration=True)
    print(f"生成: {_OUT.name} | 页面 {len(order)} (说明+索引+{len(files)} 告警)")


if __name__ == "__main__":
    main()
