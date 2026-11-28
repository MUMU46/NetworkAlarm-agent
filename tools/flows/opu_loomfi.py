# -*- coding: utf-8 -*-
"""
flows/opu_loomfi.py — OPU_LOOMFI 告警(OPU 复帧指示丢失)处理流程。
源: 02-告警处理/OPU_LOOMFI.md (章节 6.175, p343)。

OPU_LOOMFI 为 OPU 复帧定帧处理在 OOM 状态持续 3ms 时上报(B08 新增), 主要告警,
告警机盘对应业务中断。属 OPU 层帧同步类(同质于 OPU_MSIM), 原文处理步骤(7 步):
  1. 进入网管定位网元/机盘/定位信息
  2. 检查本端和对端机盘业务类型/时隙等配置是否一致; 不一致 -> 修改业务配置
  3. 检查输入光功率; 异常 -> 参照 IOP_LOW/IOP_HIGH 处理(复用公共-光功率检查 pub_opwr)
  4. 检查光纤线路(接头接触/连接器清洁/光缆完好); 不满足 -> 处理光纤
  5. 仍存在 -> 更换本端或对端机盘光模块
  6. 仍存在 -> 更换本端或对端机盘
  7. 仍存在 -> 联系售后
采用单页主流程(参照 opu_msim.py 的线性+detour 几何): 配置检查/光功率检查为右 detour,
换光模块/换机盘为主列回检链。key 前缀 opuloomfi(单页)。归 OPU层。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_opuloomfi_main():
    p = Page("opuloomfi_main")
    p.add_title("OPU_LOOMFI 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("主要告警 | OPU 复帧指示丢失(复帧定帧 OOM 持续 3ms) | 业务中断 | 源: 02-告警处理/OPU_LOOMFI.md p343\n"
               "定位 -> 核对两端配置 -> 查输入光功率(pub_opwr) -> 查光纤 -> 换光模块 -> 换机盘 -> 售后",
               x=110, y=52, w=940, h=40)

    CX = 430
    RX = 720   # 右侧 detour 通道
    start = p.add_node("收到 OPU_LOOMFI 告警\n(OPU 复帧指示丢失\n业务中断)", STYLE_START, x=CX-140, y=85, w=280, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=185, w=260, h=55)

    # 步骤2: 配置一致? (否->右 detour 改配置, 是->直下)
    q_cfg = p.add_node("本端与对端机盘\n业务类型/时隙配置一致?", STYLE_DECISION, x=CX-130, y=270, w=260, h=90)
    a_cfg = p.add_node("修改业务配置\n使两端配置一致", STYLE_ACTION, x=RX+10, y=283, w=210, h=65)

    # 步骤3: 输入光功率正常? (否->跳 pub_opwr, 是->直下)
    q_opwr = p.add_node("告警机盘\n输入光功率正常?", STYLE_DECISION, x=CX-130, y=400, w=260, h=90)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(过低/过高参照 IOP_LOW/HIGH)", STYLE_JUMP,
                        x=750, y=535, w=210, h=65, link="pub_opwr")

    # 步骤4: 检查光纤线路
    a_fiber = p.add_node("检查光纤线路\n(接头接触/连接器清洁/光缆完好)\n不满足则处理光纤问题", STYLE_ACTION, x=CX-150, y=530, w=300, h=75)

    # 步骤5: 换光模块 + 回检
    a_opt = p.add_node("更换本端或对端机盘\n光模块", STYLE_ACTION, x=CX-130, y=640, w=260, h=55)
    q1 = p.add_node("换光模块后\n告警消除?", STYLE_DECISION, x=CX-110, y=720, w=220, h=85)
    # 步骤6: 换机盘 + 回检
    a_board = p.add_node("更换本端或对端机盘", STYLE_ACTION, x=CX-130, y=840, w=260, h=55)
    q2 = p.add_node("换机盘后\n告警消除?", STYLE_DECISION, x=CX-110, y=920, w=220, h=85)

    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=RX+20, y=732, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=1050, w=210, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_cfg, src_side="bottom", tgt_side="top")
    # q_cfg: 否(右)->a_cfg; 是(下)->q_opwr
    p.add_edge(q_cfg, a_cfg, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_cfg, q_opwr, label="是", src_side="bottom", tgt_side="top")
    # a_cfg -> 回入主列 q_opwr 右侧(经 RX 通道下行, 不穿节点)
    p.add_edge(a_cfg, q_opwr, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")

    # q_opwr: 否(右)->j_opwr; 是(下)->a_fiber
    p.add_edge(q_opwr, j_opwr, label="否", src_side="right", tgt_side="top")
    p.add_edge(q_opwr, a_fiber, label="是", src_side="bottom", tgt_side="top")
    # j_opwr -> 回入主列 a_fiber 右侧(经 RX 通道下行)
    p.add_edge(j_opwr, a_fiber, src_side="left", tgt_side="right")

    # 主列链: a_fiber -> a_opt -> q1 -> a_board -> q2
    p.add_edge(a_fiber, a_opt, src_side="bottom", tgt_side="top")
    p.add_edge(a_opt, q1, src_side="bottom", tgt_side="top")
    # q1: 是(右)->end_ok; 否(下)->a_board
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q1, a_board, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q2, src_side="bottom", tgt_side="top")
    # q2: 是(右)->end_ok 底部(经 RX 上行); 否(下)->售后
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="bottom")
    p.add_edge(q2, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("opuloomfi_main", "OPU_LOOMFI-主流程", build_opuloomfi_main),
]
INDEX_ENTRIES = [
    ('OPU_LOOMFI 告警\n(1 页面)', "opuloomfi_main", "left"),
]
