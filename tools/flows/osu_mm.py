# -*- coding: utf-8 -*-
"""
flows/osu_mm.py — OSU_TPNM / OSU_FTM 告警(OSU 通道 TPN/帧类型不匹配)处理流程。
源: 02-告警处理/OSU_TPNM.md (6.190, p367) 与 OSU_FTM.md (6.186, p362)。

OSU_TPNM = OSU TPN 不匹配(主要, 业务中断); OSU_FTM = OSU 帧类型不匹配(主要, 业务可能中断)。
B08 新增, 属 OSU 层配置不匹配族, 两者处理同质, 合并单页线性主流程(参照 gid_mismatch.py):
  共有: 定位 -> 检查业务配置(错误->改) -> 检查高阶通道交叉/光纤连接(TPNM)或映射模式/OSU帧类型(FTM)(错误->改)
  仅 FTM: -> 判消除(否->换光模块 -> 判消除(否->换机盘))
  -> 售后
key 前缀 osumm(单页)。归 OSU层。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_osumm_main():
    p = Page("osumm_main")
    p.return_node = (925, 975)
    p.add_title("OSU_BWM / OSU_TPNM / OSU_FTM 告警处理 - 主流程", x=180, y=15, w=800)
    p.add_note("OSU_BWM(带宽C值不匹配) OSU_TPNM(主要,业务中断,TPN不匹配) OSU_FTM(主要,业务可能中断,帧类型不匹配) | 源 p358/p362/p367\n"
               "配置类: 定位 -> [BWM]核对两端带宽配置 / [FTM/TPNM]检查业务配置 -> 交叉/光纤或映射/帧类型 -> 判消除;\n"
               "硬件更换仅 FTM 有; TPNM/BWM 配置修正后仍存在直接售后 (2026-08-30 结构补全: BWM 变体整支 + 变体分流兜底)",
               x=80, y=52, w=980, h=62)

    CX = 430
    start = p.add_node("收到 OSU_BWM / OSU_TPNM / OSU_FTM 告警\n(OSU 通道配置失配\n业务不通或中断)", STYLE_START, x=CX-170, y=130, w=340, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=230, w=260, h=55)

    # BWM 变体入口分流 (2026-08-30 补: 此前 BWM 整支缺失, SOP 4-1 仅 SOP 侧承载)
    q_bwm = p.add_node("告警变体为 OSU_BWM?\n(带宽 C 值不匹配)", STYLE_DECISION, x=CX-110, y=315, w=220, h=80)
    a_bwm = p.add_node("查询关联业务定位 OSU 通道\n核对通道两端带宽配置(C 值)\n不一致则配置为一致", STYLE_ACTION,
                       x=55, y=450, w=235, h=85)

    # FTM/TPNM 共有: 业务配置 + 交叉光纤/映射帧类型
    a_cfg = p.add_node("检查业务配置是否错误\n错误则修改业务配置", STYLE_ACTION, x=CX-140, y=430, w=280, h=60)
    a_xconn = p.add_node("检查高阶通道交叉/光纤连接(TPNM)\n或映射模式/OSU帧类型配置(FTM)\n错误则修改交叉连接/光纤/配置", STYLE_ACTION,
                         x=CX-170, y=525, w=340, h=80)

    q1 = p.add_node("告警\n是否消除?", STYLE_DECISION, x=CX-110, y=640, w=220, h=80)
    # 变体分流兜底 (2026-08-30 补): 硬件更换仅 FTM 有, TPNM/BWM 修正后仍存在直接售后
    q_var = p.add_node("变体为 OSU_FTM?\n(TPNM/BWM 无硬件更换步骤)", STYLE_DECISION, x=CX-120, y=765, w=240, h=85)
    a_opt = p.add_node("更换本端或对端机盘\n光模块 (FTM)", STYLE_ACTION, x=CX-130, y=895, w=260, h=55)
    q2 = p.add_node("换光模块后\n告警消除? (FTM)", STYLE_DECISION, x=CX-130, y=985, w=260, h=80)
    a_board = p.add_node("更换本端或对端机盘 (FTM)", STYLE_ACTION, x=CX-130, y=1110, w=260, h=55)

    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=CX+230, y=650, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=1225, w=210, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_bwm, src_side="bottom", tgt_side="top")
    # q_bwm: 否(下)->FTM/TPNM 配置排查; 是(左)->BWM 带宽核对
    p.add_edge(q_bwm, a_cfg, label="否(FTM/TPNM)", src_side="bottom", tgt_side="top")
    p.add_edge(q_bwm, a_bwm, label="是", src_side="left", tgt_side="top", points=[(172, 355)])
    # BWM 处理完汇入 q1 回检
    p.add_edge(a_bwm, q1, src_side="bottom", tgt_side="left", points=[(172, 680)])
    p.add_edge(a_cfg, a_xconn, src_side="bottom", tgt_side="top")
    p.add_edge(a_xconn, q1, src_side="bottom", tgt_side="top")
    # q1: 是(右)->end_ok; 否(下)->变体分流
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q1, q_var, label="否", src_side="bottom", tgt_side="top")
    # q_var: 是(FTM)->换光模块尾段; 否(TPNM/BWM)->直接售后
    p.add_edge(q_var, a_opt, label="是(FTM)", src_side="bottom", tgt_side="top")
    p.add_edge(q_var, end_b, label="否(TPNM/BWM)", src_side="right", tgt_side="right",
               points=[(615, 807), (615, 1255)])
    p.add_edge(a_opt, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="bottom", points=[(880, 1025), (880, 740)])
    p.add_edge(q2, a_board, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_board, end_b, src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("osumm_main", "OSU_TPNM/FTM-主流程", build_osumm_main),
]
INDEX_ENTRIES = [
    ('OSU 配置失配族\n(BWM/TPNM/FTM)\n(1 页面)', "osumm_main", "left"),
]
