# -*- coding: utf-8 -*-
"""
flows/laser_tf.py — LASER_TF 告警(激光器发送失效)处理流程。源: 02-告警处理/LASER_TF.md。
[运维补充: 旧手工图页2] 融入查 LASER_BIAS(激光器偏置电流)性能 + 软件复位/重新插拔 两步。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                 STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)

def build_laser_tf():
    p = Page("laser_tf")
    p.add_title("LASER_TF 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | 激光器停止工作 | 光模块或机盘故障 | 源: 02-告警处理/LASER_TF.md p250\n"
               "[运维补充: 旧手工图页2] 定位后先查 LASER_BIAS(激光器偏置电流)性能, 换模块无效再软件复位/重新插拔, 最后换机盘",
               x=120, y=55, w=920, h=36)

    CX = 430
    start = p.add_node("收到 LASER_TF 告警\n(激光器发送失效)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=170, w=260, h=55)
    # [运维补充: 旧手工图页2] 查 LASER_BIAS 偏置电流性能
    a_bias = p.add_node("查 LASER_BIAS\n(激光器偏置电流)性能【网管】", STYLE_ACTION, x=CX-130, y=255, w=260, h=55)

    q_hot = p.add_node("激光器光模块\n支持热插拔?", STYLE_DECISION, x=CX-110, y=345, w=220, h=90)
    a_mod = p.add_node("更换激光器模块", STYLE_ACTION, x=CX-110, y=465, w=220, h=50)

    q1 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=555, w=200, h=85)
    # [运维补充: 旧手工图页2] 换模块无效 -> 软件复位或重新插拔
    a_reset = p.add_node("软件复位或\n重新插拔激光器模块", STYLE_ACTION, x=CX-100, y=675, w=200, h=50)
    q2 = p.add_node("复位后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=760, w=200, h=85)
    a_board = p.add_node("更换告警机盘", STYLE_ACTION, x=CX-100, y=880, w=200, h=50)
    q3 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=965, w=200, h=85)

    end_ok = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=CX+230, y=567.5, w=160, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-380, y=1080, w=170, h=60)

    # 边
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, a_bias, src_side="bottom", tgt_side="top")
    p.add_edge(a_bias, q_hot, src_side="bottom", tgt_side="top")
    # 支持热插拔 -> 换模块 -> 判断仍存在?; 不支持 -> 直接判断仍存在? (从 q1 左侧入)
    p.add_edge(q_hot, a_mod, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_mod, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q_hot, q1, label="否", src_side="left", tgt_side="left", points=[(260, 390), (260, 598)])
    # 换模块后仍存在 -> 软件复位/重新插拔 -> 再判断
    p.add_edge(q1, a_reset, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_reset, q2, src_side="bottom", tgt_side="top")
    # 复位后仍存在 -> 换机盘 -> 再判断
    p.add_edge(q2, a_board, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q3, src_side="bottom", tgt_side="top")
    # 各阶段消除 -> 业务恢复
    p.add_edge(q1, end_ok, label="否", src_side="right", tgt_side="left")
    p.add_edge(q2, end_ok, label="否", src_side="right", tgt_side="right",
               points=[(860, 802), (860, 590)])
    p.add_edge(q3, end_ok, label="否", src_side="right", tgt_side="bottom",
               points=[(880, 1007), (880, 630)])
    # 换盘后仍存在 -> 售后
    p.add_edge(q3, end_b, label="是", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("laser_tf", "LASER_TF-主流程", build_laser_tf),
]
INDEX_ENTRIES = [
    ('LASER_TF 告警\n(1 页面)', "laser_tf", "left"),
]
