# -*- coding: utf-8 -*-
"""
flows/otu_ais.py — OTU_AIS 告警(OTU 告警指示, OTUk 层开销告警)处理流程。
源: 02-告警处理/OTU_AIS.md (章节 6.199, p379)。

OTU_AIS 表示本端接收端收到 OTU 信号码流为 AIS, 业务中断。处理核心是定位告警来源并消除:
客户侧上报 -> 检查客户侧输入信号是否含 OTU_AIS, 处理客户端设备/仪表;
线路侧上报 -> 检查上游站点是否由仪表下插 OTU_AIS, 若有则取消。
两路汇聚后判断告警是否仍存在, 仍存在则联系售后。单页主流程(分流 + 两路单动作)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_oais_main():
    p = Page("oais_main")
    p.add_title("OTU_AIS 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("OTU 告警指示 (OTUk 层开销告警, 业务中断) | 源: 02-告警处理/OTU_AIS.md p379\n"
               "按告警来源分流: 客户侧检查输入信号/处理客户端设备或仪表; 线路侧检查上游站点仪表下插并取消",
               x=140, y=52, w=840, h=36)

    CX = 430

    # ---- 顶部: 收到告警 -> 定位 -> 来源分流 ----
    start = p.add_node("收到 OTU_AIS 告警\n(OTU 告警指示)", STYLE_START, x=CX-130, y=85, w=260, h=50)
    s1 = p.add_node("进入网管查看告警\n确认网元/单盘/线路号", STYLE_ACTION, x=CX-140, y=155, w=280, h=50)
    q_src = p.add_node("告警来源?\n(客户侧 / 线路侧)", STYLE_DECISION, x=CX-120, y=225, w=240, h=85)

    # ---- 客户侧分支 (左列, 单动作) ----
    a_cust = p.add_node("排查并消除客户端设备/仪表\n引入的 OTU_AIS 信号", STYLE_ACTION, x=60, y=370, w=230, h=70)

    # ---- 线路侧分支 (右列, 单动作) ----
    a_line = p.add_node("排查并取消上游站点\n仪表下插的 OTU_AIS", STYLE_ACTION, x=480, y=370, w=240, h=70)

    # ---- 汇聚结果判断 (中线) ----
    q_done = p.add_node("告警\n仍存在?", STYLE_DECISION, x=CX-100, y=510, w=200, h=85)
    # 交叉补查判定 (2026-08-30 补: SOP 4-A/4-B 交叉检查去向, 此前仍存在直达售后)
    q_x = p.add_node("对侧来源已排查?\n(客户侧↔线路侧交叉补查)", STYLE_DECISION, x=CX-100, y=650, w=200, h=80)

    # ---- 终止节点 ----
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-100, y=790, w=200, h=60)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=620, y=522, w=170, h=60)

    # ---- 边 ----
    # 顶部链
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_src, src_side="bottom", tgt_side="top")
    # 分流: 客户侧(左出, 绕到 a_cust 顶) / 线路侧(右出, 绕到 a_line 顶)
    p.add_edge(q_src, a_cust, label="客户侧", src_side="left", tgt_side="top", points=[(175, 267)])
    p.add_edge(q_src, a_line, label="线路侧", src_side="right", tgt_side="top", points=[(600, 267)])

    # 两路动作 -> 汇聚结果判断
    # a_cust(左) -> q_done 左侧入 (下行至 y=552 再右行入)
    p.add_edge(a_cust, q_done, src_side="bottom", tgt_side="left", points=[(175, 552)])
    # a_line(右) -> q_done 顶部入 (下行至 y=490 再左行入顶)
    p.add_edge(a_line, q_done, src_side="bottom", tgt_side="top", points=[(600, 490), (430, 490)])

    # 结果: 是(仍存在)->交叉补查判定; 否->结束
    p.add_edge(q_done, q_x, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_done, end_ok, label="否", src_side="right", tgt_side="left")
    # 交叉补查: 对侧未排查 -> 回来源分流补查; 已排查 -> 升级兜底
    p.add_edge(q_x, q_src, label="否,未排查", anchors="exitX=0;exitY=0.5;entryX=0.25;entryY=1;",
               points=[(310, 690), (310, 335)])
    p.add_edge(q_x, end_b, label="是,已排查", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("oais_main", "OTU_AIS-主流程", build_oais_main),
]
INDEX_ENTRIES = [
    ('OTU_AIS 告警\n(1 页面)', "oais_main", "left"),
]
