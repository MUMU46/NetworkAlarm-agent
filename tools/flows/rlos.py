# -*- coding: utf-8 -*-
"""
flows/rlos.py — RLOS 告警(光信号丢失)处理流程。源: 02-告警处理/RLOS.md。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                 STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)

def build_rlos_main():
    p = Page("rlos_main")
    p.add_title("RLOS 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | 光信号丢失, 业务中断 | 源: 02-告警处理/RLOS.md p455\n门限/线路衰耗预检后, 测接收光功率分流到本端/对端排查, 子流程处理后判断消除", x=140, y=52, w=860, h=36)

    CX = 460
    start = p.add_node("收到 RLOS 告警\n(光信号丢失, 业务中断)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=160, w=280, h=55)

    # 预检1: 收无光门限 (过高->修改->回检)
    q1 = p.add_node("收无光门限\n设置过高?", STYLE_DECISION, x=CX-100, y=240, w=200, h=80)
    a1 = p.add_node("修改收无光门限设置\n(过高时调低)", STYLE_ACTION, x=CX+170, y=245, w=200, h=60)
    # 预检2: 线路衰耗 (过大->改善->回检)
    q2 = p.add_node("线路衰耗\n是否过大?", STYLE_DECISION, x=CX-100, y=355, w=200, h=80)
    a2 = p.add_node("改善线路\n光纤性能", STYLE_ACTION, x=CX+170, y=360, w=200, h=60)

    # 测接收光功率 + 分流
    act = p.add_node("在ODF架测试\n该光接口接收光功率", STYLE_ACTION, x=CX-130, y=470, w=260, h=55)
    q_split = p.add_node("接收光功率?", STYLE_DECISION, x=CX-120, y=555, w=240, h=90)

    j_local = p.add_node("子流程: 本端排查\n(光纤端面/虚接/光模块)", STYLE_JUMP, x=CX+150, y=665, w=290, h=55, link="rlos_local")
    j_peer  = p.add_node("子流程: 对端排查\n(对端发送功率/激光器)", STYLE_JUMP, x=CX-440, y=665, w=290, h=55, link="rlos_peer")

    q_done = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=750, w=200, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+210, y=865, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-390, y=865, w=190, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q1, src_side="bottom", tgt_side="top")
    # 预检1: 门限过高 -> 修改 -> 回检; 否 -> q2
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, src_side="top", tgt_side="right", points=[(CX+270, 220), (CX+100, 220)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    # 预检2: 线路衰耗过大 -> 改善 -> 回检; 否 -> 测接收功率
    p.add_edge(q2, a2, label="是", src_side="right", tgt_side="left")
    p.add_edge(a2, q2, src_side="top", tgt_side="right", points=[(CX+270, 335), (CX+100, 335)])
    p.add_edge(q2, act, label="否", src_side="bottom", tgt_side="top")
    # 测接收光功率 -> 分流 (正常->本端, 无或过低->对端)
    p.add_edge(act, q_split, src_side="bottom", tgt_side="top")
    p.add_edge(q_split, j_local, label="正常", src_side="right", tgt_side="top", points=[(CX+295, 600)])
    p.add_edge(q_split, j_peer, label="无或过低", src_side="left", tgt_side="top", points=[(CX-295, 600)])
    # 子流程 -> 结果判断 (两路从上方汇入 q_done 左右, 与 ODU/RS 主流程一致)
    p.add_edge(j_local, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(j_peer, q_done, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;")
    # 结果 -> 结束 (经结束节点上方下落入顶)
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top", points=[(CX+295, 795)])
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="top", points=[(CX-295, 795)])
    return p


def build_rlos_local():
    p = Page("rlos_local")
    p.add_title("RLOS - 本端排查 (接收光功率正常)", x=180, y=15, w=800)
    p.add_note("接收光功率正常 -> 故障在本端ODF至设备侧光纤跳线或本端光模块/机盘 (对应原文步骤4a/b/c)\n逐项排查, 是则处理后回检, 全部否后判断告警是否消除", x=120, y=52, w=940, h=36)

    QX = 200; AX = 560; Y0 = 85; DY = 95
    start = p.add_node("进入子流程\n(接收光功率正常)", STYLE_START, x=QX-20, y=Y0, w=240, h=40)

    q1 = p.add_node("光纤端面\n是否污损?", STYLE_DECISION, x=QX, y=Y0+55, w=200, h=75)
    a1 = p.add_node("清洁光纤", STYLE_ACTION, x=AX, y=Y0+58, w=210, h=65)

    q2 = p.add_node("光纤与光接口\n虚接或断纤?", STYLE_DECISION, x=QX, y=Y0+55+DY, w=200, h=75)
    a2 = p.add_node("重新连接光纤\n或更换光纤", STYLE_ACTION, x=AX, y=Y0+58+DY, w=210, h=65)

    q3 = p.add_node("光模块或机盘\n是否故障?", STYLE_DECISION, x=QX, y=Y0+55+2*DY, w=200, h=75)
    a3 = p.add_node("更换光模块\n或机盘", STYLE_ACTION, x=AX, y=Y0+58+2*DY, w=210, h=65)

    qy_end = Y0 + 55 + 3*DY + 10
    q_end = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=200, y=qy_end, w=200, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=AX, y=qy_end+5, w=210, h=65)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=QX-40, y=qy_end+110, w=280, h=55, link="rlos_main")

    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, src_side="top", tgt_side="right", points=[(AX+105, Y0+55-3), (QX+200, Y0+55-3)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q2, a2, label="是", src_side="right", tgt_side="left")
    p.add_edge(a2, q2, src_side="top", tgt_side="right", points=[(AX+105, Y0+55+DY-3), (QX+200, Y0+55+DY-3)])
    p.add_edge(q2, q3, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q3, a3, label="是", src_side="right", tgt_side="left")
    p.add_edge(a3, q3, src_side="top", tgt_side="right", points=[(AX+105, Y0+55+2*DY-3), (QX+200, Y0+55+2*DY-3)])
    p.add_edge(q3, q_end, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_end, end_ok, label="是,已消除", src_side="right", tgt_side="left")
    p.add_edge(q_end, ret, label="否", src_side="bottom", tgt_side="top")
    return p


def build_rlos_peer():
    p = Page("rlos_peer")
    p.add_title("RLOS - 对端排查 (接收光功率无或过低)", x=180, y=15, w=800)
    p.add_note("接收光功率无或过低 -> 测对端发送光功率分流 (对应原文步骤5-7)\n对端发送正常=线路光纤问题(联系线路工程); 无或过低=检查对端激光器关断/发送失效", x=100, y=52, w=960, h=36)

    QX = 200; AX = 560; Y0 = 85; DY = 105
    start = p.add_node("进入子流程\n(接收光功率无或过低)", STYLE_START, x=QX-30, y=Y0, w=260, h=40)
    act5 = p.add_node("在对端ODF架测试\n对应发送光功率", STYLE_ACTION, x=QX-30, y=Y0+50, w=260, h=55)
    q5 = p.add_node("对端发送光功率?", STYLE_DECISION, x=QX-10, y=Y0+125, w=220, h=80)
    # 正常 -> 线路光纤中断 (终端: 联系线路工程人员)
    a_line = p.add_node("线路光纤中断/严重劣化\n联系线路工程人员处理", STYLE_END_BAD, x=AX, y=Y0+130, w=230, h=70)

    q6 = p.add_node("对端激光器\n关断告警?", STYLE_DECISION, x=QX, y=Y0+125+DY, w=200, h=75)
    a6 = p.add_node("开启对应激光器", STYLE_ACTION, x=AX, y=Y0+128+DY, w=210, h=65)

    q7 = p.add_node("对端激光器\n发送失效告警?", STYLE_DECISION, x=QX, y=Y0+125+2*DY, w=200, h=75)
    a7 = p.add_node("更换对端\n光模块或机盘", STYLE_ACTION, x=AX, y=Y0+128+2*DY, w=210, h=65)

    qy_end = Y0 + 125 + 3*DY + 10
    q_end = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=QX-10, y=qy_end, w=220, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=AX, y=qy_end+5, w=210, h=65)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=QX-40, y=qy_end+110, w=280, h=55, link="rlos_main")

    p.add_edge(start, act5, src_side="bottom", tgt_side="top")
    p.add_edge(act5, q5, src_side="bottom", tgt_side="top")
    # q5 正常 -> 线路光纤问题 (终端); 无或过低 -> q6
    p.add_edge(q5, a_line, label="正常", src_side="right", tgt_side="left")
    p.add_edge(q5, q6, label="无或过低", src_side="bottom", tgt_side="top")
    # q6: 激光器关断 -> 开启 -> 回检; 否 -> q7
    p.add_edge(q6, a6, label="是", src_side="right", tgt_side="left")
    p.add_edge(a6, q6, src_side="top", tgt_side="right", points=[(AX+105, Y0+125+DY-3), (QX+200, Y0+125+DY-3)])
    p.add_edge(q6, q7, label="否", src_side="bottom", tgt_side="top")
    # q7: 发送失效 -> 更换 -> 回检; 否 -> q_end
    p.add_edge(q7, a7, label="是", src_side="right", tgt_side="left")
    p.add_edge(a7, q7, src_side="top", tgt_side="right", points=[(AX+105, Y0+125+2*DY-3), (QX+200, Y0+125+2*DY-3)])
    p.add_edge(q7, q_end, label="否", src_side="bottom", tgt_side="top")
    # 结束
    p.add_edge(q_end, end_ok, label="是,已消除", src_side="right", tgt_side="left")
    p.add_edge(q_end, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("rlos_main", "RLOS-主流程", build_rlos_main),
    ("rlos_local", "RLOS-本端排查", build_rlos_local),
    ("rlos_peer", "RLOS-对端排查", build_rlos_peer),
]
INDEX_ENTRIES = [
    ('RLOS 告警\n(3 子页面)', "rlos_main", "left"),
]
