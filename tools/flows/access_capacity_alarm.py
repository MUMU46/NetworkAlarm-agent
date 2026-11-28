# -*- coding: utf-8 -*-
"""
flows/access_capacity_alarm.py — ACCESS_CAPACITY_ALARM 告警(接入容量告警)处理流程。
源: 02-告警处理/ACCESS_CAPACITY_ALARM.md (章节 6.2, p143)。

ACCESS_CAPACITY_ALARM 为接入容量告警: 当子框上交叉盘数量少于系统要求的最低数量(M)时,
全部业务盘上报此告警, 此时业务可下载但不通(全框业务不通), 告警消失后业务恢复。根因是
交叉盘数量不足(初始不够/被拔出/损坏)。原文处理步骤为纯线性、无分流、无光功率测量、
无引用子流程, 故采用单页主流程(参照 fail.py 的线性几何):
  1. 进入网管查看 ACCESS_CAPACITY_ALARM 告警, 确认产生该告警的网元
  2. 根据告警网元系统所需的最少交叉数量(M), 增加告警单盘所在子框的交叉盘数量
  3. 告警仍存在 -> 依次更换该子框的交叉盘
  4. 告警仍存在 -> 联系烽火通信售后维护工程师
key 前缀 acap(单页 acap_main)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_acap_main():
    p = Page("acap_main")
    p.add_title("ACCESS_CAPACITY_ALARM 告警处理 - 主流程", x=200, y=15, w=760)
    p.add_note("接入容量告警 | 子框交叉盘数少于系统最低要求(M)时全部业务盘上报, 全框业务不通 | 源: 02-告警处理/ACCESS_CAPACITY_ALARM.md p143\n"
               "定位 -> 增加交叉盘数量 -> 判消除 -> 依次更换交叉盘 -> 判消除 -> 联系售后", x=110, y=52, w=940, h=36)

    CX = 430
    start = p.add_node("收到 ACCESS_CAPACITY_ALARM 告警\n(接入容量告警, 全框业务不通)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认产生告警的网元", STYLE_ACTION, x=CX-130, y=170, w=260, h=55)
    # 数量判断分叉 (2026-08-30 补: SOP 3.2「数量不足→4-1 增加 / 数量够但部分盘损坏→4-2 更换」,
    # 此前强制线性, 数量足够场景也被迫先执行增加)
    q_cap = p.add_node("交叉盘数量是否不足?\n(可用数量低于 M 值)", STYLE_DECISION, x=CX-130, y=245, w=260, h=90)
    a_add = p.add_node("按最少交叉盘数(M)\n增加子框交叉盘数量(插拔)", STYLE_ACTION, x=CX-140, y=370, w=280, h=55)

    # 增加后告警是否仍存在?
    q1 = p.add_node("增加后\n告警仍存在?", STYLE_DECISION, x=CX-130, y=460, w=260, h=90)
    a_rep = p.add_node("依次更换\n该子框的交叉盘", STYLE_ACTION, x=CX-130, y=585, w=260, h=55)

    # 更换后告警是否仍存在?
    q2 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=CX-130, y=675, w=260, h=90)

    end_ok2 = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=CX+170, y=690, w=190, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-120, y=805, w=240, h=60)

    # ---- 边(纯线性, 中线竖直, 无遮挡) ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_cap, src_side="bottom", tgt_side="top")
    p.add_edge(q_cap, a_add, label="是,数量不足", src_side="bottom", tgt_side="top")
    # 否(数量够但部分盘损坏) -> 跳过增加, 直接更换 (SOP 3.2 第二分叉)
    p.add_edge(q_cap, a_rep, label="否,数量够但盘损坏", anchors="exitX=1;exitY=0.5;entryX=0.5;entryY=1;",
               points=[(660, 290), (660, 672)])
    p.add_edge(a_add, q1, src_side="bottom", tgt_side="top")
    # q1: 否(仍存在, 下出)->依次更换; 是(消除, 右出)->业务恢复
    p.add_edge(q1, a_rep, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q1, end_ok2, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_rep, q2, src_side="bottom", tgt_side="top")
    # q2: 否(仍存在, 下出)->售后; 是(消除, 右出)->业务恢复
    p.add_edge(q2, end_ok2, label="是", src_side="right", anchors="exitX=1;exitY=0.5;entryX=0;entryY=0.25;")
    p.add_edge(q2, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("acap_main", "ACCESS_CAPACITY_ALARM-主流程", build_acap_main),
]
INDEX_ENTRIES = [
    ('ACCESS_CAPACITY_ALARM 告警\n(1 页面)', "acap_main", "left"),
]
