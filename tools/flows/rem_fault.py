# -*- coding: utf-8 -*-
"""
flows/rem_fault.py — REM_FAULT 告警(以太网远端缺陷)处理流程。
源: 02-告警处理/REM_FAULT.md (章节 6.264, p453)。

REM_FAULT 为以太网远端缺陷告警(次要): 用户设备(PTN/交换机/路由器等)检测到本地故障后
向我司设备反插远端缺陷指示 RFI 信号, 我司设备检测到该信号即上报本告警(类似 OTN 的
BDI 告警, 用于指示远端故障)。仅 10GE/40GE/100GE LAN 接口检测。对应端口业务中断, 并会
触发下游支路盘产生 GFP_RDI。

原文处理步骤(2 步, 纯线性、无分流、无光功率测量、无引用子流程):
  1. 进入网管查看 REM_FAULT 告警, 确认网元/机盘/定位信息, 确认哪个端口产生告警
  2. 请用户排查告警端口对接的用户设备故障(例如收无光、LINK_DOWN/LOS 等), 确保不再
     反插远端缺陷指示(RFI)信号给我司设备; 处理后判告警是否消除, 仍存在则联系售后

(步骤2 中"收无光、LINK_DOWN/LOS"为用户设备侧故障示例, 由用户排查, 非我司处理动作,
 故不展开为跳转节点 —— 与 LOC_FAULT 同质处理。)

采用单页主流程(参照 loc_fault.py / odu_lck.py 的线性汇聚几何): 定位 -> 请用户排查对接
设备故障并确保不再反插 RFI 信号 -> 判消除, 是->结束; 否->联系售后。
key 前缀 remflt(单页 remflt_main)。本告警无光功率测量步骤, 不复用 pub_*。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_remflt_main():
    p = Page("remflt_main")
    p.add_title("REM_FAULT 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("次要告警 | 以太网远端缺陷(用户设备检测到本地故障后反插 RFI 信号, 我司设备检测到该信号上报), 业务中断 | 仅 10GE/40GE/100GE LAN 接口检测 | 源: 02-告警处理/REM_FAULT.md p453\n"
               "根因在对端/用户设备: 定位 -> 请用户排查告警端口对接的用户设备故障并确保不再反插 RFI 信号 -> 判消除, 仍存在则联系售后",
               x=90, y=52, w=960, h=52)

    CX = 430
    start = p.add_node("收到 REM_FAULT 告警\n(以太网远端缺陷\n业务中断)", STYLE_START, x=CX-130, y=95, w=260, h=65)
    # 步骤1: 进入网管定位
    s1 = p.add_node("进入网管查看 REM_FAULT 告警\n确认网元/机盘/定位信息\n(确认哪个端口产生告警)",
                    STYLE_ACTION, x=CX-140, y=190, w=280, h=65)

    # 步骤2: 请用户排查对接的用户设备故障, 确保不再反插 RFI 信号
    a_user = p.add_node("请用户排查告警端口对接的用户设备\n(PTN/交换机/路由器/仪表)故障\n(例如收无光、LINK_DOWN/LOS 等)\n确保不再反插远端缺陷指示(RFI)信号",
                        STYLE_ACTION, x=CX-150, y=290, w=300, h=85)

    # 步骤2 后置结果判断: 处理后告警消除?
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-130, y=420, w=260, h=90)

    # ---- 终止节点 ----
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+200, y=435, w=170, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-95, y=550, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, a_user, src_side="bottom", tgt_side="top")
    p.add_edge(a_user, q_done, src_side="bottom", tgt_side="top")

    # q_done: 是(右出)->end_ok 左侧(同高直入); 否(下出)->end_b
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("remflt_main", "REM_FAULT-主流程", build_remflt_main),
]
INDEX_ENTRIES = [
    ('REM_FAULT 告警\n(1 页面)', "remflt_main", "left"),
]
