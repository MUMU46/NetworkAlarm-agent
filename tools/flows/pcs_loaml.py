# -*- coding: utf-8 -*-
"""
flows/pcs_loaml.py — PCS_LOAML 告警(PCS 对齐标记丢失)处理流程。源: 02-告警处理/PCS_LOAML.md (章节 6.207, p394)。

PCS_LOAML 为以太网 PCS 子层对齐标记丢失告警(B08 新增, 原 B06 为 PCS_LOMAL 拼写),
主要告警, 影响单盘正常工作。根因为单盘硬件缺陷, 处理手段以硬件更换为主。
原文处理步骤极简(纯线性、无分流、无光功率测量、无引用子流程), 故采用单页主流程
(参照 fail.py 的线性汇聚几何):
  1. 进入网管查看 PCS_LOAML 告警, 确认产生告警的网元、机盘和定位信息
  2. 更换告警单盘
  3. 更换后告警仍存在? 否->业务恢复结束; 是->联系烽火通信售后维护工程师
key 前缀 pcsloaml(单页 pcsloaml_main)。归 客户/业务伴随层(PCS 以太网子层)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_pcsloaml_main():
    p = Page("pcsloaml_main")
    p.add_title("PCS_LOAML 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("主要告警 | PCS 对齐标记丢失(以太网 PCS 子层) | 影响单盘正常工作 | 源: 02-告警处理/PCS_LOAML.md p394\n"
               "定位 -> 更换告警单盘 -> 判消除, 仍存在则联系售后", x=150, y=52, w=840, h=36)

    CX = 430
    start = p.add_node("收到 PCS_LOAML 告警\n(PCS 对齐标记丢失\n单盘工作异常)", STYLE_START, x=CX-140, y=85, w=280, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=185, w=260, h=55)
    a_board = p.add_node("更换单盘(告警单盘故障)", STYLE_ACTION, x=CX-130, y=270, w=260, h=55)

    # 更换后告警是否仍存在?
    q1 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=CX-110, y=360, w=220, h=90)
    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=CX+210, y=375, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=505, w=210, h=60)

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
    ("pcsloaml_main", "PCS_LOAML-主流程", build_pcsloaml_main),
]
INDEX_ENTRIES = [
    ('PCS_LOAML 告警\n(1 页面)', "pcsloaml_main", "left"),
]
