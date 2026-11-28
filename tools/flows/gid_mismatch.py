# -*- coding: utf-8 -*-
"""
flows/gid_mismatch.py — GID_MISMATCH 告警(机盘GID不匹配)处理流程。源: 02-告警处理/GID_MISMATCH.md (章节 6.87, p239)。

GID_MISMATCH 为机盘GID不匹配告警: 机盘插入子框后自动获取槽位地址并上报网管,
当获取的槽位地址与实际物理插盘槽位地址不一致时机盘上报, 紧急告警, 对告警机盘下发业务会失败。
可能原因: 机盘软件升级后重新上电闪现(过会自行消失, 无影响) / 机盘与背板接触不良。
原文处理步骤为纯线性、无分流、无光功率测量、无引用子流程,
故采用单页主流程(参照 fail.py / laser_tf.py 的线性汇聚几何):
  1. 进入网管查看告警, 确认产生告警的网元、机盘和定位信息
  2. 确认告警机盘所在物理槽位, 检查机盘与背板接触并重新拔插告警机盘
  3. 重新拔插后告警仍存在? 否->告警消除业务恢复结束; 是->联系烽火通信售后维护工程师
key 前缀 gidm(单页 gidm_main)。不引用公共页(无光功率测量步骤)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_gidm_main():
    p = Page("gidm_main")
    p.add_title("GID_MISMATCH 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("机盘GID不匹配(机盘获取槽位地址与实际物理插盘槽位不一致), 紧急告警, 对告警机盘下发业务失败 | 源: 02-告警处理/GID_MISMATCH.md p239\n"
               "定位 -> 确认物理槽位 -> 检查接触并重新拔插机盘 -> 判消除, 仍存在则联系售后", x=150, y=52, w=840, h=36)

    CX = 430
    start = p.add_node("收到 GID_MISMATCH 告警\n(机盘GID不匹配, 下发业务失败)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=170, w=260, h=55)
    s2 = p.add_node("确认告警机盘所在物理槽位\n(可用单盘自动发现核对网管显示槽位)", STYLE_ACTION, x=CX-140, y=255, w=280, h=55)
    a_board = p.add_node("检查机盘与背板接触\n并重新拔插告警机盘", STYLE_ACTION, x=CX-130, y=340, w=260, h=55)

    # 步骤3: 重新拔插后告警是否仍存在?
    q1 = p.add_node("重新拔插后\n告警仍存在?", STYLE_DECISION, x=CX-110, y=430, w=220, h=90)
    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=CX+210, y=445, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=560, w=210, h=60)

    # 原文提示(可能原因/含义的旁注, 无连线)
    warn1 = p.add_node("提示: 机盘软件升级后重新上电\n可能闪现该告警, 过会自行消失\n对系统无影响", STYLE_WARN, x=40, y=170, w=250, h=70)
    warn2 = p.add_node("提示: 网管显示槽位与实际物理\n槽位可能不一致; 手动添加机盘\n应以实际物理槽位添加, 否则\n误报 BOARD_MECH_ELEC_ABNOR", STYLE_WARN, x=40, y=370, w=250, h=90)

    # ---- 边(纯线性, 中线竖直, 无需 waypoint, 无遮挡) ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, s2, src_side="bottom", tgt_side="top")
    p.add_edge(s2, a_board, src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q1, src_side="bottom", tgt_side="top")
    # q1: 否(右出)->业务恢复; 是(下出)->售后
    p.add_edge(q1, end_ok, label="否", src_side="right", tgt_side="left")
    p.add_edge(q1, end_b, label="是", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("gidm_main", "GID_MISMATCH-主流程", build_gidm_main),
]
INDEX_ENTRIES = [
    ('GID_MISMATCH 告警\n(1 页面)', "gidm_main", "left"),
]
