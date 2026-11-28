# -*- coding: utf-8 -*-
"""
flows/loc_fault.py — LOC_FAULT 告警(以太网本地缺陷)处理流程。
源: 02-告警处理/LOC_FAULT.md (章节 6.105, p262)。

LOC_FAULT 为以太网本地缺陷告警(次要): 用户设备(PTN/交换机/路由器/仪表等)检测到上游
故障后向我司设备发送本地缺陷指示 LFI 信号, 我司设备检测到该信号即上报本告警(类似 OTN
的 AIS, 用于指示上游故障)。仅 10GE/40GE/100GE LAN 接口检测。对应端口业务中断, 并会
触发下游支路盘产生 GFP_FDI/OPU_CSF。

原文处理步骤(2 步, 纯线性、无分流、无光功率测量、无引用子流程):
  1. 进入网管查看 LOC_FAULT 告警, 确认网元/机盘/定位信息, 确认哪个端口产生告警
  2. 请用户排查告警端口对接的用户设备故障, 确保不再发送本地缺陷指示(LFI)信号;
     处理后判告警是否消除, 仍存在则联系售后

采用单页主流程(参照 odu_lck.py 的线性汇聚几何): 定位 -> 请用户排查对接设备 -> 判消除,
是->结束; 否->联系售后。
key 前缀 locflt(单页 locflt_main)。本告警无光功率测量步骤, 不复用 pub_*。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_locflt_main():
    p = Page("locflt_main")
    p.add_title("LOC_FAULT 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("次要告警 | 以太网本地缺陷(用户设备检测到上游故障后发送 LFI 信号, 我司设备检测到该信号上报), 业务中断 | 仅 10GE/40GE/100GE LAN 接口检测 | 源: 02-告警处理/LOC_FAULT.md p262\n"
               "根因在上游/用户设备: 定位 -> 请用户排查告警端口对接的用户设备故障并确保不再发送 LFI 信号 -> 判消除, 仍存在则联系售后",
               x=90, y=52, w=960, h=52)

    CX = 430
    start = p.add_node("收到 LOC_FAULT 告警\n(以太网本地缺陷\n业务中断)", STYLE_START, x=CX-130, y=95, w=260, h=65)
    # 步骤1: 进入网管定位
    s1 = p.add_node("进入网管查看 LOC_FAULT 告警\n确认网元/机盘/定位信息\n(确认哪个端口产生告警)",
                    STYLE_ACTION, x=CX-140, y=190, w=280, h=65)

    # 步骤2: 请用户排查对接的用户设备故障, 确保不再发送 LFI 信号
    a_user = p.add_node("请用户排查告警端口对接的用户设备\n(PTN/交换机/路由器/仪表)故障\n确保不再发送本地缺陷指示(LFI)信号",
                        STYLE_ACTION, x=CX-150, y=290, w=300, h=75)

    # 步骤2 后置结果判断: 处理后告警消除?
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-130, y=410, w=260, h=90)

    # ---- 终止节点 ----
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+200, y=425, w=170, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-95, y=540, w=190, h=60)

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
    ("locflt_main", "LOC_FAULT-主流程", build_locflt_main),
]
INDEX_ENTRIES = [
    ('LOC_FAULT 告警\n(1 页面)', "locflt_main", "left"),
]
