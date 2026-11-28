# -*- coding: utf-8 -*-
"""
flows/au_lop.py — AU_LOP 告警(管理单元指针丢失)处理流程。源: 02-告警处理/AU_LOP.md (章节 6.8, p153)。

AU_LOP 为 SDH/VC 管理单元指针丢失(连续 8 帧无效指针或 NDF), 紧急告警, VC4 通道业务中断。
与 RS_LOF/RS_OOF 同属 SDH 段且按告警位置分流(支路Client口/线路盘), 结构照搬 rs_lof.py 三页面:
  - alop_main    定位 -> 告警位置分流(支路Client口/线路盘) -> 两子流程跳转 -> 汇聚判消除
  - alop_client  支路口排查: 本端误码类告警(有则参照处理判消除) ;
                尾纤环回Client口(注意接收功率) -> 消失?(消失->排除客户侧设备及连接; 未消失->换光模块/支路盘) -> 判消除
  - alop_line    线路盘排查: OCH/OTU/ODUk层告警(有则参照处理回检) -> 本端误码类告警(有则参照处理回检) ;
                尾纤环回本端线路盘 -> 消失?(否->本端故障换盘; 是->环回对端线路盘 -> 消失?(是->对端故障换盘; 否->线路故障)) -> 判消除

注: 原文各"参照相关告警处理"目标(RS_EXC/RS_SD/MS_EXC/MS_SD、FEC_C_SD/FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD)
其中仅 RS_EXC 无告警笔记暂无独立流程页(待补), 其余均已存在; 本页按 rs_lof/roof 惯例用 STYLE_ACTION 节点统一承载(非具体跳转)。原文环回步骤仅"注意接收
功率在正常范围内"(注意事项, 非"测光功率->过低/过高"分支), 故不复用 pub_opwr。
key 前缀 alop(主流程 alop_main), 避免冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


# ============================================================
# 页1: AU_LOP 主流程 (定位 -> 告警位置分流 -> 子流程跳转 -> 汇聚判消除)
# 几何照搬 rs_lof/roof 主流程
# ============================================================
def build_alop_main():
    p = Page("alop_main")
    p.add_title("AU_LOP 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | 管理单元指针丢失, VC4通道业务中断 | 源: 02-告警处理/AU_LOP.md p153\n"
               "按告警位置分流排查, 子流程处理后判断告警是否消除", x=180, y=52, w=800, h=36)

    CX = 460
    start = p.add_node("收到 AU_LOP 告警\n(管理单元指针丢失, 业务中断)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    q_loc = p.add_node("告警位置?\n(支路Client口还是线路盘)", STYLE_DECISION, x=CX-130, y=260, w=260, h=90)

    j_client = p.add_node("子流程: 支路口排查\n(查误码/环回Client口/换盘)", STYLE_JUMP, x=CX+150, y=330, w=300, h=55, link="alop_client")
    j_line = p.add_node("子流程: 线路盘排查\n(查层告警/误码/环回定位)", STYLE_JUMP, x=CX-450, y=330, w=300, h=55, link="alop_line")

    q_done = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=470, w=200, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+210, y=585, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-390, y=585, w=190, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_loc, src_side="bottom", tgt_side="top")
    p.add_edge(q_loc, j_client, label="支路Client口", src_side="right", tgt_side="top")
    p.add_edge(q_loc, j_line, label="线路盘", src_side="left", tgt_side="top")
    p.add_edge(j_client, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(j_line, q_done, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;")
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top", points=[(CX+295, 515)])
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="top", points=[(CX-295, 515)])
    return p


# ============================================================
# 页2: AU_LOP - 支路口排查 (主列纵向, 处理 detour 右列, end_ok 最右独立通道)
# ============================================================
def build_alop_client():
    p = Page("alop_client")
    p.add_title("AU_LOP - 支路口排查", x=250, y=15, w=640)
    p.add_note("支路盘 Client 口产生 AU_LOP 的排查 (对应原文步骤1-2) | 源: 02-告警处理/AU_LOP.md p153\n"
               "查误码类告警(有则参照处理判消除) -> 尾纤环回Client口(注意接收功率): 消失->排除客户侧设备及连接; 未消失->换光模块/支路盘; 各判消除",
               x=110, y=52, w=900, h=36)

    # 主列 QX=200(x[200,420]); 右列 AX=520(x[520,760]); 结束 EX=820(x[820,1000])
    start = p.add_node("进入子流程\n(告警在支路Client口)", STYLE_START, x=190, y=90, w=240, h=40)

    # 步骤1: 本端误码类告警? (是->参照处理, detour 右列; 否->直下消除判断)
    q1 = p.add_node("本端是否存在\n误码类告警?\n(RS_EXC/RS_SD/MS_EXC/MS_SD)", STYLE_DECISION, x=200, y=150, w=220, h=75)
    a1 = p.add_node("参照误码类告警处理\n(优先消除误码类告警)", STYLE_ACTION, x=520, y=153, w=240, h=65)
    q1b = p.add_node("AU_LOP\n告警消除?", STYLE_DECISION, x=200, y=260, w=220, h=75)

    # 步骤2: 尾纤环回Client口 -> 消失? (消失->排除客户侧; 未消失->换盘)
    a2 = p.add_node("尾纤环回Client口业务信号\n(注意接收功率在正常范围)", STYLE_ACTION, x=200, y=375, w=220, h=65)
    q2 = p.add_node("环回后\n告警消失?", STYLE_DECISION, x=200, y=470, w=220, h=75)
    a_cust = p.add_node("排除客户侧设备\n及客户侧至支路口连接故障", STYLE_ACTION, x=520, y=473, w=240, h=65)
    a3 = p.add_node("更换支路盘光模块\n(支持可插拔)或支路盘", STYLE_ACTION, x=200, y=580, w=220, h=70)
    q3 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=200, y=685, w=220, h=75)

    # 结束: end_ok 最右; 3 条"消除是"边经独立通道入左侧 l_a/l_c/l_d(错位 entryY)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=820, y=575, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=180, y=790, w=260, h=55, link="alop_main")

    # ---- 边 ----
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤1: q1 是(右)->a1; a1->q1b(下->右, 绕到 q1b 右侧入); q1 否(下)->q1b
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q1, q1b, label="否", src_side="bottom", tgt_side="top")
    # q1b: 是(右)->end_ok(l_a, 通道 x=440); 否(下)->a2
    p.add_edge(q1b, end_ok, label="是", src_side="right", tgt_side="l_a", points=[(790, 297.5), (790, 587)])
    p.add_edge(q1b, a2, label="否", src_side="bottom", tgt_side="top")
    # 步骤2: a2->q2; q2 是(右)->a_cust; q2 否(下)->a3
    p.add_edge(a2, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, a_cust, label="是", src_side="right", tgt_side="left")
    p.add_edge(q2, a3, label="否", src_side="bottom", tgt_side="top")
    # a_cust(右)->end_ok(l_c, 通道 x=790 在结束节点左外); a3->q3
    p.add_edge(a_cust, end_ok, src_side="right", tgt_side="l_c",
               points=[(820, 505.5), (820, 611)])
    p.add_edge(a3, q3, src_side="bottom", tgt_side="top")
    # q3: 是(右)->end_ok(l_d, 通道 x=460); 否(下)->ret
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_d")
    p.add_edge(q3, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页3: AU_LOP - 线路盘排查 (主列纵向, 层告警/误码回检 detour 右列, 环回两段定位)
# ============================================================
def build_alop_line():
    p = Page("alop_line")
    p.add_title("AU_LOP - 线路盘排查", x=230, y=15, w=660)
    p.add_note("线路盘产生 AU_LOP 的排查 (对应原文步骤1-4) | 源: 02-告警处理/AU_LOP.md p153\n"
               "查OCH/OTU/ODUk层告警(有则参照处理回检) -> 查误码类告警(有则参照处理回检) -> "
               "环回本端线路盘定位 -> 环回对端线路盘定位; 换盘/线路处理后判消除",
               x=90, y=52, w=960, h=48)

    # 主列 QX=220(x[220,440]); 右列 AX=580(x[580,820]); q_end 置右列(a_local/a_peer 下方)
    start = p.add_node("进入子流程\n(告警在线路盘)", STYLE_START, x=200, y=90, w=260, h=40)

    # 步骤1: OCH/OTU/ODUk 层告警? (是->参照处理+回检; 否->下一步)
    q1 = p.add_node("OCH/OTU/ODUk层\n有告警?\n(FEC_C_SD/FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD)",
                    STYLE_DECISION, x=220, y=150, w=220, h=80)
    a1 = p.add_node("参照层告警处理\n(FEC/SM/PM_BIP8_SD 等)", STYLE_ACTION, x=580, y=155, w=240, h=65)

    # 步骤2: 本端误码类告警? (是->参照处理+回检; 否->下一步)
    q2 = p.add_node("本端是否存在\n误码类告警?\n(RS_EXC/RS_SD/MS_EXC/MS_SD)",
                    STYLE_DECISION, x=220, y=270, w=220, h=80)
    a2 = p.add_node("参照误码类告警处理\n(RS_EXC/RS_SD/MS_EXC/MS_SD)", STYLE_ACTION, x=580, y=275, w=240, h=65)

    # 步骤3: 尾纤环回本端线路盘 -> 消失? (是->下一步环回对端; 否->本端故障换盘)
    a3 = p.add_node("尾纤环回本端线路盘\n业务信号(注意接收功率)", STYLE_ACTION, x=220, y=390, w=220, h=65)
    q3 = p.add_node("本端环回后\n告警消失?", STYLE_DECISION, x=220, y=485, w=220, h=80)
    a_local = p.add_node("本端线路盘故障\n更换本端光模块/机盘", STYLE_ACTION, x=580, y=490, w=240, h=70)

    # 步骤4: 尾纤环回对端线路盘 -> 消失? (是->对端故障换盘; 否->线路故障)
    a4 = p.add_node("尾纤环回对端线路盘\n业务信号(注意接收功率)", STYLE_ACTION, x=220, y=600, w=220, h=65)
    q4 = p.add_node("对端环回后\n告警消失?", STYLE_DECISION, x=220, y=695, w=220, h=80)
    a_peer = p.add_node("对端线路盘故障\n更换对端光模块/机盘", STYLE_ACTION, x=570, y=700, w=240, h=70)
    a_line = p.add_node("子流程: 线路故障排查\n(现象1-5)", STYLE_JUMP, x=220, y=814, w=220, h=65, link="pub_linefault")

    # 结束: q_end 置右列(a_peer 下方); a_local 经右外通道 x=860 入 q_end 右; a_peer 直下入 q_end 顶; a_line 左入 q_end
    q_end = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=580, y=807, w=220, h=80)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=600, y=920, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=210, y=922.5, w=240, h=55, link="alop_main")

    # ---- 边 ----
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤1: q1 是(右)->a1; a1->q1 回检(顶->右); q1 否(下)->q2
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, src_side="top", tgt_side="right", points=[(700, 147), (440, 147)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    # 步骤2: q2 是(右)->a2; a2->q2 回检; q2 否(下)->a3
    p.add_edge(q2, a2, label="是", src_side="right", tgt_side="left")
    p.add_edge(a2, q2, src_side="top", tgt_side="right", points=[(700, 267), (440, 267)])
    p.add_edge(q2, a3, label="否", src_side="bottom", tgt_side="top")
    # 步骤3: a3->q3; q3 是(下)->a4; q3 否(右)->a_local
    p.add_edge(a3, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, a4, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q3, a_local, label="否", src_side="right", tgt_side="left")
    # 步骤4: a4->q4; q4 是(右)->a_peer; q4 否(下)->a_line
    p.add_edge(a4, q4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, a_peer, label="是", src_side="right", tgt_side="left")
    p.add_edge(q4, a_line, label="否", src_side="bottom", tgt_side="top")
    # 三路汇聚 q_end: a_line(主列, 右出)->q_end 左; a_peer(右列, 下出)->q_end 顶; a_local(右列, 右出经 x=860)->q_end 右
    p.add_edge(a_line, q_end, src_side="right", tgt_side="left")
    p.add_edge(a_peer, q_end, src_side="bottom", tgt_side="top")
    p.add_edge(a_local, q_end, src_side="right", tgt_side="right")
    # q_end: 是(b_right)->end_ok; 否(b_left)->ret
    p.add_edge(q_end, end_ok, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_end, ret, label="否", src_side="b_left", tgt_side="top",
               points=[(624, 905), (300, 905)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("alop_main", "AU_LOP-主流程", build_alop_main),
    ("alop_client", "AU_LOP-支路口排查", build_alop_client),
    ("alop_line", "AU_LOP-线路盘排查", build_alop_line),
]
INDEX_ENTRIES = [
    ('AU_LOP 告警\n(3 子页面)', "alop_main", "left"),
]
