# -*- coding: utf-8 -*-
"""
flows/link_los.py — LINK_LOS 告警(连接信号丢失)处理流程。源: 02-告警处理/LINK_LOS.md。
ll_xlos 交叉盘背板互连排查: 源自旧手工图页18(B08 原文无交叉盘背板场景, 已核对), 标 [运维补充: 旧手工图]。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                 STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)

def build_ll_main():
    p = Page("ll_main")
    p.return_node = (-270, 915)
    p.add_title("LINK_LOS 告警处理 - 主流程", x=-810, y=30, w=660)
    p.add_note("紧急告警 | 连接信号丢失, 以太网业务中断 | 源: 02-告警处理/LINK_LOS.md p255 + 旧手工图页18(交叉盘背板场景)\n"
               "第一分叉: 告警在交叉盘背板 LINK->背板互连排查; 否->测收光功率分流: 正常->硬件排查; 过低过高->光功率检查; 收不到光->查对端设备", x=-940, y=67, w=900, h=48)

    CX = 460
    start = p.add_node("收到 LINK_LOS 告警\n(连接信号丢失, 业务中断)", STYLE_START, x=-730, y=100, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=-740, y=170, w=280, h=55)

    # 第一分叉 [运维补充: 旧手工图页18]: 告警位置是否交叉盘背板 LINK(背板互连故障场景)
    q_xpos = p.add_node("告警位置在\n交叉盘背板 LINK?", STYLE_DECISION, x=-710, y=250, w=220, h=95)
    j_xlos = p.add_node("是 子流程: 交叉盘背板互连排查\n(替换法/交叉盘状态/BER/主备切换)", STYLE_JUMP,
                        x=-380, y=262, w=300, h=55, link="ll_xlos")

    act = p.add_node("用光功率计测量\n告警光口收光功率", STYLE_ACTION, x=-730, y=395, w=260, h=55)

    # 测光功率 3 分支
    q_pwr = p.add_node("收光功率?", STYLE_DECISION, x=-710, y=465, w=220, h=100)
    j_opwr = p.add_node("过低或过高\n公共: 光功率检查", STYLE_JUMP, x=-1110, y=487.5, w=280, h=55, link="pub_opwr")
    q_peer = p.add_node("收不到光:\n对端设备端口发光?", STYLE_DECISION, x=-400, y=545, w=250, h=95)
    a_peer = p.add_node("对接设备硬件故障\n局方维护人员协同处理", STYLE_END_BAD, x=-400, y=670, w=250, h=65)
    j_hw = p.add_node("正常\n子流程: 硬件排查", STYLE_JUMP, x=-740, y=620, w=280, h=55, link="ll_hw")

    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=-700, y=715, w=200, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=-390, y=830, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=-695, y=830, w=190, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_xpos, src_side="bottom", tgt_side="top")
    # q_xpos: 是(右出)->交叉盘背板互连排查子页; 否(下出)->测光功率主链
    p.add_edge(q_xpos, j_xlos, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_xpos, act, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(act, q_pwr, src_side="bottom", tgt_side="top")
    # q_pwr 3 分支: 过低过高(left)->j_opwr ; 正常(bottom)->j_hw ; 收不到光(right)->q_peer
    p.add_edge(q_pwr, j_opwr, label="过低或过高", src_side="left", tgt_side="right")
    p.add_edge(q_pwr, j_hw, label="正常", src_side="bottom", tgt_side="top")
    p.add_edge(q_pwr, q_peer, label="收不到光", src_side="right", tgt_side="left")
    # q_peer: 否(不发光)->a_peer终端 ; 是(发光)->j_hw(本端问题, 走硬件排查)
    p.add_edge(q_peer, a_peer, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_peer, j_hw, label="是", src_side="left", tgt_side="right")
    # 子流程 -> 结果判断
    p.add_edge(j_opwr, q_done, src_side="bottom", tgt_side="left")
    p.add_edge(j_hw, q_done, src_side="bottom", tgt_side="top")
    # 结果 -> 结束: 是->end_ok(右, 上方下落入顶) ; 否->end_b(底, 正下方直下, 避让 j_opwr->q_done 的左侧通道)
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top", points=[(-305, 760)])
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 交叉盘背板互连排查 [运维补充: 旧手工图页18]
# 场景: 交叉盘(主控/交叉矩阵)上报 LINK_LOS —— 背板互连故障, 不同于以太网光口的 LINK_LOS。
# 排查: 确认 LINK 号槽位 -> 替换法区分单盘/槽位 -> 查交叉盘 LINK 状态 -> BER 大误码判断
#       -> 主备交叉盘软切换 -> 更换交叉盘 -> 售后(旧图为"联系研发", 统一为售后)。
# ============================================================
def build_ll_xlos():
    p = Page("ll_xlos")
    p.add_title("交叉盘 LINK_LOS - 背板互连排查", x=250, y=15, w=660)
    p.add_note("[运维补充: 旧手工图页18] 交叉盘上报 LINK_LOS = 背板互连故障场景(B08 原文无, 已核对) | 替换法区分单盘/槽位 -> 查交叉盘 LINK 状态\n"
               "-> 登录底层单盘命令查 BER -> 大误码(BER>1E-6)主备交叉盘软切换 -> 更换交叉盘 -> 售后(旧图'联系研发', 统一为售后)",
               x=90, y=52, w=980, h=48)

    QX = 150   # 主列
    AX = 500   # 动作列
    start  = p.add_node("进入本子流程\n(交叉盘上报 LINK_LOS)", STYLE_START, x=QX+10, y=115, w=240, h=45)
    a_slot = p.add_node("确认 LINK 号对应的槽位\n(交叉盘-业务单盘背板互连)", STYLE_ACTION, x=QX, y=170, w=260, h=55)

    # 替换法: 区分业务单盘故障 / 交叉盘侧故障
    a_swap = p.add_node("替换法: 将该槽位业务单盘\n插拔至其它正常槽位", STYLE_ACTION, x=QX, y=245, w=260, h=55)
    q_swap = p.add_node("LINK 是否恢复?", STYLE_DECISION, x=QX+20, y=320, w=220, h=80)
    a_board = p.add_node("业务单盘故障\n按单盘故障处理\n(更换该业务单盘)", STYLE_ACTION, x=AX, y=325, w=250, h=70)

    # 交叉盘 LINK 状态
    a_xstat = p.add_node("检查交叉盘状态\nLINK 状态信息", STYLE_ACTION, x=QX, y=430, w=260, h=55)
    q_xstat = p.add_node("LINK 状态\n是否正常?", STYLE_DECISION, x=QX+20, y=505, w=220, h=80)

    # BER 大误码判断(先登录底层单盘命令查 BER)
    a_ber = p.add_node("登录底层单盘命令\n检查 BER", STYLE_ACTION, x=QX, y=615, w=260, h=55)
    q_ber = p.add_node("BER 大于 1E-6?\n(大误码)", STYLE_DECISION, x=QX+20, y=690, w=220, h=80)
    a_sw  = p.add_node("主备交叉盘软切换", STYLE_ACTION, x=AX, y=695, w=250, h=55)
    q_sw  = p.add_node("切换后\nLINK 恢复?", STYLE_DECISION, x=AX, y=780, w=220, h=70)

    a_chg = p.add_node("主用交叉盘故障\n更换交叉盘", STYLE_ACTION, x=QX, y=800, w=260, h=55)
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=QX+20, y=875, w=220, h=80)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=830, y=500, w=190, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=QX+15, y=1000, w=230, h=60)

    # ---- 边 ----
    p.add_edge(start, a_slot, src_side="bottom", tgt_side="top")
    p.add_edge(a_slot, a_swap, src_side="bottom", tgt_side="top")
    p.add_edge(a_swap, q_swap, src_side="bottom", tgt_side="top")
    # q_swap: 是(右出)->业务单盘故障(换盘回检汇入 q_done); 否(下出)->查交叉盘状态
    p.add_edge(q_swap, a_board, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_swap, a_xstat, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q_done, anchors="exitX=0.5;exitY=1;entryX=0.7;entryY=0;",
               points=[(770, 395), (770, 850)])

    p.add_edge(a_xstat, q_xstat, src_side="bottom", tgt_side="top")
    # q_xstat: 正常(右出绕上)->end_ok(状态正常但告警在, 排查穷尽转结束判断? 旧图直接研发)
    #          语义: 状态正常+告警存在 -> 仍走 BER 判断不合适; 旧图"正常->联系研发"。
    #          新图: 正常 -> end_b(售后) 直达; 异常(下出) -> BER 检查
    p.add_edge(q_xstat, end_b, label="正常", src_side="left", tgt_side="left",
               points=[(60, 545), (60, 1030)])
    p.add_edge(q_xstat, a_ber, label="异常", src_side="bottom", tgt_side="top")

    p.add_edge(a_ber, q_ber, src_side="bottom", tgt_side="top")
    # q_ber: 是大误码(右出)->主备软切换->判恢复; 否(下出)->直接更换交叉盘
    p.add_edge(q_ber, a_sw, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_ber, a_chg, label="否", src_side="bottom", tgt_side="top")
    # a_sw 恢复判断: 是->end_ok(右上绕至左沿 l_b 错位入); 否->更换交叉盘(左下绕入 a_chg 顶部)
    p.add_edge(a_sw, q_sw, src_side="bottom", tgt_side="top")
    p.add_edge(q_sw, end_ok, label="是", src_side="right", tgt_side="l_b",
               points=[(795, 815), (795, 524)])
    p.add_edge(q_sw, a_chg, label="否", src_side="left", tgt_side="right", points=[(450, 815)])

    p.add_edge(a_chg, q_done, src_side="bottom", tgt_side="top")
    # q_done: 是(右出绕上)->end_ok 左沿错位 l_a; 否(下出)->售后
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="l_a",
               points=[(780, 915), (780, 512)])
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_ll_hw():
    p = Page("ll_hw")
    p.add_title("LINK_LOS - 硬件排查", x=250, y=15, w=640)
    p.add_note("正常光功率或对端发光正常 -> 故障在光纤跳线/连接器或本端光模块/机盘 (对应原文步骤3-5)\n逐项排查, 每步处理后判断告警是否仍存在, 任一步消除即结束", x=100, y=52, w=960, h=36)

    QX = 200; AX = 520; Y0 = 85; DY = 90
    start = p.add_node("进入子流程\n(光功率正常或对端发光)", STYLE_START, x=QX-20, y=Y0, w=240, h=40)

    # 步骤3: 光纤/电缆连接 (否->重连更换->回检; 是->判断告警)
    q_fiber = p.add_node("光纤/电缆\n连接良好?", STYLE_DECISION, x=QX, y=Y0+55, w=200, h=75)
    a_fiber = p.add_node("重新连接或\n更换光纤/电缆", STYLE_ACTION, x=AX, y=Y0+58, w=210, h=65)

    q_alm = p.add_node("处理后\n告警仍存在?", STYLE_DECISION, x=QX, y=Y0+55+DY, w=200, h=70)
    a_mod = p.add_node("更换光模块", STYLE_ACTION, x=QX, y=Y0+55+2*DY, w=200, h=55)
    q1 = p.add_node("处理后\n告警仍存在?", STYLE_DECISION, x=QX, y=Y0+55+3*DY, w=200, h=70)
    a_board = p.add_node("更换告警机盘", STYLE_ACTION, x=QX, y=Y0+55+4*DY, w=200, h=55)
    q2 = p.add_node("处理后\n告警仍存在?", STYLE_DECISION, x=QX, y=Y0+55+5*DY, w=200, h=70)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=AX, y=415, w=210, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=QX-40, y=Y0+55+6*DY+10, w=280, h=55, link="ll_main")

    p.add_edge(start, q_fiber, src_side="bottom", tgt_side="top")
    # 光纤: 否->重连更换->回检; 是->判断告警
    p.add_edge(q_fiber, a_fiber, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_fiber, q_fiber, src_side="top", tgt_side="right", points=[(AX+105, Y0+55-3), (QX+200, Y0+55-3)])
    p.add_edge(q_fiber, q_alm, label="是", src_side="bottom", tgt_side="top")
    # 各"仍存在"判断: 否->end_ok(消除); 是->下一步(换模块/换机盘/返回)
    p.add_edge(q_alm, end_ok, label="否", src_side="right", tgt_side="top",
               points=[(AX+105, Y0+55+DY+35)])
    p.add_edge(q_alm, a_mod, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_mod, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, end_ok, label="否", src_side="right", tgt_side="left")
    p.add_edge(q1, a_board, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, end_ok, label="否", src_side="right", tgt_side="bottom",
               points=[(AX+105, Y0+55+5*DY+35)])
    p.add_edge(q2, ret, label="是", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("ll_main", "LINK_LOS-主流程", build_ll_main),
    ("ll_hw", "LINK_LOS-硬件排查", build_ll_hw),
    ("ll_xlos", "LINK_LOS-交叉盘背板互连排查", build_ll_xlos),
]
INDEX_ENTRIES = [
    ('LINK_LOS 告警\n(3 子页面)', "ll_main", "left"),
]
