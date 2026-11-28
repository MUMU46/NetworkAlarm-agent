# -*- coding: utf-8 -*-
"""
flows/rs_sd.py — RS_SD 告警(再生段信号劣化)处理流程。源: 02-告警处理/RS_SD.md (章节 6.269, p463)。

RS_SD: SDH 载荷的 B1 误码率大于再生段信号劣化门限(默认 10-8)而小于 RS_EXC 门限。
紧急告警, 业务存在误码影响服务质量。支路盘 Client 口 / 支持 VC 功能的线路盘 FTP-VSDH
端口接入 SDH 业务信号时可能上报, 可能伴随 RS_LOF/RS_UAS/RS_ES 等再生段告警。

按告警位置(支路Client口/线路盘)分流, 不压缩逻辑(原文每步判断/动作/回检完整保留):
  - 主流程: 定位 -> 告警位置分流 -> 子流程跳转 -> 处理后判消除, 仍存在联系售后
  - 支路口排查(原文步骤1-3): Client口接收光功率(异常复用 pub_opwr) -> 尾纤环回Client口
    (消失排除客户侧设备及连接 / 未消失换光模块或机盘) -> 网管RS_SD门限设置
  - 线路盘排查(原文步骤1-5): 本端线路盘接收光功率(异常复用 pub_opwr) -> OCH/OTU/ODUk层
    性能(参照相关告警) -> 环回本端线路盘定位(未消失换本端盘/消失转对端环回) -> 环回对端
    线路盘定位(消失换对端盘/未消失线路故障引用 pub_linefault) -> 网管RS_SD门限设置
key 前缀 rssd(主流程 rssd_main), 避免与 rs_/roof 冲突。
OCH/OTU/ODUk 层性能"参照相关告警"目标非单一(同层 FEC_C_SD/FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD 均已有独立流程页), 用代表性跳转承载(见 rssd_line 步骤2)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_rssd_main():
    p = Page("rssd_main")
    p.add_title("RS_SD 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | 再生段信号劣化, SDH 载荷 B1 误码超门限(默认 10-8), 业务存在误码 | 源: 02-告警处理/RS_SD.md p463 (章节 6.269)\n"
               "按告警位置(支路Client口/线路盘)分流排查, 子流程处理后判断告警是否消除, 仍存在联系售后", x=140, y=52, w=860, h=36)

    CX = 460
    start = p.add_node("收到 RS_SD 告警\n(再生段信号劣化, B1误码超门限)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    q_loc = p.add_node("告警位置?\n(支路Client口还是线路盘)", STYLE_DECISION, x=CX-130, y=260, w=260, h=90)

    j_client = p.add_node("子流程: 支路口排查\n(光功率/环回/换盘/门限)", STYLE_JUMP, x=CX+150, y=330, w=300, h=55, link="rssd_client")
    j_line = p.add_node("子流程: 线路盘排查\n(光功率/层性能/环回定位/门限)", STYLE_JUMP, x=CX-450, y=330, w=300, h=55, link="rssd_line")

    q_done = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=470, w=200, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+210, y=585, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-390, y=585, w=190, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_loc, src_side="bottom", tgt_side="top")
    p.add_edge(q_loc, j_client, label="支路Client口", src_side="right", tgt_side="top")
    p.add_edge(q_loc, j_line, label="线路盘", src_side="left", tgt_side="top")
    p.add_edge(j_client, q_done, src_side="bottom", tgt_side="top")
    p.add_edge(j_line, q_done, src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=0;")
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="top")
    return p


def build_rssd_client():
    p = Page("rssd_client")
    p.add_title("RS_SD - 支路口排查", x=250, y=15, w=640)
    p.add_note("支路盘 Client 口产生 RS_SD 的排查 (对应原文支路盘步骤1-3) | 源 p463\n"
               "光功率异常复用公共子流程 pub_opwr; 环回定位客户侧/换盘; 末尾检查网管门限", x=140, y=52, w=860, h=36)
    p.add_note("提示: 进行环回操作时业务会中断 (原文)", x=600, y=127, w=380, h=20)

    QX = 200; AX = 480; EX = 790; Y0 = 75; DY = 85
    start = p.add_node("进入子流程\n(告警在支路Client口)", STYLE_START, x=160, y=110, w=240, h=40)

    # 步骤1: Client口接收光功率 -> 公共光功率检查 -> 处理后判断
    q1 = p.add_node("Client口接收光功率\n在接收灵敏度范围内?", STYLE_DECISION, x=180, y=165, w=200, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=460, y=168, w=230, h=65, link="pub_opwr")
    q1b = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=180, y=280, w=200, h=75)

    # 步骤2: 尾纤环回 Client口 (动作->判断->两分支处理)
    a_lb = p.add_node("尾纤环回 Client口\n业务信号(注意接收功率正常)", STYLE_ACTION, x=180, y=381, w=200, h=65)
    q_lb = p.add_node("环回后\n告警消失?", STYLE_DECISION, x=180, y=470, w=200, h=75)
    a_cust = p.add_node("排除客户侧设备\n及至支路口连接故障", STYLE_ACTION, x=460, y=475, w=210, h=65)
    a_mod = p.add_node("更换光模块(支持\n热插拔)或机盘", STYLE_ACTION, x=180, y=580, w=200, h=70)

    # 步骤3: 网管 RS_SD 门限设置
    q_thr = p.add_node("网管RS_SD门限\n设置合适?", STYLE_DECISION, x=180, y=665, w=200, h=75)
    a_thr = p.add_node("调整RS_SD门限\n(主拓扑-网元-机盘操作树\n-开销管理-SDH业务)", STYLE_ACTION, x=460, y=668, w=210, h=65)

    # 结束
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=170, y=780, w=220, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=770, y=477.5, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=160, y=890, w=240, h=55, link="rssd_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤1: 光功率
    p.add_edge(q1, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q1b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q1, q1b, label="是,正常", src_side="bottom", tgt_side="top")
    p.add_edge(q1b, a_lb, label="否", src_side="bottom", tgt_side="top")
    # 步骤2: 环回
    p.add_edge(a_lb, q_lb, src_side="bottom", tgt_side="top")
    p.add_edge(q_lb, a_cust, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_lb, a_mod, label="否", src_side="bottom", tgt_side="top")
    # 步骤3: 门限
    p.add_edge(a_mod, q_thr, src_side="bottom", tgt_side="top")
    p.add_edge(q_thr, a_thr, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_thr, q_end, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q_thr, q_end, label="是", src_side="bottom", tgt_side="top")
    # 各"已消除"边 -> end_ok (三边分别入 top/left/right, 避免方向冲突)
    p.add_edge(q1b, end_ok, label="是,已消除", src_side="right", tgt_side="top")
    p.add_edge(a_cust, end_ok, src_side="right", tgt_side="left")
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="bottom",
               points=[(860, 817.5)])
    # 末尾
    p.add_edge(q_end, ret, label="是", src_side="bottom", tgt_side="top")
    return p


def build_rssd_line():
    p = Page("rssd_line")
    p.add_title("RS_SD - 线路盘排查", x=250, y=15, w=640)
    p.add_note("线路盘产生 RS_SD 的排查 (对应原文线路盘步骤1-5) | 源 p463\n"
               "光功率异常复用 pub_opwr; 两级环回(本端/对端)定位故障盘或线路; 末尾检查网管门限", x=140, y=52, w=860, h=36)
    p.add_note("提示: 进行环回操作时业务会中断 (原文)", x=520, y=130, w=380, h=20)

    # 左列(QX)主诊断链; 右列(AX)光功率/层性能/换盘; j_fiber 置最右(FX)避开换盘->门限通道
    QX = 200; AX = 560; FX = 820
    start = p.add_node("进入子流程\n(告警在线路盘)", STYLE_START, x=110, y=90, w=240, h=40)

    # 步骤1: 本端线路盘接收光功率 -> 公共光功率检查 -> 处理后判断
    q1 = p.add_node("本端线路盘接收光功率\n在接收灵敏度范围内?", STYLE_DECISION, x=130, y=150, w=200, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=490, y=155, w=230, h=65, link="pub_opwr")
    q1b = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=130, y=250, w=200, h=75)

    # 步骤2: OCH/OTU/ODUk 层性能 (判断+处理+回检)
    q2 = p.add_node("OCH/OTU/ODUk层\n性能劣化?", STYLE_DECISION, x=125, y=360, w=210, h=75)
    a2 = p.add_node("子流程: FEC_C_SD 告警处理\n(同层: FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD 均已有流程)", STYLE_JUMP, x=500, y=365, w=230, h=65, link="feccsd_main")

    # 步骤3: 尾纤环回本端线路盘 (动作->判断)
    a_lb1 = p.add_node("尾纤环回本端\n线路盘信号", STYLE_ACTION, x=130, y=460, w=200, h=60)
    q_lb1 = p.add_node("本端环回后\n告警消失?", STYLE_DECISION, x=130, y=540, w=200, h=75)

    # 步骤4: 尾纤环回对端线路盘 (动作->判断)
    a_lb2 = p.add_node("尾纤环回对端\n线路盘信号", STYLE_ACTION, x=130, y=641, w=200, h=60)
    q_lb2 = p.add_node("对端环回后\n告警消失?", STYLE_DECISION, x=130, y=731, w=200, h=75)

    # 右列: 本端盘换盘 / 对端盘换盘; 线路故障引用 pub_linefault 置最右列, 避开换盘->门限竖向通道
    a_local = p.add_node("本端线路盘故障\n更换本端光模块/机盘", STYLE_ACTION, x=490, y=547.5, w=220, h=60)
    a_peer = p.add_node("对端线路盘故障\n更换对端光模块/机盘", STYLE_ACTION, x=490, y=736, w=220, h=60)
    j_fiber = p.add_node("线路故障\n引用: 公共-线路故障排查", STYLE_JUMP, x=130, y=840, w=200, h=60, link="pub_linefault")

    # 步骤5: 网管 RS_SD 门限设置 (换盘路径汇入; 门限调整 a_thr 置左列)
    q_thr = p.add_node("网管RS_SD门限\n设置合适?", STYLE_DECISION, x=490, y=827, w=220, h=75)
    a_thr = p.add_node("调整RS_SD门限\n(主拓扑-网元-机盘操作树\n-SDH门限管理-再生段门限设置)", STYLE_ACTION, x=130, y=930, w=240, h=65)

    # 末尾结果判断
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=490, y=980, w=220, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=800, y=987.5, w=200, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=490, y=1100, w=220, h=55, link="rssd_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤1: 光功率
    p.add_edge(q1, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q1b, src_side="bottom", tgt_side="right")  # 675下落->左行入 q1b 右沿
    p.add_edge(q1, q1b, label="是,正常", src_side="bottom", tgt_side="top")
    p.add_edge(q1b, q2, label="否", src_side="bottom", tgt_side="top")
    # 光功率排查后消除 -> end_ok (经最右 x=1100 通道长距下行, 入 end_ok 顶)
    p.add_edge(q1b, end_ok, label="是,已消除", anchors="exitX=1;exitY=1;entryX=0.5;entryY=0;")
    # 步骤2: 层性能 (判断+处理+回检)
    p.add_edge(q2, a2, label="是", src_side="right", tgt_side="left")
    p.add_edge(a2, q2, anchors="exitX=0.5;exitY=1;entryX=1;entryY=1;")
    p.add_edge(q2, a_lb1, label="否", src_side="bottom", tgt_side="top")
    # 步骤3: 本端环回 (未消失换本端盘; 消失转对端环回)
    p.add_edge(a_lb1, q_lb1, src_side="bottom", tgt_side="top")
    p.add_edge(q_lb1, a_local, label="否,未消失", src_side="right", tgt_side="left")
    p.add_edge(q_lb1, a_lb2, label="是", src_side="bottom", tgt_side="top")
    # 步骤4: 对端环回 (消失换对端盘; 未消失线路故障引用 pub_linefault)
    p.add_edge(a_lb2, q_lb2, src_side="bottom", tgt_side="top")
    p.add_edge(q_lb2, a_peer, label="是,消失", src_side="right", tgt_side="left")
    p.add_edge(q_lb2, j_fiber, label="否,未消失", src_side="bottom", tgt_side="top")
    # 换盘路径 -> 门限判断 (经最右 x=1080 通道下行, 避开 a_peer/j_fiber; 入 q_thr 右沿)
    p.add_edge(a_local, q_thr, src_side="right", tgt_side="right", points=[(750, 578), (750, 865)])
    # a_peer 直下 -> q_thr 顶 (j_fiber 在最右列, 不挡 x=670)
    p.add_edge(a_peer, q_thr, src_side="bottom", tgt_side="top")
    # 线路故障 -> 返回主流程 (经 x=800 干净通道下行, 避开 q_thr/q_end/end_ok)
    p.add_edge(j_fiber, ret, src_side="bottom", tgt_side="left", points=[(230, 930), (420, 930), (420, 1127.5)])
    # 步骤5: 门限
    p.add_edge(q_thr, a_thr, label="否", src_side="left", tgt_side="right")
    p.add_edge(a_thr, q_end, src_side="bottom", tgt_side="left")
    p.add_edge(q_thr, q_end, label="是", src_side="bottom", tgt_side="top")
    # 末尾: 已消除 -> end_ok; 仍存在 -> ret
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="left")
    p.add_edge(q_end, ret, label="是,仍存在", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("rssd_main", "RS_SD-主流程", build_rssd_main),
    ("rssd_client", "RS_SD-支路口排查", build_rssd_client),
    ("rssd_line", "RS_SD-线路盘排查", build_rssd_line),
]
INDEX_ENTRIES = [
    ('RS_SD 告警\n(3 子页面)', "rssd_main", "left"),
]
