# -*- coding: utf-8 -*-
"""
flows/_chain.py — 线性链单页告警的声明式渲染器 (2026-08-21 数据驱动化)。

家族文件(*_alarms.py)均为同构单页线性链: 主列自上而下(定位→判断/动作/跳转→
换件→回检→售后)。本模块把 add_node/add_edge 命令式样板收编为数据表渲染:

  _PAGES_DATA = [(key, 页名, dict(key=..., title=(文本,x,y,w), note=(文本,x,y,w,h),
      nodes=[(kind, text, w, h, x, y, link), ...],          # 顺序即主列顺序
      edges=[(i, j, label, src_side, tgt_side, points, anchors, label_pos, color), ...])),
      ...]
  PAGES = [(k, n, partial(build_chain_page, sp)) for k, n, sp in _PAGES_DATA]

几何逐节点/逐边显式(转换器从原 builder 机械生成), 重生成 drawio 与原字节一致;
新增同类告警页 = 加一页数据, 不再复制 35 行样板。
注意: sync_from_drawio 对数据驱动页暂不支持自动回写(会显式报错), 手改请直接编辑
本家族文件的 nodes/edges 数据。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)

_KIND = {"start": STYLE_START, "action": STYLE_ACTION, "decision": STYLE_DECISION,
         "jump": STYLE_JUMP, "warn": STYLE_WARN,
         "end_ok": STYLE_END_OK, "end_bad": STYLE_END_BAD}

# 边元组的固定字段序 (与 spec 文件中的元组一致)
_E_FIELDS = ("label", "src_side", "tgt_side", "points", "anchors", "label_pos", "color")


def build_chain_page(sp):
    """按 spec 重放 add_title/add_note/add_node/add_edge。

    边两种形态:
      ("n", i, label)      — 普通主列边 i→i+1 (bottom→top), label 可空;
      (i, j, label, src_side, tgt_side, points, anchors, label_pos, color) — 完整边。
    渲染顺序: 先全部 "n" 边(按 i 序), 再按列表序完整边 — 与原 builder 的边集合
    等价(仅 mxCell 创建序可能不同, 边 id 重编号属化妆性差异, 由迁移校验器保证图同构)。
    """
    p = Page(sp["key"])
    if "return_node" in sp:
        p.return_node = tuple(sp["return_node"])
    t = sp["title"]
    p.add_title(t[0], x=t[1], y=t[2], w=t[3])
    n = sp["note"]
    p.add_note(n[0], x=n[1], y=n[2], w=n[3], h=n[4])
    ids = []
    for kind, text, w, h, x, y, link in sp["nodes"]:
        ids.append(p.add_node(text, _KIND[kind], x=x, y=y, w=w, h=h, link=link))
    for e in sp["edges"]:
        if e[0] == "n":
            _, i, label = e
            p.add_edge(ids[i], ids[i + 1], label=label or "",
                       src_side="bottom", tgt_side="top")
            continue
        i, j = e[0], e[1]
        kw = {k: v for k, v in zip(_E_FIELDS, e[2:]) if v is not None}
        kw.setdefault("label", "")
        p.add_edge(ids[i], ids[j], **kw)
    return p
