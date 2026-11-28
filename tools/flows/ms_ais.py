# -*- coding: utf-8 -*-
"""
flows/ms_ais.py — MS_AIS 告警(复用段告警指示, SDH/VC 维护信号)处理流程。
源: 02-告警处理/MS_AIS.md (章节 6.153, p302)。

MS_AIS 为复用段维护信号(K2 b6~b8=111), AIS 在所在层透传, 故障点不在 AIS 上报点,
应从检测点逆业务流向上游排查(上游失效/仪表下插)。处理核心按上报位置分流:
客户侧上报 -> 输入信号含 MS_AIS 或仪表下插, 尾纤环回 Client 口(注意接收功率)定位:
   消失 -> 客户侧输入含 MS_AIS, 排除客户侧设备故障;
   未消失 -> 本端支路盘故障, 更换光模块/支路盘。
线路盘上报 -> 优先查 RS 层高级别告警(RLOS/RS_LOF/RS_EXC/RS_SD)并参照处理;
   仍存在 -> 环回本端机盘光口定位(未消失换本端线路盘/消失转上游);
   再环回上游站点线路盘定位(消失换对端线路盘/未消失判为线路故障, 参考线路故障排查)。

四页面(key 前缀 msais):
  - msais_main   定位 -> 上报位置分流(客户侧/线路盘); 两路均跳子流程; 汇聚判消除, 仍存在联系售后
  - msais_client 客户侧排查(步骤1): 环回 Client 口 + 公共光功率检查 -> 消失判断 -> 换支路盘/排除客户设备
  - msais_line   线路盘 RS 层告警排查(步骤2): RLOS/RS_LOF(跳转) + RS_SD 跳独立流程图; RS_EXC 无告警笔记暂无独立流程页(待补)
                 逐项判消除, 全部未消除 -> 跳环回定位子流程 msais_loop
  - msais_loop   环回定位(步骤3-4): 本端环回 -> 上游环回, 各经公共光功率检查与消失判断;
                 末尾判消除, 未解决返回主流程
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_msais_main():
    p = Page("msais_main")
    p.add_title("MS_AIS 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("次要告警 | 复用段告警指示(K2 b6~b8=111), SDH/VC 维护信号, AIS 透传, 故障点在上游 | 源: 02-告警处理/MS_AIS.md p302\n"
               "按上报位置分流: 客户侧环回 Client 口定位; 线路盘优先查 RS 层高级别告警再环回定位; 仍存在联系售后",
               x=140, y=52, w=840, h=36)

    CX = 430

    # ---- 顶部: 收到告警 -> 定位 -> 位置分流 ----
    start = p.add_node("收到 MS_AIS 告警\n(复用段告警指示)", STYLE_START, x=CX-130, y=85, w=260, h=50)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=160, w=280, h=50)
    q_loc = p.add_node("告警上报位置?\n(客户侧 / 线路盘)", STYLE_DECISION, x=CX-130, y=235, w=260, h=90)

    # ---- 客户侧分支(左列): 跳客户侧排查子流程 ----
    j_client = p.add_node("子流程: 客户侧排查\n(环回 Client 口, 步骤1)", STYLE_JUMP, x=20, y=400, w=280, h=70, link="msais_client")

    # ---- 线路盘分支(右列): 跳线路盘告警排查子流程 ----
    j_line = p.add_node("子流程: 线路盘告警排查\n(RS 层优先, 步骤2-4)", STYLE_JUMP, x=560, y=400, w=300, h=70, link="msais_line")

    # ---- 两路汇聚: 结果判断 ----
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=555, w=220, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=620, y=570, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-110, y=700, w=220, h=70)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_loc, src_side="bottom", tgt_side="top")
    # 位置分流: 客户侧(左出) / 线路盘(右出), 横到各自跳转顶
    p.add_edge(q_loc, j_client, label="客户侧", src_side="left", tgt_side="top", points=[(160, 280)])
    p.add_edge(q_loc, j_line, label="线路盘", src_side="right", tgt_side="top", points=[(710, 282)])
    # 两路跳转 -> 汇聚结果判断(j_client 左侧入 / j_line 顶部入, 不同边避免方向冲突)
    p.add_edge(j_client, q_done, src_side="bottom", tgt_side="left", points=[(160, 600)])
    p.add_edge(j_line, q_done, src_side="bottom", tgt_side="top", points=[(710, 510), (430, 510)])
    # 结果: 是(消除)->end_ok (右出直入); 否(仍存在)->end_b 售后 (下出直入)
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_msais_client():
    p = Page("msais_client")
    p.add_title("MS_AIS - 客户侧排查", x=250, y=15, w=660)
    p.add_note("子流程: 客户侧上报 MS_AIS, 输入信号含 MS_AIS 或仪表下插 (对应原文步骤1) | 源: 02-告警处理/MS_AIS.md p302\n"
               "尾纤环回 Client 口(注意接收功率, 复用公共-光功率检查) -> 消失判断: 消失排除客户侧设备; 未消失换支路盘",
               x=110, y=52, w=900, h=36)

    CX = 360

    start = p.add_node("进入子流程\n(客户侧上报 MS_AIS)", STYLE_START, x=CX-110, y=80, w=220, h=45)
    a_loop = p.add_node("用尾纤环回 Client 口业务信号\n(注意 Client 口接收功率)", STYLE_ACTION, x=CX-140, y=145, w=280, h=60)
    j_opwr = p.add_node("测 Client 口接收光功率\n(公共子流程: 光功率检查)", STYLE_JUMP, x=CX-140, y=230, w=280, h=55, link="pub_opwr")
    q_gone = p.add_node("环回后\nMS_AIS 消失?", STYLE_DECISION, x=CX-110, y=305, w=220, h=75)

    # 消失判断两出口: 否(未消失)->本端支路盘故障(左); 是(消失)->客户侧输入含 MS_AIS(右)
    a_trib = p.add_node("告警未消失: 本端支路盘故障\n更换支路盘光模块或支路盘", STYLE_ACTION, x=20, y=420, w=250, h=70)
    a_client = p.add_node("告警消失: 客户侧输入含 MS_AIS\n排除客户侧设备故障", STYLE_ACTION, x=460, y=420, w=270, h=70)

    # 汇聚结果判断
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=560, w=220, h=80)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=580, y=571, w=200, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=CX-110, y=695, w=220, h=55, link="msais_main")

    # ---- 边 ----
    p.add_edge(start, a_loop, src_side="bottom", tgt_side="top")
    p.add_edge(a_loop, j_opwr, src_side="bottom", tgt_side="top")
    p.add_edge(j_opwr, q_gone, src_side="bottom", tgt_side="top")
    # 消失判断: 否(左)->a_trib; 是(右)->a_client
    p.add_edge(q_gone, a_trib, label="否", src_side="left", tgt_side="top", points=[(145, 342)])
    p.add_edge(q_gone, a_client, label="是", src_side="right", tgt_side="top", points=[(595, 342)])
    # 两出口 -> 汇聚结果判断(a_trib 左侧入 / a_client 顶部入, 不同边避免方向冲突)
    p.add_edge(a_trib, q_done, src_side="bottom", tgt_side="left", points=[(145, 600)])
    p.add_edge(a_client, q_done, src_side="bottom", tgt_side="top", points=[(595, 545), (360, 545)])
    # 结果: 是(消除)->end_ok; 否(仍存在)->ret 返回主流程
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, ret, label="否", src_side="bottom", tgt_side="top")
    return p


def build_msais_line():
    p = Page("msais_line")
    p.return_node = (910, 784)
    p.add_title("MS_AIS - 线路盘 RS 层告警排查", x=180, y=15, w=760)
    p.add_note("子流程: 线路盘上报 MS_AIS, 优先查 RS 层高级别告警并参照处理 (对应原文步骤2) | 源: 02-告警处理/MS_AIS.md p302\n"
               "RLOS / RS_LOF(已有独立流程图, 点击跳转) -> RS_SD(跳独立流程图) / RS_EXC(无告警笔记, 暂无独立流程页(待补)), 各判 MS_AIS 消除;\n"
               "全部未消除 -> 跳环回定位子流程(步骤3-4)继续定位本端/上游机盘",
               x=90, y=52, w=900, h=48)

    CX = 360

    start = p.add_node("进入子流程\n(线路盘上报 MS_AIS)", STYLE_START, x=CX-100, y=85, w=240, h=45)

    # ---- RS 层告警跳转/动作链: 跳转(或动作) -> 判断消除? ----
    j_rlos = p.add_node("优先排查 RLOS 告警", STYLE_JUMP, x=CX-140, y=140, w=280, h=48, link="rlos_main")
    q1 = p.add_node("处理后\nMS_AIS 消除?", STYLE_DECISION, x=CX-110, y=205, w=220, h=70)

    j_rslof = p.add_node("排查 RS_LOF 告警", STYLE_JUMP, x=CX-140, y=295, w=280, h=48, link="rs_main")
    q2 = p.add_node("处理后\nMS_AIS 消除?", STYLE_DECISION, x=CX-110, y=360, w=220, h=70)

    # RS_SD 跳独立流程图; RS_EXC 无告警笔记暂无独立流程页(待补), action 承载(见告警原文)
    a_rsexc = p.add_node("排查 RS_EXC 告警\n(无告警笔记, 暂无独立流程页(待补))", STYLE_ACTION, x=CX-140, y=450, w=280, h=55)
    q3 = p.add_node("处理后\nMS_AIS 消除?", STYLE_DECISION, x=CX-110, y=515, w=220, h=70)

    a_rssd = p.add_node("排查 RS_SD 告警", STYLE_JUMP, x=CX-140, y=605, w=280, h=55, link="rssd_main")
    q4 = p.add_node("处理后\nMS_AIS 消除?", STYLE_DECISION, x=CX-110, y=670, w=220, h=70)

    # ---- 终止/续接节点 ----
    # end_ok 置于所有 q 节点之下(参照 ODU_AIS 上游排查页), 使各"是"分支的入口横线
    # (l_a~l_d) 远离 q4 出口横线, 避免共线重叠
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=710, y=430, w=190, h=60)
    # 全部未消除 -> 跳环回定位子流程(步骤3-4)
    j_loop = p.add_node("子流程: 环回定位\n(本端/上游机盘, 步骤3-4)", STYLE_JUMP, x=CX-140, y=765, w=280, h=55, link="msais_loop")

    # ---- 边 ----
    p.add_edge(start, j_rlos, src_side="bottom", tgt_side="top")
    # 否(仍存在)链: 每个判断 -> 下一项
    p.add_edge(j_rlos, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j_rslof, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_rslof, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, a_rsexc, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_rsexc, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, a_rssd, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_rssd, q4, src_side="bottom", tgt_side="top")
    # 末项仍存在 -> 续接环回定位子流程
    p.add_edge(q4, j_loop, label="否", src_side="bottom", tgt_side="top")

    # 是(消除)->告警消除: 4 条经右侧独立 x 通道汇聚入 end_ok 左侧(l_a/l_b/l_c/l_d), 避免共线与穿入
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="l_a")
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="l_b")
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_c")
    p.add_edge(q4, end_ok, label="是", src_side="right", tgt_side="l_d")
    return p


def build_msais_loop():
    p = Page("msais_loop")
    p.add_title("MS_AIS - 环回定位", x=250, y=15, w=660)
    p.add_note("子流程: RS 层告警排查后 MS_AIS 仍存在, 用环回法定位本端/上游机盘故障 (对应原文步骤3-4) | 源: 02-告警处理/MS_AIS.md p302\n"
               "步骤3 环回本端机盘光口(注意接收功率, 复用公共-光功率检查): 未消失换本端线路盘/消失转上游;\n"
               "步骤4 环回上游站点线路盘: 消失换对端线路盘/未消失判为线路故障(参考线路故障排查); 末尾判消除, 未解决返回主流程",
               x=70, y=52, w=940, h=48)

    CX = 460

    start = p.add_node("进入子流程\n(环回定位, 步骤3-4)", STYLE_START, x=CX-110, y=130, w=220, h=45)

    # ---- 步骤3: 环回本端机盘光口 ----
    a_loop_local = p.add_node("用尾纤环回本端机盘光口信号\n(注意光口接收功率)", STYLE_ACTION, x=CX-140, y=195, w=280, h=55)
    j_opwr_local = p.add_node("测光口接收光功率\n(公共子流程: 光功率检查)", STYLE_JUMP, x=CX-140, y=275, w=280, h=50, link="pub_opwr")
    q_local = p.add_node("环回后\nMS_AIS 消失?", STYLE_DECISION, x=CX-110, y=350, w=220, h=75)
    # 否(未消失)->本端线路盘故障(左 detour)
    a_replace_local = p.add_node("告警未消失: 本端线路盘故障\n更换光模块或本端线路盘", STYLE_ACTION, x=20, y=355, w=240, h=65)

    # ---- 步骤4: 环回上游站点线路盘(是/消失 -> 继续) ----
    a_loop_upstream = p.add_node("告警消失: 对上游站点线路盘环回\n(注意光口接收功率)", STYLE_ACTION, x=CX-140, y=465, w=280, h=60)
    j_opwr_upstream = p.add_node("测光口接收光功率\n(公共子流程: 光功率检查)", STYLE_JUMP, x=CX-140, y=550, w=280, h=50, link="pub_opwr")
    q_upstream = p.add_node("环回后\nMS_AIS 消失?", STYLE_DECISION, x=CX-110, y=625, w=220, h=75)
    # 是(消失)->上游线路盘故障(左 detour)
    a_replace_upstream = p.add_node("告警消失: 上游站点线路盘故障\n更换光模块或对端线路盘", STYLE_ACTION, x=20, y=630, w=240, h=65)
    # 否(未消失)->线路故障, 参考线路故障排查(公共子流程)
    j_linefault = p.add_node("告警未消失: 线路故障\n参考线路故障排查(公共子流程)", STYLE_JUMP, x=CX-140, y=740, w=280, h=55, link="pub_linefault")

    # ---- 汇聚结果判断 ----
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=845, w=220, h=80)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=640, y=855, w=200, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=CX-110, y=965, w=220, h=55, link="msais_main")

    # ---- 边 ----
    # 步骤3 主链
    p.add_edge(start, a_loop_local, src_side="bottom", tgt_side="top")
    p.add_edge(a_loop_local, j_opwr_local, src_side="bottom", tgt_side="top")
    p.add_edge(j_opwr_local, q_local, src_side="bottom", tgt_side="top")
    # q_local: 否(左)->a_replace_local; 是(下)->a_loop_upstream(步骤4)
    p.add_edge(q_local, a_replace_local, label="否", src_side="left", tgt_side="right")
    p.add_edge(q_local, a_loop_upstream, label="是", src_side="bottom", tgt_side="top")
    # 步骤4 主链
    p.add_edge(a_loop_upstream, j_opwr_upstream, src_side="bottom", tgt_side="top")
    p.add_edge(j_opwr_upstream, q_upstream, src_side="bottom", tgt_side="top")
    # q_upstream: 是(左)->a_replace_upstream; 否(下)->j_linefault
    p.add_edge(q_upstream, a_replace_upstream, label="是", src_side="left", tgt_side="right")
    p.add_edge(q_upstream, j_linefault, label="否", src_side="bottom", tgt_side="top")
    # j_linefault -> q_done(主链直下)
    p.add_edge(j_linefault, q_done, src_side="bottom", tgt_side="top")

    # 两个换盘动作 -> q_done: 经左侧独立 x 通道(避开彼此与主链), 入 q_done 左侧错位锚点 l_a/l_c
    # a_replace_local: 右出 -> x=285 通道下 -> 入 q_done l_a(entryY=0.2 -> y=806)
    p.add_edge(a_replace_local, q_done, anchors="exitX=0;exitY=0.5;entryX=0;entryY=1;", points=[(10, 388), (10, 905)])
    # a_replace_upstream: 右出 -> x=305 通道下 -> 入 q_done l_c(entryY=0.6 -> y=838)
    p.add_edge(a_replace_upstream, q_done, src_side="bottom", tgt_side="left")

    # 结果: 是(消除)->end_ok; 否(仍存在)->ret 返回主流程
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("msais_main", "MS_AIS-主流程", build_msais_main),
    ("msais_client", "MS_AIS-客户侧排查", build_msais_client),
    ("msais_line", "MS_AIS-线路盘RS层排查", build_msais_line),
    ("msais_loop", "MS_AIS-环回定位", build_msais_loop),
]
INDEX_ENTRIES = [
    ('MS_AIS 告警\n(4 子页面)', "msais_main", "left"),
]
