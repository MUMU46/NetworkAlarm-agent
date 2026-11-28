# -*- coding: utf-8 -*-
"""
flows/ms_exc.py — MS_EXC 告警(复用段误码率超门限)处理流程。源: 02-告警处理/MS_EXC.md (章节 6.154, p305)。

MS_EXC: SDH 载荷的 B2 误码率大于 10-3 时上报。紧急告警, 所传业务质量严重劣化。
支持 VC 功能支路盘 Client 口、线路盘 FTP-VSDH 端口接入 SDH 业务信号时可能上报,
可能伴随 MS_SD 和 MS_UAS/ES/SES/BBE_LIMIT 等复用段告警; 配置复用段保护时会触发保护倒换。

按告警位置(支路Client口/线路盘)分流, 不压缩逻辑(原文每步判断/动作/回检完整保留):
  - 主流程: 定位 -> 告警位置分流 -> 子流程跳转 -> 处理后判消除, 仍存在联系售后
  - 支路口排查(原文支路盘步骤1-3): 先查再生段告警(RS_SD等, 非单一目标用 action 承载)
    -> Client口接收光功率(异常复用 pub_opwr) -> 尾纤环回Client口(消失排除客户侧及连接
    / 未消失换光模块或机盘)
  - 线路盘排查(原文线路盘步骤1-3): 查OCH/OTU/SM/ODUk层及再生段性能劣化告警(表6-6含
    IOP_LOW/HIGH/FEC_C_SD/FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD/RS_SD等, 同层均有独立流程页, 用代表性跳转承载)
    -> 环回本端线路盘(未消失换本端盘/消失转对端环回) -> 环回对端线路盘(消失换对端盘
    / 未消失线路故障引用 pub_linefault)
key 前缀 msexc(主流程 msexc_main), 避免与 ms_ 冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_msexc_main():
    p = Page("msexc_main")
    p.add_title("MS_EXC 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | 复用段B2误码率超门限(>10-3), 业务质量严重劣化 | 源: 02-告警处理/MS_EXC.md p305 (章节 6.154)\n"
               "按告警位置(支路Client口/线路盘)分流排查, 子流程处理后判断告警是否消除, 仍存在联系售后", x=140, y=52, w=860, h=36)

    CX = 460
    start = p.add_node("收到 MS_EXC 告警\n(复用段B2误码超门限)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    q_loc = p.add_node("告警位置?\n(支路Client口还是线路盘)", STYLE_DECISION, x=CX-130, y=260, w=260, h=90)

    j_client = p.add_node("子流程: 支路口排查\n(再生段/光功率/环回/换盘)", STYLE_JUMP, x=CX+150, y=330, w=300, h=55, link="msexc_client")
    j_line = p.add_node("子流程: 线路盘排查\n(层告警/环回定位)", STYLE_JUMP, x=CX-450, y=330, w=300, h=55, link="msexc_line")

    q_done = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=470, w=200, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+210, y=585, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-390, y=585, w=190, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_loc, src_side="bottom", tgt_side="top")
    p.add_edge(q_loc, j_client, label="支路Client口", src_side="right", tgt_side="top")
    p.add_edge(q_loc, j_line, label="线路盘", src_side="left", tgt_side="top")
    p.add_edge(j_client, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;", points=[(760, 430), (510, 430)])
    p.add_edge(j_line, q_done, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;", points=[(160, 430), (410, 430)])
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top", points=[(CX+295, 515)])
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="top", points=[(CX-295, 515)])
    return p


def build_msexc_client():
    p = Page("msexc_client")
    p.add_title("MS_EXC - 支路口排查", x=250, y=15, w=640)
    p.add_note("支路盘 Client 口产生 MS_EXC 的排查 (对应原文支路盘步骤1-3) | 源 p305\n"
               "先处理再生段告警; 光功率异常复用公共子流程 pub_opwr; 环回定位客户侧/换盘", x=140, y=52, w=860, h=36)
    p.add_note("提示: 进行环回操作时业务会中断 (原文)", x=620, y=112, w=380, h=20)

    QX = 200; AX = 480; EX = 790; Y0 = 75; DY = 90
    start = p.add_node("进入子流程\n(告警在支路Client口)", STYLE_START, x=QX-20, y=95, w=240, h=40)

    # 步骤1: 是否有再生段告警 (判断+处理+回检)
    q1 = p.add_node("有再生段告警?\n(RS_SD/RS_UAS/RS_ES等)", STYLE_DECISION, x=QX, y=150, w=210, h=75)
    a1 = p.add_node("子流程: RS_SD 告警处理\n(RS_SES/ES/BBE/UAS_LIMIT 越限族\n另有 RS 误码越限类告警处理-主流程)", STYLE_JUMP, x=AX, y=153, w=220, h=65, link="rssd_main")

    # 步骤2: Client口接收光功率 -> 公共光功率检查 -> 处理后判断
    q2 = p.add_node("Client口接收光功率\n在接收灵敏度范围内?", STYLE_DECISION, x=QX, y=240, w=210, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=AX, y=243, w=230, h=65, link="pub_opwr")
    q2b = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=QX, y=330, w=210, h=75)

    # 步骤3: 尾纤环回 Client口 (动作->判断->两分支处理)
    a_lb = p.add_node("尾纤环回 Client口\n业务信号(注意接收功率正常)", STYLE_ACTION, x=QX, y=420, w=210, h=65)
    q_lb = p.add_node("环回后\n告警消失?", STYLE_DECISION, x=QX, y=510, w=210, h=75)
    a_cust = p.add_node("排除客户侧设备\n及至支路口连接故障", STYLE_ACTION, x=AX, y=513, w=220, h=65)
    a_mod = p.add_node("更换光模块(支持\n热插拔)或机盘", STYLE_ACTION, x=QX, y=600, w=210, h=70)

    # 结束
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=QX-10, y=690, w=230, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=EX, y=515.5, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=QX-20, y=780, w=250, h=55, link="msexc_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤1: 再生段告警 (判断+处理+回检)
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, src_side="top", tgt_side="right", points=[(590, 147), (410, 147)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    # 步骤2: 光功率
    p.add_edge(q2, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q2b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q2, q2b, label="是,正常", src_side="bottom", tgt_side="top")
    p.add_edge(q2b, a_lb, label="否", src_side="bottom", tgt_side="top")
    # 步骤3: 环回
    p.add_edge(a_lb, q_lb, src_side="bottom", tgt_side="top")
    p.add_edge(q_lb, a_cust, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_lb, a_mod, label="否", src_side="bottom", tgt_side="top")
    # 各"已消除"边 -> end_ok (三边分别入 top/left/right, 避免方向冲突)
    p.add_edge(q2b, end_ok, label="是,已消除", src_side="right", tgt_side="top", points=[(880, 367)])
    p.add_edge(a_cust, end_ok, src_side="right", tgt_side="left")
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="bottom")
    # 换盘 -> 末尾判断
    p.add_edge(a_mod, q_end, src_side="bottom", tgt_side="top")
    # 末尾
    p.add_edge(q_end, ret, label="是", src_side="bottom", tgt_side="top")
    return p


def build_msexc_line():
    p = Page("msexc_line")
    p.return_node = (920, 984)
    p.add_title("MS_EXC - 线路盘排查", x=250, y=15, w=640)
    p.add_note("线路盘产生 MS_EXC 的排查 (对应原文线路盘步骤1-3) | 源 p305\n"
               "先查层性能劣化告警(表6-6); 两级环回(本端/对端)定位故障盘或线路; 线路故障引用 pub_linefault", x=140, y=52, w=860, h=36)
    p.add_note("提示: 进行环回操作时业务会中断 (原文)", x=620, y=105, w=380, h=20)

    # 左列(QX)主诊断链; 右列(AX)参照处理/换盘; j_fiber 置最右(FX)避开换盘->末尾通道
    QX = 200; AX = 560; FX = 820
    start = p.add_node("进入子流程\n(告警在线路盘)", STYLE_START, x=195, y=88, w=240, h=40)

    # 步骤1: OCH/OTU/SM/ODUk层及再生段性能劣化告警 (判断+处理+回检)
    q1 = p.add_node("OCH/OTU/SM/ODUk层及再生段\n有性能劣化告警?", STYLE_DECISION, x=QX, y=148, w=230, h=80)
    a1 = p.add_node("子流程: FEC_C_SD 告警处理\n(同层: FEC_D_SD/SM_BIP8_SD/PM_BIP8_SD 均已有流程)", STYLE_JUMP, x=AX, y=153, w=230, h=70, link="feccsd_main")

    # 光接口/再生段两级去向 (2026-08-30 补: SOP 表6-6 光接口行 IOP->pub_opwr、再生段行 RS_SD->RS_SD 处理)
    q_iop = p.add_node("有光接口告警?\n(IOP_LOW/IOP_HIGH)", STYLE_DECISION, x=QX, y=263, w=230, h=75)
    j_iop = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=AX, y=266, w=230, h=65, link="pub_opwr")
    q_rs = p.add_node("有再生段告警?\n(RS_SD/RS_UAS/RS_ES等)", STYLE_DECISION, x=QX, y=373, w=230, h=75)
    j_rs = p.add_node("子流程: RS_SD 告警处理\n(RS_SES/ES/BBE/UAS_LIMIT 越限族)", STYLE_JUMP, x=AX, y=376, w=230, h=65, link="rssd_main")

    # 步骤2: 尾纤环回本端线路盘 (动作->判断)
    a_lb1 = p.add_node("尾纤环回本端线路盘信号\n(注意光口接收功率正常)", STYLE_ACTION, x=QX, y=473, w=230, h=65)
    q_lb1 = p.add_node("本端环回后\n告警消失?", STYLE_DECISION, x=210, y=553, w=210, h=80)

    # 步骤3: 尾纤环回对端线路盘 (动作->判断)
    a_lb2 = p.add_node("尾纤环回对端线路盘信号\n(注意光口接收功率正常)", STYLE_ACTION, x=QX, y=663, w=230, h=65)
    q_lb2 = p.add_node("对端环回后\n告警消失?", STYLE_DECISION, x=210, y=743, w=210, h=80)

    # 右列: 本端盘换盘 / 对端盘换盘; 线路故障引用 pub_linefault 置最右列
    a_local = p.add_node("本端线路盘故障\n更换本端光模块/机盘", STYLE_ACTION, x=AX, y=560.5, w=220, h=65)
    a_peer = p.add_node("对端线路盘故障\n更换对端光模块/机盘", STYLE_ACTION, x=AX, y=750.5, w=220, h=65)
    j_fiber = p.add_node("线路故障\n引用: 公共-线路故障排查", STYLE_JUMP, x=215, y=856, w=200, h=65, link="pub_linefault")

    # 末尾结果判断 (end_ok 置左列 QX, 让出右侧 x=1080 汇聚通道, 避免 a_local->q_end 穿过)
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=AX, y=841, w=220, h=80)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=570, y=960, w=200, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=205, y=960, w=220, h=55, link="msexc_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤1: 层告警 (判断+处理+回检)
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, src_side="top", tgt_side="right", points=[(675, 145), (430, 145)])
    p.add_edge(q1, q_iop, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_iop, j_iop, label="是", src_side="right", tgt_side="left")
    p.add_edge(j_iop, q_iop, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q_iop, q_rs, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_rs, j_rs, label="是", src_side="right", tgt_side="left")
    p.add_edge(j_rs, q_rs, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q_rs, a_lb1, label="否", src_side="bottom", tgt_side="top")
    # 步骤2: 本端环回 (未消失换本端盘; 消失转对端环回)
    p.add_edge(a_lb1, q_lb1, src_side="bottom", tgt_side="top")
    p.add_edge(q_lb1, a_local, label="否,未消失", src_side="right", tgt_side="left")
    p.add_edge(q_lb1, a_lb2, label="是", src_side="bottom", tgt_side="top")
    # 步骤3: 对端环回 (消失换对端盘; 未消失线路故障引用 pub_linefault)
    p.add_edge(a_lb2, q_lb2, src_side="bottom", tgt_side="top")
    p.add_edge(q_lb2, a_peer, label="是,消失", src_side="right", tgt_side="left")
    p.add_edge(q_lb2, j_fiber, label="否,未消失", src_side="bottom", tgt_side="top")
    # 换盘路径 -> 末尾判断: a_local 经最右 x=850 通道下行(避开 a_peer); a_peer 直下
    # entryX=1.0(右边界, 原 0.955 落在节点内部导致穿入)
    p.add_edge(a_local, q_end, anchors="exitX=1;exitY=0.5;entryX=1;entryY=0.475;", points=[(850, 593), (850, 879)])
    p.add_edge(a_peer, q_end, src_side="bottom", tgt_side="top")
    # 线路故障 -> 返回主流程 (经 x=800 干净通道下行, 避开 q_end/end_ok)
    p.add_edge(j_fiber, ret, src_side="bottom", tgt_side="top")
    # 末尾: 已消除 -> end_ok(左列); 仍存在 -> ret
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="bottom", tgt_side="top")
    p.add_edge(q_end, ret, label="是,仍存在", anchors="entryX=1;entryY=0.5;")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("msexc_main", "MS_EXC-主流程", build_msexc_main),
    ("msexc_client", "MS_EXC-支路口排查", build_msexc_client),
    ("msexc_line", "MS_EXC-线路盘排查", build_msexc_line),
]
INDEX_ENTRIES = [
    ('MS_EXC 告警\n(3 子页面)', "msexc_main", "left"),
]
