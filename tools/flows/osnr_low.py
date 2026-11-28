# -*- coding: utf-8 -*-
"""
flows/osnr_low.py — OSNR_LOW 告警(信噪比过低)处理流程。源: 02-告警处理/OSNR_LOW.md
(章节 6.171, p357)。

OPM 盘检测到任一波信号信噪比超过 OSNR 劣化门限。排查链(先软后硬):
门限设置(按 FEC 类型/波道速率, 接收端通常 15dB) -> 在线光谱测试分流:
所有波道均低(线路劣化/放大盘故障, 逆流向逐点测功率) / 仅个别波道低(该波
OTU 盘相关: FEC 设置/跳线劣化/功率设置/盘体) -> 换本端 OTU 盘 -> 换对端
OTU 盘 -> 售后。
2026-08-21 前无独立流程页(sm_bei_sd/sm_bei_es_limit 以 action 承载), 本模块补齐。
key 前缀 osnr(主流程 osnr_main)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)

_QX, _AX, _Y0, _DY = 200, 560, 100, 115
_HEAD = 120


def build_osnr_main():
    p = Page("osnr_main")
    p.add_title("OSNR_LOW - 主流程", x=330, y=15, w=520)
    p.add_note("信噪比过低(OPM 盘检测任一波信号信噪比超 OSNR 劣化门限) | 源: 02-告警处理/OSNR_LOW.md p357\n"
               "门限核查(软) -> 在线光谱测试分流: 所有波道均低=线路劣化/放大盘故障(逆流向逐点测功率); "
               "仅个别波道低=该波 OTU 盘相关 -> 换本端 OTU 盘 -> 换对端 OTU 盘 -> 售后",
               x=150, y=52, w=900, h=48)

    start = p.add_node("收到 OSNR_LOW 告警\n(信噪比过低)", STYLE_START, x=_QX - 20, y=_Y0, w=240, h=40)
    s1 = p.add_node("网管网管系统查看告警\n确定产生该告警的机盘", STYLE_ACTION, x=_QX - 20, y=_Y0 + 50, w=240, h=50)

    checks = [
        ("网管设置的信噪比门限\n设置过高?",
         "按各波 OTU 盘 FEC 类型、波道速率\n设置合适的 OSNR 劣化门限值\n(接收端通常设为 15dB)"),
        ("在线光谱测试:\n所有波道信噪比均低于门限?",
         "发端至收端光纤线路劣化或放大盘故障:\n从本端逆着信号流向依次测量\n各功率监测点, 找出功率异常点"),
        ("仅某波/某几波\n信噪比低于门限?",
         "依次检查该波 OTU 盘相关: FEC 设置不对/\n光纤跳线劣化/功率设置不对/OTU 盘故障\n并对应处理"),
    ]
    q_ids, a_ids = [], []
    for i, (qtxt, atxt) in enumerate(checks):
        qy = _Y0 + _HEAD + i * _DY
        q_ids.append(p.add_node(qtxt, STYLE_DECISION, x=_QX, y=qy, w=230, h=80))
        a_ids.append(p.add_node(atxt, STYLE_ACTION, x=_AX, y=qy + 5, w=250, h=75))
    for i in range(len(checks)):
        qy = _Y0 + _HEAD + i * _DY
        p.add_edge(q_ids[i], a_ids[i], label="是", src_side="right", tgt_side="left")
        p.add_edge(a_ids[i], q_ids[i], src_side="top", tgt_side="right",
                   points=[(_AX + 125, qy - 3), (_QX + 230, qy - 3)])
        if i + 1 < len(checks):
            p.add_edge(q_ids[i], q_ids[i + 1], label="否", src_side="bottom", tgt_side="top")

    # 换盘链 (原文步骤4-6): 每步处置后回检, 主列下行; 处置在右列
    q4y, q5y, q6y = 560, 690, 820
    q_end1 = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=_QX, y=q4y, w=200, h=70)
    a4 = p.add_node("更换该波道\n本端 OTU 机盘", STYLE_ACTION, x=_AX, y=q4y + 5, w=220, h=60)
    q_end2 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=_QX, y=q5y, w=200, h=70)
    a5 = p.add_node("更换对端站点\nOTU 盘", STYLE_ACTION, x=_AX, y=q5y + 5, w=220, h=60)
    q_end3 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=_QX, y=q6y, w=200, h=70)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=_AX, y=q6y + 5, w=210, h=60)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=_QX, y=q6y + 110, w=180, h=55)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_ids[0], src_side="bottom", tgt_side="top")
    p.add_edge(q_ids[2], q_end1, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_end1, a4, label="是", src_side="right", tgt_side="left")
    # a4/a5 处置后经中间通道 x=480/490 下行回检 (出口抬高 exitY=0.75 避开同侧入边)
    p.add_edge(a4, q_end2, anchors="exitX=0;exitY=0.75;entryX=1;entryY=0.3;",
               points=[(480, q4y + 52), (480, q5y + 21)])
    p.add_edge(q_end2, a5, label="是", src_side="right", tgt_side="left")
    p.add_edge(a5, q_end3, anchors="exitX=0;exitY=0.75;entryX=1;entryY=0.3;",
               points=[(490, q5y + 52), (490, q6y + 21)])
    p.add_edge(q_end3, end_b, label="是", src_side="right", tgt_side="left")
    # 三处「已消除」经左通道 x=110 汇入 end_ok 左沿 (entryY 错开防同锚点方向冲突)
    for (src, cy), ey in zip(((q_end1, q4y + 35), (q_end2, q5y + 35), (q_end3, q6y + 35)),
                             (0.2, 0.5, 0.8)):
        p.add_edge(src, end_ok, label="否,已消除",
                   anchors=f"exitX=0;exitY=0.5;entryX=0;entryY={ey};",
                   points=[(110, cy)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("osnr_main", "OSNR_LOW-主流程", build_osnr_main),
]
INDEX_ENTRIES = [
    ('OSNR_LOW 告警\n(1 页面)', "osnr_main", "left"),
]
