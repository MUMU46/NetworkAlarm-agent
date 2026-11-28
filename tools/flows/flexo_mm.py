# -*- coding: utf-8 -*-
"""
flows/flexo_mm.py — FLEXO_GIDM / FLEXO_MM 告警(FlexO Group 标识/映射失配)处理流程。
源: 02-告警处理/FLEXO_GIDM.md (6.73, p216) 与 FLEXO_MM.md (6.74, p224)。

FLEXO_GIDM = FlexO Group ID 失配(本端发送 GID 与接收 GID 不一致); FLEXO_MM = FlexO
MAP 失配(本端 MAP/IID 与接收不一致, 或 Group 内 IID 不唯一)。B08 新增, 提示/主要告警,
业务不通。属 FlexO 层配置不匹配族(同质于 GID_MISMATCH/CFG_MISMATCH)。两者处理同质,
合并单页线性主流程(参照 gid_mismatch.py), 差异(MM 多 IID 唯一性检查)以独立 action 体现:
  共有: 定位 -> 核对本端发送 GID/IID 与接收值一致(否->修改 GId/PID, MAP 自动更新)
  仅 MM: -> 核对一个 FlexO Group 中发送 IID 唯一(否->改唯一值并两端一致)
  -> 判消除, 仍存在联系售后
key 前缀 flexomm(单页)。归 FlexO层。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_flexomm_main():
    p = Page("flexomm_main")
    p.return_node = (925, 705)
    p.add_title("FLEXO_GIDM / FLEXO_MM 告警处理 - 主流程", x=220, y=15, w=720)
    p.add_note("FLEXO_GIDM(提示) Group ID 失配 / FLEXO_MM(主要) MAP 失配 | 业务不通 | 源: FLEXO_GIDM.md p216 / FLEXO_MM.md p224\n"
               "配置类: 定位 -> 核对发送 GID/IID 与接收值一致(否->改 GId/PID, MAP 自动更新) -> (仅MM)核对 Group 内 IID 唯一(否->改唯一) -> 售后",
               x=80, y=52, w=980, h=48)

    CX = 430
    start = p.add_node("收到 FLEXO_GIDM / FLEXO_MM 告警\n(FlexO Group 标识/映射失配\n业务不通)", STYLE_START, x=CX-170, y=116, w=340, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=216, w=260, h=55)

    # 共有: 核对 GID/IID 一致性
    a_id = p.add_node("核对本端发送 GID/IID 与接收 GID/IID 是否一致\n不一致则修改配置(GIDM: FlexO Group 设置 GId;\nMM: 端口信息设置物理标志 PID, MAP 自动更新)",
                      STYLE_ACTION, x=CX-180, y=301, w=360, h=80)
    # 仅 FLEXO_MM: Group 内 IID 唯一性
    a_uniq = p.add_node("(仅 FLEXO_MM) 核对一个 FlexO Group 中发送 IID 是否唯一\n不唯一则修改本端和对端 IID 为唯一值并两端一致",
                        STYLE_ACTION, x=CX-170, y=416, w=340, h=70)

    # 判消除
    q_done = p.add_node("告警\n是否消除?", STYLE_DECISION, x=CX-110, y=521, w=220, h=80)
    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=CX+220, y=531, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=651, w=210, h=60)

    # ---- 边(纯线性) ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, a_id, src_side="bottom", tgt_side="top")
    p.add_edge(a_id, a_uniq, src_side="bottom", tgt_side="top")
    p.add_edge(a_uniq, q_done, src_side="bottom", tgt_side="top")
    # q_done: 是(右)->end_ok; 否(下)->售后
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("flexomm_main", "FLEXO_GIDM/MM-主流程", build_flexomm_main),
]
INDEX_ENTRIES = [
    ('FLEXO_GIDM/MM 告警\n(1 页面)', "flexomm_main", "left"),
]
