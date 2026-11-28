# -*- coding: utf-8 -*-
"""
flows/osc_ber.py — OSC_SD / OSC_ES_LIMIT / OSC_SES_LIMIT 告警(光监控信道误码类)
处理流程。源: 02-告警处理/OSC_SD.md (章节 6.180, p353) / OSC_ES_LIMIT.md (章节 6.177,
p345) / OSC_SES_LIMIT.md (章节 6.181, p355)。

3 个告警的故障点(本端OSC盘收信号异常/线路光纤劣化/跳线与衰减器/本端或对端OSC盘/
本端或对端OSCAD盘)与处理步骤(环回本端OSC盘->跳线衰减器->IOP_LOW->插损测试->
线路故障->环回对端OSC盘)完全一致, 合并为一组流程(同 RS/MS 误码越限类合并模式);
唯一差异 OSC_SD 多一步"检查网管信号劣化门限"(原文步骤6), 以告警类型判断承载。
光监控信道故障在链形组网下会导致设备脱管, 环回/换盘均影响监控信道。

页面结构(3 页):
  - 主流程: 定位 -> 本端定位子流程 -> 判消除 -> 对端定位子流程 -> 判消除 -> 售后
  - 本端定位(原文步骤2-4): 环回本端OSC盘 -> 跳线/衰减器 -> IOP_LOW(插损->换OSCAD盘
    / 插损正常->线路故障引用 pub_linefault/pub_lpwr) -> 无IOP_LOW转对端
  - 对端定位(原文步骤5-6): 环回对端OSC盘 -> 换对端OSC盘/OSCAD盘 -> (OSC_SD专属)
    门限检查 -> 末尾判消除
key 前缀 osc(主流程 osc_main), 避免与 otu/odu/rs 冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_osc_main():
    p = Page("osc_main")
    p.return_node = (925, 680)
    p.add_title("OSC 误码类告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("光监控信道误码类告警(SD 信号劣化 / ES_LIMIT 误码秒过限 / SES_LIMIT 严重误码秒过限, 三变体共用排查链) | 源: 02-告警处理/OSC_SD.md p353 (6.180) / OSC_ES_LIMIT.md p345 (6.177) / OSC_SES_LIMIT.md p355 (6.181)\n"
               "OSC_SD 额外含网管信号劣化门限检查; 环回/换盘时监控信道中断, 链形组网可能设备脱管 | 定位 -> 本端定位 -> 判消除 -> 对端定位 -> 判消除, 仍存在联系售后",
               x=110, y=52, w=940, h=48)

    CX = 460
    start = p.add_node("收到 OSC 误码类告警\n(SD/ES_LIMIT/SES_LIMIT)", STYLE_START, x=CX-150, y=110, w=300, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-150, y=195, w=300, h=60)

    j1 = p.add_node("子流程: 本端定位\n(环回/跳线/IOP_LOW)", STYLE_JUMP, x=CX-120, y=285, w=240, h=55, link="osc_check")
    q1 = p.add_node("本端排查后\n告警消除?", STYLE_DECISION, x=CX-110, y=370, w=220, h=85)
    j2 = p.add_node("子流程: 对端定位\n(对端OSC盘/OSCAD盘)", STYLE_JUMP, x=CX-120, y=485, w=240, h=55, link="osc_peer")
    q2 = p.add_node("对端排查后\n告警消除?", STYLE_DECISION, x=CX-110, y=570, w=220, h=85)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+250, y=470, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=350, y=700, w=220, h=60)
    warn = p.add_node("提示\n链形组网下 OSC 监控信道故障\n可导致设备脱管; 环形组网\n设备不会脱管", STYLE_WARN, x=760, y=110, w=280, h=95)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, j1, src_side="bottom", tgt_side="top")
    p.add_edge(j1, q1, src_side="bottom", tgt_side="top")
    # q1: 是(右出, 经 x=700 通道上绕入 end_ok 顶); 否(下出)->j2
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q1, j2, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j2, q2, src_side="bottom", tgt_side="top")
    # q2: 是(右出, 经 x=700 通道下行入 end_ok 右); 否(下出)->end_b
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="bottom")
    p.add_edge(q2, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_osc_check():
    p = Page("osc_check")
    p.return_node = (935, 1320)
    p.add_title("OSC 误码 - 本端定位", x=250, y=15, w=640)
    p.add_note("本端 OSC 盘接收方向排查 (对应原文步骤2-4) | 源 p353/p345/p355\n"
               "环回本端OSC盘 -> 跳线/衰减器 -> IOP_LOW: 插损过大换OSCAD盘 / 插损正常引用线路故障排查(公共子流程); 无 IOP_LOW 转对端定位", x=110, y=52, w=940, h=36)
    warn = p.add_node("提示\n环回/换盘时 OSC 监控信道中断;\n链形组网可能导致设备脱管\n(原文影响描述)", STYLE_WARN, x=40, y=170, w=280, h=95)

    CX = 440; AX = 700; LX = 100
    start = p.add_node("进入子流程\n(本端OSC盘定位)", STYLE_START, x=CX-100, y=90, w=220, h=45)

    # 步骤2: 环回本端OSC盘 (高危自动)
    a_loop = p.add_node("环回本端OSC盘收发光口\n(注意增加合适衰减器)", STYLE_ACTION, x=CX-100, y=165, w=220, h=65)
    q_loop = p.add_node("环回后\n告警消失?", STYLE_DECISION, x=CX-90, y=260, w=200, h=85)
    a_board = p.add_node("更换机盘\n(OSC盘故障)", STYLE_ACTION, x=AX, y=265, w=240, h=65)
    q_board = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=AX, y=366, w=240, h=70)

    # 步骤3: 跳线/衰减器检查
    q_jump = p.add_node("OSC盘与OSCAD盘间\n光纤跳线/衰减器\n配置正常?", STYLE_DECISION, x=CX-95, y=400, w=210, h=85)
    a_jump = p.add_node("清洁或更换光纤跳线\n减小衰减器配置", STYLE_ACTION, x=AX, y=450, w=240, h=65)
    q_jumpb = p.add_node("跳线处理后\n告警消除?", STYLE_DECISION, x=AX, y=527.5, w=240, h=70)

    # 步骤4: IOP_LOW -> 插损测试 -> 换OSCAD盘/线路故障
    q_iop = p.add_node("本端接收方向放大盘\n存在 IOP_LOW?", STYLE_DECISION, x=CX-95, y=520, w=210, h=85)
    a_il = p.add_node("测试OSCAD盘插损", STYLE_ACTION, x=330, y=635, w=240, h=65)
    q_il = p.add_node("OSCAD盘插损\n过大?", STYLE_DECISION, x=CX-95, y=720, w=210, h=85)
    a_osca = p.add_node("更换机盘\n(OSCAD盘故障)", STYLE_ACTION, x=695, y=730, w=240, h=65)
    q_osca = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=695, y=849, w=240, h=70)

    # 线路故障: 引用公共子流程 (附录D 现象判定)
    q_line = p.add_node("线路劣化为光纤中断\n还是其余线路现象?\n(按EOSC盘RLOS判定)", STYLE_DECISION, x=335, y=862, w=230, h=90)
    j_fiber = p.add_node("公共-线路故障排查", STYLE_JUMP, x=200, y=1000, w=230, h=65, link="pub_linefault")
    j_extra = p.add_node("公共-光功率异常排查", STYLE_JUMP, x=480, y=1000, w=230, h=65, link="pub_lpwr")

    # 末尾: 线路排查回检 -> 未解决转对端定位
    q_lined = p.add_node("线路排查后\n告警消除?", STYLE_DECISION, x=480, y=1110, w=200, h=85)
    j_peer = p.add_node("子流程: 对端定位\n(对端OSC盘/OSCAD盘)", STYLE_JUMP, x=465, y=1270, w=230, h=65, link="osc_peer")
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=980, y=755, w=180, h=60)

    # ====== 边 ======
    p.add_edge(start, a_loop, src_side="bottom", tgt_side="top")
    p.add_edge(a_loop, q_loop, src_side="bottom", tgt_side="top")
    # 步骤2: 未消失换OSC盘; 消失续接跳线检查
    p.add_edge(q_loop, a_board, label="否,未消失", src_side="right", tgt_side="left")
    p.add_edge(a_board, q_board, src_side="bottom", tgt_side="top")
    # q_board: 是(右出, x=955 通道下行入 end_ok 顶); 否(左出)->q_jump 右
    p.add_edge(q_board, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q_board, q_jump, label="否", anchors="exitX=0;exitY=0.5;entryX=1;entryY=0;")
    p.add_edge(q_loop, q_jump, label="是", src_side="bottom", tgt_side="top")
    # 步骤3: 跳线处理
    p.add_edge(q_jump, a_jump, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_jump, q_jumpb, src_side="bottom", tgt_side="top")
    # q_jumpb: 是(右出, x=955 通道下行入 end_ok 底部偏左); 否(左出)->q_iop 右
    p.add_edge(q_jumpb, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0.272;entryY=0;")
    p.add_edge(q_jumpb, q_iop, label="否", src_side="left", tgt_side="right")
    p.add_edge(q_jump, q_iop, label="是", src_side="bottom", tgt_side="top")
    # 步骤4: IOP_LOW 分支
    p.add_edge(q_iop, a_il, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_il, q_il, src_side="bottom", tgt_side="top")
    # q_iop 否(左出, 经 x=60 左侧通道下行)->j_peer 右
    p.add_edge(q_iop, j_peer, label="否", src_side="left", tgt_side="left", points=[(190, 563), (190, 1303)])
    p.add_edge(q_il, a_osca, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_osca, q_osca, src_side="bottom", tgt_side="top")
    # q_osca: 是(右出, x=955 通道下行入 end_ok 底); 否(左出, 绕 x=570)->q_line 右
    p.add_edge(q_osca, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0.256;entryY=1;")
    p.add_edge(q_osca, q_line, label="否", anchors="exitX=0;exitY=0.5;entryX=1;entryY=0;")
    p.add_edge(q_il, q_line, label="否", src_side="bottom", tgt_side="top")
    # 线路故障分流: 左出->pub_linefault; 下出->pub_lpwr
    p.add_edge(q_line, j_fiber, label="光纤中断", anchors="exitX=0;exitY=0.5;")
    p.add_edge(q_line, j_extra, label="光功率异常(无RLOS)", anchors="exitX=0.5;exitY=1;entryX=0.5;entryY=0;", points=[(450, 975), (595, 975)])
    p.add_edge(j_extra, q_lined, anchors="exitX=0.5;exitY=1;entryX=0.5;entryY=0;")
    # 两路汇入 q_lined (j_fiber 经 x=90 左侧通道; j_extra 经 x=90 贴底)
    p.add_edge(j_fiber, q_lined, src_side="bottom", tgt_side="left")
    # 末尾: 已消除->end_ok; 仍存在->对端定位
    p.add_edge(q_lined, end_ok, label="是", src_side="right", tgt_side="bottom")
    p.add_edge(q_lined, j_peer, label="否", src_side="bottom", tgt_side="top")
    return p


def build_osc_peer():
    p = Page("osc_peer")
    p.return_node = (925, 1015)
    p.add_title("OSC 误码 - 对端定位", x=250, y=15, w=640)
    p.add_note("对端 OSC 盘/OSCAD 盘定位 (对应原文步骤5-6) | 源 p353/p345/p355\n"
               "环回对端OSC盘 -> 换对端OSC盘/OSCAD盘; OSC_SD 专属: 检查网管信号劣化门限(OSC_ES_LIMIT/SES_LIMIT 无此步骤)", x=110, y=52, w=940, h=36)

    CX = 430
    start = p.add_node("进入子流程\n(对端OSC盘定位)", STYLE_START, x=CX-100, y=90, w=220, h=45)

    # 步骤5: 环回对端OSC盘 (高危自动)
    a_loop = p.add_node("环回对端OSC盘收发光口\n(注意增加合适衰减器)", STYLE_ACTION, x=CX-100, y=165, w=220, h=65)
    q_peer = p.add_node("对端OSC盘对应光口\n出现本告警?", STYLE_DECISION, x=CX-90, y=260, w=200, h=85)

    a_p1 = p.add_node("更换机盘\n(对端OSC盘故障)", STYLE_ACTION, x=CX+230, y=270, w=240, h=65)
    q_d1 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=CX+230, y=379, w=240, h=70)
    a_p2 = p.add_node("更换机盘\n(对端OSCAD盘故障)", STYLE_ACTION, x=50, y=270, w=240, h=65)
    q_d2 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=50, y=379, w=240, h=70)

    # 步骤6 (仅 OSC_SD): 网管信号劣化门限
    q_sd = p.add_node("告警类型为 OSC_SD?\n(需检查网管信号劣化门限)", STYLE_DECISION, x=CX-90, y=500, w=200, h=85)
    a_thr = p.add_node("检查信号劣化门限设置,\n不合适则修改配置\n(主拓扑→网元→机盘操作树\n→单盘配置→单盘专有配置)", STYLE_ACTION, x=330, y=620, w=220, h=95)
    q_d3 = p.add_node("门限检查后\n告警消除?", STYLE_DECISION, x=CX-90, y=747, w=200, h=80)

    # 末尾
    q_end = p.add_node("对端排查后\n告警仍存在?", STYLE_DECISION, x=CX-90, y=865, w=200, h=80)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=690, y=630, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=320, y=1015, w=240, h=60, link="osc_main")
    warn = p.add_node("提示\n环回对端时同样会中断\nOSC 监控信道; 链形组网\n可能设备脱管", STYLE_WARN, x=CX+250, y=120, w=280, h=95)

    p.add_edge(start, a_loop, src_side="bottom", tgt_side="top")
    p.add_edge(a_loop, q_peer, src_side="bottom", tgt_side="top")
    # 步骤5: 是->对端OSC盘故障; 否->对端OSCAD盘故障
    p.add_edge(q_peer, a_p1, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_peer, a_p2, label="否", src_side="left", tgt_side="right")
    p.add_edge(a_p1, q_d1, src_side="bottom", tgt_side="top")
    p.add_edge(a_p2, q_d2, src_side="bottom", tgt_side="top")
    # q_d1: 是(右出, x=940 通道下行入 end_ok 左); 否(左出, 绕 x=535)->q_sd 右
    p.add_edge(q_d1, end_ok, label="是", src_side="right", tgt_side="right")
    p.add_edge(q_d1, q_sd, label="否", anchors="exitX=0;exitY=0.5;entryX=1;entryY=0;")
    # q_d2: 是(右出, 经 x=565 通道下行入 end_ok 底部偏左); 否(下出)->q_sd 顶
    p.add_edge(q_d2, end_ok, label="是", anchors="exitX=0;exitY=0.5;entryX=1;entryY=1;", points=[(40, 414), (40, 1100), (894, 1100)])
    p.add_edge(q_d2, q_sd, label="否", anchors="exitX=1;exitY=0.5;entryX=0;entryY=0;")
    # 步骤6: 门限检查 (仅 OSC_SD)
    p.add_edge(q_sd, a_thr, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_thr, q_d3, src_side="bottom", tgt_side="top")
    # q_d3: 是(右出, 经 x=620 通道入 end_ok 顶); 否(下出)->q_end 顶
    p.add_edge(q_d3, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_d3, q_end, label="否", src_side="bottom", tgt_side="top")
    # q_sd 否(右出, 经 x=620 通道下行)->q_end 右
    p.add_edge(q_sd, q_end, label="否", src_side="left", tgt_side="left", points=[(290, 543), (290, 905)])
    # 末尾: 已消除->end_ok; 仍存在->返回主流程
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="bottom")
    p.add_edge(q_end, ret, label="是,仍存在", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("osc_main", "OSC 误码类告警-主流程", build_osc_main),
    ("osc_check", "OSC 误码-本端定位", build_osc_check),
    ("osc_peer", "OSC 误码-对端定位", build_osc_peer),
]
INDEX_ENTRIES = [
    ('OSC 误码类告警\n(SD/ES/SES_LIMIT,\n3 子页面)', "osc_main", "left"),
]
