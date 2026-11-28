# -*- coding: utf-8 -*-
"""
flows/link_crc_limit.py — LINK_CRC_LIMIT 告警(链路CRC误码越限)处理流程。
源: 02-告警处理/LINK_CRC_LIMIT.md (章节 6.100, p252)。

LINK_CRC_LIMIT: 支、线路、交叉盘背板侧链路 CRC 误码超过门限阈值时上报,
提示级告警, 造成机盘业务不稳定或丢包。可能原因: 开关电或插拔单盘上电时
引起 / 单盘与背板连接故障。

原文处理步骤(4 步):
  1. 进入网管查看 LINK_CRC_LIMIT 告警, 确定产生告警的网元/机盘/相关信息
  2. 先清除当前网元性能, 观察15分钟再查看网管是否还会上报此告警,
     不再出现 -> 可能是单盘上电等未稳定时产生的告警(消除)
  3. 告警仍存在, 应是高速数据链路误码超出预定门限导致, 可拔插或更换
     出现告警的单盘; 若告警仍存在, 转下一步
  4. 子框背板可能存在问题, 联系烽火通信售后维护工程师

流程为纯单链: 定位 -> 清网元性能观察15分钟回检(上电未稳定) -> 拔插/更换
单盘回检 -> 子框背板问题联系售后, 无分流无子流程引用, 单页主流程即可承载
(参照 CRC_PACKET_LIMIT 单页形态)。key 前缀 lclim(主流程 lclim_main),
避免与 ll_/ld_/crclim 冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_lclim_main():
    p = Page("lclim_main")
    p.add_title("LINK_CRC_LIMIT 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("链路CRC误码越限告警(提示级) | 源: 02-告警处理/LINK_CRC_LIMIT.md p252 (章节 6.100)\n"
               "影响: 造成机盘业务不稳定或丢包 | 定位 -> 清除网元性能观察15分钟回检(单盘上电未稳定) -> 拔插/更换单盘回检 -> 子框背板问题联系售后",
               x=120, y=52, w=900, h=48)

    CX = 460
    start  = p.add_node("收到 LINK_CRC_LIMIT 告警\n(链路CRC误码越限, 提示级)", STYLE_START, x=345, y=120, w=220, h=45)
    s1     = p.add_node("进入网管查看告警\n确定产生告警的\n网元/机盘/相关信息", STYLE_ACTION, x=325, y=185, w=260, h=55)

    # 步骤2: 清除网元性能观察15分钟, 回检是否仍上报(单盘上电未稳定)
    a1     = p.add_node("清除当前网元性能\n观察15分钟\n再查看网管是否还会上报此告警", STYLE_ACTION, x=325, y=260, w=260, h=70)
    q1     = p.add_node("观察15分钟后\n告警是否仍上报?", STYLE_DECISION, x=355, y=359, w=200, h=85)

    # 步骤3: 高速数据链路误码超门限 -> 拔插/更换单盘, 回检
    a2     = p.add_node("高速数据链路误码超门限\n拔插或更换出现告警的单盘", STYLE_ACTION, x=325, y=470, w=260, h=70)
    q2     = p.add_node("拔插/更换单盘后\n告警仍存在?", STYLE_DECISION, x=355, y=565, w=200, h=85)

    # 结束节点: end_ok 右置(上电未稳定/换盘后消除共用); end_b 主列底部(子框背板问题->售后)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=720, y=371.5, w=170, h=60)
    end_b  = p.add_node("子框背板可能存在问题\n联系烽火通信售后维护工程师", STYLE_END_BAD, x=360, y=700, w=190, h=60)

    # ---- 边 ----
    # 主列下行: 定位 -> 清性能观察15分钟 -> 回检
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, a1, src_side="bottom", tgt_side="top")
    p.add_edge(a1, q1, src_side="bottom", tgt_side="top")
    # q1: 否(不再上报, 上电未稳定)->end_ok 底部(通道 x=755=end_ok 中线, 下方入);
    #     是(仍上报)->a2 主列下行
    p.add_edge(q1, end_ok, label="否\n(不再上报)", src_side="right", tgt_side="left")
    p.add_edge(q1, a2, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a2, q2, src_side="bottom", tgt_side="top")
    # q2: 否(换盘后消除)->end_ok 左侧(通道 x=635=end_ok 左外, 错开底部通道);
    #     是(仍存在, 子框背板问题)->end_b 主列直下
    p.add_edge(q2, end_ok, label="否\n(已消除)", src_side="right", tgt_side="bottom")
    p.add_edge(q2, end_b, label="是\n(仍存在)", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("lclim_main", "LINK_CRC_LIMIT-主流程", build_lclim_main),
]
INDEX_ENTRIES = [
    ('LINK_CRC_LIMIT 告警\n(1 页面)', "lclim_main", "left"),
]
