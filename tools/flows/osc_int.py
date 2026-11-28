# -*- coding: utf-8 -*-
"""
flows/osc_int.py — OSC 中断类告警(OSC_LOF/OSC_AIS/OSC_OOF)处理流程。
源: 02-告警处理/OSC_LOF.md p348 (6.178) / OSC_AIS.md p344 (6.176) / OSC_OOF.md (6.179)。
三变体共用排查链(参照 osc_ber.py 模式): 定位 -> 本端定位(环回/跳线/IOP_LOW)
-> 判消除 -> 对端定位(环回对端/换盘) -> 判消除, 仍存在售后。
OSC_AIS 额外先查上游站点 OSC 告警并处理。
链形组网下监控信道中断导致设备脱管(警告节点), 环形组网不脱管。

3 个页面:
  osc_int_main  主流程: 变体分流(OSC_AIS 先查上游) -> 本端定位 -> 对端定位
  osc_int_check 本端定位: 环回本端OSC盘->查跳线/衰减器->查放大盘IOP_LOW/OSCAD插损
  osc_int_peer  对端定位: 环回对端OSC盘->对端OSC/OSCAD盘更换
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_osc_int_main():
    p = Page("osc_int_main")
    p.return_node = (925, 780)
    p.add_title("OSC 中断类告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("光监控信道中断类告警(OSC_LOF 收帧丢失 / OSC_AIS 收上游告警指示 / OSC_OOF 帧失步, 三变体共用排查链) | 源: 02-告警处理/OSC_LOF.md p348 / OSC_AIS.md p344 / OSC_OOF.md\n"
               "OSC_OOF 是 OSC_LOF 前置(连续5帧无帧头→OOF, 持续3ms→LOF); OSC_AIS 仅中继站插入且先查上游。环回/换盘时监控信道中断, 链形组网可能设备脱管",
               x=110, y=52, w=960, h=48)

    CX = 460
    start = p.add_node("收到 OSC 中断类告警\n(OSC_LOF / OSC_AIS / OSC_OOF)", STYLE_START, x=CX-150, y=110, w=300, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/端口", STYLE_ACTION, x=CX-150, y=195, w=300, h=60)

    # OSC_AIS 特殊分支: 先查上游
    q_ais = p.add_node("OSC_AIS?\n(中继站插AIS)", STYLE_DECISION, x=CX-110, y=285, w=220, h=80)
    a_up = p.add_node("检查上游站点 OSC 告警\n(OSC_LOS/LOF) 并处理【网管】", STYLE_ACTION, x=60, y=290, w=250, h=70)
    q_up = p.add_node("上游处理后\n告警消除?", STYLE_DECISION, x=60, y=395, w=200, h=75)

    j1 = p.add_node("子流程: 本端定位\n(环回/跳线/IOP_LOW)", STYLE_JUMP, x=CX-120, y=405, w=240, h=55, link="osc_int_check")
    q1 = p.add_node("本端排查后\n告警消除?", STYLE_DECISION, x=CX-110, y=490, w=220, h=85)
    j2 = p.add_node("子流程: 对端定位\n(对端OSC盘/OSCAD盘)", STYLE_JUMP, x=CX-120, y=605, w=240, h=55, link="osc_int_peer")
    q2 = p.add_node("对端排查后\n告警消除?", STYLE_DECISION, x=CX-110, y=690, w=220, h=85)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+250, y=560, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=350, y=820, w=220, h=60)
    warn = p.add_node("提示\n链形组网下 OSC 监控信道故障\n可导致设备脱管; 环形组网\n设备不会脱管", STYLE_WARN, x=780, y=110, w=280, h=95)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_ais, src_side="bottom", tgt_side="top")
    # q_ais: 是(左出)->查上游->回检; 否(下出)->本端定位
    p.add_edge(q_ais, a_up, label="是", src_side="left", tgt_side="right")
    p.add_edge(a_up, q_up, src_side="bottom", tgt_side="top")
    p.add_edge(q_up, j1, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_up, end_ok, label="是", src_side="right", tgt_side="l_a", points=[(320, 432), (320, 590)])
    p.add_edge(q_ais, j1, label="否", src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=0;")

    p.add_edge(j1, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q1, j2, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j2, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="bottom")
    p.add_edge(q2, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_osc_int_check():
    p = Page("osc_int_check")
    p.return_node = (925, 750)
    p.add_title("OSC 中断类 - 本端定位", x=250, y=15, w=660)
    p.add_note("子流程: 本端 OSC 盘排查 | 源: OSC_LOF.md 步骤2-4\n"
               "环回本端OSC盘收发光口(必须串接合适衰减器) -> 告警未消失=本端OSC盘故障; 消失->查OSC↔OSCAD跳线/衰减器\n"
               "-> 查本端放大盘IOP_LOW(有->测OSCAD插损: 插损大换OSCAD盘/正常=线路故障; 无->对端问题返回主流程)",
               x=100, y=52, w=960, h=68)

    QX = 100; AX = 480
    Y = 130
    start = p.add_node("进入子流程\n(本端 OSC 盘排查)", STYLE_START, x=QX+20, y=Y, w=240, h=45); Y += 60
    a_loop = p.add_node("环回本端 OSC 盘收发光口\n(串接合适衰减器)【下站·高危】", STYLE_ACTION, x=QX, y=Y, w=270, h=70); Y += 85
    q_loop = p.add_node("环回后\n告警未消失?", STYLE_DECISION, x=QX+25, y=Y, w=220, h=80); Y += 95
    a_board = p.add_node("本端 OSC 盘故障\n更换 OSC 盘【下站·高危】", STYLE_ACTION, x=AX, y=Y-95, w=260, h=65)

    a_jump = p.add_node("检查 OSC↔OSCAD 间光纤跳线\n劣化/弯折, 衰减器配置过大;\n处理(清洁/更换/调整)", STYLE_ACTION, x=QX, y=Y, w=270, h=85); Y += 100
    q2 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=QX+25, y=Y, w=220, h=80); Y += 95
    a_iop = p.add_node("查本端接收方向放大盘\n是否有 IOP_LOW【网管】", STYLE_ACTION, x=QX, y=Y, w=270, h=65); Y += 80
    q_iop = p.add_node("有 IOP_LOW?", STYLE_DECISION, x=QX+25, y=Y, w=220, h=80); Y += 95
    a_il = p.add_node("测试 OSCAD 盘插损:\n插损过大→更换 OSCAD 盘【下站·高危】\n插损正常→线路故障, 参考线路排查", STYLE_ACTION, x=AX, y=Y-95, w=280, h=90)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=830, y=400, w=180, h=60)
    ret = p.add_node("对端问题\n返回主流程", STYLE_JUMP, x=QX+20, y=Y+20, w=240, h=55, link="osc_int_main")

    p.add_edge(start, a_loop, src_side="bottom", tgt_side="top")
    p.add_edge(a_loop, q_loop, src_side="bottom", tgt_side="top")
    # q_loop: 是(告警未消失, 右出)->换本端OSC盘->回检; 否(下出)->跳线检查
    p.add_edge(q_loop, a_board, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_board, end_ok, src_side="right", tgt_side="l_a", points=[(740, 385), (740, 430)])
    p.add_edge(q_loop, a_jump, label="否", src_side="bottom", tgt_side="top")

    p.add_edge(a_jump, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, a_iop, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="l_b", points=[(740, 500), (740, 440)])
    p.add_edge(a_iop, q_iop, src_side="bottom", tgt_side="top")
    # q_iop: 是(右出)->OSCAD插损; 否(下出)->对端问题返回
    p.add_edge(q_iop, a_il, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_il, end_ok, src_side="right", tgt_side="l_c")
    p.add_edge(a_il, ret, src_side="bottom", tgt_side="top", points=[(620, 745), (620, 755), (240, 755)])
    p.add_edge(q_iop, ret, label="否", src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=0;")
    return p


def build_osc_int_peer():
    p = Page("osc_int_peer")
    p.return_node = (925, 600)
    p.add_title("OSC 中断类 - 对端定位", x=250, y=15, w=660)
    p.add_note("子流程: 对端 OSC 盘/OSCAD 盘排查 | 源: OSC_LOF.md 步骤5\n"
               "环回对端OSC盘收发光口(必须串接合适衰减器): 对端光口出现本告警=对端OSC盘故障; 未出现=对端OSCAD盘故障",
               x=100, y=52, w=960, h=48)

    QX = 100; AX = 480
    Y = 130
    start = p.add_node("进入子流程\n(对端 OSC 盘排查)", STYLE_START, x=QX+20, y=Y, w=240, h=45); Y += 60
    a_loop = p.add_node("环回对端 OSC 盘收发光口\n(串接合适衰减器)【下站·高危】", STYLE_ACTION, x=QX, y=Y, w=270, h=70); Y += 85
    q_loop = p.add_node("对端光口出现\n本告警?", STYLE_DECISION, x=QX+25, y=Y, w=220, h=80); Y += 95
    a_osc = p.add_node("对端 OSC 盘故障\n更换对端 OSC 盘【下站·高危】", STYLE_ACTION, x=AX, y=Y-95, w=260, h=65)
    a_oscad = p.add_node("对端 OSCAD 盘故障\n更换对端 OSCAD 盘【下站·高危】", STYLE_ACTION, x=QX, y=Y, w=270, h=65)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=830, y=400, w=180, h=60)
    ret = p.add_node("仍存在\n返回主流程", STYLE_JUMP, x=QX+20, y=Y+20, w=240, h=55, link="osc_int_main")

    p.add_edge(start, a_loop, src_side="bottom", tgt_side="top")
    p.add_edge(a_loop, q_loop, src_side="bottom", tgt_side="top")
    # q_loop: 是(出现, 右出)->换对端OSC盘; 否(下出)->换对端OSCAD盘
    p.add_edge(q_loop, a_osc, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_loop, a_oscad, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_osc, end_ok, src_side="right", tgt_side="l_a", points=[(740, 385), (740, 430)])
    p.add_edge(a_oscad, end_ok, src_side="right", tgt_side="l_b", points=[(740, 470), (740, 440)])
    p.add_edge(a_oscad, ret, src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("osc_int_main", "OSC 中断类告警-主流程", build_osc_int_main),
    ("osc_int_check", "OSC 中断类-本端定位", build_osc_int_check),
    ("osc_int_peer", "OSC 中断类-对端定位", build_osc_int_peer),
]
INDEX_ENTRIES = [
    ('OSC 中断类告警(LOF/AIS/OOF)\n(3 子页面)', "osc_int_main", "left"),
]
