# -*- coding: utf-8 -*-
"""
flows/intr.py — 业务中断排查(症状驱动)处理流程。

与已有"告警驱动"流程的区别: 入口是"业务中断现象"而非某个具体告警,
本流程是位于其上的"诊断/调度"层 —— 从现象定位根因层, 再分发到已有告警处理流程。
源: 业务中断告警排查优先级.md (依据 告警基础概念§1.6 / OTN标准告警信号流 / 告警抑制关系§2)。

3 个页面:
  intr_main    总入口(方法论主干): 确认范围→降噪→定位分发→抢通→兜底
  intr_denoise 告警收集与降噪(私有子流程): 按抑制链剥离伴随告警, 定位原发
  intr_locate  分层定位与优先级分发(私有子流程): 按层定位根因, 跳转已有告警流程
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN,
                     LAYER_ORDER, LAYER_OF)


# ============================================================
# 页1: 业务中断排查 - 总入口(方法论主干)
# ============================================================
def build_intr_main():
    p = Page("intr_main")
    p.add_title("业务中断排查 - 总入口", x=250, y=15, w=660)
    p.add_note("基于业务中断现象的排查方法 | 源: 业务中断告警排查优先级.md\n"
               "心法: 伴随告警(AIS/BDI/SSF)是定位线索, 根因在原发告警或物理层; 先抢通后修复, 先外部后设备",
               x=160, y=52, w=780, h=36)

    CX = 420
    start = p.add_node("业务中断现象\n(客户报业务不通 / 网管告警 / 性能异常)",
                       STYLE_START, x=CX-110, y=88, w=220, h=45)
    a_scope = p.add_node("确认中断范围\n(业务/通道/站点/方向, 单站or多站, 单波or全波)",
                         STYLE_ACTION, x=CX-130, y=153, w=260, h=55)

    # 先抢通后修复: 影响业务时优先倒换备用通道/更换机盘(提前至排查修复之前)
    a_save = p.add_node("先抢通后修复\n(倒换备用通道 / 更换机盘)",
                        STYLE_ACTION, x=CX-130, y=228, w=260, h=55)

    # 子流程1: 告警降噪(私有, 返回本页)
    j_denoise = p.add_node("子流程: 告警收集与降噪\n(剥离伴随告警, 定位原发)",
                           STYLE_JUMP, x=CX-140, y=308, w=280, h=50, link="intr_denoise")
    q_found = p.add_node("降噪后\n定位到原发告警?", STYLE_DECISION, x=CX-100, y=380, w=200, h=80)
    # 否分支: 网管无告警 -> 外部/硬件排查(左侧)
    a_ext = p.add_node("网管无告警\n排查并处理外部(客户设备/电源/光纤)\n+ 硬件(机盘FAIL/不在位)",
                       STYLE_ACTION, x=60, y=385, w=230, h=75)

    # 子流程2: 分层定位与分发(私有, 返回本页)
    j_locate = p.add_node("子流程: 分层定位与优先级分发\n(按层定位根因, 进入对应告警处理)",
                          STYLE_JUMP, x=CX-140, y=490, w=280, h=50, link="intr_locate")
    q_recv = p.add_node("修复后\n业务是否恢复?", STYLE_DECISION, x=CX-100, y=570, w=200, h=80)

    # 结束节点
    end_ok = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=650, y=580, w=190, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=690, w=210, h=60)

    # ---- 边 ----
    p.add_edge(start, a_scope, src_side="bottom", tgt_side="top")
    p.add_edge(a_scope, a_save, src_side="bottom", tgt_side="top")
    p.add_edge(a_save, j_denoise, src_side="bottom", tgt_side="top")
    p.add_edge(j_denoise, q_found, src_side="bottom", tgt_side="top")
    # 定位原发: 是->定位分发 ; 否->外部硬件(左)
    p.add_edge(q_found, j_locate, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_found, a_ext, label="否", src_side="left", tgt_side="right")
    # 外部硬件 -> 业务恢复判断(左通道 x=175 下行, 入业务恢复左侧)
    p.add_edge(a_ext, q_recv, src_side="bottom", tgt_side="left",
               points=[(175, 610)])
    p.add_edge(j_locate, q_recv, src_side="bottom", tgt_side="top")
    # 修复后业务恢复: 是->END_OK(右) ; 否->售后
    p.add_edge(q_recv, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_recv, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页2: 告警收集与降噪 - 定位原发(私有子流程)
# ============================================================
def build_intr_denoise():
    p = Page("intr_denoise")
    p.return_node = (925, 791)  # 返回节点位置(用户手动调整过)
    p.add_title("告警收集与降噪 - 定位原发告警", x=230, y=15, w=700)
    p.add_note("子流程: 按抑制链剥离伴随告警, 找出原发(根因)告警 | 源: 业务中断告警排查优先级.md §九\n"
               "抑制链速查: OTRX_ABSENT→RLOS→RS_LOF/IOP_* ; OTU_LOF→抑SM_BIP8 ; PM_AIS→抑PM_BIP8\n"
               "B08新增层: FLEXO_LOF/LOM→下插ODU_AIS(正向)·回插SM_BDI(反向) ; OSU_RDI/CSF/FDI=对端客户侧故障回传(根因:RLOS/OTRX_ABSENT/LINK_LOS/LINK_DOWN)\n"
               "设备只上报原发告警, 屏蔽伴随; 抑制链最上游(最高层)=根因",
               x=110, y=50, w=920, h=68)

    QX = 190   # 决策列
    AX = 520   # 伴随/外部 action 列
    start = p.add_node("进入本子流程\n(网管告警列表)", STYLE_START, x=QX-10, y=122, w=240, h=42)
    a_sort = p.add_node("按网元/机盘/线路号归类告警\n标记级别与所在层", STYLE_ACTION, x=150, y=170, w=300, h=50)

    # q0: 是否有告警
    q0 = p.add_node("网管\n是否有告警?", STYLE_DECISION, x=QX, y=240, w=220, h=75)
    a_noref = p.add_node("无告警→判定外部/硬件原因\n(客户设备/电源/光纤/机盘FAIL)",
                         STYLE_ACTION, x=AX, y=243, w=260, h=70)
    ret_no = p.add_node("返回总入口\n(未定位, 走外部/硬件兜底)", STYLE_JUMP,
                        x=520, y=345, w=260, h=55, link="intr_main")

    # q1: 光层/物理层告警 (与 intr_locate 分层页"光层/物理层"清单一致)
    q1 = p.add_node("有光层/物理层告警?\n(RLOS/OTRX_ABSENT/LINK_LOS/LINK_DOWN/\nLASER_TF/LASER_SD/OSC)",
                    STYLE_DECISION, x=QX-40, y=355, w=300, h=90)
    # q2: 以 AIS/BDI/SSF 为主 (B08: OSU_RDI/CSF/FDI 同属对端故障回传伴随类)
    q2 = p.add_node("告警以 AIS/BDI/SSF 为主?\n(ODU_AIS/OTU_AIS/PM_BDI/SM_BDI/\nCSF/OSU_RDI·CSF·FDI...)",
                    STYLE_DECISION, x=QX-40, y=485, w=300, h=90)

    # 三路汇聚到"记录原发"
    a_rec = p.add_node("记录原发告警:\n告警名 + 层位 + 上下游站点(定故障段)",
                       STYLE_ACTION, x=100, y=630, w=400, h=65)
    # [运维补充: 旧手工图页5-11] 参考跳转: 业务类型-告警指纹速查(告警组合反查故障点)
    j_fp = p.add_node("参考: 业务类型-告警指纹速查\n(告警组合反查故障点)", STYLE_JUMP,
                      x=560, y=600, w=260, h=55, link="fingerprint_main")
    ret_yes = p.add_node("返回总入口\n(已定位原发告警)", STYLE_JUMP,
                         x=160, y=740, w=280, h=55, link="intr_main")

    # ---- 边 ----
    p.add_edge(start, a_sort, src_side="bottom", tgt_side="top")
    p.add_edge(a_sort, q0, src_side="bottom", tgt_side="top")
    # q0: 否(无告警)->外部硬件 ; 是->q1
    p.add_edge(q0, a_noref, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_noref, ret_no, src_side="bottom", tgt_side="top")
    p.add_edge(q0, q1, label="是", src_side="bottom", tgt_side="top")

    # q1: 是(光层原发)->记录(左通道 x=110) ; 否->q2
    p.add_edge(q1, a_rec, label="是\n光层/物理层原发", src_side="left", tgt_side="left", points=[(60, 400), (60, 663)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")

    # q2: 是(抑制链溯源)->记录(右入) ; 否(原发已明确)->记录(顶入)
    p.add_edge(q2, a_rec, label="是\n抑制链向上溯源", src_side="right", tgt_side="right",
               points=[(560, 530), (560, 642)])
    p.add_edge(q2, a_rec, label="否\n原发已明确", src_side="bottom", tgt_side="top")

    p.add_edge(a_rec, ret_yes, src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页3: 分层定位与优先级分发(私有子流程) — 数据驱动, 显示完整调用关系
# 逐层判断(是->该层代表告警流程 ; 否->下一层), 每层右侧列出该层全部告警流程跳转(完整,
# 点击直接进入)。层→告警映射从 LAYER_OF + INDEX_ENTRIES 派生, 新增告警自动出现。
# 代表跳转 = 该层首告警(是连边), 其余为参考跳转(可点击, 不连边, 避免"一判断多跳转"遮挡)。
# ============================================================
def build_intr_locate():
    from flows import INDEX_ENTRIES  # 延迟导入避免循环
    p = Page("intr_locate")
    p.add_title("分层定位与优先级分发", x=245, y=19, w=660)
    p.add_note("子流程: 先定段(用伴随告警上下游方向定位故障段), 再按排查优先级逐层定位根因层(是→进入该层告警处理流程), 否→下一层。\n"
               "每层右侧列出该层【全部】告警流程(点击直接进入); 伴随类 AIS/BDI/SSF 用于定位不直接处理(前页已溯源); 层内 P3 劣化类 / P4 保护配置类就近分发。\n"
               "设备/其他层含 P0 全局根因(FAIL/CLKIN_LOS/ACCESS_CAPACITY_ALARM); 各分发流程为终态(业务恢复/联系售后); 全部层均否→返回总入口抢通",
               x=75, y=54, w=1010, h=58)

    # 派生: 层 -> [(告警名, key)] (排除公共子流程 col=right, 排除 intr 自身)
    layer_alarms = {layer: [] for layer in LAYER_ORDER}
    for text, key, col in INDEX_ENTRIES:
        if col != "left" or key == "intr_main":
            continue
        layer = LAYER_OF.get(key)
        if layer:
            # 光层/物理层: 不列单个告警(已有专项"光路中断排查-总入口"承接, 下方追加)
            if layer == "光层/物理层":
                continue
            name = text.replace("\n", " ").split(" ")[0]   # 告警名(首 token)
            layer_alarms[layer].append((name, key))
    # 光层/物理层: 仅"光路中断排查"专项入口(该入口已含光层全部告警, 是->光路中断排查-总入口)
    layer_alarms["光层/物理层"].append(("光路中断排查", "intr_opt_main"))

    start = p.add_node("进入本子流程\n(原发告警已识别)", STYLE_START, x=30, y=120, w=240, h=42)
    a_seg = p.add_node("定段: 用伴随告警(AIS/BDI/SSF)上下游方向\n定位故障段(A站/B站、背板侧/面板侧)",
                       STYLE_ACTION, x=20, y=176, w=300, h=60)
    p.add_edge(start, a_seg, src_side="bottom", tgt_side="top")

    QX, QW, QH = 25, 250, 80                 # 判断列
    CX0, CW, CH, PER_ROW, CGAP = 305, 155, 42, 4, 6   # 簇网格(每行4)
    Y = 264
    q_prev, first = a_seg, True
    for layer in [l for l in LAYER_ORDER if l not in ("业务中断排查", "单盘脱管/通信异常排查", "电源/风扇/温度排查", "单盘异常/光模块排查", "时钟/同步排查")]:
        alarms = layer_alarms.get(layer, [])
        q = p.add_node(f"根因在 {layer}?\n({len(alarms)} 个告警流程 →)",
                       STYLE_DECISION, x=QX, y=Y, w=QW, h=QH)
        # 该层全部告警跳转(网格); 首个为代表(是连边), 其余参考
        jumps = []
        for i, (name, key) in enumerate(alarms):
            r, c = divmod(i, PER_ROW)
            jumps.append(p.add_node(name, STYLE_JUMP,
                                    x=CX0 + c * (CW + CGAP), y=Y + 35 + r * (CH + CGAP),
                                    w=CW, h=CH, link=key))
        if jumps:
            p.add_edge(q, jumps[0], label="是", src_side="right", tgt_side="left")
        rows = max(1, (len(alarms) + PER_ROW - 1) // PER_ROW)
        # 否链: 定段/上一判断 -> 本判断
        if first:
            p.add_edge(a_seg, q, src_side="bottom", tgt_side="top"); first = False
        else:
            p.add_edge(q_prev, q, label="否", src_side="bottom", tgt_side="top")
        q_prev = q
        Y += max(QH, rows * (CH + CGAP)) + 22

    # 保护倒换异常判断段(P4 兜底: 配置保护的业务中断/倒换告警 -> 保护倒换异常排查专项入口)
    q_prot = p.add_node("保护倒换异常?\n(W_TO_P/P_TO_W/SW_FAIL/K1K2)", STYLE_DECISION, x=QX, y=Y, w=QW, h=QH)
    j_prot = p.add_node("保护倒换异常排查-总入口\n(OLP/ODUk1+1/OMSP/OCP路由/波长)", STYLE_JUMP,
                        x=CX0, y=Y+35, w=280, h=55, link="protect_main")
    p.add_edge(q_prev, q_prot, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_prot, j_prot, label="是", src_side="right", tgt_side="left")
    Y += max(QH, 55 + 42) + 22

    ret = p.add_node("全部层均否 / 未恢复\n返回总入口(抢通)", STYLE_JUMP, x=QX-20, y=Y+35, w=280, h=55, link="intr_main")
    p.add_edge(q_prot, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页4-6: 光路中断排查(光层/物理层专项, 症状驱动) — 业务中断排查在光层的专项展开。
# 与业务中断排查的区别: 定位维度从"网络分层"改为"沿光路分段落":
#   光模块/光接口 → 光功率 → 光纤线路 → 光放大器/分合波盘 → 法兰盘/色散 → 对端发光
# 复用已有光层告警流程 + 公共-光功率/线路页, 不重复造页。
# 源: 附录D「线路故障排查」(线路中断现象1-4/误码/瞬断) + 光层告警 + 告警抑制关系。
# ============================================================
def build_intr_opt_main():
    p = Page("intr_opt_main")
    p.add_title("光路中断排查 - 总入口", x=250, y=15, w=660)
    p.add_note("基于光路中断现象的排查方法 | 源: 附录D线路故障排查 + 光层告警(RLOS/OTRX_ABSENT/LINK_*/LASER_*)\n"
               "心法: 沿光路定位断点(光模块/光接口→光功率→光纤线路→放大器/分合波盘→法兰盘/色散→对端发光); 先抢通后修复",
               x=110, y=52, w=880, h=36)

    CX = 420
    start = p.add_node("光路中断现象\n(客户报收无光/光路断 / 网管光层告警 / 光功率异常)",
                       STYLE_START, x=CX-130, y=88, w=260, h=50)
    a_scope = p.add_node("确认中断范围\n(单波/多波, 本端/对端, 单站/多站)",
                         STYLE_ACTION, x=CX-130, y=158, w=260, h=55)

    # 先抢通后修复: 影响业务时优先光层保护倒换/更换光模块(提前至排查修复之前)
    a_save = p.add_node("先抢通后修复\n(光层保护倒换 OLP/OMSP/OCP / 更换光模块)",
                        STYLE_ACTION, x=CX-150, y=233, w=300, h=55)

    # 子流程1: 光层告警降噪(私有, 返回本页)
    j_denoise = p.add_node("子流程: 光层告警收集与降噪\n(剥离伴随告警, 定位原发)",
                           STYLE_JUMP, x=CX-140, y=308, w=280, h=50, link="intr_opt_denoise")
    q_found = p.add_node("降噪后\n定位到原发告警?", STYLE_DECISION, x=CX-100, y=380, w=200, h=80)
    a_ext = p.add_node("网管无告警\n排查外部(光缆/电源/光纤)\n+ 硬件(光模块不在位/机盘)",
                       STYLE_ACTION, x=60, y=385, w=230, h=75)

    # 子流程2: 光路段定位与分发(私有, 返回本页)
    j_locate = p.add_node("子流程: 光路段定位与分发\n(沿光路定位断点, 进入对应流程)",
                          STYLE_JUMP, x=CX-140, y=490, w=280, h=50, link="intr_opt_locate")
    q_recv = p.add_node("修复后\n光路是否恢复?", STYLE_DECISION, x=CX-100, y=570, w=200, h=80)

    # 结束节点
    end_ok = p.add_node("光路恢复\n处理结束", STYLE_END_OK, x=650, y=580, w=190, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-105, y=690, w=210, h=60)

    # ---- 边 ----
    p.add_edge(start, a_scope, src_side="bottom", tgt_side="top")
    p.add_edge(a_scope, a_save, src_side="bottom", tgt_side="top")
    p.add_edge(a_save, j_denoise, src_side="bottom", tgt_side="top")
    p.add_edge(j_denoise, q_found, src_side="bottom", tgt_side="top")
    p.add_edge(q_found, j_locate, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_found, a_ext, label="否", src_side="left", tgt_side="right")
    p.add_edge(a_ext, q_recv, src_side="bottom", tgt_side="left", points=[(175, 610)])
    p.add_edge(j_locate, q_recv, src_side="bottom", tgt_side="top")
    p.add_edge(q_recv, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_recv, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_intr_opt_denoise():
    p = Page("intr_opt_denoise")
    p.return_node = (870, 750)  # 返回节点位置(用户手动调整过)
    p.add_title("光层告警收集与降噪 - 定位原发告警", x=230, y=15, w=700)
    p.add_note("子流程: 按抑制链剥离光层伴随告警, 找出原发(根因)告警 | 源: 附录D + 告警抑制关系\n"
               "抑制链速查: OTRX_ABSENT→RLOS→IOP_LOW/HIGH/RS_LOF ; 光功率异常(IOP)常为光路衰减根因\n"
               "光层告警(RLOS/LINK_LOS/OTRX_ABSENT/LASER_*)多为物理光路断点或光模块/对端发光故障",
               x=90, y=50, w=980, h=58)

    QX = 190   # 决策列
    AX = 520   # 伴随/外部 action 列
    start = p.add_node("进入本子流程\n(网管光层告警列表)", STYLE_START, x=QX-10, y=122, w=240, h=42)
    a_sort = p.add_node("按网元/机盘/线路号归类光层告警\n标记级别与所在光路段", STYLE_ACTION, x=150, y=170, w=300, h=50)

    q0 = p.add_node("网管\n是否有告警?", STYLE_DECISION, x=QX, y=240, w=220, h=75)
    a_noref = p.add_node("无告警→判定外部/硬件\n(光缆/光模块不在位/机盘FAIL)",
                         STYLE_ACTION, x=AX, y=243, w=260, h=70)
    ret_no = p.add_node("返回总入口\n(未定位, 走外部/硬件兜底)", STYLE_JUMP,
                        x=520, y=345, w=260, h=55, link="intr_opt_main")

    q1 = p.add_node("光功率告警?\n(IOP_LOW/IOP_HIGH/光功率异常)",
                    STYLE_DECISION, x=QX-40, y=355, w=300, h=90)
    q2 = p.add_node("光接口/光模块告警?\n(RLOS/LINK_LOS/LINK_DOWN/\nOTRX_ABSENT/LASER_TF/LASER_SD)",
                    STYLE_DECISION, x=QX-40, y=485, w=300, h=90)

    a_rec = p.add_node("记录原发告警:\n告警名 + 光路段 + 上下游站点(定断点)",
                       STYLE_ACTION, x=100, y=630, w=400, h=65)
    ret_yes = p.add_node("返回总入口\n(已定位原发告警)", STYLE_JUMP,
                         x=160, y=740, w=280, h=55, link="intr_opt_main")

    p.add_edge(start, a_sort, src_side="bottom", tgt_side="top")
    p.add_edge(a_sort, q0, src_side="bottom", tgt_side="top")
    p.add_edge(q0, a_noref, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_noref, ret_no, src_side="bottom", tgt_side="top")
    p.add_edge(q0, q1, label="是", src_side="bottom", tgt_side="top")

    p.add_edge(q1, a_rec, label="是\n光功率原发", src_side="left", tgt_side="left", points=[(60, 400), (60, 663)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")

    p.add_edge(q2, a_rec, label="是\n光接口/光模块原发", src_side="right", tgt_side="right",
               points=[(560, 530), (560, 642)])
    p.add_edge(q2, a_rec, label="否\n线路/放大器原发", src_side="bottom", tgt_side="top")

    p.add_edge(a_rec, ret_yes, src_side="bottom", tgt_side="top")
    return p


def build_intr_opt_locate():
    p = Page("intr_opt_locate")
    p.return_node = (920, 1019)  # 返回节点位置(用户手动调整过)
    p.add_title("光路段定位与分发", x=245, y=19, w=660)
    p.add_note("子流程: 沿光路逐段定位断点(是→进入该段处理流程), 否→下一段。\n"
               "光路段: 光模块/光接口→光功率→光纤线路→光放大器/分合波盘→法兰盘/色散→对端发光→逐站扫波兜底。\n"
               "各分发流程为终态(光路恢复/联系售后); 全部段均否→返回总入口抢通",
               x=60, y=54, w=1060, h=58)

    start = p.add_node("进入本子流程\n(原发告警已识别)", STYLE_START, x=80, y=130, w=240, h=42)
    a_seg = p.add_node("定段: 用告警上下游方向\n定位光路段(本端/对端, 光接口/线路)",
                       STYLE_ACTION, x=50, y=196, w=300, h=55)
    p.add_edge(start, a_seg, src_side="bottom", tgt_side="top")

    # 光路段 -> 分发目标(复用已有光层告警流程 + 公共-光功率/线路页)
    SEGS = [
        ("光模块/光接口段?\n(OTRX_ABSENT/LASER_*/RLOS)", [
            ("OTRX_ABSENT", "otrx_main"), ("LASER_TF", "laser_tf"), ("LASER_SD", "lsd_main"),
            ("RLOS", "rlos_main"), ("LINK_LOS", "ll_main"), ("LINK_DOWN", "ld_main"),
        ]),
        ("光功率段?\n(IOP_LOW/IOP_HIGH)", [("光功率检查(IOP)", "pub_opwr")]),
        ("光纤线路段?\n(附录D现象1 光纤中断)", [("线路故障排查", "pub_linefault")]),
        ("光放大器/分合波盘段?\n(附录D现象2/3)", [
            ("线路-光功率异常排查", "pub_lpwr"),
            ("线路故障排查", "pub_linefault"),
        ]),
        ("法兰盘/色散段?\n(附录D现象4/5)", [("线路故障排查", "pub_linefault")]),
        ("对端发光段?", [("RLOS-对端排查", "rlos_peer")]),
        ("波长丢失逐站扫波?\n(分段定位失败时兜底)", [("逐站扫波定位", "intr_opt_sweep")]),
    ]

    QX, QW, QH = 75, 250, 80
    CX0, CW, CH, PER_ROW, CGAP = 355, 155, 42, 4, 6
    Y = 276
    q_prev = a_seg
    for i, (seg_q, jumps_spec) in enumerate(SEGS):
        q = p.add_node(seg_q, STYLE_DECISION, x=QX, y=Y, w=QW, h=QH)
        jumps = []
        for j, (name, key) in enumerate(jumps_spec):
            r, c = divmod(j, PER_ROW)
            jumps.append(p.add_node(name, STYLE_JUMP,
                                    x=CX0 + c * (CW + CGAP), y=Y + 35 + r * (CH + CGAP),
                                    w=CW, h=CH, link=key))
        if jumps:
            p.add_edge(q, jumps[0], label="是", src_side="right", tgt_side="left")
        rows = max(1, (len(jumps_spec) + PER_ROW - 1) // PER_ROW)
        if i == 0:
            p.add_edge(a_seg, q, src_side="bottom", tgt_side="top")
        else:
            p.add_edge(q_prev, q, label="否", src_side="bottom", tgt_side="top")
        q_prev = q
        Y += max(QH, rows * (CH + CGAP)) + 22

    ret = p.add_node("全部段均否 / 未恢复\n返回总入口(抢通)", STYLE_JUMP, x=60, y=Y+35, w=280, h=55, link="intr_opt_main")
    p.add_edge(q_prev, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页7: 逐站扫波定位 [运维补充: 旧手工图页3 单波业务中断]
# 场景: 单波业务中断且告警分段定位失败时, 沿业务路由 A→D 方向逐站"扫波"(放大盘接收方向
# 逐站扫波长+测光功率), 根据波长消失位置定位断点站点, 再下站用光功率计查找具体故障端口。
# 旧手工图现场手法, B08 原文无, 已核对。
# ============================================================
def build_intr_opt_sweep():
    p = Page("intr_opt_sweep")
    p.add_title("光路中断排查 - 逐站扫波定位", x=250, y=15, w=660)
    p.add_note("[运维补充: 旧手工图页3] 单波业务中断且告警分段定位失败时的兜底手法(B08 原文无, 已核对)\n"
               "确定业务路由 A/B/C/D 与波长 → 首站A发端扫波 → 末站D收端扫波 → 循环中间站扫波定位波长丢失站点 →\n"
               "下站光功率计查故障端口; 未定位→两端OTU光功率/VMU·VOA/环境温度/业务配置/CHAN_BER 逐项辅助排查\n"
               "通过告警/性能确定问题类型: 光功率类/激光器类/连接器件/单盘(LOS·RLOS·IOP) vs 非光功率类(LOF·AIS·OPU·BDI)",
               x=60, y=52, w=1060, h=70)

    QX = 40    # 主列(扫波/判断)
    AX = 440   # 处理列
    start  = p.add_node("进入本子流程\n(单波中断, 断点无法定位)", STYLE_START, x=QX+20, y=115, w=240, h=45)
    a_route = p.add_node("确定业务路由点(A/B/C/D)与波长\n沿 A→D 方向逐站排查【网管】", STYLE_ACTION, x=QX, y=175, w=280, h=55)

    # 首站A: 发端扫波
    a_swA = p.add_node("首站A: 确定发端放大盘接收方向\n与波长, 扫波【网管】", STYLE_ACTION, x=QX, y=250, w=280, h=60)
    q_A = p.add_node("首站波长存在\n且收光功率正常?", STYLE_DECISION, x=QX+20, y=330, w=240, h=85)
    a_fixA = p.add_node("处理首站: 排查/更换上波尾纤·\n光衰减器; 光纤环回 OTU 盘波分侧\n定位光模块/机盘故障【下站】", STYLE_ACTION, x=435, y=330, w=290, h=80)
    q_Aok = p.add_node("处理后\n光路恢复?", STYLE_DECISION, x=AX+30, y=445, w=220, h=70)

    # 末站D: 收端扫波
    a_swD = p.add_node("末站D: 确定收端放大盘接收方向\n与波长, 扫波【网管】", STYLE_ACTION, x=QX, y=450, w=280, h=60)
    q_D = p.add_node("末站波长存在\n且收光功率正常?", STYLE_DECISION, x=QX+20, y=530, w=240, h=85)
    a_fixD = p.add_node("处理末站: 排查/更换下波尾纤·\n光衰减器; 环回定位; 远程硬复位\nOTU 盘【网管+下站】", STYLE_ACTION, x=AX, y=530, w=290, h=80)
    q_Dok = p.add_node("处理后\n光路恢复?", STYLE_DECISION, x=475, y=660, w=220, h=70)

    # 中间站: 循环扫波
    a_swM = p.add_node("循环排查中间站点: 逐站扫波\n(中间网元放大盘接收方向)\n根据扫波结果确定波长丢失站点", STYLE_ACTION, x=QX, y=655, w=280, h=80)
    q_found = p.add_node("定位到\n波长丢失站点?", STYLE_DECISION, x=QX+20, y=760, w=240, h=85)
    a_port = p.add_node("下站: 用光功率计测试查找\n具体故障端口; 处理\n(尾纤/衰减器/光模块/机盘)", STYLE_ACTION, x=AX, y=765, w=290, h=80)

    # 未定位: 辅助排查
    a_aux = p.add_node("未定位→辅助排查【网管】: 查两端 OTU 盘收发光功率\n(IOP 异常→光功率检查); 查 TEMP_HIGH 环境告警;\n两端业务类型/FCS 比对; 测 ODU↔VMU 尾纤/光口\n(异常→换尾纤/减 VMU 的 VOA/换机盘【下站·高危】)", STYLE_ACTION, x=QX-10, y=880, w=300, h=100)

    # [运维补充: 旧手工图页3] CHAN_BER 线路误码率辅助判断
    a_chan = p.add_node("查 CHAN_BER\n(线路误码率)性能【网管】", STYLE_ACTION, x=QX, y=1010, w=280, h=55)
    q_chan = p.add_node("CHAN_BER 非 0?\n(线路劣化)", STYLE_DECISION, x=QX+20, y=1090, w=240, h=80)
    j_line = p.add_node("是 线路劣化\n公共: 线路故障排查", STYLE_JUMP, x=380, y=1102.5, w=270, h=55, link="pub_linefault")

    q_done = p.add_node("处理后\n光路恢复?", STYLE_DECISION, x=QX+20, y=1210, w=240, h=85)
    end_ok = p.add_node("光路恢复\n处理结束", STYLE_END_OK, x=840, y=620, w=190, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=QX+25, y=1340, w=230, h=60)

    # ---- 边 ----
    p.add_edge(start, a_route, src_side="bottom", tgt_side="top")
    p.add_edge(a_route, a_swA, src_side="bottom", tgt_side="top")
    p.add_edge(a_swA, q_A, src_side="bottom", tgt_side="top")
    # q_A: 是(下出)->末站扫波; 否(右出)->处理首站
    p.add_edge(q_A, a_swD, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_A, a_fixA, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_fixA, q_Aok, src_side="bottom", tgt_side="top")
    # q_Aok: 是(右出绕上)->end_ok; 否(左出)->末站扫波(继续)
    p.add_edge(q_Aok, end_ok, label="是", src_side="top", tgt_side="l_a", points=[(780, 445)])
    p.add_edge(q_Aok, a_swD, label="否", src_side="left", tgt_side="right")

    p.add_edge(a_swD, q_D, src_side="bottom", tgt_side="top")
    # q_D: 是->中间站扫波; 否->处理末站
    p.add_edge(q_D, a_swM, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_D, a_fixD, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_fixD, q_Dok, src_side="bottom", tgt_side="top")
    # q_Dok: 是(右出绕上)->end_ok; 否(左出)->中间站扫波(继续)
    p.add_edge(q_Dok, end_ok, label="是", src_side="right", tgt_side="l_b", points=[(760, 695), (760, 644)])
    p.add_edge(q_Dok, a_swM, label="否", src_side="left", tgt_side="right")

    p.add_edge(a_swM, q_found, src_side="bottom", tgt_side="top")
    # q_found: 是(右出)->下站查故障端口; 否(下出)->辅助排查
    p.add_edge(q_found, a_port, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_found, a_aux, label="否", src_side="bottom", tgt_side="top")
    # a_port -> 统一结果判断(左下通道)
    p.add_edge(a_port, q_done, src_side="bottom", tgt_side="right", points=[(690, 845), (690, 1253)])

    # 辅助排查 -> CHAN_BER 判断 -> 线路劣化跳公共线路排查 / 正常回检
    p.add_edge(a_aux, a_chan, src_side="bottom", tgt_side="top")
    p.add_edge(a_chan, q_chan, src_side="bottom", tgt_side="top")
    p.add_edge(q_chan, j_line, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_chan, q_done, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_line, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0;")

    # q_done: 是(右出绕上)->end_ok l_c; 否->售后
    p.add_edge(q_done, end_ok, label="是", anchors="exitX=1;exitY=1;entryX=0;entryY=0.6;", points=[(840, 1295)])
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("intr_main", "业务中断排查-总入口", build_intr_main),
    ("intr_denoise", "业务中断排查-告警收集与降噪", build_intr_denoise),
    ("intr_locate", "业务中断排查-分层定位与优先级分发", build_intr_locate),
    ("intr_opt_main", "光路中断排查-总入口", build_intr_opt_main),
    ("intr_opt_denoise", "光路中断排查-告警收集与降噪", build_intr_opt_denoise),
    ("intr_opt_locate", "光路中断排查-光路段定位与分发", build_intr_opt_locate),
    ("intr_opt_sweep", "光路中断排查-逐站扫波定位", build_intr_opt_sweep),
]
INDEX_ENTRIES = [
    ('业务中断排查\n(3 子页面)', "intr_main", "left"),
    ('光路中断排查\n(4 子页面)', "intr_opt_main", "left"),
]
