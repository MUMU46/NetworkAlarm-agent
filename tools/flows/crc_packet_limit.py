# -*- coding: utf-8 -*-
"""
flows/crc_packet_limit.py — CRC_PACKET_LIMIT 告警(CRC门限告警)处理流程。
源: 02-告警处理/CRC_PACKET_LIMIT.md (章节 6.32, p177)。

CRC_PACKET_LIMIT: 支路盘收到的 CRC 校验错包达到系统设定的门限值时上报,
紧急告警, 业务丢包或中断。可能原因: 端口协商模式配置错误 / 告警单盘与客户
设备间的物理连接问题(光纤连接器污染、跳线老化、单盘光模块或机盘故障等)。

原文处理步骤(5 步):
  1. 进入网管查看 CRC_PACKET_LIMIT 告警, 确认网元/机盘/端口信息
  2. 检查连接端口的协商模式是否一致: 告警机盘→基础配置→OTN物理端口→
     自协商开关 设置(缺省值关), 清除告警, 观察15分钟后查看告警是否存在
  3. 告警仍存在, 用尾纤环回上报 CRC_PACKET_LIMIT 的 Client 口业务信号
     (注意 Client 口接收功率在正常范围内), 观察是否消除:
       仍存在 -> 判断为本端支路盘故障, 更换支路盘光模块或机盘, 告警应消除
       消除   -> 说明为客户侧输入故障, 转步骤4
  4. 检查告警端口接收光功率是否正常: 不在正常范围 -> 参照 IOP_LOW/IOPM_LOW
     和 IOP_HIGH/IOPM_HIGH(复用公共-光功率检查); 正常 -> 步骤5
  5. 检查告警端口对接的客户端设备硬件是否存在故障, 是则更换客户端数据设备

步骤4 的"测光功率→过低/过高"复用全文件唯一的公共子流程 pub_opwr。流程为
单链 + 一处本端/客户侧分流(本端分支终止于换盘回检, 客户侧分支续接接收
光功率→客户端硬件), 不压缩判断/回检, 单页主流程即可承载。
key 前缀 crclim(主流程 crclim_main), 避免与 crcsd/csf 等冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_crclim_main():
    p = Page("crclim_main")
    p.return_node = (920, 1380)
    p.add_title("CRC_PACKET_LIMIT 告警处理 - 主流程", x=270, y=20, w=660)
    p.add_note("CRC门限告警(支路盘收到的CRC校验错包达到系统设定的门限值), 紧急告警 | 源: 02-告警处理/CRC_PACKET_LIMIT.md p177 (章节 6.32)\n"
               "业务丢包或中断 | 定位 -> 协商模式一致性检查(设置自协商开关+清除告警观察15分钟) -> 尾纤环回定位本端/客户侧(本端换盘/客户侧续查) -> 接收光功率(复用公共-光功率检查) -> 客户端硬件",
               x=110, y=57, w=960, h=48)

    CX = 430
    start   = p.add_node("收到 CRC_PACKET_LIMIT 告警\n(CRC门限告警)", STYLE_START, x=320, y=155, w=260, h=55)
    s1      = p.add_node("进入网管查看告警\n确认网元/机盘/端口信息\n(支路盘CRC校验错包超门限)", STYLE_ACTION, x=320, y=230, w=260, h=65)

    # 步骤2: 连接端口协商模式是否一致
    q_neg   = p.add_node("连接端口\n协商模式是否一致?", STYLE_DECISION, x=330, y=320, w=240, h=90)
    a_neg   = p.add_node("设置自协商开关\n(告警机盘→基础配置→\nOTN物理端口→自协商开关)\n缺省值关, 清除告警\n观察15分钟", STYLE_ACTION, x=320, y=440, w=260, h=95)
    q_done2 = p.add_node("清除告警后观察15分钟\n告警消除?", STYLE_DECISION, x=330, y=570, w=240, h=80)

    # 步骤3: 尾纤环回 Client 口定位本端/客户侧
    a_loop  = p.add_node("用尾纤环回 上报CRC_PACKET_LIMIT告警的\nClient口业务信号\n(注意Client口接收功率\n在正常范围内)", STYLE_ACTION, x=320, y=685, w=260, h=85)
    q_loop  = p.add_node("环回后\nCRC_PACKET_LIMIT告警\n是否消除?", STYLE_DECISION, x=330, y=795, w=240, h=90)

    # 本端分支(环回后仍存在): 更换支路盘光模块或机盘
    a_board = p.add_node("判断为本端支路盘故障\n更换支路盘光模块或机盘", STYLE_ACTION, x=20, y=808, w=240, h=64)
    q_done3 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=35, y=925, w=210, h=70)

    # 客户侧分支(环回后消除): 步骤4 检查接收光功率 -> 复用公共子流程 pub_opwr
    j_opwr  = p.add_node("客户侧输入故障\n检查告警端口接收光功率\n(复用公共-光功率检查)", STYLE_JUMP, x=310, y=930, w=280, h=60, link="pub_opwr")
    q_done4 = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=330, y=1005, w=240, h=80)

    # 步骤5: 客户端设备硬件是否存在故障
    q_client= p.add_node("告警端口对接的\n客户端设备硬件\n是否存在故障?", STYLE_DECISION, x=320, y=1115, w=260, h=95)
    a_client= p.add_node("更换客户端数据设备", STYLE_ACTION, x=640, y=1130, w=220, h=65)
    q_done5 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=650, y=1245, w=200, h=80)

    # 终止节点: end_ok 右置接 4 条"是"(协商模式/换盘/光功率/客户端 各回检后消除); end_b 主列底部接穷尽分支
    end_ok  = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=740, y=870, w=180, h=60)
    end_b   = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=355, y=1255, w=190, h=60)

    # ---- 边 ----
    # 主列下行: 定位 -> 协商模式判断 -> (是)设置自协商开关 -> 回检 -> 环回 -> 环回判断
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_neg, src_side="bottom", tgt_side="top")
    p.add_edge(q_neg, a_neg, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_neg, q_done2, src_side="bottom", tgt_side="top")
    # q_done2: 是(右出)->end_ok 顶部(经 end_ok 中线 x=810 下落); 否(下出)->a_loop
    p.add_edge(q_done2, end_ok, label="是", src_side="right", tgt_side="top", points=[(830, 610)])
    p.add_edge(q_done2, a_loop, label="否", src_side="bottom", tgt_side="top")
    # q_neg: 否(左出)->绕左侧通道 x=270 直下到 a_loop 左侧(跳过 a_neg/q_done2)
    p.add_edge(q_neg, a_loop, label="否", src_side="left", tgt_side="left", points=[(290, 365), (290, 727)])
    p.add_edge(a_loop, q_loop, src_side="bottom", tgt_side="top")

    # q_loop: 未消除/本端(左出)->a_board; 消除/客户侧(下出)->j_opwr(主列续接步骤4)
    p.add_edge(q_loop, a_board, label="未消除\n(本端)", src_side="left", tgt_side="right")
    p.add_edge(q_loop, j_opwr, label="消除\n(客户侧)", src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q_done3, src_side="bottom", tgt_side="top")
    # q_done3: 是(右出)->end_ok 左侧(同高横入, y=830 处于 q_loop 与 j_opwr 间隙); 否(下出)->end_b(左通道)
    p.add_edge(q_done3, end_ok, label="是", src_side="left", tgt_side="right", points=[(25, 960), (25, 1355), (950, 1355), (950, 900)])
    p.add_edge(q_done3, end_b, label="否", src_side="bottom", tgt_side="left")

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
    p.add_edge(q_done5, end_b, label="否", src_side="left", tgt_side="right", points=[(650, 1285)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("crclim_main", "CRC_PACKET_LIMIT-主流程", build_crclim_main),
]
INDEX_ENTRIES = [
    ('CRC_PACKET_LIMIT 告警\n(1 页面)', "crclim_main", "left"),
]
