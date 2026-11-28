# -*- coding: utf-8 -*-
"""
flows/rs_oof.py — RS_OOF 告警(再生段帧失步)处理流程。源: 02-告警处理/RS_OOF.md (章节 6.268, p460)。

RS_OOF 为再生段帧失步(连续 5 帧以上收不到正确 A1/A2 定帧字节), 紧急告警, 业务中断。
与 RS_LOF 同层同质(帧失步 vs 帧丢失), 按告警位置分流, 结构照搬 rs_lof.py 三页面:
  - roof_main    定位 -> 告警位置分流(支路Client口/线路盘) -> 两子流程跳转 -> 汇聚判消除
  - roof_client  支路口排查: 是否伴随RS_LOF(是->参照RS_LOF先处理)->消除? ;
                Client口接收光功率(异常->公共光功率检查)->消除? ;
                尾纤环回Client口 -> 消失?(消失->排除客户侧设备/连接; 未消失->换光模块/机盘)->消除?
  - roof_line    线路盘排查: 本端接收光功率(异常->公共光功率检查)->消除? ;
                OCH/OTU/ODUk层振荡告警(有->参照FEC_C_SD等处理) ;
                尾纤环回对端线路盘 -> 消失?(消失->对端故障; 未消失->本端故障)->消除?
key 前缀 roof(主流程 roof_main), 避免与 rs_/rs_lof 冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_roof_main():
    p = Page("roof_main")
    p.add_title("RS_OOF 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | 再生段帧失步, 业务中断 | 源: 02-告警处理/RS_OOF.md p460\n"
               "按告警位置分流排查, 子流程处理后判断告警是否消除", x=180, y=52, w=800, h=36)

    CX = 460
    start = p.add_node("收到 RS_OOF 告警\n(再生段帧失步, 业务中断)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    q_loc = p.add_node("告警位置?\n(支路Client口还是线路盘)", STYLE_DECISION, x=CX-130, y=260, w=260, h=90)

    j_client = p.add_node("子流程: 支路口排查\n(查RS_LOF/光功率/环回/换盘)", STYLE_JUMP, x=CX+150, y=330, w=300, h=55, link="roof_client")
    j_line = p.add_node("子流程: 线路盘排查\n(光功率/层告警/环回定位)", STYLE_JUMP, x=CX-450, y=330, w=300, h=55, link="roof_line")

    q_done = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=470, w=200, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+210, y=585, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-390, y=585, w=190, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_loc, src_side="bottom", tgt_side="top")
    p.add_edge(q_loc, j_client, label="支路Client口", src_side="right", tgt_side="top")
    p.add_edge(q_loc, j_line, label="线路盘", src_side="left", tgt_side="top")
    p.add_edge(j_line, q_done, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;")
    p.add_edge(j_client, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;", points=[(760, 430), (560, 430)])
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="top")
    return p


def build_roof_client():
    p = Page("roof_client")
    p.add_title("RS_OOF - 支路口排查", x=250, y=15, w=640)
    p.add_note("支路接口盘 Client 口产生 RS_OOF 的排查 (对应原文步骤1-3) | 源: 02-告警处理/RS_OOF.md p460\n"
               "查伴随RS_LOF -> 查Client口光功率(异常->公共光功率检查) -> 尾纤环回Client口定位; 每步判消除",
               x=120, y=52, w=880, h=36)

    # 主链走左列(x=200, w=220 -> x[200,420]); 跳转/动作 detour 右列(x=520, w=240 -> x[520,760]);
    # 结束节点最右 EX=820(x[820,1000])。各"消除"是边经右列与结束节点之间的独立竖直通道入 end_ok 左侧 l_a~l_d。
    start = p.add_node("进入子流程\n(告警在支路Client口)", STYLE_START, x=190, y=85, w=240, h=40)

    # 步骤1: 是否伴随 RS_LOF (是->跳 rs_main 参照先处理; 否->直入消除判断)
    q1 = p.add_node("是否伴随\nRS_LOF告警?", STYLE_DECISION, x=200, y=145, w=220, h=75)
    j1 = p.add_node("参照 RS_LOF 告警\n处理方式先处理", STYLE_JUMP, x=520, y=148, w=240, h=65, link="rs_main")
    q1b = p.add_node("RS_OOF\n告警消除?", STYLE_DECISION, x=200, y=250, w=220, h=75)

    # 步骤2: Client口接收光功率 (异常->公共光功率检查 pub_opwr)
    q2 = p.add_node("Client口接收光功率\n在接收灵敏度范围内?", STYLE_DECISION, x=200, y=355, w=220, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=520, y=358, w=240, h=65, link="pub_opwr")
    q2b = p.add_node("光功率处理后\n告警消除?", STYLE_DECISION, x=200, y=460, w=220, h=75)

    # 步骤3: 尾纤环回 Client口 (动作->消失?->消失:排除客户侧; 未消失:换光模块/机盘->消除?)
    a3 = p.add_node("尾纤环回 Client口\n业务信号(注意接收功率)", STYLE_ACTION, x=200, y=565, w=220, h=65)
    q3 = p.add_node("环回后\n告警消失?", STYLE_DECISION, x=200, y=655, w=220, h=75)
    a_cust = p.add_node("排除客户侧设备\n及连接故障", STYLE_ACTION, x=520, y=658, w=240, h=65)
    a4 = p.add_node("更换光模块(可插拔)\n或更换机盘", STYLE_ACTION, x=200, y=755, w=220, h=70)
    q4 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=200, y=850, w=220, h=75)

    # 结束: end_ok 最右, 4 条"消除是"边经独立通道入左侧 l_a/l_b/l_c/l_d(错位 entryY)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=820, y=560, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=180, y=950, w=260, h=55, link="roof_main")

    # ---- 边 ----
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤1: q1 是(右)->j1; q1 否(下)->q1b; j1->q1b(下->右, 绕到 q1b 右侧入)
    p.add_edge(q1, j1, label="是", src_side="right", tgt_side="left")
    p.add_edge(q1, q1b, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j1, q1b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    # q1b: 是(右)->end_ok(l_a, 通道 x=440); 否(下)->q2
    p.add_edge(q1b, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0;entryY=0;", points=[(820, 287.5)])
    p.add_edge(q1b, q2, label="否", src_side="bottom", tgt_side="top")
    # 步骤2: q2 否,异常(右)->j_opwr; j_opwr->q2b(下->右); q2 是(下)->q2b
    p.add_edge(q2, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q2b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q2, q2b, label="是", src_side="bottom", tgt_side="top")
    # q2b: 是(右)->end_ok(l_b, 通道 x=460); 否(下)->a3
    p.add_edge(q2b, end_ok, label="是", src_side="right", tgt_side="l_b")
    p.add_edge(q2b, a3, label="否", src_side="bottom", tgt_side="top")
    # 步骤3: a3->q3; q3 是(右)->a_cust; q3 否(下)->a4
    p.add_edge(a3, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, a_cust, label="是", src_side="right", tgt_side="left")
    p.add_edge(q3, a4, label="否", src_side="bottom", tgt_side="top")
    # a_cust(右)->end_ok(l_c, 通道 x=790 在结束节点左外); a4->q4
    p.add_edge(a_cust, end_ok, src_side="right", tgt_side="l_c")
    p.add_edge(a4, q4, src_side="bottom", tgt_side="top")
    # q4: 是(右)->end_ok(l_d, 通道 x=480); 否(下)->ret
    p.add_edge(q4, end_ok, label="是", src_side="right", tgt_side="l_d", points=[(790, 887.5), (790, 608)])
    p.add_edge(q4, ret, label="否", src_side="bottom", tgt_side="top")
    return p


def build_roof_line():
    p = Page("roof_line")
    p.add_title("RS_OOF - 线路盘排查", x=250, y=15, w=640)
    p.add_note("线路接口盘产生 RS_OOF 的排查 (对应原文步骤1-3) | 源: 02-告警处理/RS_OOF.md p460\n"
               "查接收光功率(异常->公共光功率检查) -> 查OCH/OTU/ODUk层振荡告警(FEC_C_SD/FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD等)"
               " -> 尾纤环回对端线路盘定位本/对端",
               x=100, y=52, w=960, h=48)

    # 两列布局(同 rs_lof 线路盘): 判断列 QX=200, 动作列 AX=560
    QX = 200; AX = 560; Y0 = 85; DY = 105
    start = p.add_node("进入子流程\n(告警在线路盘)", STYLE_START, x=QX-20, y=Y0, w=240, h=40)

    # 1. 光功率 -> 公共光功率检查 -> 处理后判断
    q1 = p.add_node("本端线路盘接收光功率\n在接收灵敏度范围内?", STYLE_DECISION, x=QX, y=Y0+55, w=200, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=AX, y=Y0+58, w=230, h=65, link="pub_opwr")
    q1b = p.add_node("光功率处理后\n告警消除?", STYLE_DECISION, x=QX, y=Y0+55+DY, w=200, h=75)

    # 2. OCH/OTU/ODUk 层振荡告警
    q2 = p.add_node("OCH/OTU/ODUk层\n有振荡告警?", STYLE_DECISION, x=QX, y=Y0+55+2*DY, w=210, h=75)
    a2 = p.add_node("子流程: FEC_C_SD 告警处理\n(同层: FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD 均已有流程)", STYLE_JUMP, x=AX, y=Y0+58+2*DY, w=230, h=65, link="feccsd_main")

    # 3. 尾纤环回对端线路盘 -> 消失? (消失=对端故障; 未消失=本端故障)
    a3 = p.add_node("尾纤环回对端\n线路盘信号", STYLE_ACTION, x=200, y=450, w=210, h=65)
    q3 = p.add_node("环回后\n告警消失?", STYLE_DECISION, x=205, y=540, w=200, h=75)
    a_local = p.add_node("排除对端线路盘故障\n更换光模块/本端线路盘", STYLE_ACTION, x=QX, y=650, w=210, h=70)
    a_peer = p.add_node("排除本端故障及连接\n更换光模块/对端线路盘", STYLE_ACTION, x=540, y=545, w=210, h=70)

    # 结束
    q_end = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=195, y=775.5, w=220, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=550, y=783, w=210, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=165, y=900, w=280, h=55, link="roof_main")

    # 边 (几何照搬 rs_lof 线路盘)
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 1. 光功率: j_opwr->q1b 走 bottom 入, q1->q1b 走 left 入(方向互斥)
    p.add_edge(q1, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q1b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q1, q1b, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q1b, end_ok, label="是,已消除", src_side="right", tgt_side="right", points=[(820, 283), (820, 813)])
    p.add_edge(q1b, q2, label="否", src_side="bottom", tgt_side="top")
    # 2. 层告警
    p.add_edge(q2, a2, label="是", src_side="right", tgt_side="left")
    p.add_edge(a2, q2, src_side="top", tgt_side="right", points=[(AX+115, Y0+55+2*DY-3), (QX+210, Y0+55+2*DY-3)])
    p.add_edge(q2, a3, label="否", src_side="bottom", tgt_side="top")
    # 3. 环回定位: 消失(是)->对端故障 a_peer; 未消失(否)->本端故障 a_local
    p.add_edge(a3, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, a_peer, label="是", src_side="right", tgt_side="left")
    p.add_edge(q3, a_local, label="否", src_side="bottom", tgt_side="top")
    # a_local 从 q_end 顶部入; a_peer 右侧出, 下绕到 q_end 下方再上行入 q_end 底部
    p.add_edge(a_local, q_end, src_side="bottom", tgt_side="top")
    p.add_edge(a_peer, q_end, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;", points=[(645, 750), (360, 750)])
    # 结束: q_end 是->end_ok 经 end_ok 上方下落入顶(与 q1b 的 left 入互斥)
    p.add_edge(q_end, end_ok, label="是,已消除", src_side="right", tgt_side="left")
    p.add_edge(q_end, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("roof_main", "RS_OOF-主流程", build_roof_main),
    ("roof_client", "RS_OOF-支路口排查", build_roof_client),
    ("roof_line", "RS_OOF-线路盘排查", build_roof_line),
]
INDEX_ENTRIES = [
    ('RS_OOF 告警\n(3 子页面)', "roof_main", "left"),
]
