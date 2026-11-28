# -*- coding: utf-8 -*-
"""
flows/comm.py — 单盘脱管/通信异常排查(症状驱动)处理流程。

第 5 个症状驱动诊断入口。场景: 网管上单盘脱管 / 网元脱管 / 通信中断类告警
(COMFAIL/CARD_ABSENT/COMMUN_FAIL/XC_ABSENT/CC_FAIL/BMU_ABNORMAL/PRIMARY_DOWN/
TEL_FAIL/OSC_LOF·AIS·OOF/FERF)。管理面告警, 不直接中断业务; OSC 监控信道中断在
链形组网下导致设备脱管(核心根因之一)。

与业务中断总入口的差异: 无「先抢通后修复」环节(管理面无业务可抢通), 改为
「确认范围→管理面降噪→分层分发→恢复验证」。

3 个页面:
  comm_main    总入口: 现象→确认范围(单盘/网元级/整网元)→降噪→分发→恢复验证→售后
  comm_denoise 管理面告警收集与降噪(私有子流程): 单盘通信/网元级/OSC根因 三路分流
  comm_locate  分层定位与分发(私有子流程): 硬编码分发(单盘4/网元级4/OSC根因2/线路兜底)
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP)


# ============================================================
# 页1: 单盘脱管/通信异常排查 - 总入口
# ============================================================
def build_comm_main():
    p = Page("comm_main")
    p.add_title("单盘脱管/通信异常排查 - 总入口", x=250, y=15, w=660)
    p.add_note("基于脱管/通信异常现象的排查方法 | 源: 各通信类告警笔记(6.27/6.24/6.178 等)\n"
               "现象: 网管单盘脱管 / 网元脱管 / 通信中断类告警 | 心法: 管理面告警不直接中断业务; OSC 监控信道中断在链形组网下导致设备脱管(核心根因)",
               x=110, y=52, w=900, h=48)

    CX = 420
    start = p.add_node("脱管/通信异常现象\n(网管单盘脱管 / 网元脱管 / 通信中断类告警\nCOMFAIL·CARD_ABSENT·CC_FAIL·OSC_LOF·FERF…)",
                       STYLE_START, x=CX-150, y=88, w=300, h=60)
    a_scope = p.add_node("确认脱管范围\n(单盘 / 多盘·控制平面 / 整个网元)\n确认组网方式(链形/环形)",
                         STYLE_ACTION, x=CX-130, y=163, w=260, h=60)

    # 子流程1: 管理面告警收集与降噪(私有, 返回本页)
    j_denoise = p.add_node("子流程: 管理面告警收集与降噪\n(单盘通信/网元级/OSC根因 分流)",
                           STYLE_JUMP, x=CX-140, y=248, w=280, h=50, link="comm_denoise")
    q_found = p.add_node("降噪后\n定位到根因类别?", STYLE_DECISION, x=CX-100, y=320, w=200, h=80)
    # 否分支: 无通信告警 -> 网管侧检查(左侧) -> 网管链路排查子流程(2026-08 合并同事页面)
    a_ext = p.add_node("无通信类告警\n检查网管到设备通信链路\n(网管服务器/网络/EMS)", STYLE_ACTION, x=60, y=325, w=230, h=75)
    j_link = p.add_node("子流程: 网管服务与设备通信链路排查\n(ping/防火墙/路由/GNE/CPE上管)",
                        STYLE_JUMP, x=40, y=425, w=270, h=55, link="comm_link")

    # 子流程2: 分层定位与分发(私有, 返回本页)
    j_locate = p.add_node("子流程: 分层定位与分发\n(单盘→4告警页 / 网元级→4告警页 / OSC根因)", STYLE_JUMP, x=CX-140, y=430, w=280, h=50, link="comm_locate")
    q_recv = p.add_node("处理后\n脱管/通信是否恢复?", STYLE_DECISION, x=CX-100, y=510, w=200, h=80)

    # 结束节点
    end_ok = p.add_node("通信恢复\n处理结束", STYLE_END_OK, x=650, y=520, w=190, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=630, w=210, h=60)

    # ---- 边 ----
    p.add_edge(start, a_scope, src_side="bottom", tgt_side="top")
    p.add_edge(a_scope, j_denoise, src_side="bottom", tgt_side="top")
    p.add_edge(j_denoise, q_found, src_side="bottom", tgt_side="top")
    # 定位根因类别: 是->定位分发 ; 否->网管侧检查(左)
    p.add_edge(q_found, j_locate, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_found, a_ext, label="否", src_side="left", tgt_side="right")
    # 网管侧检查 -> 网管链路排查子流程 -> 恢复判断(左通道 x=175 下行, 入判断左侧)
    p.add_edge(a_ext, j_link, src_side="bottom", tgt_side="top")
    p.add_edge(j_link, q_recv, src_side="bottom", tgt_side="left",
               points=[(175, 550)])
    p.add_edge(j_locate, q_recv, src_side="bottom", tgt_side="top")
    # 恢复判断: 是->END_OK(右) ; 否->售后
    p.add_edge(q_recv, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_recv, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页2: 管理面告警收集与降噪 - 定位根因类别(私有子流程)
# ============================================================
def build_comm_denoise():
    p = Page("comm_denoise")
    p.add_title("管理面告警收集与降噪 - 定位根因类别", x=230, y=15, w=700)
    p.add_note("子流程: 按告警类别分流通信类告警, 找出根因类别 | 源: 各通信类告警笔记\n"
               "三路分流: 单盘通信告警(COMFAIL/CARD_ABSENT/COMMUN_FAIL/XC_ABSENT) vs 网元级管控失效(CC_FAIL/BMU/PRIMARY_DOWN/TEL_FAIL)\n"
               "vs OSC 监控信道根因(OSC_LOF/AIS/OOF/FERF→链形组网脱管, 优先处理); 设备脱管现象伴随业务告警时转业务中断排查",
               x=90, y=50, w=980, h=68)

    QX = 190   # 决策列
    AX = 520   # 处理列
    start = p.add_node("进入本子流程\n(网管通信类告警列表)", STYLE_START, x=QX-10, y=122, w=240, h=42)
    a_sort = p.add_node("按网元/机盘/槽位归类通信类告警\n标记级别与类别", STYLE_ACTION, x=150, y=170, w=300, h=50)

    q0 = p.add_node("网管\n是否有通信类告警?", STYLE_DECISION, x=QX, y=240, w=220, h=75)
    a_noref = p.add_node("无告警→检查网管到设备通信链路\n(网管服务器/网络/EMS)", STYLE_ACTION, x=AX, y=243, w=260, h=70)
    ret_no = p.add_node("返回总入口\n(未定位, 走网管侧检查)", STYLE_JUMP,
                        x=520, y=345, w=260, h=55, link="comm_main")

    q1 = p.add_node("OSC 监控信道告警?\n(OSC_LOF/AIS/OOF/FERF\n→链形组网设备脱管)", STYLE_DECISION, x=QX-40, y=355, w=300, h=90)
    q2 = p.add_node("单盘通信告警为主?\n(COMFAIL/CARD_ABSENT/\nCOMMUN_FAIL/XC_ABSENT)", STYLE_DECISION, x=QX-40, y=485, w=300, h=90)

    a_rec = p.add_node("记录根因类别:\n告警名 + 机盘/槽位 + 组网方式(链形/环形)", STYLE_ACTION, x=100, y=630, w=400, h=65)
    ret_yes = p.add_node("返回总入口\n(已定位根因类别)", STYLE_JUMP,
                         x=160, y=740, w=280, h=55, link="comm_main")

    # ---- 边 ----
    p.add_edge(start, a_sort, src_side="bottom", tgt_side="top")
    p.add_edge(a_sort, q0, src_side="bottom", tgt_side="top")
    p.add_edge(q0, a_noref, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_noref, ret_no, src_side="bottom", tgt_side="top")
    p.add_edge(q0, q1, label="是", src_side="bottom", tgt_side="top")

    # q1: 是(OSC根因, 优先)->记录(左通道 x=60) ; 否->q2
    p.add_edge(q1, a_rec, label="是\nOSC根因优先", src_side="left", tgt_side="left", points=[(60, 400), (60, 663)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")

    # q2: 是(单盘通信)->记录(右入) ; 否(网元级管控失效)->记录(顶入)
    p.add_edge(q2, a_rec, label="是\n单盘通信", src_side="right", tgt_side="right",
               points=[(560, 530), (560, 642)])
    p.add_edge(q2, a_rec, label="否\n网元级管控失效", src_side="bottom", tgt_side="top")

    p.add_edge(a_rec, ret_yes, src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页3: 分层定位与分发(私有子流程) — 硬编码三类分发
# ============================================================
def build_comm_locate():
    p = Page("comm_locate")
    p.add_title("分层定位与分发", x=245, y=19, w=660)
    p.add_note("子流程: 按根因类别定位(是→进入该类告警处理流程), 否→下一类。\n"
               "单盘脱管(COMFAIL/CARD_ABSENT/COMMUN_FAIL/XC_ABSENT) → 网元级管控失效(CC_FAIL/BMU/PRIMARY_DOWN/TEL_FAIL)\n"
               "→ OSC 监控信道根因(OSC 中断类/FERF→链形组网脱管) → 线路兜底(公共-线路故障排查)。各分发流程为终态; 全部否→返回总入口",
               x=60, y=54, w=1060, h=68)

    start = p.add_node("进入本子流程\n(根因类别已识别)", STYLE_START, x=80, y=140, w=240, h=42)
    a_seg = p.add_node("定范围: 单盘/多盘/整网元\n确定组网方式(链形/环形)", STYLE_ACTION, x=50, y=206, w=300, h=55)
    p.add_edge(start, a_seg, src_side="bottom", tgt_side="top")

    # 三类分发(硬编码, 参照 errdeg_locate 模式)
    SEGS = [
        ("单盘通信告警?\n(单盘脱管/不在位)", [
            ("COMFAIL", "comfail_main"), ("CARD_ABSENT", "cardabsent_main"),
            ("COMMUN_FAIL", "communfail_main"), ("XC_ABSENT", "xcabsent_main"),
        ]),
        ("网元级管控失效?\n(控制平面/TE链路/BMU)", [
            ("CC_FAIL", "ccfail_main"), ("BMU_ABNORMAL", "bmu_main"),
            ("PRIMARY_DOWN", "primarydown_main"), ("TEL_FAIL", "telfail_main"),
        ]),
        ("OSC 监控信道根因?\n(链形组网→设备脱管)", [
            ("OSC 中断类(LOF/AIS/OOF)", "osc_int_main"),
            ("FERF", "ferf_main"),
        ]),
        ("线路兜底?\n(光纤中断致全网元脱管)", [
            ("线路故障排查(附录D)", "pub_linefault"),
        ]),
    ]

    QX, QW, QH = 75, 250, 80
    CX0, CW, CH, PER_ROW, CGAP = 355, 155, 42, 4, 6
    Y = 290
    q_prev = a_seg
    for i, (seg_q, jumps_spec) in enumerate(SEGS):
        q = p.add_node(seg_q, STYLE_DECISION, x=QX, y=Y, w=QW, h=QH)
        jumps = []
        for j, (name, key) in enumerate(jumps_spec):
            r, c = divmod(j, PER_ROW)
            jumps.append(p.add_node(name, STYLE_JUMP,
                                    x=CX0 + c * (CW + CGAP), y=Y + 35 + r * (CH + CGAP),
                                    w=CW, h=CH, link=key))
        if jumps:
            p.add_edge(q, jumps[0], label="是", src_side="right", tgt_side="left")
        rows = max(1, (len(jumps_spec) + PER_ROW - 1) // PER_ROW)
        if i == 0:
            p.add_edge(a_seg, q, src_side="bottom", tgt_side="top")
        else:
            p.add_edge(q_prev, q, label="否", src_side="bottom", tgt_side="top")
        q_prev = q
        Y += max(QH, rows * (CH + CGAP)) + 22

    ret = p.add_node("全部类别均否 / 未恢复\n返回总入口", STYLE_JUMP, x=60, y=Y+35, w=280, h=55, link="comm_main")
    p.add_edge(q_prev, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("comm_main", "单盘脱管/通信异常排查-总入口", build_comm_main),
    ("comm_denoise", "单盘脱管/通信异常排查-管理面告警收集与降噪", build_comm_denoise),
    ("comm_locate", "单盘脱管/通信异常排查-分层定位与分发", build_comm_locate),
]
INDEX_ENTRIES = [
    ('单盘脱管/通信异常排查\n(9 子页面)', "comm_main", "left"),
]
