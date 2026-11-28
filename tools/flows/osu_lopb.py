# -*- coding: utf-8 -*-
"""
flows/osu_lopb.py — OSU_LOPB 告警(OSU PB 起始位置指示丢失)处理流程。
源: 02-告警处理/OSU_LOPB.md (章节 6.188, p366)。

OSU_LOPB = 连续 3 次接收到的 PBP 值与期望值不同时上报(B08 新增), 紧急告警,
对应业务中断。属 OSU 层帧定位类。原文处理步骤(5 步):
  1. 进入网管定位网元/机盘/定位信息
  2. 检查业务配置是否错误; 错误 -> 修改业务配置
  3. 检查对接两端设备映射模式是否一致; 不一致 -> 修改为一致
  4. 检查 ODUk 通道是否存在 LOS/LOF 等异常告警; 存在 -> 参考对应告警处理清除
  5. 仍存在 -> 联系售后
采用单页主流程(参照 opu_msim.py 线性+detour); 步骤4 引用 ODUk 异常告警,
展开为跳 ODU_LOM(ODUk 帧类代表)。key 前缀 osulpb(单页)。归 OSU层。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_osulpb_main():
    p = Page("osulpb_main")
    p.return_node = (925, 895)
    p.add_title("OSU_LOPB 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | OSU PB 起始位置指示丢失(连续 3 次收到 PBP 与期望不同) | 业务中断 | 源: 02-告警处理/OSU_LOPB.md p366\n"
               "定位 -> 查业务配置 -> 查映射模式一致 -> 查 ODUk 通道异常(LOS/LOF) -> 判消除, 仍存在联系售后",
               x=110, y=52, w=940, h=40)

    CX = 430
    RX = 720
    start = p.add_node("收到 OSU_LOPB 告警\n(OSU PB 起始位置指示丢失\n业务中断)", STYLE_START, x=275, y=110, w=300, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=295, y=210, w=260, h=55)

    # 步骤2: 业务配置是否错误
    q_cfg = p.add_node("业务配置\n是否错误?", STYLE_DECISION, x=315, y=295, w=220, h=85)
    a_cfg = p.add_node("修改业务配置", STYLE_ACTION, x=725, y=310, w=200, h=55)

    # 步骤3: 映射模式是否一致
    q_map = p.add_node("对接两端设备\n映射模式是否一致?", STYLE_DECISION, x=295, y=420, w=260, h=90)
    a_map = p.add_node("修改为一致", STYLE_ACTION, x=725, y=437, w=200, h=55)

    # 步骤4: ODUk 通道是否存在 LOS/LOF 异常告警
    q_oduk = p.add_node("ODUk 通道是否存在\nLOS/LOF 等异常告警?", STYLE_DECISION, x=285, y=550, w=280, h=95)
    j_oduk = p.add_node("参考 ODUk 异常告警处理\n(ODU_LOM / OTU_LOF 等\n清除 ODUk 通道告警)", STYLE_JUMP,
                        x=725, y=561, w=200, h=75, link="olom_main")

    # 判消除
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=315, y=690, w=220, h=85)
    end_ok = p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=735, y=702.5, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=320, y=835, w=210, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_cfg, src_side="bottom", tgt_side="top")
    # q_cfg: 是(右)->a_cfg 改配置; 否(下)->q_map
    p.add_edge(q_cfg, a_cfg, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_cfg, q_map, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_cfg, q_map, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")

    # q_map: 否(右)->a_map; 是(下)->q_oduk
    p.add_edge(q_map, a_map, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_map, q_oduk, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_map, q_oduk, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")

    # q_oduk: 是(右)->j_oduk 跳转参考; 否(下)->q_done
    p.add_edge(q_oduk, j_oduk, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_oduk, q_done, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_oduk, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")

    # q_done: 是(右)->end_ok; 否(下)->售后
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("osulpb_main", "OSU_LOPB-主流程", build_osulpb_main),
]
INDEX_ENTRIES = [
    ('OSU_LOPB 告警\n(1 页面)', "osulpb_main", "left"),
]
