# -*- coding: utf-8 -*-
"""
flows/otu_ssf.py — OTU_SSF 告警(OTU 服务层信号失效)处理流程。
源: 02-告警处理/OTU_SSF.md (章节 6.201, p385)。

OTU_SSF 为 OTUk 层服务层信号失效告警, 属伴随告警(伴随 RLOS/OTRX_ABSENT/
OTU_AIS/OTU_LOF/OTU_LOM 等出现), 本身无下插/回插动作, 业务已中断。处理核心是
定位上报网元/单盘/线路号, 识别接收方向伴随的根因告警并参照其告警处理方法消除:
单盘接收方向伴随 RLOS/OTRX_ABSENT -> 优先处理该组(步骤2);
单盘接收方向伴随 OTU_LOF/OTU_LOM/OTU_AIS -> 优先处理该组(步骤3);
仍存在 -> 联系售后(步骤4)。

两页面(key 前缀 otussf):
  - otussf_main     定位 -> 接收方向伴随告警类型分流(步骤1的2路分类); 两路均跳
                   「伴随告警排查」子流程; 汇聚判消除, 仍存在则联系售后(步骤4)
  - otussf_upstream 伴随告警排查: 串行排查 5 个根因告警(RLOS/OTRX_ABSENT/OTU_LOF/
                   OTU_LOM/OTU_AIS, 均已有独立流程图, 点击跳转), 每项判消除,
                   全部未消除返回主流程
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_otussf_main():
    p = Page("otussf_main")
    p.return_node = (910, 760)
    p.add_title("OTU_SSF 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("主要告警 | OTU 服务层信号失效(OTUk 层), 伴随告警, 业务已中断 | 源: 02-告警处理/OTU_SSF.md p385\n"
               "本身无下插/回插动作, 需定位并消除接收方向伴随的根因告警(RLOS/OTRX_ABSENT 或 OTU_LOF/OTU_LOM/OTU_AIS)",
               x=140, y=52, w=840, h=36)

    CX = 430

    # ---- 顶部: 收到告警 -> 定位 -> 伴随告警类型分流 (原文步骤1) ----
    start = p.add_node("收到 OTU_SSF 告警\n(OTU 服务层信号失效, 伴随告警)", STYLE_START, x=CX-130, y=85, w=260, h=50)
    s1 = p.add_node("进入网管查看告警\n确认网元/单盘/线路号, 定位告警", STYLE_ACTION, x=CX-140, y=160, w=280, h=50)
    q_type = p.add_node("接收方向伴随告警类型?\n(RLOS/OTRX_ABSENT 组 /\nOTU_LOF·LOM·AIS 组)", STYLE_DECISION, x=CX-130, y=235, w=260, h=95)

    # ---- 两路分流 -> 均跳「伴随告警排查」子流程 (步骤2 / 步骤3) ----
    j_grp1 = p.add_node("子流程: 排查伴随告警\n(优先 RLOS/OTRX_ABSENT 组, 步骤2)",
                        STYLE_JUMP, x=40, y=400, w=280, h=70, link="otussf_upstream")
    j_grp2 = p.add_node("子流程: 排查伴随告警\n(优先 OTU_LOF/LOM/AIS 组, 步骤3)",
                        STYLE_JUMP, x=560, y=400, w=300, h=70, link="otussf_upstream")

    # ---- 两路汇聚: 结果判断 (步骤4 兜底) ----
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=560, w=220, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=620, y=575, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-110, y=700, w=220, h=70)

    # ---- 边 ----
    # 顶部链
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_type, src_side="bottom", tgt_side="top")
    # 类型分流: 组1(左出, 横到 j_grp1 顶) / 组2(右出, 横到 j_grp2 顶)
    p.add_edge(q_type, j_grp1, label="RLOS/OTRX_ABSENT", src_side="left", tgt_side="top", points=[(180, 282)])
    p.add_edge(q_type, j_grp2, label="OTU_LOF/LOM/AIS", src_side="right", tgt_side="top", points=[(710, 282)])

    # 两路跳转 -> 汇聚结果判断 (j_grp1 左侧入 / j_grp2 顶部入, 不同边避免方向冲突)
    p.add_edge(j_grp1, q_done, src_side="bottom", tgt_side="left", points=[(180, 605)])
    p.add_edge(j_grp2, q_done, src_side="bottom", tgt_side="top", points=[(710, 515), (430, 515)])

    # 结果: 是(消除)->end_ok (右出直入); 否(仍存在)->end_b 售后 (下出直入)
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_otussf_upstream():
    p = Page("otussf_upstream")
    p.return_node = (925, 1010)
    p.add_title("OTU_SSF - 伴随告警排查", x=200, y=15, w=720)
    p.add_note("子流程: 定位后逐项排查接收方向伴随的根因告警并参照其流程处理 (对应原文步骤2/3) | 源: 02-告警处理/OTU_SSF.md p385\n"
               "RLOS -> OTRX_ABSENT -> OTU_LOF -> OTU_LOM -> OTU_AIS (均有独立流程图, 点击跳转); "
               "每项判 OTU_SSF 是否消除, 全部未消除返回主流程联系售后",
               x=90, y=52, w=900, h=48)

    CX = 360

    start = p.add_node("进入子流程\n(OTU_SSF 伴随告警排查)", STYLE_START, x=240, y=120, w=240, h=45)

    # ---- 5 个伴随告警跳转链: 跳转 -> 判断消除? ----
    j_rlos = p.add_node("排查 RLOS 告警", STYLE_JUMP, x=CX-140, y=185, w=280, h=48, link="rlos_main")
    q1 = p.add_node("处理后\nOTU_SSF 消除?", STYLE_DECISION, x=CX-110, y=250, w=220, h=70)

    j_otrxa = p.add_node("排查 OTRX_ABSENT 告警", STYLE_JUMP, x=CX-140, y=340, w=280, h=48, link="otrx_main")
    q2 = p.add_node("处理后\nOTU_SSF 消除?", STYLE_DECISION, x=CX-110, y=405, w=220, h=70)

    j_otulof = p.add_node("排查 OTU_LOF 告警", STYLE_JUMP, x=CX-140, y=495, w=280, h=48, link="otu_main")
    q3 = p.add_node("处理后\nOTU_SSF 消除?", STYLE_DECISION, x=CX-110, y=560, w=220, h=70)

    j_otulom = p.add_node("排查 OTU_LOM 告警", STYLE_JUMP, x=CX-140, y=650, w=280, h=48, link="otulom_main")
    q4 = p.add_node("处理后\nOTU_SSF 消除?", STYLE_DECISION, x=CX-110, y=715, w=220, h=70)

    j_oais = p.add_node("排查 OTU_AIS 告警", STYLE_JUMP, x=CX-140, y=805, w=280, h=48, link="oais_main")
    q5 = p.add_node("处理后\nOTU_SSF 消除?", STYLE_DECISION, x=CX-110, y=870, w=220, h=70)

    # ---- 终止节点 ----
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=720, y=560, w=190, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=CX-110, y=975, w=220, h=55, link="otussf_main")

    # ---- 边 ----
    p.add_edge(start, j_rlos, src_side="bottom", tgt_side="top")
    # 否(仍存在)链: 每个判断 -> 下一跳转
    p.add_edge(j_rlos, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j_otrxa, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_otrxa, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, j_otulof, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_otulof, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, j_otulom, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_otulom, q4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, j_oais, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_oais, q5, src_side="bottom", tgt_side="top")
    # 末项仍存在 -> 返回主流程 (主流程判消除后联系售后)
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
    ("otussf_main", "OTU_SSF-主流程", build_otussf_main),
    ("otussf_upstream", "OTU_SSF-伴随告警排查", build_otussf_upstream),
]
INDEX_ENTRIES = [
    ('OTU_SSF 告警\n(2 子页面)', "otussf_main", "left"),
]
