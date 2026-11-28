# -*- coding: utf-8 -*-
"""
flows/ms_sd.py — MS_SD 告警(复用段信号劣化)处理流程。源: 02-告警处理/MS_SD.md (章节 6.156, p310)。

MS_SD: SDH 载荷的 B2 误码率大于网管设定的复用段信号劣化门限(默认 10-5, 可设 10-5~10-9)
而低于 MS_EXC 门限时上报。次要告警, 所传送业务质量劣化。支持 VC 功能的支路盘 Client 口、
线路盘 FTP-VSDH 端口接入 SDH 业务信号时可能上报; 配置复用段保护时会触发保护倒换,
可能伴随 MS_EXC 和 MS_UAS/ES/SES/BBE_LIMIT 等复用段告警。

按告警位置(支路Client口/线路盘)分流, 不压缩逻辑(原文每步判断/动作/回检完整保留):
  - 主流程: 定位 -> 告警位置分流 -> 子流程跳转 -> 处理后判消除, 仍存在联系售后
  - 支路口排查(原文支路盘步骤1-4): 先查再生段告警(RS_SD/RS_UAS/RS_ES等, RS_SD有独立
    流程页其余用 action 承载) -> Client口接收光功率(异常复用 pub_opwr) -> 尾纤环回
    Client口(消失排除客户侧设备及连接/未消失换光模块或机盘) -> 网管MS_SD门限设置
  - 线路盘排查(原文线路盘步骤1-4): 查OCH/OTU/SM/ODUk层性能劣化告警(表6-8 IOP/FEC_C_SD/
    FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD, 同层均有独立流程页, 用代表性跳转承载) -> 再查再生段告警
    (RS_SD 与 RS 越限族均有独立流程页)
    -> 环回本端线路盘(消失转对端环回/未消失换本端盘) -> 环回对端线路盘(消失换对端盘
    /未消失判线路故障引用 pub_linefault) -> 网管MS_SD门限设置
key 前缀 mssd(主流程 mssd_main), 避免与 ms_/msais/msrdi/msexc/mslimit 冲突。
原文线路盘步骤2/3中"观察 MS_EXC 告警是否消失"为原文笔误, 流程图按语义写"告警消失"。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_mssd_main():
    p = Page("mssd_main")
    p.add_title("MS_SD 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("次要告警 | 复用段B2误码率超劣化门限(默认10-5, 低于MS_EXC门限), 业务质量劣化 | 源: 02-告警处理/MS_SD.md p310 (章节 6.156)\n"
               "按告警位置(支路Client口/线路盘)分流排查, 子流程处理后判断告警是否消除, 仍存在联系售后; 配置复用段保护时触发保护倒换", x=140, y=52, w=860, h=36)

    CX = 460
    start = p.add_node("收到 MS_SD 告警\n(复用段B2误码超劣化门限)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    q_loc = p.add_node("告警位置?\n(支路Client口还是线路盘)", STYLE_DECISION, x=CX-130, y=260, w=260, h=90)

    j_client = p.add_node("子流程: 支路口排查\n(再生段/光功率/环回/换盘/门限)", STYLE_JUMP, x=CX+150, y=330, w=300, h=55, link="mssd_client")
    j_line = p.add_node("子流程: 线路盘排查\n(层告警/环回定位/门限)", STYLE_JUMP, x=CX-450, y=330, w=300, h=55, link="mssd_line")

    q_done = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=470, w=200, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+210, y=585, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-390, y=585, w=190, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_loc, src_side="bottom", tgt_side="top")
    p.add_edge(q_loc, j_client, label="支路Client口", src_side="right", tgt_side="top")
    p.add_edge(q_loc, j_line, label="线路盘", src_side="left", tgt_side="top")
    p.add_edge(j_client, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(j_line, q_done, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;")
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top", points=[(CX+295, 515)])
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="top", points=[(CX-295, 515)])
    return p


def build_mssd_client():
    p = Page("mssd_client")
    p.add_title("MS_SD - 支路口排查", x=250, y=15, w=640)
    p.add_note("支路盘 Client 口产生 MS_SD 的排查 (对应原文支路盘步骤1-4) | 源 p310\n"
               "先处理再生段告警; 光功率异常复用公共子流程 pub_opwr; 环回定位客户侧/换盘; 末尾检查网管MS_SD门限", x=140, y=52, w=860, h=36)
    p.add_note("提示: 进行环回操作时业务会中断 (原文)", x=610, y=152, w=380, h=20)

    QX = 200; AX = 480; EX = 790
    start = p.add_node("进入子流程\n(告警在支路Client口)", STYLE_START, x=170, y=120, w=240, h=40)

    # 步骤1: 是否有再生段告警 (判断+处理+回检)
    q1 = p.add_node("有再生段告警?\n(RS_SD/RS_UAS/RS_ES等)", STYLE_DECISION, x=185, y=183, w=210, h=75)
    a1 = p.add_node("子流程: RS_SD 告警处理\n(RS_SES/ES/BBE/UAS_LIMIT 越限族\n另有 RS 误码越限类告警处理-主流程)", STYLE_JUMP, x=470, y=188, w=220, h=65, link="rssd_main")

    # 步骤2: Client口接收光功率 -> 公共光功率检查 -> 处理后判断
    q2 = p.add_node("Client口接收光功率\n在接收灵敏度范围内?", STYLE_DECISION, x=185, y=290, w=210, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=470, y=295, w=230, h=65, link="pub_opwr")
    q2b = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=185, y=400, w=210, h=75)

    # 步骤3: 尾纤环回 Client口 (动作->判断->两分支处理)
    a_lb = p.add_node("尾纤环回 Client口\n业务信号(注意接收功率正常)", STYLE_ACTION, x=185, y=510, w=210, h=65)
    q_lb = p.add_node("环回后\n告警消失?", STYLE_DECISION, x=185, y=600, w=210, h=75)
    a_cust = p.add_node("排除客户侧设备\n及至支路口连接故障", STYLE_ACTION, x=475, y=605, w=220, h=65)
    a_mod = p.add_node("更换光模块(支持\n热插拔)或机盘", STYLE_ACTION, x=185, y=720, w=210, h=70)

    # 步骤4: 网管 MS_SD 门限设置
    q_thr = p.add_node("网管MS_SD门限\n设置合适?", STYLE_DECISION, x=185, y=812, w=210, h=75)
    a_thr = p.add_node("调整MS_SD门限\n(主拓扑-网元-机盘操作树\n-SDH门限管理-复用段门限设置)", STYLE_ACTION, x=470, y=817, w=220, h=65)

    # 结束
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=180, y=930, w=220, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=780, y=607.5, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=170, y=1030, w=240, h=55, link="mssd_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤1: 再生段告警 (判断+处理+回检)
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, anchors="exitX=0.5;exitY=0;entryX=0.786;entryY=0.267;")
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    # 步骤2: 光功率 (j_opwr 回检水平段 y=317.5, 与 q2b->end_ok 水平段 y=327.5 错开)
    p.add_edge(q2, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q2b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q2, q2b, label="是,正常", src_side="bottom", tgt_side="top")
    p.add_edge(q2b, a_lb, label="否", src_side="bottom", tgt_side="top")
    # 步骤3: 环回
    p.add_edge(a_lb, q_lb, src_side="bottom", tgt_side="top")
    p.add_edge(q_lb, a_cust, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_lb, a_mod, label="否", src_side="bottom", tgt_side="top")
    # 步骤4: 门限 (a_thr 水平段 y=700 入 q_end 右沿下方, 与 q_end->end_ok y=717.5 错开)
    p.add_edge(a_mod, q_thr, src_side="bottom", tgt_side="top")
    p.add_edge(q_thr, a_thr, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_thr, q_end, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q_thr, q_end, label="是", src_side="bottom", tgt_side="top")
    # 各"已消除"边 -> end_ok (三边分别入 top/left/right, 避免方向冲突)
    p.add_edge(q2b, end_ok, label="是,已消除", src_side="right", tgt_side="top")
    # a_cust -> q_thr (SOP 4-A-4: 消除/未消除均需检查网管门限, 消失侧不直落结束)
    p.add_edge(a_cust, q_thr, src_side="bottom", tgt_side="right",
               points=[(585, 700), (430, 700), (430, 849)])
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="bottom",
               points=[(870, 967.5)])
    # 末尾
    p.add_edge(q_end, ret, label="是", src_side="bottom", tgt_side="top")
    return p


def build_mssd_line():
    p = Page("mssd_line")
    p.add_title("MS_SD - 线路盘排查", x=250, y=15, w=640)
    p.add_note("线路盘产生 MS_SD 的排查 (对应原文线路盘步骤1-4) | 源 p310\n"
               "先查层性能劣化告警(表6-8)与再生段告警; 两级环回(本端/对端)定位故障盘或线路; 线路故障引用 pub_linefault; 末尾检查网管MS_SD门限", x=140, y=52, w=860, h=36)
    p.add_note("提示: 进行环回操作时业务会中断 (原文)", x=520, y=110, w=380, h=20)

    # 左列(QX)主诊断链; 右列(AX)层告警/换盘/门限; j_fiber 置最右(FX)避开换盘->门限通道
    QX = 200; AX = 560; FX = 820
    start = p.add_node("进入子流程\n(告警在线路盘)", STYLE_START, x=95, y=120, w=240, h=40)

    # 步骤1-a: OCH/OTU/SM/ODUk层性能劣化告警 (判断+处理+回检)
    q1 = p.add_node("OCH/OTU/SM/ODUk层\n有性能劣化告警?", STYLE_DECISION, x=100, y=192, w=230, h=80)
    a1 = p.add_node("子流程: FEC_C_SD 告警处理\n(同层: FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD 均已有流程)", STYLE_JUMP, x=470, y=197, w=230, h=70, link="feccsd_main")

    # 步骤1-b: 再生段告警 (判断+处理+回检)
    # 光接口告警分支 (2026-08-30 补: SOP 表6-8 光接口行 IOP_LOW/IOP_HIGH -> 光功率检查)
    q_iop = p.add_node("有光接口告警?\n(IOP_LOW/IOP_HIGH)", STYLE_DECISION, x=100, y=300, w=230, h=75)
    j_iop = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=470, y=305, w=230, h=65, link="pub_opwr")

    q2 = p.add_node("有再生段告警?\n(RS_SD/RS_UAS/RS_ES等)", STYLE_DECISION, x=100, y=420, w=230, h=80)
    a2 = p.add_node("子流程: RS_SD 告警处理\n(RS_SES/ES/BBE/UAS_LIMIT 越限族\n另有 RS 误码越限类告警处理-主流程)", STYLE_JUMP, x=470, y=425, w=230, h=70, link="rssd_main")

    # 步骤2: 尾纤环回本端线路盘 (动作->判断)
    a_lb1 = p.add_node("尾纤环回本端线路盘信号\n(注意光口接收功率正常)", STYLE_ACTION, x=100, y=535, w=230, h=65)
    q_lb1 = p.add_node("本端环回后\n告警消失?", STYLE_DECISION, x=110, y=625, w=210, h=80)

    # 步骤3: 尾纤环回对端线路盘 (动作->判断)
    a_lb2 = p.add_node("尾纤环回对端线路盘信号\n(注意光口接收功率正常)", STYLE_ACTION, x=100, y=735, w=230, h=65)
    q_lb2 = p.add_node("对端环回后\n告警消失?", STYLE_DECISION, x=110, y=825, w=210, h=80)

    # 右列: 本端盘换盘 / 对端盘换盘; 线路故障引用 pub_linefault 置最右列
    a_local = p.add_node("本端线路盘故障\n更换本端光模块/机盘", STYLE_ACTION, x=470, y=632.5, w=220, h=65)
    a_peer = p.add_node("对端线路盘故障\n更换对端光模块/机盘", STYLE_ACTION, x=470, y=832.5, w=220, h=65)
    j_fiber = p.add_node("线路故障\n引用: 公共-线路故障排查", STYLE_JUMP, x=115, y=945, w=200, h=65, link="pub_linefault")

    # 步骤4: 网管 MS_SD 门限设置 (换盘路径汇入; 门限调整 a_thr 置左列)
    q_thr = p.add_node("网管MS_SD门限\n设置合适?", STYLE_DECISION, x=470, y=1035, w=220, h=75)
    a_thr = p.add_node("调整MS_SD门限\n(主拓扑-网元-机盘操作树\n-SDH门限管理-复用段门限设置)", STYLE_ACTION, x=100, y=1040, w=240, h=65)

    # 末尾结果判断
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=470, y=1145, w=220, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=780, y=1152.5, w=200, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=470, y=1255, w=220, h=55, link="mssd_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤1-a: 层告警 (判断+处理+回检)
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q1, q_iop, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_iop, j_iop, label="是", src_side="right", tgt_side="left")
    p.add_edge(j_iop, q_iop, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q_iop, q2, label="否", src_side="bottom", tgt_side="top")
    # 步骤1-b: 再生段告警 (判断+处理+回检)
    p.add_edge(q2, a2, label="是", src_side="right", tgt_side="left")
    p.add_edge(a2, q2, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q2, a_lb1, label="否", src_side="bottom", tgt_side="top")
    # 步骤2: 本端环回 (未消失换本端盘; 消失转对端环回)
    p.add_edge(a_lb1, q_lb1, src_side="bottom", tgt_side="top")
    p.add_edge(q_lb1, a_local, label="否,未消失", src_side="right", tgt_side="left")
    p.add_edge(q_lb1, a_lb2, label="是", src_side="bottom", tgt_side="top")
    # 步骤3: 对端环回 (消失换对端盘; 未消失线路故障引用 pub_linefault)
    p.add_edge(a_lb2, q_lb2, src_side="bottom", tgt_side="top")
    p.add_edge(q_lb2, a_peer, label="是,消失", src_side="right", tgt_side="left")
    p.add_edge(q_lb2, j_fiber, label="否,未消失", src_side="bottom", tgt_side="top")
    # 换盘路径 -> 门限判断: a_local 经最右 x=1080 通道下行(避开 a_peer); a_peer 直下
    p.add_edge(a_local, q_thr, src_side="right", tgt_side="right")
    p.add_edge(a_peer, q_thr, src_side="bottom", tgt_side="top")
    # 线路故障 -> 返回主流程 (经 x=800 干净通道下行, 避开 q_thr/q_end/end_ok)
    # 线路故障处理完后回门限检查 (SOP 4-B-4 为链路统一兜底, 不直返主流程)
    p.add_edge(j_fiber, q_thr, src_side="right", tgt_side="left",
               points=[(400, 977), (400, 1072)])
    # 步骤4: 门限
    p.add_edge(q_thr, a_thr, label="否", src_side="left", tgt_side="right")
    p.add_edge(a_thr, q_end, src_side="bottom", tgt_side="left")
    p.add_edge(q_thr, q_end, label="是", src_side="bottom", tgt_side="top")
    # 末尾: 已消除 -> end_ok; 仍存在 -> ret
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="left")
    p.add_edge(q_end, ret, label="是,仍存在", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("mssd_main", "MS_SD-主流程", build_mssd_main),
    ("mssd_client", "MS_SD-支路口排查", build_mssd_client),
    ("mssd_line", "MS_SD-线路盘排查", build_mssd_line),
]
INDEX_ENTRIES = [
    ('MS_SD 告警\n(3 子页面)', "mssd_main", "left"),
]
