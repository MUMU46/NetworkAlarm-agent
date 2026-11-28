# -*- coding: utf-8 -*-
"""
flows/pm_lom.py — PM_LOM / TCMi_LOM 告警(OSU 通道 PM/TCMi 复帧指示丢失)处理流程。
源: 02-告警处理/PM_LOM.md (章节 6.215, p407) 与 TCMi_LOM.md (章节 6.298, p510)。

PM_LOM = OSU PM 复帧指示丢失; TCMi_LOM = OSU TCMi(i=1~2) 复帧指示丢失(B08 新增,
由 B06 的 OSU_PM_LOM/OSU_TCMi_LOM 改名)。两者均为紧急告警, OSU 通道承载的业务中断,
复帧定帧 OOM 持续 3ms 上报。原文处理步骤完全相同(6 步):
  1. 进入网管定位网元/机盘/定位信息
  2. 检查本端线路盘输入光功率; 不正常 -> 处理光功率(复用 pub_opwr)
  3. 检查光纤线路(折弯半径>=38mm/接头接触/连接器清洁/光缆完好); 不满足 -> 处理光纤
  4. 检查本端支路盘/线路盘工作状态; 不正常 -> 处理本端盘故障
  5. 检查对端线路盘工作状态; 不正常 -> 处理对端盘故障
  6. 仍存在 -> 联系售后
两告警同质, 合并单页主流程(参照 opu_msim.py 的线性+detour)。key 前缀 pmlom。归 OSU层。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_pmlom_main():
    p = Page("pmlom_main")
    p.return_node = (925, 1025)
    p.add_title("PM_LOM / TCMi_LOM 告警处理 - 主流程", x=220, y=15, w=720)
    p.add_note("紧急告警 | OSU 通道 PM/TCMi 复帧指示丢失(复帧定帧 OOM 持续 3ms) | OSU 业务中断 | 源: PM_LOM.md p407 / TCMi_LOM.md p510 (两者步骤相同)\n"
               "定位 -> 查输入光功率(pub_opwr) -> 查光纤 -> 查本端盘状态 -> 查对端盘状态 -> 判消除, 仍存在联系售后",
               x=90, y=52, w=960, h=48)

    CX = 430
    RX = 720   # 右侧 detour/bypass 通道
    start = p.add_node("收到 PM_LOM / TCMi_LOM 告警\n(OSU PM/TCMi 复帧指示丢失\n业务中断)", STYLE_START, x=CX-160, y=110, w=320, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=210, w=260, h=55)

    # 步骤2: 输入光功率正常? (否->跳 pub_opwr)
    q_opwr = p.add_node("本端线路盘\n输入光功率及信噪比\n是否正常?", STYLE_DECISION, x=CX-130, y=295, w=260, h=90)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(过低/过高参照 IOP_LOW/HIGH)", STYLE_JUMP,
                        x=RX+10, y=308, w=210, h=65, link="pub_opwr")

    # 步骤3: 光纤线路满足要求? (否->处理光纤, 是->下)
    q_fiber = p.add_node("光纤线路满足要求?\n(折弯半径>=38mm/接头接触/\n连接器清洁/光缆完好)", STYLE_DECISION,
                         x=CX-150, y=425, w=300, h=100)
    a_fiber = p.add_node("处理光纤线路问题", STYLE_ACTION, x=RX+10, y=450, w=210, h=55)

    # 4-B 光缆本身损坏 -> 4-F 线路侧延伸排查
    j_line = p.add_node("公共子流程: 线路故障排查\n(光缆本身损坏)", STYLE_JUMP, x=30, y=440, w=240, h=55, link="pub_linefault")

    # 步骤4: 本端支路盘/线路盘工作状态正常?
    q_local = p.add_node("本端支路盘/线路盘\n工作状态正常?", STYLE_DECISION, x=CX-130, y=565, w=260, h=90)
    a_local = p.add_node("更换故障支路盘/\n线路盘", STYLE_ACTION, x=RX+10, y=581, w=210, h=60)

    # 步骤5: 对端线路盘工作状态正常?
    q_peer = p.add_node("对端线路盘\n工作状态正常?", STYLE_DECISION, x=CX-130, y=695, w=260, h=90)
    a_peer = p.add_node("更换对端故障线路盘", STYLE_ACTION, x=RX+10, y=712, w=210, h=55)

    # 步骤6: 判消除
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=825, w=220, h=85)
    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=RX+20, y=838, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=965, w=210, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_opwr, src_side="bottom", tgt_side="top")
    # q_opwr: 否(右)->j_opwr; 是(下)->q_fiber
    p.add_edge(q_opwr, j_opwr, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_opwr, q_fiber, label="是", src_side="bottom", tgt_side="top")
    # j_opwr -> 回入主列 q_fiber 右侧(经 RX 通道下行)
    p.add_edge(j_opwr, q_fiber, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")

    # q_fiber: 否(右)->a_fiber; 是(下)->q_local
    p.add_edge(q_fiber, a_fiber, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_fiber, j_line, label="光缆本身损坏", anchors="exitX=0;exitY=0.5;entryX=1;entryY=0.5;")
    p.add_edge(j_line, q_local, label="排查后", src_side="bottom", tgt_side="left", points=[(150, 610)])
    p.add_edge(q_fiber, q_local, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_fiber, q_local, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")

    # q_local: 否(右)->a_local; 是(下)->q_peer
    p.add_edge(q_local, a_local, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_local, q_peer, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_local, q_peer, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")

    # q_peer: 否(右)->a_peer; 是(下)->q_done
    p.add_edge(q_peer, a_peer, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_peer, q_done, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_peer, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")

    # q_done: 是(右)->end_ok; 否(下)->售后
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("pmlom_main", "PM_LOM/TCMi_LOM-主流程", build_pmlom_main),
]
INDEX_ENTRIES = [
    ('PM_LOM/TCMi_LOM 告警\n(1 页面)', "pmlom_main", "left"),
]
