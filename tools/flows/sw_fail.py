# -*- coding: utf-8 -*-
"""
flows/sw_fail.py — SW_FAIL 告警(倒换失败)处理流程。源: 02-告警处理/SW_FAIL.md (章节 6.290, p499)。

SW_FAIL 为倒换失败告警: 保护因主用通道故障或通过网管执行倒换命令倒换到备用通道时
发生失败, 会回退到主用通道, 若主用通道不可用则造成业务中断。涉及 OLP/OMSP/OCP、
OTN/OCh/ODUk、LSP/PW/ERPS、MSP/SNCP/TPS 等保护(表6-16)。
原文处理步骤为线性定位 + 通道故障原因分流, 无光功率测量步骤, 故采用单页主流程
(参照 laser_tf.py / fail.py 线性几何 + odu_lof.py 面板侧线路分流几何):
  1. 进入网管查看告警, 分析产生该告警的定位信息
  2. 检查保护组1、2状态, 确认工作/保护槽位、端口号
  3. 查看工作/保护槽位、端口上的告警, 定位引起倒换的告警
     (触发各类保护倒换的告警参见「保护倒换触发条件/告警」, 无独立流程页, 以动作承载注明)
  4. 主用/备用通道故障分流(可能原因: 线路方面/单盘故障):
     线路-光纤中断 -> 公共子流程「线路故障排查」; 线路-光功率异常 -> 公共子流程
     「线路-光功率异常排查」; 单盘故障 -> 更换故障通道对应单盘
  5. 三路汇入「处理后告警消除?」, 是->结束; 否->联系烽火通信售后维护工程师
key 前缀 swf(单页 swf_main)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_swf_main():
    p = Page("swf_main")
    p.add_title("SW_FAIL 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("倒换失败告警: 保护倒换失败回退主用通道, 主用不可用时业务中断 | 源: 02-告警处理/SW_FAIL.md p499\n"
               "定位 -> 查保护组状态/工作·保护槽位端口告警 -> 通道故障(线路/单盘)处理 -> 判消除, 仍存在联系售后",
               x=120, y=50, w=920, h=36)

    CX = 460
    start = p.add_node("收到 SW_FAIL 告警\n(倒换失败, 主用不可用时业务中断)", STYLE_START, x=CX-130, y=90, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n分析产生该告警的定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)
    s2 = p.add_node("检查保护组1、2状态\n确认工作/保护槽位、端口号", STYLE_ACTION, x=CX-140, y=255, w=280, h=55)
    s3 = p.add_node("查看工作/保护槽位、端口上的告警\n定位引起倒换的告警\n(触发倒换的告警参见\n「保护倒换触发条件/告警」)", STYLE_ACTION, x=CX-150, y=340, w=300, h=75)

    # 通道故障原因分流: 线路-光纤中断(左) / 线路-光功率异常(下) / 单盘故障(右)
    q_cause = p.add_node("主用/备用通道故障\n线路原因还是单盘?", STYLE_DECISION, x=CX-120, y=470, w=240, h=95)
    j_fiber = p.add_node("公共子流程: 线路故障排查", STYLE_JUMP, x=30, y=485, w=240, h=55, link="pub_linefault")
    a_board = p.add_node("更换故障通道\n对应单盘", STYLE_ACTION, x=660, y=485, w=220, h=55)

    # 三路汇入结果判断(调用方每跳转后判消除), 通道 y=705 在 q_done 顶部之上
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=720, w=200, h=85)
    # 轮次判定 (2026-08-30 补: SOP 4-2「仍存在→回 4-1 重新分流; 再次分流后仍存在→第 7 节」,
    # 此前否边直达售后吞掉重分流环节)
    q_redo = p.add_node("此前已重新分流\n排查过一轮?", STYLE_DECISION, x=140, y=720, w=220, h=80)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=375, y=870, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=660, y=900, w=210, h=60)

    # ---- 边(线性定位段, 中线竖直直下) ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, s2, src_side="bottom", tgt_side="top")
    p.add_edge(s2, s3, src_side="bottom", tgt_side="top")
    p.add_edge(s3, q_cause, src_side="bottom", tgt_side="top")

    # q_cause 三出口: 左(光纤中断) / 底(光功率异常) / 右(单盘故障), 锚点互斥
    p.add_edge(q_cause, j_fiber, label="光纤中断", src_side="left", tgt_side="right")
    p.add_edge(q_cause, a_board, label="单盘故障", src_side="right", tgt_side="left")

    # 三路汇入 q_done: 左入(光纤)/顶入(光功率)/右入(单盘), 横线 y=705 在 q_done 顶(y=720)之上,
    # 竖段沿 q_done 左右边沿入侧锚点, 不穿节点
    p.add_edge(j_fiber, q_done, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;", points=[(150, 680), (410, 680)])
    p.add_edge(a_board, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;", points=[(770, 690), (510, 690)])

    # q_done: 是(下出)->end_ok; 否(左出)->轮次判定
    p.add_edge(q_done, end_ok, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_done, q_redo, label="否", src_side="left", tgt_side="right")
    # q_redo: 否(首回)->回 q_cause 重新分流; 是(再次仍存在)->升级兜底
    p.add_edge(q_redo, q_cause, label="否,首次", anchors="exitX=0.75;exitY=0;entryX=0;entryY=0.5;",
               points=[(300, 700), (300, 517)])
    p.add_edge(q_redo, end_b, label="是,再次仍存在", anchors="exitX=0.5;exitY=1;entryX=0;entryY=0.5;",
               points=[(250, 800), (250, 950)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("swf_main", "SW_FAIL-主流程", build_swf_main),
]
INDEX_ENTRIES = [
    ('SW_FAIL 告警\n(1 页面)', "swf_main", "left"),
]
