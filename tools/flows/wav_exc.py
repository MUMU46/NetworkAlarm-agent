# -*- coding: utf-8 -*-
"""
flows/wav_exc.py — WAV_EXC 告警(波长漂移过限)处理流程。源: 02-告警处理/WAV_EXC.md (6.326, p538)。
OPM 盘监测的波长漂移超过网管配置项「波长漂移门限」。单页线性链: 定位波道 -> 查 OTU 盘温(环境/风扇)
-> OTU 波长配置 -> 更换 OTU 盘 -> 更换 OPM 盘, 每步回检消除即结束。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION)


def build_wav_exc():
    p = Page("wav_exc")
    p.add_title("WAV_EXC 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("次要告警 | 波长漂移过限, OPM 盘监测超过「波长漂移门限」 | 影响业务正常运行 | 源: 02-告警处理/WAV_EXC.md p538\n"
               "单页线性: 定位波道 -> 查 OTU 盘温(机房环境/风扇) -> OTU 波长配置 -> 更换 OTU 盘 -> 更换 OPM 盘, 每步回检消除即结束",
               x=120, y=55, w=920, h=36)

    CX = 420
    start = p.add_node("收到 WAV_EXC 告警\n(波长漂移过限)", STYLE_START, x=330, y=110, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=330, y=195, w=260, h=55)
    a_opm = p.add_node("查看 OPM 盘告警\n确定产生该告警的波道", STYLE_ACTION, x=330, y=280, w=260, h=55)

    q_temp = p.add_node("该波道 OTU 盘\n盘温过高?", STYLE_DECISION, x=350, y=370, w=220, h=85)
    a_env = p.add_node("检查机房环境温度过高 /\n设备风扇告警, 对应处理", STYLE_ACTION, x=70, y=377.5, w=240, h=70)
    q1 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=90, y=485, w=200, h=75)

    a_cfg = p.add_node("通过网元交叉界面下发\nOTU 波长配置\n(仅波长可调 OTU 盘)【网管】", STYLE_ACTION, x=330, y=490, w=260, h=70)
    q2 = p.add_node("配置后\n告警消除?", STYLE_DECISION, x=360, y=600, w=200, h=80)
    a_otu = p.add_node("更换告警波道\n对应的 OTU 机盘【下站·高危】", STYLE_ACTION, x=360, y=715, w=200, h=55)
    q3 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=360, y=805, w=200, h=80)
    a_opm2 = p.add_node("更换 OPM 机盘\n(所有波道均漂移时)【下站·高危】", STYLE_ACTION, x=360, y=920, w=200, h=55)
    q4 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=360, y=1010, w=200, h=80)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=870, y=625, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=365, y=1125, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, a_opm, src_side="bottom", tgt_side="top")
    p.add_edge(a_opm, q_temp, src_side="bottom", tgt_side="top")
    # q_temp: 是(左出)->环境处理->回检; 否(下出)->OTU 波长配置
    p.add_edge(q_temp, a_env, label="是", src_side="left", tgt_side="right")
    p.add_edge(a_env, q1, src_side="bottom", tgt_side="top")
    # q1: 否 -> a_cfg 底部(同 y=535 水平直入); 是 -> 左通道 x=40 下行绕到 end_ok 底部
    p.add_edge(q1, a_cfg, label="否", src_side="right", tgt_side="left")
    p.add_edge(q1, end_ok, label="是", src_side="left", tgt_side="bottom", points=[(80, 523), (80, 1190), (960, 1190)])
    p.add_edge(q_temp, a_cfg, label="否", src_side="bottom", tgt_side="top")

    # 主链直下
    p.add_edge(a_cfg, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, a_otu, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_otu, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, a_opm2, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_opm2, q4, src_side="bottom", tgt_side="top")

    # 各回检消除 -> end_ok: 右出 -> 竖线(x 各异 680/700/720/740) -> 入 end_ok 左沿错位锚点
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="l_a", points=[(720, 640), (720, 637), (870, 637)])
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_b", points=[(740, 845), (740, 649), (870, 649)])
    p.add_edge(q4, end_ok, label="是", src_side="right", tgt_side="l_c", points=[(760, 1050), (760, 661), (870, 661)])

    # q4 否 -> 售后
    p.add_edge(q4, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("wav_exc", "WAV_EXC-主流程", build_wav_exc),
]
INDEX_ENTRIES = [
    ('WAV_EXC 告警\n(1 页面)', "wav_exc", "left"),
]
