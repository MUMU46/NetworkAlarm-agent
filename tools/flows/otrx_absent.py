# -*- coding: utf-8 -*-
"""
flows/otrx_absent.py — OTRX_ABSENT 告警(光模块不在位)处理流程。
源: 02-告警处理/OTRX_ABSENT.md (章节 6.198, p378)。

OTRX_ABSENT 表示机盘检测到光模块不在位, 承载业务无法运行(紧急告警)。
处理为纯线性硬件升级: 先确认光模块在位/正确插入(不在位则重新安装),
告警仍存在则逐级更换光模块 -> 更换机盘 -> 联系售后, 各级判断是否消除。
单页主流程(无分流无子流程引用), 参照 LASER_TF 线性升级模板。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_otrx_main():
    p = Page("otrx_main")
    p.add_title("OTRX_ABSENT 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | 光模块不在位, 业务无法运行 | 源: 02-告警处理/OTRX_ABSENT.md p378\n"
               "逐级硬件升级: 重新安装光模块 -> 更换光模块 -> 更换机盘, 各级判断告警是否消除",
               x=150, y=52, w=820, h=36)

    CX = 430

    # ---- 顶部: 收到告警 -> 定位 ----
    start = p.add_node("收到 OTRX_ABSENT 告警\n(光模块不在位)", STYLE_START, x=CX-130, y=85, w=260, h=50)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=155, w=260, h=50)

    # ---- 在位检查: 不在位 -> 重新安装; 在位 -> 直接判断 ----
    q_seat = p.add_node("光模块在位\n且正确插入?", STYLE_DECISION, x=CX-115, y=240, w=230, h=85)
    a_reseat = p.add_node("重新安装光模块", STYLE_ACTION, x=CX-110, y=355, w=220, h=50)

    # ---- 逐级升级: 更换光模块 -> 更换机盘 ----
    q1 = p.add_node("重新安装后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=440, w=200, h=80)
    a_mod = p.add_node("更换光模块", STYLE_ACTION, x=CX-100, y=550, w=200, h=50)
    q2 = p.add_node("更换光模块后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=630, w=200, h=80)
    a_board = p.add_node("更换告警机盘", STYLE_ACTION, x=CX-100, y=740, w=200, h=50)
    q3 = p.add_node("更换机盘后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=820, w=200, h=80)

    # ---- 终止节点 ----
    end_ok = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=CX+230, y=450, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-360, y=835, w=180, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_seat, src_side="bottom", tgt_side="top")
    # 在位检查: 不在位 -> 重新安装 -> q1; 在位 -> 直接 q1 (经左侧 x=250 通道绕过 a_reseat, 从 q1 左侧外入)
    p.add_edge(q_seat, a_reseat, label="不在位", src_side="bottom", tgt_side="top")
    p.add_edge(a_reseat, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q_seat, q1, label="在位", src_side="left", tgt_side="left",
               points=[(250, 282), (250, 480)])

    # q1: 仍存在 -> 更换光模块; 消除 -> 业务恢复 (直入 end_ok 左侧)
    p.add_edge(q1, a_mod, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q1, end_ok, label="否", src_side="right", tgt_side="left")
    # q2: 仍存在 -> 更换机盘; 消除 -> 业务恢复 (经 x=620 通道上行, 入 end_ok 底部)
    p.add_edge(a_mod, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, a_board, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q2, end_ok, label="否", src_side="right", tgt_side="bottom",
               points=[(620, 670), (620, 540), (745, 540)])
    # q3: 仍存在 -> 售后 (左出); 消除 -> 业务恢复 (经 x=860 外通道上行, 入 end_ok 右侧)
    p.add_edge(a_board, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, end_b, label="是", src_side="left", tgt_side="right")
    p.add_edge(q3, end_ok, label="否", src_side="right", tgt_side="right",
               points=[(860, 860), (860, 480)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("otrx_main", "OTRX_ABSENT-主流程", build_otrx_main),
]
INDEX_ENTRIES = [
    ('OTRX_ABSENT 告警\n(1 页面)', "otrx_main", "left"),
]
