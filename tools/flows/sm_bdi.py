# -*- coding: utf-8 -*-
"""
flows/sm_bdi.py — SM_BDI 告警(SM 后向缺陷指示, OTUk 层回插告警)处理流程。
源: 02-告警处理/SM_BDI.md (章节 6.277, p479)。

SM_BDI 本身为回插告警(不再额外下插/回插), 处理核心是定位告警来源并消除其根因告警:
客户侧上报 -> 处理客户端设备/仪表; 线路侧上报 -> 进入「线路侧根因消除」子流程,
依次消除根因告警 RLOS -> OTRX_ABSENT -> OTU_AIS -> OTU_LOF/OTU_LOM -> SM_TIM (各跳独立处理流程页),
全部处理仍未消除则联系售后。

两页面:
  - smbdi_main  定位 -> 来源分流(客户侧/线路侧); 客户侧自处理, 线路侧跳子流程
  - smbdi_line  线路侧根因告警逐项消除(5 告警跳转链, 引用全部展开为独立跳转页)
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_smbdi_main():
    p = Page("smbdi_main")
    p.add_title("SM_BDI 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("SM 后向缺陷指示 (OTUk 层回插告警) | 源: 02-告警处理/SM_BDI.md p479\n"
               "按告警来源分流: 客户侧处理客户端设备/仪表; 线路侧进入根因消除子流程 (RLOS/OTRX_ABSENT/OTU_AIS/OTU_LOF/SM_TIM)",
               x=140, y=52, w=840, h=36)

    CX = 430

    # ---- 顶部: 收到告警 -> 定位 -> 来源分流 ----
    start = p.add_node("收到 SM_BDI 告警\n(SM 后向缺陷指示)", STYLE_START, x=CX-140, y=85, w=280, h=50)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/线路号", STYLE_ACTION, x=CX-150, y=155, w=300, h=50)
    q_src = p.add_node("告警来源?\n(客户侧 / 线路侧)", STYLE_DECISION, x=CX-130, y=225, w=260, h=85)

    # ---- 客户侧分支 (左列) ----
    a_cust = p.add_node("排查并消除客户端设备/仪表\n引入的 SM_BDI 信号", STYLE_ACTION, x=50, y=395, w=210, h=70)
    q_cust = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=60, y=500, w=190, h=80)

    # ---- 线路侧分支 (中线, 跳根因消除子流程) ----
    j_line = p.add_node("子流程: 线路侧根因告警消除\n(RLOS/OTRX_ABSENT/OTU_AIS/OTU_LOF/SM_TIM)",
                        STYLE_JUMP, x=CX-140, y=395, w=280, h=55, link="smbdi_line")
    q_line = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=480, w=220, h=80)

    # ---- 终止节点 ----
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=330, y=610, w=200, h=60)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=580, y=610, w=180, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_src, src_side="bottom", tgt_side="top")
    # 分流: 客户侧(左出) / 线路侧(底出)
    p.add_edge(q_src, a_cust, label="客户侧", src_side="left", tgt_side="top", points=[(155, 267)])
    p.add_edge(q_src, j_line, label="线路侧", src_side="bottom", tgt_side="top")

    # 客户侧链
    p.add_edge(a_cust, q_cust, src_side="bottom", tgt_side="top")
    # 客户侧: 是(消除)->end_ok (左外 x=250 下行 -> y=700 -> end_ok 底部入)
    p.add_edge(q_cust, end_ok, label="是", src_side="bottom", tgt_side="bottom", points=[(155, 700), (670, 700)])
    # 客户侧: 否(仍存在)->售后 (左外 x=155 下行 -> end_b 左侧入)
    p.add_edge(q_cust, end_b, label="否", src_side="right", tgt_side="left")

    # 线路侧链
    p.add_edge(j_line, q_line, src_side="bottom", tgt_side="top")
    # 线路侧: 是(消除)->end_ok (x=560 通道, 入 end_ok 左侧)
    p.add_edge(q_line, end_ok, label="是", src_side="right", tgt_side="top")
    # 线路侧: 否(仍存在)->售后 (中线直下入售后顶部)
    p.add_edge(q_line, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_smbdi_line():
    p = Page("smbdi_line")
    p.add_title("SM_BDI - 线路侧根因告警消除", x=200, y=15, w=720)
    p.add_note("子流程: 线路侧上报 SM_BDI, 依次消除根因告警 (对应原文步骤3-4) | 源: 02-告警处理/SM_BDI.md p479\n"
               "RLOS -> OTRX_ABSENT -> OTU_AIS -> OTU_LOF/OTU_LOM -> SM_TIM, 每项处理后判断 SM_BDI 是否消除, 全部未消除联系售后",
               x=90, y=52, w=900, h=36)

    CX = 360

    start = p.add_node("进入子流程\n(线路侧上报 SM_BDI)", STYLE_START, x=240, y=85, w=240, h=45)

    # ---- 5 个根因告警跳转链: 跳转 -> 判断消除? ----
    j_rlos = p.add_node("优先处理 RLOS 告警", STYLE_JUMP, x=CX-140, y=151, w=280, h=48, link="rlos_main")
    q1 = p.add_node("处理后\nSM_BDI 消除?", STYLE_DECISION, x=CX-110, y=216, w=220, h=70)

    j_otrxa = p.add_node("处理 OTRX_ABSENT 告警", STYLE_JUMP, x=CX-140, y=306, w=280, h=48, link="otrx_main")
    q2 = p.add_node("处理后\nSM_BDI 消除?", STYLE_DECISION, x=CX-110, y=371, w=220, h=70)

    j_oais = p.add_node("处理 OTU_AIS 告警", STYLE_JUMP, x=CX-140, y=461, w=280, h=48, link="oais_main")
    q3 = p.add_node("处理后\nSM_BDI 消除?", STYLE_DECISION, x=CX-110, y=526, w=220, h=70)

    j_otulof = p.add_node("处理 OTU_LOF / OTU_LOM 告警", STYLE_JUMP, x=CX-140, y=616, w=280, h=48, link="otu_main")
    q4 = p.add_node("处理后\nSM_BDI 消除?", STYLE_DECISION, x=CX-110, y=681, w=220, h=70)

    j_smtim = p.add_node("处理 SM_TIM 告警", STYLE_JUMP, x=CX-140, y=771, w=280, h=48, link="smtim_main")
    q5 = p.add_node("处理后\nSM_BDI 消除?", STYLE_DECISION, x=CX-110, y=836, w=220, h=70)

    # ---- 终止节点 ----
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=790, y=526, w=190, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-110, y=941, w=220, h=60)

    # ---- 边 ----
    p.add_edge(start, j_rlos, src_side="bottom", tgt_side="top")
    # 否(仍存在)链: 每个判断 -> 下一跳转
    p.add_edge(j_rlos, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j_otrxa, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_otrxa, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, j_oais, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_oais, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, j_otulof, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_otulof, q4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, j_smtim, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_smtim, q5, src_side="bottom", tgt_side="top")
    # 末项仍存在 -> 售后
    p.add_edge(q5, end_b, label="否", src_side="bottom", tgt_side="top")

    # 是(消除)->告警消除: 5 条经右侧独立 x 通道汇聚入 end_ok 左侧(l_a/l_b/l_c/l_d/中), 避免共线与穿入
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="l_a")
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="l_b")
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_c")
    p.add_edge(q4, end_ok, label="是", src_side="right", tgt_side="l_d")
    p.add_edge(q5, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0;entryY=1;")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("smbdi_main", "SM_BDI-主流程", build_smbdi_main),
    ("smbdi_line", "SM_BDI-线路侧根因告警消除", build_smbdi_line),
]
INDEX_ENTRIES = [
    ('SM_BDI 告警\n(2 子页面)', "smbdi_main", "left"),
]
