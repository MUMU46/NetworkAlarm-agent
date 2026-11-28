# -*- coding: utf-8 -*-
"""
flows/opu_plm.py — OPU_PLM 告警(OPU 载荷不匹配)处理流程。源: 02-告警处理/OPU_PLM.md (章节 6.174, p341)。

OPU_PLM 表示机盘接收到的净荷类型(对端业务映射模式 PT 字节)与本盘配置的映射模式不一致,
仅在线路盘面板侧(本对端 ODU 信号映射模式是否匹配)、支路盘背板侧(本对端业务信号映射模式是否匹配)
检测, 告警在检测点终结不传递, 可能导致业务不可用。原文处理步骤为纯线性、无背板/面板分流、
无本端光功率测量、无外部引用, 故采用单页主流程(参照 opu_msim.py 的线性 detour 几何):
  1. 进入网管定位网元/机盘/定位信息
  2. 检查对接两端设备映射模式是否一致 ->
       否(不一致): 修改为一致 -> 结果判断(右侧 detour 动作盒);
       是(一致): 主列直下到结果判断(本因非映射模式, 多半仍存在 -> 售后)
  3. 处理后告警消除? 是->结束; 否->联系售后
key 前缀 oplm(单页 oplm_main)。不引用公共页(无光功率测量)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_oplm_main():
    p = Page("oplm_main")
    p.add_title("OPU_PLM 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("OPU 载荷不匹配(接收 PT 字节与本盘配置映射模式不一致), 线路盘面板侧/支路盘背板侧检测, 检测点终结不传递 | 主要告警 源 p341\n"
               "定位 -> 检查两端映射模式 -> 不一致则改一致 -> 判消除, 仍存在则联系售后",
               x=120, y=52, w=920, h=40)

    CX = 430
    start = p.add_node("收到 OPU_PLM 告警\n(OPU 载荷不匹配\n接收 PT 字节与本盘映射模式不一致)", STYLE_START, x=CX-140, y=85, w=280, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=185, w=280, h=55)

    # 步骤2: 对接两端设备映射模式是否一致
    q_mode = p.add_node("对接两端设备\n映射模式是否一致?", STYLE_DECISION, x=CX-130, y=270, w=260, h=90)
    # 否(不一致) -> 右侧 detour: 修改为一致
    a_fix = p.add_node("修改两端映射模式\n为一致", STYLE_ACTION, x=CX+180, y=283, w=270, h=70)

    # 步骤3: 处理后告警消除? (修改后返回 + 已一致直下, 均汇入此结果判断)
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-130, y=410, w=260, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX-85, y=545, w=170, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=80, y=425, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_mode, src_side="bottom", tgt_side="top")

    # q_mode: 否(右出)->a_fix 改一致; 是(下出)->q_done 主列直下
    p.add_edge(q_mode, a_fix, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_mode, q_done, label="是", src_side="bottom", tgt_side="top")
    # a_fix(右侧 detour) -> 下行入 q_done 右侧; 通道 x=745(a_fix 中线) 在 q_done 右外, 不穿节点
    p.add_edge(a_fix, q_done, src_side="bottom", tgt_side="right", points=[(745, 455)])

    # q_done: 是(下出)->end_ok; 否(左出)->end_b(右侧入)
    p.add_edge(q_done, end_ok, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="right")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("oplm_main", "OPU_PLM-主流程", build_oplm_main),
]
INDEX_ENTRIES = [
    ('OPU_PLM 告警\n(1 页面)', "oplm_main", "left"),
]
