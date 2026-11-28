# -*- coding: utf-8 -*-
"""
flows/gfp_lfd.py — GFP_LFD 告警(GFP 层帧定界丢失, Loss of Frame Delimiter)处理流程。
源: 02-告警处理/GFP_LFD.md (章节 6.84, p234)。

GFP_LFD: 对端支路盘将以太网业务以 GFP-F 方式映射到 OTN 信号, 本端检测不到 GFP 帧头即上报,
意味着故障点在 GFP 成帧之后(对端支路盘与本端支路盘之间的路径), 紧急告警, 业务中断。
常由上游线路故障引起(本端线路盘出现光接口/OTU/SM/FEC/ODU/PM 等劣化告警, 致支路盘收不到 GFP 帧)。

原文处理步骤(5 步):
  1. 进入网管定位产生 GFP_LFD 的网元/机盘/定位信息(哪个支路盘的哪路业务)
  2. 检查告警机盘对应线路盘是否有表6-1 所示告警(光接口 IOP_LOW/HIGH、OTUk_AIS/LOF/LOM/SSF、
     SM_BIP8_SD/BDI/BEI_SD/TIM、FEC_C_SD/D_SD、ODUk_AIS/OCI/LCK/LOF、PM_AIS/OCI/LCK/SSF/TIM/BIP8_SD);
     有 -> 参照对应告警处理, 确认 GFP_LFD 消除; 无 -> 下一步
  3. 用光纤环回本端线路盘光接口: 消除(本端无故障, 排查对端支路盘/交叉盘/线路盘);
     未消除(本端故障, 排查本端支路盘/交叉盘/线路盘) -> 下一步
  4. 故障端多条业务均出现问题 -> 交叉盘/线路盘问题, 依次更换; 仅某支路盘业务出现问题 -> 更换支路盘
  5. 仍存在 -> 联系烽火通信售后维护工程师

步骤2 引用 6 层线路故障告警(规则2: 引用必须展开), 拆为两页面(参照 loc.py):
  - glfd_main 定位 -> 查表6-1 告警(跳线路故障告警排查子流程, 回检) -> 光纤环回定位本端/对端
              -> 故障端多条/仅某支路盘分流换盘 -> 判消除, 仍存在联系售后
  - glfd_line 逐层排查表6-1 线路故障告警: 光接口 -> OTUk -> SM -> FEC -> ODU -> PM;
              有独立流程图的点击跳转(光接口复用 pub_opwr; OTUk 进 OTU_LOF; SM 进 SM_BDI;
              FEC_C_SD/D_SD 进 FEC_D_SD; ODU 进 ODU_LOF); PM_AIS/OCI/LCK/SSF/TIM 暂无流程页(待补), PM_BIP8_SD 已有流程;
              每层判 GFP_LFD 消除, 全部未消除返回主流程
key 前缀 glfd(主流程 glfd_main)。光功率测量步骤复用公共子流程 pub_opwr。

[运维补充: 旧手工图 OTN-业务中断-故障处理流程-new.drawio 页17 GFP_LOF] 融入两段(B08 原文 6.84 无, 已核对):
  - 配置比对: 两端业务配置逐项比对(GFP-F/T 统一·FCS 开关·VCG 时隙/VC 标签), 线路告警排查未消除时先排除配置不一致
  - 对端客户侧物理链路: 环回判本端无故障后, 先排查对端客户侧(测光功率/换尾纤·SFP·网线/交换机端口速率·双工)再转设备侧换盘
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_glfd_main():
    p = Page("glfd_main")
    p.return_node = (-330, 1440)
    p.add_title("GFP_LFD 告警处理 - 主流程", x=-830, y=20, w=660)
    p.add_note("GFP 层帧定界丢失(GFP-F 映射时本端检测不到 GFP 帧头), 紧急告警, 业务中断 | 源: 02-告警处理/GFP_LFD.md p234 (章节 6.84)\n"
               "常由上游线路故障引起: 定位 -> 查线路盘表6-1 告警(跳线路排查) -> 配置比对[运维补充] -> 光纤环回定位本端/对端 ->\n"
               "对端客户侧物理链路排查[运维补充] -> 多条/仅某支路盘分流换盘 -> 判消除, 仍存在联系售后",
               x=-970, y=57, w=940, h=60)

    CX = 430
    start  = p.add_node("收到 GFP_LFD 告警\n(GFP层帧定界丢失, 业务中断)", STYLE_START, x=-780, y=125, w=260, h=55)
    s1     = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息\n(定位哪个支路盘的哪路业务)", STYLE_ACTION, x=-790, y=205, w=280, h=70)

    # 步骤2: 检查对应线路盘是否有表6-1 所示告警
    q_line = p.add_node("告警机盘对应线路盘\n是否有表6-1 所示告警?", STYLE_DECISION, x=-780, y=305, w=260, h=90)
    j_line = p.add_node("子流程: 线路故障告警排查\n(光接口/OTUk/SM/FEC/ODU/PM 逐层)", STYLE_JUMP, x=-790, y=440, w=280, h=55)
    q_done2 = p.add_node("线路故障告警排查后\nGFP_LFD 告警消除?", STYLE_DECISION, x=-780, y=540, w=260, h=80)

    # [运维补充: 旧手工图页17 第二步] 两端业务配置逐项比对(线路告警排查未消除时, 先排除配置不一致)
    q_cfg = p.add_node("两端业务配置逐项比对\n(GFP-F/T 统一·FCS 开关·\nVCG 时隙/VC 标签) 一致?", STYLE_DECISION, x=-780, y=660, w=260, h=95)
    a_fixcfg = p.add_node("修正不一致的配置项\n(统一封装模式/FCS/时隙)", STYLE_ACTION, x=-450, y=668, w=250, h=65)
    q_cfgok = p.add_node("修正后\nGFP_LFD 消除?", STYLE_DECISION, x=-450, y=775, w=220, h=70)

    # 步骤3: 用光纤环回本端线路盘光接口
    a_loop = p.add_node("用光纤环回\n本端线路盘光接口", STYLE_ACTION, x=-775, y=905, w=250, h=65)
    q_loop = p.add_node("环回后\n告警是否消除?", STYLE_DECISION, x=-780, y=1000, w=260, h=90)
    a_remote = p.add_node("本端设备无故障\n需排查对端支路盘/交叉盘/线路盘", STYLE_ACTION, x=-460, y=1010, w=250, h=70)
    a_local  = p.add_node("本端设备故障\n需排查本端支路盘/交叉盘/线路盘", STYLE_ACTION, x=-1140,  y=1010, w=250, h=70)

    # [运维补充: 旧手工图页17 第四步] 对端客户侧物理链路排查(环回判本端无故障 -> 先排对端客户侧物理链路, 左列)
    a_clnt = p.add_node("排查对端客户侧物理链路\n测光功率/换尾纤·SFP·网线\n核查对接交换机端口速率·双工", STYLE_ACTION, x=-1140, y=1270, w=250, h=80)
    q_clnt = p.add_node("排查后\nGFP_LFD 消除?", STYLE_DECISION, x=-1110, y=1380, w=220, h=70)

    # 步骤4: 故障端多条业务/仅某支路盘分流换盘
    q_multi = p.add_node("故障端本站多条业务出现问题\n还是仅某支路盘业务出现问题?", STYLE_DECISION, x=-780, y=1150, w=260, h=95)
    a_cross = p.add_node("一般是交叉盘/线路盘问题\n依次更换交叉盘、线路盘", STYLE_ACTION, x=-420, y=1165, w=240, h=70)
    a_trib  = p.add_node("一般是支路盘问题\n更换支路盘", STYLE_ACTION, x=-1140,  y=1162.5, w=250, h=70)

    # 步骤5: 处理后判消除
    q_done5 = p.add_node("处理后\nGFP_LFD 告警仍存在?", STYLE_DECISION, x=-780, y=1290, w=260, h=80)
    end_ok  = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=-100, y=1220, w=180, h=60)
    end_b   = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=-745, y=1560, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_line, src_side="bottom", tgt_side="top")

    # q_line: 是(下出)->j_line; 否(左出)->绕左侧通道 x=-880 直下到 q_cfg 左侧(跳过 j_line/q_done2)
    p.add_edge(q_line, j_line, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_line, q_cfg, label="否", src_side="left", tgt_side="left", points=[(-880, 350), (-880, 707)])
    p.add_edge(j_line, q_done2, src_side="bottom", tgt_side="top")
    # q_done2: 是(右出)->end_ok 顶部(经 end_ok 中线 x=-10 下落); 否(下出)->q_cfg 配置比对
    p.add_edge(q_done2, end_ok, label="是", src_side="right", tgt_side="top", points=[(-10, 580)])
    p.add_edge(q_done2, q_cfg, label="否", src_side="bottom", tgt_side="top")

    # q_cfg: 一致(下出)->a_loop 环回; 不一致(右出)->a_fixcfg 修正 -> 判消除
    p.add_edge(q_cfg, a_loop, label="一致", src_side="bottom", tgt_side="top")
    p.add_edge(q_cfg, a_fixcfg, label="不一致", src_side="right", tgt_side="left")
    p.add_edge(a_fixcfg, q_cfgok, src_side="bottom", tgt_side="top")
    # q_cfgok: 是(右出绕上)->end_ok 左沿错位入(l_a); 否(左出绕下)->a_loop 右侧(继续环回定位)
    p.add_edge(q_cfgok, end_ok, label="是", src_side="right", tgt_side="l_a", points=[(-135, 810)])
    p.add_edge(q_cfgok, a_loop, label="否", src_side="left", tgt_side="right", points=[(-500, 810), (-500, 937)])

    p.add_edge(a_loop, q_loop, src_side="bottom", tgt_side="top")
    # q_loop: 消除(右出)->a_remote; 未消除(左出)->a_local
    p.add_edge(q_loop, a_remote, label="消除", src_side="right", tgt_side="left")
    p.add_edge(q_loop, a_local, label="未消除", src_side="left", tgt_side="right")
    # a_remote -> 客户侧物理链路排查: 经 q_multi 与 q_done5 之间横向间隙(y=1262)汇入左列 a_clnt 顶部
    p.add_edge(a_remote, a_clnt, src_side="bottom", tgt_side="top", points=[(-460, 1080), (-460, 1262), (-1015, 1262)])
    p.add_edge(a_clnt, q_clnt, src_side="bottom", tgt_side="top")
    # a_local 经节点下方间隙汇入 q_multi 左上
    p.add_edge(a_local, q_multi, anchors="exitX=0.5;exitY=1;entryX=0;entryY=0;")

    # q_multi: 多条业务(右出)->a_cross; 仅某支路盘(左出)->a_trib
    p.add_edge(q_multi, a_cross, label="多条业务", src_side="right", tgt_side="left")
    p.add_edge(q_multi, a_trib, label="仅某支路盘", src_side="left", tgt_side="right")
    # a_cross/a_trib -> q_done5: a_cross 经节点下方间隙(y=1275)汇入 q_done5 顶部(让出右侧给 end_ok 出边);
    #                          a_trib 经节点下方(y=1290)汇入 q_done5 左侧
    p.add_edge(a_cross, q_done5, src_side="bottom", tgt_side="top", points=[(-300, 1275), (-650, 1275)])
    p.add_edge(a_trib, q_done5, src_side="bottom", tgt_side="left", points=[(-850, 1232.5), (-850, 1330)])

    # q_clnt: 是(下出绕底横通道 y=1490)->end_ok 底部; 否(右出绕上 x=-870)->q_multi 左下错位入
    p.add_edge(q_clnt, end_ok, label="是", src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=1;",
               points=[(-1000, 1490), (-10, 1490)])
    p.add_edge(q_clnt, q_multi, label="否", src_side="right", tgt_side="l_d",
               points=[(-870, 1415), (-870, 1226)], label_pos=0.8)

    # q_done5: 否(右出)->end_ok 底部(经 x=-35 上行, 与 q_clnt 通道错开); 是(下出)->end_b(步骤5 售后)
    p.add_edge(q_done5, end_ok, label="否", src_side="right", anchors="exitX=1;exitY=0.5;entryX=0.75;entryY=1;", points=[(-35, 1330)])
    p.add_edge(q_done5, end_b, label="是", src_side="bottom", tgt_side="top")
    return p


def build_glfd_line():
    p = Page("glfd_line")
    p.add_title("GFP_LFD - 线路故障告警排查", x=200, y=15, w=720)
    p.add_note("子流程: GFP_LFD 步骤2 - 检查告警机盘对应线路盘是否有表6-1 所示告警, 逐层排查并参照对应告警处理 | 源: 02-告警处理/GFP_LFD.md p234\n"
               "光接口(IOP_LOW/HIGH) -> OTUk -> SM -> FEC -> ODU -> PM; 各层均有独立流程图(点击跳转, PM 维护信号经 PM_SSF 分流);\n"
               "每层判 GFP_LFD 是否消除, 全部未消除返回主流程(继续光纤环回定位/换盘/售后)",
               x=90, y=52, w=900, h=48)

    CX = 360
    start = p.add_node("进入子流程\n(线路故障告警排查)", STYLE_START, x=240, y=120, w=240, h=45)

    # ---- 6 层线路故障告警排查链: 跳转/动作 -> 判断 GFP_LFD 消除? ----
    # 1. 光接口: IOP_LOW/IOP_HIGH (测光功率过低/过高) -> 复用公共子流程 pub_opwr
    j_opwr = p.add_node("排查光接口告警\nIOP_LOW / IOP_HIGH\n(测输入光功率过低/过高)",
                        STYLE_JUMP, x=CX-140, y=190, w=280, h=60, link="pub_opwr")
    q1 = p.add_node("处理后\nGFP_LFD 消除?", STYLE_DECISION, x=CX-110, y=260, w=220, h=70)

    # 2. OTUk 层: AIS/LOF/LOM/SSF (均有独立流程图, 进入 OTU_LOF)
    j_otuk = p.add_node("排查 OTUk 层告警\nOTUk_AIS/LOF/LOM/SSF\n(均有流程, 进入 OTU_LOF)",
                        STYLE_JUMP, x=CX-140, y=350, w=280, h=60, link="otu_main")
    q2 = p.add_node("处理后\nGFP_LFD 消除?", STYLE_DECISION, x=CX-110, y=420, w=220, h=70)

    # 3. SM 层: BDI/TIM/BIP8_SD/BEI_SD 均有流程 (代表性入口 SM_BDI)
    j_sm = p.add_node("排查 SM 层告警\nSM_BDI/SM_TIM/SM_BIP8_SD/SM_BEI_SD\n(均有流程, 进入 SM_BDI)",
                      STYLE_JUMP, x=CX-140, y=510, w=280, h=60, link="smbdi_main")
    q3 = p.add_node("处理后\nGFP_LFD 消除?", STYLE_DECISION, x=CX-110, y=580, w=220, h=70)

    # 4. FEC 层: FEC_C_SD/D_SD (均有独立流程图, 进入 FEC_D_SD)
    j_fec = p.add_node("排查 FEC 层告警\nFEC_C_SD / FEC_D_SD\n(均有流程, 进入 FEC_D_SD)",
                       STYLE_JUMP, x=CX-140, y=670, w=280, h=60, link="fecdsd_main")
    q4 = p.add_node("处理后\nGFP_LFD 消除?", STYLE_DECISION, x=CX-110, y=740, w=220, h=70)

    # 5. ODU 层: AIS/OCI/LCK/LOF (均有独立流程图, 进入 ODU_LOF)
    j_odu = p.add_node("排查 ODU 层告警\nODUk_AIS/OCI/LCK/LOF\n(均有流程, 进入 ODU_LOF)",
                       STYLE_JUMP, x=CX-140, y=830, w=280, h=60, link="odu_main")
    q5 = p.add_node("处理后\nGFP_LFD 消除?", STYLE_DECISION, x=CX-110, y=900, w=220, h=70)

    # 6. PM 层: PM_BIP8_SD/维护信号族均有流程 (维护信号代表性入口 PM_SSF, 层内互挂; 2026-08-21 补页)
    a_pm = p.add_node("排查 PM 层告警\nPM_BIP8_SD + PM_AIS/OCI/LCK/SSF/TIM\n(均有流程, 维护信号进 PM_SSF 分流)",
                      STYLE_JUMP, x=CX-140, y=990, w=280, h=60, link="pmssf_main")
    q6 = p.add_node("处理后\nGFP_LFD 消除?", STYLE_DECISION, x=CX-110, y=1060, w=220, h=70)

    # ---- 终止节点 ----
    # end_ok 下沉至末项判断之下, 使 q1~q6 的"是"汇入横线均在其上方 (end_ok y[1105,1165])
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=710, y=590, w=190, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=CX-110, y=1150, w=220, h=55, link="glfd_main")

    # ---- 边 ----
    p.add_edge(start, j_opwr, src_side="bottom", tgt_side="top")
    # 否(仍存在)链: 每个判断 -> 下一跳转/动作
    p.add_edge(j_opwr, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j_otuk, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_otuk, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, j_sm, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_sm, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, j_fec, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_fec, q4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, j_odu, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_odu, q5, src_side="bottom", tgt_side="top")
    p.add_edge(q5, a_pm, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_pm, q6, src_side="bottom", tgt_side="top")
    # 末层仍存在 -> 返回主流程 (主流程继续光纤环回定位/换盘/售后)
    p.add_edge(q6, ret, label="否", src_side="bottom", tgt_side="top")

    # 是(消除)->告警消除: 6 条独立通道汇聚入 end_ok (end_ok y[1105,1165], center y=1135)
    # q1 -> end_ok 顶部(经 end_ok 中线 x=775 下落, 单 waypoint, 模式2 干净走法)
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="top")
    # q2~q6 -> end_ok 左侧错位(l_a/l_b/l_c/l_d/中), 通道 x 均 < 680(end_ok 左外), 避免共线与穿入
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="l_a")
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_b")
    p.add_edge(q4, end_ok, label="是", src_side="right", tgt_side="l_c")
    p.add_edge(q5, end_ok, label="是", src_side="right", tgt_side="l_d")
    p.add_edge(q6, end_ok, label="是", anchors="exitX=1;exitY=0.5;entryX=0;entryY=1;")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("glfd_main", "GFP_LFD-主流程", build_glfd_main),
    ("glfd_line", "GFP_LFD-线路故障告警排查", build_glfd_line),
]
INDEX_ENTRIES = [
    ('GFP_LFD 告警\n(2 子页面)', "glfd_main", "left"),
]
