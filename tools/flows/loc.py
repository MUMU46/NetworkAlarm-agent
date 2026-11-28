# -*- coding: utf-8 -*-
"""
flows/loc.py — LOC 告警(对端连接确认信号丢失, Loss of Connection)处理流程。
源: 02-告警处理/LOC.md (章节 6.104, p256)。

LOC 为 VC/VP 层 OAM 连接确认丢失告警(紧急): CV 帧使能时, 在 3.5 倍 CCM 帧发送周期内
未能收到对端发送的 CV 帧即产生。可能触发 Tunnel APS 保护倒换, 未配置则业务中断。
可能原因: 网络严重拥塞 / 承载业务的 PW 物理链路错连或线路故障。

原文处理步骤(5 步):
  1. 进入网管定位 VC 层 LOC 告警的网元/机盘/OAM_ID
  2. 解决网络严重拥塞: 适当增大 "CV 帧发送周期" 参数值; 仍存在 -> 步骤3
  3. 检查故障网元间线路是否存在问题(表6-4 线路故障告警: 光接口 IOP_LOW/HIGH、
     OTUk_AIS/LOF/LOM/SSF、SM_BIP8_SD/BDI/BEI_SD/TIM、FEC_C_SD/D_SD、
     ODUk_AIS/OCI/LCK/LOF、PM_AIS/OCI/LCK/SSF/TIM/BIP8_SD); 若有参考对应告警处理;
     仍存在 -> 步骤4
  4. 检查光纤/电缆是否错连; 若有重新连接光缆; 仍存在 -> 步骤5
  5. 联系烽火通信售后维护工程师

步骤3 引用 6 层线路故障告警(规则2: 引用必须展开), 故拆为两页面(参照 csf.py / fdi.py):
  - loc_main  定位 -> 增大 CV 帧发送周期(回检) -> 跳线路故障告警排查子流程(回检)
              -> 查光纤/电缆错连(回检) -> 仍存在联系售后
  - loc_line  逐层排查表6-4 线路故障告警: 光接口 -> OTUk -> SM -> FEC -> ODU -> PM;
              有独立流程图的点击跳转(光接口复用 pub_opwr; OTUk/ODU 进 LOF 主流程;
              SM 进 SM_BDI; FEC/SM_BIP8/PM_BIP8 及 PM 维护信号族均有独立流程图跳转(2026-08-21 补 PM 页);
              每层判 LOC 消除, 全部未消除返回主流程
key 前缀 loc(主流程 loc_main)。光功率测量步骤复用公共子流程 pub_opwr。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_loc_main():
    p = Page("loc_main")
    p.add_title("LOC 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("紧急告警 | 对端连接确认信号丢失(VC/VP 层 OAM, 规定周期内未收到对端 CV 帧), 业务中断 | 源: 02-告警处理/LOC.md p256\n"
               "定位 -> 增大 CV 帧发送周期缓解拥塞 -> 线路故障告警排查 -> 查光纤/电缆错连, 仍存在联系售后",
               x=90, y=52, w=960, h=52)

    CX = 430
    start = p.add_node("收到 LOC 告警\n(对端连接确认信号丢失\nVC/VP 层 OAM, 业务中断)",
                       STYLE_START, x=290, y=110, w=260, h=65)
    s1 = p.add_node("进入网管查看 VC 层 LOC 告警\n确认网元/机盘/OAM_ID 等信息",
                    STYLE_ACTION, x=280, y=200, w=280, h=55)

    # 步骤2: 解决网络严重拥塞(增大 CV 帧发送周期)
    a_congest = p.add_node("适当增大 'CV 帧发送周期'\n参数值\n(缓解网络严重拥塞)",
                           STYLE_ACTION, x=300, y=290, w=240, h=65)
    q_done2 = p.add_node("增大 CV 帧发送周期后\n告警消除?", STYLE_DECISION, x=290, y=390, w=260, h=75)

    # 步骤3: 跳线路故障告警排查子流程
    j_line = p.add_node("子流程: 线路故障告警排查\n(光接口/OTUk/SM/FEC/ODU/PM 逐层)",
                        STYLE_JUMP, x=280, y=500, w=280, h=55, link="loc_line")
    q_done3 = p.add_node("线路排查后\n告警消除?", STYLE_DECISION, x=290, y=590, w=260, h=75)

    # 步骤4: 检查光纤/电缆是否错连
    q_miswire = p.add_node("光纤或电缆\n是否错连?", STYLE_DECISION, x=290, y=700, w=260, h=90)
    a_rewire = p.add_node("重新连接光缆\n(按正确端口连接\n到下一跳网元端口)",
                          STYLE_ACTION, x=300, y=825, w=240, h=65)
    q_done4 = p.add_node("重新连接后\n告警消除?", STYLE_DECISION, x=290, y=925, w=260, h=75)

    # ---- 终止节点 ----
    # end_ok 右置: 接收 q_done2/q_done3/q_done4 三条"是" (分别入 顶/左/底, 三独立通道)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=710, y=597, w=170, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=325, y=1035, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, a_congest, src_side="bottom", tgt_side="top")
    p.add_edge(a_congest, q_done2, src_side="bottom", tgt_side="top")

    # q_done2: 是(右出)->end_ok 顶部(经 end_ok 中线 x=805 下落); 否(下出)->j_line
    p.add_edge(q_done2, end_ok, label="是", src_side="right", tgt_side="top", points=[(795, 427)])
    p.add_edge(q_done2, j_line, label="否", src_side="bottom", tgt_side="top")

    p.add_edge(j_line, q_done3, src_side="bottom", tgt_side="top")
    # q_done3: 是(右出)->end_ok 左侧(同高直入); 否(下出)->q_miswire
    p.add_edge(q_done3, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done3, q_miswire, label="否", src_side="bottom", tgt_side="top")

    # q_miswire: 有(下出)->a_rewire(主列直下); 无(左出)->绕左侧通道直下到 q_done4 左侧
    p.add_edge(q_miswire, a_rewire, label="有", src_side="bottom", tgt_side="top")
    p.add_edge(q_miswire, q_done4, label="无", src_side="left", tgt_side="left", points=[(260, 745), (260, 962)])
    # a_rewire(主列)->q_done4 直下
    p.add_edge(a_rewire, q_done4, src_side="bottom", tgt_side="top")

    # q_done4: 是(右出)->end_ok 底部(经 end_ok 中线 x=805 上行); 否(下出)->end_b(步骤5 售后)
    p.add_edge(q_done4, end_ok, label="是", src_side="right", tgt_side="bottom", points=[(795, 962)])
    p.add_edge(q_done4, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


def build_loc_line():
    p = Page("loc_line")
    p.add_title("LOC - 线路故障告警排查", x=200, y=15, w=720)
    p.add_note("子流程: LOC 步骤3 - 检查故障网元间线路是否存在问题, 逐层排查表6-4 线路故障告警并参照对应告警处理 | 源: 02-告警处理/LOC.md p256\n"
               "光接口(IOP_LOW/HIGH) -> OTUk -> SM -> FEC -> ODU -> PM; 各层均有独立流程图(点击跳转, PM 维护信号经 PM_SSF 分流);\n"
               "每层判 LOC 是否消除, 全部未消除返回主流程(继续查光纤错连/售后)",
               x=90, y=52, w=900, h=48)

    CX = 360

    start = p.add_node("进入子流程\n(线路故障告警排查)", STYLE_START, x=210, y=140, w=240, h=45)

    # ---- 6 层线路故障告警排查链: 跳转/动作 -> 判断 LOC 消除? ----
    # 1. 光接口: IOP_LOW/IOP_HIGH (测光功率过低/过高) -> 复用公共子流程 pub_opwr
    j_opwr = p.add_node("排查光接口告警\nIOP_LOW / IOP_HIGH\n(测输入光功率过低/过高)",
                        STYLE_JUMP, x=190, y=210, w=280, h=60, link="pub_opwr")
    q1 = p.add_node("处理后\nLOC 消除?", STYLE_DECISION, x=220, y=280, w=220, h=70)

    # 2. OTUk 层: AIS/LOF/LOM/SSF (均有独立流程图, 进入 OTU_LOF)
    j_otuk = p.add_node("排查 OTUk 层告警\nOTUk_AIS/LOF/LOM/SSF\n(均有流程, 进入 OTU_LOF)",
                        STYLE_JUMP, x=190, y=370, w=280, h=60, link="otu_main")
    q2 = p.add_node("处理后\nLOC 消除?", STYLE_DECISION, x=220, y=440, w=220, h=70)

    # 3. SM 层: BDI/TIM/BIP8_SD/BEI_SD 均有流程 (代表性入口 SM_BDI)
    j_sm = p.add_node("排查 SM 层告警\nSM_BDI/SM_TIM/SM_BIP8_SD/SM_BEI_SD\n(均有流程, 进入 SM_BDI)",
                      STYLE_JUMP, x=190, y=530, w=280, h=60, link="smbdi_main")
    q3 = p.add_node("处理后\nLOC 消除?", STYLE_DECISION, x=220, y=600, w=220, h=70)

    # 4. FEC 层: FEC_D_SD 已有独立流程图 -> 跳转; FEC_C_SD 同层
    a_fec = p.add_node("排查 FEC 层告警\nFEC_D_SD 处理流程\n(同层: FEC_C_SD)",
                       STYLE_JUMP, x=190, y=690, w=280, h=60, link="fecdsd_main")
    q4 = p.add_node("处理后\nLOC 消除?", STYLE_DECISION, x=220, y=760, w=220, h=70)

    # 5. ODU 层: AIS/OCI/LCK/LOF (均有独立流程图, 进入 ODU_LOF)
    j_odu = p.add_node("排查 ODU 层告警\nODUk_AIS/OCI/LCK/LOF\n(均有流程, 进入 ODU_LOF)",
                       STYLE_JUMP, x=190, y=850, w=280, h=60, link="odu_main")
    q5 = p.add_node("处理后\nLOC 消除?", STYLE_DECISION, x=220, y=920, w=220, h=70)

    # 6. PM 层: PM_BIP8_SD/维护信号族均有流程 (维护信号代表性入口 PM_SSF, 层内互挂; 2026-08-21 补页)
    a_pm = p.add_node("排查 PM 层告警\nPM_BIP8_SD + PM_AIS/OCI/LCK/SSF/TIM\n(均有流程, 维护信号进 PM_SSF 分流)",
                      STYLE_JUMP, x=190, y=1010, w=280, h=60, link="pmssf_main")
    q6 = p.add_node("处理后\nLOC 消除?", STYLE_DECISION, x=220, y=1080, w=220, h=70)

    # ---- 终止节点 ----
    # end_ok 下沉至末项判断之下, 使 q1~q6 的"是"汇入横线均在其上方 (end_ok y[1105,1165])
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=620, y=685, w=190, h=60)
    ret = p.add_node("未解决\n返回主流程", STYLE_JUMP, x=220, y=1170, w=220, h=55, link="loc_main")

    # ---- 边 ----
    p.add_edge(start, j_opwr, src_side="bottom", tgt_side="top")
    # 否(仍存在)链: 每个判断 -> 下一跳转/动作
    p.add_edge(j_opwr, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j_otuk, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_otuk, q2, src_side="bottom", tgt_side="top")
    p.add_edge(q2, j_sm, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_sm, q3, src_side="bottom", tgt_side="top")
    p.add_edge(q3, a_fec, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_fec, q4, src_side="bottom", tgt_side="top")
    p.add_edge(q4, j_odu, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(j_odu, q5, src_side="bottom", tgt_side="top")
    p.add_edge(q5, a_pm, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a_pm, q6, src_side="bottom", tgt_side="top")
    # 末层仍存在 -> 返回主流程 (主流程继续查光纤错连/售后)
    p.add_edge(q6, ret, label="否", src_side="bottom", tgt_side="top")

    # 是(消除)->告警消除: 6 条独立通道汇聚入 end_ok (end_ok y[1105,1165], center y=1135)
    # q1 -> end_ok 顶部(经 end_ok 中线 x=775 下落, 单 waypoint, 模式2 干净走法)
    p.add_edge(q1, end_ok, label="是", src_side="right", tgt_side="top")
    # q2~q6 -> end_ok 左侧错位(l_a/l_b/l_c/l_d/中), 通道 x 均 < 680(end_ok 左外), 避免共线与穿入
    p.add_edge(q2, end_ok, label="是", src_side="right", tgt_side="l_a")
    p.add_edge(q3, end_ok, label="是", src_side="right", tgt_side="l_b")
    p.add_edge(q4, end_ok, label="是", src_side="right", tgt_side="l_c")
    p.add_edge(q5, end_ok, label="是", src_side="right", tgt_side="l_d")
    p.add_edge(q6, end_ok, label="是", src_side="right", tgt_side="bottom")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("loc_main", "LOC-主流程", build_loc_main),
    ("loc_line", "LOC-线路故障告警排查", build_loc_line),
]
INDEX_ENTRIES = [
    ('LOC 告警\n(2 子页面)', "loc_main", "left"),
]
