# -*- coding: utf-8 -*-
"""
flows/flexo_lof.py — FLEXO_LOF / FLEXO_LOM 告警(FlexO 帧丢失/复帧丢失)处理流程。
源: 02-告警处理/FLEXO_LOF.md (6.72, p218) 与 FLEXO_LOM.md (6.71, p221)。

FLEXO_LOF = FlexO 开销帧丢失(OTUCn 层 AM 块连续 5 帧失步, OOF 持续 3ms);
FLEXO_LOM = FlexO 复帧丢失。B08 新增, 均紧急告警, 业务中断。属 FlexO 层帧同步原发类
(同质于 OTU_LOF: 正向下插 ODU_AIS, 反向回插 BDI)。两者原文处理步骤完全相同, 按单波/多波分流:
  单波: a)业务/FEC类型一致? 否->一致; b)输入光功率正常? 否->IOP_LOW/HIGH(pub_opwr);
        c)对端机盘波分侧硬环回, 对端告警未消->对端故障换光模块和机盘; d)本端光口硬环回,
          告警未消->换光模块和机盘
  多波: 线路故障 -> 参考线路故障排查(pub_linefault)
两页面(参照 otu_lof.py 单波/多波分流):
  - flexo_main 定位 -> 单波/多波分流(单波->flexo_single; 多波->pub_linefault) -> 汇聚判消除, 仍存在售后
  - flexo_single 单波排查链(类型->光功率->对端环回->本端环回->换盘)
key 前缀 flexo。归 FlexO层。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_flexo_main():
    p = Page("flexo_main")
    p.return_node = (925, 775)
    p.add_title("FLEXO_LOF / FLEXO_LOM 告警处理 - 主流程", x=220, y=15, w=720)
    p.add_note("紧急告警 | FlexO 帧丢失(LOF)/复帧丢失(LOM), OTUCn 层 AM 块失步 | 业务中断 | 源: FLEXO_LOF.md p218 / FLEXO_LOM.md p221\n"
               "正向下插 ODU_AIS, 反向回插 BDI | 单波: 类型/光功率/环回定位; 多波: 线路故障(pub_linefault)",
               x=90, y=52, w=960, h=48)

    CX = 430
    start = p.add_node("收到 FLEXO_LOF / FLEXO_LOM 告警\n(FlexO 帧丢失/复帧丢失\n业务中断)", STYLE_START, x=CX-170, y=110, w=340, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=210, w=280, h=55)

    # 单波/多波分流
    q_wave = p.add_node("告警上报范围?\n(单波 / 多波)", STYLE_DECISION, x=CX-120, y=295, w=240, h=95)
    j_single = p.add_node("子流程: 单波排查\n(类型/光功率/环回定位)", STYLE_JUMP, x=40, y=425, w=300, h=70, link="flexo_single")
    j_fiber = p.add_node("公共子流程: 线路故障排查\n(多波=线路故障)", STYLE_JUMP, x=540, y=425, w=320, h=70, link="pub_linefault")

    # 两路汇聚判消除
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=565, w=220, h=90)
    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=CX+220, y=580, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-110, y=715, w=220, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_wave, src_side="bottom", tgt_side="top")
    # 分流: 单波(左)->j_single; 多波(右)->j_fiber
    p.add_edge(q_wave, j_single, label="单波", src_side="left", tgt_side="top")
    p.add_edge(q_wave, j_fiber, label="多波", src_side="right", tgt_side="top")
    # 两路 -> 汇聚 q_done (j_single 左入 / j_fiber 顶入, 不同边)
    p.add_edge(j_single, q_done, src_side="bottom", tgt_side="left")
    p.add_edge(j_fiber, q_done, src_side="bottom", tgt_side="top")
    # q_done: 是(右)->end_ok; 否(下)->售后
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_flexo_single():
    p = Page("flexo_single")
    p.add_title("FLEXO_LOF/LOM - 单波排查", x=250, y=15, w=660)
    p.add_note("子流程: 单波上告 FLEXO_LOF/LOM 的逐段定位 (对应原文单波步骤 a-d) | 源 p221-218\n"
               "业务/FEC类型一致? -> 输入光功率(pub_opwr) -> 对端机盘波分侧硬环回(未消=对端故障换盘) -> 本端光口硬环回(未消换盘) -> 返回主流程",
               x=80, y=52, w=960, h=48)

    CX = 430
    RX = 720
    start = p.add_node("进入子流程\n(单波排查)", STYLE_START, x=CX-110, y=100, w=220, h=45)

    # a) 业务/FEC类型一致?
    q_type = p.add_node("两块对接机盘\n业务类型/FEC类型一致?", STYLE_DECISION, x=CX-140, y=165, w=280, h=90)
    a_type = p.add_node("排查不一致原因\n使两机盘业务/FEC类型一致", STYLE_ACTION, x=RX+10, y=177.5, w=210, h=65)

    # b) 输入光功率正常?
    q_opwr = p.add_node("告警位置\n输入光功率及信噪比\n是否正常?", STYLE_DECISION, x=CX-130, y=295, w=260, h=90)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(过低/过高参照 IOP_LOW/HIGH)", STYLE_JUMP,
                        x=RX+10, y=308, w=210, h=65, link="pub_opwr")

    # c) 对端机盘波分侧硬环回
    a_loop_peer = p.add_node("将对端机盘波分侧光口硬环回", STYLE_ACTION, x=CX-150, y=425, w=300, h=50)
    q_peer = p.add_node("环回后\n对端告警未消失?", STYLE_DECISION, x=CX-130, y=500, w=260, h=90)
    a_swap_peer = p.add_node("对端机盘故障\n更换对端光模块和机盘", STYLE_ACTION, x=RX+10, y=515, w=210, h=65)

    # d) 本端光口硬环回
    a_loop_local = p.add_node("对上报告警的光口硬件环回", STYLE_ACTION, x=CX-140, y=630, w=280, h=50)
    q_local = p.add_node("环回后\n告警消失?", STYLE_DECISION, x=CX-130, y=705, w=260, h=90)
    a_swap_local = p.add_node("本端机盘故障\n更换本端光模块和机盘", STYLE_ACTION, x=RX+10, y=717.5, w=210, h=65)

    ret = p.add_node("返回主流程\n(判消除)", STYLE_JUMP, x=CX-110, y=830, w=220, h=55, link="flexo_main")
    j_lf = p.add_node("公共子流程: 线路故障排查\n(本端更换后仍存在)", STYLE_JUMP, x=320, y=930, w=220, h=55, link="pub_linefault")

    # ---- 边 ----
    p.add_edge(start, q_type, src_side="bottom", tgt_side="top")
    # q_type: 否(右)->a_type; 是(下)->q_opwr
    p.add_edge(q_type, a_type, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_type, q_opwr, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_type, q_opwr, anchors="exitX=0.5;exitY=1;entryX=0.727;entryY=0.278;")

    # q_opwr: 否(右)->j_opwr; 是(下)->a_loop_peer
    p.add_edge(q_opwr, j_opwr, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_opwr, a_loop_peer, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(j_opwr, a_loop_peer, src_side="bottom", tgt_side="right")

    # c) 对端环回链
    p.add_edge(a_loop_peer, q_peer, src_side="bottom", tgt_side="top")
    # q_peer: 是(未消,右)->a_swap_peer 换对端盘; 否(消,下)->a_loop_local
    p.add_edge(q_peer, a_swap_peer, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_peer, a_loop_local, label="否", src_side="bottom", tgt_side="top")

    # d) 本端环回链
    p.add_edge(a_loop_local, q_local, src_side="bottom", tgt_side="top")
    # q_local: 否(未消,右)->a_swap_local 换本端盘; 是(消,下)->ret
    p.add_edge(q_local, a_swap_local, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_local, ret, label="是", src_side="bottom", tgt_side="top")

    # 两个换盘节点 -> 返回主流程(经 RX 通道下行入 ret 右侧)
    p.add_edge(a_swap_peer, ret, src_side="right", tgt_side="right", points=[(980, 547.5), (980, 857.5)])
    p.add_edge(a_swap_local, ret, anchors="exitX=0.5;exitY=1;entryX=0.75;entryY=0;")
    p.add_edge(a_swap_local, j_lf, label="仍存在", anchors="exitX=1;exitY=0.75;entryX=1;entryY=0.5;", points=[(1000, 766), (1000, 957)])
    p.add_edge(j_lf, ret, label="排查后", anchors="exitX=0.5;exitY=0;entryX=0.5;entryY=1;")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("flexo_main", "FLEXO_LOF/LOM-主流程", build_flexo_main),
    ("flexo_single", "FLEXO_LOF/LOM-单波排查", build_flexo_single),
]
INDEX_ENTRIES = [
    ('FLEXO_LOF/LOM 告警\n(2 子页面)', "flexo_main", "left"),
]
