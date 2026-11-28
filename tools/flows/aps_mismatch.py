# -*- coding: utf-8 -*-
"""
flows/aps_mismatch.py — APS_MISMATCH 告警(APS失配)处理流程。源: 02-告警处理/APS_MISMATCH.md (章节 6.4, p146)。

APS_MISMATCH 为 APS 失配告警(电层保护): 接收到的 APS 字节不是标准 APS 字节时上报,
控制倒换的字段名为 APS(1+1/1:1 保护), 区别于光层 OLP 的 K1/K2 字段(对应 K1K2_MISMATCH)。
主用通道正常也可能出现该告警, 表示备用通道故障、保护失效, 若此时主用发生故障会造成业务中断。
可能原因: 保护线路故障, 产生误码。

原文处理步骤为纯线性定位 + 两项串行检查(光纤/电缆连接、主备用线路告警), 无分流、无光功率测量,
故采用单页主流程(参照 odu_lck.py 顶部线性几何 + cfg_mismatch.py/link_down.py 的两列回检布局):
  1. 进入网管查看告警, 确认网元/单盘/线路号, 定位产生告警的保护组
  2. 检查本端与对端间光纤、电缆连接是否正确 -> 不正确则重新连接/清洁并回检
  3. 检查主备用线路告警信息, 确认主备用通道状态良好 -> 有线路告警则按对应线路告警流程处理并回检
  4. 处理后告警消除? 是->结束; 否->联系烽火通信售后维护工程师
key 前缀 apsm(单页 apsm_main)。原文无测光功率步骤, 不引用公共页。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_apsm_main():
    p = Page("apsm_main")
    p.add_title("APS_MISMATCH 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("APS失配告警(电层保护): 收到的APS字节非标准, 主用正常也可能上报, 表示备用通道故障保护失效 | 源: 02-告警处理/APS_MISMATCH.md p146\n"
               "定位保护组 -> 本端对端光纤/电缆连接检查 -> 主备用线路告警检查 -> 判消除, 仍存在联系售后",
               x=150, y=52, w=840, h=36)

    CX = 460
    QX = 200; AX = 560
    start = p.add_node("收到 APS_MISMATCH 告警\n(APS失配, 备用通道故障保护失效)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/单盘/线路号\n定位产生告警的保护组", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    # 步骤2: 检查本端与对端间的光纤、电缆连接是否正确(两列回检, 参照 cfgm_check/ld_port)
    q1 = p.add_node("本端与对端间\n光纤/电缆连接正确?", STYLE_DECISION, x=QX, y=290, w=200, h=75)
    a1 = p.add_node("重新连接/清洁\n本端对端光纤、电缆", STYLE_ACTION, x=AX, y=293, w=210, h=65)

    # 步骤3: 检查主备用线路告警信息, 确认主备用通道状态良好
    q2 = p.add_node("主/备用通道\n状态良好?", STYLE_DECISION, x=QX, y=395, w=200, h=75)
    a2 = p.add_node("处理主/备用通道线路故障\n(按对应线路告警流程排查)", STYLE_ACTION, x=AX, y=398, w=210, h=65)

    # 步骤4: 处理后告警消除? 是->结束; 否->联系售后
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=QX-10, y=505, w=220, h=85)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=AX, y=517.5, w=200, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=QX-10, y=625, w=220, h=60)

    # 原文背景提示(APS 与 K1/K2 字段区别, 无连线)
    warn = p.add_node("提示: 电层保护倒换字段为 APS\n光层 OLP 保护为 K1/K2\n(对应 K1K2_MISMATCH 告警)", STYLE_WARN, x=20, y=330, w=170, h=90)

    # ---- 边(顶部线性定位段, 中线竖直) ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    # s1 -> q1: 下行后左折, 横线 y=260 在 q1 顶(y=290)之上, 竖段沿 q1 中线入顶, 不穿节点
    p.add_edge(s1, q1, src_side="bottom", tgt_side="top", points=[(300, 260)])

    # ---- 两列回检循环(判断 QX / 处理 AX) ----
    p.add_edge(q1, a1, label="否", src_side="right", tgt_side="left")
    # 回检: a1 顶部出 -> 上绕到 q1 右边沿上方 -> 下行入 q1 右侧
    p.add_edge(a1, q1, src_side="top", tgt_side="right",
               points=[(AX+105, 287), (QX+200, 287)])
    p.add_edge(q1, q2, label="是", src_side="bottom", tgt_side="top")

    p.add_edge(q2, a2, label="否", src_side="right", tgt_side="left")
    p.add_edge(a2, q2, src_side="top", tgt_side="right",
               points=[(AX+105, 392), (QX+200, 392)])
    p.add_edge(q2, q_done, label="是", src_side="bottom", tgt_side="top")

    # q_done: 是(右出)->end_ok; 否(下出)->end_bad(与 q_done 同中线, 竖直直下)
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("apsm_main", "APS_MISMATCH-主流程", build_apsm_main),
]
INDEX_ENTRIES = [
    ('APS_MISMATCH 告警\n(1 页面)', "apsm_main", "left"),
]
