# -*- coding: utf-8 -*-
"""
flows/clocksync.py — 时钟/同步排查(症状驱动)处理流程。

第 8 个症状驱动诊断入口。场景: 频率同步(时钟盘 MCLK/SCLK、CCU 时钟 CLKIN_LOS、
系统时钟 SCK_LOS、参考源 REF_SWITCH、频率超限 OOCR)、时间输入(1PPS/PPS/TOD/BMC/
网管校时 NTPCLOCK_LIMIT)、PTP 时间同步(PTP_LOS/报文丢失/失锁/ALM/劣化/GM 切换/测试)。

与已有页的关系: CLKIN_LOS(clkin_main) 已有流程页, 本入口分发页直接引用不搬迁;
PTP_LOS 步骤2 伴随 RLOS 时跳 rlos_main(已有页)。

3 个页面:
  cs_main    总入口: 现象→确认类别与范围→降噪→分类分发→恢复验证→售后
  cs_denoise 告警收集与降噪(私有子流程): 伴随告警优先 + 频率同步/时间输入/PTP 三路分流
  cs_locate  分类定位与分发(私有子流程): 硬编码 SEGS 分发 7 段(18 新页 + clkin_main)
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP)


# ============================================================
# 页1: 时钟/同步排查 - 总入口
# ============================================================
def build_cs_main():
    p = Page("cs_main")
    p.add_title("时钟/同步排查 - 总入口", x=250, y=15, w=660)
    p.add_note("基于时钟/同步域告警(频率同步+时间输入+PTP)的排查方法 | 源: 各告警笔记(6.1/6.13/6.14/6.26/6.142/6.159/6.169/6.235/6.239-6.251/6.263/6.272/6.273/6.309/6.310)\n"
               "现象: 时钟/同步告警 | 心法: 伴随告警优先排除(MCLK+SCLK 同现=系统时钟全丢最高优先/PTP_LOS 伴随 RLOS/UNLOCK 伴随报文丢失/REF_SWITCH 伴随 OOCR); 切换/测试态嫌疑优先排除",
               x=90, y=52, w=1000, h=48)

    CX = 420
    start = p.add_node("时钟/同步告警现象\n(MCLK·SCLK·CLKIN_LOS·SCK_LOS·REF_SWITCH·OOCR·\n1PPS_LOS·PPS_ALM·TOD_*·BMC_*·NTPCLOCK_LIMIT·PTP_*)",
                       STYLE_START, x=CX-180, y=88, w=360, h=70)
    a_scope = p.add_node("确认告警类别与范围\n(频率同步 / 时间输入 / PTP;\n单盘级·是否多告警并发)",
                         STYLE_ACTION, x=CX-140, y=183, w=280, h=65)

    # 子流程1: 告警收集与降噪(私有, 返回本页)
    j_denoise = p.add_node("子流程: 告警收集与降噪\n(伴随告警优先; 频率/时间输入/PTP 分流)",
                           STYLE_JUMP, x=CX-150, y=273, w=300, h=50, link="cs_denoise")
    q_found = p.add_node("降噪后\n定位到告警类别?", STYLE_DECISION, x=CX-100, y=350, w=200, h=80)

    # 子流程2: 分类定位与分发(私有, 返回本页)
    j_locate = p.add_node("子流程: 分类定位与分发\n(时钟盘2页 / 时钟参考3页 / 时间输入5页 / PTP 10页)",
                          STYLE_JUMP, x=CX-150, y=460, w=300, h=50, link="cs_locate")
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
def build_cs_denoise():
    p = Page("cs_denoise")
    p.add_title("告警收集与降噪 - 定位告警类别", x=230, y=15, w=700)
    p.add_note("子流程: 按域分流频率同步/时间输入/PTP告警 | 源: 各告警笔记\n"
               "伴随告警优先排除(MCLK_FAIL伴随SCLK_FAIL=系统时钟全丢·数分钟内全部业务中断·最高优先;\n"
               "PTP_LOS伴随RLOS·PTP_CLOCK_UNLOCK伴随报文丢失·REF_SWITCH伴随OOCR);\n"
               "另判切换/测试态嫌疑(时间路径切换是否正常需求·GM时钟源规划是否改变·是否时间同步测试模式), 由对应告警页首判断承接;\n"
               "三路分流: 频率同步(时钟盘/系统时钟/参考源) vs 时间输入(时间服务器/TOD/1PPS/BMC/网管校时) vs PTP时间同步",
               x=90, y=50, w=980, h=92)

    QX = 190
    start = p.add_node("进入本子流程\n(时钟/同步类告警列表)", STYLE_START, x=150, y=130, w=280, h=42)
    a_sort = p.add_node("按网元/机盘归类告警\n标记域(频率/时间输入/PTP)与并发组合", STYLE_ACTION, x=140, y=190, w=300, h=55)

    q0 = p.add_node("是否存在伴随告警?\n(MCLK_FAIL伴随SCLK_FAIL·\nPTP_LOS伴随RLOS·UNLOCK\n伴随报文丢失·REF_SW伴随OOCR)", STYLE_DECISION, x=QX-30, y=270, w=260, h=110)
    a_peer = p.add_node("伴随告警优先处理\n(SCLK=全丢最高优先; RLOS/\n报文丢失/OOCR 为根因)\n转对应告警处理流程", STYLE_ACTION, x=510, y=282.5, w=250, h=90)

    q1 = p.add_node("频率同步类告警为主?\n(时钟盘失效/系统时钟/\n参考源/频率超限)", STYLE_DECISION, x=QX-20, y=415, w=240, h=100)
    q2 = p.add_node("时间输入类告警为主?\n(时间服务器/TOD/1PPS/\nBMC/网管校时)", STYLE_DECISION, x=QX-20, y=550, w=240, h=100)

    a_rec = p.add_node("记录告警域与并发组合:\n告警名 + 机盘/槽位 + 网元/端口",
                       STYLE_ACTION, x=100, y=700, w=400, h=60)
    ret_yes = p.add_node("返回总入口\n(已定位告警类别)", STYLE_JUMP, x=160, y=790, w=280, h=55, link="cs_main")

    # ---- 边 ----
    p.add_edge(start, a_sort, src_side="bottom", tgt_side="top")
    p.add_edge(a_sort, q0, src_side="bottom", tgt_side="top")
    # q0: 是(伴随告警)->右转伴随处理; 否->q1
    p.add_edge(q0, a_peer, label="是", src_side="right", tgt_side="left")
    p.add_edge(q0, q1, label="否", src_side="bottom", tgt_side="top")
    # q1: 是(频率同步)->记录(左通道); 否->q2
    p.add_edge(q1, a_rec, label="是, 频率同步", src_side="left", tgt_side="l_b", points=[(60, 465), (60, 724)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    # q2: 是(时间输入)->记录(左通道); 否(PTP)->记录(顶入)
    p.add_edge(q2, a_rec, label="是, 时间输入", src_side="left", tgt_side="l_c", points=[(45, 600), (45, 736)])
    p.add_edge(q2, a_rec, label="否, PTP类", src_side="bottom", tgt_side="top")
    p.add_edge(a_rec, ret_yes, src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页3: 分类定位与分发(私有子流程) — 硬编码七类分发
# ============================================================
def build_cs_locate():
    p = Page("cs_locate")
    p.add_title("分类定位与分发", x=245, y=19, w=660)
    p.add_note("子流程: 按告警域定位(是→进入该类告警处理流程), 否→下一类。\n"
               "时钟盘失效 2 页 → 系统时钟/参考源 3 页 → 时间服务器/TOD 4 页 → 网管校时 1 页 →\n"
               "PTP 端口/报文/输入丢失 4 页 → PTP 劣化/异常 2 页 → PTP 状态切换/测试 3 页。各分发流程为终态; 全部否→返回总入口",
               x=60, y=54, w=1060, h=58)

    start = p.add_node("进入本子流程\n(告警域已识别)", STYLE_START, x=80, y=135, w=240, h=42)
    a_seg = p.add_node("定范围: 单盘/多盘/网元·端口\n确认并发组合(伴随告警优先已处理)", STYLE_ACTION, x=50, y=200, w=300, h=55)
    p.add_edge(start, a_seg, src_side="bottom", tgt_side="top")

    SEGS = [
        ("时钟盘失效?", [
            ("MCLK_FAIL/SCLK_FAIL", "msclk_main"),
            ("CLKIN_LOS(已有)", "clkin_main"),
        ]),
        ("系统时钟/参考源异常?", [
            ("SCK_LOS", "scklos_main"), ("REF_SWITCH", "refsw_main"),
            ("OOCR", "oocr_main"),
        ]),
        ("时间服务器/TOD接口?", [
            ("PPS_ALM/1PPS_LOS", "ppsal_main"), ("TOD_LOS/TOD_CRC_ERR", "tod_main"),
            ("BMC_LOS", "bmclos_main"), ("BMC_SW", "bmcsw_main"),
        ]),
        ("网元网管时差越限?", [
            ("NTPCLOCK_LIMIT", "ntplimit_main"),
        ]),
        ("PTP端口/报文/输入丢失?", [
            ("PTP_LOS", "ptplos_main"),
            ("PTP_LOS_SYNC/ANNOUNCE/DELAY_RESP", "ptppkt_main"),
            ("PTP_CLOCK_UNLOCK", "ptunlock_main"),
            ("PTP_1PPS_TOD_INPUT_LOS", "ptptodlos_main"),
        ]),
        ("PTP质量劣化/同步异常?", [
            ("PTP_INPUT_DEGRADATION/1PPS_TOD_DEG", "ptpdeg_main"),
            ("PTP_ALM/PTP_CLK_ALM", "ptpalm_main"),
        ]),
        ("PTP状态切换/测试?", [
            ("PTP_GM_CLOCK_SWITCH", "gmsw_main"),
            ("PTP_CLOCK_STATUS_SWITCH", "ptpstsw_main"),
            ("PTP_TEST", "ptptest_main"),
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

    ret = p.add_node("全部类别均否 / 未消除\n返回总入口", STYLE_JUMP, x=60, y=Y+35, w=280, h=55, link="cs_main")
    p.add_edge(q_prev, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("cs_main", "时钟/同步排查-总入口", build_cs_main),
    ("cs_denoise", "时钟/同步排查-告警收集与降噪", build_cs_denoise),
    ("cs_locate", "时钟/同步排查-分类定位与分发", build_cs_locate),
]
INDEX_ENTRIES = [
    ('时钟/同步排查\n(3 子页面)', "cs_main", "left"),
]
