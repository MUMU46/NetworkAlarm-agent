# -*- coding: utf-8 -*-
"""
flows/pm_bip8_sd.py — PM_BIP8_SD 告警(PM 信号劣化/误码)处理流程。
源: 02-告警处理/PM_BIP8_SD.md (章节 6.213, p403)。

PM 监测使能"激活"时, 若 PM 所监测段的线路信号劣化, 使机盘接收到的 PM_BIP8
误码率超过网管设定的"BIP信号劣化门限"(缺省 1E-8, 可设 1E-6~1E-9)即上报。
BIP8 为比特间插奇偶校验-8 编码, 用于通道监视的误码检测。业务存在误码,
影响信号传输质量。

处理步骤与 SM_BIP8_SD 同质(PM 为更低阶段): 定位 -> 门限配置检查 -> 按
多波/单波上告分流排查(步骤3/步骤4) -> 仍存在依次更换本端/对端机盘 ->
仍存在联系售后。其中"检查光功率/光纤/误码性能值/OSNR/非线性"(多波, 原文
步骤3-1~3-5)与"色散补偿/更换本端机盘"(单波, 原文步骤4-1~4-2)按可能原因
展开为独立子流程:
  输入光功率不足/过载 -> 复用公共子流程 pub_opwr。

三页面:
  - pmbip_main   主流程: 定位 -> 门限配置检查(不正确则修改并回检) -> 按
                 多波/单波上告分流跳子流程 -> 判消除 -> 仍存在更换对端机盘
                 -> 判仍存在 -> 售后
  - pmbip_multi  多波排查: 光功率(pub_opwr) -> 光纤要求 -> 误码性能值 ->
                 OSNR -> 光纤非线性, 各判断+处理+回检, 末尾判消除,
                 未解决返回主流程
  - pmbip_single 单波排查: 色散补偿(判断+处理+回检) -> 更换本端站点告警机盘
                 -> 判仍存在, 未解决返回主流程
key 前缀 pmbip(主流程 pmbip_main), 避免与 smbip/smbdi/smtim 冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_pmbip_main():
    p = Page("pmbip_main")
    p.add_title("PM_BIP8_SD 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("PM 信号劣化 (PM 监测使能\"激活\"时, 线路信号劣化致 PM_BIP8 误码率超过网管\"BIP信号劣化门限\", 缺省 1E-8) | 源: 02-告警处理/PM_BIP8_SD.md p403 (章节 6.213)\n"
               "定位 -> 门限配置检查(不正确则修改并回检) -> 按多波/单波上告分流跳子流程 -> 判消除 -> 更换对端机盘 -> 判仍存在, 穷尽联系售后",
               x=110, y=52, w=900, h=36)

    CX = 460
    start = p.add_node("收到 PM_BIP8_SD 告警\n(PM 信号劣化, BIP8 误码率超门限)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    # 步骤2: 检查"BIP信号劣化门限"配置 -> 不正确则修改并回检
    q1 = p.add_node("\"BIP信号劣化门限\"\n设置正确?", STYLE_DECISION, x=CX-110, y=260, w=220, h=75)
    a_thr = p.add_node("修改门限配置\n(\"BIP信号劣化门限\", PM连接监测配置)", STYLE_ACTION, x=CX+155, y=265, w=230, h=65)

    # 步骤3/4: 多波/单波上告分流 -> 子流程
    q_loc = p.add_node("告警方式?\n(多波上告/单波上告)", STYLE_DECISION, x=CX-130, y=375, w=260, h=90)
    j_multi = p.add_node("子流程: 多波排查\n(光功率/光纤/误码性能/OSNR/非线性)", STYLE_JUMP, x=CX+150, y=500, w=300, h=55, link="pmbip_multi")
    j_single = p.add_node("子流程: 单波排查\n(色散补偿/更换本端盘)", STYLE_JUMP, x=CX-450, y=500, w=300, h=55, link="pmbip_single")

    q_done = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-100, y=580, w=200, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+230, y=650, w=170, h=60)

    # 步骤5: 更换对端站点相关机盘
    a_peer = p.add_node("更换对端站点\n相关机盘", STYLE_ACTION, x=CX-130, y=700, w=260, h=55)
    q_peer = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=785, w=200, h=75)

    # 步骤6: 联系售后
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-95, y=895, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q1, src_side="bottom", tgt_side="top")
    # q1: 是(设置正确)->分流; 否(不正确)->修改门限 -> 回检 q1
    p.add_edge(q1, q_loc, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q1, a_thr, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_thr, q1, src_side="top", tgt_side="right",
               points=[(CX+270, 257), (CX+110, 257)])
    # 分流: 多波 -> 右跳转; 单波 -> 左跳转 (两路从上方汇入 q_done)
    p.add_edge(q_loc, j_multi, label="多波", src_side="right", tgt_side="top")
    p.add_edge(q_loc, j_single, label="单波", src_side="left", tgt_side="top")
    p.add_edge(j_multi, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(j_single, q_done, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;")
    # q_done: 是(消除)->end_ok 顶部; 否(仍存在)->换对端盘
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q_done, a_peer, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_peer, q_peer, src_side="bottom", tgt_side="top")
    # q_peer: 否(消除)->end_ok 左外侧通道 x=660 入左侧; 是(仍存在)->售后
    p.add_edge(q_peer, end_ok, label="否", src_side="right", tgt_side="bottom")
    p.add_edge(q_peer, end_b, label="是", src_side="bottom", tgt_side="top")
    return p


def build_pmbip_multi():
    p = Page("pmbip_multi")
    p.add_title("PM_BIP8_SD - 多波排查", x=250, y=15, w=640)
    p.add_note("子流程: 多波上告排查 (对应原文步骤3-1~3-5) | 源: 02-告警处理/PM_BIP8_SD.md p403\n"
               "输入光功率不足/过载复用公共子流程 pub_opwr; 光纤要求/误码性能值/OSNR/光纤非线性 各判断+处理+回检, 末尾判消除, 未解决返回主流程",
               x=110, y=52, w=900, h=36)

    QX = 200; AX = 480; EX = 790; Y0 = 75; DY = 78
    start = p.add_node("进入子流程\n(多波上告排查)", STYLE_START, x=160, y=100, w=240, h=40)

    # 步骤3-1: 告警光口光功率 -> 公共光功率检查 -> 处理后判断
    q1 = p.add_node("告警光口输入\n光功率正常?", STYLE_DECISION, x=175, y=160, w=210, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=460, y=170, w=230, h=65, link="pub_opwr")
    q1b = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=175, y=270, w=210, h=75)

    # 步骤3-2: 光纤要求 (判断+处理+回检)
    q2 = p.add_node("光纤满足要求?\n(折弯≥38mm/连接良好\n/连接器清洁/光缆完好)", STYLE_DECISION, x=175, y=370, w=210, h=75)
    a_fiber = p.add_node("清洁光纤连接器\n或更换光纤", STYLE_ACTION, x=460, y=375, w=230, h=65)

    # 步骤3-3: 检查告警光口的误码性能值 -> 判仍存在
    a_ber = p.add_node("检查告警光口\n误码性能值", STYLE_ACTION, x=175, y=480, w=210, h=65)
    q3 = p.add_node("检查后\n告警仍存在?", STYLE_DECISION, x=175, y=570.5, w=210, h=75)

    # 步骤3-4: 光信号 OSNR 过低 (判断+处理+回检)
    q4 = p.add_node("光信号 OSNR\n低于机盘最小要求?", STYLE_DECISION, x=175, y=682, w=210, h=75)
    a_osnr = p.add_node("光谱仪扫描光谱,调节线路\n各节点放大器输出光功率\n满足最小OSNR要求", STYLE_ACTION, x=460, y=687, w=230, h=65)

    # 步骤3-5: 光纤非线性效应影响 (判断+处理+回检)
    q5 = p.add_node("光纤规格/非线性效应\n是否满足要求?", STYLE_DECISION, x=175, y=790, w=210, h=75)
    a_nl = p.add_node("检查光纤规格,分析非线性效应\n(可调线路盘入纤光功率验证:\n误码随光功率变化即非线性)\n消除或减小此影响", STYLE_ACTION, x=460, y=795, w=230, h=65)

    # 末尾: 排查后判消除, 未解决返回主流程
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=165, y=900, w=230, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=770, y=578, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=155, y=1000, w=250, h=55, link="pmbip_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤3-1: 光功率
    p.add_edge(q1, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q1b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q1, q1b, label="是,正常", src_side="bottom", tgt_side="top")
    p.add_edge(q1b, q2, label="否", src_side="bottom", tgt_side="top")
    # 步骤3-2: 光纤要求 (判断+处理+回检)
    p.add_edge(q2, a_fiber, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_fiber, q2, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    # 步骤3-3: 误码性能值 -> 判仍存在
    p.add_edge(q2, a_ber, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_ber, q3, src_side="bottom", tgt_side="top")
    # 步骤3-4: OSNR (判断+处理+回检)
    p.add_edge(q3, q4, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q4, a_osnr, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_osnr, q4, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q4, q5, label="否", src_side="bottom", tgt_side="top")
    # 步骤3-5: 光纤非线性 (判断+处理+回检)
    p.add_edge(q5, a_nl, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_nl, q5, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q5, q_end, label="否", src_side="bottom", tgt_side="top")
    # 已消除 -> end_ok (q1b 顶入 / q3 左外通道入左 / q_end 右外通道入右)
    p.add_edge(q1b, end_ok, label="是,已消除", src_side="right", tgt_side="top")
    p.add_edge(q3, end_ok, label="否,已消除", src_side="right", tgt_side="left")
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="bottom")
    # 末尾: 仍存在 -> 返回主流程
    p.add_edge(q_end, ret, label="是", src_side="bottom", tgt_side="top")
    return p


def build_pmbip_single():
    p = Page("pmbip_single")
    p.add_title("PM_BIP8_SD - 单波排查", x=250, y=15, w=640)
    p.add_note("子流程: 单波上告排查 (对应原文步骤4-1~4-2) | 源: 02-告警处理/PM_BIP8_SD.md p403\n"
               "色散补偿(判断+处理+回检) -> 更换本端站点告警机盘 -> 判仍存在, 未解决返回主流程",
               x=110, y=52, w=900, h=36)

    QX = 200; AX = 480; EX = 790; Y0 = 75; DY = 85
    start = p.add_node("进入子流程\n(单波上告排查)", STYLE_START, x=155, y=130, w=240, h=40)

    # 步骤4-1: 色散补偿需求 (判断+处理+回检)
    q1 = p.add_node("需要色散补偿?", STYLE_DECISION, x=170, y=205, w=210, h=75)
    a_disp = p.add_node("按工程实际线路计算\n色散补偿需求\n合理进行色散补偿", STYLE_ACTION, x=450, y=208, w=230, h=65)

    # 步骤4-2: 更换本端站点告警机盘
    a_local = p.add_node("更换本端站点\n告警机盘", STYLE_ACTION, x=170, y=310, w=210, h=65)
    q2 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=170, y=410, w=210, h=75)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=510, y=417.5, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=150, y=520, w=250, h=55, link="pmbip_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤4-1: 色散补偿 (判断+处理+回检)
    p.add_edge(q1, a_disp, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_disp, q1, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    # 步骤4-2: 更换本端盘 -> 判仍存在
    p.add_edge(q1, a_local, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_local, q2, src_side="bottom", tgt_side="top")
    # q2: 否(消除)->end_ok 右外通道入右; 是(仍存在)->返回主流程
    p.add_edge(q2, end_ok, label="否,已消除", src_side="right", tgt_side="left")
    p.add_edge(q2, ret, label="是", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("pmbip_main", "PM_BIP8_SD-主流程", build_pmbip_main),
    ("pmbip_multi", "PM_BIP8_SD-多波排查", build_pmbip_multi),
    ("pmbip_single", "PM_BIP8_SD-单波排查", build_pmbip_single),
]
INDEX_ENTRIES = [
    ('PM_BIP8_SD 告警\n(3 子页面)', "pmbip_main", "left"),
]
