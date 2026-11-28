# -*- coding: utf-8 -*-
"""
flows/cfg_mismatch.py — CFG_MISMATCH 告警(配置失配)处理流程。源: 02-告警处理/CFG_MISMATCH.md (章节 6.25, p170)。

CFG_MISMATCH 为配置失配告警: 机盘网管配置块参数配置错误时机盘上报, 影响为设备脱管+业务中断。
可按线路号定位故障机盘及槽位(如配置块ID 129 表示 FEC 编码类型配置错误)。
原文处理步骤为线性定位 + 中央控制盘判断 + 三项配置一致性检查(两列回检布局, 参照 link_down.py 的 build_ld_port),
故采用主流程 + 配置一致性检查子流程两页:
  主流程: 定位 -> 是否中央控制盘?(是->右侧 detour 同步主备中央控制盘配置, 参照 opu_plm.py 的 detour 几何)
          -> 两路汇入「配置一致性检查」子流程跳转 -> 判消除, 是->结束, 否->联系售后
  子流程: 依次检查 FEC 编码类型(配置块ID 129) / 业务类型(配置块ID 7/128) / 系统口与物理口时隙映射(配置块ID 7),
          不一致则修改并回检, 全部一致后判消除: 是->结束, 否->返回主流程
key 前缀 cfgm(cfgm_main / cfgm_check)。不引用公共页(无光功率测量步骤)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_cfgm_main():
    p = Page("cfgm_main")
    p.add_title("CFG_MISMATCH 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("配置失配告警(机盘网管配置块参数配置错误), 提示告警, 设备脱管+业务中断 | 源: 02-告警处理/CFG_MISMATCH.md p170\n"
               "定位 -> 中央控制盘判断(是则同步主备配置) -> 配置一致性检查子流程(FEC编码/业务类型/时隙) -> 判消除, 仍存在联系售后",
               x=120, y=50, w=920, h=36)

    CX = 430
    start = p.add_node("收到 CFG_MISMATCH 告警\n(配置失配, 设备脱管+业务中断)", STYLE_START, x=CX-140, y=85, w=280, h=55)
    s1 = p.add_node("进入网管查看告警\n确认产生告警的网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=165, w=280, h=55)

    # 步骤2: 是否中央控制盘(如 FONST 6000 CCU 盘) -> 是则右侧 detour 同步主备配置
    q_ccu = p.add_node("告警机盘是\n中央控制盘?\n(如 FONST 6000 CCU 盘)", STYLE_DECISION, x=CX-130, y=250, w=260, h=90)
    a_sync = p.add_node("同步主备\n中央控制盘配置", STYLE_ACTION, x=CX+190, y=263, w=240, h=65)

    # 步骤3-5: 配置一致性检查子流程(两路汇入: 非中央盘直下 + 同步后下行)
    j_check = p.add_node("子流程: 配置一致性检查\n(FEC编码类型+业务类型+时隙)", STYLE_JUMP, x=CX-140, y=414, w=280, h=50, link="cfgm_check")

    # 步骤6: 处理后告警消除? 是->结束; 否->联系售后
    q_done = p.add_node("配置检查后\n告警消除?", STYLE_DECISION, x=CX-130, y=499, w=260, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+200, y=514, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-95, y=629, w=190, h=60)

    # 原文提示
    warn = p.add_node("提示: 部分配置参数不匹配\n问题仅在网管上报\n(网管网管界面已改进)", STYLE_WARN, x=50, y=300, w=230, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_ccu, src_side="bottom", tgt_side="top")

    # q_ccu: 是(右出)->a_sync 同步配置; 否(下出)->直下 j_check
    p.add_edge(q_ccu, a_sync, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_ccu, j_check, label="否", src_side="bottom", tgt_side="top")
    # a_sync(右侧 detour) -> 下行入 j_check 右侧; 横线 y=485 在 j_check 顶(y=500)之上, 竖段沿右边沿入侧锚点, 不穿节点
    p.add_edge(a_sync, j_check, src_side="bottom", tgt_side="right")

    p.add_edge(j_check, q_done, src_side="bottom", tgt_side="top")
    # q_done: 是(右出)->end_ok; 否(下出)->end_bad
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_cfgm_check():
    p = Page("cfgm_check")
    p.return_node = (925, 734.5)
    p.add_title("配置一致性检查", x=250, y=15, w=640)
    p.add_note("子流程: 检查物理端口配置与机盘实际支持是否一致 (对应原文步骤3-5)\n"
               "FEC编码类型(配置块ID 129) -> 业务类型(配置块ID 7/128) -> 系统口与物理口时隙映射(配置块ID 7), 各判消除",
               x=140, y=52, w=880, h=36)

    CX = 420
    start = p.add_node("进入本子流程", STYLE_START, x=CX-90, y=85, w=180, h=40)

    # 步骤3: FEC 编码类型一致性
    q_fec = p.add_node("物理端口FEC编码类型\n与机盘实际支持一致?", STYLE_DECISION, x=CX-110, y=155, w=220, h=85)
    a_fec = p.add_node("修改FEC编码类型为一致\n(配置块ID 129)", STYLE_ACTION, x=CX+220, y=160, w=230, h=70)

    # 步骤4: 业务类型一致性
    q_st = p.add_node("物理端口业务类型\n与机盘实际支持一致?", STYLE_DECISION, x=CX-110, y=305, w=220, h=85)
    a_st = p.add_node("修改端口业务类型\n为一致(配置块ID 7/128)", STYLE_ACTION, x=CX+220, y=310, w=230, h=70)

    # 步骤5: 系统口与物理口时隙映射
    q_ts = p.add_node("系统口与物理口映射\n时隙配置正确?", STYLE_DECISION, x=CX-110, y=455, w=220, h=85)
    a_ts = p.add_node("重新配置时隙映射\n(配置块ID 7)", STYLE_ACTION, x=CX+220, y=460, w=230, h=70)

    # 末尾: 处理后告警消除? 是->结束; 否->返回主流程
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-110, y=605, w=220, h=85)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+220, y=615, w=180, h=60)
    ret = p.add_node("未消除\n返回主流程", STYLE_JUMP, x=CX-110, y=725, w=220, h=55, link="cfgm_main")

    # ---- 边 ----
    p.add_edge(start, q_fec, src_side="bottom", tgt_side="top")

    p.add_edge(q_fec, a_fec, label="不一致", src_side="right", tgt_side="left")
    p.add_edge(q_fec, q_st, label="一致", src_side="bottom", tgt_side="top")
    p.add_edge(a_fec, q_fec, src_side="top", tgt_side="right", points=[(CX+335, 140), (CX+110, 140)])

    p.add_edge(q_st, a_st, label="不一致", src_side="right", tgt_side="left")
    p.add_edge(q_st, q_ts, label="一致", src_side="bottom", tgt_side="top")
    p.add_edge(a_st, q_st, src_side="top", tgt_side="right", points=[(CX+335, 290), (CX+110, 290)])

    p.add_edge(q_ts, a_ts, label="不正确", src_side="right", tgt_side="left")
    p.add_edge(q_ts, q_done, label="正确", src_side="bottom", tgt_side="top")
    p.add_edge(a_ts, q_ts, src_side="top", tgt_side="right", points=[(CX+335, 440), (CX+110, 440)])

    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, ret, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("cfgm_main", "CFG_MISMATCH-主流程", build_cfgm_main),
    ("cfgm_check", "CFG_MISMATCH-配置一致性检查", build_cfgm_check),
]
INDEX_ENTRIES = [
    ('CFG_MISMATCH 告警\n(2 子页面)', "cfgm_main", "left"),
]
