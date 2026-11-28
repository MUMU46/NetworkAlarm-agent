# -*- coding: utf-8 -*-
"""
flows/boardlaser_pub.py — 单盘异常/光模块/激光器类公共检查子流程 1 页。

被光模块/激光器类告警页复用的公共检查(参照 env_pub.py 模式, 调用方返回区由 CALLERS 自动生成):
  pub_opm 公共-光模块硬件检查 (被 EOL/LASER_CCT-主流程 引用):
    支持可插拔光模块? -> 更换光模块 -> 仍存在更换机盘; 不支持 -> 直接更换机盘
源: EOL(6.47)/LASER_CCT(6.92) 步骤 3-4 的共性尾链(插拔机盘/换光模块/换机盘)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_DECISION,
                     STYLE_ACTION)
from . import public as pub_mod
from .public import _add_return_zone


# ============================================================
# 公共-光模块硬件检查 (pub_opm)
# ============================================================
def build_pub_opm():
    p = Page("pub_opm")
    p.add_title("公共子流程: 光模块硬件检查", x=200, y=15, w=760)
    p.add_note("全文件唯一副本 | 被光模块/激光器类告警复用(EOL/LASER_CCT-主流程)\n"
               "核心: 单盘支持可插拔光模块? -> 更换光模块 -> 仍存在更换机盘; 不支持 -> 直接更换机盘 | 源: 6.47/6.92 步骤 3-4",
               x=100, y=52, w=960, h=48)

    QX = 200; AX = 560
    start = p.add_node("进入子流程\n(光模块/激光器硬件疑故障)", STYLE_START, x=185, y=105, w=240, h=45)
    q1 = p.add_node("单盘支持\n可插拔光模块?", STYLE_DECISION, x=QX, y=175, w=210, h=80)
    a1 = p.add_node("更换光模块【下站·高危】", STYLE_ACTION, x=AX, y=180, w=220, h=55)
    q2 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=QX, y=300, w=210, h=75)
    a2 = p.add_node("更换机盘【下站·高危】", STYLE_ACTION, x=AX, y=400, w=220, h=55)
    q_end = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=QX+10, y=470, w=200, h=75)
    end_ok = p.add_node("告警消除\n返回调用方", STYLE_END_OK, x=AX, y=475, w=190, h=60)
    first = _add_return_zone(p, pub_mod.CALLERS.get("pub_opm", []))

    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # q1: 是(支持插拔)->换光模块(右); 否(不支持)->直接换机盘(右列下方, 上方横线绕行)
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(q1, a2, label="否", src_side="bottom", tgt_side="top",
               points=[(305, 280), (670, 280)])
    # a1 -> q2 (左列下行, 横线 y=270 与上一条错开)
    p.add_edge(a1, q2, src_side="bottom", tgt_side="top",
               points=[(670, 270), (300, 270)])
    p.add_edge(q2, a2, label="否", src_side="bottom", tgt_side="left",
               points=[(150, 390), (150, 427)])
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="left",
               points=[(450, 337), (450, 505)])
    p.add_edge(a2, q_end, src_side="bottom", tgt_side="top",
               points=[(670, 462), (310, 462)])
    p.add_edge(q_end, end_ok, label="是", src_side="right", tgt_side="l_c",
               points=[(450, 507), (450, 511)])
    p.add_edge(q_end, first, label="否", src_side="bottom", tgt_side="top",
               points=[(100, 550), (100, 590)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("pub_opm", "公共-光模块硬件检查", build_pub_opm),
]
INDEX_ENTRIES = [
    ('公共: 光模块硬件检查\n被 EOL/LASER_CCT 引用', "pub_opm", "right"),
]
