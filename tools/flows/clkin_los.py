# -*- coding: utf-8 -*-
"""
flows/clkin_los.py — CLKIN_LOS 告警(输入时钟丢失)处理流程。源: 02-告警处理/CLKIN_LOS.md (章节 6.26, p171)。

CLKIN_LOS 表示机盘未收到 CCU 盘输入的 8K 锁定时钟, 主备时钟信号均中断, 业务会维持
短时间后中断。原文处理步骤在「定位」后按「多块机盘 / 单块机盘」分流, 每路均为
「更换 → 回检消除? → 否则判定槽位故障 → 再更换」的硬件升级, 末尾兜底「仍存在 → 售后」:
  1. 进入网管定位网元/机盘/线路号
  2. 多块机盘均出现 -> CCU 盘故障(换 CCU 盘) / CCU 槽位故障(换 CCU 盘未解决 -> 换子框)
  3. 单块机盘出现 -> 告警机盘故障(换机盘到另一槽位) / 告警机盘槽位故障(换机盘)
  4. 告警仍存在 -> 联系烽火通信售后
另据「可能原因」: 主备时钟源切换瞬态告警会很快消失, 列为前置预检(正常无需处理)。
两路硬件分支无独立职责边界、均简短, 故采用单页主流程(主列=单块机盘分支, 右列 detour=多块
机盘 CCU 分支), 两路各自「换盘成功 -> 直达 end_ok」「换盘未解决 -> 换槽位级硬件 -> 汇入
q_done 全局结果判断」, 收敛几何参照 link_down.py(build_ld_main) 的三通道入 end_ok 手法。
key 前缀 clkin(单页 clkin_main)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_clkin_main():
    p = Page("clkin_main")
    p.add_title("CLKIN_LOS 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("输入时钟丢失(主备 CCU 8K 时钟均中断), 业务维持短时间后中断 | 源: 02-告警处理/CLKIN_LOS.md p171\n"
               "定位 -> 瞬态预检 -> 按多块/单块机盘分流硬件更换(换盘->回检->否则换槽位级硬件) -> 仍存在联系售后",
               x=120, y=52, w=920, h=36)

    CX = 430   # 主列(单块机盘分支)
    RX = 740   # 右列 detour(多块机盘/CCU 分支)

    start = p.add_node("收到 CLKIN_LOS 告警\n(输入时钟丢失)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/线路号", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    # 前置预检: 瞬态告警(主备时钟源切换)-> 正常无需处理
    q_transient = p.add_node("告警是否瞬时\n出现后很快消失?", STYLE_DECISION, x=CX-130, y=255, w=260, h=90)
    end_normal = p.add_node("正常现象\n(主备时钟源切换)\n无需处理", STYLE_END_OK, x=RX-110, y=270, w=220, h=60)

    # 分流: 多块机盘(右列 CCU 分支) / 单块机盘(主列分支)
    q_multi = p.add_node("是否多块机盘\n均出现该告警?", STYLE_DECISION, x=CX-130, y=390, w=260, h=90)

    # ---- 主列: 单块机盘分支(步骤3) ----
    a_board = p.add_node("更换告警机盘\n到另一槽位", STYLE_ACTION, x=CX-130, y=530, w=260, h=55)
    q_board = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=CX-130, y=615, w=260, h=90)
    a_slot_fix = p.add_node("判定该槽位故障\n更换机盘", STYLE_ACTION, x=CX-130, y=735, w=260, h=65)

    # ---- 右列 detour: 多块机盘/CCU 分支(步骤2) ----
    a_ccu = p.add_node("更换 CCU 盘", STYLE_ACTION, x=RX-120, y=402.5, w=240, h=65)
    q_ccu = p.add_node("更换CCU盘后\n告警消除?", STYLE_DECISION, x=RX-120, y=625, w=240, h=90)
    a_subrack = p.add_node("判定CCU槽位故障\n更换子框", STYLE_ACTION, x=RX-120, y=745, w=240, h=65)

    # ---- 全局结果判断(步骤4 兜底前) ----
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-130, y=860, w=260, h=90)

    # ---- 结束节点 ----
    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=310, y=1010, w=240, h=60)
    end_b  = p.add_node("告警仍存在\n联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=640, y=875, w=240, h=60)

    # ============ 边 ============
    # 主列定位链
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_transient, src_side="bottom", tgt_side="top")
    # 瞬态预检: 是(右出)->正常结束; 否(下出)->分流
    p.add_edge(q_transient, end_normal, label="是(瞬态)", src_side="right", tgt_side="left")
    p.add_edge(q_transient, q_multi, label="否", src_side="bottom", tgt_side="top")

    # 分流: 是(多块,右出)->右列 CCU 分支; 否(单块,下出)->主列分支
    p.add_edge(q_multi, a_ccu, label="是(多块)", src_side="right", tgt_side="left")
    p.add_edge(q_multi, a_board, label="否(单块)", src_side="bottom", tgt_side="top")

    # 主列(单块)分支: 换机盘到另一槽位 -> 回检; 否(槽位故障)->换机盘 -> 全局判断
    p.add_edge(a_board, q_board, src_side="bottom", tgt_side="top")
    p.add_edge(q_board, a_slot_fix, label="否", src_side="bottom", tgt_side="top")
    # 换盘成功(是)->直达 end_ok: 走主列左外侧 x=270 通道下行, 入 end_ok 左侧(与 q_done 是->end_ok 顶入互斥)
    p.add_edge(q_board, end_ok, label="是", src_side="left", tgt_side="left",
               points=[(270, 660), (270, 1040)])
    # 换机盘(槽位级)后 -> 全局结果判断
    p.add_edge(a_slot_fix, q_done, src_side="bottom", tgt_side="top")

    # 右列(CCU)分支: 换CCU盘 -> 回检; 否(槽位故障)->换子框 -> 全局判断
    p.add_edge(a_ccu, q_ccu, src_side="bottom", tgt_side="top")
    p.add_edge(q_ccu, a_subrack, label="否", src_side="bottom", tgt_side="top")
    # 换CCU盘成功(是)->直达 end_ok: 走右列右外侧 x=890 通道下行, 入 end_ok 右侧
    p.add_edge(q_ccu, end_ok, label="是", src_side="right", tgt_side="right",
               points=[(890, 670), (890, 1040)])
    # 换子框(槽位级)后 -> 入 q_done 右侧
    p.add_edge(a_subrack, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")

    # 全局结果判断: 是(b_left 底出)->end_ok 顶入; 否(b_right 底出)->售后
    # 两条底出用 b_left/b_right 错位(exitX 0.2/0.8 互斥, 避免方向冲突)
    p.add_edge(q_done, end_ok, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_done, end_b, label="否(仍存在)", src_side="right", tgt_side="left")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("clkin_main", "CLKIN_LOS-主流程", build_clkin_main),
]
INDEX_ENTRIES = [
    ('CLKIN_LOS 告警\n(1 页面)', "clkin_main", "left"),
]
