# -*- coding: utf-8 -*-
"""
flows/pm_signal.py — PM 层维护信号族告警处理流程。源: 02-告警处理/PM_AIS.md /
PM_OCI.md / PM_LCK.md / PM_SSF.md / PM_TIM.md。

PM_AIS(PM层告警指示)/PM_OCI(开放连接)/PM_LCK(锁定)/PM_SSF(服务信号失效)/
PM_TIM(踪迹标识失配) 为 ODUk PM 层维护信号告警, 2026-08-21 前无独立流程页
(gfp_lfd/loc 以 action 承载), 本模块补齐并互挂跳转(引用展开):
  - PM_AIS: 客户侧上报分流 -> 客户端设备处理; 非客户侧逆业务流查上游
    ODU 层 PM_TIM 等告警(跳 PM_TIM-主流程, 处理后回检)
  - PM_OCI: 客户侧 -> 对端交叉配置 -> 上游 OTN_LOF/OTU_LOF(跳 OTU_LOF-主流程)
    -> 上游站点 PM_OCI(定位触发站点后按本流程重查, 自页跳转)
  - PM_LCK: 对端插入配置取消 -> 上游站点传播链(自页跳转)
  - PM_SSF: 定位首个产生站点 -> 该站 PM_AIS/PM_OCI/PM_LCK 优先处理(三跳转+回检)
  - PM_TIM: TTI 配置(表6-14) -> 光纤连接 -> 交叉配置
每页单链排查: 判断+处理+回检回环边, 仍存在联系售后; 与笔记步骤一一对应, 不压缩。
key 前缀: pmais/pmoci/pmlck/pmssf/pmtim (各 _main)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)

_QX, _AX, _Y0, _DY = 200, 560, 100, 115
_HEAD = 120  # start+s1 两节点占位后, 判断链首行相对 _Y0 的偏移


def _head(p, alarm_cn, code):
    start = p.add_node(f"收到 {code} 告警\n({alarm_cn})", STYLE_START, x=_QX - 20, y=_Y0, w=240, h=40)
    s1 = p.add_node(f"进入网管查看 {code} 告警\n确认网元/机盘/定位信息", STYLE_ACTION,
                    x=_QX - 20, y=_Y0 + 50, w=240, h=50)
    return start, s1


def _tail(p, n_rows):
    """页尾: 上述排查后仍存在? 是->售后(右) / 否->结束(下)。返回 (q_end, end_ok)。"""
    qy = _Y0 + _HEAD + n_rows * _DY + 30
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=_QX, y=qy, w=200, h=75)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=_AX, y=qy + 5, w=210, h=60)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=_QX, y=qy + 105, w=180, h=55)
    p.add_edge(q_end, end_b, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="bottom", tgt_side="top")
    return q_end, end_ok


def _ok_edge(p, src, end_ok, src_cy):
    """中途「已消除」直达结束: 左通道 x=_QX-90 下行入 end_ok 左沿。"""
    p.add_edge(src, end_ok, label="是,已消除", src_side="left", tgt_side="left",
               points=[(_QX - 90, src_cy)])


def _chain(p, checks):
    """串行排查链(从 _Y0+_HEAD 起): 每项 (问题, 处理, 极性)。极性 True=问题式
    (是->处理), False=正常式(否->处理, 如「TTI 正确?」)。返回 (q_ids, a_ids)。"""
    q_ids, a_ids = [], []
    for i, (qtxt, atxt, _p) in enumerate(checks):
        qy = _Y0 + _HEAD + i * _DY
        q_ids.append(p.add_node(qtxt, STYLE_DECISION, x=_QX, y=qy, w=210, h=80))
        a_ids.append(p.add_node(atxt, STYLE_ACTION, x=_AX, y=qy + 5, w=230, h=70))
    for i, (_q, _a, problem) in enumerate(checks):
        qy = _Y0 + _HEAD + i * _DY
        lbl_fix = "是" if problem else "否"
        lbl_pass = "否" if problem else "是"
        p.add_edge(q_ids[i], a_ids[i], label=lbl_fix, src_side="right", tgt_side="left")
        p.add_edge(a_ids[i], q_ids[i], src_side="top", tgt_side="right",
                   points=[(_AX + 115, qy - 3), (_QX + 210, qy - 3)])
        if i + 1 < len(checks):
            p.add_edge(q_ids[i], q_ids[i + 1], label=lbl_pass, src_side="bottom", tgt_side="top")
    return q_ids, a_ids


def build_pmais_main():
    p = Page("pmais_main")
    p.add_title("PM_AIS - 主流程", x=350, y=15, w=500)
    p.add_note("PM 层告警指示(ODUk PM AIS) | 源: 02-告警处理/PM_AIS.md\n"
               "客户侧上报 -> 检查客户端设备输入信号; 线路盘背板侧/面板侧/支路盘背板口检测到 -> "
               "逆业务流查上游 ODU 层 PM_TIM 等告警, 优先处理后回检",
               x=150, y=52, w=900, h=48)
    start, s1 = _head(p, "PM 层告警指示", "PM_AIS")
    q_ids, _a = _chain(p, [
        ("该告警由\n客户侧上报?",
         "检查客户侧设备输入信号\n是否包含 PM_AIS 信号\n对客户端设备进行处理", True),
    ])
    q2y = _Y0 + _HEAD + _DY
    q2 = p.add_node("逆业务流: 上游机盘 ODU 层\n有 PM_TIM 等告警?", STYLE_DECISION, x=_QX, y=q2y, w=230, h=80)
    j_tim = p.add_node("PM_TIM-主流程\n(优先处理上游告警)", STYLE_JUMP, x=_AX, y=q2y + 5, w=220, h=70, link="pmtim_main")
    q2b = p.add_node("上游告警处理后\nPM_AIS 消除?", STYLE_DECISION, x=_QX, y=q2y + 125, w=200, h=70)
    q_end, end_ok = _tail(p, n_rows=3)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_ids[0], src_side="bottom", tgt_side="top")
    p.add_edge(q_ids[0], q2, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q2, j_tim, label="是", src_side="right", tgt_side="left")
    p.add_edge(j_tim, q2b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0.5;", points=[(_AX + 110, q2y + 100)])
    # q2 否(上游无根因) -> 回 4-A 复查客户侧 (SOP 4-B 判断标准; 2026-08-30 补, 此前直落回检兜底)
    p.add_edge(q2, q_ids[0], label="否,无根因", anchors="exitX=0;exitY=0.5;entryX=0;entryY=0.5;",
               points=[(_QX - 70, q2y + 40), (_QX - 70, q2y - _DY + 40)])
    p.add_edge(q2b, q_end, label="否,仍存在", src_side="bottom", tgt_side="top")
    _ok_edge(p, q2b, end_ok, q2y + 160)
    return p


def build_pmoci_main():
    p = Page("pmoci_main")
    p.add_title("PM_OCI - 主流程", x=350, y=15, w=500)
    p.add_note("PM 层开放连接(ODUk OCI) | 源: 02-告警处理/PM_OCI.md\n"
               "客户侧上报 -> 客户端设备处理; 对端无交叉配置/配置错误 -> 正确交叉配置; "
               "上游发送端 OTN_LOF/OTU_LOF -> 跳 OTU_LOF-主流程; 上游站点 PM_OCI -> 定位触发站点重查",
               x=150, y=52, w=900, h=48)
    start, s1 = _head(p, "PM 层开放连接", "PM_OCI")
    q_ids, _a = _chain(p, [
        ("该告警由\n客户侧上报?",
         "检查支路盘客户侧设备输入信号\n是否包含 PM_OCI 信号\n对客户端设备进行处理", True),
        ("对端对应业务机盘\n无交叉配置或配置错误?", "正确进行交叉配置", True),
    ])
    q3y = _Y0 + _HEAD + 2 * _DY
    q3 = p.add_node("上游发送端站点有\nOTN_LOF/OTU_LOF 等告警?", STYLE_DECISION, x=_QX, y=q3y, w=230, h=80)
    j_otu = p.add_node("OTU_LOF-主流程\n(处理上游帧丢失)", STYLE_JUMP, x=_AX, y=q3y + 5, w=220, h=70, link="otu_main")
    q3b = p.add_node("上游告警处理后\nPM_OCI 消除?", STYLE_DECISION, x=_QX, y=q3y + 125, w=200, h=70)
    q4y = q3y + 250
    q4 = p.add_node("上游站点\n有 PM_OCI 告警?", STYLE_DECISION, x=_QX, y=q4y, w=200, h=75)
    j_self = p.add_node("按业务流向定位触发站点\n按本流程(步骤1-4)重新排查", STYLE_JUMP, x=_AX, y=q4y + 3, w=230, h=70, link="pmoci_main")
    q_end, end_ok = _tail(p, n_rows=5)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_ids[0], src_side="bottom", tgt_side="top")
    p.add_edge(q_ids[1], q3, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q3, j_otu, label="是", src_side="right", tgt_side="left")
    p.add_edge(j_otu, q3b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0.5;", points=[(_AX + 110, q3y + 100)])
    p.add_edge(q3, q3b, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q3b, q4, label="否,仍存在", src_side="bottom", tgt_side="top")
    p.add_edge(q4, j_self, label="是", src_side="right", tgt_side="left")
    p.add_edge(q4, q_end, label="否", src_side="bottom", tgt_side="top")
    _ok_edge(p, q3b, end_ok, q3y + 160)
    return p


def build_pmlck_main():
    p = Page("pmlck_main")
    p.add_title("PM_LCK - 主流程", x=350, y=15, w=500)
    p.add_note("PM 层锁定(ODUk LCK) | 源: 02-告警处理/PM_LCK.md\n"
               "对端业务机盘配置了插入 PM_LCK -> 取消该配置; 上游站点 PM_LCK -> 定位触发站点按本流程重查",
               x=150, y=52, w=900, h=48)
    start, s1 = _head(p, "PM 层锁定", "PM_LCK")
    q_ids, _a = _chain(p, [
        ("对端相应业务机盘\n配置了插入 PM_LCK?", "取消该插入配置", True),
    ])
    q2y = _Y0 + _HEAD + _DY
    q2 = p.add_node("上游站点\n有 PM_LCK 告警?", STYLE_DECISION, x=_QX, y=q2y, w=200, h=75)
    j_self = p.add_node("按业务流向定位触发站点\n按本流程(步骤1-2)重新排查", STYLE_JUMP, x=_AX, y=q2y + 3, w=230, h=70, link="pmlck_main")
    q_end, _end_ok = _tail(p, n_rows=2)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_ids[0], src_side="bottom", tgt_side="top")
    p.add_edge(q_ids[0], q2, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q2, j_self, label="是", src_side="right", tgt_side="left")
    p.add_edge(q2, q_end, label="否", src_side="bottom", tgt_side="top")
    return p


def build_pmssf_main():
    p = Page("pmssf_main")
    p.add_title("PM_SSF - 主流程", x=350, y=15, w=500)
    p.add_note("PM 层服务信号失效(ODUk SSF) | 源: 02-告警处理/PM_SSF.md\n"
               "SSF 由上游维护信号传导触发: 定位第一个产生站点后, 该站存在 PM_AIS/PM_OCI/PM_LCK\n"
               "则优先处理相应告警(跳各自流程), 处理后回检 PM_SSF",
               x=150, y=52, w=900, h=48)
    start = p.add_node("收到 PM_SSF 告警\n(PM 层服务信号失效)", STYLE_START, x=_QX - 20, y=_Y0, w=240, h=40)
    s1 = p.add_node("网管查看告警\n确定网元/机盘/定位信息", STYLE_ACTION, x=_QX - 20, y=_Y0 + 50, w=240, h=50)
    s2 = p.add_node("根据业务流向\n定位第一个产生此告警的站点", STYLE_ACTION, x=_QX - 20, y=_Y0 + 110, w=240, h=50)

    q1y = _Y0 + 180
    q1 = p.add_node("该站点存在 PM_AIS/\nPM_OCI/PM_LCK 告警?", STYLE_DECISION, x=_QX, y=q1y, w=230, h=80)
    # 三跳转横排 (引用展开): 出口/汇入均错位防穿越 (出口 exitX 0.2/0.65/0.9, 汇入顶 entryX 0.2/0.5/0.8)
    j1 = p.add_node("优先处理 PM_AIS\n(跳 PM_AIS-主流程)", STYLE_JUMP, x=_QX - 160, y=q1y + 130, w=200, h=55, link="pmais_main")
    j2 = p.add_node("优先处理 PM_OCI\n(跳 PM_OCI-主流程)", STYLE_JUMP, x=_QX + 90, y=q1y + 130, w=200, h=55, link="pmoci_main")
    j3 = p.add_node("优先处理 PM_LCK\n(跳 PM_LCK-主流程)", STYLE_JUMP, x=_QX + 340, y=q1y + 130, w=200, h=55, link="pmlck_main")
    q1b = p.add_node("优先告警处理后\nPM_SSF 消除?", STYLE_DECISION, x=_QX, y=q1y + 250, w=200, h=70)
    q_end, end_ok = _tail(p, n_rows=5)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, s2, src_side="bottom", tgt_side="top")
    p.add_edge(s2, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j1, label="有 PM_AIS", anchors="exitX=0.2;exitY=1;entryX=0.5;entryY=0;", points=[(_QX - 60, q1y + 95)])
    p.add_edge(q1, j2, label="有 PM_OCI", anchors="exitX=0.65;exitY=1;entryX=0.5;entryY=0;", points=[(_QX + 190, q1y + 105)])
    p.add_edge(q1, j3, label="有 PM_LCK", anchors="exitX=0.9;exitY=1;entryX=0.5;entryY=0;", points=[(_QX + 440, q1y + 115)])
    # 三跳转 -> q1b: 各自错层横入顶 (205/215/225 三层)
    p.add_edge(j1, q1b, anchors="exitX=0.5;exitY=1;entryX=0.2;entryY=0;", points=[(_QX + 40, q1y + 205)])
    p.add_edge(j2, q1b, anchors="exitX=0.5;exitY=1;entryX=0.5;entryY=0;", points=[(_QX + 100, q1y + 215)])
    p.add_edge(j3, q1b, anchors="exitX=0.5;exitY=1;entryX=0.8;entryY=0;", points=[(_QX + 160, q1y + 225)])
    p.add_edge(q1, q1b, label="均无", anchors="exitX=0;exitY=0.5;entryX=0;entryY=0.2;",
               points=[(20, q1y + 40), (20, q1y + 264)])
    p.add_edge(q1b, q_end, label="否,仍存在", src_side="bottom", tgt_side="top")
    _ok_edge(p, q1b, end_ok, q1y + 285)
    return p


def build_pmtim_main():
    p = Page("pmtim_main")
    p.add_title("PM_TIM - 主流程", x=350, y=15, w=500)
    p.add_note("PM 层踪迹标识失配(ODUk TIM) | 源: 02-告警处理/PM_TIM.md\n"
               "TTI 配置(按表6-14规则) -> PM 监测开销机盘间光纤连接 -> 交叉配置, 逐项处理回检",
               x=150, y=52, w=900, h=48)
    start, s1 = _head(p, "PM 层踪迹标识失配", "PM_TIM")
    q_ids, _a = _chain(p, [
        ("告警机盘网管配置的\nTTI 正确? (表6-14规则)", "按表6-14规则重新配置 TTI\n(具体操作参见《开通配置指南》)", False),
        ("建立 PM 监测开销的业务机盘\n之间光纤连接错误?", "重新连接光纤", True),
        ("告警机盘的\n交叉配置正确?", "修改交叉配置", False),
    ])
    q_end, _end_ok = _tail(p, n_rows=3)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_ids[0], src_side="bottom", tgt_side="top")
    p.add_edge(q_ids[2], q_end, label="是", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("pmais_main", "PM_AIS-主流程", build_pmais_main),
    ("pmoci_main", "PM_OCI-主流程", build_pmoci_main),
    ("pmlck_main", "PM_LCK-主流程", build_pmlck_main),
    ("pmssf_main", "PM_SSF-主流程", build_pmssf_main),
    ("pmtim_main", "PM_TIM-主流程", build_pmtim_main),
]
INDEX_ENTRIES = [
    ('PM_AIS 告警\n(1 页面)', "pmais_main", "left"),
    ('PM_OCI 告警\n(1 页面)', "pmoci_main", "left"),
    ('PM_LCK 告警\n(1 页面)', "pmlck_main", "left"),
    ('PM_SSF 告警\n(1 页面)', "pmssf_main", "left"),
    ('PM_TIM 告警\n(1 页面)', "pmtim_main", "left"),
]
