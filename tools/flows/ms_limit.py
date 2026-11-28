# -*- coding: utf-8 -*-
"""
flows/ms_limit.py — MS_SES_LIMIT/MS_ES_LIMIT/MS_BBE_LIMIT/MS_UAS_LIMIT 告警
(复用段误码性能越限类)处理流程。源: 02-告警处理/MS_SES_LIMIT_MS_ES_LIMIT_MS_BBE_LIMIT_MS_UAS_LIMIT.md
(章节 6.157, p315)。

4 个变体共用同一处理流程: 设备对 B2 字节监测产生误码块计数, SES(严重误码秒)/
ES(误码秒)/BBE(误码块)/UAS(不可用秒) 计数超门限即上报。提示告警, 业务存在误码
影响服务质量。支路接口盘 Client 口与支持 VC 功能的线路盘 FTP-VSDH 端口可能上报,
可伴随 MS_SD/MS_EXC 告警; 门限 SES/ES/BBE 可设, UAS 为系统默认。

按告警位置(支路Client口/线路盘)分流, 不压缩逻辑(原文每步判断/动作/回检完整保留):
  - 主流程: 定位 -> 告警位置分流 -> 子流程跳转 -> 处理后判消除, 仍存在联系售后
  - 支路口排查(原文支路盘步骤1-4): 先查再生段告警(RS_SD/RS_ES/SES/BBE/UAS_LIMIT,
    非单一目标用 action 承载并注明) -> Client口接收光功率(异常复用 pub_opwr) ->
    尾纤环回Client口(消失排除客户侧设备及连接/未消失换光模块或机盘) -> 网管复用段门限
  - 线路盘排查(原文线路盘步骤1-4): 查OCH/OTU/SM/PM层性能劣化告警(FEC_C_SD/FEC_D_SD/
    SM_BIP8_SD/PM_BIP8_SD, 同层均有独立流程页, 用代表性跳转承载) -> 再查再生段告警
    (RS_SD 与 RS 越限族 SES/ES/BBE/UAS_LIMIT 均有独立流程页) ->
    本端线路盘接收光功率(异常复用 pub_opwr) -> 尾纤环回对端线路盘信号单级定位
    (消失排除本端线路盘及连接故障换发光模块或机盘/未消失换对端光模块或机盘)
    -> 网管复用段门限
key 前缀 mslimit(主流程 mslimit_main), 避免与 ms_/msais/msrdi/msexc 冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_mslimit_main():
    p = Page("mslimit_main")
    p.add_title("MS 误码越限类告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("提示告警 | 复用段误码性能越限(SES/ES/BBE/UAS 四变体, B2字节误码计数超门限), 业务存在误码 | 源: 02-告警处理/MS_SES_LIMIT_MS_ES_LIMIT_MS_BBE_LIMIT_MS_UAS_LIMIT.md p315 (章节 6.157)\n"
               "按告警位置(支路Client口/线路盘)分流排查, 子流程处理后判断告警是否消除, 仍存在联系售后; 可伴随 MS_SD/MS_EXC 告警", x=140, y=52, w=860, h=36)

    CX = 460
    start = p.add_node("收到 MS 误码越限类告警\n(SES/ES/BBE/UAS_LIMIT)", STYLE_START, x=CX-130, y=120, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=205, w=280, h=55)

    q_loc = p.add_node("告警位置?\n(支路Client口还是线路盘)", STYLE_DECISION, x=CX-130, y=295, w=260, h=90)

    j_client = p.add_node("子流程: 支路口排查\n(再生段/光功率/环回/换盘/门限)", STYLE_JUMP, x=CX+150, y=365, w=300, h=55, link="mslimit_client")
    j_line = p.add_node("子流程: 线路盘排查\n(层告警/光功率/环回定位/门限)", STYLE_JUMP, x=CX-450, y=365, w=300, h=55, link="mslimit_line")

    q_done = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=505, w=200, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+210, y=620, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-390, y=620, w=190, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_loc, src_side="bottom", tgt_side="top")
    p.add_edge(q_loc, j_client, label="支路Client口", src_side="right", tgt_side="top")
    p.add_edge(q_loc, j_line, label="线路盘", src_side="left", tgt_side="top")
    p.add_edge(j_client, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;", points=[(760, 465), (510, 465)])
    p.add_edge(j_line, q_done, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;")
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="top")
    return p


def build_mslimit_client():
    p = Page("mslimit_client")
    p.add_title("MS 误码越限 - 支路口排查", x=250, y=15, w=640)
    p.add_note("支路盘 Client 口产生 MS 误码越限类告警的排查 (对应原文支路盘步骤1-4) | 源 p315\n"
               "先处理再生段告警; 光功率异常复用公共子流程 pub_opwr; 环回定位客户侧/换盘; 末尾检查网管门限(SES/ES/BBE可设, UAS为系统默认)", x=140, y=52, w=860, h=36)
    p.add_note("提示: 进行环回操作时业务会中断 (原文)", x=620, y=137, w=380, h=20)

    QX = 200; AX = 480; EX = 790; Y0 = 75; DY = 85
    start = p.add_node("进入子流程\n(告警在支路Client口)", STYLE_START, x=QX-20, y=97, w=240, h=40)

    # 步骤1: 是否有再生段告警 (判断+处理+回检)
    q1 = p.add_node("有再生段告警?\n(RS_SD/RS_ES/SES/BBE/UAS_LIMIT)", STYLE_DECISION, x=195, y=157, w=210, h=75)
    a1 = p.add_node("子流程: RS_SD 告警处理\n(RS_SES/ES/BBE/UAS_LIMIT 越限族\n另有 RS 误码越限类告警处理-主流程)", STYLE_JUMP, x=AX, y=162, w=220, h=65, link="rssd_main")

    # 步骤2: Client口接收光功率 -> 公共光功率检查 -> 处理后判断
    q2 = p.add_node("Client口接收光功率\n在接收灵敏度范围内?", STYLE_DECISION, x=195, y=248, w=210, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=AX, y=253, w=230, h=65, link="pub_opwr")
    q2b = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=195, y=339, w=210, h=75)

    # 步骤3: 尾纤环回 Client口 (动作->判断->两分支处理)
    a_lb = p.add_node("尾纤环回 Client口\n业务信号(注意接收功率正常)", STYLE_ACTION, x=195, y=440, w=210, h=65)
    q_lb = p.add_node("环回后\n告警消失?", STYLE_DECISION, x=195, y=520.5, w=210, h=75)
    a_cust = p.add_node("排除客户侧设备\n及至支路口连接故障", STYLE_ACTION, x=AX, y=525.5, w=220, h=65)
    a_mod = p.add_node("更换光模块(支持\n热插拔)或机盘", STYLE_ACTION, x=195, y=630, w=210, h=70)

    # 步骤4: 网管性能门限设置 (2026-08-30 补: SOP 4-A-4 门限步此前图中缺失)
    q_thr = p.add_node("网管性能门限\n设置合适?\n(SES/ES/BBE 可设)", STYLE_DECISION, x=195, y=718, w=210, h=80)
    a_thr = p.add_node("调整复用段性能门限\n(主拓扑-网元-机盘操作树\n-SDH门限管理)【网管·高危】", STYLE_ACTION, x=480, y=723, w=220, h=70)
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=185, y=835, w=230, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=EX, y=528, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=175, y=942, w=250, h=55, link="mslimit_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤1: 再生段告警 (判断+处理+回检)
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    # 步骤2: 光功率
    p.add_edge(q2, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q2b, anchors="exitX=0.5;exitY=1;", points=[(595, 338), (358, 338)])
    p.add_edge(q2, q2b, label="是,正常", src_side="bottom", tgt_side="top")
    p.add_edge(q2b, a_lb, label="否", src_side="bottom", tgt_side="top")
    # 步骤3: 环回
    p.add_edge(a_lb, q_lb, src_side="bottom", tgt_side="top")
    p.add_edge(q_lb, a_cust, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_lb, a_mod, label="否", src_side="bottom", tgt_side="top")
    # 换盘 -> 门限判断 -> 末尾判断
    p.add_edge(a_mod, q_thr, src_side="bottom", tgt_side="top")
    p.add_edge(q_thr, a_thr, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_thr, q_end, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q_thr, q_end, label="是", src_side="bottom", tgt_side="top")
    # 各"已消除"边 -> end_ok (三边分别入 top/left/right, 避免方向冲突)
    p.add_edge(q2b, end_ok, label="是,已消除", src_side="right", tgt_side="top")
    p.add_edge(a_cust, end_ok, src_side="right", tgt_side="left")
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="bottom")
    # 末尾
    p.add_edge(q_end, ret, label="是", src_side="bottom", tgt_side="top")
    return p


def build_mslimit_line():
    p = Page("mslimit_line")
    p.add_title("MS 误码越限 - 线路盘排查", x=250, y=15, w=640)
    p.add_note("线路盘产生 MS 误码越限类告警的排查 (对应原文线路盘步骤1-4) | 源 p315\n"
               "先查层性能劣化告警与再生段告警; 光功率异常复用 pub_opwr; 环回对端线路盘单级定位本/对端; 末尾检查网管门限(SES/ES/BBE可设, UAS为系统默认)", x=140, y=52, w=860, h=36)
    p.add_note("提示: 进行环回操作时业务会中断 (原文)", x=610, y=122, w=380, h=20)

    # 左列(QX)主诊断链; 右列(AX)层告警/光功率/换盘; end_ok 置最右(FX)
    QX = 200; AX = 560; FX = 820
    start = p.add_node("进入子流程\n(告警在线路盘)", STYLE_START, x=185, y=102, w=240, h=40)

    # 步骤1-a: OCH/OTU/SM/PM层性能劣化告警 (判断+处理+回检)
    q1 = p.add_node("OCH/OTU/SM/PM层\n有性能劣化告警?", STYLE_DECISION, x=190, y=165, w=230, h=80)
    a1 = p.add_node("子流程: FEC_C_SD 告警处理\n(同层: FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD 均已有流程)", STYLE_JUMP, x=550, y=170, w=230, h=70, link="feccsd_main")

    # 步骤1-b: 再生段告警 (判断+处理+回检)
    q2 = p.add_node("有再生段告警?\n(RS_SD/RS_ES/SES/BBE/UAS_LIMIT)", STYLE_DECISION, x=190, y=280, w=230, h=80)
    a2 = p.add_node("子流程: RS_SD 告警处理\n(RS_SES/ES/BBE/UAS_LIMIT 越限族\n另有 RS 误码越限类告警处理-主流程)", STYLE_JUMP, x=550, y=285, w=230, h=70, link="rssd_main")

    # 步骤2: 本端线路盘接收光功率 -> 公共光功率检查 -> 处理后判断
    q3 = p.add_node("本端线路盘接收光功率\n在接收灵敏度范围内?", STYLE_DECISION, x=QX, y=392.5, w=210, h=80)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=550, y=400, w=230, h=65, link="pub_opwr")
    q3b = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=QX, y=510, w=210, h=80)

    # 步骤3: 尾纤环回对端线路盘信号 (单级定位: 动作->判断->两分支处理)
    a_lb = p.add_node("尾纤环回对端线路盘信号\n(注意光口接收功率正常)", STYLE_ACTION, x=190, y=625, w=230, h=65)
    q_lb = p.add_node("环回后\n告警消失?", STYLE_DECISION, x=QX, y=720, w=210, h=80)
    a_local = p.add_node("排除本端线路盘故障\n及对端-本端连接故障\n更换发光模块或机盘", STYLE_ACTION, x=549, y=724, w=230, h=70)
    a_peer = p.add_node("判断为对端线路盘故障\n更换光模块或机盘", STYLE_ACTION, x=190, y=840, w=230, h=70)

    # 步骤4: 网管性能门限设置 (换盘路径汇入; 门限调整 a_thr 置左列)
    q_thr = p.add_node("网管性能门限\n设置合适?", STYLE_DECISION, x=549, y=945, w=220, h=75)
    a_thr = p.add_node("调整性能门限\n(主拓扑-网元-机盘操作树\n-SDH门限管理-复用段门限设置)", STYLE_ACTION, x=185, y=950, w=240, h=65)

    # 末尾结果判断
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=549, y=1065, w=220, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=830, y=1072.5, w=200, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=550, y=1185, w=220, h=55, link="mslimit_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤1-a: 层告警 (判断+处理+回检)
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, src_side="top", tgt_side="right", points=[(665, 162), (420, 162)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    # 步骤1-b: 再生段告警 (判断+处理+回检)
    p.add_edge(q2, a2, label="是", src_side="right", tgt_side="left")
    p.add_edge(a2, q2, src_side="top", tgt_side="right", points=[(665, 277), (420, 277)])
    p.add_edge(q2, q3, label="否", src_side="bottom", tgt_side="top")
    # 步骤2: 光功率
    p.add_edge(q3, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q3b, src_side="bottom", tgt_side="right")
    p.add_edge(q3, q3b, label="是,正常", src_side="bottom", tgt_side="top")
    p.add_edge(q3b, a_lb, label="否", anchors="entryX=0.5;entryY=0;")
    # 步骤3: 环回对端线路盘 (消失排除本端及连接换发光模块/机盘; 未消失换对端盘)
    p.add_edge(a_lb, q_lb, src_side="bottom", tgt_side="top")
    p.add_edge(q_lb, a_local, label="是,消失", src_side="right", tgt_side="left")
    p.add_edge(q_lb, a_peer, label="否,未消失", src_side="bottom", tgt_side="top")
    # 换盘路径 -> 门限判断: a_local 经最右 x=1000 通道下行(避开 a_peer); a_peer 直下
    p.add_edge(a_local, q_thr, src_side="right", tgt_side="right")
    p.add_edge(a_peer, q_thr, src_side="right", tgt_side="top")
    # 步骤4: 门限
    p.add_edge(q_thr, a_thr, label="否", src_side="left", tgt_side="right")
    p.add_edge(a_thr, q_end, src_side="bottom", tgt_side="left")
    # 光功率排查后消除 -> end_ok (经最右 x=1100 通道, 入 end_ok 顶)
    p.add_edge(q3b, end_ok, label="是,已消除", src_side="b_right", tgt_side="top", points=[(450, 590), (450, 831), (930, 831)])
    # 末尾: 已消除 -> end_ok; 仍存在 -> ret
    p.add_edge(q_thr, q_end, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="left")
    p.add_edge(q_end, ret, label="是,仍存在", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("mslimit_main", "MS 误码越限类告警-主流程", build_mslimit_main),
    ("mslimit_client", "MS 误码越限-支路口排查", build_mslimit_client),
    ("mslimit_line", "MS 误码越限-线路盘排查", build_mslimit_line),
]
INDEX_ENTRIES = [
    ('MS 误码越限类告警\n(SES/ES/BBE/UAS_LIMIT,\n3 子页面)', "mslimit_main", "left"),
]
