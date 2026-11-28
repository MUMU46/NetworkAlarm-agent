# -*- coding: utf-8 -*-
"""
flows/pk_los.py — PK_LOS 告警(丢包率过限)处理流程。
源: 02-告警处理/PK_LOS.md (章节 6.209, p395)。

PK_LOS: 一定时间范围内客户侧支路盘接口统计丢包个数超过机盘设置的丢包门限时
上报, 接口丢包门限设置范围 0~65535, 默认 65535(建议默认值)。紧急告警,
造成端口业务不稳定或中断。

原文处理步骤(6 步):
  1. 进入网管查看 PK_LOS 告警, 确认网元/机盘/定位信息
  2. 检查最大帧长设置参数是否一致: 告警机盘→基础配置→以太主接口→最大帧长度
     调整帧长(缺省值 9600), 并清空网元性能, 观察 15 分钟确认告警是否再现
  3. 用尾纤环回上报 PK_LOS 的 Client 口业务信号(注意 Client 口接收功率在
     正常范围内), 观察 PK_LOS 是否消除:
       仍存在 -> 判断为本端支路盘故障, 更换支路盘光模块或机盘, 告警应消除
       消除   -> 说明为客户侧输入故障, 转步骤4
  4. 检查告警端口接收光功率是否正常: 不在正常范围 -> 参照 IOP_LOW/IOPM_LOW
     和 IOP_HIGH/IOPM_HIGH(复用公共-光功率检查); 正常 -> 步骤5
  5. 检查告警端口对接的客户端设备硬件是否存在故障, 是则更换客户端数据设备
  6. 告警仍存在 -> 联系烽火通信售后维护工程师

步骤4 的"测光功率→过低/过高"复用全文件唯一的公共子流程 pub_opwr。流程为
单链 + 一处本端/客户侧分流(本端分支终止于换盘回检, 客户侧分支续接接收
光功率→客户端硬件), 不压缩判断/回检, 单页主流程即可承载。
key 前缀 pklos(主流程 pklos_main), 避免与 pktsd/pcsbip 冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_pklos_main():
    p = Page("pklos_main")
    p.return_node = (940, 1470)
    p.add_title("PK_LOS 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("丢包率过限(一定时间范围内客户侧支路盘接口统计丢包个数超过机盘设置的丢包门限, 门限范围0~65535, 默认65535), 紧急告警 | 源: 02-告警处理/PK_LOS.md p395 (章节 6.209)\n"
               "造成端口业务不稳定或中断 | 定位 -> 最大帧长一致性检查(调整+清空性能观察15分钟) -> 尾纤环回定位本端/客户侧(本端换盘/客户侧续查) -> 接收光功率(复用公共-光功率检查) -> 客户端硬件",
               x=90, y=52, w=960, h=48)

    CX = 430
    start   = p.add_node("收到 PK_LOS 告警\n(丢包率过限)", STYLE_START, x=410, y=140, w=260, h=55)
    s1      = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息\n(客户侧支路盘接口统计丢包)", STYLE_ACTION, x=410, y=215, w=260, h=65)

    # 步骤2: 最大帧长设置参数是否一致 (不一致->调整; 一致->直接环回)
    q_frame = p.add_node("最大帧长设置参数\n不一致?", STYLE_DECISION, x=420, y=305, w=240, h=90)
    a_frame = p.add_node("调整最大帧长设置\n(缺省值9600)\n网元管理器→告警机盘→\n基础配置→以太主接口\n并清空网元性能", STYLE_ACTION, x=410, y=425, w=260, h=95)
    q_done2 = p.add_node("帧长调整后\n观察15分钟\n告警消除?", STYLE_DECISION, x=420, y=555, w=240, h=80)

    # 步骤3: 尾纤环回 Client 口定位本端/客户侧
    a_loop  = p.add_node("用尾纤环回 上报PK_LOS告警的\nClient口业务信号\n(注意Client口接收功率\n在正常范围内)", STYLE_ACTION, x=410, y=670, w=260, h=85)
    q_loop  = p.add_node("环回后\nPK_LOS告警\n是否消除?", STYLE_DECISION, x=420, y=780, w=240, h=90)

    # 本端分支(环回后仍存在): 更换支路盘光模块或机盘
    a_board = p.add_node("判断为本端支路盘故障\n更换支路盘光模块或机盘", STYLE_ACTION, x=70, y=793, w=240, h=64)
    q_done3 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=85, y=929, w=210, h=70)

    # 客户侧分支(环回后消除): 步骤4 检查接收光功率 -> 复用公共子流程 pub_opwr
    j_opwr  = p.add_node("客户侧输入故障\n检查告警端口接收光功率\n(复用公共-光功率检查)", STYLE_JUMP, x=400, y=915, w=280, h=60, link="pub_opwr")
    q_done4 = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=420, y=990, w=240, h=80)

    # 步骤5: 客户端设备硬件是否存在故障
    q_client= p.add_node("告警端口对接的\n客户端设备硬件\n是否存在故障?", STYLE_DECISION, x=410, y=1100, w=260, h=95)
    a_client= p.add_node("更换客户端数据设备", STYLE_ACTION, x=730, y=1115, w=220, h=65)
    q_done5 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=740, y=1230, w=200, h=80)

    # 终止节点: end_ok 右置接 4 条"是"(帧长/换盘/光功率/客户端 各回检后消除); end_b 主列底部接穷尽分支(步骤6)
    end_ok  = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=830, y=855, w=180, h=60)
    end_b   = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=445, y=1240, w=190, h=60)

    # ---- 边 ----
    # 主列下行: 定位 -> 帧长判断 -> (是)调整 -> 帧长回检 -> 环回 -> 环回判断
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_frame, src_side="bottom", tgt_side="top")
    p.add_edge(q_frame, a_frame, label="是,不一致", src_side="bottom", tgt_side="top")
    p.add_edge(a_frame, q_done2, src_side="bottom", tgt_side="top")
    # q_done2: 是(右出)->end_ok 顶部(经 end_ok 中线 x=810 下落); 否(下出)->a_loop
    p.add_edge(q_done2, end_ok, label="是", src_side="right", tgt_side="top", points=[(920, 595)])
    p.add_edge(q_done2, a_loop, label="否", src_side="bottom", tgt_side="top")
    # q_frame: 否(左出)->绕左侧通道 x=270 直下到 a_loop 左侧(跳过 a_frame/q_done2)
    p.add_edge(q_frame, a_loop, label="否,一致", src_side="left", tgt_side="left", points=[(380, 350), (380, 712)])
    p.add_edge(a_loop, q_loop, src_side="bottom", tgt_side="top")

    # q_loop: 未消除/本端(左出)->a_board; 消除/客户侧(下出)->j_opwr(主列续接步骤4)
    p.add_edge(q_loop, a_board, label="未消除\n(本端)", src_side="left", tgt_side="right")
    p.add_edge(q_loop, j_opwr, label="消除\n(客户侧)", src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q_done3, src_side="bottom", tgt_side="top")
    # q_done3: 是(右出)->end_ok 左侧(同高横入, y=830 处于 q_loop 与 j_opwr 间隙); 否(下出)->end_b(左通道)
    p.add_edge(q_done3, end_ok, label="是", src_side="left", tgt_side="right", points=[(75, 964), (75, 1340), (1040, 1340), (1040, 885)])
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
    p.add_edge(q_done5, end_b, label="否", src_side="left", tgt_side="right", points=[(740, 1270)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("pklos_main", "PK_LOS-主流程", build_pklos_main),
]
INDEX_ENTRIES = [
    ('PK_LOS 告警\n(1 页面)', "pklos_main", "left"),
]
