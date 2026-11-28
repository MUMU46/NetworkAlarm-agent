# -*- coding: utf-8 -*-
"""
flows/otu_lom.py — OTU_LOM 告警(OTU 复帧丢失)处理流程。源: 02-告警处理/OTN_LOM_OTU_LOM.md (章节 6.194, p372)。

OTU_LOM 与 OTU_LOF 同层同质(均为 OTUk 层帧对齐开销告警, 线路盘上报, 业务中断),
处理步骤结构一致: 定位 -> 单波/多波分流 -> 子流程 -> 排查后判消除, 仍存在则联系售后。

三页面(与 OTU_LOF 同构, key 前缀 otulom):
  - otulom_main   定位 -> 单波/多波分流; 两路汇聚判消除, 仍存在则联系售后
  - otulom_single 单波排查(原文步骤1-a/b/c): FEC 类型一致? -> 光口硬件环回告警消失? -> 输入光功率正常?(复用 pub_opwr), 每项判消除
  - otulom_multi  多波-线路故障排查(原文步骤1多波分支): 现象分流(光纤中断引用 pub_linefault / 光功率异常引用 pub_lpwr), 各判消除
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_otulom_main():
    p = Page("otulom_main")
    p.add_title("OTU_LOM 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("OTU 复帧丢失告警(OTUk 层帧对齐开销, 线路盘上报, 业务中断) | 源: 02-告警处理/OTN_LOM_OTU_LOM.md p372 (对应原文步骤1-2)\n"
               "按单波/多波分流排查, 子流程处理后判断告警是否消除", x=180, y=52, w=800, h=36)

    CX = 460
    start = p.add_node("收到 OTU_LOM 告警\n(OTU 复帧丢失, 业务中断)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1    = p.add_node("进入网管查看告警\n确认网元/机盘/线路号, 定位告警", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)
    q_wave = p.add_node("单波上告\n还是多波上告?", STYLE_DECISION, x=CX-110, y=260, w=220, h=90)
    j_single = p.add_node("子流程: 单波排查\n(FEC 类型/硬件环回/光功率)", STYLE_JUMP, x=CX+150, y=330, w=300, h=55, link="otulom_single")
    j_multi  = p.add_node("子流程: 多波-线路故障排查\n(光纤中断/光功率异常现象分流)", STYLE_JUMP, x=CX-430, y=330, w=300, h=55, link="otulom_multi")
    q_done = p.add_node("排查后\n告警消除?", STYLE_DECISION, x=CX-100, y=470, w=200, h=90)
    end_ok = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=CX+190, y=585, w=160, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-370, y=585, w=170, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_wave, src_side="bottom", tgt_side="top")
    p.add_edge(q_wave, j_single, label="单波", src_side="right", tgt_side="top")
    p.add_edge(q_wave, j_multi, label="多波", src_side="left", tgt_side="top")
    p.add_edge(j_single, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(j_multi, q_done, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;")
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="top")
    return p


def build_otulom_single():
    p = Page("otulom_single")
    p.add_title("OTU_LOM - 单波排查", x=250, y=15, w=640)
    p.add_note("单波上告 OTU_LOM 时的排查 (对应原文步骤1-a/b/c) | 源 p372\n"
               "每项处理后判断告警是否消除, 已消除即结束", x=100, y=40, w=800, h=36)

    QX = 200; AX = 560; Y0 = 80; DY = 95
    start = p.add_node("进入子流程\n(已确认单波上告)", STYLE_START, x=QX-20, y=Y0, w=240, h=40)

    # a: FEC 类型一致?
    q_a = p.add_node("a.两块对接单盘\nFEC 类型一致?", STYLE_DECISION, x=QX, y=Y0+55, w=200, h=75)
    a_a = p.add_node("排查不一致原因\n使两块单盘\nFEC 类型保持一致", STYLE_ACTION, x=AX, y=Y0+58, w=210, h=65)

    # b: 光口硬件环回后告警消失?
    q_b = p.add_node("b.对上报告警光口\n硬件环回后告警消失?", STYLE_DECISION, x=QX, y=Y0+55+DY, w=200, h=75)
    a_b = p.add_node("告警不消失\n更换光模块和单盘", STYLE_ACTION, x=AX, y=Y0+58+DY, w=210, h=65)

    # c: 输入光功率正常? -> 公共光功率检查 -> 结果判断
    q_c = p.add_node("c.输入光功率及信噪比\n在正常范围内?", STYLE_DECISION, x=QX, y=Y0+55+2*DY, w=200, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(测量并分流 IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=AX, y=Y0+58+2*DY, w=230, h=65, link="pub_opwr")
    q_c2 = p.add_node("光功率步骤后\n告警消除?", STYLE_DECISION, x=QX, y=469, w=200, h=75)
    end_ok_c = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=AX, y=472, w=230, h=65)

    # 末尾兜底
    qy_end = Y0 + 55 + 4*DY + 10
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=QX-10, y=574, w=220, h=75)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=AX, y=579, w=210, h=60)
    ret   = p.add_node("返回主流程", STYLE_JUMP, x=QX-10, y=684, w=220, h=45, link="otulom_main")

    warn = p.add_node("注意\n环回操作会中断\n环回点业务\n操作时需关注\n业务影响", STYLE_WARN, x=10, y=Y0+55, w=180, h=90)

    # ====== 边 ======
    p.add_edge(start, q_a, src_side="bottom", tgt_side="top")
    # a
    p.add_edge(q_a, a_a, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_a, q_a, src_side="top", tgt_side="right", points=[(AX+105, Y0+55-3), (QX+200, Y0+55-3)])
    p.add_edge(q_a, q_b, label="是", src_side="bottom", tgt_side="top")
    # b
    p.add_edge(q_b, a_b, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_b, q_b, src_side="top", tgt_side="right", points=[(AX+105, Y0+55+DY-3), (QX+200, Y0+55+DY-3)])
    p.add_edge(q_b, q_c, label="是", src_side="bottom", tgt_side="top")
    # c: 异常 -> 光功率子流程 -> 判断消除; 正常 -> 旁路至 q_c2
    p.add_edge(q_c, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q_c2, src_side="bottom", tgt_side="top")
    p.add_edge(q_c, q_c2, label="是", src_side="bottom", tgt_side="left",
               points=[(QX+100, Y0+55+2*DY+75), (QX+100, Y0+55+3*DY-20), (QX-40, Y0+55+3*DY-20), (QX-40, Y0+55+3*DY+37)])
    p.add_edge(q_c2, end_ok_c, label="是,已消除", src_side="right", tgt_side="left")
    p.add_edge(q_c2, q_end, label="否", src_side="bottom", tgt_side="top")
    # 末尾
    p.add_edge(q_end, end_b, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_end, ret, label="否,已消除", src_side="bottom", tgt_side="top")
    return p


def build_otulom_multi():
    p = Page("otulom_multi")
    p.add_title("OTU_LOM - 多波-线路故障排查", x=250, y=15, w=640)
    p.add_note("多波上告 OTU_LOM, 判断为线路故障 (对应原文步骤1多波分支) | 参考线路故障排查现象分流\n"
               "每个现象处理后判断告警是否消除, 已消除即结束", x=120, y=52, w=940, h=36)

    # 单跳: 判定为线路故障 -> 跳公共子流程「线路故障排查」(现象1-5, 合并原光纤中断+多现象)
    QX = 180; AX = 520; Y0 = 85; EX = 790

    start = p.add_node("进入子流程\n(已确认多波上告, 判定为线路故障)", STYLE_START, x=160, y=Y0, w=240, h=40)
    j1 = p.add_node("公共子流程: 线路故障排查\n(现象1-5)", STYLE_JUMP, x=AX-20, y=Y0+60, w=240, h=55, link="pub_linefault")
    d1 = p.add_node("线路排查后\n告警消除?", STYLE_DECISION, x=AX-20, y=Y0+150, w=200, h=65)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=EX, y=Y0+140, w=180, h=55)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=QX-100, y=Y0+280, w=200, h=60)

    p.add_edge(start, j1, src_side="bottom", tgt_side="top")
    p.add_edge(j1, d1, src_side="bottom", tgt_side="top")
    p.add_edge(d1, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(d1, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("otulom_main", "OTU_LOM-主流程", build_otulom_main),
    ("otulom_single", "OTU_LOM-单波排查", build_otulom_single),
    ("otulom_multi", "OTU_LOM-多波-线路故障排查", build_otulom_multi),
]
INDEX_ENTRIES = [
    ('OTU_LOM 告警\n(3 子页面)', "otulom_main", "left"),
]
