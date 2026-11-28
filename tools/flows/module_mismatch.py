# -*- coding: utf-8 -*-
"""
flows/module_mismatch.py — MODULE_MISMATCH 告警(光模块业务类型不匹配)处理流程。
源: 02-告警处理/MODULE_MISMATCH.md (章节 6.147, p296)。

MODULE_MISMATCH 为配置的业务类型与光模块支持的业务类型不匹配时上报(B08 新增),
提示告警, 业务不通。属配置不匹配族(同质于 CFG_MISMATCH/GID_MISMATCH), 处理:
核对业务类型与光模块能力并修正 -> 仍存在则更换光模块 -> 售后。
原文处理步骤为纯线性、无分流、无光功率测量, 采用单页主流程
(参照 gid_mismatch.py 的线性汇聚几何):
  1. 进入网管查看告警, 确认网元/机盘/定位信息
  2. 检查配置的业务类型是否匹配光模块支持的业务类型; 不匹配 -> 修改配置(电层路径设置业务类型)
  3. 告警仍存在? 否->结束; 是->更换告警端口光模块
  4. 仍存在 -> 联系售后
key 前缀 modm(单页 modm_main)。归 设备/其他(配置类)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_modm_main():
    p = Page("modm_main")
    p.return_node = (925, 760)
    p.add_title("MODULE_MISMATCH 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("提示告警 | 配置业务类型与光模块支持类型不匹配 | 业务不通 | 源: 02-告警处理/MODULE_MISMATCH.md p296\n"
               "定位 -> 核对业务类型与光模块能力并修正 -> 仍存在换光模块 -> 售后",
               x=130, y=52, w=900, h=36)

    CX = 430
    start = p.add_node("收到 MODULE_MISMATCH 告警\n(业务类型与光模块不匹配\n业务不通)", STYLE_START, x=CX-150, y=85, w=300, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=185, w=260, h=55)
    # 步骤2: 核对并修正业务类型配置(线性 action, 不做分支避免遮挡)
    a_cfg = p.add_node("核对配置的业务类型是否匹配光模块支持类型\n不匹配则修改业务配置\n(电层路径设置业务类型)", STYLE_ACTION,
                       x=CX-160, y=270, w=320, h=75)

    # 判消除 -> 换光模块 -> 判消除 -> 售后
    q1 = p.add_node("告警\n是否消除?", STYLE_DECISION, x=CX-110, y=380, w=220, h=80)
    a_opt = p.add_node("更换告警端口光模块", STYLE_ACTION, x=CX-130, y=500, w=260, h=55)
    q2 = p.add_node("换光模块后\n告警消除?", STYLE_DECISION, x=CX-110, y=590, w=220, h=80)

    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=CX+220, y=395, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=710, w=210, h=60)

    # ---- 边(纯线性, 中线竖直) ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, a_cfg, src_side="bottom", tgt_side="top")
    p.add_edge(a_cfg, q1, src_side="bottom", tgt_side="top")
    # q1: 是(右)->end_ok; 否(下)->换光模块
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q1, a_opt, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_opt, q2, src_side="bottom", tgt_side="top")
    # q2: 是(右)->end_ok 底部(经右通道上行); 否(下)->售后
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="bottom", points=[(720, 630)])
    p.add_edge(q2, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("modm_main", "MODULE_MISMATCH-主流程", build_modm_main),
]
INDEX_ENTRIES = [
    ('MODULE_MISMATCH 告警\n(1 页面)', "modm_main", "left"),
]
