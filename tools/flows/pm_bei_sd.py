# -*- coding: utf-8 -*-
"""
flows/pm_bei_sd.py — PM_BEI_SD 告警(PM 后向信号劣化, PM 层回插告警)处理流程。
源: 02-告警处理/PM_BEI_SD.md (章节 6.212, p400)。

PM 监测使能"激活"时, 若 PM 所监测段的线路信号劣化, 下游机盘将其接收端
校验产生的 PM_BIP8_CV 通过 BEI 反插回线路, 本站机盘 PM_BEI 误码率超过网管
设定的"BEI信号劣化门限"(缺省 1E-8, 可设 1E-6~1E-9)即上报。回插告警, 本方向
业务正常、反方向业务劣化(上游站点上报 PM_BEI_SD 说明下游站点上报
PM_BIP8_SD)。

处理步骤与 SM_BEI_SD 同质(PM 为更低阶段), 单链: 定位 -> 门限配置检查 ->
检查告警光口误码性能值(光功率/光纤要求) -> 仍存在依次 OSNR/色散补偿 ->
仍存在依次更换本端/对端站点相关机盘 -> 仍存在联系售后。其中"检查误码性能值
及线路质量"按步骤3~5 展开为独立子流程:
  输入光功率不足/过载 -> 复用公共子流程 pub_opwr;
  对端上报 PM_BIP8_SD(可能原因2)因 PM_BIP8_SD 有独立流程页(pmbip_main),
  展开为跳转处理。

两页面:
  - pmbeisd_main  主流程: 定位 -> 门限配置检查(不正确则修改并回检) -> 跳
                 「误码与线路排查」 -> 判消除 -> 跳「处理 PM_BIP8_SD 告警」
                 -> 判消除 -> 更换本端站点告警机盘 -> 判 -> 更换对端站点
                 相关机盘 -> 判 -> 售后
  - pmbeisd_perf  误码与线路排查: 检查误码性能值 -> 光功率(pub_opwr) ->
                 光纤要求 -> OSNR -> 色散补偿, 各判断+处理+回检, 末尾
                 判消除, 未解决返回主流程
key 前缀 pmbeisd(主流程 pmbeisd_main), 避免与 pmbip/pmbei 冲突。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_pmbeisd_main():
    p = Page("pmbeisd_main")
    p.add_title("PM_BEI_SD 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("PM 后向信号劣化 (PM 层回插告警, 对端 PM_BIP8_SD 误码率超网管\"BEI信号劣化门限\", 缺省 1E-8) | 源: 02-告警处理/PM_BEI_SD.md p400 (章节 6.212)\n"
               "本方向业务正常、反方向业务劣化; 定位 -> 门限配置检查(不正确则修改并回检) -> 跳「误码与线路排查」-> 判消除 -> 跳「处理 PM_BIP8_SD 告警」-> 判消除 -> 更换本端站点告警机盘 -> 判 -> 更换对端站点相关机盘 -> 判 -> 售后",
               x=110, y=52, w=900, h=36)

    CX = 460
    start = p.add_node("收到 PM_BEI_SD 告警\n(PM 后向信号劣化, 回插告警)", STYLE_START, x=CX-130, y=85, w=260, h=55)
    s1 = p.add_node("进入网管查看 PM_BEI_SD 告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=170, w=280, h=55)

    # 步骤2: 检查"BEI信号劣化门限"配置 -> 不正确则修改并回检
    q1 = p.add_node("\"BEI信号劣化门限\"\n设置正确?", STYLE_DECISION, x=CX-110, y=260, w=220, h=75)
    a_thr = p.add_node("修改门限配置\n(\"BEI信号劣化门限\", PM连接监测配置)", STYLE_ACTION, x=CX+155, y=265, w=230, h=65)

    # 步骤3~5: 检查误码性能值及线路质量 -> 子流程
    j_perf = p.add_node("子流程: 误码与线路排查\n(误码性能值/光功率/光纤/OSNR/色散)", STYLE_JUMP, x=CX-140, y=370, w=280, h=55, link="pmbeisd_perf")
    q2 = p.add_node("子流程处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=455, w=220, h=75)

    # 可能原因2: 对端上报 PM_BIP8_SD -> PM_BIP8_SD 有独立流程页, 展开为跳转
    j_bip8 = p.add_node("处理 PM_BIP8_SD 告警\n(对端误码机盘, 独立流程页)", STYLE_JUMP, x=CX-140, y=565, w=280, h=55, link="pmbip_main")
    q3 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=655, w=220, h=75)

    # 步骤6: 更换本端站点告警机盘
    a_local = p.add_node("更换本端站点\n告警机盘", STYLE_ACTION, x=CX-130, y=765, w=260, h=55)
    q4 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=855, w=200, h=75)

    # 步骤7: 更换对端站点相关机盘
    a_peer = p.add_node("更换对端站点\n相关机盘", STYLE_ACTION, x=CX-130, y=960, w=260, h=55)
    q5 = p.add_node("更换后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=1035, w=200, h=75)

    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=750, y=867, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-95, y=1150, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q1, src_side="bottom", tgt_side="top")
    # q1: 是(设置正确)->子流程; 否(不正确)->修改门限 -> 回检 q1
    p.add_edge(q1, j_perf, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q1, a_thr, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_thr, q1, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(j_perf, q2, src_side="bottom", tgt_side="top")
    # q2: 是(消除)->end_ok 顶部中线; 否(仍存在)->处理 PM_BIP8_SD
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q2, j_bip8, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_bip8, q3, src_side="bottom", tgt_side="top")
    # q3: 是(消除)->end_ok 左外通道 x=660/672/684 错位 l_a/l_b/l_c 入左 (通道错开避免共线重叠); 否(仍存在)->换本端盘
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_a")
    p.add_edge(q3, a_local, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_local, q4, src_side="bottom", tgt_side="top")
    # q4: 否(消除)->end_ok 左外通道 x=672 错位 l_b 入左; 是(仍存在)->换对端盘
    p.add_edge(q4, end_ok, label="否", src_side="right", tgt_side="l_b")
    p.add_edge(q4, a_peer, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_peer, q5, src_side="bottom", tgt_side="top")
    # q5: 否(消除)->end_ok 左外通道 x=684 错位 l_c 入左; 是(仍存在)->售后
    p.add_edge(q5, end_ok, label="否", src_side="right", tgt_side="bottom")
    p.add_edge(q5, end_b, label="是", src_side="bottom", tgt_side="top")
    return p


def build_pmbeisd_perf():
    p = Page("pmbeisd_perf")
    p.add_title("PM_BEI_SD - 误码与线路排查", x=250, y=15, w=640)
    p.add_note("子流程: 检查告警光口误码性能值及线路质量 (对应原文步骤3~5) | 源: 02-告警处理/PM_BEI_SD.md p400\n"
               "输入光功率不足/过载复用公共子流程 pub_opwr; 光纤要求不满足清洁连接器或更换光纤; OSNR/色散补偿 各判断+处理+回检, 末尾判消除, 未解决返回主流程",
               x=110, y=52, w=900, h=36)

    QX = 200; AX = 480; EX = 790; Y0 = 75; DY = 78
    start = p.add_node("进入子流程\n(误码与线路排查)", STYLE_START, x=160, y=100, w=240, h=40)

    # 步骤3: 检查告警光口误码性能值
    a_ber = p.add_node("检查告警光口\n误码性能值", STYLE_ACTION, x=175, y=170, w=210, h=65)

    # 步骤3-a: 告警光口光功率 -> 公共光功率检查 -> 处理后判断
    q1 = p.add_node("告警光口输入\n光功率正常?", STYLE_DECISION, x=175, y=270, w=210, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=460, y=275, w=230, h=65, link="pub_opwr")
    q1b = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=175, y=380, w=210, h=75)

    # 步骤3-b: 光纤要求 (判断+处理+回检)
    q_fiber = p.add_node("光纤满足要求?\n(折弯≥38mm/连接良好\n/连接器清洁/光缆完好)", STYLE_DECISION, x=175, y=490, w=210, h=75)
    a_fiber = p.add_node("清洁光纤连接器\n或更换光纤", STYLE_ACTION, x=460, y=495, w=230, h=65)

    # 步骤4: 光信号 OSNR 过低 (判断+处理+回检)
    q_osnr = p.add_node("光信号 OSNR\n低于机盘最小要求?", STYLE_DECISION, x=175, y=600, w=210, h=75)
    a_osnr = p.add_node("光谱仪扫描光谱,调节线路\n各节点放大器输出光功率\n满足最小OSNR要求", STYLE_ACTION, x=460, y=605, w=230, h=65)

    # 步骤5: 色散补偿 (判断+处理+回检)
    q_disp = p.add_node("需要色散补偿?", STYLE_DECISION, x=175, y=703, w=210, h=75)
    a_disp = p.add_node("按工程实际线路计算\n色散补偿需求\n合理进行色散补偿", STYLE_ACTION, x=455, y=708, w=230, h=65)

    # 末尾: 排查后判消除, 未解决返回主流程
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=165, y=810, w=230, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=770, y=708, w=180, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=155, y=930, w=250, h=55, link="pmbeisd_main")

    # ====== 边 ======
    p.add_edge(start, a_ber, src_side="bottom", tgt_side="top")
    p.add_edge(a_ber, q1, src_side="bottom", tgt_side="top")
    # 步骤3-a: 光功率
    p.add_edge(q1, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q1b, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(q1, q1b, label="是,正常", src_side="bottom", tgt_side="top")
    p.add_edge(q1b, q_fiber, label="否", src_side="bottom", tgt_side="top")
    # 步骤3-b: 光纤要求 (判断+处理+回检)
    p.add_edge(q_fiber, a_fiber, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_fiber, q_fiber, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q_fiber, q_osnr, label="是", src_side="bottom", tgt_side="top")
    # 步骤4: OSNR (判断+处理+回检)
    p.add_edge(q_osnr, a_osnr, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_osnr, q_osnr, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q_osnr, q_disp, label="否", src_side="bottom", tgt_side="top")
    # 步骤5: 色散补偿 (判断+处理+回检)
    p.add_edge(q_disp, a_disp, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_disp, q_disp, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q_disp, q_end, label="否", src_side="bottom", tgt_side="top")
    # 已消除 -> end_ok (q1b 顶入 / q_end 右外通道入右)
    p.add_edge(q1b, end_ok, label="是,已消除", src_side="right", tgt_side="top")
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="bottom")
    # 末尾: 仍存在 -> 返回主流程
    p.add_edge(q_end, ret, label="是", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("pmbeisd_main", "PM_BEI_SD-主流程", build_pmbeisd_main),
    ("pmbeisd_perf", "PM_BEI_SD-误码与线路排查", build_pmbeisd_perf),
]
INDEX_ENTRIES = [
    ('PM_BEI_SD 告警\n(2 子页面)', "pmbeisd_main", "left"),
]
