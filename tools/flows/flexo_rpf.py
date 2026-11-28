# -*- coding: utf-8 -*-
"""
flows/flexo_rpf.py — FLEXO_RPF 告警(FlexO 远端物理层故障指示)处理流程。
源: 02-告警处理/FLEXO_RPF.md (章节 6.71, p218)。

FLEXO_RPF 为 FlexO 远端物理层故障指示(B08 新增): 远端 FlexO 接口产生故障时,
在发送 FlexO 开销中携带物理层故障指示, 本端接收后上报。次要告警, 业务不通。
上报点(本端)非故障点, 根因在远端 FlexO 接口的物理层故障(同质于 RDI/CSF 伴随类)。
原文处理步骤(3 步, 纯线性、无光功率测量):
  1. 进入网管定位网元/机盘/定位信息
  2. 查看对应的远端设备上报的本端故障指示告警, 检测远端设备接收是否正常
     (例如检查光模块、检查时钟配置等), 排除相应故障
  3. 告警仍存在 -> 联系售后
采用单页主流程(参照 rdi.py 的伴随类汇聚几何)。key 前缀 flexorpf(单页)。归 FlexO层。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_flexorpf_main():
    p = Page("flexorpf_main")
    p.return_node = (925, 605)
    p.add_title("FLEXO_RPF 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("次要告警 | FlexO 远端物理层故障指示(远端 FlexO 接口故障回传) | 业务不通 | 上报点非故障点 源 p218\n"
               "根因在远端: 定位 -> 查远端设备故障指示告警并排除远端物理层故障(光模块/时钟配置) -> 判消除, 仍存在联系售后",
               x=110, y=52, w=940, h=40)

    CX = 430
    start = p.add_node("收到 FLEXO_RPF 告警\n(FlexO 远端物理层故障指示\n业务不通)", STYLE_START, x=CX-150, y=110, w=300, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=210, w=260, h=55)

    # 步骤2: 查远端设备上报的本端故障指示告警, 排除远端物理层故障
    a_peer = p.add_node("查看远端设备上报的本端故障指示告警\n检测远端设备接收是否正常并排除故障\n(检查光模块 / 检查时钟配置等)",
                        STYLE_ACTION, x=CX-170, y=295, w=340, h=80)

    # 判消除
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=415, w=220, h=85)
    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=CX+210, y=430, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=545, w=210, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, a_peer, src_side="bottom", tgt_side="top")
    p.add_edge(a_peer, q_done, src_side="bottom", tgt_side="top")
    # q_done: 是(右出)->业务恢复; 否(下出)->售后
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("flexorpf_main", "FLEXO_RPF-主流程", build_flexorpf_main),
]
INDEX_ENTRIES = [
    ('FLEXO_RPF 告警\n(1 页面)', "flexorpf_main", "left"),
]
