# -*- coding: utf-8 -*-
"""
flows/crc_err.py — CRC_ERR 告警(CRC校验错误告警)处理流程。
源: 02-告警处理/CRC_ERR.md (章节 6.31, p176)。

CRC_ERR: 单盘一旦检测到CRC校验出错的MAC帧就上报, 次要告警, 造成端口业务
不稳定或丢包。可能原因: 端口协商模式配置错误 / 告警单盘与客户设备间的物理
连接问题(光纤连接器污染、跳线老化、单盘光模块或机盘故障等)。

原文处理步骤(5 步):
  1. 进入网管查看 CRC_ERR 告警, 确认网元/机盘/端口信息
  2. 检查连接端口的协商模式是否一致: 告警机盘→基础配置→OTN物理端口→
     自协商开关 设置(缺省值关), 清除告警, 观察15分钟后查看告警是否存在
  3. 告警仍存在, 用尾纤环回上报 CRC_ERR 的 Client 口业务信号(注意 Client
     口接收功率在正常范围内), 观察是否消除:
       仍存在 -> 判断为本端支路盘故障, 更换支路盘光模块或机盘, 告警应消除
       消除   -> 说明为客户侧输入故障, 转步骤4
  4. 检查告警端口接收光功率是否正常: 不在正常范围 -> 参照 IOP_LOW/IOPM_LOW
     和 IOP_HIGH/IOPM_HIGH(复用公共-光功率检查); 正常 -> 步骤5
  5. 检查告警端口对接的客户端设备硬件是否存在故障, 是则重新更换客户端数据设备

步骤4 的"测光功率→过低/过高"复用全文件唯一的公共子流程 pub_opwr。流程为
单链 + 一处本端/客户侧分流(本端分支终止于换盘回检, 客户侧分支续接接收
光功率→客户端硬件), 不压缩判断/回检, 单页主流程即可承载(参照
CRC_PACKET_LIMIT crclim_main 同族单页形态)。
key 前缀 crcerr(主流程 crcerr_main), 避免与 crcsd/crclim/lclim 等冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_crcerr_main():
    p = Page("crcerr_main")
    p.add_title("CRC_ERR 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("CRC校验错误告警(单盘检测到CRC校验出错的MAC帧即上报), 次要告警 | 源: 02-告警处理/CRC_ERR.md p176 (章节 6.31)\n"
               "造成端口业务不稳定或丢包 | 定位 -> 协商模式一致性检查(设置自协商开关+清除告警观察15分钟) -> 尾纤环回定位本端/客户侧(本端换盘/客户侧续查) -> 接收光功率(复用公共-光功率检查) -> 客户端硬件",
               x=90, y=52, w=960, h=48)

    CX = 430
    start   = p.add_node("收到 CRC_ERR 告警\n(CRC校验错误告警)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1      = p.add_node("进入网管查看告警\n确认网元/机盘/端口信息\n(单盘检测到CRC校验\n出错的MAC帧上报)", STYLE_ACTION, x=CX-130, y=160, w=260, h=65)

    # 步骤2: 连接端口协商模式是否一致
    q_neg   = p.add_node("连接端口\n协商模式是否一致?", STYLE_DECISION, x=CX-120, y=250, w=240, h=90)
    a_neg   = p.add_node("设置自协商开关\n(告警机盘→基础配置→\nOTN物理端口→自协商开关)\n缺省值关, 清除告警\n观察15分钟", STYLE_ACTION, x=CX-130, y=370, w=260, h=95)
    q_done2 = p.add_node("清除告警后观察15分钟\n告警消除?", STYLE_DECISION, x=CX-120, y=500, w=240, h=80)

    # 步骤3: 尾纤环回 Client 口定位本端/客户侧
    a_loop  = p.add_node("用尾纤环回 上报CRC_ERR告警的\nClient口业务信号\n(注意Client口接收功率\n在正常范围内)", STYLE_ACTION, x=CX-130, y=615, w=260, h=85)
    q_loop  = p.add_node("环回后\nCRC_ERR告警\n是否消除?", STYLE_DECISION, x=CX-120, y=725, w=240, h=90)

    # 本端分支(环回后仍存在): 更换支路盘光模块或机盘
    a_board = p.add_node("判断为本端支路盘故障\n更换支路盘光模块或机盘", STYLE_ACTION, x=30, y=738, w=240, h=64)
    q_done3 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=45, y=880, w=210, h=70)

    # 客户侧分支(环回后消除): 步骤4 检查接收光功率 -> 复用公共子流程 pub_opwr
    j_opwr  = p.add_node("客户侧输入故障\n检查告警端口接收光功率\n(复用公共-光功率检查)", STYLE_JUMP, x=CX-140, y=860, w=280, h=60, link="pub_opwr")
    q_done4 = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=CX-120, y=940, w=240, h=80)

    # 步骤5: 客户端设备硬件是否存在故障
    q_client= p.add_node("告警端口对接的\n客户端设备硬件\n是否存在故障?", STYLE_DECISION, x=CX-130, y=1045, w=260, h=95)
    a_client= p.add_node("更换客户端数据设备", STYLE_ACTION, x=620, y=1060, w=220, h=65)
    q_done5 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=630, y=1175, w=200, h=80)

    # 终止节点: end_ok 右置接 4 条"是"(协商模式/换盘/光功率/客户端 各回检后消除); end_b 主列底部接穷尽分支
    end_ok  = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=720, y=800, w=180, h=60)
    end_b   = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-95, y=1185, w=190, h=60)

    # ---- 边 ----
    # 主列下行: 定位 -> 协商模式判断 -> (是)设置自协商开关 -> 回检 -> 环回 -> 环回判断
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_neg, src_side="bottom", tgt_side="top")
    p.add_edge(q_neg, a_neg, label="否,不一致", src_side="bottom", tgt_side="top")
    p.add_edge(a_neg, q_done2, src_side="bottom", tgt_side="top")
    # q_done2: 是(右出)->end_ok 顶部(经 end_ok 中线 x=810 下落); 否(下出)->a_loop
    p.add_edge(q_done2, end_ok, label="是", src_side="right", tgt_side="top",
               points=[(810, 540)])
    p.add_edge(q_done2, a_loop, label="否", src_side="bottom", tgt_side="top")
    # q_neg: 否(左出)->绕左侧通道 x=270 直下到 a_loop 左侧(跳过 a_neg/q_done2)
    p.add_edge(q_neg, a_loop, label="是,一致", src_side="left", tgt_side="left",
               points=[(270, 295), (270, 657)])
    p.add_edge(a_loop, q_loop, src_side="bottom", tgt_side="top")

    # q_loop: 未消除/本端(左出)->a_board; 消除/客户侧(下出)->j_opwr(主列续接步骤4)
    p.add_edge(q_loop, a_board, label="未消除\n(本端)", src_side="left", tgt_side="right")
    p.add_edge(q_loop, j_opwr, label="消除\n(客户侧)", src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q_done3, src_side="bottom", tgt_side="top")
    # q_done3: 是(右出)->end_ok 左侧(同高横入); 否(下出)->end_b(左通道)
    p.add_edge(q_done3, end_ok, label="是", src_side="left", tgt_side="right", points=[(35, 915), (35, 1280), (910, 1280), (910, 830)])
    p.add_edge(q_done3, end_b, label="否", src_side="bottom", tgt_side="left",
               points=[(150, 1215)])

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
    p.add_edge(q_done5, end_b, label="否", src_side="left", tgt_side="right",
               points=[(630, 1215)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("crcerr_main", "CRC_ERR-主流程", build_crcerr_main),
]
INDEX_ENTRIES = [
    ('CRC_ERR 告警\n(1 页面)', "crcerr_main", "left"),
]
