# -*- coding: utf-8 -*-
"""
flows/fdi.py — FDI 告警(前向缺陷指示, Forward Defect Indication)处理流程。
源: 02-告警处理/FDI.md (章节 6.64, p205)。

FDI 为光层/光监控前向缺陷指示告警(次要): A 站支路盘检测到 RLOS/LINK_LOS/LINK_DOWN
等告警时, 下插 PN11 码到 OPUk 净荷并将 PT 字节置为不可用状态传到 B 站, B 站支路盘
产生 FDI。即上游/远端客户层信号失效向下游传递, 故障点不在 FDI 上报点, 需逆流消除
上游根因。对应业务中断。

原文处理步骤(3 步):
  1. 进入网管定位网元/机盘/定位信息
  2. 查看上游机盘客户侧是否有 RLOS/LOC_FAULT/LINK_DOWN/LINK_LOS/RS_LOF/PACKET_SD
     等告警, 处理上游客户侧告警
  3. 若告警仍存在, 联系烽火通信售后维护工程师

步骤2引用 6 个具体关联告警(规则2: 引用必须展开), 故拆为两页面(参照 csf.py):
  - fdi_main     定位 -> 判断上游机盘客户侧是否有关联告警; 有则跳上游关联告警排查
                 子流程, 处理后判消除; 无则(无可处理的上游告警)同样汇入结果判断;
                 仍存在则联系售后(步骤3)
  - fdi_upstream 上游关联告警逐项排查(RLOS/LOC_FAULT/LINK_DOWN/LINK_LOS/RS_LOF/
                 PACKET_SD), 全部 6 项均有独立流程图(点击跳转); 每项判 FDI 消除,
                 全部未消除返回主流程
key 前缀 fdi(主流程 fdi_main)。本告警无光功率测量步骤, 不复用 pub_*。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_fdi_main():
    p = Page("fdi_main")
    p.add_title("FDI 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("次要告警 | 前向缺陷指示(上游/远端客户层信号失效向下游传递), 业务中断 | 源: 02-告警处理/FDI.md p205\n"
               "A 站支路盘检测到 RLOS/LINK_LOS/LINK_DOWN 等告警时下插 PN11 码并置 PT 字节不可用传至 B 站, B 站产生 FDI\n"
               "定位 -> 查上游机盘客户侧关联告警 -> 处理后判消除; 仍存在则联系售后",
               x=90, y=52, w=960, h=52)

    CX = 430
    start = p.add_node("收到 FDI 告警\n(前向缺陷指示\n远端客户层信号失效\n业务中断)", STYLE_START, x=CX-140, y=100, w=280, h=70)
    s1 = p.add_node("进入网管查看 FDI 告警\n确认网元/机盘/定位信息\n(定位哪个支路盘的哪路业务)", STYLE_ACTION, x=CX-140, y=205, w=280, h=65)

    # 步骤2: 上游机盘客户侧是否有关联告警
    q_up = p.add_node("上游机盘客户侧是否有\nRLOS/LOC_FAULT/LINK_DOWN/\nLINK_LOS/RS_LOF/PACKET_SD\n告警?",
                      STYLE_DECISION, x=CX-135, y=300, w=270, h=130)
    # 有 -> 右侧 detour: 跳上游关联告警排查子流程(引用展开为独立跳转页)
    j_upstream = p.add_node("子流程: 上游关联告警排查\n(RLOS/LOC_FAULT/LINK_DOWN/\nLINK_LOS/RS_LOF/PACKET_SD\n逐项排查)",
                            STYLE_JUMP, x=CX+170, y=315, w=290, h=100, link="fdi_upstream")

    # 步骤2 有分支返回后 + 无分支(无可处理上游告警) 均汇入: 告警消除?(步骤3 前置判断)
    q_done = p.add_node("告警消除?", STYLE_DECISION, x=CX-120, y=495, w=240, h=90)

    # ---- 终止节点 ----
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=690, y=510, w=170, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-110, y=640, w=220, h=70)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_up, src_side="bottom", tgt_side="top")

    # q_up: 有(右出)->j_upstream 跳子流程; 无(左出)->绕左侧通道直下到 q_done 左侧(跳过子流程)
    p.add_edge(q_up, j_upstream, label="有", src_side="right", tgt_side="left")
    p.add_edge(q_up, q_done, label="无", src_side="left", tgt_side="left",
               points=[(250, 365), (250, 540)])
    # j_upstream(右侧 detour) -> 下行入 q_done 顶部(经上方右绕); 通道 x=745 在 q_done 右外, 不穿节点
    p.add_edge(j_upstream, q_done, src_side="bottom", tgt_side="top",
               points=[(745, 460), (CX, 460)])

    # q_done: 是(右出)->end_ok 左侧(直入, 同高); 否(下出)->end_b
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_fdi_upstream():
    p = Page("fdi_upstream")
    p.add_title("FDI - 上游关联告警排查", x=200, y=15, w=720)
    p.add_note("子流程: FDI 根因为上游/远端客户层信号失效, 逐项排查上游机盘客户侧关联告警并参照其流程处理 (对应原文步骤2) | 源: 02-告警处理/FDI.md p205\n"
               "RLOS -> LOC_FAULT -> LINK_DOWN -> LINK_LOS -> RS_LOF -> PACKET_SD; "
               "全部 6 项均有独立流程图(点击跳转); 每项判 FDI 是否消除, 全部未消除返回主流程(联系售后)",
               x=90, y=52, w=900, h=48)

    CX = 360

    start = p.add_node("进入子流程\n(上游关联告警排查)", STYLE_START, x=210, y=103, w=240, h=45)

    # ---- 6 个关联告警排查链: 跳转/动作 -> 判断 FDI 消除? ----
    j_rlos = p.add_node("优先排查 RLOS 告警", STYLE_JUMP, x=190, y=168, w=280, h=48, link="rlos_main")
    q1 = p.add_node("处理后\nFDI 消除?", STYLE_DECISION, x=220, y=230, w=220, h=70)

    # LOC_FAULT 已有独立流程图 -> 跳转
    a_locfault = p.add_node("排查 LOC_FAULT 告警", STYLE_JUMP, x=190, y=330, w=280, h=48, link="locflt_main")
    q2 = p.add_node("处理后\nFDI 消除?", STYLE_DECISION, x=220, y=395, w=220, h=70)

    j_ld = p.add_node("排查 LINK_DOWN 告警", STYLE_JUMP, x=190, y=485, w=280, h=48, link="ld_main")
    q3 = p.add_node("处理后\nFDI 消除?", STYLE_DECISION, x=220, y=550, w=220, h=70)

    j_ll = p.add_node("排查 LINK_LOS 告警", STYLE_JUMP, x=190, y=640, w=280, h=48, link="ll_main")
    q4 = p.add_node("处理后\nFDI 消除?", STYLE_DECISION, x=220, y=705, w=220, h=70)

    j_rslof = p.add_node("排查 RS_LOF 告警", STYLE_JUMP, x=190, y=795, w=280, h=48, link="rs_main")
    q5 = p.add_node("处理后\nFDI 消除?", STYLE_DECISION, x=220, y=860, w=220, h=70)

    # PACKET_SD 已有独立流程图 -> 跳转
    a_pktsd = p.add_node("排查 PACKET_SD 告警", STYLE_JUMP, x=190, y=950, w=280, h=48, link="pktsd_main")
    q6 = p.add_node("处理后\nFDI 消除?", STYLE_DECISION, x=220, y=1015, w=220, h=70)

    # ---- 终止节点 ----
    # end_ok 下沉至末项判断之下, 使 q1~q6 的"是"汇入横线均在其上方, 避免末项首段横线
    # 与其他项末段横线在同一高度共线 (end_ok y[1095,1155], q6 末项 y[980,1050] 在其上)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=660, y=560, w=190, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=220, y=1130, w=220, h=55, link="fdi_main")

    # ---- 边 ----
    p.add_edge(start, j_rlos, src_side="bottom", tgt_side="top")
    # 否(仍存在)链: 每个判断 -> 下一跳转/动作
    p.add_edge(j_rlos, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, a_locfault, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_locfault, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, j_ld, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_ld, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, j_ll, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_ll, q4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, j_rslof, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_rslof, q5, src_side="bottom", tgt_side="top")
    p.add_edge(q5, a_pktsd, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_pktsd, q6, src_side="bottom", tgt_side="top")
    # 末项仍存在 -> 返回主流程 (主流程判消除后联系售后)
    p.add_edge(q6, ret, label="否", src_side="bottom", tgt_side="top")

    # 是(消除)->告警消除: 6 条独立通道汇聚入 end_ok (end_ok y[1095,1155])
    # q1 -> end_ok 顶部(经 end_ok 中线 x=775 下落, 单 waypoint, 模式2 干净走法)
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="top")
    # q2~q6 -> end_ok 左侧错位(l_a/l_b/l_c/l_d/中), 通道 x 均 < 680(end_ok 左外), 避免共线与穿入
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="l_a")
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_b")
    p.add_edge(q4, end_ok, label="是", src_side="right", tgt_side="l_c")
    p.add_edge(q5, end_ok, label="是", src_side="right", tgt_side="l_d")
    p.add_edge(q6, end_ok, label="是", anchors="exitX=1;exitY=0.5;")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("fdi_main", "FDI-主流程", build_fdi_main),
    ("fdi_upstream", "FDI-上游关联告警排查", build_fdi_upstream),
]
INDEX_ENTRIES = [
    ('FDI 告警\n(2 子页面)', "fdi_main", "left"),
]
