# -*- coding: utf-8 -*-
"""
flows/odu_oci.py — ODU_OCI 告警(ODU 开放连接指示)处理流程。源: 02-告警处理/ODU_OCI.md (章节 6.167, p333)。

ODU_OCI 表示本端机盘接收到 OTN 帧中 ODU 载荷为 OCI 指示信号(网管下插或仪表送入的维护信号),
对应 ODU 通道业务中断。原文处理步骤为纯线性、无背板/面板分流、无光功率测量、无引用子流程,
故采用单页主流程(参照 laser_tf.py / odu_lck.py 的线性汇聚几何):
  1. 进入网管定位网元/机盘/定位信息
  2. 检查上游设备是否也有此告警 -> 有: 根据业务流向找到第一个产生位置并在该位置处理(右侧 detour, a_find);
     无: 本端即首个产生位置 -> 汇入 q_insert
  3. 检查是否(网管在上游机盘ODU时隙 或 仪表在客户侧端口)插入了 OCI 维护信号 ->
     是: 取消插入该信号(主列 a_cancel); 否: 直接到结果判断
  4. 处理后告警消除? 是->结束; 否->联系售后
key 前缀 ooci(单页 ooci_main)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_ooci_main():
    p = Page("ooci_main")
    p.add_title("ODU_OCI 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("ODU 开放连接指示(维护信号插入), 对应 ODU 通道业务中断 | 源: 02-告警处理/ODU_OCI.md p333\n"
               "定位 -> 查上游 -> 查/取消 OCI 维护信号 -> 判消除, 仍存在则联系售后", x=150, y=52, w=840, h=36)

    CX = 430
    start = p.add_node("收到 ODU_OCI 告警\n(ODU 开放连接指示, 业务中断)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    # 步骤2: 检查上游设备是否也有此告警
    q_up = p.add_node("上游设备是否\n也有此告警?", STYLE_DECISION, x=CX-130, y=260, w=260, h=90)
    # 有 -> 右侧 detour: 找到第一个产生位置并在该位置处理(后续在该位置做步骤3)
    a_find = p.add_node("根据业务流向\n找到第一个产生位置\n并在该位置处理", STYLE_ACTION, x=CX+190, y=273, w=240, h=65)

    # 步骤3: 是否插入了 OCI 维护信号(网管插入上游机盘ODU时隙 或 仪表插入客户侧端口)
    q_insert = p.add_node("是否(网管在上游机盘\nODU时隙 或 仪表在客户侧\n端口)插入了OCI维护信号?", STYLE_DECISION, x=CX-130, y=400, w=260, h=90)
    a_cancel = p.add_node("取消插入\n该 ODU_OCI 维护信号", STYLE_ACTION, x=CX-120, y=530, w=240, h=65)

    # 步骤4: 处理后告警消除?
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-130, y=640, w=260, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+200, y=655, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-95, y=770, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_up, src_side="bottom", tgt_side="top")

    # q_up: 有(右出)->a_find; 无(下出)->q_insert 主列直下
    p.add_edge(q_up, a_find, label="有", src_side="right", tgt_side="left")
    p.add_edge(q_up, q_insert, label="无", src_side="bottom", tgt_side="top")
    # a_find(右侧 detour) -> 下行入 q_insert 右侧; 通道 x=740 在 q_insert 右外, 不穿节点
    p.add_edge(a_find, q_insert, src_side="bottom", tgt_side="right", points=[(CX+310, 445)])

    # q_insert: 是(下出)->a_cancel(主列直下); 否(左出)->绕过 a_cancel 入 q_done 左侧
    p.add_edge(q_insert, a_cancel, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_insert, q_done, label="否", src_side="left", tgt_side="left",
               points=[(CX-145, 445), (CX-145, 685)])
    # a_cancel(主列)->q_done 直下
    p.add_edge(a_cancel, q_done, src_side="bottom", tgt_side="top")

    # q_done: 是(右出)->end_ok; 否(下出)->end_bad
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("ooci_main", "ODU_OCI-主流程", build_ooci_main),
]
INDEX_ENTRIES = [
    ('ODU_OCI 告警\n(1 页面)', "ooci_main", "left"),
]
