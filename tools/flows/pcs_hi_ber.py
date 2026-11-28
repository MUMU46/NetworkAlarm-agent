# -*- coding: utf-8 -*-
"""
flows/pcs_hi_ber.py — PCS_HI_BER 告警(PCS 误码过限)处理流程。
源: 02-告警处理/PCS_HI_BER.md (章节 6.206, p393)。

PCS_HI_BER: 以太网/GE 业务, PCS 层 block 误码率大于 10-4 时上报, 主要告警,
影响单盘正常工作, 可能原因为单盘故障。

原文处理步骤(3 步, 极简):
  1. 进入网管查看 PCS_HI_BER 告警, 确认网元/机盘/定位信息
  2. 更换单盘
  3. 仍存在 -> 联系烽火通信售后维护工程师

与 PCS_BIP8_SD 同属 PCS 层误码告警(后者为信号劣化门限, 前者为误码过限),
两者独立上报独立处理。单页主流程即可承载: 定位 -> 更换单盘(高危) -> 回检 ->
结束/售后, 不压缩判断/回检。
key 前缀 pcsber(主流程 pcsber_main), 避免与 pcsbip/pktsd 冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_WARN)


def build_pcsber_main():
    p = Page("pcsber_main")
    p.add_title("PCS_HI_BER 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("PCS 误码过限(PCS层 block 误码率大于 10-4 时上报), 主要告警, 影响单盘正常工作 | 源: 02-告警处理/PCS_HI_BER.md p393 (章节 6.206)\n定位 -> 更换单盘(高危) -> 回检; 仍存在联系售后; 与 PCS_BIP8_SD 同属 PCS 层误码告警, 独立处理",
               x=110, y=52, w=940, h=36)

    CX = 430
    start = p.add_node("收到 PCS_HI_BER 告警\n(PCS误码过限 block误码率>10-4)", STYLE_START, x=CX-130, y=110, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=195, w=260, h=60)
    a_chg = p.add_node("更换单盘", STYLE_ACTION, x=CX-130, y=285, w=260, h=65)
    q1 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=CX-110, y=380, w=220, h=85)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=670, y=500, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-110, y=500, w=220, h=60)
    warn = p.add_node("提示\nPCS_HI_BER 与 PCS_BIP8_SD 同属\nPCS 层误码告警(误码过限/信号劣化)\n可同时上报, 需分别处理", STYLE_WARN, x=CX+200, y=110, w=300, h=95)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, a_chg, src_side="bottom", tgt_side="top")
    p.add_edge(a_chg, q1, src_side="bottom", tgt_side="top")
    # q1: 是(右出, 经 x=620 通道上绕入 end_ok 顶); 否(下出)->end_b
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q1, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("pcsber_main", "PCS_HI_BER-主流程", build_pcsber_main),
]
INDEX_ENTRIES = [
    ('PCS_HI_BER 告警\n(1 页面)', "pcsber_main", "left"),
]
