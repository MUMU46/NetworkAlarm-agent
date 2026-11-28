# -*- coding: utf-8 -*-
"""
flows/rdi.py — RDI 告警(远端故障指示, RDI)处理流程。源: 02-告警处理/RDI.md (章节 6.261, p449)。

RDI 为远端故障指示: 本端 MEP 收到对端 MEP 通过反向通道回传的 RDI 报文(CV 报文 RDI 字段
置位)时上报。表明远端设备接收出现故障, 业务单向中断。RDI 上报点本身非故障点, 根因在
远端, 需定位远端 MEP 检测到的缺陷并处理。按层次分两类(同质于 MS_RDI 的远端缺陷回传):
  VP层RDI(Tunnel层, 线路盘): 远端 MEP 检测到 Tunnel 故障(如 VP_LOC)回传。
  VC层RDI(PW层, 支路盘): 远端 MEP 检测到 PW 故障(如 VC_AIS/VP_LOC)回传。

原文处理步骤:
  VP层RDI(2步):
    1. 进入网管定位上报 VP层RDI 站点, 确认远端产生 VP_LOC 告警的网元/机盘/Tunnel ID。
    2. 参考 VP层LOC 告警处理步骤, 清除远端 VP_LOC, 本端 VP层RDI 应消除。
  VC层RDI(3步):
    1. 进入网管定位上报 VC层RDI 站点, 确认产生 VC层AIS 或 VP层LOC 告警的网元/机盘/OAM_ID。
    2. 检查 VP层LOC 站点, 参考 VP层LOC 处理步骤清除远端 VP_LOC。
    3. 若仍存在, 可能是 VC层故障, 参考 VC层LOC 处理步骤清除远端 VC层AIS, 本端 VC层RDI 应消除。

三页面(key 前缀 rdi, 避免与 msrdi 冲突):
  - rdi_main 定位 -> 层次分流(VP层RDI/VC层RDI); 两路均跳子流程; 汇聚判消除, 仍存在联系售后
  - rdi_vp   VP层RDI排查(步骤1-2): 确认远端 VP_LOC 站点 -> 跳 loc_main(VP/VC层LOC 由 LOC 流程页
            覆盖)清除远端 VP_LOC -> 判消除; 未解决返回主流程
  - rdi_vc   VC层RDI排查(步骤1-3): 确认 VC层AIS/VP_LOC 站点 -> 跳 loc_main 清除 VP_LOC(步骤2) ->
            判消除; 仍存在则跳 loc_main 清除 VC层AIS(步骤3) -> 判消除; 未解决返回主流程
本告警无光功率测量步骤, 不复用 pub_*。VP/VC层LOC 由 LOC 流程页覆盖, 跳转 loc_main。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_rdi_main():
    p = Page("rdi_main")
    p.return_node = (925, 780)
    p.add_title("RDI 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("次要告警 | 远端故障指示(对端 MEP 故障回传 RDI 报文), 业务单向中断, 上报点非故障点 | 源: 02-告警处理/RDI.md p449\n"
               "按层次分流: VP层RDI(Tunnel/线路盘, 远端 VP_LOC 回传) / VC层RDI(PW/支路盘, 远端 VC_AIS/VP_LOC 回传); 仍存在联系售后",
               x=140, y=52, w=840, h=36)

    CX = 430

    # ---- 顶部: 收到告警 -> 定位 -> 层次分流 ----
    start = p.add_node("收到 RDI 告警\n(远端故障指示)", STYLE_START, x=CX-130, y=85, w=260, h=50)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=160, w=280, h=50)
    q_layer = p.add_node("RDI 告警层次?\n(VP层RDI / VC层RDI)", STYLE_DECISION, x=CX-130, y=235, w=260, h=90)

    # ---- VP层RDI 分支(左列): 跳 VP层RDI 排查子流程 ----
    j_vp = p.add_node("子流程: VP层RDI 排查\n(Tunnel/线路盘, 步骤1-2)", STYLE_JUMP, x=20, y=400, w=280, h=70, link="rdi_vp")

    # ---- VC层RDI 分支(右列): 跳 VC层RDI 排查子流程 ----
    j_vc = p.add_node("子流程: VC层RDI 排查\n(PW/支路盘, 步骤1-3)", STYLE_JUMP, x=540, y=400, w=320, h=70, link="rdi_vc")

    # ---- 两路汇聚: 结果判断 ----
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=555, w=220, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=620, y=570, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-110, y=700, w=220, h=70)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_layer, src_side="bottom", tgt_side="top")
    # 层次分流: VP层RDI(左出) / VC层RDI(右出), 横到各自跳转顶
    p.add_edge(q_layer, j_vp, label="VP层RDI", src_side="left", tgt_side="top", points=[(160, 280)])
    p.add_edge(q_layer, j_vc, label="VC层RDI", src_side="right", tgt_side="top", points=[(700, 282)])
    # 两路跳转 -> 汇聚结果判断(j_vp 左侧入 / j_vc 顶部入, 不同边避免方向冲突)
    p.add_edge(j_vp, q_done, src_side="bottom", tgt_side="left", points=[(160, 600)])
    p.add_edge(j_vc, q_done, src_side="bottom", tgt_side="top", points=[(700, 510), (430, 510)])
    # 结果: 是(消除)->end_ok (右出直入); 否(仍存在)->end_b 售后 (下出直入)
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_rdi_vp():
    p = Page("rdi_vp")
    p.add_title("RDI - VP层RDI 排查", x=250, y=15, w=660)
    p.add_note("子流程: VP层RDI(Tunnel层/线路盘), 远端 MEP 检测到 Tunnel 故障(如 VP_LOC)回传 RDI (对应原文 VP层RDI 步骤1-2) | 源: 02-告警处理/RDI.md p449\n"
               "确认远端产生 VP_LOC 告警的站点 -> 跳 loc_main(VP/VC层LOC 由 LOC 流程页覆盖)清除远端 VP_LOC -> 判消除; 未解决返回主流程",
               x=110, y=52, w=900, h=36)

    CX = 360

    start = p.add_node("进入子流程\n(VP层RDI 上报)", STYLE_START, x=CX-110, y=85, w=220, h=45)
    a_confirm = p.add_node("查看网管, 确认远端产生 VP_LOC 告警的\n网元/机盘/Tunnel ID 等信息", STYLE_ACTION, x=CX-150, y=150, w=300, h=60)
    # VP层LOC 由 LOC 流程页覆盖 -> 跳 loc_main
    a_ref = p.add_node("子流程: LOC 告警处理\n(清除远端 VP/VC层LOC)", STYLE_JUMP, x=CX-150, y=230, w=300, h=65, link="loc_main")
    q_gone = p.add_node("处理后\nVP层RDI 消除?", STYLE_DECISION, x=CX-120, y=320, w=240, h=80)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=620, y=330, w=180, h=60)
    # 未消除转 VC 层 RDI 排查 (SOP 4-A 分支: VP 层处理完毕仍存在 -> 步骤 4-B; 2026-08-30 补)
    ret = p.add_node("未消除\n转: VC层RDI 排查(4-B)", STYLE_JUMP, x=CX-110, y=450, w=220, h=55, link="rdi_vc")

    # ---- 边 ----
    p.add_edge(start, a_confirm, src_side="bottom", tgt_side="top")
    p.add_edge(a_confirm, a_ref, src_side="bottom", tgt_side="top")
    p.add_edge(a_ref, q_gone, src_side="bottom", tgt_side="top")
    # q_gone: 是(右出)->end_ok 直入; 否(下出)->转 VC 层排查
    p.add_edge(q_gone, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_gone, ret, label="否", src_side="bottom", tgt_side="top")
    return p


def build_rdi_vc():
    p = Page("rdi_vc")
    p.add_title("RDI - VC层RDI 排查", x=250, y=15, w=660)
    p.add_note("子流程: VC层RDI(PW层/支路盘), 远端 MEP 检测到 PW 故障(如 VC_AIS/VP_LOC)回传 RDI (对应原文 VC层RDI 步骤1-3) | 源: 02-告警处理/RDI.md p449\n"
               "确认站点 -> 跳 loc_main 清除 VP_LOC(步骤2); 仍存在则跳 loc_main 清除 VC层AIS(步骤3); VP/VC层LOC 由 LOC 流程页覆盖",
               x=90, y=52, w=940, h=48)

    CX = 360

    start = p.add_node("进入子流程\n(VC层RDI 上报)", STYLE_START, x=CX-110, y=85, w=220, h=45)
    a_confirm = p.add_node("查看网管, 确认产生 VC层AIS 或 VP层LOC\n告警的网元/机盘/OAM_ID 等信息", STYLE_ACTION, x=CX-160, y=150, w=320, h=60)
    # 步骤2: VP层LOC 由 LOC 流程页覆盖 -> 跳 loc_main
    a_ref1 = p.add_node("子流程: LOC 告警处理\n(清除远端 VP_LOC)", STYLE_JUMP, x=CX-160, y=235, w=320, h=65, link="loc_main")
    q_gone1 = p.add_node("处理后\nVC层RDI 消除?", STYLE_DECISION, x=CX-120, y=325, w=240, h=80)
    # 步骤3: VC层LOC 由 LOC 流程页覆盖 -> 跳 loc_main
    a_ref2 = p.add_node("子流程: LOC 告警处理\n(清除远端 VC层LOC/AIS)", STYLE_JUMP, x=CX-160, y=430, w=320, h=65, link="loc_main")
    q_gone2 = p.add_node("处理后\nVC层RDI 消除?", STYLE_DECISION, x=CX-120, y=525, w=240, h=80)

    # ---- 终止节点 ----
    # end_ok 下沉使 q_gone1 的"是"汇入横线(y=365)在 q_gone2 之上, 避免与 q_gone2 入边共线
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=620, y=620, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=CX-110, y=635, w=220, h=55, link="rdi_main")

    # ---- 边 ----
    p.add_edge(start, a_confirm, src_side="bottom", tgt_side="top")
    p.add_edge(a_confirm, a_ref1, src_side="bottom", tgt_side="top")
    p.add_edge(a_ref1, q_gone1, src_side="bottom", tgt_side="top")
    # q_gone1: 是(右出)->end_ok 顶部(经 end_ok 中线 x=710 下落, 单 waypoint 模式2); 否(下出)->a_ref2
    p.add_edge(q_gone1, end_ok, label="是", src_side="right", tgt_side="top", points=[(710, 365)])
    p.add_edge(q_gone1, a_ref2, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_ref2, q_gone2, src_side="bottom", tgt_side="top")
    # q_gone2: 是(右出)->end_ok 左侧(直入); 否(下出)->ret 返回主流程
    p.add_edge(q_gone2, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_gone2, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("rdi_main", "RDI-主流程", build_rdi_main),
    ("rdi_vp", "RDI-VP层RDI排查", build_rdi_vp),
    ("rdi_vc", "RDI-VC层RDI排查", build_rdi_vc),
]
INDEX_ENTRIES = [
    ('RDI 告警\n(3 子页面)', "rdi_main", "left"),
]
