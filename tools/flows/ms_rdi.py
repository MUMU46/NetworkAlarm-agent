# -*- coding: utf-8 -*-
"""
flows/ms_rdi.py — MS_RDI 告警(复用段远端缺陷指示, SDH/VC 伴随告警)处理流程。
源: 02-告警处理/MS_RDI.md (章节 6.155, p308)。

MS_RDI 为复用段远端缺陷指示(K2 b6~b8=110), 由检测到 MS_AIS 的对端站通过复用段
开销向上游回传, 故 MS_RDI 上报点本身非故障点, 应定位对端/本端复用段缺陷并处理。
处理核心按上报位置分流:
支路盘上报 -> 客户侧输入信号含 MS_RDI 或本端支路盘故障, 尾纤环回 Client 口
   (注意接收功率)定位: 消失 -> 排除客户侧设备故障; 未消失 -> 本端单盘故障换光模块/机盘。
线路盘上报 -> 优先查 OCH/OTU/SM/ODUk 性能劣化告警(光接口 IOP_LOW/IOP_HIGH 跳公共
   光功率检查; FEC/SM_BIP8/PM_BIP8 振荡告警均有独立流程页, 跳代表性告警处理) 与再生段告警
   (RS_SD/RS_UAS/RS_ES等均有流程页, RS_SD 跳其处理), 逐项判消除;
   全部未消除 -> 跳环回定位子流程 msrdi_loop。
环回定位(步骤2-3): 环回本端线路盘(注意接收功率) -> 未消失换本端线路盘/消失转对端;
   再环回对端线路盘 -> 消失换对端线路盘/未消失判为线路故障(参考线路故障排查)。

四页面(key 前缀 msrdi):
  - msrdi_main  定位 -> 上报位置分流(支路盘/线路盘); 两路均跳子流程; 汇聚判消除, 仍存在联系售后
  - msrdi_trib  支路盘排查(步骤1): 环回 Client 口 + 公共光功率检查 -> 消失判断 -> 排除客户设备/换支路盘
  - msrdi_line  线路盘告警排查(步骤1): 光接口 IOP_LOW/IOP_HIGH(跳公共光功率) + 振荡告警/再生段告警
                (均有独立流程页, 跳代表性告警处理) 逐项判消除, 全部未消除 -> 跳环回定位子流程 msrdi_loop
  - msrdi_loop  环回定位(步骤2-3): 本端环回 -> 对端环回, 各经公共光功率检查与消失判断;
                末尾判消除, 未解决返回主流程
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_msrdi_main():
    p = Page("msrdi_main")
    p.add_title("MS_RDI 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("次要告警 | 复用段远端缺陷指示(K2 b6~b8=110), 对端复用段故障回传, 上报点非故障点 | 源: 02-告警处理/MS_RDI.md p308\n"
               "按上报位置分流: 支路盘环回 Client 口定位; 线路盘优先查 OCH/OTU/SM/ODUk 与再生段告警再环回定位; 仍存在联系售后",
               x=140, y=52, w=840, h=36)

    CX = 430

    # ---- 顶部: 收到告警 -> 定位 -> 位置分流 ----
    start = p.add_node("收到 MS_RDI 告警\n(复用段远端缺陷指示)", STYLE_START, x=CX-130, y=85, w=260, h=50)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=160, w=280, h=50)
    q_loc = p.add_node("告警上报位置?\n(支路盘 / 线路盘)", STYLE_DECISION, x=CX-130, y=235, w=260, h=90)

    # ---- 支路盘分支(左列): 跳支路盘排查子流程 ----
    j_trib = p.add_node("子流程: 支路盘排查\n(环回 Client 口, 步骤1)", STYLE_JUMP, x=20, y=400, w=280, h=70, link="msrdi_trib")

    # ---- 线路盘分支(右列): 跳线路盘告警排查子流程 ----
    j_line = p.add_node("子流程: 线路盘告警排查\n(OCH/OTU/SM/ODUk+RS, 步骤1)", STYLE_JUMP, x=540, y=400, w=320, h=70, link="msrdi_line")

    # ---- 两路汇聚: 结果判断 ----
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=555, w=220, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=620, y=570, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-110, y=700, w=220, h=70)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_loc, src_side="bottom", tgt_side="top")
    # 位置分流: 支路盘(左出) / 线路盘(右出), 横到各自跳转顶
    p.add_edge(q_loc, j_trib, label="支路盘", src_side="left", tgt_side="top", points=[(160, 280)])
    p.add_edge(q_loc, j_line, label="线路盘", src_side="right", tgt_side="top", points=[(700, 282)])
    # 两路跳转 -> 汇聚结果判断(j_trib 左侧入 / j_line 顶部入, 不同边避免方向冲突)
    p.add_edge(j_trib, q_done, src_side="bottom", tgt_side="left", points=[(160, 600)])
    p.add_edge(j_line, q_done, src_side="bottom", tgt_side="top", points=[(700, 510), (430, 510)])
    # 结果: 是(消除)->end_ok (右出直入); 否(仍存在)->end_b 售后 (下出直入)
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_msrdi_trib():
    p = Page("msrdi_trib")
    p.add_title("MS_RDI - 支路盘排查", x=250, y=15, w=660)
    p.add_note("子流程: 支路盘上报 MS_RDI, 客户侧输入含 MS_RDI 或本端支路盘故障 (对应原文支路盘步骤1) | 源: 02-告警处理/MS_RDI.md p308\n"
               "尾纤环回 Client 口(注意接收功率, 复用公共-光功率检查) -> 消失判断: 消失排除客户侧设备故障; 未消失换光模块/支路盘",
               x=110, y=52, w=900, h=36)

    CX = 360

    start = p.add_node("进入子流程\n(支路盘上报 MS_RDI)", STYLE_START, x=CX-110, y=80, w=220, h=45)
    a_loop = p.add_node("用尾纤环回 Client 口业务信号\n(注意 Client 口接收功率)", STYLE_ACTION, x=CX-140, y=145, w=280, h=60)
    j_opwr = p.add_node("测 Client 口接收光功率\n(公共子流程: 光功率检查)", STYLE_JUMP, x=CX-140, y=230, w=280, h=55, link="pub_opwr")
    q_gone = p.add_node("环回后\nMS_RDI 消失?", STYLE_DECISION, x=CX-110, y=305, w=220, h=75)

    # 消失判断两出口: 否(未消失)->本端单盘故障(左); 是(消失)->排除客户侧设备故障(右)
    a_board = p.add_node("告警未消失: 本端单盘故障\n更换光模块或支路盘", STYLE_ACTION, x=20, y=420, w=250, h=70)
    a_client = p.add_node("告警消失: 客户侧输入含 MS_RDI\n排除客户侧设备故障", STYLE_ACTION, x=460, y=420, w=270, h=70)

    # 汇聚结果判断
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=560, w=220, h=80)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=580, y=570, w=200, h=60)
    # 未消除转线路盘告警排查 (SOP 4-A 分支: 子流程处理完毕仍存在 -> 步骤 4-B; 2026-08-30 补)
    ret = p.add_node("未消除\n转: 线路盘告警排查(4-B)", STYLE_JUMP, x=CX-110, y=695, w=220, h=55, link="msrdi_line")

    # ---- 边 ----
    p.add_edge(start, a_loop, src_side="bottom", tgt_side="top")
    p.add_edge(a_loop, j_opwr, src_side="bottom", tgt_side="top")
    p.add_edge(j_opwr, q_gone, src_side="bottom", tgt_side="top")
    # 消失判断: 否(左)->a_board; 是(右)->a_client
    p.add_edge(q_gone, a_board, label="否", src_side="left", tgt_side="top", points=[(145, 342)])
    p.add_edge(q_gone, a_client, label="是", src_side="right", tgt_side="top", points=[(595, 342)])
    # 两出口 -> 汇聚结果判断(a_board 左侧入 / a_client 顶部入, 不同边避免方向冲突)
    p.add_edge(a_board, q_done, src_side="bottom", tgt_side="left", points=[(145, 600)])
    p.add_edge(a_client, q_done, src_side="bottom", tgt_side="top", points=[(595, 545), (360, 545)])
    # 结果: 是(消除)->end_ok; 否(仍存在)->ret 返回主流程
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, ret, label="否", src_side="bottom", tgt_side="top")
    return p


def build_msrdi_line():
    p = Page("msrdi_line")
    p.return_node = (910, 770)
    p.add_title("MS_RDI - 线路盘告警排查", x=180, y=15, w=760)
    p.add_note("子流程: 线路盘上报 MS_RDI, 优先查 OCH/OTU/SM/ODUk 性能劣化告警与再生段告警并参照处理 (对应原文线路盘步骤1) | 源: 02-告警处理/MS_RDI.md p308\n"
               "光接口 IOP_LOW/IOP_HIGH(跳公共-光功率检查) -> FEC/SM_BIP8/PM_BIP8 振荡告警(均有独立流程页, 跳代表性告警处理) ->\n"
               "再生段 RS_SD(RS_SD 有流程页跳其处理; 越限族另有 RS 误码越限类告警处理页), 各判 MS_RDI 消除; 全部未消除 -> 跳环回定位子流程(步骤2-3)",
               x=90, y=52, w=900, h=48)

    CX = 360

    start = p.add_node("进入子流程\n(线路盘上报 MS_RDI)", STYLE_START, x=240, y=110, w=240, h=45)

    # ---- 告警排查链: 跳转(或动作) -> 判断消除? ----
    # 项1: 光接口告警 IOP_LOW/IOP_HIGH -> 跳公共光功率检查
    j_opwr = p.add_node("排查光接口告警\nIOP_LOW / IOP_HIGH", STYLE_JUMP, x=CX-140, y=180, w=280, h=48, link="pub_opwr")
    q1 = p.add_node("处理后\nMS_RDI 消除?", STYLE_DECISION, x=CX-110, y=245, w=220, h=70)

    # 项2: FEC/SM_BIP8/PM_BIP8 振荡告警(无独立流程页, action 承载)
    a_osc = p.add_node("子流程: FEC_C_SD 告警处理\n(振荡类: FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD 均已有流程)", STYLE_JUMP, x=CX-140, y=350, w=280, h=65, link="feccsd_main")
    q2 = p.add_node("处理后\nMS_RDI 消除?", STYLE_DECISION, x=CX-110, y=430, w=220, h=70)

    # 项3: 再生段告警 RS_SD/RS_UAS/RS_ES等(无独立流程页, action 承载)
    a_rs = p.add_node("子流程: RS_SD 告警处理\n(RS_SES/ES/BBE/UAS_LIMIT 越限族\n另有 RS 误码越限类告警处理-主流程)", STYLE_JUMP, x=CX-140, y=530, w=280, h=65, link="rssd_main")
    q3 = p.add_node("处理后\nMS_RDI 消除?", STYLE_DECISION, x=CX-110, y=620, w=220, h=70)

    # ---- 终止/续接节点 ----
    # end_ok 置于所有 q 节点之下, 使各"是"分支的入口横线(l_a~l_c)远离 q3 出口横线, 避免共线重叠
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=670, y=440, w=190, h=60)
    # 全部未消除 -> 跳环回定位子流程(步骤2-3)
    j_loop = p.add_node("子流程: 环回定位\n(本端/对端机盘, 步骤2-3)", STYLE_JUMP, x=CX-140, y=730, w=280, h=55, link="msrdi_loop")

    # ---- 边 ----
    p.add_edge(start, j_opwr, src_side="bottom", tgt_side="top")
    # 否(仍存在)链: 每个判断 -> 下一项
    p.add_edge(j_opwr, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, a_osc, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_osc, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, a_rs, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_rs, q3, src_side="bottom", tgt_side="top")
    # 末项仍存在 -> 续接环回定位子流程
    p.add_edge(q3, j_loop, label="否", src_side="bottom", tgt_side="top")

    # 是(消除)->告警消除: 3 条经右侧独立 x 通道汇聚入 end_ok 左侧(l_a/l_b/l_c), 避免共线与穿入
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="l_a")
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="l_b")
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_c")
    return p


def build_msrdi_loop():
    p = Page("msrdi_loop")
    p.add_title("MS_RDI - 环回定位", x=250, y=15, w=660)
    p.add_note("子流程: 告警排查后 MS_RDI 仍存在, 用环回法定位本端/对端线路盘故障 (对应原文线路盘步骤2-3) | 源: 02-告警处理/MS_RDI.md p308\n"
               "步骤2 环回本端线路盘光口(注意接收功率, 复用公共-光功率检查): 未消失换本端线路盘/消失转对端;\n"
               "步骤3 环回对端线路盘: 消失换对端线路盘/未消失判为线路故障(参考线路故障排查); 末尾判消除, 未解决返回主流程",
               x=70, y=52, w=940, h=48)

    CX = 460

    start = p.add_node("进入子流程\n(环回定位, 步骤2-3)", STYLE_START, x=CX-110, y=140, w=220, h=45)

    # ---- 步骤2: 环回本端线路盘光口 ----
    a_loop_local = p.add_node("用尾纤环回本端线路盘光口信号\n(注意光口接收功率)", STYLE_ACTION, x=CX-140, y=205, w=280, h=55)
    j_opwr_local = p.add_node("测光口接收光功率\n(公共子流程: 光功率检查)", STYLE_JUMP, x=CX-140, y=285, w=280, h=50, link="pub_opwr")
    q_local = p.add_node("环回后\nMS_RDI 消失?", STYLE_DECISION, x=CX-110, y=360, w=220, h=75)
    # 否(未消失)->本端线路盘故障(左 detour)
    a_replace_local = p.add_node("告警未消失: 本端线路盘故障\n更换光模块或本端线路盘", STYLE_ACTION, x=20, y=365, w=240, h=65)

    # ---- 步骤3: 环回对端线路盘(是/消失 -> 继续) ----
    a_loop_peer = p.add_node("告警消失: 对对端线路盘环回\n(注意光口接收功率)", STYLE_ACTION, x=CX-140, y=475, w=280, h=60)
    j_opwr_peer = p.add_node("测光口接收光功率\n(公共子流程: 光功率检查)", STYLE_JUMP, x=CX-140, y=560, w=280, h=50, link="pub_opwr")
    q_peer = p.add_node("环回后\nMS_RDI 消失?", STYLE_DECISION, x=CX-110, y=635, w=220, h=75)
    # 是(消失)->对端线路盘故障(左 detour)
    a_replace_peer = p.add_node("告警消失: 对端线路盘故障\n更换光模块或对端线路盘", STYLE_ACTION, x=20, y=640, w=240, h=65)
    # 否(未消失)->线路故障, 参考线路故障排查(公共子流程)
    j_linefault = p.add_node("告警未消失: 线路故障\n参考线路故障排查(公共子流程)", STYLE_JUMP, x=CX-140, y=750, w=280, h=55, link="pub_linefault")

    # ---- 汇聚结果判断 ----
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=855, w=220, h=80)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=640, y=865, w=200, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=CX-110, y=975, w=220, h=55, link="msrdi_main")

    # ---- 边 ----
    # 步骤2 主链
    p.add_edge(start, a_loop_local, src_side="bottom", tgt_side="top")
    p.add_edge(a_loop_local, j_opwr_local, src_side="bottom", tgt_side="top")
    p.add_edge(j_opwr_local, q_local, src_side="bottom", tgt_side="top")
    # q_local: 否(左)->a_replace_local; 是(下)->a_loop_peer(步骤3)
    p.add_edge(q_local, a_replace_local, label="否", src_side="left", tgt_side="right")
    p.add_edge(q_local, a_loop_peer, label="是", src_side="bottom", tgt_side="top")
    # 步骤3 主链
    p.add_edge(a_loop_peer, j_opwr_peer, src_side="bottom", tgt_side="top")
    p.add_edge(j_opwr_peer, q_peer, src_side="bottom", tgt_side="top")
    # q_peer: 是(左)->a_replace_peer; 否(下)->j_linefault
    p.add_edge(q_peer, a_replace_peer, label="是", src_side="left", tgt_side="right")
    p.add_edge(q_peer, j_linefault, label="否", src_side="bottom", tgt_side="top")
    # j_linefault -> q_done(主链直下)
    p.add_edge(j_linefault, q_done, src_side="bottom", tgt_side="top")

    # 两个换盘动作 -> q_done: 经左侧独立 x 通道(避开彼此与主链), 入 q_done 左侧错位锚点 l_a/l_c
    # a_replace_local: 左出 -> x=10 通道下 -> 水平入 q_done 左侧 l_a(entryY=0.2 -> y=871), 末段正交避免斜穿
    p.add_edge(a_replace_local, q_done, anchors="exitX=0;exitY=0.5;entryX=0;entryY=1;", points=[(10, 398), (10, 915)])
    # a_replace_peer: 下出 -> x=140 通道下 -> 水平入 q_done 左侧 l_c(entryY=0.6 -> y=903)
    p.add_edge(a_replace_peer, q_done, src_side="bottom", tgt_side="left", points=[(140, 895)])

    # 结果: 是(消除)->end_ok; 否(仍存在)->ret 返回主流程
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("msrdi_main", "MS_RDI-主流程", build_msrdi_main),
    ("msrdi_trib", "MS_RDI-支路盘排查", build_msrdi_trib),
    ("msrdi_line", "MS_RDI-线路盘告警排查", build_msrdi_line),
    ("msrdi_loop", "MS_RDI-环回定位", build_msrdi_loop),
]
INDEX_ENTRIES = [
    ('MS_RDI 告警\n(4 子页面)', "msrdi_main", "left"),
]
