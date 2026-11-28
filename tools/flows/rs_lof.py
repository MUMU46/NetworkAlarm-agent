# -*- coding: utf-8 -*-
"""
flows/rs_lof.py — RS_LOF 告警(再生段帧丢失)处理流程。源: 02-告警处理/RS_LOF.md。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                 STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)

def build_rs_main():
    p = Page("rs_main")
    p.add_title("RS_LOF 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | 再生段帧丢失, 业务中断 | 源: 02-告警处理/RS_LOF.md p457\n按告警位置分流排查, 子流程处理后判断告警是否消除", x=180, y=52, w=800, h=36)

    CX = 460
    start = p.add_node("收到 RS_LOF 告警\n(再生段帧丢失, 业务中断)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    q_loc = p.add_node("告警位置?\n(支路Client口还是线路盘)", STYLE_DECISION, x=CX-130, y=260, w=260, h=90)

    j_client = p.add_node("子流程: 支路口排查\n(业务类型/光功率/环回/换盘)", STYLE_JUMP, x=CX+150, y=330, w=300, h=55, link="rs_client")
    j_line = p.add_node("子流程: 线路盘排查\n(光功率/层告警/环回定位)", STYLE_JUMP, x=CX-450, y=330, w=300, h=55, link="rs_line")

    q_done = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=470, w=200, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+210, y=585, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-390, y=585, w=190, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_loc, src_side="bottom", tgt_side="top")
    p.add_edge(q_loc, j_client, label="支路Client口", src_side="right", tgt_side="top")
    p.add_edge(q_loc, j_line, label="线路盘", src_side="left", tgt_side="top")
    # 两子流程 -> q_done: 入口分置 q_done 顶角(右角/左角), 避免末端竖线共线重叠(原均 entryX=0.5)
    p.add_edge(j_client, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;", points=[(760, 430), (510, 430)])
    p.add_edge(j_line, q_done, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;", points=[(160, 430), (410, 430)])
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top", points=[(CX+295, 515)])
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="top", points=[(CX-295, 515)])
    return p


def build_rs_client():
    p = Page("rs_client")
    p.add_title("RS_LOF - 支路口排查", x=250, y=15, w=640)
    p.add_note("支路接口盘 Client 口产生 RS_LOF 的排查 (对应原文步骤1-5)\n每项处理后判断告警是否消除, 已消除即结束", x=140, y=39, w=840, h=36)

    # 单链纵向布局: 主链走左列, "否"分支处理在右列, end_ok 在最右 x=790 列
    QX = 200; AX = 480; EX = 850; Y0 = 75; DY = 85
    start = p.add_node("进入子流程\n(告警在支路Client口)", STYLE_START, x=QX-20, y=Y0, w=240, h=40)

    # 1. 业务类型 (判断+处理+回检)
    q1 = p.add_node("Client口业务类型\n与交叉配置一致?", STYLE_DECISION, x=QX, y=Y0+55, w=200, h=75)
    a1 = p.add_node("更改仪表设置\n或交叉配置", STYLE_ACTION, x=AX, y=Y0+58, w=210, h=65)

    # 2. 光功率 -> 公共光功率检查 -> 处理后判断
    q2 = p.add_node("Client口接收光功率\n在接收灵敏度范围内?", STYLE_DECISION, x=QX, y=225, w=200, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=AX, y=230, w=230, h=65, link="pub_opwr")
    q2b = p.add_node("光功率处理后\n告警消除?", STYLE_DECISION, x=QX, y=320, w=200, h=75)

    # 3. 环回 Client 口 (动作->判断->处理)
    a3 = p.add_node("尾纤环回 Client口\n业务信号", STYLE_ACTION, x=QX, y=420, w=200, h=65)
    q3 = p.add_node("环回后\n告警消失?", STYLE_DECISION, x=QX, y=497.5, w=200, h=75)
    a_cust = p.add_node("排除客户侧设备\n及连接故障", STYLE_ACTION, x=AX, y=502.5, w=210, h=65)

    # 4. 更换光模块或机盘 (处理) -> 判断
    a4 = p.add_node("更换光模块\n(支持热插拔)或机盘", STYLE_ACTION, x=QX, y=600, w=200, h=70)
    q4 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=QX, y=700, w=200, h=75)

    # 结束: end_ok 最右侧 x=850 列, 各"是"边经错开的竖直通道(x=800/815/830); ret 主链末尾
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=720, y=505, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=QX-20, y=800, w=240, h=55, link="rs_main")

    # 边
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 1. 业务类型
    p.add_edge(q1, a1, label="否", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, src_side="top", tgt_side="right", points=[(AX+105, Y0+55-3), (QX+200, Y0+55-3)])
    p.add_edge(q1, q2, label="是", src_side="bottom", tgt_side="top")
    # 2. 光功率
    p.add_edge(q2, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q2b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;", points=[(595, 319)])
    p.add_edge(q2, q2b, label="是", src_side="bottom", tgt_side="top")
    # 3. 环回
    p.add_edge(q2b, a3, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a3, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, a_cust, label="是", src_side="right", tgt_side="left")
    p.add_edge(q3, a4, label="否", src_side="bottom", tgt_side="top")
    # 4. 更换后判断
    p.add_edge(a4, q4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, ret, label="否", src_side="bottom", tgt_side="top")
    # 各"是"边: 经右侧 x=790 通道到 end_ok, 三条入边方向不同 (left/top/bottom)
    p.add_edge(q2b, end_ok, label="是,已消除", src_side="right", tgt_side="top")
    p.add_edge(a_cust, end_ok, src_side="right", tgt_side="left")
    p.add_edge(q4, end_ok, label="是,已消除", src_side="right", tgt_side="bottom")
    return p


def build_rs_line():
    p = Page("rs_line")
    p.add_title("RS_LOF - 线路盘排查", x=250, y=15, w=640)
    p.add_note("线路接口盘产生 RS_LOF 的排查 (对应原文步骤1-3)\n每项处理后判断告警是否消除, 已消除即结束", x=150, y=52, w=840, h=36)

    QX = 200; AX = 560; Y0 = 85; DY = 105
    start = p.add_node("进入子流程\n(告警在线路盘)", STYLE_START, x=QX-20, y=Y0, w=240, h=40)

    # 1. 光功率 -> 公共光功率检查 -> 处理后判断
    q1 = p.add_node("本端线路盘接收光功率\n在接收灵敏度范围内?", STYLE_DECISION, x=QX, y=Y0+55, w=200, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=AX, y=Y0+58, w=230, h=65, link="pub_opwr")
    q1b = p.add_node("光功率处理后\n告警消除?", STYLE_DECISION, x=QX, y=Y0+55+DY, w=200, h=75)

    # 2. OCH/OTU/ODUk 层告警
    q2 = p.add_node("OCH/OTU/ODUk层\n有振荡告警?", STYLE_DECISION, x=195, y=Y0+55+2*DY, w=210, h=75)
    a2 = p.add_node("子流程: FEC_C_SD 告警处理\n(同层: FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD 均已有流程)", STYLE_JUMP, x=AX, y=Y0+58+2*DY, w=230, h=65, link="feccsd_main")

    # 3. 环回定位本端/对端
    a3 = p.add_node("尾纤环回本端\n线路盘信号", STYLE_ACTION, x=195, y=460, w=210, h=65)
    q3 = p.add_node("环回后\n告警消失?", STYLE_DECISION, x=QX, y=550, w=200, h=75)
    a_local = p.add_node("本端故障\n更换光模块/本端线路盘", STYLE_ACTION, x=195, y=660, w=210, h=70)
    a_peer = p.add_node("对端故障\n更换光模块/对端线路盘", STYLE_ACTION, x=AX, y=552.5, w=210, h=70)

    # 结束
    q_end = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=QX-10, y=752, w=220, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=700, y=897, w=210, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=QX-40, y=902, w=280, h=55, link="rs_main")

    # 边
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 1. 光功率: j_opwr->q1b 走 bottom 入, q1->q1b 走 left 入(方向互斥)
    p.add_edge(q1, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q1b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q1, q1b, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q1b, end_ok, label="是,已消除", src_side="right", tgt_side="right", points=[(910, 283)])
    p.add_edge(q1b, q2, label="否", src_side="bottom", tgt_side="top")
    # 2. 层告警
    p.add_edge(q2, a2, label="是", src_side="right", tgt_side="left")
    p.add_edge(a2, q2, src_side="top", tgt_side="right", points=[(AX+115, Y0+55+2*DY-3), (QX+210, Y0+55+2*DY-3)])
    p.add_edge(q2, a3, label="否", src_side="bottom", tgt_side="top")
    # 3. 环回定位
    p.add_edge(a3, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, a_peer, label="是", src_side="right", tgt_side="left")
    p.add_edge(q3, a_local, label="否", src_side="bottom", tgt_side="top")
    # a_local 从 q_end 顶部入; a_peer 右侧出, 下绕到 end_ok 下方再左进 q_end 底部
    p.add_edge(a_local, q_end, src_side="bottom", tgt_side="top")
    # a_peer 在右侧, 绕到 q_end 下方(y=760, 处于 q_end 底750 与 ret 顶770 之间)再上行入 q_end 底部
    p.add_edge(a_peer, q_end, src_side="bottom", tgt_side="right")
    # 结束: q_end 是->end_ok 经 end_ok 上方(y=658) 下落入顶(与 q1b 的 left 入互斥)
    p.add_edge(q_end, end_ok, label="是,已消除", anchors="exitX=1;exitY=1;entryX=0.5;entryY=0;")
    p.add_edge(q_end, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("rs_main", "RS_LOF-主流程", build_rs_main),
    ("rs_client", "RS_LOF-支路口排查", build_rs_client),
    ("rs_line", "RS_LOF-线路盘排查", build_rs_line),
]
INDEX_ENTRIES = [
    ('RS_LOF 告警\n(3 子页面)', "rs_main", "left"),
]
