# -*- coding: utf-8 -*-
"""
flows/fail.py — FAIL 告警(机盘故障)处理流程。源: 02-告警处理/FAIL.md (章节 6.59, p201)。

FAIL 为机盘内部电源模块或时钟模块失效上报的紧急告警: 告警机盘能上网管但不能配通业务,
根因即机盘故障, 处理手段以硬件更换为主。原文处理步骤为纯线性、无分流、无光功率测量、
无引用子流程, 故采用单页主流程(参照 laser_tf.py / odu_lck.py 的线性汇聚几何):
  1. 进入网管查看 FAIL 告警, 确定产生该告警的网元、机盘和定位信息
  2. 更换告警机盘
  3. 更换后告警仍存在? 否->业务恢复结束; 是->联系烽火通信售后维护工程师
key 前缀 fail(单页 fail_main)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_fail_main():
    p = Page("fail_main")
    p.add_title("FAIL 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | 机盘故障(内部电源/时钟模块失效) | 能上网管但不能配通业务 | 源: 02-告警处理/FAIL.md p201\n"
               "定位 -> 更换告警机盘 -> 判消除, 仍存在则联系售后", x=150, y=52, w=840, h=36)

    CX = 430
    start = p.add_node("收到 FAIL 告警\n(机盘故障, 业务不通)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确定网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=170, w=260, h=55)
    a_board = p.add_node("更换告警机盘", STYLE_ACTION, x=CX-110, y=255, w=220, h=55)

    # 更换后告警是否仍存在?
    q1 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=CX-110, y=345, w=220, h=90)
    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=CX+210, y=360, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=490, w=210, h=60)

    # ---- 边(纯线性, 中线竖直, 无需 waypoint, 无遮挡) ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, a_board, src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q1, src_side="bottom", tgt_side="top")
    # q1: 否(右出)->业务恢复; 是(下出)->售后
    p.add_edge(q1, end_ok, label="否", src_side="right", tgt_side="left")
    p.add_edge(q1, end_b, label="是", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("fail_main", "FAIL-主流程", build_fail_main),
]
INDEX_ENTRIES = [
    ('FAIL 告警\n(1 页面)', "fail_main", "left"),
]
