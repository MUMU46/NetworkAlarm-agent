# -*- coding: utf-8 -*-
"""
flows/fec_d_sd.py — FEC_D_SD 告警(FEC 解码信号劣化)处理流程。源: 02-告警处理/FEC_D_SD.md (章节 6.67, p210)。

FEC_D_SD: 接收端机盘 FEC 纠错后统计误码率, 超过网管配置的解码信号劣化门限(默认 10-4)即上报,
表示解码后仍有不可纠错帧(误码超出 FEC 纠错能力)。主要告警, 系统容错降低/业务误码过多。

处理步骤按单波/多波分流(各 5 类原因), 不压缩逻辑:
  - 主流程: 定位 -> 单波/多波分流 -> 子流程跳转 -> 排查后判消除, 仍存在则联系售后
  - 单波排查(原因1-4): 门限过低 -> 光功率过高/过低(复用 pub_opwr) -> 对接 OTU FEC 编码类型不一致
    -> 光纤连接器污损/尾纤弯损老化; 末尾未消除 -> 跳机盘故障定位子流程(原因5)
  - 单波-机盘故障定位(原因5): OTU(B)/OTU(A) 盘加 5dB 光衰波分侧硬环回定位故障盘 -> 更换光模块/机盘
  - 多波排查(原因1-5): 门限过低 -> 光缆/合波光纤故障(复用 pub_linefault) -> 信号传输衰耗过大
    -> DCM 模块类型不合适 -> 外部环境异常(跳 CASETEMP_HIGH/CARD_TCT-主流程)/电磁干扰
key 前缀 fecdsd(主流程 fecdsd_main)。CARD_TCT 直接跳转 cst_main 主流程。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_fecdsd_main():
    p = Page("fecdsd_main")
    p.add_title("FEC_D_SD 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("FEC 解码信号劣化(接收端 FEC 纠错后误码率超门限, 默认 10-4), 主要告警 | 源: 02-告警处理/FEC_D_SD.md p210 (章节 6.67)\n"
               "按单波/多波分流排查, 子流程处理后判断告警是否消除, 仍存在则联系售后", x=140, y=52, w=860, h=36)

    CX = 460
    start = p.add_node("收到 FEC_D_SD 告警\n(FEC 解码信号劣化)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1    = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)
    q_wave = p.add_node("单波上告\n还是多波上告?", STYLE_DECISION, x=CX-110, y=260, w=220, h=90)
    j_single = p.add_node("子流程: 单波排查\n(门限/光功率/FEC编码/光纤/机盘)", STYLE_JUMP, x=CX+150, y=330, w=300, h=55, link="fecdsd_single")
    j_multi  = p.add_node("子流程: 多波排查\n(门限/光纤/衰耗/DCM/环境)", STYLE_JUMP, x=CX-430, y=330, w=300, h=55, link="fecdsd_multi")
    q_done = p.add_node("排查后\n告警消除?", STYLE_DECISION, x=CX-100, y=470, w=200, h=90)
    end_ok = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=CX+190, y=585, w=160, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-370, y=585, w=170, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_wave, src_side="bottom", tgt_side="top")
    p.add_edge(q_wave, j_single, label="单波", src_side="right", tgt_side="top")
    p.add_edge(q_wave, j_multi, label="多波", src_side="left", tgt_side="top")
    p.add_edge(j_single, q_done, src_side="bottom", tgt_side="top")
    p.add_edge(j_multi, q_done, src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=0;")
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="top")
    return p


def build_fecdsd_single():
    p = Page("fecdsd_single")
    p.add_title("FEC_D_SD - 单波排查", x=250, y=15, w=640)
    p.add_note("单波上告 FEC_D_SD 的排查 (对应原文单波原因1-4) | 源 p210\n"
               "逐项判断+处理+回检, 光功率异常复用公共子流程 pub_opwr; 全部排除后未消除 -> 机盘故障定位(原因5)", x=140, y=52, w=860, h=36)

    QX = 200; AX = 560; Y0 = 80; DY = 95
    start = p.add_node("进入子流程\n(已确认单波上告)", STYLE_START, x=190, y=120, w=240, h=40)

    # 原因1: 解码信号劣化门限设置过低
    q1 = p.add_node("解码信号劣化,\n门限设置过低?", STYLE_DECISION, x=210, y=175, w=200, h=75)
    a1 = p.add_node("修改门限设置\n(默认 10-4)", STYLE_ACTION, x=570, y=178, w=210, h=65)

    # 原因2: OTU 盘输入光功率过高或过低 -> 公共光功率检查 -> 结果判断
    q2 = p.add_node("输入光功率\n过高或过低?", STYLE_DECISION, x=210, y=270, w=200, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(测量并分流 IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=570, y=273, w=230, h=65, link="pub_opwr")
    q_c2 = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=210, y=365, w=200, h=75)
    end_ok_c = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=570, y=368, w=230, h=65)

    # 原因3: 对接两个 OTU 盘 FEC 编码类型不一致
    q3 = p.add_node("对接两 OTU 盘\nFEC 编码类型不一致?", STYLE_DECISION, x=210, y=460, w=200, h=75)
    a3 = p.add_node("修改编码类型\n使两盘 FEC 编码\n保持一致", STYLE_ACTION, x=570, y=463, w=210, h=65)

    # 原因4: OTU 盘与分/合波盘之间光纤故障 (检查光纤 -> 连接器污损? -> 检查尾纤 -> 弯曲/老化?)
    c4 = p.add_node("检查OTU盘与\n分/合波盘之间的光纤", STYLE_ACTION, x=210, y=555, w=200, h=65)
    q4 = p.add_node("光纤连接器\n是否有污损?", STYLE_DECISION, x=210, y=650, w=200, h=75)
    a4 = p.add_node("清洁或更换\n光纤连接器", STYLE_ACTION, x=570, y=655, w=210, h=65)
    c5 = p.add_node("检查尾纤", STYLE_ACTION, x=210, y=755, w=200, h=65)
    q5 = p.add_node("尾纤弯曲过大\n损坏或老化?", STYLE_DECISION, x=210, y=850, w=200, h=75)
    a5 = p.add_node("调整或更换\n尾纤", STYLE_ACTION, x=570, y=855, w=210, h=65)

    # 末尾: 上述排查后仍存在 -> 跳机盘故障定位(原因5); 已消除 -> 返回主流程
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=200, y=955, w=220, h=75)
    j_board = p.add_node("子流程: 单波-机盘故障定位\n(原因5:环回定位故障盘)", STYLE_JUMP, x=570, y=960, w=230, h=65, link="fecdsd_board")
    ret = p.add_node("已消除\n返回主流程", STYLE_JUMP, x=200, y=1070, w=220, h=45, link="fecdsd_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 原因1
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, src_side="top", tgt_side="right", points=[(675, 172), (410, 172)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    # 原因2: 异常 -> 光功率子流程 -> 判断消除; 正常 -> 旁路至 q_c2
    p.add_edge(q2, j_opwr, label="是", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q_c2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, q_c2, label="否,正常", src_side="bottom", tgt_side="left", points=[(310, 345), (170, 345), (170, 402)])
    p.add_edge(q_c2, end_ok_c, label="是,已消除", src_side="right", tgt_side="left")
    p.add_edge(q_c2, q3, label="否", src_side="bottom", tgt_side="top")
    # 原因3
    p.add_edge(q3, a3, label="是", src_side="right", tgt_side="left")
    p.add_edge(a3, q3, src_side="top", tgt_side="right", points=[(675, 457), (410, 457)])
    # (q3 的"否"出口在原因4块: q3 -> c4 检查光纤)
    # 原因4-检查光纤 -> 连接器
    p.add_edge(q3, c4, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(c4, q4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, a4, label="是", src_side="right", tgt_side="left")
    p.add_edge(a4, q4, src_side="top", tgt_side="right", points=[(675, 647), (410, 647)])
    # 原因4-检查尾纤 -> 弯曲/老化
    p.add_edge(q4, c5, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(c5, q5, src_side="bottom", tgt_side="top")
    p.add_edge(q5, a5, label="是", src_side="right", tgt_side="left")
    p.add_edge(a5, q5, src_side="top", tgt_side="right", points=[(675, 847), (410, 847)])
    p.add_edge(q5, q_end, label="否", src_side="bottom", tgt_side="top")
    # 末尾
    p.add_edge(q_end, j_board, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_end, ret, label="否,已消除", src_side="bottom", tgt_side="top")
    return p


def build_fecdsd_board():
    p = Page("fecdsd_board")
    p.add_title("FEC_D_SD - 单波-机盘故障定位", x=200, y=15, w=760)
    p.add_note("单波原因5: 上报机盘或对端站 OTU 盘故障 (对应原文单波原因5) | 源 p210\n"
               "对 OTU(B)/OTU(A) 盘加 5dB 固定光衰后波分侧硬环回定位故障盘, 再更换光模块/机盘", x=120, y=52, w=880, h=36)

    CX = 380; RX = 680
    start = p.add_node("进入子流程\n(单波原因5:机盘故障定位)", STYLE_START, x=CX-120, y=100, w=240, h=40)
    a1 = p.add_node("对 OTU(B) 盘使用尾纤\n并加 5dB 固定光衰\n进行波分侧硬环回", STYLE_ACTION, x=CX-150, y=160, w=300, h=65)
    q1 = p.add_node("OTU(B) 盘告警\n未消失?", STYLE_DECISION, x=CX-110, y=240, w=220, h=80)
    a2 = p.add_node("解除 OTU(B) 环回\n对 OTU(A) 盘加 5dB 光衰\n进行波分侧硬环回", STYLE_ACTION, x=CX-150, y=350, w=300, h=65)
    q2 = p.add_node("OTU(A) 盘告警\n未消失?", STYLE_DECISION, x=CX-110, y=435, w=220, h=80)
    # 故障盘定位后: 判定是否可插拔光模块 -> 是:更换光模块 / 否:更换机盘 (判断与动作拆分)
    q_fix = p.add_node("机盘支持\n可插拔光模块?", STYLE_DECISION, x=RX, y=435, w=230, h=75)
    a_fix_m = p.add_node("更换故障\n可插拔光模块", STYLE_ACTION, x=RX, y=545, w=230, h=65)
    a_fix_b = p.add_node("更换故障\n机盘", STYLE_ACTION, x=950, y=545, w=230, h=65)
    q_end = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=545, w=220, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX-90, y=650, w=180, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=40, y=550, w=180, h=60)
    warn = p.add_node("注意\n环回操作会中断\n环回点业务\n操作时需关注\n业务影响", STYLE_WARN, x=10, y=320, w=170, h=90)

    # ====== 边 ======
    p.add_edge(start, a1, src_side="bottom", tgt_side="top")
    p.add_edge(a1, q1, src_side="bottom", tgt_side="top")
    # q1: 是(B盘故障)->q_fix 顶入; 否(B正常)->a2
    p.add_edge(q1, q_fix, label="是,B盘故障", src_side="right", tgt_side="top")
    p.add_edge(q1, a2, label="否,B正常", src_side="bottom", tgt_side="top")
    p.add_edge(a2, q2, src_side="bottom", tgt_side="top")
    # q2: 是(A盘故障)->q_fix 左入; 否(两盘均正常)->q_end
    p.add_edge(q2, q_fix, label="是,A盘故障", src_side="right", tgt_side="left")
    p.add_edge(q2, q_end, label="否,两盘正常", src_side="bottom", tgt_side="top")
    # q_fix: 是->更换光模块, 否->更换机盘
    p.add_edge(q_fix, a_fix_m, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_fix, a_fix_b, label="否", src_side="right", tgt_side="left")
    # 处理后回 q_end (a_fix_m 左出直入 q_end 右侧; a_fix_b 底出经下方通道绕入 q_end 右侧下方入口)
    p.add_edge(a_fix_m, q_end, src_side="left", tgt_side="right")
    p.add_edge(a_fix_b, q_end, src_side="bottom", tgt_side="right",
               points=[(1065, 700), (560, 700), (560, 597)], anchors="entryX=1;entryY=0.7;")
    # q_end: 是->end_ok; 否->end_b(左侧)
    p.add_edge(q_end, end_ok, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_end, end_b, label="否", src_side="left", tgt_side="right")
    return p


def build_fecdsd_multi():
    p = Page("fecdsd_multi")
    p.add_title("FEC_D_SD - 多波排查", x=250, y=15, w=640)
    p.add_note("多波上告 FEC_D_SD 的排查 (对应原文多波原因1-5) | 源 p210\n"
               "逐项判断+处理+回检, 光缆/合波光纤故障复用 pub_linefault; 外部环境异常跳 CASETEMP_HIGH/CARD_TCT-主流程, 再查电磁干扰", x=120, y=52, w=900, h=36)

    QX = 200; AX = 560; Y0 = 80; DY = 95
    start = p.add_node("进入子流程\n(已确认多波上告)", STYLE_START, x=QX-20, y=110, w=240, h=40)

    # 原因1: 门限过低
    q1 = p.add_node("解码信号劣化,\n门限设置过低?", STYLE_DECISION, x=QX, y=165, w=200, h=75)
    a1 = p.add_node("修改门限设置\n(默认 10-4)", STYLE_ACTION, x=AX, y=168, w=210, h=65)

    # 原因2: 光缆或合波部分光纤故障 -> 公共线路故障排查 -> 结果判断
    q2 = p.add_node("光缆或合波\n部分光纤故障?", STYLE_DECISION, x=QX, y=260, w=200, h=75)
    j_fiber = p.add_node("公共子流程: 线路故障排查\n(检查光纤/清洁/处理光缆)", STYLE_JUMP, x=AX, y=263, w=230, h=65, link="pub_linefault")
    q_c2 = p.add_node("光纤排查后\n告警消除?", STYLE_DECISION, x=QX, y=355, w=200, h=75)
    end_ok_c = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=AX, y=358, w=230, h=65)

    # 原因3: 信号在线路传输中损耗过大
    q3 = p.add_node("信号传输损耗\n(衰减值)过大?", STYLE_DECISION, x=QX, y=450, w=200, h=75)
    a3 = p.add_node("逐段测量光衰减\n调节至设计范围内", STYLE_ACTION, x=AX, y=453, w=210, h=65)

    # 原因4: DCM 模块类型不合适
    q4 = p.add_node("DCM 模块\n类型不合适?", STYLE_DECISION, x=QX, y=545, w=200, h=75)
    a4 = p.add_node("更换合适的\nDCM 模块", STYLE_ACTION, x=AX, y=548, w=210, h=65)

    # 原因5: 外部环境异常 (温度/防尘网/风扇 -> 跳 CASETEMP_HIGH/CARD_TCT-主流程 -> 回检; 再查电磁干扰)
    q5 = p.add_node("机房环境异常?\n(温度/防尘网/风扇)", STYLE_DECISION, x=QX, y=640, w=200, h=75)
    j_ctct = p.add_node("CASETEMP_HIGH/CARD_TCT-主流程\n(散热链处理)", STYLE_JUMP, x=AX, y=640, w=230, h=70, link="cst_main")
    # CARD_TCT 处理后回检 (2026-08-21 补断链, 对齐 SOP 4-E-5 两级结构:
    # 原 q5 是->j_ctct 即终态, 环境异常场景永远到不了电磁干扰分支)
    q_c5 = p.add_node("CARD_TCT 处理后\n告警消除?", STYLE_DECISION, x=QX, y=735, w=200, h=75)
    q6 = p.add_node("外部存在\n电磁干扰源?", STYLE_DECISION, x=QX, y=830, w=200, h=75)
    a6 = p.add_node("排查并消除外部干扰源\n(调整布线/接地)", STYLE_ACTION, x=AX, y=833, w=210, h=65)

    # 末尾: 上述排查后仍存在 -> 售后; 已消除 -> 返回主流程
    qy_end = Y0 + 55 + 8*DY + 10
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=QX-10, y=935, w=220, h=75)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=AX, y=940, w=210, h=60)
    ret   = p.add_node("已消除\n返回主流程", STYLE_JUMP, x=QX-10, y=1050, w=220, h=45, link="fecdsd_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 原因1
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, src_side="top", tgt_side="right", points=[(665, 162), (400, 162)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    # 原因2: 是->光纤子流程->判断消除; 否->旁路至 q_c2
    p.add_edge(q2, j_fiber, label="是", src_side="right", tgt_side="left")
    p.add_edge(j_fiber, q_c2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, q_c2, label="否", src_side="bottom", tgt_side="left", points=[(300, 335), (160, 335), (160, 392)])
    p.add_edge(q_c2, end_ok_c, label="是,已消除", src_side="right", tgt_side="left")
    p.add_edge(q_c2, q3, label="否", src_side="bottom", tgt_side="top")
    # 原因3
    p.add_edge(q3, a3, label="是", src_side="right", tgt_side="left")
    p.add_edge(a3, q3, src_side="top", tgt_side="right", points=[(665, 447), (400, 447)])
    p.add_edge(q3, q4, label="否", src_side="bottom", tgt_side="top")
    # 原因4
    p.add_edge(q4, a4, label="是", src_side="right", tgt_side="left")
    p.add_edge(a4, q4, src_side="top", tgt_side="right", points=[(665, 542), (400, 542)])
    p.add_edge(q4, q5, label="否", src_side="bottom", tgt_side="top")
    # 原因5-环境: 是->跳 CASETEMP_HIGH/CARD_TCT-主流程 -> 回检(未消除续查电磁干扰, 已消除返回);
    # 否->旁路至 q6 (经左通道绕开 q_c5)
    p.add_edge(q5, j_ctct, label="是", src_side="right", tgt_side="left")
    p.add_edge(j_ctct, q_c5, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0.5;", points=[(AX+115, 772)])
    p.add_edge(q_c5, q6, label="否,仍存在", src_side="bottom", tgt_side="top")
    p.add_edge(q_c5, ret, label="是,已消除", src_side="left", tgt_side="left", points=[(120, 772), (120, 1072)])
    p.add_edge(q5, q6, label="否", src_side="bottom", tgt_side="left", points=[(300, 715), (160, 715), (160, 867)])
    # 原因5-电磁干扰
    p.add_edge(q6, a6, label="是", src_side="right", tgt_side="left")
    p.add_edge(a6, q6, src_side="top", tgt_side="right", points=[(665, 827), (400, 827)])
    p.add_edge(q6, q_end, label="否", src_side="bottom", tgt_side="top")
    # 末尾
    p.add_edge(q_end, end_b, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_end, ret, label="否,已消除", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("fecdsd_main", "FEC_D_SD-主流程", build_fecdsd_main),
    ("fecdsd_single", "FEC_D_SD-单波排查", build_fecdsd_single),
    ("fecdsd_board", "FEC_D_SD-单波-机盘故障定位", build_fecdsd_board),
    ("fecdsd_multi", "FEC_D_SD-多波排查", build_fecdsd_multi),
]
INDEX_ENTRIES = [
    ('FEC_D_SD 告警\n(4 子页面)', "fecdsd_main", "left"),
]
