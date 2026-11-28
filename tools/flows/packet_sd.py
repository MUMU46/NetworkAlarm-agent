# -*- coding: utf-8 -*-
"""
flows/packet_sd.py — PACKET_SD 告警(包信号劣化, Packet Signal Degrade)处理流程。
源: 02-告警处理/PACKET_SD.md (章节 6.203, p389)。

PACKET_SD: 本端支路盘接入 GE/10GE/40GE/100GE 业务, 当本端 RX_CRCERR 错包与接收总包数
之比超过信号劣化门限时上报, 仅在支路盘客户侧检测。主要告警; 若告警支路盘与对端支路盘
均开启双向断或均使能 ALS, 则业务中断。可触发下游 GFP_CSF / OPU_CSF。

原文处理步骤(5 步):
  1. 进入网管查看 PACKET_SD 告警, 确认网元/机盘/定位信息
  2. 检查对应支路盘接口信号劣化门限是否配置过低(缺省值 20, 一般无需修改);
     网元管理器→告警机盘→开销管理→数据业务 调整门限; 仍存在 -> 步骤3
  3. 用尾纤环回上报 PACKET_SD 的 Client 口业务信号(注意 Client 口接收功率在正常范围内),
     观察 PACKET_SD 是否消除:
       仍存在 -> 本端支路盘故障, 更换支路盘光模块或机盘, 告警应消除
       消除   -> 客户侧输入故障, 转步骤4
  4. 检查告警端口接收光功率是否正常: 不在正常范围 -> 参照 IOP_LOW/IOP_HIGH(复用公共-光功率检查);
     正常 -> 步骤5
  5. 检查告警端口对接的客户端设备硬件是否存在故障, 是则更换客户端数据设备

步骤4 的"测光功率→过低/过高"复用全文件唯一的公共子流程 pub_opwr。流程为单链 + 一处本端/
客户侧分流(本端分支终止于换盘回检, 客户侧分支续接接收光功率→客户端硬件), 不压缩判断/回检,
单页主流程即可承载。key 前缀 pktsd(主流程 pktsd_main)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_pktsd_main():
    p = Page("pktsd_main")
    p.return_node = (900, 1390)
    p.add_title("PACKET_SD 告警处理 - 主流程", x=290, y=15, w=660)
    p.add_note("包信号劣化(支路盘客户侧 RX_CRCERR 错包占比超门限), 主要告警 | 源: 02-告警处理/PACKET_SD.md p389 (章节 6.203)\n"
               "开双向断/使能 ALS 时业务中断 | 定位 -> 信号劣化门限过低检查 -> 尾纤环回定位本端/客户侧(本端换盘/客户侧续查) -> 接收光功率(复用公共-光功率检查) -> 客户端硬件",
               x=130, y=52, w=960, h=48)

    CX = 430
    start   = p.add_node("收到 PACKET_SD 告警\n(包信号劣化)", STYLE_START, x=340, y=130, w=260, h=55)
    s1      = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息\n(支路盘客户侧检测)", STYLE_ACTION, x=340, y=205, w=260, h=65)

    # 步骤2: 信号劣化门限是否配置过低
    q_thr   = p.add_node("对应支路盘接口\n信号劣化门限\n是否配置过低?", STYLE_DECISION, x=350, y=295, w=240, h=90)
    a_thr   = p.add_node("调整信号劣化门限\n(缺省值20, 一般无需修改)\n网元管理器→告警机盘→\n开销管理→数据业务", STYLE_ACTION, x=340, y=415, w=260, h=80)
    q_done2 = p.add_node("门限调整后\n告警消除?", STYLE_DECISION, x=350, y=530, w=240, h=80)

    # 步骤3: 尾纤环回 Client 口定位本端/客户侧
    a_loop  = p.add_node("用尾纤环回 上报PACKET_SD告警的\nClient口业务信号\n(注意Client口接收功率\n在正常范围内)", STYLE_ACTION, x=340, y=645, w=260, h=85)
    q_loop  = p.add_node("环回后\nPACKET_SD告警\n是否消除?", STYLE_DECISION, x=350, y=755, w=240, h=90)

    # 本端分支(环回后仍存在): 更换支路盘光模块或机盘
    a_board = p.add_node("判断为本端支路盘故障\n更换支路盘光模块或机盘", STYLE_ACTION, x=10, y=768, w=240, h=64)
    q_done3 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=25, y=860, w=210, h=70)

    # 客户侧分支(环回后消除): 步骤4 检查接收光功率 -> 复用公共子流程 pub_opwr
    j_opwr  = p.add_node("客户侧输入故障\n检查告警端口接收光功率\n(复用公共-光功率检查)", STYLE_JUMP, x=330, y=905, w=280, h=60, link="pub_opwr")
    q_done4 = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=350, y=980, w=240, h=80)

    # 步骤5: 客户端设备硬件是否存在故障
    q_client= p.add_node("告警端口对接的\n客户端设备硬件\n是否存在故障?", STYLE_DECISION, x=340, y=1100, w=260, h=95)
    a_client= p.add_node("更换客户端数据设备", STYLE_ACTION, x=660, y=1115, w=220, h=65)
    q_done5 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=670, y=1220, w=200, h=80)

    # 终止节点: end_ok 右置接 4 条"是"(门限/换盘/光功率/客户端 各回检后消除); end_b 主列底部接穷尽分支
    end_ok  = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=760, y=845, w=180, h=60)
    end_b   = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=375, y=1230, w=190, h=60)

    # ---- 边 ----
    # 主列下行: 定位 -> 门限判断 -> (是)调整 -> 门限回检 -> 环回 -> 环回判断
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_thr, src_side="bottom", tgt_side="top")
    p.add_edge(q_thr, a_thr, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_thr, q_done2, src_side="bottom", tgt_side="top")
    # q_done2: 是(右出)->end_ok 顶部(经 end_ok 中线 x=810 下落); 否(下出)->a_loop
    p.add_edge(q_done2, end_ok, label="是", src_side="right", tgt_side="top", points=[(850, 570)])
    p.add_edge(q_done2, a_loop, label="否", src_side="bottom", tgt_side="top")
    # q_thr: 否(左出)->绕左侧通道 x=270 直下到 a_loop 左侧(跳过 a_thr/q_done2)
    p.add_edge(q_thr, a_loop, label="否", src_side="left", tgt_side="left", points=[(310, 340), (310, 687)])
    p.add_edge(a_loop, q_loop, src_side="bottom", tgt_side="top")

    # q_loop: 未消除/本端(左出)->a_board; 消除/客户侧(下出)->j_opwr(主列续接步骤4)
    p.add_edge(q_loop, a_board, label="未消除\n(本端)", src_side="left", tgt_side="right")
    p.add_edge(q_loop, j_opwr, label="消除\n(客户侧)", src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q_done3, src_side="bottom", tgt_side="top")
    # q_done3: 是(右出)->end_ok 左侧(同高横入, y=830 处于 q_loop 与 j_opwr 间隙); 否(下出)->end_b(左通道)
    p.add_edge(q_done3, end_ok, label="是", src_side="left", tgt_side="right", points=[(15, 895), (15, 1350), (950, 1350), (950, 875)])
    p.add_edge(q_done3, end_b, label="否", src_side="right", tgt_side="left")

    # 客户侧续接: j_opwr(跳 pub_opwr) -> 光功率回检 -> (否)客户端硬件判断
    p.add_edge(j_opwr, q_done4, src_side="bottom", tgt_side="top")
    # q_done4: 是(右出)->end_ok 底部偏左 b_left(通道 x=756 上行); 否(下出)->q_client
    p.add_edge(q_done4, end_ok, label="是", src_side="right", tgt_side="b_left")
    p.add_edge(q_done4, q_client, label="否", src_side="bottom", tgt_side="top")

    # 步骤5: q_client 是(右出)->a_client->q_done5; 否(下出)->end_b(主列直下)
    p.add_edge(q_client, a_client, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_client, end_b, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_client, q_done5, src_side="bottom", tgt_side="top")
    # q_done5: 是(右出)->end_ok 底部偏右 b_right(通道 x=864 上行); 否(左出)->end_b 右侧
    p.add_edge(q_done5, end_ok, label="是", src_side="right", tgt_side="b_right")
    p.add_edge(q_done5, end_b, label="否", src_side="left", tgt_side="right", points=[(670, 1260)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("pktsd_main", "PACKET_SD-主流程", build_pktsd_main),
]
INDEX_ENTRIES = [
    ('PACKET_SD 告警\n(1 页面)', "pktsd_main", "left"),
]
