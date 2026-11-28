# -*- coding: utf-8 -*-
"""
flows/otu_lof.py — OTU_LOF 告警(OTUk帧丢失)处理流程。源: 02-告警处理/OTN_LOF_OTU_LOF.md
(章节 6.193, p370)。

OTU_LOF: OTUk 层帧丢失(FAS 定帧失败 3ms), 业务中断。按"单波/多波"分流后,
单波再按**上报位置**分流(2026-08-13 依知识库信号流补全)——对端机盘伴生告警
随上报位置不同:
  - 线路盘上报: 反向回插 BDI → 对端线路盘报 SM_BDI/PM_BDI
  - 支路侧上报: 正向下插 AIS → 对端线路盘/支路盘报 ODU_AIS
环回对端后观察的告警即上述伴生告警; 未消失 → 对端机盘故障, 更换光模块/机盘。

页面结构(4 页):
  - 主流程: 定位(记录上报位置) -> 单波/多波分流 -> 单波再按支路侧/线路盘分流
    -> 子流程处理 -> 判消除 -> 结束/售后
  - 单波排查-线路盘上报(原文步骤1-a/b/c/d 线路盘分支): 业务类型/FEC -> 线路盘
    波分侧光功率(pub_opwr) -> 环回对端线路盘观察 SM_BDI/PM_BDI -> 环回本端
    线路盘观察 OTU_LOF
  - 单波排查-支路侧上报(原文步骤1-a/b/c/d 支路侧分支): 业务类型/FEC -> 支路盘
    输入光功率(pub_opwr) -> 环回对端机盘观察 ODU_AIS -> 环回本端支路盘观察 OTU_LOF
  - 多波-线路故障排查(不变): 现象分流 光纤/光功率/单盘/法兰
key 前缀 otu(主流程 otu_main), 单波子页 otu_single_line / otu_single_cli。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                 STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_otu_main():
    p = Page("otu_main")
    p.add_title("OTU_LOF 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("帧丢失告警(OTUk层) | 业务中断 | 源: 02-告警处理/OTN_LOF_OTU_LOF.md p370 (对应原文步骤1-2)\n"
               "按单波/多波分流; 单波再按上报位置分流: 线路盘上报对端回插 SM_BDI/PM_BDI, 支路侧上报对端 AIS 传播 ODU_AIS",
               x=110, y=52, w=940, h=48)

    start = p.add_node("收到 OTU_LOF 告警\n(OTUk 帧丢失, 业务中断)", STYLE_START, x=400, y=100, w=300, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/线路号\n记录上报位置(支路侧/线路盘)\n记录对端伴生告警快照", STYLE_ACTION, x=400, y=185, w=300, h=90)
    q_wave = p.add_node("单波上告\n还是多波上告?", STYLE_DECISION, x=440, y=290, w=220, h=90)

    j_multi = p.add_node("子流程: 多波-线路故障排查\n(现象分流: 光纤/光功率/单盘/法兰)", STYLE_JUMP, x=80, y=307.5, w=300, h=55, link="otu_multi")
    q_pos = p.add_node("告警在支路侧\n还是线路盘上报?", STYLE_DECISION, x=440, y=410, w=220, h=90)
    j_line = p.add_node("子流程: 单波排查-线路盘上报\n(环回对端看 SM_BDI/PM_BDI)", STYLE_JUMP, x=710, y=429, w=300, h=55, link="otu_single_line")
    j_cli = p.add_node("子流程: 单波排查-支路侧上报\n(环回对端看 ODU_AIS)", STYLE_JUMP, x=80, y=427.5, w=300, h=55, link="otu_single_cli")

    q_done = p.add_node("排查后\n告警消除?", STYLE_DECISION, x=450, y=570, w=200, h=90)
    end_ok = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=760, y=685, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=455, y=695, w=190, h=60)

    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_wave, src_side="bottom", tgt_side="top")
    # q_wave: 单波(下出)->q_pos; 多波(左出)->j_multi
    p.add_edge(q_wave, j_multi, label="多波", src_side="left", tgt_side="right")
    p.add_edge(q_wave, q_pos, label="单波", src_side="bottom", tgt_side="top")
    # q_pos: 线路盘(右出)->j_line; 支路侧(左出)->j_cli
    p.add_edge(q_pos, j_line, label="线路盘", src_side="right", tgt_side="left")
    p.add_edge(q_pos, j_cli, label="支路侧", src_side="left", tgt_side="right")
    # 三子流程 -> q_done: 用户重路由 (j_multi left / j_line 角点 / j_cli bottom-top)
    # j_multi 经左通道 x=0 下行绕开 q_wave/j_cli 后入 q_done 左沿 (用户 left/left 语义)
    p.add_edge(j_multi, q_done, src_side="left", tgt_side="left", points=[(40, 335), (40, 640)])
    p.add_edge(j_line, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")
    p.add_edge(j_cli, q_done, src_side="bottom", tgt_side="top")
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def _build_single(p, q_pwr_txt, loop_peer_txt, q_peer_txt,
                  a_peer_txt, loop_local_txt, a_local_txt,
                  off_x=0, off_y=0, edge_ch_x=545, back_main_txt=None):
    """单波排查共用布局: 业务类型/FEC -> 输入光功率(pub_opwr) -> 环回对端观察
    伴生告警 -> 环回本端观察 OTU_LOF -> 末尾判消除。位置差异(光口/告警名)以参数注入。
    整页平移量 off_x/off_y 与 q_end->end_ok 边通道 x=edge_ch_x 由调用方按用户布局传入。
    环回语义(2026-08-21 对齐 SOP 4-C/4-D): 每次硬环回观察完毕都有解除节点;
    4-D「环回后消失」= 本端收发正常 -> 解除环回 + 真实业务告警回检 -> 业务恢复 / 主流程兜底(2026-09-14 SOP 4-D 修复, 不再跳升级兜底);
      真仍存在的兜底去向按上报位置分野: 线路盘页=第5节线路排查(运维补充), 支路侧页=第7节(客户侧故障域, 2026-09-14 复核修正);
    换对端盘回环回检伴生告警(SOP 4-C); 换本端盘后走末尾 q_end 回检(SOP 4-D: 仍存在->第7节)。
    title/note 由调用方 add (页面名/信号流依据各不同)。"""
    QX = 200 + off_x; AX = 560 + off_x; Y0 = 85 + off_y; DY = 105
    start = p.add_node("进入子流程\n(单波上告)", STYLE_START, x=QX-20, y=Y0, w=240, h=40)

    # a: 业务类型/FEC
    q_a = p.add_node("业务类型或FEC类型\n两块机盘一致?", STYLE_DECISION, x=QX, y=Y0+55, w=200, h=75)
    a_a = p.add_node("排查不一致原因\n使业务类型/FEC类型\n保持一致", STYLE_ACTION, x=AX, y=Y0+58, w=210, h=65)

    # b: 输入光功率 -> 公共光功率检查 -> 处理后判断
    q_b = p.add_node(q_pwr_txt, STYLE_DECISION, x=QX, y=Y0+55+DY, w=200, h=75)
    j_opwr = p.add_node("公共子流程: 光功率检查\n(IOP_LOW/IOP_HIGH)", STYLE_JUMP, x=AX, y=Y0+58+DY, w=230, h=65)
    q_b2 = p.add_node("光功率处理后\n告警消除?", STYLE_DECISION, x=QX, y=Y0+55+2*DY, w=200, h=75)

    # c: 环回对端机盘波分侧光口 -> 观察对端伴生告警 -> 测毕解除对端环回再进 4-D
    a_cloop = p.add_node(loop_peer_txt, STYLE_ACTION, x=QX, y=Y0+55+3*DY, w=200, h=70)
    q_c = p.add_node(q_peer_txt, STYLE_DECISION, x=QX, y=Y0+55+3*DY+95, w=200, h=85)
    a_c = p.add_node(a_peer_txt, STYLE_ACTION, x=AX, y=Y0+55+3*DY+100, w=210, h=75)
    a_crel = p.add_node("解除对端硬环回\n(恢复对端业务链路)", STYLE_ACTION, x=QX, y=Y0+570, w=200, h=60)

    # d: 环回本端告警光口 -> 观察 OTU_LOF
    # 消失 = 本端收发正常, 故障在对端/线路侧 -> 解除环回 + 真实业务告警回检 -> 业务恢复 / 主流程兜底(SOP 4-D 分支1);
    # 不消失 = 本端故障 -> 换本端盘(换盘后解除环回) -> 末尾 q_end 回检(SOP 4-D 分支2)
    a_dloop = p.add_node(loop_local_txt, STYLE_ACTION, x=QX, y=Y0+645, w=200, h=70)
    q_d = p.add_node("环回后本端\nOTU_LOF 消失?", STYLE_DECISION, x=QX, y=Y0+740, w=200, h=85)
    a_d = p.add_node(a_local_txt + "\n(换盘后解除环回)", STYLE_ACTION, x=AX, y=Y0+745, w=210, h=85)
    a_drel = p.add_node("解除本端硬环回\n(恢复业务链路)", STYLE_ACTION, x=QX, y=Y0+850, w=200, h=60)
    # 真实业务告警回检 (环回仅为诊断动作, 真实业务告警是否消除才是处理依据)
    q_real = p.add_node("解除环回后\n真实业务告警消失?", STYLE_DECISION, x=QX, y=Y0+940, w=200, h=85)
    end_real_ok = p.add_node("环回仅为诊断动作\n真实业务告警已消除\n业务恢复 处理结束", STYLE_END_OK,
                             x=AX, y=Y0+945, w=210, h=80)
    # 真实仍存在 -> 线路盘页: 故障在对端/线路, 主流程托管第 5 节线路排查 (运维补充);
    # 支路侧页: 故障在客户侧(客户端设备/客户侧光纤), 第 5 节线路排查不适用, 回主流程走第 7 节兜底
    j_back_main = p.add_node(back_main_txt or "真实仍存在\n返回主流程排查\n(对端/线路 第 5 节)", STYLE_JUMP,
                             x=QX-300, y=Y0+948, w=260, h=70, link="otu_main")

    # 末尾: 已解决->结束; 未解决->返回主流程(主流程判消除, 否->联系售后=第7节兜底)
    # q_end / ret 下移避开新增的 q_real / end_real_ok 节点 (2026-09-14 SOP 4-D 修复)
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=QX-10, y=Y0+1110, w=220, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=AX, y=Y0+385, w=210, h=65)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=QX-20, y=Y0+1220, w=240, h=55, link="otu_main")

    warn = p.add_node("注意\n环回操作会中断环回点业务\n观察完毕须及时解除环回", STYLE_WARN, x=QX-270, y=Y0+55, w=260, h=90)

    # ====== 边 ======
    p.add_edge(start, q_a, src_side="bottom", tgt_side="top")
    # a: 业务类型/FEC
    p.add_edge(q_a, a_a, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_a, q_a, src_side="top", tgt_side="right", points=[(AX+105, Y0+55-3), (QX+200, Y0+55-3)])
    p.add_edge(q_a, q_b, label="是", src_side="bottom", tgt_side="top")
    # b: 光功率
    p.add_edge(q_b, j_opwr, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(j_opwr, q_b2, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;", points=[(AX+115, Y0+55+2*DY-3)])
    p.add_edge(q_b, q_b2, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_b2, a_cloop, label="否", src_side="bottom", tgt_side="top")
    # c: 环回对端 (未消失->换对端盘->回环回检; 消失->解除对端环回->本端环回)
    p.add_edge(a_cloop, q_c, src_side="bottom", tgt_side="top")
    p.add_edge(q_c, a_c, label="否,未消失", src_side="right", tgt_side="left")
    p.add_edge(a_c, q_c, src_side="top", tgt_side="right", points=[(AX+105, Y0+55+3*DY+95-3), (QX+200, Y0+55+3*DY+95-3)])
    p.add_edge(q_c, a_crel, label="是,消失", src_side="bottom", tgt_side="top")
    p.add_edge(a_crel, a_dloop, src_side="bottom", tgt_side="top")
    # d: 环回本端 (不消失->换本端盘->末尾回检; 消失->解除环回->真实业务告警回检->业务恢复/主流程兜底)
    p.add_edge(a_dloop, q_d, src_side="bottom", tgt_side="top")
    p.add_edge(q_d, a_d, label="否,不消失", src_side="right", tgt_side="left")
    p.add_edge(a_d, q_end, anchors="exitX=0.5;exitY=1;entryX=0.8;entryY=0;",
           points=[(AX+220, Y0+915), (AX+220, Y0+1110), (QX+166, Y0+1110)])
    p.add_edge(q_d, a_drel, label="是,消失", src_side="bottom", tgt_side="top")
    # 解除环回 -> 真实业务告警回检 (SOP 4-D 分支1 修复 2026-09-14)
    p.add_edge(a_drel, q_real, src_side="bottom", tgt_side="top")
    p.add_edge(q_real, end_real_ok, label="是,真消失", src_side="right", tgt_side="left")
    p.add_edge(q_real, j_back_main, label="否,真仍存在", src_side="left", tgt_side="right")
    # 末尾: 仍存在->返回主流程; 已消除->结束 (用户布局通道 edge_ch_x)
    p.add_edge(q_end, ret, label="是,仍存在", src_side="bottom", tgt_side="top")
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="bottom", points=[(edge_ch_x, Y0+1148), (edge_ch_x, Y0+455)])
    # 光功率处理后消除 -> 结束 (用户版直连, 无通道)
    p.add_edge(q_b2, end_ok, label="是,已消除", src_side="right", tgt_side="top")
    return p


def build_otu_single_line():
    p = Page("otu_single_line")
    p.add_title("OTU_LOF - 单波排查-线路盘上报", x=330, y=15, w=740)
    p.add_note("线路盘上报 OTU_LOF 的单波排查 (对应原文步骤1-a/b/c/d) | 源 p370\n"
               "线路盘上报时对端线路盘回插 SM_BDI/PM_BDI: 环回对端后观察其是否消失, 未消失→对端机盘故障更换光模块/机盘; 每项处理后判断告警消除\n"
               "环回观察完毕须解除环回恢复业务; 环回本端后 OTU_LOF 消失=本端收发正常、故障在对端/线路侧 → 解除本端硬环回 → 真实业务告警消失? → 是 END_OK / 否 主流程兜底(第5节旁路排查) (SOP 4-D, 2026-09-14 修复)",
               x=240, y=40, w=800, h=64)
    return _build_single(
        p,
        "线路盘波分侧输入光功率\n及信噪比是否正常?",
        "环回对端线路盘波分侧光口\n(尾纤自发自收)",
        "环回后对端线路盘\nSM_BDI/PM_BDI 消失?",
        "告警未消失→对端线路盘故障\n更换光模块和机盘",
        "环回本端线路盘波分侧光口\n(尾纤自发自收)",
        "告警不消失→本端线路盘故障\n更换光模块和机盘",
        off_x=130, off_y=0, edge_ch_x=950,
    )


def build_otu_single_cli():
    p = Page("otu_single_cli")
    p.add_title("OTU_LOF - 单波排查-支路侧上报", x=200, y=15, w=740)
    p.add_note("支路侧上报 OTU_LOF 的单波排查 (对应原文步骤1-a/b/c/d) | 源 p370\n"
               "支路侧上报时 AIS 下插传播至对端: 对端线路盘/支路盘报 ODU_AIS; 环回对端后观察其是否消失, 未消失→对端机盘故障更换光模块/机盘; 每项处理后判断告警消除\n"
               "环回观察完毕须解除环回恢复业务; 环回本端后 OTU_LOF 消失=本端收发正常、故障在客户端设备或客户侧光纤 → 解除本端硬环回 → 真实业务告警消失? → 是 END_OK / 否 第7节升级兜底 (SOP 4-D', 2026-09-14 修复+客户侧故障域复核: 第5节线路排查不适用)",
               x=110, y=52, w=940, h=64)
    return _build_single(
        p,
        "支路盘输入光功率\n及信噪比是否正常?",
        "环回对端对应机盘波分侧光口\n(尾纤自发自收)",
        "环回后对端\nODU_AIS 消失?",
        "告警未消失→对端机盘故障\n更换光模块和机盘",
        "环回本端支路盘光口\n(尾纤自发自收)",
        "告警不消失→本端支路盘故障\n更换光模块和机盘",
        off_x=180, off_y=5, edge_ch_x=1010,
        back_main_txt="真实仍存在\n返回主流程兜底\n(客户侧故障 第 7 节)",
    )


def build_otu_multi():
    p = Page("otu_multi")
    p.add_title("多波-线路故障排查", x=-820, y=50, w=640)
    p.add_note("多波上告 OTU_LOF, 判断为线路故障 (对应原文步骤1多波分支) | 参考附录D「线路中断」现象1-4 + 可能原因6色散补偿\n每个现象处理后判断告警是否消除, 已消除即结束", x=-1064, y=90, w=960, h=36)
    p.return_node = (-240, 1120)  # 返回告警索引节点: 用户置于页左侧(整页负坐标布局), 现象5下移后同步到底部

    # 两列蛇形布局: 现象判断(左列) -> 处理(右列) -> 结果判断(右列处理下方)
    # 结果判断的"是"-> 右侧通道到结束; "否"-> 左列下一现象
    QX = 180; AX = 520; Y0 = 85; DY = 150

    start = p.add_node("进入子流程\n(已确认多波上告)", STYLE_START, x=-910, y=150, w=240, h=40)

    # 现象1: 光纤中断 (子流程)
    q1 = p.add_node("现象1: PA盘ILS +\nEOSC盘RLOS?\n(光纤中断)", STYLE_DECISION, x=-890, y=225, w=200, h=80)
    j1 = p.add_node("公共子流程: 线路故障排查", STYLE_JUMP, x=-570, y=240, w=220, h=50, link="pub_linefault")
    d1 = p.add_node("光纤排查后\n告警消除?", STYLE_DECISION, x=-550, y=310, w=180, h=65)

    # 现象2: 光功率异常 (子流程)
    q2 = p.add_node("现象2: PA盘ILS,\nEOSC无RLOS?\n(光功率异常)", STYLE_DECISION, x=-890, y=375, w=200, h=80)
    j2 = p.add_node("公共子流程: 线路-光功率异常排查", STYLE_JUMP, x=-570, y=390, w=220, h=50, link="pub_lpwr")
    d2 = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=-550, y=460, w=180, h=65)

    # 现象3: 分合波盘FAIL (就地处理)
    q3 = p.add_node("现象3: 分合波盘\n单盘故障告警 FAIL?", STYLE_DECISION, x=-890, y=525, w=200, h=75)
    a3 = p.add_node("更换故障单盘", STYLE_ACTION, x=-550, y=536, w=180, h=50)
    d3 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=-550, y=610, w=180, h=65)

    # 现象4: 法兰盘损坏 (就地处理); d4 上移避开现象5的 q5->a5 水平通道
    q4 = p.add_node("现象4: 设备到ODF架\n法兰盘损坏?", STYLE_DECISION, x=-890, y=675, w=200, h=75)
    a4 = p.add_node("更换故障法兰盘", STYLE_ACTION, x=-560, y=688, w=180, h=50)
    d4 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=-560, y=750, w=180, h=65)

    # 现象5: 色散补偿 (可能原因6, 附录D 线路误码原因3); 处理列与现象4同列纵向错开
    q5 = p.add_node("现象5: 色散补偿\n过大/过小?\n(DCM配置与光缆\n长度不符)", STYLE_DECISION, x=-890, y=800, w=200, h=85)
    a5 = p.add_node("核实光缆类型/长度\n调整DCM补偿距离\n与实际光缆长度吻合", STYLE_ACTION, x=-560, y=880, w=180, h=65)
    d5 = p.add_node("调整后\n告警消除?", STYLE_DECISION, x=-560, y=960, w=180, h=65)

    # 结束区: end_ok 放最右侧 x=850 列(右列外空白), 五条"是"边经各自错开的竖直通道汇聚,
    # 在左边沿错位入 (避免共用通道共线重叠); d5 的"是"边经 x=-10 通道绕行入 end_ok 顶
    EX = 850
    EY = Y0+140+4*DY-5  # end_ok 的 y (高 55), 前四条"是"边的入点 y 据此错开
    q_end = p.add_node("所有现象排查后\n告警仍存在?", STYLE_DECISION, x=-890, y=950, w=200, h=70)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=-210, y=611, w=180, h=55)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=-1140, y=955, w=190, h=55)
    ret   = p.add_node("返回主流程", STYLE_JUMP, x=-880, y=1090, w=180, h=45, link="otu_main")

    # 原文d/原因4: 现象1-5后仍存在 -> 本端上报告警光口硬环回定位 (SOP 第4节末未编号步骤)
    a_loop = p.add_node("对本端上报告警的光口\n硬件环回【下站·高危】", STYLE_ACTION, x=-560, y=1045, w=220, h=55)
    q_loop = p.add_node("环回后\nOTU_LOF 消失?", STYLE_DECISION, x=-550, y=1120, w=180, h=70)
    a_swap = p.add_node("更换本端机盘的\n光模块和机盘【下站·高危】", STYLE_ACTION, x=-560, y=1215, w=220, h=55)
    q_swap = p.add_node("换件后回检\nOTU_LOF 消除?", STYLE_DECISION, x=-550, y=1290, w=180, h=70)

    # ====== 边 ======
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    # 现象1
    p.add_edge(q1, j1, label="是", src_side="right", tgt_side="left")
    p.add_edge(j1, d1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(d1, end_ok, label="是", src_side="right", tgt_side="l_a")
    p.add_edge(d1, q2, label="否", anchors="exitX=0;exitY=0.5;entryX=1;entryY=0;")
    # 现象2
    p.add_edge(q2, j2, label="是", src_side="right", tgt_side="left")
    p.add_edge(j2, d2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, q3, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(d2, end_ok, label="是", src_side="right", tgt_side="l_b")
    p.add_edge(d2, q3, label="否", anchors="exitX=0;exitY=0.5;entryX=1;entryY=0;")
    # 现象3
    p.add_edge(q3, a3, label="是", src_side="right", tgt_side="left")
    p.add_edge(a3, d3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, q4, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(d3, end_ok, label="是", src_side="right", tgt_side="l_c")
    p.add_edge(d3, q4, label="否", anchors="exitX=0;exitY=0.5;entryX=1;entryY=0;")
    # 现象4
    p.add_edge(q4, a4, label="是", src_side="right", tgt_side="left")
    p.add_edge(a4, d4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, q5, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(d4, end_ok, label="是", src_side="right", tgt_side="l_d")
    p.add_edge(d4, q5, label="否", anchors="exitX=0;exitY=0.5;entryX=1;entryY=0.2;")
    # 现象5: 色散补偿
    p.add_edge(q5, a5, label="是", src_side="right", tgt_side="left")
    p.add_edge(a5, d5, src_side="bottom", tgt_side="top")
    p.add_edge(q5, q_end, label="否", src_side="bottom", tgt_side="top")
    # d5 是(右出, 经 x=-10 通道下行入 end_ok 顶); d5 否(下出, 水平绕行入 q_end 右沿)
    p.add_edge(d5, end_ok, label="是", src_side="right", tgt_side="bottom")
    p.add_edge(d5, q_end, label="否", anchors="exitX=0.5;exitY=1;entryX=1;entryY=0.5;", points=[(-470, 1035), (-690, 1035)])
    # 末尾: 仍存在 -> 本端环回定位链 (原文d); 已消除 -> 返回主流程
    p.add_edge(q_end, a_loop, label="是,仍存在", src_side="left", tgt_side="left", points=[(-920, 985), (-920, 1072)])
    p.add_edge(a_loop, q_loop, src_side="bottom", tgt_side="top")
    p.add_edge(q_loop, ret, label="是,消失(本端收发正常,线路侧续查)", src_side="left", tgt_side="bottom", points=[(-740, 1155), (-740, 1145)])
    p.add_edge(q_loop, a_swap, label="否,未消失", src_side="bottom", tgt_side="top")
    p.add_edge(a_swap, q_swap, src_side="bottom", tgt_side="top")
    p.add_edge(q_swap, end_ok, label="是", src_side="right", tgt_side="top", points=[(-310, 1325), (-310, 590), (-120, 590)])
    p.add_edge(q_swap, end_b, label="否,仍存在", src_side="left", tgt_side="bottom", points=[(-660, 1325), (-660, 1030), (-1045, 1030)])
    p.add_edge(q_end, ret, label="否,已消除", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("otu_main", "OTU_LOF-主流程", build_otu_main),
    ("otu_single_line", "OTU_LOF-单波排查-线路盘上报", build_otu_single_line),
    ("otu_single_cli", "OTU_LOF-单波排查-支路侧上报", build_otu_single_cli),
    ("otu_multi", "OTU_LOF-多波-线路故障排查", build_otu_multi),
]
INDEX_ENTRIES = [
    ('OTU_LOF 告警\n(4 页面)', "otu_main", "left"),
]
