# -*- coding: utf-8 -*-
"""
flows/clocksync_pub.py — 时钟/同步类公共检查子流程 1 页。

被时间输入类告警页复用的公共检查(参照 boardlaser_pub.py 模式, 调用方返回区由 CALLERS 自动生成):
  pub_timesrv 公共-时间服务器检查 (被 3 页引用):
    1PPS_LOS/PPS_ALM-主流程(维护或更换服务器)、TOD_LOS/TOD_CRC_ERR-主流程(保证正常发送)、
    PTP_1PPS_TOD_INPUT_LOS-主流程(查上游输出)
    核心: 时间服务器工作状态/输出正常? -> 异常: 维护或更换时间服务器 -> 回检; 正常: 直接返回调用方
源: 1PPS_LOS(6.1)/PPS_ALM(6.235)/TOD_LOS(6.310)/PTP_1PPS_TOD_INPUT_LOS(6.240) 步骤 2 的共性检查。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_DECISION,
                     STYLE_ACTION)
from . import public as pub_mod
from .public import _add_return_zone


# ============================================================
# 公共-时间服务器检查 (pub_timesrv)
# ============================================================
def build_pub_timesrv():
    p = Page("pub_timesrv")
    p.add_title("公共子流程: 时间服务器检查", x=200, y=15, w=760)
    p.add_note("全文件唯一副本 | 被时间输入类告警复用(1PPS_LOS/PPS_ALM、TOD_LOS/TOD_CRC_ERR、PTP_1PPS_TOD_INPUT_LOS)\n"
               "核心: 时间服务器工作状态/输出是否正常 -> 异常: 维护或更换时间服务器 -> 回检; 正常: 返回调用方走后续步骤 | 源: 6.1/6.235/6.310/6.240 步骤 2",
               x=100, y=52, w=960, h=48)

    QX = 200; AX = 560
    start = p.add_node("进入子流程\n(时间输入类告警, 时间服务器疑故障)", STYLE_START, x=150, y=105, w=300, h=45)
    q1 = p.add_node("时间服务器工作状态/\n输出是否正常?", STYLE_DECISION, x=QX, y=175, w=210, h=80)
    a1 = p.add_node("对时间服务器进行\n维护或更换【下站·高危】", STYLE_ACTION, x=AX, y=180, w=220, h=60)
    q2 = p.add_node("维护/更换后\n告警消除?", STYLE_DECISION, x=QX, y=305, w=210, h=75)
    end_ok = p.add_node("告警消除\n返回调用方", STYLE_END_OK, x=AX, y=420, w=190, h=60)
    first = _add_return_zone(p, pub_mod.CALLERS.get("pub_timesrv", []))

    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # q1: 否(异常)->维护或更换时间服务器(右); 是(正常)->直接返回区(左通道下行)
    p.add_edge(q1, a1, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(a1, q2, src_side="bottom", tgt_side="top",
               points=[(670, 265), (305, 265)])
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="left",
               points=[(450, 342), (450, 450)])
    p.add_edge(q1, first, label="是,正常", src_side="left", tgt_side="l_a",
               points=[(40, 215), (40, 533)], label_pos="0.1")
    p.add_edge(q2, first, label="否,继续后续步骤", src_side="bottom", tgt_side="l_c",
               points=[(75, 400), (75, 547)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("pub_timesrv", "公共-时间服务器检查", build_pub_timesrv),
]
INDEX_ENTRIES = [
    ('公共: 时间服务器检查\n被时间输入类告警引用', "pub_timesrv", "right"),
]
