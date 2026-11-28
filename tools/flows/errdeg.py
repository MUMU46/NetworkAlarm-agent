# -*- coding: utf-8 -*-
"""
flows/errdeg.py — 误码/性能劣化排查(症状驱动)处理流程。

与"业务中断排查"(intr)同级, 是第三个症状驱动诊断入口。入口是"误码/性能劣化现象"
(SD/BIP/BER/CRC 告警、性能越限、客户报误码/丢包/卡顿), 而非某个具体告警。
误码劣化根因几乎都在光层(光功率余量/色散/非线性/激光器劣化), 高阶误码(SM层)会引发
低阶误码(PM层); FEC 纠错前后误码率是光层劣化的灵敏指示。本流程定位劣化告警所在层后,
分发到该告警已有处理流程; 光层根因复用公共-光功率/线路页。
源: 业务中断告警排查优先级.md §七(P3 误码劣化类) + §三(P0-P4 优先级) + §十(排查工作流)
     + 附录D(线路误码原因) + 各误码告警笔记。

3 个页面:
  errdeg_main    总入口(方法论主干): 确认范围→抢通→降噪→定位分发→验证→兜底
  errdeg_denoise 告警收集与降噪(私有子流程): 按 FEC/段开销/客户层分流, 定位原发劣化告警
  errdeg_locate  分层定位与分发(私有子流程): 按层定位误码源, 跳转已有告警流程
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP)


# ============================================================
# 页1: 误码/性能劣化排查 - 总入口(方法论主干)
# ============================================================
def build_errdeg_main():
    p = Page("errdeg_main")
    p.add_title("误码/性能劣化排查 - 总入口", x=250, y=15, w=660)
    p.add_note("基于误码/性能劣化现象的排查方法 | 源: 业务中断告警排查优先级.md §七(P3 误码劣化类)\n"
               "心法: 高阶(SM)误码引发低阶(PM)误码; FEC纠错前误码率高=光层劣化; 根因多在光功率余量/色散/非线性; 先抢通后修复",
               x=110, y=52, w=900, h=36)

    CX = 420
    start = p.add_node("误码/性能劣化现象\n(客户报误码/丢包/卡顿 / 网管SD·BIP·BER·CRC告警 / 性能越限)",
                       STYLE_START, x=CX-130, y=88, w=260, h=50)
    a_scope = p.add_node("确认劣化范围\n(单波/多波, 本端/对端, 影响的业务/通道)",
                         STYLE_ACTION, x=CX-130, y=158, w=260, h=55)

    # 先抢通后修复: 影响业务时优先倒换备用通道/更换机盘(提前至排查修复之前)
    a_save = p.add_node("先抢通后修复\n(倒换备用通道 / 更换机盘)",
                        STYLE_ACTION, x=CX-130, y=233, w=260, h=55)

    # 子流程1: 误码告警降噪(私有, 返回本页)
    j_denoise = p.add_node("子流程: 误码告警收集与降噪\n(剥离伴随误码, 定位原发劣化告警)",
                           STYLE_JUMP, x=CX-140, y=308, w=280, h=50, link="errdeg_denoise")
    q_found = p.add_node("降噪后\n定位到原发劣化告警?", STYLE_DECISION, x=CX-100, y=380, w=200, h=80)
    # 否分支: 网管无劣化告警 -> 查性能历史/外部硬件(左侧)
    a_ext = p.add_node("网管无劣化告警\n查性能越限历史 + 排查外部(客户设备/电源/光纤)\n+ 硬件(机盘FAIL/不在位)",
                       STYLE_ACTION, x=60, y=385, w=230, h=75)

    # 子流程2: 分层定位与分发(私有, 返回本页)
    j_locate = p.add_node("子流程: 分层定位与分发\n(按层定位误码源, 进入对应告警处理)",
                          STYLE_JUMP, x=CX-140, y=490, w=280, h=50, link="errdeg_locate")
    q_recv = p.add_node("修复后\n误码是否消除?", STYLE_DECISION, x=CX-100, y=570, w=200, h=80)

    # 结束节点
    end_ok = p.add_node("误码消除\n处理结束", STYLE_END_OK, x=650, y=580, w=190, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=690, w=210, h=60)

    # ---- 边 ----
    p.add_edge(start, a_scope, src_side="bottom", tgt_side="top")
    p.add_edge(a_scope, a_save, src_side="bottom", tgt_side="top")
    p.add_edge(a_save, j_denoise, src_side="bottom", tgt_side="top")
    p.add_edge(j_denoise, q_found, src_side="bottom", tgt_side="top")
    # 定位原发: 是->定位分发 ; 否->性能历史/外部硬件(左)
    p.add_edge(q_found, j_locate, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_found, a_ext, label="否", src_side="left", tgt_side="right")
    # 外部硬件 -> 误码消除判断(左通道 x=175 下行, 入判断左侧)
    p.add_edge(a_ext, q_recv, src_side="bottom", tgt_side="left",
               points=[(175, 610)])
    p.add_edge(j_locate, q_recv, src_side="bottom", tgt_side="top")
    # 修复后误码消除: 是->END_OK(右) ; 否->售后
    p.add_edge(q_recv, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_recv, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页2: 误码告警收集与降噪 - 定位原发劣化告警(私有子流程)
# ============================================================
def build_errdeg_denoise():
    p = Page("errdeg_denoise")
    p.return_node = (925, 791)  # 自动返回节点位置
    p.add_title("误码告警收集与降噪 - 定位原发劣化告警", x=230, y=15, w=700)
    p.add_note("子流程: 按层分流误码劣化告警, 找出原发(根因)劣化告警 | 源: 业务中断告警排查优先级.md §二/§九\n"
               "误码传播: 高阶(SM)误码→引发低阶(PM)误码; FEC 纠错前误码率高=光层劣化(光功率/色散)\n"
               "抑制链: OTU_LOF→抑 SM_BIP8 累加 ; PM_AIS/LCK/OCI/SSF→抑 PM_BIP8 ; PM_BDI→抑 PM_BEI\n"
               "误码越 SD 门限→上报 SD 告警并向下游继续传误码; 高阶劣化是根因, 低阶是伴随",
               x=90, y=50, w=980, h=68)

    QX = 190   # 决策列
    AX = 520   # 伴随/外部 action 列
    start = p.add_node("进入本子流程\n(网管误码/性能告警列表)", STYLE_START, x=QX-10, y=122, w=240, h=42)
    a_sort = p.add_node("按网元/机盘/线路号归类 SD/BIP/BER/CRC 告警\n标记级别与所在层", STYLE_ACTION, x=150, y=170, w=300, h=50)

    # q0: 是否有告警
    q0 = p.add_node("网管\n是否有告警?", STYLE_DECISION, x=QX, y=240, w=220, h=75)
    a_noref = p.add_node("无告警→查性能越限历史/外部硬件\n(客户设备/电源/光纤/机盘FAIL)",
                         STYLE_ACTION, x=AX, y=243, w=260, h=70)
    ret_no = p.add_node("返回总入口\n(未定位, 走性能历史/外部硬件)", STYLE_JUMP,
                        x=520, y=345, w=260, h=55, link="errdeg_main")

    # q1: FEC 告警 (纠错前误码率高=光层劣化的灵敏指示)
    q1 = p.add_node("FEC 告警?\n(FEC_D_SD 纠错后误码超门限 /\n FEC_C_SD 纠错前误码超门限)",
                    STYLE_DECISION, x=QX-40, y=355, w=300, h=90)
    # q2: 段开销 SD/BIP 为主 (SM/PM/TCMi/RS/MS 的误码劣化)
    q2 = p.add_node("段开销 SD/BIP 为主?\n(SM/PM/TCMi/RS/MS 的\n *_SD · *BIP8_SD · *BEI_SD)",
                    STYLE_DECISION, x=QX-40, y=485, w=300, h=90)

    # 三路汇聚到"记录原发"
    a_rec = p.add_node("记录原发劣化告警:\n告警名 + 层位 + 上下游站点(定故障段)",
                       STYLE_ACTION, x=100, y=630, w=400, h=65)
    ret_yes = p.add_node("返回总入口\n(已定位原发劣化告警)", STYLE_JUMP,
                         x=160, y=740, w=280, h=55, link="errdeg_main")

    # ---- 边 ----
    p.add_edge(start, a_sort, src_side="bottom", tgt_side="top")
    p.add_edge(a_sort, q0, src_side="bottom", tgt_side="top")
    # q0: 否(无告警)->性能历史/外部硬件 ; 是->q1
    p.add_edge(q0, a_noref, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_noref, ret_no, src_side="bottom", tgt_side="top")
    p.add_edge(q0, q1, label="是", src_side="bottom", tgt_side="top")

    # q1: 是(FEC纠错前误码率高=光层劣化)->记录(左通道 x=60) ; 否->q2
    p.add_edge(q1, a_rec, label="是\nFEC=光层劣化", src_side="left", tgt_side="left", points=[(60, 400), (60, 663)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")

    # q2: 是(高阶误码引发低阶,抑制链溯源)->记录(右入) ; 否(客户层/包层误码,原发已明确)->记录(顶入)
    p.add_edge(q2, a_rec, label="是\n高阶误码溯源", src_side="right", tgt_side="right",
               points=[(560, 530), (560, 642)])
    p.add_edge(q2, a_rec, label="否\n客户层误码", src_side="bottom", tgt_side="top")

    p.add_edge(a_rec, ret_yes, src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页3: 分层定位与分发(私有子流程) — 硬编码误码劣化告警(§七 P3 清单)
# 逐层判断(是->该层代表告警流程 ; 否->下一层), 每层右侧列出该层全部误码告警流程跳转。
# 与 intr_locate 数据驱动不同: 误码劣化告警是 LAYER_OF 全集的子集, 这里只列 §七 P3 劣化类,
# 避免把帧同步/伴随类告警带进来。光层根因(光功率余量/色散)复用公共页。
# ============================================================
def build_errdeg_locate():
    p = Page("errdeg_locate")
    p.add_title("分层定位与分发", x=245, y=19, w=660)
    p.add_note("子流程: 先定段(用告警上下游方向定位误码源), 再逐层定位误码所在层(是→进入该层告警处理流程), 否→下一层。\n"
               "每层右侧列出该层【全部】误码劣化告警流程(点击直接进入); §七 P3 清单: FEC/SM/PM/TCMi/RS·MS/客户包以太网/光监控·激光器。\n"
               "光层根因(光功率余量/色散/非线性)复用公共-光功率/线路页; 各分发流程为终态(误码消除/联系售后); 全部层均否→返回总入口抢通",
               x=60, y=54, w=1060, h=58)

    start = p.add_node("进入本子流程\n(原发劣化告警已识别)", STYLE_START, x=80, y=130, w=240, h=42)
    a_seg = p.add_node("定段: 用告警上下游方向\n定位误码源(本端/对端, 线路盘/支路侧)",
                       STYLE_ACTION, x=50, y=196, w=300, h=55)
    p.add_edge(start, a_seg, src_side="bottom", tgt_side="top")

    # 误码劣化层 -> 分发目标(复用已有误码告警流程 + 公共-光功率/线路页)
    SEGS = [
        ("FEC纠错层误码?\n(纠错前/后误码超门限)", [
            ("FEC_D_SD", "fecdsd_main"), ("FEC_C_SD", "feccsd_main"),
        ]),
        ("SM段(OTU)误码?\n(SM_BIP8 / SM_BEI)", [
            ("SM_BIP8_SD", "smbip_main"), ("SM_BEI_SD", "smbeisd_main"),
            ("SM_BEI_ES_LIMIT", "smbei_main"),
        ]),
        ("PM/TCMi段(ODU)误码?", [
            ("PM_BIP8_SD", "pmbip_main"), ("PM_BEI_SD", "pmbeisd_main"),
            ("TCMi_BIP8_SD", "tcbip_main"), ("TCMi_BEI_SD", "tcbei_main"),
        ]),
        ("SDH段误码?\n(RS/MS SD·EXC·LIMIT)", [
            ("RS_SD", "rssd_main"), ("RS_LIMIT", "rslimit_main"),
            ("MS_EXC", "msexc_main"), ("MS_LIMIT", "mslimit_main"), ("MS_SD", "mssd_main"),
        ]),
        ("客户/包/以太网层误码?\n(GFP/PCS/PACKET/CRC)", [
            ("GFP_LFD", "glfd_main"), ("GFP_SD", "gsd_main"), ("PACKET_SD", "pktsd_main"),
            ("PCS_BIP8_SD", "pcsbip_main"), ("PCS_HI_BER", "pcsber_main"),
            ("PK_LOS", "pklos_main"), ("CRC_PACKET_LIMIT", "crclim_main"),
            ("LINK_CRC_LIMIT", "lclim_main"), ("CRC_ERR", "crcerr_main"),
        ]),
        ("光监控/激光器劣化?\n(OSC_BER / LASER_SD)", [
            ("OSC_BER", "osc_main"), ("LASER_SD", "lsd_main"),
        ]),
        ("光层根因?\n(光功率余量/色散/非线性)", [
            ("光功率检查(IOP)", "pub_opwr"), ("光路质量定位\n(逐盘光功率/环回/OSNR)", "pub_opthq"),
            ("线路故障排查(色散/DCM)", "pub_linefault"),
        ]),
    ]

    QX, QW, QH = 75, 250, 80
    CX0, CW, CH, PER_ROW, CGAP = 355, 155, 42, 4, 6
    Y = 276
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

    ret = p.add_node("全部层均否 / 未消除\n返回总入口(抢通)", STYLE_JUMP, x=60, y=Y+35, w=280, h=55, link="errdeg_main")
    p.add_edge(q_prev, ret, label="否", src_side="bottom", tgt_side="top")
    p.return_node = (920, Y + 35)   # 自动返回节点(返回告警索引-字母序)
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("errdeg_main", "误码/性能劣化排查-总入口", build_errdeg_main),
    ("errdeg_denoise", "误码/性能劣化排查-告警收集与降噪", build_errdeg_denoise),
    ("errdeg_locate", "误码/性能劣化排查-分层定位与分发", build_errdeg_locate),
]
INDEX_ENTRIES = [
    ('误码/性能劣化排查\n(3 子页面)', "errdeg_main", "left"),
]
