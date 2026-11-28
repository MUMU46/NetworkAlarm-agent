# -*- coding: utf-8 -*-
"""
flows/protect.py — 保护倒换异常排查(症状驱动)处理流程。

第 4 个症状驱动诊断入口(与业务中断/光路中断/误码性能劣化同级)。
场景: 配置了保护(OLP/ODUk 1+1/OMSP/OCP路由/OCP波长)的业务发生中断, 或出现
W_TO_P/P_TO_W/SWR/SW_FAIL/OSW_FAIL/K1K2_MISMATCH 等倒换告警 —— 保护未生效或倒换失败。

双源标注:
  - 「该告警是否应触发倒换」判断依据 [附录B 保护倒换触发条件/告警]
  - 排查步骤骨架 [运维补充: 旧手工图页12-16](B08 无保护排查处理流程, 附录B 仅触发条件表)

6 个页面:
  protect_main   总入口: 确认保护类型/终端点 -> 先抢通(人工倒换) -> 按保护类型分发
  protect_olp    OLP保护排查(线性光保护, 光开关/K1K2/OSC连纤/版本/换盘)
  protect_oduk   ODUk 1+1保护排查(SNCP触发方式/主控保护组/模拟中断触发/外环定位/支路盘复位)
  protect_omsp   OMSP保护排查(光复用段保护, 波道数关泵/备用通道光功率/OA·OTU·OSCAD硬件)
  protect_ocpr   OCP路由保护排查(OTU激光器关断/ACT灯/AD采样/版本)
  protect_ocpw   OCP波长保护排查(备用激光器验连纤/备用光功率)

结构(2026-08-14 修复): 每页为串行排查链「检查动作 -> 判断 -> (处理 -> 回检 q_done) -> 下一步」,
无并列执行节点(原并列系布局误画, 旧图为串行); 每个处理动作后经「处理后业务恢复?」回检,
消除即结束, 仍存在继续下一步/售后。回检边: 处理节点右出 -> 竖线(各 x 错开) -> q_done 左沿
错位锚点(l_a/l_b/l_c/l_d) 或 顶部锚点, 水平段 y 各异避免共线。

数值红线: 流程图节点一律功能性描述(不写 -5/5dB/槽位06·07/波道数≤6 等数值),
具体数值在 SOP-保护倒换异常处理 §8 附录表 [运维补充: 旧手工图]。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP)


# ============================================================
# 页1: 保护倒换异常排查 - 总入口
# ============================================================
def build_protect_main():
    p = Page("protect_main")
    p.add_title("保护倒换异常排查 - 总入口", x=250, y=15, w=660)
    p.add_note("基于保护倒换异常现象的排查方法 | 源: 附录B(触发条件) + 旧手工图页12-16(排查步骤, B08无处理流程)\n"
               "现象: 配置保护的业务中断, 或 W_TO_P/P_TO_W/SWR/SW_FAIL/OSW_FAIL/K1K2_MISMATCH 倒换告警 | 心法: 先抢通(人工倒换), 再查配置/状态/连纤/版本/换盘",
               x=90, y=52, w=1000, h=48)

    CX = 420
    start = p.add_node("保护倒换异常现象\n(配置保护的业务中断 / 倒换告警 W_TO_P·P_TO_W·SWR·SW_FAIL·OSW_FAIL·K1K2)",
                       STYLE_START, x=CX-160, y=105, w=320, h=55)
    a_scope = p.add_node("确认保护类型与终端点\n(OLP/ODUk 1+1/OMSP/OCP路由/OCP波长, 保护A/B点)",
                         STYLE_ACTION, x=CX-140, y=180, w=280, h=55)

    # 先抢通后修复: 尝试人工倒换到备用
    a_save = p.add_node("先抢通后修复\n(对备用侧执行「人工倒换到备用」)", STYLE_ACTION, x=CX-140, y=255, w=280, h=55)
    q_sw = p.add_node("抢通后\n业务是否恢复?", STYLE_DECISION, x=CX-110, y=335, w=220, h=80)

    # 按保护类型分发(5 跳转网格; 首个为代表连边, 其余参考跳转)
    JX, JY, JW, JH, GAP = 80, 470, 250, 50, 14
    j_olp  = p.add_node("OLP 保护排查\n(线性光保护)", STYLE_JUMP, x=JX, y=JY, w=JW, h=JH, link="protect_olp")
    j_oduk = p.add_node("ODUk 1+1 保护排查\n(SNCP 触发方式)", STYLE_JUMP, x=JX+JW+GAP, y=JY, w=JW, h=JH, link="protect_oduk")
    j_omsp = p.add_node("OMSP 保护排查\n(光复用段保护)", STYLE_JUMP, x=JX+2*(JW+GAP), y=JY, w=JW, h=JH, link="protect_omsp")
    j_ocpr = p.add_node("OCP 路由保护排查", STYLE_JUMP, x=JX, y=JY+JH+GAP, w=JW, h=JH, link="protect_ocpr")
    j_ocpw = p.add_node("OCP 波长保护排查", STYLE_JUMP, x=JX+JW+GAP, y=JY+JH+GAP, w=JW, h=JH, link="protect_ocpw")
    a_tip = p.add_node("未恢复: 按保护类型进入对应子页逐项排查\n(各子页为终态: 业务恢复 / 联系售后)",
                       STYLE_ACTION, x=JX+2*(JW+GAP), y=JY+JH+GAP, w=JW, h=JH)

    end_ok = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=650, y=345, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, a_scope, src_side="bottom", tgt_side="top")
    p.add_edge(a_scope, a_save, src_side="bottom", tgt_side="top")
    p.add_edge(a_save, q_sw, src_side="bottom", tgt_side="top")
    # q_sw: 是(右出)->end_ok ; 否(下出)->按类型分发(代表 j_olp 连边, 其余参考跳转)
    p.add_edge(q_sw, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_sw, j_olp, label="否", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 页2: OLP 保护排查 [运维补充: 旧手工图页12] — 串行链+每步回检
# ============================================================
def build_protect_olp():
    p = Page("protect_olp")
    p.return_node = (850, 1490)
    p.add_title("OLP 保护排查", x=320, y=15, w=560)
    p.add_note("[运维补充: 旧手工图页12] OLP(线性光保护)业务中断排查 | 倒换告警判断依据 [附录B]\n"
               "串行链: 配置检查->光开关/是否倒换->人工倒换验证->K1/K2->连纤/OSC->版本->换盘, 每步处理后回检业务恢复?\n"
               "配置检查点(主备LOS门限/功率差门限/单双端/锁定到主用)具体数值见 SOP §8 附录表",
               x=90, y=50, w=1000, h=58)

    QX, AX = 60, 460
    Y = 115
    start   = p.add_node("进入本子流程\n(OLP 保护业务中断)", STYLE_START, x=160, y=110, w=240, h=45); Y += 55
    a_cfg   = p.add_node("保护配置检查【网管】\n(主备 LOS 门限/功率差门限/\n单双端一致/是否锁定到主用)", STYLE_ACTION, x=140, y=165, w=280, h=75); Y += 90
    q_cfg   = p.add_node("配置存在错误?", STYLE_DECISION, x=170, y=255, w=220, h=75); Y += 100
    a_fix   = p.add_node("修改相关配置\n(解除锁定/统一单双端/修正门限)", STYLE_ACTION, x=440, y=260, w=270, h=65)
    a_state = p.add_node("检查 A/B 站点 OLP 盘\n光开关状态与告警\n判断是否已倒换【网管】", STYLE_ACTION, x=140, y=355, w=280, h=75); Y += 90
    q_sw    = p.add_node("状态是否倒换?", STYLE_DECISION, x=170, y=445, w=220, h=75); Y += 100
    a_bp    = p.add_node("已倒换但业务仍中断:\n备用光功率问题, 转多波/单波\n业务故障处理", STYLE_ACTION, x=450, y=450, w=270, h=70)
    # [运维补充: 旧手工图页12] 主光劣化未触发倒换 -> 设置线路信号劣化门限后人工倒换
    q_main  = p.add_node("主光 RLOS/ILS/OTU 误码\n且参考光无告警?", STYLE_DECISION, x=170, y=535, w=220, h=75)
    a_setlim = p.add_node("设置线路信号劣化门限,\n人工倒换到备用【网管·高危】", STYLE_ACTION, x=450, y=540, w=270, h=60)
    a_man   = p.add_node("对 B 站点 OLP 盘执行\n「人工倒换到备用」命令【网管】", STYLE_ACTION, x=140, y=650, w=280, h=60); Y += 75
    q_man   = p.add_node("倒换后\n业务正常?", STYLE_DECISION, x=170, y=725, w=220, h=75); Y += 100
    a_k12   = p.add_node("检查保护组 K1/K2 字节\n分析故障原因", STYLE_ACTION, x=140, y=825, w=280, h=60); Y += 75
    q_k12   = p.add_node("K1/K2 存在异常?", STYLE_DECISION, x=170, y=900, w=220, h=75); Y += 100
    a_osc   = p.add_node("更换相关 OSC 单盘", STYLE_ACTION, x=465, y=Y-95, w=270, h=55)
    a_link  = p.add_node("检查连纤与 OSC 盘: 开、关 OSC 盘\n激光器观察 OLP 盘收光情况;\n检查 OSC 盘拨号开关第 7 位【网管+下站】", STYLE_ACTION, x=140, y=1000, w=280, h=85); Y += 100
    q_link  = p.add_node("连纤/拨号\n正常?", STYLE_DECISION, x=170, y=1100, w=220, h=75); Y += 100
    a_fixlink = p.add_node("修正 OLP 盘与 OSC 盘连纤\n将拨号开关第 7 位拨回 on", STYLE_ACTION, x=470, y=1105, w=270, h=65)
    a_ver   = p.add_node("检查现网 OLP 盘和 OSC 盘\n软件版本【网管】", STYLE_ACTION, x=140, y=1200, w=280, h=60); Y += 75
    q_ver   = p.add_node("版本正常?", STYLE_DECISION, x=170, y=1275, w=220, h=75); Y += 100
    a_up    = p.add_node("升级单盘软件", STYLE_ACTION, x=465, y=Y-95, w=270, h=55)
    a_chg   = p.add_node("更换 B 站点 / A 站点\n的 OLP 盘【下站】", STYLE_ACTION, x=140, y=1375, w=280, h=60); Y += 80
    q_done  = p.add_node("处理后\n业务恢复?", STYLE_DECISION, x=780, y=795, w=220, h=75)
    end_ok  = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=940, y=1035, w=190, h=60)
    end_b   = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=920, y=635, w=230, h=60)

    p.add_edge(start, a_cfg, src_side="bottom", tgt_side="top")
    p.add_edge(a_cfg, q_cfg, src_side="bottom", tgt_side="top")
    p.add_edge(q_cfg, a_fix, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_cfg, a_state, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_state, q_sw, src_side="bottom", tgt_side="top")
    p.add_edge(q_sw, a_bp, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_sw, q_main, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_main, a_setlim, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_main, a_man, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_setlim, q_done, src_side="right", tgt_side="l_c")
    p.add_edge(a_man, q_man, src_side="bottom", tgt_side="top")
    p.add_edge(q_man, end_ok, label="是", src_side="left", tgt_side="bottom", points=[(70, 763), (70, 1275), (1035, 1275)], label_pos=0.15)
    p.add_edge(q_man, a_k12, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_k12, q_k12, src_side="bottom", tgt_side="top")
    p.add_edge(q_k12, a_osc, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_k12, a_link, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_link, q_link, src_side="bottom", tgt_side="top")
    p.add_edge(q_link, a_fixlink, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_link, a_ver, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_ver, q_ver, src_side="bottom", tgt_side="top")
    p.add_edge(q_ver, a_up, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_ver, a_chg, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_chg, q_done, src_side="bottom", tgt_side="bottom", points=[(280, 1560), (800, 1560), (800, 870)])

    # 各处理 -> q_done 回检: 右出 -> 竖线(各 x 错开) -> q_done 左沿错位锚点(水平段 y 各异)
    p.add_edge(a_fix, q_done, src_side="right", tgt_side="l_a")
    p.add_edge(a_bp, q_done, src_side="right", tgt_side="l_b")
    p.add_edge(a_osc, q_done, src_side="right", tgt_side="left")
    p.add_edge(a_fixlink, q_done, src_side="right", tgt_side="l_d")
    p.add_edge(a_up, q_done, anchors="exitX=1;exitY=0.5;entryX=0.336;entryY=0.853;")

    p.add_edge(q_done, end_ok, label="是", anchors="exitX=1;exitY=1;entryX=0.5;entryY=0;")
    p.add_edge(q_done, end_b, label="否", anchors="exitX=1;exitY=0;entryX=0.5;entryY=1;")
    return p


# ============================================================
# 页3: ODUk 1+1 保护排查 [运维补充: 旧手工图页13]
# ============================================================
def build_protect_oduk():
    p = Page("protect_oduk")
    p.return_node = (850, 1260)
    p.add_title("ODUk 1+1 保护排查", x=300, y=15, w=600)
    p.add_note("[运维补充: 旧手工图页13] ODUk 1+1(电交叉双发选收)业务中断排查 | 倒换告警判断依据 [附录B ODUk SNCP I/N/S]\n"
               "串行链: SWR/SW_FAIL->主控保护组->模拟中断触发->SM_TTI->外环定位->换单盘->支路/交叉侧, 每步处理后回检\n"
               "触发方式选择(SNCP/N 监视条件等)具体规则见 SOP §8 附录表",
               x=90, y=50, w=1000, h=58)

    QX, AX = 60, 460
    Y = 115
    start  = p.add_node("进入本子流程\n(ODUk 1+1 保护业务中断)", STYLE_START, x=QX+20, y=Y, w=250, h=45); Y += 55
    a_alm  = p.add_node("检查倒换告警【网管】\n(SWR / SW_FAIL)", STYLE_ACTION, x=QX, y=Y, w=280, h=55); Y += 70
    q_alm  = p.add_node("无 SWR 告警, 或\n上报 SW_FAIL?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 90
    a_cfg  = p.add_node("检查源宿主控盘保护组状态/倒换状态/\n接收 APS 配置/是否锁定到主用【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=70); Y += 85
    q_cfg  = p.add_node("配置或状态异常?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 90
    a_fix  = p.add_node("排除保护组配置、\n业务配置错误", STYLE_ACTION, x=380, y=422.5, w=270, h=60)
    a_trig = p.add_node("关断激光器: 关闭中间站点线路盘\n激光器, 模拟线路中断触发倒换\n(中继站点过多 → 人工倒换)【网管·高危】", STYLE_ACTION, x=QX, y=Y, w=280, h=85); Y += 100
    a_tti  = p.add_node("检查业务配置中 OCH 电路 SM_TTI 值,\n与对端站点收方向对比【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=70); Y += 85
    q_tti  = p.add_node("SM_TTI 一致?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 90
    a_fixtti = p.add_node("修改不一致的\nSM_TTI 配置", STYLE_ACTION, x=370, y=700, w=270, h=55)
    a_ext  = p.add_node("倒换后等备用线路盘 LOS/LOF/OTU_AIS\n等线路层告警, 将备用线路对端线路盘\n外环: 告警消失=对端故障, 否则本端【下站】", STYLE_ACTION, x=QX, y=Y, w=280, h=90); Y += 105
    q_ext  = p.add_node("外环定位\n到故障端?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 90
    a_chg  = p.add_node("更换对应故障端\n线路盘【下站】", STYLE_ACTION, x=QX, y=Y, w=280, h=60); Y += 75
    q_chg  = p.add_node("换盘后\n业务恢复?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 95
    a_trib = p.add_node("支路/交叉侧: 查看支路盘业务配置是否正确;\n尝试远程硬复位支路盘; 主控盘主备切换;\n倒换期间对交叉盘逐一去激活/激活【网管·高危】", STYLE_ACTION, x=QX, y=Y, w=280, h=90); Y += 105
    q_done = p.add_node("处理后\n业务恢复?", STYLE_DECISION, x=680, y=795, w=220, h=75)
    end_ok = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=695, y=1000, w=190, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=930, y=1000, w=230, h=60)

    p.add_edge(start, a_alm, src_side="bottom", tgt_side="top")
    p.add_edge(a_alm, q_alm, src_side="bottom", tgt_side="top")
    # q_alm: 是(未倒换/倒换失败,下出)->主控保护组检查; 否(已倒换但中断,右出)->SM_TTI
    p.add_edge(q_alm, a_cfg, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_alm, a_tti, label="否", anchors="exitX=0;exitY=0.5;entryX=0;entryY=0.25;", points=[(40, 278), (40, 623)])
    p.add_edge(a_cfg, q_cfg, src_side="bottom", tgt_side="top")
    p.add_edge(q_cfg, a_fix, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_cfg, a_trig, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_trig, a_tti, src_side="bottom", tgt_side="top")
    p.add_edge(a_tti, q_tti, src_side="bottom", tgt_side="top")
    p.add_edge(q_tti, a_ext, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_tti, a_fixtti, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_ext, q_ext, src_side="bottom", tgt_side="top")
    # q_ext: 外环定位到故障端(本端/对端均更换对应盘, 单边无标签)
    p.add_edge(q_ext, a_chg, src_side="bottom", tgt_side="top")
    p.add_edge(a_chg, q_chg, src_side="bottom", tgt_side="top")
    # q_chg: 是(右出绕行)->end_ok ; 否(下出)->支路/交叉侧
    p.add_edge(q_chg, end_ok, label="是", src_side="left", tgt_side="bottom", points=[(40, 1088), (40, 1260), (790, 1260)])
    p.add_edge(q_chg, a_trib, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_trib, q_done, src_side="right", tgt_side="left")

    # 各处理 -> q_done 回检
    p.add_edge(a_fix, q_done, anchors="exitX=1;exitY=0.5;entryX=1;entryY=0;")
    p.add_edge(a_fixtti, q_done, anchors="exitX=1;exitY=0.5;entryX=0;entryY=0;")

    p.add_edge(q_done, end_ok, label="是", anchors="entryX=0.5;entryY=0;")
    p.add_edge(q_done, end_b, label="否", src_side="right", tgt_side="top")
    return p


# ============================================================
# 页4: OMSP 保护排查 [运维补充: 旧手工图页14]
# ============================================================
def build_protect_omsp():
    p = Page("protect_omsp")
    p.return_node = (920, 1310)
    p.add_title("OMSP 保护排查", x=320, y=15, w=560)
    p.add_note("[运维补充: 旧手工图页14] OMSP(光复用段保护)业务中断排查 | 倒换告警判断依据 [附录B]\n"
               "串行链: 配置(波道数关泵/光功率门限)->光开关->人工倒换->SM_TTI->关主用激光器验连纤->硬件告警->换 OMSP 盘, 每步回检\n"
               "配置数值(波道数≤6 开 LOS 关泵等)见 SOP §8 附录表",
               x=90, y=50, w=1000, h=58)

    QX, AX = 60, 460
    Y = 115
    start   = p.add_node("进入本子流程\n(OMSP 保护业务中断)", STYLE_START, x=QX+20, y=Y, w=240, h=45); Y += 55
    a_cfg   = p.add_node("保护配置检查【网管】\n(放大盘 LOS 关泵设置/OMSP 盘\n光功率门限设置)", STYLE_ACTION, x=QX, y=Y, w=280, h=75); Y += 90
    q_cfg   = p.add_node("配置存在错误?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_fix   = p.add_node("修改相关配置", STYLE_ACTION, x=390, y=272.5, w=270, h=50)
    a_state = p.add_node("检查源宿站点 OMSP 盘\n光开关状态与告警\n判断是否已倒换【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=75); Y += 90
    q_sw    = p.add_node("状态是否倒换?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_bp    = p.add_node("已倒换但业务仍中断:\n转备用通道光功率排查", STYLE_ACTION, x=390, y=457.5, w=270, h=60)
    a_man   = p.add_node("对 OMSP 盘执行\n「人工倒换到备用」命令【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=60); Y += 75
    a_tti   = p.add_node("检查 OCH 电路 SM_TTI 值\n与对端对比【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=60); Y += 75
    q_tti   = p.add_node("SM_TTI 一致?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_fixtti = p.add_node("修改不一致的\nSM_TTI 配置", STYLE_ACTION, x=390, y=710, w=270, h=55)
    a_laser = p.add_node("关断激光器: 关闭主用发端站点线路盘\n激光器, 检查收端站点收光功率\n(验证网元内连纤)【网管·高危】", STYLE_ACTION, x=QX, y=Y, w=280, h=85); Y += 100
    q_laser = p.add_node("连纤正常?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_fixlink = p.add_node("网元内连纤错误\n检查修改网元内连纤", STYLE_ACTION, x=390, y=907.5, w=270, h=60)
    a_hw    = p.add_node("检查 OA/OTU/OSCAD 盘 CARD_ABSENT·\nCOMFAIL·CARD_TCT 等硬件告警【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=70); Y += 85
    q_hw    = p.add_node("存在硬件告警?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_rep   = p.add_node("远程复位相关 OA/OTU/OSCAD 单盘\n仍异常则更换单盘【网管+下站·高危】", STYLE_ACTION, x=390, y=Y-95, w=270, h=65)
    a_chg   = p.add_node("更换收端站点和\n发端站点的 OMSP 盘【下站】", STYLE_ACTION, x=QX, y=Y, w=280, h=60); Y += 80
    q_done  = p.add_node("处理后\n业务恢复?", STYLE_DECISION, x=730, y=900, w=220, h=75)
    end_ok  = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=940, y=775, w=190, h=60)
    end_b   = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=920, y=1030, w=230, h=60)

    p.add_edge(start, a_cfg, src_side="bottom", tgt_side="top")
    p.add_edge(a_cfg, q_cfg, src_side="bottom", tgt_side="top")
    p.add_edge(q_cfg, a_fix, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_cfg, a_state, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_state, q_sw, src_side="bottom", tgt_side="top")
    p.add_edge(q_sw, a_bp, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_sw, a_man, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_man, a_tti, src_side="bottom", tgt_side="top")
    p.add_edge(a_tti, q_tti, src_side="bottom", tgt_side="top")
    p.add_edge(q_tti, a_laser, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_tti, a_fixtti, label="否", src_side="right", tgt_side="left")
    p.add_edge(a_laser, q_laser, src_side="bottom", tgt_side="top")
    p.add_edge(q_laser, a_fixlink, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_laser, a_hw, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_hw, q_hw, src_side="bottom", tgt_side="top")
    p.add_edge(q_hw, a_rep, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_hw, a_chg, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_chg, q_done, src_side="bottom", tgt_side="bottom", points=[(200, 1300), (840, 1300)])

    # 各处理 -> q_done 回检
    p.add_edge(a_fix, q_done, anchors="exitX=1;exitY=0.5;entryX=1;entryY=0;", points=[(910, 297.5), (910, 900)])
    p.add_edge(a_bp, q_done, src_side="right", tgt_side="top")
    # a_fixtti -> a_laser (旧手工图页14: SM_TTI 修改后仍执行关激光器验连纤, 不直跳回检)
    p.add_edge(a_fixtti, a_laser, src_side="left", tgt_side="right", points=[(365, 737), (365, 842)])
    # 注意: OMSP 的 a_fix→q_done 在下方"回检"段, 竖通道 x=910 避开 end_ok(x940)
    p.add_edge(a_fixlink, q_done, src_side="right", tgt_side="left")
    p.add_edge(a_rep, q_done, anchors="exitX=1;exitY=0.5;entryX=0;entryY=1;")

    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="bottom")
    p.add_edge(q_done, end_b, label="否", anchors="exitX=1;exitY=1;entryX=0.5;entryY=0;")
    return p


# ============================================================
# 页5: OCP 路由保护排查 [运维补充: 旧手工图页15]
# ============================================================
def build_protect_ocpr():
    p = Page("protect_ocpr")
    p.return_node = (920, 1645)
    p.add_title("OCP 路由保护排查", x=320, y=15, w=560)
    p.add_note("[运维补充: 旧手工图页15] OCP 路由保护业务中断排查 | 倒换告警判断依据 [附录B]\n"
               "串行链: 配置(OTU激光器关断/APR/LOS门限,错->改)->光开关->人工倒换->备用光功率/色散/信噪比->关备用激光器验连纤->ACT灯/AD->版本->换盘, 每步回检\n"
               "配置数值(APR 禁止/LOS 门限不建议收窄等)见 SOP §8 附录表",
               x=90, y=50, w=1000, h=58)

    QX, AX = 60, 460
    Y = 115
    start   = p.add_node("进入本子流程\n(OCP 路由保护业务中断)", STYLE_START, x=QX+20, y=Y, w=250, h=45); Y += 55
    a_cfg   = p.add_node("保护配置检查【网管】\n(OTU 激光器关断配置/放大盘\nAPR 设置/LOS 门限, 不建议收窄)", STYLE_ACTION, x=QX, y=Y, w=280, h=75); Y += 90
    # 配置错误判断+修改 (2026-08-30 二层复核补: 旧手工图页15「存在错误→修改相关配置」, 此前 13→14 直连)
    q_cfg   = p.add_node("配置存在错误?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_fix   = p.add_node("修改相关配置", STYLE_ACTION, x=390, y=297.5, w=270, h=50)
    a_state = p.add_node("检查 A/B 站点 OCP 盘\n光开关状态与告警\n判断是否已倒换【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=75); Y += 90
    q_sw    = p.add_node("状态是否倒换?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_single = p.add_node("已倒换: 倒换正常\n按单波故障处理\n(转光路中断排查)", STYLE_ACTION, x=380, y=527.5, w=270, h=70)
    a_man   = p.add_node("对 B 站点 OCP 盘执行\n「人工倒换到备用」命令【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=60); Y += 75
    q_man   = p.add_node("倒换后\n业务正常?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_bp    = p.add_node("检查备用光功率、色散、信噪比;\n检测备用通道端到端光功率, 逐段\n查看收发光功率找异常点【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=85); Y += 100
    q_bp    = p.add_node("备用通道\n正常?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_fixbp = p.add_node("逐段查看发光功率、收光功率\n找到异常点, 复位相关单盘", STYLE_ACTION, x=380, y=Y-95, w=270, h=65)
    a_link  = p.add_node("关断激光器: 关闭备用发端站点线路盘\n激光器, 检查收端站点收光功率;\n网元内连纤错误则修改【网管·高危】", STYLE_ACTION, x=QX, y=Y, w=280, h=85); Y += 100
    q_link  = p.add_node("连纤正常?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_fixlink = p.add_node("网元内连纤错误\n检查修改网元内连纤", STYLE_ACTION, x=380, y=1107.5, w=270, h=60)
    a_act   = p.add_node("检查 OCP 盘 ACT 灯, 硬复位;\n检查主备是否无光; 登录单盘检查\nAD 采样数据【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=80); Y += 95
    q_act   = p.add_node("处理后\n正常?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_ver   = p.add_node("检查软件版本【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=55); Y += 70
    q_ver   = p.add_node("版本正常?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_up    = p.add_node("升级单盘软件", STYLE_ACTION, x=380, y=1460, w=270, h=55)
    a_chg   = p.add_node("更换 B 站点 / A 站点\n的 OCP 盘【下站】", STYLE_ACTION, x=QX, y=Y, w=280, h=60); Y += 80
    q_done  = p.add_node("处理后\n业务恢复?", STYLE_DECISION, x=660, y=1295, w=220, h=75)
    end_ok  = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=810, y=1055, w=190, h=60)
    end_b   = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=810, y=1465, w=230, h=60)

    p.add_edge(start, a_cfg, src_side="bottom", tgt_side="top")
    p.add_edge(a_cfg, q_cfg, src_side="bottom", tgt_side="top")
    p.add_edge(q_cfg, a_fix, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_cfg, a_state, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_state, q_sw, src_side="bottom", tgt_side="top")
    p.add_edge(q_sw, a_single, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_sw, a_man, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_man, q_man, src_side="bottom", tgt_side="top")
    p.add_edge(q_man, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q_man, a_bp, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_bp, q_bp, src_side="bottom", tgt_side="top")
    p.add_edge(q_bp, a_fixbp, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_bp, a_link, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_link, q_link, src_side="bottom", tgt_side="top")
    p.add_edge(q_link, a_fixlink, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_link, a_act, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_act, q_act, src_side="bottom", tgt_side="top")
    p.add_edge(q_act, a_ver, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q_act, q_done, label="是", src_side="right", tgt_side="left")
    p.add_edge(a_ver, q_ver, src_side="bottom", tgt_side="top")
    p.add_edge(q_ver, a_up, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_ver, a_chg, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_chg, q_done, anchors="exitX=0.5;exitY=1;entryX=0.5;entryY=1;", points=[(200, 1645), (770, 1645)])

    # 各处理 -> q_done 回检
    p.add_edge(a_single, q_done, src_side="right", tgt_side="right", points=[(1030, 563), (1030, 1333)])
    p.add_edge(a_fixbp, q_done, src_side="right", tgt_side="top")
    p.add_edge(a_fix, q_done, anchors="exitX=1;exitY=0.5;entryX=0.25;entryY=0;", points=[(715, 322.5), (715, 1245)])
    p.add_edge(a_fixlink, q_done, anchors="exitX=1;exitY=0.5;entryX=0;entryY=0;")
    p.add_edge(a_up, q_done, src_side="right", tgt_side="l_d")

    p.add_edge(q_done, end_ok, label="是", anchors="exitX=1;exitY=0;entryX=0.5;entryY=1;")
    p.add_edge(q_done, end_b, label="否", anchors="exitX=1;exitY=1;entryX=0.5;entryY=0;")
    return p


# ============================================================
# 页6: OCP 波长保护排查 [运维补充: 旧手工图页16]
# ============================================================
def build_protect_ocpw():
    p = Page("protect_ocpw")
    p.return_node = (920, 1210)
    p.add_title("OCP 波长保护排查", x=320, y=15, w=560)
    p.add_note("[运维补充: 旧手工图页16] OCP 波长保护业务中断排查 | 倒换告警判断依据 [附录B]\n"
               "串行链: 配置(APR 禁止/LOS 门限)->光开关->人工倒换->备用通道光功率->关备用激光器验连纤->换盘, 每步回检\n"
               "配置数值(APR 禁止/LOS 门限不建议收窄等)见 SOP §8 附录表",
               x=90, y=50, w=1000, h=58)

    QX, AX = 60, 460
    Y = 115
    start   = p.add_node("进入本子流程\n(OCP 波长保护业务中断)", STYLE_START, x=QX+20, y=Y, w=250, h=45); Y += 55
    a_cfg   = p.add_node("保护配置检查【网管】\n(放大盘 APR 设置/LOS 门限,\n不建议收窄)", STYLE_ACTION, x=QX, y=Y, w=280, h=70); Y += 85
    q_cfg   = p.add_node("配置存在错误?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_fix   = p.add_node("修改相关配置", STYLE_ACTION, x=380, y=267.5, w=270, h=50)
    a_state = p.add_node("检查 A/B 站点 OCP 盘\n光开关状态与告警\n判断是否已倒换【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=75); Y += 90
    q_sw    = p.add_node("状态是否倒换?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_single = p.add_node("已倒换: 倒换正常\n按单波故障处理\n(转光路中断排查)", STYLE_ACTION, x=380, y=447.5, w=270, h=70)
    a_man   = p.add_node("对 B 站点 OCP 盘执行\n「人工倒换到备用」命令【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=60); Y += 75
    a_bp    = p.add_node("检测备用通道端到端光功率,\n排除备用通道光纤光衰过大;\n逐段查看收发光功率找异常点【网管】", STYLE_ACTION, x=QX, y=Y, w=280, h=85); Y += 100
    q_bp    = p.add_node("备用通道\n正常?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_fixbp = p.add_node("逐段查看发光功率、收光功率\n找到异常点, 复位相关单盘", STYLE_ACTION, x=380, y=Y-95, w=270, h=65)
    a_link  = p.add_node("关断激光器: 关闭备用发端站点线路盘\n激光器, 检查收端站点收光功率;\n网元内连纤错误则修改【网管·高危】", STYLE_ACTION, x=QX, y=Y, w=280, h=85); Y += 100
    q_link  = p.add_node("连纤正常?", STYLE_DECISION, x=QX+30, y=Y, w=220, h=75); Y += 100
    a_fixlink = p.add_node("网元内连纤错误\n检查修改网元内连纤", STYLE_ACTION, x=380, y=927.5, w=270, h=60)
    a_chg   = p.add_node("更换 B 站点 / A 站点\n的 OCP 盘【下站】", STYLE_ACTION, x=QX, y=Y, w=280, h=60); Y += 80
    q_done  = p.add_node("处理后\n业务恢复?", STYLE_DECISION, x=750, y=720, w=220, h=75)
    end_ok  = p.add_node("业务恢复\n处理结束", STYLE_END_OK, x=937.5, y=590, w=190, h=60)
    end_b   = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=917.5, y=880, w=230, h=60)

    p.add_edge(start, a_cfg, src_side="bottom", tgt_side="top")
    p.add_edge(a_cfg, q_cfg, src_side="bottom", tgt_side="top")
    p.add_edge(q_cfg, a_fix, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_cfg, a_state, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_state, q_sw, src_side="bottom", tgt_side="top")
    p.add_edge(q_sw, a_single, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_sw, a_man, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_man, a_bp, src_side="bottom", tgt_side="top")
    p.add_edge(a_bp, q_bp, src_side="bottom", tgt_side="top")
    p.add_edge(q_bp, a_fixbp, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_bp, a_link, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_link, q_link, src_side="bottom", tgt_side="top")
    p.add_edge(q_link, a_fixlink, label="否", src_side="right", tgt_side="left")
    p.add_edge(q_link, a_chg, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a_chg, q_done, src_side="bottom", tgt_side="bottom", points=[(200, 1150), (860, 1150)])

    # 各处理 -> q_done 回检
    p.add_edge(a_fix, q_done, src_side="right", tgt_side="top")
    p.add_edge(a_single, q_done, anchors="exitX=1;exitY=0.5;entryX=0;entryY=0;")
    p.add_edge(a_fixbp, q_done, src_side="right", tgt_side="left")
    p.add_edge(a_fixlink, q_done, anchors="exitX=1;exitY=0.5;entryX=0;entryY=1;")

    p.add_edge(q_done, end_ok, label="是", anchors="exitX=1;exitY=0;entryX=0.5;entryY=1;")
    p.add_edge(q_done, end_b, label="否", anchors="exitX=1;exitY=1;entryX=0.5;entryY=0;")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("protect_main", "保护倒换异常排查-总入口", build_protect_main),
    ("protect_olp", "保护倒换异常排查-OLP保护", build_protect_olp),
    ("protect_omsp", "保护倒换异常排查-OMSP保护", build_protect_omsp),
    ("protect_ocpr", "保护倒换异常排查-OCP路由保护", build_protect_ocpr),
    ("protect_ocpw", "保护倒换异常排查-OCP波长保护", build_protect_ocpw),
    ("protect_oduk", "保护倒换异常排查-ODUk1+1保护", build_protect_oduk),
]
INDEX_ENTRIES = [
    ('保护倒换异常排查\n(6 子页面)', "protect_main", "left"),
]
