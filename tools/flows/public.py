# -*- coding: utf-8 -*-
"""
flows/public.py — 公共子流程(全文件唯一, 多告警流程共用): 光功率检查/IOP_LOW/IOP_HIGH/线路-光纤中断/线路-光功率异常。

返回机制 (方案B 两级返回, 2026-08-13): 公共页底部生成"返回区", 每个调用方一个
'返回: <页名>' 跳转节点(4 列网格, 由 gen_flow_library.collect_public_callers 注入
CALLERS 自动收集调用方)。入口公共页(pub_opwr/pub_linefault/pub_lpwr)直接回调用方;
深层页(pub_low/pub_high)返回入口页 pub_opwr(两级: 深层->入口->调用方)。
不再使用"返回调用流程(经告警索引)"通用返回(用户反馈跳不回原调用链)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                 STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)

# {pub_key: [(caller_key, caller_name), ...]} — 由 gen_flow_library.main 注入
CALLERS = {}


def _page_bottom(p):
    """页面内容最大底边 y (含 UserObject 节点)。"""
    mb = 60
    for cell in p.cells:
        g = None
        if cell.tag == "UserObject":
            mc = cell.find("mxCell")
            if mc is not None:
                g = mc.find("mxGeometry")
        elif cell.tag == "mxCell":
            g = cell.find("mxGeometry")
        if g is not None:
            try:
                mb = max(mb, float(g.get("y", 0)) + float(g.get("height", 0)))
            except (TypeError, ValueError):
                pass
    return mb


def _add_return_zone(p, callers):
    """公共页底部返回区: 每个调用方一个 '返回: <页名>' 节点 (4 列网格)。
    返回首节点 id 供'未解决->返回'边指向; 无调用方时返回 None。"""
    if not callers:
        return None
    y0 = _page_bottom(p) + 45
    W, H, GX, GY, COLS = 230, 36, 12, 10, 4
    first = None
    for i, (key, name) in enumerate(callers):
        nid = p.add_node(f"返回: {name}", STYLE_JUMP,
                         x=100 + (i % COLS) * (W + GX), y=y0 + (i // COLS) * (H + GY),
                         w=W, h=H, link=key)
        if i == 0:
            first = nid
    # 说明文字放返回区下方 (旧位置在返回区上方, 从上方进入返回节点的边会穿过说明文字)
    rows = (len(callers) + COLS - 1) // COLS
    p.add_note(f"返回区: 处理完成后点击对应调用方返回原流程 (共 {len(callers)} 个调用方)",
               x=110, y=y0 + rows * (H + GY) + 2, w=400, h=18)
    return first


def build_pub_opwr():
    p = Page("pub_opwr")
    p.add_title("公共子流程: 光功率检查", x=300, y=15, w=560)
    p.add_note("全文件唯一副本 | 被各告警流程的光功率步骤调用\n对应原文: LINK_DOWN 步骤4 / OTU_LOF 步骤1-b (均为检查输入光功率是否正常)\n正常->下方返回区选择调用方返回; 异常->进入 IOP_LOW/IOP_HIGH 子流程", x=160, y=52, w=840, h=48)

    CX = 430
    start = p.add_node("进入子流程", STYLE_START, x=CX-90, y=100, w=180, h=40)
    act = p.add_node("用光功率计测量\n告警机盘输入光功率\n(指标见《产品描述》)", STYLE_ACTION, x=CX-130, y=170, w=260, h=70)
    q = p.add_node("输入光功率\n是否正常?", STYLE_DECISION, x=CX-110, y=280, w=220, h=100)

    # 异常 -> 跳公共 IOP_LOW/HIGH
    low  = p.add_node("过低\n公共子流程: 光功率过低 IOP_LOW", STYLE_JUMP, x=30, y=460, w=240, h=60, link="pub_low")
    high = p.add_node("过高\n公共子流程: 光功率过高 IOP_HIGH", STYLE_JUMP, x=310, y=460, w=240, h=60, link="pub_high")
    # 正常 -> 返回区 (调用方返回节点, 由 CALLERS 注入)
    first = _add_return_zone(p, CALLERS.get("pub_opwr", []))
    if first is None:  # 防御: 无调用方时兜底回告警索引
        first = p.add_node("正常\n返回告警索引-分层", STYLE_JUMP, x=610, y=460, w=220, h=60, link="index")

    p.add_edge(start, act, src_side="bottom", tgt_side="top")
    p.add_edge(act, q, src_side="bottom", tgt_side="top")
    # 三出口: right(正常->返回区, 经 x=1100 通道下行至返回区上方) / left(过低) / bottom(过高)
    # 返回区 y0=565 (内容底 520+45), 通道 y=561 在返回区顶上方 4px; 标签靠起点端避免压返回区
    p.add_edge(q, first, label="正常", src_side="right", tgt_side="top", points=[(1100, 330), (1100, 561)], label_pos="0.12")
    p.add_edge(q, low, label="过低", src_side="left", tgt_side="top")
    p.add_edge(q, high, label="过高", src_side="bottom", tgt_side="top")
    return p


def build_pub_low():
    p = Page("pub_low")
    p.add_title("公共子流程: 光功率过低 (IOP_LOW/IOPM_LOW) 处理", x=160, y=15, w=800)
    p.add_note("全文件唯一副本 | 由「公共-光功率检查」跳入 | 主要告警 源 p232\n排查完成后判断: 已解决->结束流程; 未解决->返回光功率检查, 再选调用方返回", x=120, y=55, w=920, h=36)

    QX = 300; AX = 660; Y0 = 91; DY = 95
    start = p.add_node("进入光功率过低子流程", STYLE_START, x=QX-40, y=Y0, w=260, h=40)

    # 第三元 problem_style: 问题式提问(「是否污损?」)是(存在该问题)->处理;
    # 门限项为正常式提问(「正确?」), 否(配置不当)->处理。极性对齐 SOP-IOP_HIGH_LOW 4-2/原文 6.90「如果有,则处理」
    checks = [
        ("光纤连接器\n是否污损?",            "清洁或更换\n光纤连接器",          True),
        ("尾纤是否弯曲/\n损坏/老化?",        "调整或更换\n尾纤",                True),
        ("本端接收光口\n光衰减器衰耗过大?",  "减小衰减值或\n更换光衰减器",      True),
        ("对端站发送\n光功率过低?",          "调高对端输出功率\n或减小对端衰减值", True),
        ("线路衰耗\n过大?",                  "调整线路\n光纤性能",              True),
        ("门限配置正确?\n(输入光功率不足门限)", "修改门限设置\n(U系列已固化无需配)", False),
    ]
    q_ids = []; a_ids = []
    for i, (qtxt, atxt, _problem) in enumerate(checks):
        qy = Y0 + 60 + i * DY
        q = p.add_node(qtxt, STYLE_DECISION, x=QX, y=qy, w=180, h=75)
        a = p.add_node(atxt, STYLE_WARN if i==5 else STYLE_ACTION, x=AX, y=qy+5, w=200, h=65)
        q_ids.append(q); a_ids.append(a)

    # 原文步骤8: 上述排查后仍存在 -> 更换告警机盘 (高危, 命中换盘规则自动标红框)
    qy_rep = Y0 + 60 + len(checks) * DY
    a_rep = p.add_node("更换告警机盘", STYLE_ACTION, x=QX, y=qy_rep, w=180, h=60)
    qy_end = qy_rep + 95
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=QX-10, y=qy_end, w=200, h=75)
    # 已解决 -> 结束流程（光功率问题即根因, 告警已消除）
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=AX, y=qy_end+5, w=200, h=65)
    # 未解决 -> 返回光功率检查(两级返回: 深层页->入口页->调用方)
    first = _add_return_zone(p, [("pub_opwr", "光功率检查")])

    warn = p.add_node("重要警告\nOA/PA 等放大盘输入端\n禁止加衰减器\n(泵浦光反向放大特性\n会损毁机盘/衰减器/光纤)", STYLE_WARN, x=QX-260, y=Y0+60, w=230, h=95)

    p.add_edge(start, q_ids[0], src_side="bottom", tgt_side="top")
    for i, (_q, _a, problem_style) in enumerate(checks):
        # 极性修正(2026-08-21): 问题式提问「是(存在该问题)」->处理, 回检后「否」->下一项;
        # 此前误接为 否->处理/是->下一项, 与原文「如果有,清洁或更换」方向相反
        lbl_fix = "是" if problem_style else "否"
        lbl_pass = "否" if problem_style else "是"
        p.add_edge(q_ids[i], a_ids[i], label=lbl_fix, src_side="right", tgt_side="left")
        p.add_edge(a_ids[i], q_ids[i], src_side="top", tgt_side="right",
                   points=[(AX+100, Y0+60+i*DY-3), (QX+180, Y0+60+i*DY-3)])
        # 最后一项(门限)排查通过仍告警 -> 更换机盘; 其余 -> 下一判断
        tgt = a_rep if i+1 == len(checks) else q_ids[i+1]
        p.add_edge(q_ids[i], tgt, label=lbl_pass, src_side="bottom", tgt_side="top")
    # 更换机盘 -> 末尾判断
    p.add_edge(a_rep, q_end, src_side="bottom", tgt_side="top")
    # 未解决 -> 返回光功率检查; 已解决 -> 结束
    p.add_edge(q_end, first, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_end, end_ok, label="否,已解决", src_side="bottom", tgt_side="top")
    return p


def build_pub_high():
    p = Page("pub_high")
    p.add_title("公共子流程: 光功率过高 (IOP_HIGH/IOPM_HIGH) 处理", x=160, y=15, w=800)
    p.add_note("全文件唯一副本 | 由「公共-光功率检查」跳入 | 主要告警 源 p231\n排查完成后判断: 已解决->结束流程; 未解决->返回光功率检查, 再选调用方返回", x=120, y=55, w=920, h=36)

    QX = 270; AX = 630; Y0 = 110; DY = 110
    start = p.add_node("进入光功率过高子流程", STYLE_START, x=QX-30, y=Y0, w=260, h=40)

    # 第三元 problem_style 含义同 pub_low。
    # 2026-08-21 删除误从 pub_low 复制的「本端接收光口光衰减器衰耗过大?→减小衰减」项:
    # 原文 6.89 (p241) IOP_HIGH 无此步骤, 且光功率过高场景减小衰减会使输入更高(语义反向)。
    checks = [
        ("对端站发送\n光功率过大?",  "增加适量衰减调节\n使输入光功率恢复正常", True),
        ("门限配置正确?\n(输入光功率过高门限)", "修改门限设置\n(U系列已固化无需配置)", False),
    ]
    q_ids = []; a_ids = []
    for i, (qtxt, atxt, _problem) in enumerate(checks):
        qy = Y0 + 60 + i * DY
        q = p.add_node(qtxt, STYLE_DECISION, x=QX, y=qy, w=200, h=80)
        a = p.add_node(atxt, STYLE_WARN if i==1 else STYLE_ACTION, x=AX, y=qy+5, w=210, h=70)
        q_ids.append(q); a_ids.append(a)

    # 原文步骤4: 上述排查后仍存在 -> 更换告警机盘 (高危, 命中换盘规则自动标红框)
    qy_rep = Y0 + 60 + len(checks) * DY
    a_rep = p.add_node("更换告警机盘", STYLE_ACTION, x=QX, y=qy_rep, w=180, h=60)
    qy_end = qy_rep + 95
    q_end = p.add_node("上述排查后\n告警仍存在?", STYLE_DECISION, x=QX-10, y=qy_end, w=200, h=75)
    # 已解决 -> 结束流程（光功率问题即根因, 告警已消除）
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=AX, y=qy_end+5, w=200, h=65)
    # 未解决 -> 返回光功率检查(两级返回: 深层页->入口页->调用方)
    first = _add_return_zone(p, [("pub_opwr", "光功率检查")])

    warn = p.add_node("重要警告\nOA/PA 等放大盘输入端\n禁止加衰减器\n应改为调低对端发送功率", STYLE_WARN, x=QX-260, y=Y0+60, w=230, h=90)

    p.add_edge(start, q_ids[0], src_side="bottom", tgt_side="top")
    for i, (_q, _a, problem_style) in enumerate(checks):
        # 极性修正(2026-08-21): 同 pub_low, 问题式「是(存在该问题)」->处理; 门限正常式「否」->处理
        lbl_fix = "是" if problem_style else "否"
        lbl_pass = "否" if problem_style else "是"
        p.add_edge(q_ids[i], a_ids[i], label=lbl_fix, src_side="right", tgt_side="left")
        p.add_edge(a_ids[i], q_ids[i], src_side="top", tgt_side="right",
                   points=[(AX+105, Y0+60+i*DY-3), (QX+200, Y0+60+i*DY-3)])
        # 最后一项(门限)排查通过仍告警 -> 更换机盘; 其余 -> 下一判断
        tgt = a_rep if i+1 == len(checks) else q_ids[i+1]
        p.add_edge(q_ids[i], tgt, label=lbl_pass, src_side="bottom", tgt_side="top")
    # 更换机盘 -> 末尾判断
    p.add_edge(a_rep, q_end, src_side="bottom", tgt_side="top")
    # 未解决 -> 返回光功率检查; 已解决 -> 结束
    p.add_edge(q_end, first, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_end, end_ok, label="否,已解决", src_side="bottom", tgt_side="top")
    return p


def build_pub_linefault():
    """公共子流程: 线路故障排查 (现象1-5)。
    合并原 pub_fiber(现象1光纤中断) + pub_line_extra(现象2-5), 与附录D「线路中断」现象1-5一一对应。
    每个现象处理后判断告警是否消除, 已消除即结束; 未消除→下一现象; 全部排查完仍存在→返回区。
    """
    p = Page("pub_linefault")
    p.add_title("公共子流程: 线路故障排查", x=180, y=15, w=760)
    p.add_note("全文件唯一副本 | 承载附录D「线路中断」现象1-5\n"
               "现象1光纤中断->检查光纤/处理光缆 / 现象2光功率异常->跳光功率异常排查 / 现象3分合波盘FAIL->换单盘 / 现象4法兰盘->换法兰盘 / 现象5色散->调DCM\n"
               "每个现象处理后判断告警是否消除, 已消除即结束; 未消除->下一现象; 全部排查完仍存在->下方返回区选择调用方返回",
               x=100, y=52, w=1000, h=56)

    QX = 170; AX = 500; EX = 850; Y0 = 130; DY = 150
    start = p.add_node("进入子流程\n(已判定线路故障)", STYLE_START, x=150, y=Y0, w=240, h=40)

    # 现象1: 光纤中断 (PA盘ILS且EOSC盘RLOS) — 两节点: 检查整改 + 处理光缆
    q1 = p.add_node("现象1: PA盘ILS且EOSC盘RLOS?\n(光纤中断)", STYLE_DECISION, x=QX, y=Y0+70, w=200, h=80)
    a1 = p.add_node("检查光纤4项并整改\n(折弯≥40mm/接头接触良好/\n连接器清洁/光缆完好;\n不满足→清洁或更换光纤)", STYLE_ACTION, x=AX, y=Y0+70, w=230, h=75)
    a2 = p.add_node("处理光缆故障·抢修\n(定位断点/损耗点,\n必要时更换光缆)", STYLE_ACTION, x=AX, y=Y0+158, w=180, h=65)
    d1 = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=AX, y=Y0+228, w=180, h=60)

    # 现象2: 光功率异常 (跳 pub_lpwr)
    q2 = p.add_node("现象2: PA盘ILS,\nEOSC无RLOS?\n(光功率异常)", STYLE_DECISION, x=QX, y=Y0+70+2*DY, w=200, h=80)
    j2 = p.add_node("公共子流程: 线路-光功率异常排查", STYLE_JUMP, x=AX, y=Y0+80+2*DY, w=230, h=55, link="pub_lpwr")
    d2 = p.add_node("光功率排查后\n告警消除?", STYLE_DECISION, x=AX, y=Y0+160+2*DY, w=180, h=65)

    # 现象3: 分合波盘FAIL (就地更换)
    q3 = p.add_node("现象3: 分合波盘\n单盘故障告警 FAIL?", STYLE_DECISION, x=QX, y=Y0+70+3*DY, w=200, h=75)
    a3 = p.add_node("更换故障单盘", STYLE_ACTION, x=AX, y=Y0+85+3*DY, w=180, h=50)
    d3 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=AX, y=Y0+160+3*DY, w=180, h=65)

    # 现象4: 法兰盘损坏 (就地更换)
    q4 = p.add_node("现象4: 设备到ODF架\n法兰盘损坏?", STYLE_DECISION, x=QX, y=Y0+70+4*DY, w=200, h=75)
    a4 = p.add_node("更换故障法兰盘", STYLE_ACTION, x=AX, y=Y0+85+4*DY, w=180, h=50)
    d4 = p.add_node("更换后\n告警消除?", STYLE_DECISION, x=AX, y=Y0+160+4*DY, w=180, h=65)

    # 现象5: 色散补偿过大/过小 (调整DCM; 仍存在则更换DCM模块)
    q5 = p.add_node("现象5: 色散补偿\n过大/过小?\n(DCM配置与光缆长度不符)", STYLE_DECISION, x=QX, y=Y0+70+5*DY, w=200, h=85)
    a5 = p.add_node("核实光缆类型/长度\n调整DCM补偿距离\n与实际光缆长度吻合", STYLE_ACTION, x=AX, y=Y0+85+5*DY, w=200, h=70)
    d5 = p.add_node("调整后\n告警消除?", STYLE_DECISION, x=AX, y=Y0+160+5*DY, w=180, h=65)
    a5b = p.add_node("更换DCM模块", STYLE_ACTION, x=AX-10, y=Y0+235+5*DY, w=200, h=30)

    # 结束区: end_ok 最右列, 与 q_end 同高; 各 d "是"边右出->下行->入 end_ok 左沿
    EY = Y0 + 70 + 7*DY + 20
    q_end = p.add_node("所有现象排查后\n告警仍存在?", STYLE_DECISION, x=QX, y=EY, w=200, h=75)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=EX, y=EY, w=180, h=55)
    first = _add_return_zone(p, CALLERS.get("pub_linefault", []))

    # ---- 边 ----
    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, a2, src_side="bottom", tgt_side="top")
    p.add_edge(a2, d1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(d1, end_ok, label="是", src_side="right", tgt_side="left", points=[(850, Y0+258)])
    p.add_edge(d1, q2, label="否", anchors="exitX=0;exitY=0.5;entryX=1;entryY=0;")

    p.add_edge(q2, j2, label="是", src_side="right", tgt_side="left")
    p.add_edge(j2, d2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, q3, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(d2, end_ok, label="是", src_side="right", tgt_side="l_a")
    p.add_edge(d2, q3, label="否", anchors="exitX=0;exitY=0.5;entryX=1;entryY=0;")

    p.add_edge(q3, a3, label="是", src_side="right", tgt_side="left")
    p.add_edge(a3, d3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, q4, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(d3, end_ok, label="是", src_side="right", tgt_side="l_b")
    p.add_edge(d3, q4, label="否", anchors="exitX=0;exitY=0.5;entryX=1;entryY=0;")

    p.add_edge(q4, a4, label="是", src_side="right", tgt_side="left")
    p.add_edge(a4, d4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, q5, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(d4, end_ok, label="是", src_side="right", tgt_side="l_c")
    p.add_edge(d4, q5, label="否", anchors="exitX=0;exitY=0.5;entryX=1;entryY=0;")

    p.add_edge(q5, a5, label="是", src_side="right", tgt_side="left")
    p.add_edge(a5, d5, src_side="bottom", tgt_side="top")
    p.add_edge(q5, q_end, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(d5, end_ok, label="是", src_side="right", tgt_side="l_d")
    # d5 否 -> 更换DCM模块 -> 仍存在则进末尾兜底 (q_end 顶部入, 错开 q5 顶入锚点)
    p.add_edge(d5, a5b, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a5b, q_end, src_side="bottom", tgt_side="top", anchors="entryX=0.3;entryY=0;")

    # 末尾: 已消除->结束(同高右出直入 end_ok); 仍存在->返回区(左出 x=60 通道)
    p.add_edge(q_end, end_ok, label="否,已消除", anchors="exitX=1;exitY=0.5;entryX=0;entryY=1;")
    p.add_edge(q_end, first, label="是,仍存在", src_side="left", tgt_side="left", points=[(60, EY+38), (60, EY+160)])
    return p


def build_pub_lpwr():
    p = Page("pub_lpwr")
    p.add_title("公共子流程: 线路-光功率异常排查", x=200, y=15, w=760)
    p.add_note("全文件唯一副本 | 被 OTU_LOF 多波 / ODU_LOF 面板侧 引用\n对应附录D「线路中断」现象2: PA盘ILS, EOSC无RLOS 判定为光功率异常\n排查完成后判断: 已解决->结束; 未解决->下方返回区选择调用方返回", x=100, y=52, w=960, h=48)

    QX = 200; AX = 560; Y0 = 95; DY = 115
    start = p.add_node("进入子流程\n(已判定光功率异常)", STYLE_START, x=185, y=100, w=240, h=45)
    q1 = p.add_node("OSCAD与放大盘间\n尾纤有问题?", STYLE_DECISION, x=QX, y=Y0+65, w=210, h=80)
    a1 = p.add_node("清洁或更换\n尾纤", STYLE_ACTION, x=AX, y=Y0+70, w=210, h=70)
    q2 = p.add_node("监控信道光功率\n降低? (光缆衰减过大)", STYLE_DECISION, x=QX, y=Y0+65+DY, w=210, h=80)
    a2 = p.add_node("处理光缆故障·抢修\n(定位断点/损耗点,\n必要时更换光缆)", STYLE_ACTION, x=AX, y=Y0+70+DY, w=210, h=70)
    q3 = p.add_node("上游站点\n放大盘输入正常?", STYLE_DECISION, x=QX, y=Y0+65+2*DY, w=210, h=80)
    a3 = p.add_node("输入不变但输出过低\n-> 更换该站放大盘\n输入变低 -> 继续逆信号流\n往上游找故障点", STYLE_ACTION, x=AX, y=382.5, w=230, h=95)
    # [运维补充: 旧手工图页4] 合/分波盘比对 + 光功率恢复手段
    q4 = p.add_node("合/分波盘输入输出\n与历史比对正常?", STYLE_DECISION, x=QX, y=Y0+65+3*DY, w=210, h=80)
    a4 = p.add_node("清洁光口 / 换尾纤 / 调衰减器\n仍异常则更换合/分波盘【下站·高危】", STYLE_ACTION, x=AX, y=Y0+70+3*DY, w=230, h=75)
    a_rec = p.add_node("减少可调衰减器衰减值 /\n适当增大放大盘增益\n通知客户修复光路【网管】", STYLE_ACTION, x=QX, y=Y0+65+4*DY+15, w=210, h=85)
    q_end = p.add_node("排查后\n告警仍存在?", STYLE_DECISION, x=195, y=Y0+65+5*DY+35, w=220, h=80)
    # 已解决 -> 结束; 未解决 -> 返回区 (调用方返回节点)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=AX, y=Y0+70+5*DY+60, w=210, h=65)
    first = _add_return_zone(p, CALLERS.get("pub_lpwr", []))

    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, a1, label="是", src_side="right", tgt_side="left")
    p.add_edge(a1, q1, src_side="top", tgt_side="right", points=[(AX+105, Y0+65-3), (QX+210, Y0+65-3)])
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q2, a2, label="是", src_side="right", tgt_side="left")
    p.add_edge(a2, q2, src_side="top", tgt_side="right", points=[(AX+105, Y0+65+DY-3), (QX+210, Y0+65+DY-3)])
    p.add_edge(q2, q3, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q3, a3, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(a3, q3, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q3, q4, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q4, a4, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(a4, q4, anchors="exitX=0.5;exitY=0;entryX=1;entryY=0;")
    p.add_edge(q4, a_rec, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_rec, q_end, src_side="bottom", tgt_side="top")
    p.add_edge(q_end, end_ok, label="否,已消除", src_side="right", tgt_side="left")
    # 未解决 -> 返回区首节点 (经 x=100 左通道下行, 避开返回区 note)
    p.add_edge(q_end, first, label="是", src_side="bottom", tgt_side="top", points=[(100, 852)])
    return p


# ============================================================
# 公共-光路质量定位 (opthq) — 误码/性能劣化总入口光层根因深化
# ============================================================
def build_pub_opthq():
    p = Page("pub_opthq")
    p.add_title("公共子流程: 光路质量定位", x=200, y=15, w=760)
    p.add_note("被误码/性能劣化排查「光层根因?」分支引用 | 源: 误码/性能劣化排查-分层定位与分发\n"
               "逐盘检查光功率(发送端合波盘→接收端分波盘间所有经过机盘) -> 两端单盘硬环回定位(测毕解除环回) -> OPM 盘信噪比检查\n"
               "复位/更换单盘后走末尾回检(不再回环重问, 2026-08-21 修换盘死循环); 每环回检消除即返回调用方",
               x=100, y=52, w=960, h=60)

    QX = 180; AX = 560
    start = p.add_node("进入子流程\n(光路质量定位)", STYLE_START, x=QX+5, y=100, w=240, h=45)
    a1 = p.add_node("逐盘检查: 发送端合波盘→接收端分波盘间\n所有经过机盘的输入/输出光功率\n(异常→调 VOA/查衰耗)", STYLE_ACTION, x=QX-10, y=175, w=260, h=80)
    a2 = p.add_node("下站做两端\n单盘硬环回", STYLE_ACTION, x=QX-15, y=300, w=250, h=65)
    q2 = p.add_node("硬环回后\n误码正常?", STYLE_DECISION, x=QX+15, y=410, w=220, h=80)
    a4 = p.add_node("复位/更换单盘\n(完成后解除环回)", STYLE_ACTION, x=AX, y=415, w=200, h=60)
    # 环回定位测毕解除(2026-08-21 新增): 环回不解除业务持续中断
    a2r = p.add_node("解除单盘硬环回\n(恢复业务链路)", STYLE_ACTION, x=QX-15, y=530, w=250, h=60)
    a3 = p.add_node("下站检查两端\nOPM 盘信噪比", STYLE_ACTION, x=QX-15, y=620, w=250, h=65)
    q3 = p.add_node("信噪比\n正常?", STYLE_DECISION, x=QX+15, y=730, w=220, h=80)
    a5 = p.add_node("复位/更换单盘", STYLE_ACTION, x=AX, y=735, w=200, h=60)
    q_end = p.add_node("光路质量定位后\n误码消除?", STYLE_DECISION, x=QX+15, y=880, w=220, h=75)
    end_ok = p.add_node("误码消除\n返回调用方", STYLE_END_OK, x=AX, y=880, w=200, h=60)
    first = _add_return_zone(p, CALLERS.get("pub_opthq", []))

    p.add_edge(start, a1, src_side="bottom", tgt_side="top")
    p.add_edge(a1, a2, src_side="bottom", tgt_side="top")
    p.add_edge(a2, q2, src_side="bottom", tgt_side="top")
    # q2: 否(误码异常)->复位/更换单盘(右列, 完成后解除环回) -> 末尾回检(不再回环重问, 消除换盘死循环)
    p.add_edge(q2, a4, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(a4, q_end, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0.25;",
               points=[(AX+100, 505), (QX+280, 505), (QX+280, 899)])
    # 是(误码正常)->解除硬环回->检查信噪比
    p.add_edge(q2, a2r, label="是,正常", src_side="bottom", tgt_side="top")
    p.add_edge(a2r, a3, src_side="bottom", tgt_side="top")
    p.add_edge(a3, q3, src_side="bottom", tgt_side="top")
    # q3: 否(信噪比异常)->复位/更换单盘 -> 末尾回检(处置后回检, 不回环重问)
    p.add_edge(q3, a5, label="否,异常", src_side="right", tgt_side="left")
    p.add_edge(a5, q_end, anchors="exitX=0.5;exitY=1;entryX=0.8;entryY=0;",
               points=[(AX+100, 830), (QX+191, 830)])
    p.add_edge(q3, q_end, label="是", src_side="bottom", tgt_side="top")
    # 末尾: 是->返回调用方; 否->返回区兜底
    p.add_edge(q_end, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_end, first, label="否,仍异常", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("pub_opwr", "公共-光功率检查", build_pub_opwr),
    ("pub_low", "公共-光功率过低 IOP_LOW", build_pub_low),
    ("pub_high", "公共-光功率过高 IOP_HIGH", build_pub_high),
    ("pub_lpwr", "公共-线路-光功率异常排查", build_pub_lpwr),
    ("pub_linefault", "公共-线路故障排查", build_pub_linefault),
    ("pub_opthq", "公共子流程: 光路质量定位", build_pub_opthq),
]
INDEX_ENTRIES = [
    ('公共: 光功率检查\n被 LINK_DOWN / OTU_LOF 引用', "pub_opwr", "right"),
    ('公共: 光功率过低 IOP_LOW\n被「公共-光功率检查」引用', "pub_low", "right"),
    ('公共: 光功率过高 IOP_HIGH\n被「公共-光功率检查」引用', "pub_high", "right"),
    ('公共: 线路-光功率异常排查\n被 OTU_LOF / ODU_LOF 引用', "pub_lpwr", "right"),
    ('公共: 线路故障排查\n现象1-5(光纤中断/光功率/\n分合波/法兰盘/色散)', "pub_linefault", "right"),
    ('公共: 光路质量定位\n被误码/性能劣化排查引用', "pub_opthq", "right"),
]
