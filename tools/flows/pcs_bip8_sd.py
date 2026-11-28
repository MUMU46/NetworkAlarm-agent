# -*- coding: utf-8 -*-
"""
flows/pcs_bip8_sd.py — PCS_BIP8_SD 告警(PCS 信号劣化)处理流程。
源: 02-告警处理/PCS_BIP8_SD.md (章节 6.205, p391)。

PCS_BIP8_SD: PCS 层 BIP8 误码率超过网管"PCS编码信号劣化门限"(缺省 10-8,
网管设置范围 10-4~10-9)时上报, 通过接口 BIP8 误码率反映端到端以太网链路
(100GE) 信号质量, 业务存在误码影响传输质量。次要告警。BIP-8 在 100GE 到
OTN 封装时透传, 保证对每个 PCS 子层以太网链路端到端监控。

原文处理步骤(5 步):
  1. 进入网管查看 PCS_BIP8_SD 告警, 确认网元/机盘/定位信息
  2. 检查告警机盘网管配置项"PCS编码信号劣化门限"是否配置过低(缺省 10-8,
     一般无需修改); 网元管理器→告警机盘→开销管理→数据业务 调整门限;
     仍存在 -> 步骤3
  3. 用尾纤环回上报 PCS_BIP8_SD 的 Client 口业务信号(注意 Client 口接收
     功率在正常范围内), 观察 PCS_BIP8_SD 是否消除:
       仍存在 -> 判断为本端支路盘故障, 更换支路盘光模块或机盘, 告警应消除
       消除   -> 说明为客户侧输入故障, 转步骤4
  4. 检查告警端口接收光功率是否正常: 不在正常范围 -> 参照 IOP_LOW/IOPM_LOW
     和 IOP_HIGH/IOPM_HIGH(复用公共-光功率检查); 正常 -> 步骤5
  5. 检查告警端口对接的客户端设备硬件是否存在故障, 是则更换客户端数据设备

步骤4 的"测光功率→过低/过高"复用全文件唯一的公共子流程 pub_opwr。流程为
单链 + 一处本端/客户侧分流(本端分支终止于换盘回检, 客户侧分支续接接收
光功率→客户端硬件), 不压缩判断/回检, 单页主流程即可承载。
key 前缀 pcsbip(主流程 pcsbip_main), 避免与 pktsd/pmbip/pmbeisd 冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_pcsbip_main():
    p = Page("pcsbip_main")
    p.return_node = (940, 1380)
    p.add_title("PCS_BIP8_SD 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("PCS 信号劣化(PCS层BIP8误码率超网管\"PCS编码信号劣化门限\", 缺省 10-8, 可设 10-4~10-9), 次要告警 | 源: 02-告警处理/PCS_BIP8_SD.md p391 (章节 6.205)\n"
               "100GE 以太网链路监控, 业务存在误码影响传输质量 | 定位 -> 信号劣化门限过低检查 -> 尾纤环回定位本端/客户侧(本端换盘/客户侧续查) -> 接收光功率(复用公共-光功率检查) -> 客户端硬件",
               x=90, y=52, w=960, h=48)

    CX = 430
    start   = p.add_node("收到 PCS_BIP8_SD 告警\n(PCS 信号劣化)", STYLE_START, x=350, y=130, w=260, h=55)
    s1      = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=350, y=205, w=260, h=65)

    # 步骤2: PCS 编码信号劣化门限是否配置过低
    q_thr   = p.add_node("告警机盘的\"PCS编码\n信号劣化门限\"\n是否配置过低?", STYLE_DECISION, x=360, y=295, w=240, h=90)
    a_thr   = p.add_node("调整信号劣化门限\n(缺省10-8, 一般无需修改)\n网元管理器→告警机盘→\n开销管理→数据业务", STYLE_ACTION, x=350, y=415, w=260, h=80)
    q_done2 = p.add_node("门限调整后\n告警消除?", STYLE_DECISION, x=360, y=530, w=240, h=80)

    # 步骤3: 尾纤环回 Client 口定位本端/客户侧
    a_loop  = p.add_node("用尾纤环回 上报PCS_BIP8_SD告警的\nClient口业务信号\n(注意Client口接收功率\n在正常范围内)", STYLE_ACTION, x=350, y=645, w=260, h=85)
    q_loop  = p.add_node("环回后\nPCS_BIP8_SD告警\n是否消除?", STYLE_DECISION, x=360, y=755, w=240, h=90)

    # 本端分支(环回后仍存在): 更换支路盘光模块或机盘
    a_board = p.add_node("判断为本端支路盘故障\n更换支路盘光模块或机盘", STYLE_ACTION, x=40, y=768, w=240, h=64)
    q_done3 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=55, y=870, w=210, h=70)

    # 客户侧分支(环回后消除): 步骤4 检查接收光功率 -> 复用公共子流程 pub_opwr
    j_opwr  = p.add_node("客户侧输入故障\n检查告警端口接收光功率\n(复用公共-光功率检查)", STYLE_JUMP, x=340, y=890, w=280, h=60, link="pub_opwr")
    q_done4 = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=360, y=970, w=240, h=80)

    # 步骤5: 客户端设备硬件是否存在故障
    q_client= p.add_node("告警端口对接的\n客户端设备硬件\n是否存在故障?", STYLE_DECISION, x=350, y=1080, w=260, h=95)
    a_client= p.add_node("更换客户端数据设备", STYLE_ACTION, x=670, y=1095, w=220, h=65)
    q_done5 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=680, y=1220, w=200, h=80)

    # 终止节点: end_ok 右置接 4 条"是"(门限/换盘/光功率/客户端 各回检后消除); end_b 主列底部接穷尽分支
    end_ok  = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=770, y=845, w=180, h=60)
    end_b   = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=385, y=1230, w=190, h=60)

    # ---- 边 ----
    # 主列下行: 定位 -> 门限判断 -> (是)调整 -> 门限回检 -> 环回 -> 环回判断
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_thr, src_side="bottom", tgt_side="top")
    p.add_edge(q_thr, a_thr, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_thr, q_done2, src_side="bottom", tgt_side="top")
    # q_done2: 是(右出)->end_ok 顶部(经 end_ok 中线 x=810 下落); 否(下出)->a_loop
    p.add_edge(q_done2, end_ok, label="是", src_side="right", tgt_side="top", points=[(860, 570)])
    p.add_edge(q_done2, a_loop, label="否", src_side="bottom", tgt_side="top")
    # q_thr: 否(左出)->绕左侧通道 x=270 直下到 a_loop 左侧(跳过 a_thr/q_done2)
    p.add_edge(q_thr, a_loop, label="否", src_side="left", tgt_side="left", points=[(320, 340), (320, 687)])
    p.add_edge(a_loop, q_loop, src_side="bottom", tgt_side="top")

    # q_loop: 未消除/本端(左出)->a_board; 消除/客户侧(下出)->j_opwr(主列续接步骤4)
    p.add_edge(q_loop, a_board, label="未消除\n(本端)", src_side="left", tgt_side="right")
    p.add_edge(q_loop, j_opwr, label="消除\n(客户侧)", src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q_done3, src_side="bottom", tgt_side="top")
    # q_done3: 是(右出)->end_ok 左侧(同高横入, y=830 处于 q_loop 与 j_opwr 间隙); 否(下出)->end_b(左通道)
    p.add_edge(q_done3, end_ok, label="是", src_side="left", tgt_side="right", points=[(45, 905), (45, 1340), (1000, 1340), (1000, 875)])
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
    p.add_edge(q_done5, end_b, label="否", src_side="left", tgt_side="right", points=[(680, 1260)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("pcsbip_main", "PCS_BIP8_SD-主流程", build_pcsbip_main),
]
INDEX_ENTRIES = [
    ('PCS_BIP8_SD 告警\n(1 页面)', "pcsbip_main", "left"),
]
