# -*- coding: utf-8 -*-
"""
flows/ferf.py — FERF 告警(光监控信道收对告)处理流程。源: 02-告警处理/FERF.md p213 (6.68)。
FERF 不是故障根因, 而是对端 OSC 盘收信号出现 OSC_LOF/RLOS 时向本端回发的对告信号——
排查方向在对端。两分支: 原因1 对端人工设置发 FERF(取消设置); 原因2 对端 OSC_LOF/RLOS(转对应处理)。
链形组网下监控信道中断导致设备脱管(警告节点), 环形组网不脱管。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_ferf_main():
    p = Page("ferf_main")
    p.return_node = (925, 680)
    p.add_title("FERF 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("光监控信道收对告: 对端 OSC 盘收信号出现 OSC_LOF/RLOS 时向本端回发对告信号 | 源: 02-告警处理/FERF.md p213 (6.68)\n"
               "心法: FERF 指向对端——根因在对端(人工误设发FERF / 对端OSC_LOF·RLOS), 不直接处理本端",
               x=110, y=52, w=960, h=48)

    CX = 460
    start = p.add_node("收到 FERF 告警\n(光监控信道收对告)", STYLE_START, x=CX-130, y=110, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认本端机盘与对端站点", STYLE_ACTION, x=CX-130, y=195, w=260, h=60)

    q_manual = p.add_node("对端光监控盘「人工设置发 FERF」\n设置为「发送」?", STYLE_DECISION, x=CX-110, y=285, w=220, h=90)
    a_off = p.add_node("设置为「不发送」\n取消人工发 FERF【网管】", STYLE_ACTION, x=60, y=290, w=240, h=70)
    q1 = p.add_node("取消后\n告警消除?", STYLE_DECISION, x=60, y=400, w=200, h=75)

    j_peer = p.add_node("对端 OSC_LOF / RLOS\n转对应告警处理\n(OSC 中断类 / RLOS)", STYLE_JUMP, x=CX-120, y=415, w=260, h=60, link="osc_int_main")
    q2 = p.add_node("对端处理后\n本端 FERF 消除?", STYLE_DECISION, x=CX-110, y=510, w=220, h=85)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+250, y=470, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=350, y=640, w=220, h=60)
    warn = p.add_node("提示\n链形组网下 FERF 伴随监控信道中断\n可导致设备脱管; 环形组网\n设备不会脱管", STYLE_WARN, x=780, y=110, w=280, h=95)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_manual, src_side="bottom", tgt_side="top")
    # q_manual: 是(左出)->取消人工发FERF->回检; 否(下出)->对端OSC_LOF/RLOS处理
    p.add_edge(q_manual, a_off, label="是", src_side="left", tgt_side="right")
    p.add_edge(a_off, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j_peer, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="l_a", points=[(320, 437), (320, 500)])
    p.add_edge(q_manual, j_peer, label="否", src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=0;")

    p.add_edge(j_peer, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q2, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("ferf_main", "FERF-主流程", build_ferf_main),
]
INDEX_ENTRIES = [
    ('FERF 告警\n(1 页面)', "ferf_main", "left"),
]
