# -*- coding: utf-8 -*-
"""
flows/osu_ais.py — OSU_RDI / OSU_CSF / OSU_FDI 告警(OSU 通道远端/客户/前向故障指示)处理流程。
源: 02-告警处理/OSU_RDI.md (6.189, p367) / OSU_CSF.md (6.190, p359) / OSU_FDI.md (6.188, p361)。

三者均为 OSU 通道伴随类告警(B08 新增, 次要, 业务中断), 上报点非故障点, 根因在上游/对端:
  OSU_RDI: 对端收到 AIS 时向本端回传; 查对端 AIS/MMG/UNM 异常告警 + 本端发送与对端设置不匹配
  OSU_CSF/FDI: 对端客户侧机盘存在 RLOS/OTRX_ABSENT/LINK_LOS/LINK_DOWN 时下插; 查对端客户侧异常告警
处理同质(同质于 CSF, 均为远端/客户故障回传), 合并两页面(参照 csf.py):
  - osuais_main 定位 -> 查对端关联告警(有->跳 osuais_peer 排查); 无/处理后仍存 ->
                  换对端光模块 -> 换对端机盘 -> 售后
  - osuais_peer 对端关联告警逐项排查(RLOS/OTRX_ABSENT/LINK_LOS/LINK_DOWN, 均有独立流程图,
                  点击跳转), 每项判消除, 全部未消除返回主流程
key 前缀 osuais。归 OSU层。无光功率测量步骤, 不复用 pub_*。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_osuais_main():
    p = Page("osuais_main")
    p.add_title("OSU_RDI/CSF/FDI 告警处理 - 主流程", x=220, y=15, w=720)
    p.add_note("次要告警 | OSU 通道远端/客户/前向故障指示(对端故障回传) | 业务中断 | 上报点非故障点 源 p361-370\n"
               "根因在对端: 定位 -> 查对端关联告警(RLOS/OTRX_ABSENT/LINK_LOS/LINK_DOWN; RDI 另查 AIS/MMG/UNM) -> 处理后判消除;\n"
               "仍存在则核对本端发送业务设置(RDI 专, 2026-08-30 补图) -> 换对端光模块 -> 换对端机盘 -> 售后",
               x=80, y=52, w=980, h=52)

    CX = 430
    start = p.add_node("收到 OSU_RDI/CSF/FDI 告警\n(OSU 通道故障指示\n业务中断)", STYLE_START, x=CX-150, y=100, w=300, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=200, w=280, h=55)

    # 查对端站点是否有相关异常告警
    q_peer = p.add_node("对端站点是否有相关异常告警?\n(RLOS/OTRX_ABSENT/LINK_LOS/LINK_DOWN;\nRDI 另查 AIS/MMG/UNM)",
                        STYLE_DECISION, x=CX-160, y=290, w=320, h=110)
    j_peer = p.add_node("子流程: 对端关联告警排查\n(RLOS/OTRX_ABSENT/\nLINK_LOS/LINK_DOWN 逐项排查)",
                        STYLE_JUMP, x=CX+200, y=305, w=290, h=80, link="osuais_peer")

    # 处理后告警消除? (子流程返回后 / 无关联告警, 均汇入)
    q_done1 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-120, y=460, w=240, h=85)
    # RDI 专: 核对本端发送业务设置 (2026-08-30 结构补全: 此前图中缺失, SOP 4-B/4-2' 仅 SOP 侧承载)
    q_set = p.add_node("本端发送业务设置与对端匹配?\n(RDI: 标签值/MEG-ID/MEP-ID)", STYLE_DECISION,
                       x=CX-130, y=605, w=260, h=85)
    a_set = p.add_node("核对并修改本端发送业务设置配置\n(标签值/MEG-ID/MEP-ID)\n【网管·修改配置需授权】", STYLE_ACTION,
                       x=CX-130, y=735, w=260, h=75)
    # 换对端光模块
    a_opt = p.add_node("更换对端机盘\n光模块", STYLE_ACTION, x=CX-120, y=860, w=240, h=60)
    q_done2 = p.add_node("换光模块后\n告警消除?", STYLE_DECISION, x=CX-120, y=960, w=240, h=85)
    # 换对端机盘
    a_board = p.add_node("更换对端机盘", STYLE_ACTION, x=CX-120, y=1090, w=240, h=55)
    q_done3 = p.add_node("换机盘后\n告警消除?", STYLE_DECISION, x=CX-120, y=1185, w=240, h=85)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=700, y=860, w=180, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-110, y=1320, w=220, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_peer, src_side="bottom", tgt_side="top")
    # q_peer: 有(右)->j_peer 跳子流程; 无(左)->绕左侧通道下到 q_set
    p.add_edge(q_peer, j_peer, label="有", src_side="right", tgt_side="left")
    p.add_edge(q_peer, q_set, label="无", src_side="left", tgt_side="left", points=[(250, 345), (250, 647)])
    # j_peer(右侧 detour) -> 下行入 q_done1 顶部(经上方右绕); 通道 x=760 在 q_done1 右外
    p.add_edge(j_peer, q_done1, src_side="bottom", tgt_side="top", points=[(760, 435), (CX, 435)])

    # q_done1: 是(右)->end_ok; 否(下)->q_set 核对发送设置
    p.add_edge(q_done1, end_ok, label="是", src_side="right", tgt_side="top", points=[(790, 502), (790, 830)])
    p.add_edge(q_done1, q_set, label="否", src_side="bottom", tgt_side="top")
    # q_set: 否(不匹配)->a_set 修改后回检 q_done1 (左通道 x=272); 是(匹配)->a_opt 换光模块
    p.add_edge(q_set, a_set, label="否(不匹配)", src_side="bottom", tgt_side="top")
    p.add_edge(a_set, q_done1, src_side="left", tgt_side="left", points=[(272, 772), (272, 502)])
    p.add_edge(q_set, a_opt, label="是(匹配)", src_side="right", tgt_side="top",
               points=[(615, 647), (615, 835)])
    # 步骤链: a_opt -> q_done2
    p.add_edge(a_opt, q_done2, src_side="bottom", tgt_side="top")
    p.add_edge(q_done2, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done2, a_board, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q_done3, src_side="bottom", tgt_side="top")
    p.add_edge(q_done3, end_ok, label="是", src_side="right", tgt_side="bottom", points=[(790, 1227), (790, 950)])
    p.add_edge(q_done3, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_osuais_peer():
    p = Page("osuais_peer")
    p.add_title("OSU_RDI/CSF/FDI - 对端关联告警排查", x=180, y=15, w=760)
    p.add_note("子流程: OSU 通道故障指示根因在对端, 逐项排查对端站客户侧关联告警并参照其流程处理 | 源 p361-370\n"
               "RLOS -> OTRX_ABSENT -> LINK_LOS -> LINK_DOWN (均有独立流程图, 点击跳转);\n"
               "每项判告警是否消除, 全部未消除返回主流程(继续换光模块/机盘/售后); RDI 另需查对端 AIS/MMG/UNM",
               x=80, y=52, w=960, h=52)

    CX = 360
    start = p.add_node("进入子流程\n(对端关联告警排查)", STYLE_START, x=235, y=100, w=240, h=45)

    j_rlos = p.add_node("优先排查 RLOS 告警", STYLE_JUMP, x=215, y=175, w=280, h=48, link="rlos_main")
    q1 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=245, y=240, w=220, h=70)

    j_otrxa = p.add_node("排查 OTRX_ABSENT 告警", STYLE_JUMP, x=215, y=330, w=280, h=48, link="otrx_main")
    q2 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=245, y=395, w=220, h=70)

    j_ll = p.add_node("排查 LINK_LOS 告警", STYLE_JUMP, x=215, y=485, w=280, h=48, link="ll_main")
    q3 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=245, y=550, w=220, h=70)

    j_ld = p.add_node("排查 LINK_DOWN 告警", STYLE_JUMP, x=215, y=655, w=280, h=48, link="ld_main")
    q4 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=245, y=735, w=220, h=70)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=675, y=473, w=190, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=245, y=845, w=220, h=55, link="osuais_main")

    # ---- 边 ----
    p.add_edge(start, j_rlos, src_side="bottom", tgt_side="top")
    p.add_edge(j_rlos, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j_otrxa, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_otrxa, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, j_ll, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_ll, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, j_ld, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_ld, q4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, ret, label="否", src_side="bottom", tgt_side="top")

    # 是(消除)->end_ok: 4 条经右侧独立 x 通道汇聚入 end_ok 左侧(l_a/l_b/l_c/l_d)
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="l_a")
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="l_b")
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_c")
    p.add_edge(q4, end_ok, label="是", src_side="right", tgt_side="l_d", points=[(689, 770)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("osuais_main", "OSU_RDI/CSF/FDI-主流程", build_osuais_main),
    ("osuais_peer", "OSU_RDI/CSF/FDI-对端关联告警排查", build_osuais_peer),
]
INDEX_ENTRIES = [
    ('OSU_RDI/CSF/FDI 告警\n(2 子页面)', "osuais_main", "left"),
]
