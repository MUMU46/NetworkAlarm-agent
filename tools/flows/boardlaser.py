# -*- coding: utf-8 -*-
"""
flows/boardlaser.py — 单盘异常/光模块/激光器排查(症状驱动)处理流程。

第 7 个症状驱动诊断入口。场景: 单盘异常(BOARD_ERR/DBL_FAIL/ADC_ALM/PRBS 等)、
光模块(MODULE_PROTECT/RATE_MISMATCH/UNAUTHENTICATED/EOL)、激光器/泵浦/放大器
(LASER_CCT/OFF/CUT、PUMP_TF/CCT/TEC_CCT、EDFA_OOP、PUMP_OOP、GAIN_LOW/FLAT_EXC/ILS/EYESAFE)。

与 env 入口的关系: 已有 FAIL/CARD_ABSENT/XC_ABSENT/BMU_ABNORMAL(单盘脱管入口)、
OTRX_ABSENT/MODULE_MISMATCH、LASER_TF/LASER_SD/FP_RP_LASER_OFF/LASER_TCT/PUMP_TCT
等页被本入口分发页直接引用, 不搬迁。时钟盘类(MCLK/SCLK/SCK/BMC)留给时钟/同步大类。

3 个页面:
  bl_main    总入口: 现象→确认类别与范围→降噪→分类分发→恢复验证→售后
  bl_denoise 告警收集与降噪(私有子流程): 伴随告警优先 + 单盘/光模块/激光器三路分流
  bl_locate  分类定位与分发(私有子流程): 硬编码 SEGS 分发(单盘9页/光模块6页/激光器类10页+线路兜底)
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP)


# ============================================================
# 页1: 单盘异常/光模块/激光器排查 - 总入口
# ============================================================
def build_bl_main():
    p = Page("bl_main")
    p.add_title("单盘异常/光模块/激光器排查 - 总入口", x=200, y=15, w=760)
    p.add_note("基于设备硬件层告警(单盘/光模块/激光器)的排查方法 | 源: 各告警笔记(6.3/6.16/6.17/6.20/6.21/6.34/6.42/6.43/6.47/6.58/6.69/6.81/6.88/6.92-6.94/6.144/6.148-6.150/6.162/6.236/6.237/6.252-6.254/6.257/6.304)\n"
               "现象: 单盘/光模块/激光器告警 | 心法: 伴随告警优先排除(BOARD_ERR伴随COMFAIL/EYESAFE伴随OSC光丢失/FLAT_EXC伴随FEC_C_SD); 控制命令/配置状态类嫌疑优先排除",
               x=90, y=52, w=1000, h=48)

    CX = 420
    start = p.add_node("单盘异常/光模块/激光器告警现象\n(BOARD_*·DBL_FAIL·ADC_ALM·PRBS_*·MODULE_*·EOL·\nLASER_*·PUMP_*·EDFA_OOP·GAIN_LOW·FLAT_EXC·ILS·EYESAFE…)",
                       STYLE_START, x=CX-180, y=88, w=360, h=70)
    a_scope = p.add_node("确认告警类别与范围\n(单盘异常 / 光模块 / 激光器·放大器;\n单盘级·是否多告警并发)",
                         STYLE_ACTION, x=CX-140, y=183, w=280, h=65)

    # 子流程1: 告警收集与降噪(私有, 返回本页)
    j_denoise = p.add_node("子流程: 告警收集与降噪\n(伴随告警优先; 单盘/光模块/激光器 分流)",
                           STYLE_JUMP, x=CX-150, y=273, w=300, h=50, link="bl_denoise")
    q_found = p.add_node("降噪后\n定位到告警类别?", STYLE_DECISION, x=CX-100, y=350, w=200, h=80)

    # 子流程2: 分类定位与分发(私有, 返回本页)
    j_locate = p.add_node("子流程: 分类定位与分发\n(单盘9页 / 光模块6页 / 激光器类10页)",
                          STYLE_JUMP, x=CX-150, y=460, w=300, h=50, link="bl_locate")
    q_recv = p.add_node("处理后\n告警是否消除?", STYLE_DECISION, x=CX-100, y=545, w=200, h=80)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=650, y=555, w=190, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=670, w=210, h=60)

    # ---- 边 ----
    p.add_edge(start, a_scope, src_side="bottom", tgt_side="top")
    p.add_edge(a_scope, j_denoise, src_side="bottom", tgt_side="top")
    p.add_edge(j_denoise, q_found, src_side="bottom", tgt_side="top")
    # q_found: 是->分类分发; 否->售后(无法定位直接兜底)
    p.add_edge(q_found, j_locate, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_found, end_b, label="否", src_side="left", tgt_side="l_a",
               points=[(80, 390), (80, 682), (315, 682)])
    p.add_edge(j_locate, q_recv, src_side="bottom", tgt_side="top")
    p.add_edge(q_recv, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_recv, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页2: 告警收集与降噪 - 定位告警类别(私有子流程)
# ============================================================
def build_bl_denoise():
    p = Page("bl_denoise")
    p.add_title("告警收集与降噪 - 定位告警类别", x=230, y=15, w=700)
    p.add_note("子流程: 按类别分流单盘/光模块/激光器告警 | 源: 各告警笔记\n"
               "伴随告警优先排除(BOARD_ERR伴随COMFAIL、EYESAFE伴随OSC光丢失、FLAT_EXC伴随FEC_C_SD);\n"
               "三路分流: 单盘异常(盘不在位/盘数据/机电/指示按键/测试态) vs 光模块(保护/速率/认证/寿命) vs 激光器/泵浦/放大器",
               x=90, y=50, w=980, h=68)

    QX = 190
    AX = 520
    start = p.add_node("进入本子流程\n(单盘/光模块/激光器类告警列表)", STYLE_START, x=150, y=110, w=280, h=42)
    a_sort = p.add_node("按网元/机盘归类告警\n标记类别(单盘/光模块/激光器)与并发组合", STYLE_ACTION, x=140, y=170, w=300, h=55)

    q0 = p.add_node("是否存在伴随告警?\n(BOARD_ERR伴随COMFAIL·\nEYESAFE伴随OSC光丢失·\nFLAT_EXC伴随FEC_C_SD)", STYLE_DECISION, x=QX-30, y=250, w=260, h=100)
    a_peer = p.add_node("伴随告警优先处理\n转对应告警处理流程", STYLE_ACTION, x=510, y=267.5, w=250, h=65)

    # 控制命令/配置状态类嫌疑判断 (2026-08-30 二层复核补: SOP 4-B 第3项, 此前页无对应)
    q_cmd = p.add_node("控制命令/配置状态类嫌疑?\n(位置指示=开/激光器=关/\nPRBS使能=开/倒换命令非需/\n门限设置错误)", STYLE_DECISION, x=QX-30, y=375, w=260, h=105)
    a_cmd = p.add_node("按嫌疑项转对应告警页\n核对配置/控制命令状态\n(卡片位置指示·激光器开关·\nPRBS·倒换·门限)", STYLE_ACTION, x=520, y=390, w=260, h=85)

    q1 = p.add_node("单盘异常类告警为主?\n(盘不在位/盘数据/机电/\n指示按键/测试态)", STYLE_DECISION, x=QX-20, y=520, w=240, h=100)
    q2 = p.add_node("光模块类告警为主?\n(模块保护/速率/\n认证/寿命)", STYLE_DECISION, x=QX-20, y=660, w=240, h=100)

    a_rec = p.add_node("记录告警类别与并发组合:\n告警名 + 机盘/槽位 + 单盘or多盘",
                       STYLE_ACTION, x=100, y=810, w=400, h=60)
    ret_yes = p.add_node("返回总入口\n(已定位告警类别)", STYLE_JUMP, x=160, y=900, w=280, h=55, link="bl_main")

    # ---- 边 ----
    p.add_edge(start, a_sort, src_side="bottom", tgt_side="top")
    p.add_edge(a_sort, q0, src_side="bottom", tgt_side="top")
    # q0: 是(伴随告警)->右转伴随处理; 否->q1
    p.add_edge(q0, a_peer, label="是", src_side="right", tgt_side="left")
    p.add_edge(q0, q_cmd, label="否", src_side="bottom", tgt_side="top")
    # q_cmd: 是(嫌疑)->按项核对配置状态后返回记录; 否->q1 类别分流
    p.add_edge(q_cmd, a_cmd, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_cmd, a_rec, src_side="bottom", tgt_side="right", points=[(650, 760)])
    p.add_edge(q_cmd, q1, label="否", src_side="bottom", tgt_side="top")
    # q1: 是(单盘异常)->记录(左通道); 否->q2
    p.add_edge(q1, a_rec, label="是, 单盘类", src_side="left", tgt_side="l_b", points=[(60, 570), (60, 834)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    # q2: 是(光模块)->记录(左通道); 否(激光器/放大器)->记录(顶入)
    p.add_edge(q2, a_rec, label="是, 光模块", src_side="left", tgt_side="l_c", points=[(45, 710), (45, 846)])
    p.add_edge(q2, a_rec, label="否, 激光器类", src_side="bottom", tgt_side="top")
    p.add_edge(a_rec, ret_yes, src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页3: 分类定位与分发(私有子流程) — 硬编码三类分发
# ============================================================
def build_bl_locate():
    p = Page("bl_locate")
    p.add_title("分类定位与分发", x=245, y=19, w=660)
    p.add_note("子流程: 按告警类别定位(是→进入该类告警处理流程), 否→下一类。\n"
               "单盘异常 9 页(不在位/硬件故障·指示按键/测试态·色散) → 光模块 6 页(保护/速率/认证/寿命) →\n"
               "激光器/放大器类 10 页(关断/失效·温度/制冷·光功率) → 线路兜底。各分发流程为终态; 全部否→返回总入口",
               x=60, y=54, w=1060, h=58)

    start = p.add_node("进入本子流程\n(告警类别已识别)", STYLE_START, x=80, y=135, w=240, h=42)
    a_seg = p.add_node("定范围: 单盘/多盘\n确认并发组合(伴随告警优先已处理)", STYLE_ACTION, x=50, y=200, w=300, h=55)
    p.add_edge(start, a_seg, src_side="bottom", tgt_side="top")

    SEGS = [
        ("单盘不在位/硬件故障?", [
            ("FAIL", "fail_main"), ("CARD_ABSENT", "cardabsent_main"),
            ("XC_ABSENT", "xcabsent_main"), ("BMU_ABNORMAL", "bmu_main"),
            ("BOARD_ERR", "boarderr_main"), ("BOARD_MECH_ELEC_ABNOR", "bme_main"),
            ("DBL_FAIL", "dblf_main"), ("OCH_FAULT", "ochf_main"),
        ]),
        ("单盘指示/按键/测试态?", [
            ("CARD_LOCATION_INDICATE_ALM", "cardloc_main"), ("CARD_SWITCH", "cardsw_main"),
            ("MICROSWITCH_OFFLINE", "msw_main"), ("PRBS_ENABLE/LOSS", "prbs_main"),
        ]),
        ("色散补偿告警?", [
            ("ADC_ALM(TDCM色散)", "adcalm_main"),
        ]),
        ("光模块类告警?", [
            ("OTRX_ABSENT", "otrx_main"), ("MODULE_MISMATCH", "modm_main"),
            ("MODULE_PROTECT", "modprot_main"), ("MODULE_RATE_MISMATCH", "modrate_main"),
            ("MODULE_UNAUTHENTICATED", "modunauth_main"), ("EOL/LASER_CCT", "eollcct_main"),
        ]),
        ("激光器关断/失效?", [
            ("LASER_TF", "laser_tf"), ("LASER_SD", "lsd_main"),
            ("FP/RP_LASER_OFF", "laser_off"), ("LASER_OFF", "laseroff_main"),
            ("LASER_CUT", "lasercut_main"), ("PUMP_TF", "pumptf_main"),
            ("EYESAFE", "eyesafe_main"),
        ]),
        ("激光器温度/制冷?", [
            ("LASER_TCT", "ltct_main"), ("PUMP_TCT", "ptct_main"),
            ("PUMP_CCT", "pumpcct_main"), ("TEC_CCT", "teccct_main"),
        ]),
        ("放大器/泵浦光功率?", [
            ("EDFA_OOP_HIGH/LOW", "edfa_oop_main"), ("PUMP_OOP_HIGH/LOW", "pump_oop_main"),
            ("GAIN_LOW", "gainlow_main"), ("FLAT_EXC", "flatexc_main"),
            ("ILS", "ils_main"),
        ]),
        ("线路根因兜底?", [
            ("公共-线路故障排查", "pub_linefault"),
        ]),
    ]

    QX, QW, QH = 75, 250, 80
    CX0, CW, CH, PER_ROW, CGAP = 355, 160, 42, 4, 6
    Y = 285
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

    ret = p.add_node("全部类别均否 / 未消除\n返回总入口", STYLE_JUMP, x=60, y=Y+35, w=280, h=55, link="bl_main")
    p.add_edge(q_prev, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("bl_main", "单盘异常/光模块/激光器排查-总入口", build_bl_main),
    ("bl_denoise", "单盘异常/光模块/激光器排查-告警收集与降噪", build_bl_denoise),
    ("bl_locate", "单盘异常/光模块/激光器排查-分类定位与分发", build_bl_locate),
]
INDEX_ENTRIES = [
    ('单盘异常/光模块/激光器排查\n(3 子页面)', "bl_main", "left"),
]
