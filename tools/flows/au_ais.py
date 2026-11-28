# -*- coding: utf-8 -*-
"""
flows/au_ais.py — AU_AIS 告警(管理单元告警指示, SDH/VC 维护信号)处理流程。
源: 02-告警处理/AU_AIS.md (章节 6.5, p148)。参照 ms_ais.py 范式(同为 AIS 逆流排查+环回定位)。

AU_AIS 为 AU 指针 H1/H2 全"1"维护信号, AIS 透传, 故障点不在 AIS 上报点,
应从检测点逆业务流向上游排查(VC 交叉体系监测)。处理核心按检测点分流:
客户侧上报 -> 一定是输入信号含 AU_AIS 或仪表下插: 处理客户端设备/取消仪表下插;
线路盘检测 -> 逆流查 RS/MS/AU 层高级别告警(RLOS/RS_LOF/MS_AIS/AU_LOP/RS_EXC/MS_EXC/RS_SD/MS_SD)优先处理;
   仍存在 -> 环回本端机盘光口(注意收光功率): 未消失换光模块/本端线路盘, 消失转上游;
   再环回上游站点线路盘: 消失排除上游站点客户侧设备故障, 未消失该站线路盘故障换光模块/线路盘。
高危提示: 环回操作中断环回接口上其他 VC4 通道业务(原文)。

四页面(key 前缀 auais):
  - auais_main   定位 -> 检测点分流(客户侧/线路盘); 两路均跳子流程; 汇聚判消除, 仍存在联系售后
  - auais_client 客户侧排查(步骤1): 检查输入信号/仪表下插 -> 处理客户端设备或取消下插
  - auais_line   线路盘高层告警排查(步骤2): 8 个 RS/MS/AU 层告警(7 跳已有页+RS_EXC action 承载)逐项判消除;
                 全部未消除 -> 跳环回定位子流程 auais_loop
  - auais_loop   环回定位(步骤3-4): 本端环回(测收光功率) -> 上游环回, 各消失分支处理; 未解决返回主流程
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_auais_main():
    p = Page("auais_main")
    p.add_title("AU_AIS 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("提示告警(VC4 通道业务中断) | 管理单元告警指示(AU 指针 H1/H2 全1, VC 交叉体系监测), AIS 透传, 故障点在上游 | 源: 02-告警处理/AU_AIS.md p148\n"
               "按检测点分流: 客户侧=输入信号含 AIS/仪表下插; 线路盘=逆流查 RS/MS/AU 层高层告警再环回定位; 仍存在联系售后",
               x=140, y=52, w=840, h=36)

    CX = 430

    # ---- 顶部: 收到告警 -> 定位 -> 检测点分流 ----
    start = p.add_node("收到 AU_AIS 告警\n(管理单元告警指示)", STYLE_START, x=CX-130, y=85, w=260, h=50)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息与业务流向", STYLE_ACTION, x=CX-140, y=160, w=280, h=50)
    q_loc = p.add_node("告警检测点?\n(支路盘Client口 / 线路盘VSDH端口)", STYLE_DECISION, x=CX-130, y=235, w=260, h=90)

    # ---- 客户侧分支(左列): 跳客户侧排查子流程 ----
    j_client = p.add_node("子流程: 客户侧排查\n(输入信号/仪表下插, 步骤1)", STYLE_JUMP, x=20, y=400, w=280, h=70, link="auais_client")

    # ---- 线路盘分支(右列): 跳线路盘高层告警排查子流程 ----
    j_line = p.add_node("子流程: 线路盘高层告警排查\n(RS/MS/AU 层优先, 步骤2-4)", STYLE_JUMP, x=560, y=400, w=300, h=70, link="auais_line")

    # ---- 两路汇聚: 结果判断 ----
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=555, w=220, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=620, y=570, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-110, y=700, w=220, h=70)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_loc, src_side="bottom", tgt_side="top")
    p.add_edge(q_loc, j_client, label="客户侧", src_side="left", tgt_side="top", points=[(160, 280)])
    p.add_edge(q_loc, j_line, label="线路盘", src_side="right", tgt_side="top", points=[(710, 282)])
    p.add_edge(j_client, q_done, src_side="bottom", tgt_side="left", points=[(160, 600)])
    p.add_edge(j_line, q_done, src_side="bottom", tgt_side="top", points=[(710, 510), (430, 510)])
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_auais_client():
    p = Page("auais_client")
    p.add_title("AU_AIS - 客户侧排查", x=250, y=15, w=660)
    p.add_note("子流程: 客户侧(支路盘 Client 口)上报 AU_AIS, 一定是输入信号含 AU_AIS 或仪表下插 (对应原文步骤1) | 源: 02-告警处理/AU_AIS.md p148\n"
               "检查客户侧设备输入信号是否含 AU_AIS -> 处理客户端设备; 若为仪表插入 -> 取消仪表下插的 AIS",
               x=110, y=52, w=900, h=36)

    CX = 360

    start = p.add_node("进入子流程\n(客户侧上报 AU_AIS)", STYLE_START, x=CX-110, y=80, w=220, h=45)
    a_chk = p.add_node("检查客户侧设备输入信号\n是否包含 AU_AIS 信号", STYLE_ACTION, x=CX-140, y=145, w=280, h=55)
    q_src = p.add_node("输入信号来源?", STYLE_DECISION, x=CX-110, y=220, w=220, h=75)

    # 两出口: 客户端设备含 AIS(左) / 仪表下插(右)
    a_dev = p.add_node("客户端设备输入信号含 AU_AIS\n对客户端设备进行处理", STYLE_ACTION, x=20, y=335, w=260, h=65)
    a_test = p.add_node("测试仪表插入了 AU_AIS\n取消仪表下插的 AIS", STYLE_ACTION, x=440, y=335, w=260, h=65)

    # 汇聚结果判断
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=475, w=220, h=80)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=580, y=486, w=200, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=CX-110, y=610, w=220, h=55, link="auais_main")

    # ---- 边 ----
    p.add_edge(start, a_chk, src_side="bottom", tgt_side="top")
    p.add_edge(a_chk, q_src, src_side="bottom", tgt_side="top")
    p.add_edge(q_src, a_dev, label="客户端设备", src_side="left", tgt_side="top", points=[(150, 257)])
    p.add_edge(q_src, a_test, label="仪表下插", src_side="right", tgt_side="top", points=[(570, 257)])
    p.add_edge(a_dev, q_done, src_side="bottom", tgt_side="left", points=[(150, 515)])
    p.add_edge(a_test, q_done, src_side="bottom", tgt_side="top", points=[(570, 460), (360, 460)])
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, ret, label="否", src_side="bottom", tgt_side="top")
    return p


def build_auais_line():
    p = Page("auais_line")
    p.add_title("AU_AIS - 线路盘高层告警排查", x=180, y=15, w=760)
    p.add_note("子流程: 线路盘 VSDH 端口上报 AU_AIS, 逆业务流查上游机盘 RS/MS/AU 层高级别告警并优先处理 (对应原文步骤2) | 源: 02-告警处理/AU_AIS.md p148\n"
               "RLOS/RS_LOF/MS_AIS/AU_LOP/MS_EXC/RS_SD/MS_SD(已有流程页, 点击跳转) + RS_EXC(无告警笔记, 暂无独立流程页(待补)), 各判 AU_AIS 消除;\n"
               "全部未消除 -> 跳环回定位子流程(步骤3-4)继续定位本端/上游机盘",
               x=90, y=52, w=900, h=48)

    CX = 360

    start = p.add_node("进入子流程\n(线路盘上报 AU_AIS)", STYLE_START, x=CX-100, y=85, w=240, h=45)

    # ---- 8 个高层告警链: 跳转(或动作) -> 判断消除? ----
    j_rlos = p.add_node("排查 RLOS 告警", STYLE_JUMP, x=CX-140, y=140, w=280, h=48, link="rlos_main")
    q1 = p.add_node("处理后\nAU_AIS 消除?", STYLE_DECISION, x=CX-110, y=205, w=220, h=70)

    j_rslof = p.add_node("排查 RS_LOF 告警", STYLE_JUMP, x=CX-140, y=295, w=280, h=48, link="rs_main")
    q2 = p.add_node("处理后\nAU_AIS 消除?", STYLE_DECISION, x=CX-110, y=360, w=220, h=70)

    j_msais = p.add_node("排查 MS_AIS 告警", STYLE_JUMP, x=CX-140, y=450, w=280, h=48, link="msais_main")
    q3 = p.add_node("处理后\nAU_AIS 消除?", STYLE_DECISION, x=CX-110, y=515, w=220, h=70)

    j_alop = p.add_node("排查 AU_LOP 告警", STYLE_JUMP, x=CX-140, y=605, w=280, h=48, link="alop_main")
    q4 = p.add_node("处理后\nAU_AIS 消除?", STYLE_DECISION, x=CX-110, y=670, w=220, h=70)

    # ---- 续接段(第二列布局): RS_EXC/MS_EXC/RS_SD/MS_SD ----
    j_rsexc = p.add_node("排查 RS_EXC 告警\n(RS_EXC 暂无独立流程页(待补))", STYLE_ACTION, x=CX-140, y=765, w=280, h=55)
    q5 = p.add_node("处理后\nAU_AIS 消除?", STYLE_DECISION, x=CX-110, y=830, w=220, h=70)

    j_msexc = p.add_node("排查 MS_EXC 告警", STYLE_JUMP, x=CX-140, y=925, w=280, h=48, link="msexc_main")
    q6 = p.add_node("处理后\nAU_AIS 消除?", STYLE_DECISION, x=CX-110, y=990, w=220, h=70)

    a_rssd = p.add_node("排查 RS_SD 告警", STYLE_JUMP, x=CX-140, y=1085, w=280, h=48, link="rssd_main")
    q7 = p.add_node("处理后\nAU_AIS 消除?", STYLE_DECISION, x=CX-110, y=1150, w=220, h=70)

    a_mssd = p.add_node("排查 MS_SD 告警", STYLE_JUMP, x=CX-140, y=1245, w=280, h=48, link="mssd_main")
    q8 = p.add_node("处理后\nAU_AIS 消除?", STYLE_DECISION, x=CX-110, y=1310, w=220, h=70)

    # ---- 终止/续接节点 ----
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=735, y=660, w=190, h=60)
    # 全部未消除 -> 跳环回定位子流程(步骤3-4)
    j_loop = p.add_node("子流程: 环回定位\n(本端/上游机盘, 步骤3-4)", STYLE_JUMP, x=CX-140, y=1405, w=280, h=55, link="auais_loop")

    # ---- 边 ----
    p.add_edge(start, j_rlos, src_side="bottom", tgt_side="top")
    p.add_edge(j_rlos, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j_rslof, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_rslof, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, j_msais, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_msais, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, j_alop, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_alop, q4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, j_rsexc, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_rsexc, q5, src_side="bottom", tgt_side="top")
    p.add_edge(q5, j_msexc, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_msexc, q6, src_side="bottom", tgt_side="top")
    p.add_edge(q6, a_rssd, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_rssd, q7, src_side="bottom", tgt_side="top")
    p.add_edge(q7, a_mssd, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_mssd, q8, src_side="bottom", tgt_side="top")
    p.add_edge(q8, j_loop, label="否", src_side="bottom", tgt_side="top")

    # 是(消除)->告警消除: q1-q4 经 end_ok 左侧外通道(x<710)折入 l_a~l_d; q5-q8 位于 end_ok 下方,
    # 经底边错位锚点(entryX 0.3/0.5/0.7/0.9)垂直上行入底边, 各通道 x 错开避免共线重叠
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q2, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0;entryY=0;")
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_c")
    p.add_edge(q4, end_ok, label="是", src_side="right", tgt_side="l_d")
    p.add_edge(q5, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0.3;entryY=1;")
    p.add_edge(q6, end_ok, label="是", src_side="right", tgt_side="bottom")
    p.add_edge(q7, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0.7;entryY=1;")
    p.add_edge(q8, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0.9;entryY=1;")
    return p


def build_auais_loop():
    p = Page("auais_loop")
    p.add_title("AU_AIS - 环回定位", x=250, y=15, w=660)
    p.add_note("子流程: 高层告警排查后 AU_AIS 仍存在, 用环回法定位本端/上游机盘故障 (对应原文步骤3-4) | 源: 02-告警处理/AU_AIS.md p148\n"
               "步骤3 环回本端机盘光口(注意收光功率, 复用公共-光功率检查): 未消失换光模块/本端线路盘, 消失转上游;\n"
               "步骤4 环回上游站点线路盘: 消失排除上游站点(含客户侧设备)故障, 未消失该站线路盘故障换光模块/线路盘;\n"
               "高危: 环回操作中断环回接口上其他 VC4 通道业务(原文提示); 未解决返回主流程",
               x=70, y=52, w=940, h=60)

    CX = 460

    start = p.add_node("进入子流程\n(环回定位, 步骤3-4)", STYLE_START, x=CX-110, y=145, w=220, h=45)

    # ---- 步骤3: 环回本端机盘光口 ----
    a_loop_local = p.add_node("用尾纤环回本端机盘光口信号\n(注意光口接收功率)【下站·高危】", STYLE_ACTION, x=CX-140, y=210, w=280, h=55)
    j_opwr_local = p.add_node("测光口接收光功率\n(公共子流程: 光功率检查)", STYLE_JUMP, x=CX-140, y=290, w=280, h=50, link="pub_opwr")
    q_local = p.add_node("环回后\nAU_AIS 消失?", STYLE_DECISION, x=CX-110, y=365, w=220, h=75)
    # 否(未消失)->本端线路盘故障(左 detour)
    a_replace_local = p.add_node("告警未消失: 本端线路盘故障\n更换光模块(支持可插拔)或\n更换本端线路盘【下站·高危】", STYLE_ACTION, x=20, y=360, w=250, h=80)

    # ---- 步骤4: 环回上游站点线路盘(是/消失 -> 继续) ----
    a_loop_upstream = p.add_node("告警消失: 对上游站点线路盘环回\n(注意光口接收功率)【下站·高危】", STYLE_ACTION, x=CX-140, y=480, w=280, h=60)
    j_opwr_upstream = p.add_node("测光口接收光功率\n(公共子流程: 光功率检查)", STYLE_JUMP, x=CX-140, y=565, w=280, h=50, link="pub_opwr")
    q_upstream = p.add_node("环回后\nAU_AIS 消失?", STYLE_DECISION, x=CX-110, y=640, w=220, h=75)
    # 是(消失)->排除上游站点故障(左 detour)
    a_clear_upstream = p.add_node("告警消失: 排除上游站点故障\n(含其客户侧设备故障)", STYLE_ACTION, x=20, y=645, w=250, h=65)
    # 否(未消失)->该站线路盘故障换件
    a_replace_upstream = p.add_node("告警未消失: 该站点线路盘故障\n更换光模块(支持可插拔)或\n更换线路盘【下站·高危】", STYLE_ACTION, x=CX+170, y=645, w=250, h=80)

    # ---- 汇聚结果判断 ----
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=790, w=220, h=80)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=640, y=800, w=200, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=CX-110, y=910, w=220, h=55, link="auais_main")

    # ---- 边 ----
    p.add_edge(start, a_loop_local, src_side="bottom", tgt_side="top")
    p.add_edge(a_loop_local, j_opwr_local, src_side="bottom", tgt_side="top")
    p.add_edge(j_opwr_local, q_local, src_side="bottom", tgt_side="top")
    p.add_edge(q_local, a_replace_local, label="否", src_side="left", tgt_side="right")
    p.add_edge(q_local, a_loop_upstream, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_loop_upstream, j_opwr_upstream, src_side="bottom", tgt_side="top")
    p.add_edge(j_opwr_upstream, q_upstream, src_side="bottom", tgt_side="top")
    p.add_edge(q_upstream, a_clear_upstream, label="是", src_side="left", tgt_side="right")
    p.add_edge(q_upstream, a_replace_upstream, label="否", src_side="right", tgt_side="top")
    p.add_edge(a_replace_upstream, q_done, src_side="bottom", tgt_side="top")

    # 左侧两 detour -> q_done: 左通道 x 错开, 入 q_done 左侧锚点
    p.add_edge(a_replace_local, q_done, anchors="exitX=0;exitY=0.5;entryX=0;entryY=1;", points=[(10, 400), (10, 870)])
    p.add_edge(a_clear_upstream, q_done, src_side="bottom", tgt_side="left")

    # 结果: 是(消除)->end_ok; 否(仍存在)->ret 返回主流程(兜底)
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, ret, label="否", src_side="bottom", tgt_side="top")
    # 多站迭代 (SOP 4-C: 换件后仍存在 -> 继续向上一站环回; 2026-08-30 补迭代边,
    # 走页底 y=985 / 右缘 x=870 外环通道, 避开 ret/end_ok/a_replace_upstream)
    p.add_edge(q_done, a_loop_upstream, label="向上一站环回",
               anchors="exitX=1;exitY=0.95;entryX=1;entryY=0.5;",
               points=[(915, 866), (915, 510)])
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("auais_main", "AU_AIS-主流程", build_auais_main),
    ("auais_client", "AU_AIS-客户侧排查", build_auais_client),
    ("auais_line", "AU_AIS-线路盘排查", build_auais_line),
    ("auais_loop", "AU_AIS-环回定位", build_auais_loop),
]
INDEX_ENTRIES = [
    ('AU_AIS 告警\n(4 子页面)', "auais_main", "left"),
]
