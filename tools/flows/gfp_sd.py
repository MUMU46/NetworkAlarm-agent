# -*- coding: utf-8 -*-
"""
flows/gfp_sd.py — GFP_SD 告警(GFP 层信号劣化, Signal Degrade)处理流程。源: 02-告警处理/GFP_SD.md (章节 6.86, p237)。

GFP_SD: 对端设备支路盘接入数据业务并以 GFP-F 方式映射到 OTN 信号, 本端 RX_GFP_CRCERR 错包与
接收的 GFP 总包数之比超过门限时上报, 即 GFP 层误码劣化。紧急告警, 业务中断。常由上游线路故障引起
(本端线路盘出现光接口/SM/FEC/PM 相关告警, 致支路盘收到含误码的 GFP 帧)。

原文处理步骤(6 步):
  1. 进入网管定位产生 GFP_SD 的网元/机盘/定位信息(哪个支路盘的哪路业务)
  2. 检查告警机盘对应线路盘是否有表6-2 所示告警(光接口 IOP_LOW/HIGH、FEC_C_SD/D_SD、
     SM_BIP8_SD、PM_BIP8_SD 等振荡告警); 有 -> 参照对应告警处理, 确认 GFP_SD 消除; 无 -> 下一步
  3. 用光纤环回本端线路盘光接口(接收功率在正常范围): 消除(本端无故障, 排查线路问题及对端
     支路盘/交叉盘/线路盘); 未消除(本端故障, 排查本端支路盘/交叉盘/线路盘) -> 下一步
  4. 故障端多条业务均出现问题 -> 交叉盘/线路盘问题, 依次更换; 仅某支路盘业务出现问题 -> 更换支路盘
  5. 若告警仍存在, 检查对应支路盘接口 GFP 信号劣化门限是否配置过低(缺省值 20, 一般无需修改)
  6. 若告警仍存在, 联系烽火通信售后维护工程师

步骤2 引用表6-2 多层线路故障告警(规则2: 引用必须展开), 拆为两页面(参照 gfp_lfd.py):
  - gsd_main 定位 -> 查表6-2 告警(跳线路故障告警排查子流程, 回检) -> 光纤环回定位本端/对端
              -> 故障端多条/仅某支路盘分流换盘 -> 门限过低检查 -> 判消除, 仍存在联系售后
  - gsd_line 逐层排查表6-2 线路故障告警: 光接口 -> FEC -> SM -> PM;
              均有独立流程图, 点击跳转(光接口复用 pub_opwr; FEC_C_SD/D_SD 进入 FEC_D_SD;
              SM_BIP8_SD 进入 smbip_main; PM_BIP8_SD 进入 pmbip_main);
              每层判 GFP_SD 消除, 全部未消除返回主流程
key 前缀 gsd(主流程 gsd_main)。光功率测量步骤复用公共子流程 pub_opwr。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_gsd_main():
    p = Page("gsd_main")
    p.add_title("GFP_SD 告警处理 - 主流程", x=310, y=30, w=660)
    p.add_note("GFP 层信号劣化(本端 RX_GFP_CRCERR 错包占比超门限), 紧急告警, 业务中断 | 源: 02-告警处理/GFP_SD.md p237 (章节 6.86)\n"
               "常由上游线路故障引起: 定位 -> 查线路盘表6-2 告警(跳线路排查) -> 光纤环回定位本端/对端 -> 多条/仅某支路盘分流换盘 -> 门限过低检查 -> 判消除, 仍存在联系售后",
               x=170, y=67, w=940, h=48)

    CX = 430
    start  = p.add_node("收到 GFP_SD 告警\n(GFP层信号劣化, 业务中断)", STYLE_START, x=360, y=135, w=260, h=55)
    s1     = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息\n(定位哪个支路盘的哪路业务)", STYLE_ACTION, x=350, y=215, w=280, h=70)

    # 步骤2: 检查对应线路盘是否有表6-2 所示告警
    q_line = p.add_node("告警机盘对应线路盘\n是否有表6-2 所示告警?", STYLE_DECISION, x=360, y=315, w=260, h=90)
    j_line = p.add_node("子流程: 线路故障告警排查\n(光接口/FEC/SM/PM 逐层)", STYLE_JUMP, x=350, y=450, w=280, h=55, link="gsd_line")
    q_done2 = p.add_node("线路故障告警排查后\nGFP_SD 告警消除?", STYLE_DECISION, x=360, y=550, w=260, h=80)

    # 步骤3: 用光纤环回本端线路盘光接口(接收功率在正常范围)
    a_loop = p.add_node("用光纤环回\n本端线路盘光接口\n(接收功率在正常范围)", STYLE_ACTION, x=365, y=675, w=250, h=75)
    q_loop = p.add_node("环回后\n告警是否消除?", STYLE_DECISION, x=360, y=785, w=260, h=90)
    a_remote = p.add_node("本端设备无故障\n需排查线路问题及对端\n支路盘/交叉盘/线路盘", STYLE_ACTION, x=710, y=790, w=250, h=80)
    a_local  = p.add_node("本端设备故障\n需排查本端\n支路盘/交叉盘/线路盘", STYLE_ACTION, x=20,  y=790, w=250, h=80)

    # 步骤4: 故障端多条业务/仅某支路盘分流换盘
    q_multi = p.add_node("故障端本站多条业务出现问题\n还是仅某支路盘业务出现问题?", STYLE_DECISION, x=360, y=930, w=260, h=95)
    a_cross = p.add_node("一般是交叉盘/线路盘问题\n依次更换交叉盘、线路盘", STYLE_ACTION, x=700, y=942.5, w=250, h=70)
    a_trib  = p.add_node("一般是支路盘问题\n更换支路盘", STYLE_ACTION, x=20,  y=942.5, w=250, h=70)

    # 步骤5: 门限过低检查(缺省值 20, 一般无需修改)
    q_thr = p.add_node("对应支路盘接口\nGFP信号劣化门限\n是否配置过低?", STYLE_DECISION, x=360, y=1070, w=260, h=95)
    a_thr = p.add_node("调整 GFP信号劣化门限\n(缺省值20, 一般无需修改)\n网元管理器->开销管理->数据业务", STYLE_ACTION, x=360, y=1200, w=260, h=80)

    # 步骤6: 处理后判消除
    q_done5 = p.add_node("处理后\nGFP_SD 告警仍存在?", STYLE_DECISION, x=360, y=1320, w=260, h=80)
    end_ok  = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=960, y=1087, w=180, h=60)
    end_b   = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=395, y=1445, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_line, src_side="bottom", tgt_side="top")

    # q_line: 是(下出)->j_line; 否(左出)->绕左侧通道 x=200 直下到 a_loop 左侧(跳过 j_line/q_done2)
    p.add_edge(q_line, j_line, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_line, a_loop, label="否", src_side="left", tgt_side="left", points=[(260, 360), (260, 712)])
    p.add_edge(j_line, q_done2, src_side="bottom", tgt_side="top")
    # q_done2: 是(右出)->end_ok 顶部(经 end_ok 中线 x=990 下落); 否(下出)->a_loop 主列直下
    p.add_edge(q_done2, end_ok, label="是", src_side="right", tgt_side="top", points=[(1050, 590)])
    p.add_edge(q_done2, a_loop, label="否", src_side="bottom", tgt_side="top")

    p.add_edge(a_loop, q_loop, src_side="bottom", tgt_side="top")
    # q_loop: 消除(右出)->a_remote; 未消除(左出)->a_local
    p.add_edge(q_loop, a_remote, label="消除", src_side="right", tgt_side="left")
    p.add_edge(q_loop, a_local, label="未消除", src_side="left", tgt_side="right")
    # a_remote/a_local -> q_multi: 经横向间隙(y=855)汇入 q_multi 右/左
    p.add_edge(a_remote, q_multi, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(a_local, q_multi, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;")

    # q_multi: 多条业务(右出)->a_cross; 仅某支路盘(左出)->a_trib
    p.add_edge(q_multi, a_cross, label="多条业务", src_side="right", tgt_side="left")
    p.add_edge(q_multi, a_trib, label="仅某支路盘", src_side="left", tgt_side="right")
    # a_cross/a_trib -> q_thr: a_cross 经上方间隙(y=1000)汇入 q_thr 顶部(让出右侧给 end_ok 出边);
    #                        a_trib 经下方(y=1067)汇入 q_thr 左侧
    p.add_edge(a_cross, q_thr, src_side="bottom", tgt_side="top")
    p.add_edge(a_trib, q_thr, src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=0;")

    # q_thr: 是(下出)->a_thr(主列直下); 否(左出)->绕过 a_thr 入 q_done5 左侧(通道 x=285 在主列左外)
    p.add_edge(q_thr, a_thr, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_thr, q_done5, label="否", src_side="left", tgt_side="left", points=[(345, 1117), (345, 1360)])
    # a_thr(主列)->q_done5 直下
    p.add_edge(a_thr, q_done5, src_side="bottom", tgt_side="top")

    # q_done5: 否(右出)->end_ok 底部(经 x=990 上行); 是(下出)->end_b(步骤6 售后)
    p.add_edge(q_done5, end_ok, label="否", src_side="right", tgt_side="bottom", points=[(1050, 1360)])
    p.add_edge(q_done5, end_b, label="是", src_side="bottom", tgt_side="top")
    return p


def build_gsd_line():
    p = Page("gsd_line")
    p.add_title("GFP_SD - 线路故障告警排查", x=200, y=15, w=720)
    p.add_note("子流程: GFP_SD 步骤2 - 检查告警机盘对应线路盘是否有表6-2 所示告警, 逐层排查并参照对应告警处理 | 源: 02-告警处理/GFP_SD.md p237\n"
               "光接口(IOP_LOW/HIGH) -> FEC -> SM -> PM; 均有独立流程图, 点击跳转;\n"
               "每层判 GFP_SD 是否消除, 全部未消除返回主流程(继续光纤环回定位/换盘/门限检查/售后)",
               x=90, y=52, w=900, h=48)

    CX = 360
    start = p.add_node("进入子流程\n(线路故障告警排查)", STYLE_START, x=250, y=120, w=240, h=45)

    # ---- 4 层线路故障告警排查链: 跳转/动作 -> 判断 GFP_SD 消除? ----
    # 1. 光接口: IOP_LOW/IOP_HIGH (测光功率过低/过高) -> 复用公共子流程 pub_opwr
    j_opwr = p.add_node("排查光接口告警\nIOP_LOW / IOP_HIGH\n(测输入光功率过低/过高)",
                        STYLE_JUMP, x=230, y=190, w=280, h=60, link="pub_opwr")
    q1 = p.add_node("处理后\nGFP_SD 消除?", STYLE_DECISION, x=260, y=260, w=220, h=70)

    # 2. FEC 层: FEC_C_SD/D_SD (均有独立流程图, 进入 FEC_D_SD)
    j_fec = p.add_node("排查 FEC 层告警\nFEC_C_SD / FEC_D_SD\n(均有流程, 进入 FEC_D_SD)",
                       STYLE_JUMP, x=230, y=350, w=280, h=60, link="fecdsd_main")
    q2 = p.add_node("处理后\nGFP_SD 消除?", STYLE_DECISION, x=260, y=420, w=220, h=70)

    # 3. SM 层: SM_BIP8_SD -> 跳 smbip_main
    a_sm = p.add_node("排查 SM_BIP8_SD 告警",
                      STYLE_JUMP, x=230, y=510, w=280, h=60, link="smbip_main")
    q3 = p.add_node("处理后\nGFP_SD 消除?", STYLE_DECISION, x=260, y=580, w=220, h=70)

    # 4. PM 层: PM_BIP8_SD -> 跳 pmbip_main
    a_pm = p.add_node("排查 PM_BIP8_SD 告警",
                      STYLE_JUMP, x=230, y=670, w=280, h=60, link="pmbip_main")
    q4 = p.add_node("处理后\nGFP_SD 消除?", STYLE_DECISION, x=260, y=740, w=220, h=70)

    # ---- 终止节点 ----
    # end_ok 下沉至末项判断之下, 使 q1~q4 的"是"汇入横线均在其上方 (end_ok y[785,845])
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=650, y=510, w=190, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=260, y=830, w=220, h=55, link="gsd_main")

    # ---- 边 ----
    p.add_edge(start, j_opwr, src_side="bottom", tgt_side="top")
    # 否(仍存在)链: 每个判断 -> 下一跳转/动作
    p.add_edge(j_opwr, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j_fec, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_fec, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, a_sm, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_sm, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, a_pm, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_pm, q4, src_side="bottom", tgt_side="top")
    # 末层仍存在 -> 返回主流程 (主流程继续光纤环回定位/换盘/门限检查/售后)
    p.add_edge(q4, ret, label="否", src_side="bottom", tgt_side="top")

    # 是(消除)->告警消除: 4 条独立通道汇聚入 end_ok (end_ok y[785,845], center y=815)
    # q1 -> end_ok 顶部(经 end_ok 中线 x=775 下落, 单 waypoint, 模式2 干净走法)
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="top")
    # q2~q4 -> end_ok 左侧错位(l_a/l_b/中), 通道 x 均 < 680(end_ok 左外), 避免共线与穿入
    p.add_edge(q2, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0;entryY=0;")
    p.add_edge(q3, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0;entryY=1;")
    p.add_edge(q4, end_ok, label="是", src_side="right", tgt_side="bottom")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("gsd_main", "GFP_SD-主流程", build_gsd_main),
    ("gsd_line", "GFP_SD-线路故障告警排查", build_gsd_line),
]
INDEX_ENTRIES = [
    ('GFP_SD 告警\n(2 子页面)', "gsd_main", "left"),
]
