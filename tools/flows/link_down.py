# -*- coding: utf-8 -*-
"""
flows/link_down.py — LINK_DOWN 告警(以太网业务中断)处理流程。源: 02-告警处理/LINK_DOWN.md。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                 STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)

def build_ld_main():
    p = Page("ld_main")
    p.add_title("LINK_DOWN 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | 以太网业务中断 | 源: 02-告警处理/LINK_DOWN.md p253\n每个子流程处理后判断告警是否消除, 已消除即结束", x=200, y=52, w=760, h=36)

    CX = 460
    start = p.add_node("收到 LINK_DOWN 告警", STYLE_START, x=CX-110, y=85, w=220, h=45)
    s1    = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-130, y=155, w=260, h=50)

    # 子流程1: 端口配置
    j_port = p.add_node("子流程: 端口配置一致性检查\n(信号类型 + 工作模式)", STYLE_JUMP, x=CX-140, y=230, w=280, h=50, link="ld_port")
    q1 = p.add_node("端口配置处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=305, w=200, h=80)

    # 子流程2: 光功率
    j_opwr = p.add_node("公共子流程: 光功率检查\n(输入光功率是否正常)", STYLE_JUMP, x=CX-140, y=410, w=280, h=50, link="pub_opwr")
    q2 = p.add_node("光功率处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=485, w=200, h=80)

    # 子流程3: 硬件排查
    j_hw   = p.add_node("子流程: 硬件排查与兜底\n(客户端设备 + 换盘 + 售后)", STYLE_JUMP, x=CX-140, y=590, w=280, h=50, link="ld_hw")
    q3 = p.add_node("硬件排查后\n告警消除?", STYLE_DECISION, x=CX-100, y=665, w=200, h=80)

    # 结束节点: 三个判断共用右侧"业务恢复"
    end_ok = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=680, y=425, w=170, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-390, y=675, w=180, h=60)

    # 边: 跳转 -> 判断 -> (是: 结束 / 否: 下一子流程)
    # "是"边统一走右侧 x=700 竖直通道汇聚到 end_ok, 避免横穿页面
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, j_port, src_side="bottom", tgt_side="top")
    p.add_edge(j_port, q1, src_side="bottom", tgt_side="top")
    # 三条"是"边用三条独立通道汇聚到 end_ok, 避免穿入节点 & 避免共线重叠:
    # q1 -> end_ok 底部(x=755 通道, 从下方进入) ; q2 -> end_ok 左侧(x=635 通道) ; q3 -> end_ok 右侧(x=860 通道)
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q1, j_opwr, label="否", src_side="bottom", tgt_side="top")

    p.add_edge(j_opwr, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="left", points=[(635, 525), (635, 455)])
    p.add_edge(q2, j_hw, label="否", src_side="bottom", tgt_side="top")

    p.add_edge(j_hw, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, end_b, label="否", src_side="left", tgt_side="right")
    p.add_edge(q3, end_ok, label="是", anchors="entryX=0.5;entryY=1;", points=[(640, 745), (640, 485)])
    return p


def build_ld_port():
    p = Page("ld_port")
    p.return_node = False  # 用户将返回节点拖出屏幕, 视为隐藏
    p.add_title("端口配置一致性检查", x=-850, y=40, w=640)
    p.add_note("子流程: 检查发送端口与接收端口的配置一致性 (对应原文步骤2-3)", x=-850, y=80, w=640, h=22)

    CX = 420
    start = p.add_node("进入本子流程", STYLE_START, x=-770, y=110, w=180, h=40)
    q1 = p.add_node("发送/接收端口\n信号类型一致?", STYLE_DECISION, x=-790, y=180, w=220, h=85)
    a_otn = p.add_node("OTN处理:\n端口类型配置->端口业务类型\n修改为一致", STYLE_ACTION, x=-460, y=185, w=230, h=70)
    a_ptn = p.add_node("PTN处理:\n物理接口属性->端口速率\n修改为一致", STYLE_ACTION, x=-1130, y=185, w=220, h=70)
    q2 = p.add_node("发送/接收端口\n工作模式一致?", STYLE_DECISION, x=-790, y=330, w=220, h=85)
    a2 = p.add_node("处理:\n网元管理->PTN相关配置->\n物理接口属性->修改工作模式", STYLE_ACTION, x=-460, y=335, w=230, h=70)
    ret = p.add_node("配置一致\n返回主流程", STYLE_JUMP, x=-790, y=470, w=220, h=55, link="ld_main")

    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, a_otn, label="不一致-OTN", src_side="right", tgt_side="left")
    p.add_edge(q1, a_ptn, label="不一致-PTN", src_side="left", tgt_side="right")
    p.add_edge(q1, q2, label="一致", src_side="bottom", tgt_side="top")
    p.add_edge(a_otn, q1, src_side="top", tgt_side="right", points=[(-345, 165), (-570, 165)])
    p.add_edge(a_ptn, q1, src_side="top", tgt_side="left", points=[(-1020, 165), (-790, 165)])
    p.add_edge(q2, a2, label="不一致", src_side="right", tgt_side="left")
    p.add_edge(q2, ret, label="一致", src_side="bottom", tgt_side="top")
    p.add_edge(a2, q2, src_side="top", tgt_side="right", points=[(-345, 320), (-570, 320)])
    return p


def build_ld_hw():
    p = Page("ld_hw")
    p.add_title("硬件排查与兜底", x=300, y=15, w=560)
    p.add_note("子流程: 软排查穷尽后的硬件手段 (客户端设备->换盘->售后, 对应原文步骤5-7)", x=160, y=55, w=800, h=22)

    CX = 460
    start = p.add_node("进入本子流程", STYLE_START, x=CX-100, y=85, w=200, h=40)
    q1 = p.add_node("客户端数据设备\n故障?", STYLE_DECISION, x=CX-130, y=160, w=260, h=90)
    a1 = p.add_node("重新配置或更换\n客户端数据设备", STYLE_ACTION, x=CX+220, y=170, w=200, h=65)
    a2 = p.add_node("更换告警机盘", STYLE_ACTION, x=CX-110, y=285, w=220, h=50)
    q2 = p.add_node("告警是否\n仍存在?", STYLE_DECISION, x=CX-100, y=370, w=200, h=85)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-360, y=380, w=200, h=65)
    end_ok= p.add_node("告警消除\n业务恢复", STYLE_END_OK, x=CX+220, y=380, w=180, h=65)
    ret = p.add_node("返回主流程", STYLE_JUMP, x=CX-90, y=505, w=180, h=45, link="ld_main")

    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, src_side="top", tgt_side="right", points=[(CX+320, 140), (CX+130, 140)])
    p.add_edge(q1, a2, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a2, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, end_b, label="是", src_side="left", tgt_side="right")
    p.add_edge(q2, end_ok, label="否", src_side="right", tgt_side="left")
    p.add_edge(end_ok, ret, src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("ld_main", "LINK_DOWN-主流程", build_ld_main),
    ("ld_port", "LINK_DOWN-端口配置一致性检查", build_ld_port),
    ("ld_hw", "LINK_DOWN-硬件排查与兜底", build_ld_hw),
]
INDEX_ENTRIES = [
    ('LINK_DOWN 告警\n(3 子页面)', "ld_main", "left"),
]
