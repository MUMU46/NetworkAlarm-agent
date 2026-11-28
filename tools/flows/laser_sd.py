# -*- coding: utf-8 -*-
"""
flows/laser_sd.py — LASER_SD 告警(泵浦激光器信号劣化)处理流程。源: 02-告警处理/LASER_SD.md (章节 6.95, p248)。

泵浦激光器老化导致输出光信号质量变差, 根因两类: 激光器老化(可插拔光模块/单盘)或单盘检测电路故障。
原文处理步骤为纯硬件更换线性流程, 无光功率测量、无引用子流程, 故采用单页主流程(参照 laser_tf.py 的线性汇聚几何):
  1. 进入网管定位网元/机盘/定位信息
  2. 判断上报告警的单盘是否支持可插拔光模块 -> 是: 更换可插拔光模块(主列); 否: 更换单盘(右侧 detour)
  3. 两路汇入「查询告警是否消除?」-> 已消除: 业务恢复; 未消除: 单盘检测电路故障, 更换单盘
  4. 更换单盘后告警仍存在? 否->业务恢复; 是->联系烽火通信售后维护工程师
key 前缀 lsd(单页 lsd_main)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_lsd_main():
    p = Page("lsd_main")
    p.add_title("LASER_SD 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("泵浦激光器劣化告警 | 激光器老化(可插拔光模块/单盘)或单盘检测电路故障 | 源: 02-告警处理/LASER_SD.md p248\n"
               "定位 -> 热插拔判断分流(换光模块/换单盘) -> 判消除, 未消除为检测电路故障换单盘 -> 仍存在联系售后", x=150, y=52, w=840, h=36)

    CX = 430
    start = p.add_node("收到 LASER_SD 告警\n(泵浦激光器信号劣化)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=170, w=260, h=55)

    # 步骤2: 判断上报告警的单盘是否支持可插拔光模块
    q_hot = p.add_node("上报告警的单盘\n支持可插拔光模块?", STYLE_DECISION, x=CX-110, y=260, w=220, h=90)
    a_mod = p.add_node("更换可插拔光模块", STYLE_ACTION, x=CX-110, y=380, w=220, h=50)
    # 不支持 -> 右侧 detour 更换单盘(照搬 laser_tf 的否分支 detour 几何)
    a_board = p.add_node("更换告警单盘\n(不支持可插拔光模块)", STYLE_ACTION, x=CX+190, y=273, w=240, h=65)

    # 步骤3: 告警是否消除 (问"仍存在?"与 q2 极性一致: 否=已消除→恢复, 是=未消除→检测电路故障换单盘)
    q1 = p.add_node("告警\n仍存在?", STYLE_DECISION, x=CX-100, y=465, w=200, h=85)
    a_det = p.add_node("检测电路故障\n更换告警单盘", STYLE_ACTION, x=CX-100, y=580, w=200, h=50)
    # 步骤4: 更换单盘后告警仍存在?
    q2 = p.add_node("更换单盘后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=665, w=200, h=85)

    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=CX+230, y=480, w=160, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-380, y=680, w=170, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_hot, src_side="bottom", tgt_side="top")
    # 支持 -> 换光模块(主列直下); 不支持 -> 右侧 detour 换单盘
    p.add_edge(q_hot, a_mod, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_hot, a_board, label="否", src_side="right", tgt_side="left")
    # 两路汇入 q1: 主列直下 + 右 detour 绕右下(通道 x=900/290, 横线 y=655 在 q2 之上)入 q1 左侧
    p.add_edge(a_mod, q1, src_side="bottom", tgt_side="top")
    p.add_edge(a_board, q1, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;", points=[(740, 450), (480, 450)])
    # q1: 已消除 -> 业务恢复; 未消除 -> 检测电路故障, 更换单盘
    p.add_edge(q1, end_ok, label="否,已消除", src_side="right", tgt_side="left")
    p.add_edge(q1, a_det, label="是,未消除", src_side="bottom", tgt_side="top")
    p.add_edge(a_det, q2, src_side="bottom", tgt_side="top")
    # q2: 已消除 -> 业务恢复(经 end_ok 右外侧 x=860 通道从右入, 与 q1 的左入互斥); 仍存在 -> 售后
    p.add_edge(q2, end_ok, label="否,已消除", src_side="right", tgt_side="right",
               points=[(860, 707), (860, 510)])
    p.add_edge(q2, end_b, label="是,仍存在", src_side="left", tgt_side="right")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("lsd_main", "LASER_SD-主流程", build_lsd_main),
]
INDEX_ENTRIES = [
    ('LASER_SD 告警\n(1 页面)', "lsd_main", "left"),
]
