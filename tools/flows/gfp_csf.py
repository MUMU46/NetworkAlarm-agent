# -*- coding: utf-8 -*-
"""
flows/gfp_csf.py — GFP_CSF 告警(GFP 客户信号失效)处理流程。源: 02-告警处理/GFP_CSF.md (章节 6.82, p232)。

GFP_CSF 为 GFP 层客户信号失效告警: 对端设备支路盘接入以太网数据业务并采用 GFP-F 方式
映射到 OTN 信号时, 若对端客户侧接收信号失效(有 RLOS/OTRX_ABSENT/LINK_LOS/LINK_DOWN
或 PACKET_SD 告警)时, 本端支路盘(背板侧)产生 GFP_CSF 告警。次要告警, 告警端口业务中断。
根因在上游/客户设备(对端站支路盘客户侧)。

原文处理步骤(4 步):
  1. 进入网管定位网元/机盘/定位信息(定位哪个支路盘的哪路业务)
  2. 检查对端站点支路盘客户侧是否有 RLOS/OTRX_ABSENT/LINK_LOS/LINK_DOWN/PACKET_SD 告警;
     有 -> 参考对应告警处理步骤清除后查询本站告警是否消除(消除则结束, 未消除转下一步);
     无 -> 直接进入步骤3
  3. 更换对端站支路盘光模块, 未消除转下一步
  4. 更换对端站支路盘, 仍未消除联系售后

其中步骤2引用 5 个具体关联告警(规则2: 引用必须展开), 故拆为两页面(参照 csf.py):
  - gcsf_main 定位 -> 判断对端支路盘客户侧是否有关联告警; 有则跳对端关联告警排查子流程,
                  处理后判消除; 无则直下进入换光模块; 仍存在则换光模块->换支路盘->售后
  - gcsf_peer 对端关联告警逐项排查(RLOS/OTRX_ABSENT/LINK_LOS/LINK_DOWN/PACKET_SD 均有独立流程图,
                  点击跳转),
                  每项判 GFP_CSF 消除, 全部未消除返回主流程
key 前缀 gcsf(主流程 gcsf_main)。本告警无光功率测量步骤, 不复用 pub_*。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_gcsf_main():
    p = Page("gcsf_main")
    p.add_title("GFP_CSF 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("GFP 客户信号失效(对端 GFP-F 客户侧接收失效, 本端支路盘背板侧上报), 业务中断 | 次要告警 源 p232\n"
               "根因在上游/客户设备: 对端站支路盘客户侧存在 RLOS/OTRX_ABSENT/LINK_LOS/LINK_DOWN/PACKET_SD 告警时下插本告警\n"
               "定位 -> 查对端关联告警 -> 处理后判消除; 仍存在则换对端光模块 -> 换支路盘 -> 售后",
               x=90, y=52, w=960, h=52)

    CX = 430
    start = p.add_node("收到 GFP_CSF 告警\n(GFP 客户信号失效\n业务中断)", STYLE_START, x=CX-140, y=100, w=280, h=70)
    s1 = p.add_node("进入网管查看 GFP_CSF 告警\n确认网元/机盘/定位信息\n(定位哪个支路盘的哪路业务)", STYLE_ACTION, x=CX-140, y=200, w=280, h=65)

    # 步骤2: 对端站点支路盘客户侧是否有 RLOS/OTRX_ABSENT/LINK_LOS/LINK_DOWN/PACKET_SD 告警
    q_peer = p.add_node("对端站点支路盘客户侧是否有\nRLOS/OTRX_ABSENT/LINK_LOS/\nLINK_DOWN/PACKET_SD 告警?",
                        STYLE_DECISION, x=CX-130, y=300, w=260, h=120)
    # 有 -> 右侧 detour: 跳对端关联告警排查子流程(引用展开为独立跳转页)
    j_peer = p.add_node("子流程: 对端关联告警排查\n(RLOS/OTRX_ABSENT/LINK_LOS/\nLINK_DOWN/PACKET_SD 逐项排查)",
                        STYLE_JUMP, x=CX+170, y=315, w=290, h=90, link="gcsf_peer")

    # 步骤2 有分支: 处理后本站告警消除? (子流程返回后判结果)
    q_done1 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-120, y=470, w=240, h=90)

    # 步骤3: 更换对端站支路盘光模块 (q_done1 否 / q_peer 无 均汇入此)
    a_opt = p.add_node("更换对端站\n支路盘光模块", STYLE_ACTION, x=CX-120, y=620, w=240, h=65)
    # 步骤3 回检
    q_done2 = p.add_node("换光模块后\n告警消除?", STYLE_DECISION, x=CX-120, y=720, w=240, h=90)
    # 步骤4: 更换对端站支路盘
    a_board = p.add_node("更换对端站\n支路盘", STYLE_ACTION, x=CX-120, y=850, w=240, h=65)
    # 步骤4 回检
    q_done3 = p.add_node("换支路盘后\n告警消除?", STYLE_DECISION, x=CX-120, y=950, w=240, h=90)

    # ---- 终止节点 ----
    # end_ok 右置: 接收 q_done1/q_done2/q_done3 三条"是" (分别入 顶/左/底, 三独立边)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=690, y=735, w=170, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-110, y=1090, w=220, h=70)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_peer, src_side="bottom", tgt_side="top")

    # q_peer: 有(右出)->j_peer 跳子流程; 无(左出)->绕左侧通道直下到 a_opt(左入), 跳过 q_done1
    p.add_edge(q_peer, j_peer, label="有", src_side="right", tgt_side="left")
    p.add_edge(q_peer, a_opt, label="无", src_side="left", tgt_side="left",
               points=[(250, 360), (250, 652)])
    # j_peer(右侧 detour) -> 下行入 q_done1 顶部(经上方右绕); 通道 x=745 在 q_done1 右外, 不穿节点
    p.add_edge(j_peer, q_done1, src_side="bottom", tgt_side="top",
               points=[(745, 445), (CX, 445)])

    # q_done1: 是(右出)->end_ok 顶部(经 end_ok 中线 x=775 下落); 否(下出)->a_opt 顶部
    p.add_edge(q_done1, end_ok, label="是", src_side="right", tgt_side="top",
               points=[(775, 515)])
    p.add_edge(q_done1, a_opt, label="否", src_side="bottom", tgt_side="top")

    # 步骤3 链: a_opt -> q_done2
    p.add_edge(a_opt, q_done2, src_side="bottom", tgt_side="top")
    # q_done2: 是(右出)->end_ok 左侧(直入); 否(下出)->a_board
    p.add_edge(q_done2, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done2, a_board, label="否", src_side="bottom", tgt_side="top")

    # 步骤4 链: a_board -> q_done3
    p.add_edge(a_board, q_done3, src_side="bottom", tgt_side="top")
    # q_done3: 是(右出)->end_ok 底部(经 end_ok 中线 x=775 上行); 否(下出)->end_b
    p.add_edge(q_done3, end_ok, label="是", src_side="right", tgt_side="bottom",
               points=[(775, 995)])
    p.add_edge(q_done3, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_gcsf_peer():
    p = Page("gcsf_peer")
    p.add_title("GFP_CSF - 对端关联告警排查", x=200, y=15, w=720)
    p.add_note("子流程: GFP_CSF 根因为上游/客户设备, 逐项排查对端站支路盘客户侧关联告警并参照其流程处理 (对应原文步骤2) | 源: 02-告警处理/GFP_CSF.md p232\n"
               "RLOS -> OTRX_ABSENT -> LINK_LOS -> LINK_DOWN -> PACKET_SD (均有独立流程图, 点击跳转); "
               "每项判 GFP_CSF 是否消除, 全部未消除返回主流程(继续换光模块/支路盘/售后)",
               x=90, y=52, w=900, h=48)

    CX = 360

    start = p.add_node("进入子流程\n(对端关联告警排查)", STYLE_START, x=250, y=110, w=240, h=45)

    # ---- 5 个关联告警跳转/动作链: 跳转(或动作) -> 判断 GFP_CSF 消除? ----
    j_rlos = p.add_node("优先排查 RLOS 告警", STYLE_JUMP, x=230, y=175, w=280, h=48, link="rlos_main")
    q1 = p.add_node("处理后\nGFP_CSF 消除?", STYLE_DECISION, x=260, y=240, w=220, h=70)

    j_otrxa = p.add_node("排查 OTRX_ABSENT 告警", STYLE_JUMP, x=230, y=330, w=280, h=48, link="otrx_main")
    q2 = p.add_node("处理后\nGFP_CSF 消除?", STYLE_DECISION, x=260, y=395, w=220, h=70)

    j_ll = p.add_node("排查 LINK_LOS 告警", STYLE_JUMP, x=230, y=485, w=280, h=48, link="ll_main")
    q3 = p.add_node("处理后\nGFP_CSF 消除?", STYLE_DECISION, x=260, y=550, w=220, h=70)

    j_ld = p.add_node("排查 LINK_DOWN 告警", STYLE_JUMP, x=230, y=640, w=280, h=48, link="ld_main")
    q4 = p.add_node("处理后\nGFP_CSF 消除?", STYLE_DECISION, x=260, y=705, w=220, h=70)

    # PACKET_SD 已有独立流程图: 跳转 pktsd_main
    a_psd = p.add_node("排查 PACKET_SD 告警", STYLE_JUMP, x=230, y=807, w=280, h=55, link="pktsd_main")
    q5 = p.add_node("处理后\nGFP_CSF 消除?", STYLE_DECISION, x=260, y=885, w=220, h=70)

    # ---- 终止节点 ----
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=650, y=550, w=190, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=260, y=995, w=220, h=55, link="gcsf_main")

    # ---- 边 ----
    p.add_edge(start, j_rlos, src_side="bottom", tgt_side="top")
    # 否(仍存在)链: 每个判断 -> 下一跳转/动作
    p.add_edge(j_rlos, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j_otrxa, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_otrxa, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, j_ll, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_ll, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, j_ld, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_ld, q4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, a_psd, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_psd, q5, src_side="bottom", tgt_side="top")
    # 末项仍存在 -> 返回主流程 (主流程继续换光模块/支路盘/售后)
    p.add_edge(q5, ret, label="否", src_side="bottom", tgt_side="top")

    # 是(消除)->告警消除: 5 条经右侧独立 x 通道汇聚入 end_ok 左侧(l_a/l_b/l_c/l_d/中), 避免共线与穿入
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="l_a")
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="l_b")
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_c")
    p.add_edge(q4, end_ok, label="是", src_side="right", tgt_side="l_d")
    p.add_edge(q5, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0;entryY=1;")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("gcsf_main", "GFP_CSF-主流程", build_gcsf_main),
    ("gcsf_peer", "GFP_CSF-对端关联告警排查", build_gcsf_peer),
]
INDEX_ENTRIES = [
    ('GFP_CSF 告警\n(2 子页面)', "gcsf_main", "left"),
]
