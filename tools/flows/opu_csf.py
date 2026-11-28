# -*- coding: utf-8 -*-
"""
flows/opu_csf.py — OPU_CSF 告警(OPU 客户信号失效)处理流程。源: 02-告警处理/OPU_CSF.md (章节 6.172, p339)。

OPU_CSF 表示远端客户层信号失效: 当机盘检测到 OPUk 开销的 PT 字节为不可用状态时上报,
仅针对非 OTU 业务(SDH/GE)、仅在支路盘背板侧上报, 告警端口业务中断。根因在上游/客户设备:
上游客户侧机盘存在 RLOS/LOC_FAULT/LINK_DOWN/LINK_LOS/RS_LOF/PACKET_SD 等告警时下插本告警。
原文处理步骤(3 步):
  1. 进入网管定位网元/机盘/定位信息
  2. 查看上游客户侧机盘是否有上述告警, 处理上游客户侧告警
  3. 告警仍存在 -> 联系售后
其中步骤2引用了 6 个具体上游告警(规则2: 引用必须展开), 故拆为两页面(参照 odu_ais.py):
  - ocsf_main     定位 -> 判断上游客户侧是否有告警; 有则跳上游排查子流程, 无则直下;
                  两路汇聚判消除, 仍存在则联系售后
  - ocsf_upstream 上游客户侧告警逐项排查(RLOS/LINK_DOWN/LINK_LOS/RS_LOF/LOC_FAULT/PACKET_SD
                  均跳已有独立流程图), 每项判消除, 全部未消除返回主流程
key 前缀 ocsf(主流程 ocsf_main)。本告警无本端光功率测量步骤, 不复用 pub_*。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_ocsf_main():
    p = Page("ocsf_main")
    p.add_title("OPU_CSF 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("OPU 客户信号失效(OPUk PT 字节不可用, 指示远端客户层信号失效), 仅非 OTU 业务、仅支路盘背板侧上报 | 次要告警 源 p339\n"
               "根因在上游/客户设备: 上游客户侧机盘存在 RLOS/LOC_FAULT/LINK_DOWN/LINK_LOS/RS_LOF/PACKET_SD 等告警时下插本告警\n"
               "定位 -> 查上游客户侧告警 -> 处理上游 -> 判消除, 仍存在则联系售后",
               x=90, y=52, w=960, h=52)

    CX = 430
    start = p.add_node("收到 OPU_CSF 告警\n(OPU 客户信号失效\n远端客户层信号失效)", STYLE_START, x=CX-140, y=100, w=280, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=200, w=280, h=55)

    # 步骤2: 上游客户侧机盘是否有 RLOS/LOC_FAULT/LINK_DOWN/LINK_LOS/RS_LOF/PACKET_SD 等告警
    q_up = p.add_node("上游客户侧机盘是否有\nRLOS/LOC_FAULT/LINK_DOWN/\nLINK_LOS/RS_LOF/PACKET_SD\n等告警?",
                      STYLE_DECISION, x=CX-130, y=285, w=260, h=120)
    # 有 -> 右侧 detour: 跳上游客户侧告警排查子流程(引用展开为独立跳转页)
    j_upstream = p.add_node("子流程: 上游客户侧告警排查\n(RLOS/LINK_DOWN/LINK_LOS/RS_LOF\n/LOC_FAULT/PACKET_SD 逐项跳转排查)",
                            STYLE_JUMP, x=CX+180, y=300, w=270, h=90, link="ocsf_upstream")

    # 步骤3: 处理后告警消除? (子流程返回后 + 无上游告警, 均汇入此结果判断)
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-130, y=455, w=260, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX-85, y=600, w=170, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=80, y=470, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_up, src_side="bottom", tgt_side="top")

    # q_up: 有(右出)->j_upstream 跳子流程; 无(下出)->q_done 主列直下
    p.add_edge(q_up, j_upstream, label="有", src_side="right", tgt_side="left")
    p.add_edge(q_up, q_done, label="无", src_side="bottom", tgt_side="top")
    # j_upstream(右侧 detour) -> 下行入 q_done 右侧; 通道 x=745(j_upstream 中线) 在 q_done 右外, 不穿节点
    p.add_edge(j_upstream, q_done, src_side="bottom", tgt_side="right", points=[(745, 500)])

    # q_done: 是(下出)->end_ok; 否(左出)->end_b(右侧入)
    p.add_edge(q_done, end_ok, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="right")
    return p


def build_ocsf_upstream():
    p = Page("ocsf_upstream")
    p.add_title("OPU_CSF - 上游客户侧告警排查", x=200, y=15, w=720)
    p.add_note("子流程: OPU_CSF 根因为上游/客户设备, 逐项排查上游客户侧机盘告警并跳对应流程处理 (对应原文步骤2) | 源: 02-告警处理/OPU_CSF.md p339\n"
               "RLOS -> LINK_DOWN -> LINK_LOS -> RS_LOF -> LOC_FAULT -> PACKET_SD (均已有独立流程, 点击跳转); "
               "每项判消除, 全部未消除返回主流程",
               x=90, y=52, w=900, h=48)

    CX = 360
    # 上游告警 -> 目标流程 key (按原文列举顺序); 6 项均已有独立流程图
    UPSTREAM = [
        ("优先排查 RLOS 告警", "rlos_main"),
        ("排查 LINK_DOWN 告警", "ld_main"),
        ("排查 LINK_LOS 告警", "ll_main"),
        ("排查 RS_LOF 告警", "rs_main"),
        ("排查 LOC_FAULT 告警", "locflt_main"),
        ("排查 PACKET_SD 告警", "pktsd_main"),
    ]

    start = p.add_node("进入子流程\n(上游客户侧告警排查)", STYLE_START, x=CX-100, y=85, w=240, h=45)

    # 纵向链: 跳转 -> 判断(消除?) 交替, 数据驱动
    JY0, JH, QH, CYCLE = 140, 48, 70, 150
    jumps, judges = [], []
    for i, (txt, key) in enumerate(UPSTREAM):
        jy = JY0 + i * CYCLE
        qy = jy + JH + 17
        jumps.append(p.add_node(txt, STYLE_JUMP, x=CX-140, y=jy, w=280, h=JH, link=key))
        judges.append(p.add_node("处理后\nOPU_CSF 消除?", STYLE_DECISION, x=CX-110, y=qy, w=220, h=QH))

    n = len(UPSTREAM)
    last_q_bottom = (JY0 + (n-1)*CYCLE + JH + 17) + QH   # 末判断底部 y
    # end_ok 置右中(用户调整: 上移到中部 510); ret 置末判断正下方
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=750, y=510, w=190, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=CX-110, y=last_q_bottom + 30, w=220, h=55, link="ocsf_main")

    # ---- 边 ----
    p.add_edge(start, jumps[0], src_side="bottom", tgt_side="top")
    for i in range(n):
        p.add_edge(jumps[i], judges[i], src_side="bottom", tgt_side="top")
        if i < n - 1:
            p.add_edge(judges[i], jumps[i+1], label="否", src_side="bottom", tgt_side="top")
    # 末项仍存在 -> 返回主流程
    p.add_edge(judges[-1], ret, label="否", src_side="bottom", tgt_side="top")

    # 是(消除)->end_ok: 各判断右出, 汇入 end_ok 左侧(用户调整: 去 waypoint 自动路由)
    # 6 个互不冲突入口: l_a/l_b/left/l_c/l_d(左侧) + b_left(末项底部)
    anchors = ["l_a", "l_b", "left", "l_c", "l_d", "b_left"]
    for i in range(n):
        p.add_edge(judges[i], end_ok, label="是", src_side="right", tgt_side=anchors[i])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("ocsf_main", "OPU_CSF-主流程", build_ocsf_main),
    ("ocsf_upstream", "OPU_CSF-上游客户侧告警排查", build_ocsf_upstream),
]
INDEX_ENTRIES = [
    ('OPU_CSF 告警\n(2 子页面)', "ocsf_main", "left"),
]
