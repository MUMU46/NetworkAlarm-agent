# -*- coding: utf-8 -*-
"""
flows/env.py — 电源/风扇/温度排查(症状驱动)处理流程。

第 6 个症状驱动诊断入口。场景: 电源/供电类告警(POWERALM 族/DCVOL*/POWER_*/PWR_*/防雷)、
风扇告警(FANALM/FanSpeedAdd/READ_ENVIRONMENT_TEMP_FAIL)、温度告警(TEMP_*/CASETEMP_HIGH/
CARD_TCT/DEV_TEMP_HIGH/LASER_TCT/PUMP_TCT)。环境类告警(告警基础概念 §1.4: 电源系统+机房环境)。

与业务中断总入口的差异: 无「先抢通后修复」(环境类多不直接中断业务; 断电风险类直接走
对应告警页换件); FANALM 是多个温度告警的前置根因, 降噪时优先分流。

3 个页面:
  env_main    总入口: 现象→确认类别与范围→环境告警降噪→分类分发→恢复验证→售后
  env_denoise 环境告警收集与降噪(私有子流程): 电源 vs 风扇 vs 温度 三路分流(FANALM 优先)
  env_locate  分类定位与分发(私有子流程): 硬编码 SEGS 分发(电源14/风扇2/温度7页)
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP)


# ============================================================
# 页1: 电源/风扇/温度排查 - 总入口
# ============================================================
def build_env_main():
    p = Page("env_main")
    p.add_title("电源/风扇/温度排查 - 总入口", x=250, y=15, w=660)
    p.add_note("基于环境类告警(电源系统+机房环境)的排查方法 | 源: 各环境类告警笔记(6.11/6.38/6.60/6.222-234/6.306-308 等)\n"
               "现象: 电源盘/供电/功耗类, 风扇类, 温度类(设备/机壳/激光器)告警 | 心法: FANALM 是多个温度告警的前置根因; 门限/电平误配优先排除; 断电风险类(POWERALARM_M/S)最优先",
               x=90, y=52, w=1000, h=48)

    CX = 420
    start = p.add_node("电源/风扇/温度告警现象\n(POWERALM 族·DCVOL*·POWER_*·FANALM·TEMP_*·\nCASETEMP_HIGH·CARD_TCT·LASER_TCT·PUMP_TCT…)",
                       STYLE_START, x=CX-170, y=88, w=340, h=65)
    a_scope = p.add_node("确认告警类别与范围\n(电源 / 风扇 / 温度; 单盘·整框·网元级;\n是否多告警并发)",
                         STYLE_ACTION, x=CX-140, y=178, w=280, h=65)

    # 子流程1: 环境告警收集与降噪(私有, 返回本页)
    j_denoise = p.add_node("子流程: 环境告警收集与降噪\n(电源/风扇/温度 分流, FANALM 优先)",
                           STYLE_JUMP, x=CX-140, y=268, w=280, h=50, link="env_denoise")
    q_found = p.add_node("降噪后\n定位到告警类别?", STYLE_DECISION, x=CX-100, y=345, w=200, h=80)

    # 子流程2: 分类定位与分发(私有, 返回本页)
    j_locate = p.add_node("子流程: 分类定位与分发\n(电源14页 / 风扇3页 / 温度6页)",
                          STYLE_JUMP, x=CX-140, y=455, w=280, h=50, link="env_locate")
    q_recv = p.add_node("处理后\n环境告警是否消除?", STYLE_DECISION, x=CX-100, y=540, w=200, h=80)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=650, y=550, w=190, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=665, w=210, h=60)

    # ---- 边 ----
    p.add_edge(start, a_scope, src_side="bottom", tgt_side="top")
    p.add_edge(a_scope, j_denoise, src_side="bottom", tgt_side="top")
    p.add_edge(j_denoise, q_found, src_side="bottom", tgt_side="top")
    # q_found: 是->分类分发; 否->售后(无法定位直接兜底)
    p.add_edge(q_found, j_locate, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_found, end_b, label="否", src_side="left", tgt_side="top",
               points=[(80, 385), (80, 660), (420, 660)])
    p.add_edge(j_locate, q_recv, src_side="bottom", tgt_side="top")
    p.add_edge(q_recv, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_recv, end_b, label="否", src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=0;")
    return p


# ============================================================
# 页2: 环境告警收集与降噪 - 定位告警类别(私有子流程)
# ============================================================
def build_env_denoise():
    p = Page("env_denoise")
    p.add_title("环境告警收集与降噪 - 定位告警类别", x=230, y=15, w=700)
    p.add_note("子流程: 按类别分流环境告警 | 源: 各环境类告警笔记\n"
               "三路分流: 电源类(POWERALM 族/DCVOL*/POWER_*/PWR_*/防雷) vs 风扇类(FANALM·FanSpeedAdd·传感器) vs 温度类(TEMP_*/CASETEMP/CARD_TCT/激光器温度)\n"
               "FANALM 与温度告警并发时优先风扇根因; 单盘高温 vs 多盘高温区分环境/单盘; 断电风险(POWERALARM_M/S)最优先",
               x=90, y=50, w=980, h=68)

    QX = 190
    AX = 520
    start = p.add_node("进入本子流程\n(网管环境类告警列表)", STYLE_START, x=QX-10, y=122, w=240, h=42)
    a_sort = p.add_node("按网元/机盘/槽位归类环境告警\n标记类别(电源/风扇/温度)与并发组合", STYLE_ACTION, x=150, y=170, w=300, h=55)

    q0 = p.add_node("是否有断电风险告警?\n(POWERALARM_M/S·BAK_5V_FAIL)", STYLE_DECISION, x=QX-30, y=250, w=260, h=90)
    a_urgent = p.add_node("断电风险最高优先:\n直接转电源类对应告警页", STYLE_ACTION, x=AX, y=255, w=250, h=65)

    q1 = p.add_node("是否存在 FANALM\n(或温度告警并发)?", STYLE_DECISION, x=QX-10, y=380, w=220, h=90)
    j_fan = p.add_node("是 风扇根因优先\n转 FANALM-主流程", STYLE_JUMP, x=AX, y=385, w=250, h=55, link="fanalm_main")

    q2 = p.add_node("电源类告警为主?\n(POWERALM·DCVOL·POWER·PWR·防雷)", STYLE_DECISION, x=QX-30, y=510, w=260, h=90)

    # 门限设置类嫌疑判断 (2026-08-30 二层复核补: SOP 4-B 第4条, 此前页无对应)
    q_thr = p.add_node("门限设置类嫌疑?\n(新开局/割接后首次上报\n多为设置问题)", STYLE_DECISION, x=QX-30, y=645, w=260, h=90)
    a_thr = p.add_node("按嫌疑项转对应告警页\n核对门限设置\n(温度门限/光功率门限/\n风扇告警门限)", STYLE_ACTION, x=520, y=655, w=250, h=80)

    a_rec = p.add_node("记录告警类别与并发组合:\n告警名 + 机盘/槽位 + 单盘or多盘/整框",
                       STYLE_ACTION, x=100, y=780, w=400, h=60)
    ret_yes = p.add_node("返回总入口\n(已定位告警类别)", STYLE_JUMP, x=160, y=870, w=280, h=55, link="env_main")

    # ---- 边 ----
    p.add_edge(start, a_sort, src_side="bottom", tgt_side="top")
    p.add_edge(a_sort, q0, src_side="bottom", tgt_side="top")
    # q0: 是(断电风险)->右转电源类; 否->q1
    p.add_edge(q0, a_urgent, label="是", src_side="right", tgt_side="left")
    p.add_edge(q0, q1, label="否", src_side="bottom", tgt_side="top")
    # q1: 是(风扇根因)->转 FANALM; 否->q2
    p.add_edge(q1, j_fan, label="是", src_side="right", tgt_side="left")
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    # q2: 是(电源)->记录(左通道); 否->q_thr 门限嫌疑判断
    p.add_edge(q2, a_rec, label="是, 电源类", src_side="left", tgt_side="left", points=[(60, 555), (60, 810)])
    p.add_edge(q2, q_thr, label="否", src_side="bottom", tgt_side="top")
    # q_thr: 是->按项核对门限; 否(温度类)->记录
    p.add_edge(q_thr, a_thr, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_thr, a_rec, src_side="bottom", tgt_side="right", points=[(645, 760)])
    p.add_edge(q_thr, a_rec, label="否, 温度类", src_side="bottom", tgt_side="top")
    p.add_edge(a_rec, ret_yes, src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页3: 分类定位与分发(私有子流程) — 硬编码三类分发
# ============================================================
def build_env_locate():
    p = Page("env_locate")
    p.add_title("分类定位与分发", x=245, y=19, w=660)
    p.add_note("子流程: 按告警类别定位(是→进入该类告警处理流程), 否→下一类。\n"
               "电源类 14 页(供电电压/电源盘/盘内电压/功耗/防雷/配置/关电) → 风扇类 3 页(FANALM/FanSpeedAdd/传感器)\n"
               "→ 温度类 6 页(设备/机壳盘温/激光器温度)。各分发流程为终态; 全部否→返回总入口",
               x=60, y=54, w=1060, h=58)

    start = p.add_node("进入本子流程\n(告警类别已识别)", STYLE_START, x=80, y=135, w=240, h=42)
    a_seg = p.add_node("定范围: 单盘/整框/网元级\n确认并发组合(FANALM 优先已处理)", STYLE_ACTION, x=50, y=200, w=300, h=55)
    p.add_edge(start, a_seg, src_side="bottom", tgt_side="top")

    SEGS = [
        ("断电风险告警?\n(POWERALARM_M/S·BAK_5V_FAIL)", [
            ("POWERALARM_M/S", "palarm_main"), ("BAK_5V_FAIL", "bak5v_main"),
        ]),
        ("供电电压越限?\n(DCVOL·48V)", [
            ("DCVOLDOWN/DCVOLOVER", "dcvol_main"),
            ("POWER_HIGH/LOW_48V", "p48v_main"), ("SHUT_DOWN_48V", "shut48_main"),
        ]),
        ("盘内电压/功耗?", [
            ("POWERALM", "pwalm_main"), ("POWERALM1Vx(4变体)", "pwalm1vx_main"),
            ("POWER_MODULE_INPUT_FAIL", "pwmi_main"), ("POWER_LACK", "pwlack_main"),
            ("POWER_EXC_THR/FULL_ALM", "pwexc_main"),
        ]),
        ("防雷失效?", [
            ("POWER_LIGHTNING_FAIL", "pwlight_main"), ("PDP_LIGHTNING_FAIL", "pdplight_main"),
        ]),
        ("电源盘配置/均衡?", [
            ("PWR_BOARD_CFG_MISMATCH", "pwcfg_main"), ("PWR_BOARD_CURRENT_IMBALANCE", "pwcur_main"),
        ]),
        ("风扇类告警?", [
            ("FANALM", "fanalm_main"), ("FanSpeedAdd(无需处理)", "fsadd_main"),
            ("READ_ENVIRONMENT_TEMP_FAIL", "retf_main"),
        ]),
        ("温度类告警?\n(设备/机壳/盘温)", [
            ("TEMP_ABNORMAL", "tabn_main"), ("CASETEMP_HIGH/CARD_TCT", "cst_main"),
            ("DEV_TEMP_HIGH", "devth_main"),
        ]),
        ("激光器温度告警?", [
            ("TEMP_HIGH/TEMP_LOW", "thtl_main"), ("LASER_TCT", "ltct_main"), ("PUMP_TCT", "ptct_main"),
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

    ret = p.add_node("全部类别均否 / 未消除\n返回总入口", STYLE_JUMP, x=60, y=Y+35, w=280, h=55, link="env_main")
    p.add_edge(q_prev, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("env_main", "电源/风扇/温度排查-总入口", build_env_main),
    ("env_denoise", "电源/风扇/温度排查-环境告警收集与降噪", build_env_denoise),
    ("env_locate", "电源/风扇/温度排查-分类定位与分发", build_env_locate),
]
INDEX_ENTRIES = [
    ('电源/风扇/温度排查\n(3 子页面)', "env_main", "left"),
]
