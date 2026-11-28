# -*- coding: utf-8 -*-
"""
flows/odu_ais.py — ODU_AIS 告警(ODU 告警指示信号, AIS 维护信号)处理流程。
源: 02-告警处理/ODU_AIS.md (章节 6.163, p323)。

ODU_AIS 为维护信号(上游业务失效信息向下游/客户层传递), 故障点不在 AIS 上报点,
应逆业务流向上游排查。处理核心是定位上报位置并消除上游根因:
客户侧上报 -> 检查输入信号是否含 ODU_AIS 或仪表下插, 处理客户端设备/取消仪表 AIS;
线路盘背板/面板/支路盘上报 -> 逆流查找上游 ODU/OTU/物理层告警(RLOS/OTRX_ABSENT/ODU_LOF/
OTU_AIS/SM_TIM 等)并参照对应告警流程处理;
仍存在 -> 逆流找首个上报机盘, 查上游网管是否插入 ODU_AIS 维护信号, 若有则取消;
仍未消除 -> 联系售后。

两页面:
  - odais_main     定位 -> 位置分流(客户侧/线路盘·支路盘); 客户侧自处理, 线路盘跳上游排查子流程;
                   两路汇聚判消除, 仍存在则查网管维护信号下插, 再不济联系售后
  - odais_upstream 线路盘/支路盘侧上游告警逐项排查(5 告警跳转链, 引用展开为独立跳转页),
                   每项判消除, 全部未消除返回主流程
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_odais_main():
    p = Page("odais_main")
    p.add_title("ODU_AIS 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | ODU 告警指示信号(AIS), 该 ODU 通道业务失效 | 源: 02-告警处理/ODU_AIS.md p323\n"
               "按上报位置分流: 客户侧检查输入信号/仪表下插; 线路盘·支路盘逆流排查上游告警; 仍存在则查网管维护信号下插",
               x=140, y=52, w=840, h=36)

    CX = 430

    # ---- 顶部: 收到告警 -> 定位 -> 位置分流 ----
    start = p.add_node("收到 ODU_AIS 告警\n(ODU 告警指示信号)", STYLE_START, x=CX-130, y=85, w=260, h=50)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=160, w=280, h=50)
    q_loc = p.add_node("告警上报位置?\n(客户侧 / 线路盘·支路盘)", STYLE_DECISION, x=CX-130, y=235, w=260, h=90)

    # ---- 客户侧分支 (左列, 单动作) ----
    a_client = p.add_node("客户侧: 检查输入信号是否含 ODU_AIS\n或仪表下插; 处理客户端设备/取消仪表 AIS",
                          STYLE_ACTION, x=20, y=395, w=270, h=80)

    # ---- 线路盘·支路盘分支 (右列, 跳上游排查子流程) ----
    j_upstream = p.add_node("子流程: 上游告警排查\n(逆流查找 RLOS/OTRX_ABSENT/ODU_LOF/OTU_AIS/SM_TIM 等)",
                            STYLE_JUMP, x=560, y=400, w=300, h=70, link="odais_upstream")

    # ---- 两路汇聚: 结果判断1 ----
    q_done1 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=555, w=220, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=620, y=570, w=180, h=60)

    # ---- 维护信号回退 (原文步骤4): q_done1 否 -> 找首个上报机盘查网管配置 ----
    a_maint = p.add_node("逆流找到首个上报 ODU_AIS 的机盘\n查看其上游机盘网管配置", STYLE_ACTION, x=CX-140, y=705, w=280, h=70)
    q_maint = p.add_node("上游网管是否插入\nODU_AIS 维护信号?", STYLE_DECISION, x=CX-110, y=815, w=220, h=90)
    a_cancel = p.add_node("取消插入\n该维护信号", STYLE_ACTION, x=600, y=825, w=210, h=70)
    q_done2 = p.add_node("取消后\n告警消除?", STYLE_DECISION, x=CX-110, y=965, w=220, h=90)

    # ---- 终止节点 ----
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=30, y=980, w=220, h=70)

    # ---- 边 ----
    # 顶部链
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_loc, src_side="bottom", tgt_side="top")
    # 位置分流: 客户侧(左出, 横到 a_client 顶) / 线路盘·支路盘(右出, 横到 j_upstream 顶)
    p.add_edge(q_loc, a_client, label="客户侧", src_side="left", tgt_side="top", points=[(155, 280)])
    p.add_edge(q_loc, j_upstream, label="线路盘·支路盘", src_side="right", tgt_side="top", points=[(710, 280)])

    # 两路动作 -> 汇聚结果判断1 (a_client 左侧入 / j_upstream 顶部入, 不同边避免方向冲突)
    p.add_edge(a_client, q_done1, src_side="bottom", tgt_side="left", points=[(155, 600)])
    p.add_edge(j_upstream, q_done1, src_side="bottom", tgt_side="top", points=[(710, 510), (430, 510)])

    # 结果1: 是(消除)->end_ok (右出直入); 否(仍存在)->a_maint (下出, 进入维护信号回退)
    p.add_edge(q_done1, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done1, a_maint, label="否", src_side="bottom", tgt_side="top")

    # 维护信号链: a_maint -> q_maint
    p.add_edge(a_maint, q_maint, src_side="bottom", tgt_side="top")
    # q_maint: 是(插了维护信号)->a_cancel 取消 (右出); 否(未插, 无更多手段)->end_b 售后 (左出绕到 end_b 顶)
    p.add_edge(q_maint, a_cancel, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_maint, end_b, label="否", src_side="left", tgt_side="top", points=[(140, 860)])
    # a_cancel -> q_done2 (下出, 绕到 q_done2 顶部)
    p.add_edge(a_cancel, q_done2, src_side="bottom", tgt_side="top", points=[(705, 930), (430, 930)])

    # 结果2: 是(消除)->end_ok (右出, 经 end_ok 右外 x=860 通道上绕入右侧, 与 q_done1 左入互斥);
    #        否(仍存在)->end_b (左出, 直入 end_b 右侧)
    p.add_edge(q_done2, end_ok, label="是", src_side="right", tgt_side="right",
               points=[(860, 1010), (860, 600)])
    p.add_edge(q_done2, end_b, label="否", src_side="left", tgt_side="right")
    return p


def build_odais_upstream():
    p = Page("odais_upstream")
    p.return_node = (925, 1010)
    p.add_title("ODU_AIS - 上游告警排查", x=200, y=15, w=720)
    p.add_note("子流程: 线路盘背板/面板/支路盘侧上报 ODU_AIS, 逆流查找上游机盘告警并跳对应流程 (对应原文步骤3) | 源: 02-告警处理/ODU_AIS.md p323\n"
               "RLOS -> OTRX_ABSENT -> ODU_LOF -> OTU_AIS -> SM_TIM (已有独立流程图, 点击跳转); "
               "其余上游告警(ODU_LOM/ODU_OCI/ODU_LCK/OTU_LOF/OTU_LOM)亦已有独立流程图(见告警索引); 每项判消除, 全部未消除返回主流程",
               x=90, y=52, w=900, h=48)

    CX = 360

    start = p.add_node("进入子流程\n(线路盘/支路盘侧上报 ODU_AIS)", STYLE_START, x=245, y=130, w=240, h=45)

    # ---- 5 个上游告警跳转链: 跳转 -> 判断消除? ----
    j_rlos = p.add_node("优先排查 RLOS 告警", STYLE_JUMP, x=225, y=195, w=280, h=48, link="rlos_main")
    q1 = p.add_node("处理后\nODU_AIS 消除?", STYLE_DECISION, x=255, y=260, w=220, h=70)

    j_otrxa = p.add_node("排查 OTRX_ABSENT 告警", STYLE_JUMP, x=225, y=350, w=280, h=48, link="otrx_main")
    q2 = p.add_node("处理后\nODU_AIS 消除?", STYLE_DECISION, x=255, y=415, w=220, h=70)

    j_odulof = p.add_node("排查 ODU_LOF 告警", STYLE_JUMP, x=225, y=505, w=280, h=48, link="odu_main")
    q3 = p.add_node("处理后\nODU_AIS 消除?", STYLE_DECISION, x=255, y=570, w=220, h=70)

    j_oais = p.add_node("排查 OTU_AIS 告警", STYLE_JUMP, x=225, y=660, w=280, h=48, link="oais_main")
    q4 = p.add_node("处理后\nODU_AIS 消除?", STYLE_DECISION, x=255, y=725, w=220, h=70)

    j_smtim = p.add_node("排查 SM_TIM 告警", STYLE_JUMP, x=225, y=815, w=280, h=48, link="smtim_main")
    q5 = p.add_node("处理后\nODU_AIS 消除?", STYLE_DECISION, x=255, y=880, w=220, h=70)

    # 第六层: 其余上游告警 (2026-08-30 补: SOP 主链 5 项之后的「其余上游告警」排查层,
    # 此前 odais_upstream_22 否直接跳过)
    j_other = p.add_node("排查其余上游告警\n(ODU_LOM/ODU_OCI/ODU_LCK/\nOTU_LOF/OTU_LOM, 跳各自主流程页)", STYLE_ACTION,
                         x=225, y=975, w=280, h=70)
    q6 = p.add_node("处理后\nODU_AIS 消除?", STYLE_DECISION, x=255, y=1075, w=220, h=70)

    # ---- 终止节点 ----
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=705, y=568, w=190, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=255, y=1185, w=220, h=55, link="odais_main")

    # ---- 边 ----
    p.add_edge(start, j_rlos, src_side="bottom", tgt_side="top")
    # 否(仍存在)链: 每个判断 -> 下一跳转
    p.add_edge(j_rlos, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j_otrxa, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_otrxa, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, j_odulof, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_odulof, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, j_oais, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_oais, q4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, j_smtim, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_smtim, q5, src_side="bottom", tgt_side="top")
    # 末项仍存在 -> 其余上游告警层; 第六层仍存在 -> 返回主流程
    p.add_edge(q5, j_other, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_other, q6, src_side="bottom", tgt_side="top")
    p.add_edge(q6, ret, label="否", src_side="bottom", tgt_side="top")

    # 是(消除)->告警消除: 5 条经右侧独立 x 通道汇聚入 end_ok 左侧(l_a/l_b/l_c/l_d/中), 避免共线与穿入
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="l_a")
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="l_b")
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_c")
    p.add_edge(q4, end_ok, label="是", src_side="right", tgt_side="l_d")
    p.add_edge(q5, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0;entryY=1;")
    p.add_edge(q6, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0;entryY=0.9;")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("odais_main", "ODU_AIS-主流程", build_odais_main),
    ("odais_upstream", "ODU_AIS-上游告警排查", build_odais_upstream),
]
INDEX_ENTRIES = [
    ('ODU_AIS 告警\n(2 子页面)', "odais_main", "left"),
]
