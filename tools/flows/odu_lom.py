# -*- coding: utf-8 -*-
"""
flows/odu_lom.py — ODU_LOM 告警(ODU 复帧丢失)处理流程。源: 02-告警处理/ODU_LOM.md (章节 6.166, p331)。

ODU_LOM 与 ODU_LOF 同层同质(均在背板口/面板口产生, 处理步骤结构一致):
背板侧原因: 交叉盘不在位/故障 -> 客户侧业务类型与网管配置不一致 -> 本端支路盘或线路盘故障;
面板侧原因: 线路故障(参考线路故障排查) -> 本端或对端线路盘故障(面板侧硬件环回定位);
仍存在 -> 联系售后。

三页面(与 ODU_LOF 同构, key 前缀 olom):
  - olom_main   定位 -> 位置分流(背板侧/面板侧); 两路汇聚判消除, 仍存在则联系售后
  - olom_back   背板侧排查(交叉盘/业务类型/换盘, 对应原文步骤2-4), 每项判消除
  - olom_panel  面板侧排查(线路故障引用 pub_linefault/pub_lpwr 公共页; 环回定位本端/对端换盘, 步骤5-6)
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_olom_main():
    p = Page("olom_main")
    p.add_title("ODU_LOM 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | ODU 复帧丢失, 对应 ODU 通道业务中断 | 源: 02-告警处理/ODU_LOM.md p331\n"
               "按告警位置分流排查, 子流程处理后判断告警是否消除", x=180, y=52, w=800, h=36)

    CX = 460
    start = p.add_node("收到 ODU_LOM 告警\n(ODU 复帧丢失, 业务中断)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    q_loc = p.add_node("告警位置?\n(背板侧还是面板侧)", STYLE_DECISION, x=CX-120, y=260, w=240, h=90)

    j_back = p.add_node("子流程: 背板侧排查\n(交叉盘/业务类型/换盘)", STYLE_JUMP, x=CX+150, y=330, w=290, h=55, link="olom_back")
    j_panel = p.add_node("子流程: 面板侧排查\n(线路故障/环回定位)", STYLE_JUMP, x=CX-440, y=330, w=290, h=55, link="olom_panel")

    q_done = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=470, w=200, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+210, y=585, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-390, y=585, w=190, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_loc, src_side="bottom", tgt_side="top")
    p.add_edge(q_loc, j_back, label="背板侧", src_side="right", tgt_side="top")
    p.add_edge(q_loc, j_panel, label="面板侧", src_side="left", tgt_side="top")
    p.add_edge(j_back, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(j_panel, q_done, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;")
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top", points=[(CX+295, 515)])
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="top", points=[(CX-295, 515)])
    return p


def build_olom_back():
    p = Page("olom_back")
    p.add_title("ODU_LOM - 背板侧排查", x=250, y=15, w=640)
    p.add_note("线路盘背板侧或支路盘背板侧产生 ODU_LOM 的排查 (对应原文步骤2-4)\n"
               "每项处理后判断告警是否消除, 已消除即结束", x=150, y=52, w=840, h=36)

    QX = 200; AX = 560; Y0 = 85; DY = 105
    start = p.add_node("进入子流程\n(告警在背板侧)", STYLE_START, x=QX-20, y=Y0, w=240, h=40)

    # 原因1: 交叉盘
    q1 = p.add_node("交叉盘是否\n插入到位?", STYLE_DECISION, x=QX, y=Y0+55, w=200, h=75)
    a1 = p.add_node("检查交叉盘\n插好/更换交叉盘", STYLE_ACTION, x=AX, y=145, w=210, h=65)

    # 原因2: 业务类型
    q2 = p.add_node("客户侧业务类型与\n网管配置一致?", STYLE_DECISION, x=QX, y=Y0+55+DY, w=200, h=75)
    a2 = p.add_node("设置为一致", STYLE_ACTION, x=AX, y=250, w=210, h=65)

    # 原因3: 换盘
    a3 = p.add_node("依次更换\n支路盘、线路盘", STYLE_ACTION, x=AX, y=Y0+58+2*DY, w=210, h=65)
    q3 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=QX, y=440, w=200, h=75)

    # 结束
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=AX, y=Y0+58+2*DY+95, w=210, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=QX-40, y=545, w=280, h=55, link="olom_main")

    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, a1, label="否", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, src_side="top", tgt_side="right", points=[(AX+105, Y0+55-3), (QX+200, Y0+55-3)])
    p.add_edge(q1, q2, label="是", src_side="bottom", tgt_side="top")

    p.add_edge(q2, a2, label="否", src_side="right", tgt_side="left")
    p.add_edge(a2, q2, src_side="top", tgt_side="right", points=[(AX+105, Y0+55+DY-3), (QX+200, Y0+55+DY-3)])
    p.add_edge(q2, a3, label="是", src_side="bottom", tgt_side="top",
               points=[(QX+100, Y0+55+DY+75), (QX+100, Y0+58+2*DY-20), (AX+105, Y0+58+2*DY-20), (AX+105, Y0+58+2*DY)])

    p.add_edge(a3, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, end_ok, label="是,已消除", src_side="right", tgt_side="left")
    p.add_edge(q3, ret, label="否", src_side="bottom", tgt_side="top")
    return p


def build_olom_panel():
    p = Page("olom_panel")
    p.add_title("ODU_LOM - 面板侧排查", x=250, y=15, w=640)
    p.add_note("线路盘面板侧产生 ODU_LOM 的排查 (对应原文步骤5-6)\n"
               "每项处理后判断告警是否消除, 已消除即结束\n"
               "判据配对按同手册 OTU_LOF/OTU_LOM 口径勘误修正 (B08 p309 原印两条判据互换, 2026-08-30)", x=150, y=52, w=840, h=52)

    QX = 200; AX = 560; Y0 = 85; DY = 120
    start = p.add_node("进入子流程\n(告警在面板侧)", STYLE_START, x=QX-20, y=Y0, w=240, h=40)

    # 原因1: 线路故障 -> 跳公共线路排查 (两个跳转节点上下排列, q1 出边分 right/b_left/b_right)
    q1 = p.add_node("线路故障?\n(参考线路故障排查)", STYLE_DECISION, x=QX, y=Y0+55, w=210, h=80)
    j_fiber = p.add_node("公共子流程: 线路故障排查", STYLE_JUMP, x=AX, y=Y0+58, w=230, h=50, link="pub_linefault")
    j_lpwr = p.add_node("公共子流程: 光功率异常排查", STYLE_JUMP, x=AX, y=Y0+140, w=230, h=50, link="pub_lpwr")

    # 原因2: 环回定位
    # 勘误 2026-08-30: B08 p309 原印「消失→本端盘/未消失→对端盘」与同手册 OTU_LOF(p348)/
    # OTU_LOM(p361)「环回后未消失→被环回盘故障」相反且违背自环物理逻辑, 按标准口径换向
    a_loop = p.add_node("对本端线路盘面板侧\n光口进行硬件环回", STYLE_ACTION, x=QX, y=Y0+55+2*DY, w=210, h=70)
    q2 = p.add_node("本端告警消失?", STYLE_DECISION, x=AX, y=460, w=210, h=75)
    a_peer = p.add_node("故障在对端\n更换对端线路盘", STYLE_ACTION, x=195, y=Y0+55+3*DY, w=210, h=65)
    a_local = p.add_node("故障在本端\n更换本端线路盘", STYLE_ACTION, x=AX, y=580, w=210, h=65)

    # 结束
    q3 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=QX-10, y=Y0+55+4*DY+10, w=220, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=AX, y=744, w=210, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=QX-40, y=Y0+55+4*DY+105, w=280, h=55, link="olom_main")

    # 边
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # q1 三出口: right(光纤) / b_left(光功率, 下行入j_lpwr左侧) / b_right(否->环回)
    p.add_edge(q1, j_fiber, label="是-光纤中断", src_side="right", tgt_side="left")
    p.add_edge(q1, j_lpwr, label="是-光功率异常", anchors="exitX=0.25;exitY=1;entryX=0;entryY=0.5;", points=[(252, 250)])
    p.add_edge(j_lpwr, a_loop, label="排查后", anchors="exitX=0.5;exitY=1;entryX=1;entryY=0.5;", points=[(675, 415)])
    p.add_edge(q1, a_loop, label="否", src_side="left", tgt_side="top")

    p.add_edge(a_loop, q2, src_side="right", tgt_side="top")
    p.add_edge(q2, a_peer, label="是", src_side="left", tgt_side="right")
    p.add_edge(q2, a_local, label="否", src_side="bottom", tgt_side="top")
    # a_peer 正上方即 q3 -> 直接下行入顶; a_local 与 end_ok 同列(上下相邻), 须经两者间隙 y=600 绕到 q3 左侧入
    p.add_edge(a_peer, q3, src_side="bottom", tgt_side="top")
    p.add_edge(a_local, q3, src_side="left", anchors="exitX=0;exitY=0.5;entryX=0.25;entryY=0;")

    p.add_edge(q3, end_ok, label="是,已消除", src_side="right", tgt_side="left")
    p.add_edge(q3, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("olom_main", "ODU_LOM-主流程", build_olom_main),
    ("olom_back", "ODU_LOM-背板侧排查", build_olom_back),
    ("olom_panel", "ODU_LOM-面板侧排查", build_olom_panel),
]
INDEX_ENTRIES = [
    ('ODU_LOM 告警\n(3 子页面)', "olom_main", "left"),
]
