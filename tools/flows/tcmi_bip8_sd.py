# -*- coding: utf-8 -*-
"""
flows/tcmi_bip8_sd.py — TCMi_BIP8_SD 告警(TCMi 信号劣化/误码)处理流程。
源: 02-告警处理/TCMi_BIP8_SD.md (章节 6.296, p508)。

TCMi(i=1~6) 为串接监测段(TCM)。监测使能"激活"时, 若 TCMi 所监测段的线路
信号劣化, 使机盘接收到的 TCMi_BIP8 误码率超过网管设定的"BIP信号劣化门限"
即上报。次要告警, 业务存在误码, 影响信号传输质量。

处理步骤为单链(定位 -> 门限配置检查 -> 误码性能/光路质量排查 -> 仍存在
依次更换本端/对端机盘 -> 仍存在联系售后), 其中"检查产生该告警光口的误码
性能值"(原文步骤3)按可能原因展开为独立子流程:
  输入光功率不足/过载 -> 复用公共子流程 pub_opwr; 光纤要求不满足/光信号OSNR
  过低/光纤非线性效应影响/需要色散补偿 各判断+处理+回检。

两页面:
  - tcbip_main  主流程: 定位 -> 门限配置检查(不正确则修改并回检) -> 跳
                 「误码性能/光路质量排查」 -> 判消除 -> 仍存在更换本端机盘
                 -> 判 -> 更换对端机盘 -> 判 -> 售后
  - tcbip_ber   误码性能/光路质量排查: 光功率(pub_opwr) -> 光纤要求 -> OSNR
                 -> 光纤非线性 -> 色散补偿, 各判+处理+回检, 末尾判消除,
                未解决返回主流程
key 前缀 tcbip(主流程 tcbip_main), 避免与 smbip/pmbip/smbdi 等冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_tcbip_main():
    p = Page("tcbip_main")
    p.add_title("TCMi_BIP8_SD 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("TCMi 信号劣化 (TCMi(i=1~6) 串接监测使能\"激活\"时, 线路信号劣化致 TCMi_BIP8 误码率超过网管\"BIP信号劣化门限\") | 源: 02-告警处理/TCMi_BIP8_SD.md p508 (章节 6.296)\n"
               "定位 -> 门限配置检查(不正确则修改并回检) -> 跳「误码性能/光路质量排查」子流程 -> 判消除 -> 仍存在依次更换本端/对端机盘, 各判仍存在, 穷尽联系售后",
               x=110, y=52, w=900, h=36)

    CX = 460
    start = p.add_node("收到 TCMi_BIP8_SD 告警\n(TCMi 信号劣化, BIP8 误码率超门限)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    # 步骤2: 检查"BIP信号劣化门限"配置 -> 不正确则修改并回检
    q1 = p.add_node("\"BIP信号劣化门限\"\n设置正确?", STYLE_DECISION, x=CX-110, y=260, w=220, h=75)
    a_thr = p.add_node("修改门限配置\n(\"BIP信号劣化门限\")", STYLE_ACTION, x=CX+155, y=265, w=230, h=65)

    # 步骤3: 检查产生该告警光口的误码性能值 -> 子流程
    j_ber = p.add_node("子流程: 误码性能/光路质量排查\n(光功率/光纤/OSNR/非线性/色散)", STYLE_JUMP, x=CX-140, y=370, w=280, h=55, link="tcbip_ber")
    q2 = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=455, w=220, h=75)

    # 步骤6: 更换本端站点告警机盘
    a_local = p.add_node("更换本端站点\n告警机盘", STYLE_ACTION, x=CX-130, y=565, w=260, h=55)
    q3 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=655, w=200, h=75)

    # 步骤7: 更换对端站点相关机盘
    a_peer = p.add_node("更换对端站点\n相关机盘", STYLE_ACTION, x=CX-130, y=765, w=260, h=55)
    q4 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=855, w=200, h=75)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+230, y=662.5, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-95, y=965, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q1, src_side="bottom", tgt_side="top")
    # q1: 是(设置正确)->子流程; 否(不正确)->修改门限 -> 回检 q1
    p.add_edge(q1, j_ber, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q1, a_thr, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_thr, q1, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(j_ber, q2, src_side="bottom", tgt_side="top")
    # q2: 是(消除)->end_ok 顶部中线; 否(仍存在)->换本端盘
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q2, a_local, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_local, q3, src_side="bottom", tgt_side="top")
    # q3: 否(消除)->end_ok 左外侧通道 x=660 入左侧; 是(仍存在)->换对端盘
    p.add_edge(q3, end_ok, label="否", src_side="right", tgt_side="left")
    p.add_edge(q3, a_peer, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_peer, q4, src_side="bottom", tgt_side="top")
    # q4: 否(消除)->end_ok 右外侧通道 x=870 入右侧; 是(仍存在)->售后
    p.add_edge(q4, end_ok, label="否", src_side="right", tgt_side="right", points=[(890, 893), (890, 693)])
    p.add_edge(q4, end_b, label="是", src_side="bottom", tgt_side="top")
    return p


def build_tcbip_ber():
    p = Page("tcbip_ber")
    p.add_title("TCMi_BIP8_SD - 误码性能/光路质量排查", x=200, y=15, w=720)
    p.add_note("子流程: 检查产生告警光口的误码性能值 (对应原文步骤3-5) | 源: 02-告警处理/TCMi_BIP8_SD.md p508\n"
               "输入光功率不足/过载复用公共子流程 pub_opwr; 光纤要求/OSNR过低/光纤非线性/色散补偿 各判断+处理+回检, 末尾判消除, 未解决返回主流程",
               x=120, y=52, w=900, h=36)

    QX = 200; AX = 480; EX = 790; Y0 = 75; DY = 85
    start = p.add_node("进入子流程\n(误码性能/光路质量排查)", STYLE_START, x=125, y=140, w=240, h=40)

    # 步骤3-a: 告警光口光功率 -> 公共光功率检查 -> 处理后判断
    q1 = p.add_node("告警光口输入\n光功率正常?", STYLE_DECISION, x=140, y=220, w=210, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=430, y=225, w=230, h=65, link="pub_opwr")
    q1b = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=140, y=400, w=210, h=75)

    # 步骤3-b: 光纤要求 (判断+处理+回检)
    q2 = p.add_node("光纤满足要求?\n(折弯≥38mm/连接良好\n/连接器清洁/光缆完好)", STYLE_DECISION, x=140, y=510, w=210, h=75)
    a_fiber = p.add_node("清洁光纤连接器\n或更换光纤", STYLE_ACTION, x=410, y=515, w=230, h=65)

    # 步骤4: 光信号 OSNR 过低 (判断+处理+回检)
    q3 = p.add_node("光信号 OSNR\n低于机盘最小要求?", STYLE_DECISION, x=140, y=630, w=210, h=75)
    a_osnr = p.add_node("光谱仪扫描光谱,调节线路\n各节点放大器输出光功率\n满足最小OSNR要求", STYLE_ACTION, x=420, y=635, w=230, h=65)

    # 步骤5-a: 光纤非线性效应影响 (判断+处理+回检)
    q4 = p.add_node("光纤规格/非线性效应\n是否满足要求?", STYLE_DECISION, x=140, y=740, w=210, h=75)
    a_nl = p.add_node("检查光纤规格,分析\n非线性效应影响\n消除或减小此影响", STYLE_ACTION, x=420, y=745, w=230, h=65)

    # 步骤5-b: 色散补偿需求 (判断+处理+回检)
    q5 = p.add_node("需要色散补偿?", STYLE_DECISION, x=140, y=860, w=210, h=75)
    a_disp = p.add_node("按工程实际线路计算\n色散补偿需求\n合理进行色散补偿", STYLE_ACTION, x=400, y=865, w=230, h=65)

    # 末尾: 排查后判消除, 未解决返回主流程
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=130, y=960, w=230, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=730, y=850, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=120, y=1080, w=250, h=55, link="tcbip_main")

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 步骤3-a: 光功率
    p.add_edge(q1, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q1b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q1, q1b, label="是,正常", src_side="bottom", tgt_side="top")
    p.add_edge(q1b, q2, label="否", src_side="bottom", tgt_side="top")
    # 步骤3-b: 光纤要求 (判断+处理+回检)
    p.add_edge(q2, a_fiber, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_fiber, q2, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q2, q3, label="是", src_side="bottom", tgt_side="top")
    # 步骤4: OSNR (判断+处理+回检)
    p.add_edge(q3, a_osnr, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_osnr, q3, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q3, q4, label="否", src_side="bottom", tgt_side="top")
    # 步骤5-a: 光纤非线性 (判断+处理+回检)
    p.add_edge(q4, a_nl, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_nl, q4, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q4, q5, label="否", src_side="bottom", tgt_side="top")
    # 步骤5-b: 色散补偿 (判断+处理+回检)
    p.add_edge(q5, a_disp, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_disp, q5, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q5, q_end, label="否", src_side="bottom", tgt_side="top")
    # 已消除 -> end_ok (顶入 / 右外通道入右, 避免共线与穿入)
    p.add_edge(q1b, end_ok, label="是,已消除", src_side="right", tgt_side="top",
               points=[(820, 437.5)])
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="bottom")
    # 末尾: 仍存在 -> 返回主流程
    p.add_edge(q_end, ret, label="是", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("tcbip_main", "TCMi_BIP8_SD-主流程", build_tcbip_main),
    ("tcbip_ber", "TCMi_BIP8_SD-误码性能光路排查", build_tcbip_ber),
]
INDEX_ENTRIES = [
    ('TCMi_BIP8_SD 告警\n(2 子页面)', "tcbip_main", "left"),
]
