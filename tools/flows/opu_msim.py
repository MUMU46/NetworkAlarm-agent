# -*- coding: utf-8 -*-
"""
flows/opu_msim.py — OPU_MSIM 告警(OPU 复用结构指示丢失)处理流程。源: 02-告警处理/OPU_MSIM.md (章节 6.173, p340)。

OPU_MSIM 表示机盘接收到的 OPU 开销中 MSI 字节段与设备期望不一致, 仅多级映射(如 OPU2->OPU4)
线路盘面板侧上报, 告警在检测点终结不传递, 可能导致业务中断。原文处理步骤为纯线性、
无背板/面板分流、无本端光功率测量, 仅一处「参考线路故障排查」引用, 故采用单页主流程
(参照 odu_lck.py / odu_oci.py 的线性 detour 几何):
  1. 进入网管定位网元/机盘/定位信息
  2. 检查上游设备是否存在误码类告警(SM/PM/TCM BIP8_SD、FEC_C/D_SD) ->
     是: 参考线路故障排查(右侧 detour 跳公共-光功率检查 pub_opwr, 复用公共页不新建);
     否: 直接到结果判断
  3. 处理后告警消除? 是->结束; 否->联系售后
key 前缀 omsim(单页 omsim_main)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_omsim_main():
    p = Page("omsim_main")
    p.add_title("OPU_MSIM 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("OPU 复用结构指示丢失(MSI 字节段与期望不一致), 仅多级映射线路盘面板侧上报, 检测点终结 | 主要告警 源 p340\n"
               "上游相关误码告警: SM/PM/TCM BIP8_SD、FEC_C/D_SD | 定位 -> 查上游误码 -> 参考线路故障排查 -> 判消除, 仍存在则联系售后",
               x=120, y=52, w=920, h=40)

    CX = 430
    start = p.add_node("收到 OPU_MSIM 告警\n(OPU 复用结构指示丢失\n多级映射线路盘面板侧上报)", STYLE_START, x=CX-140, y=85, w=280, h=70)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息", STYLE_ACTION, x=CX-140, y=185, w=280, h=55)

    # 步骤2: 检查上游设备是否存在误码类告警
    q_up = p.add_node("上游设备是否存在\n误码类告警?", STYLE_DECISION, x=CX-130, y=270, w=260, h=90)
    # 有 -> 右侧 detour: 参考线路故障排查(复用公共-光功率检查 pub_opwr)
    # 现象分流 (2026-08-30 补: SOP 4-F 按附录D 现象1/现象2 分流 pub_linefault/pub_lpwr,
    # 此前仅单一 pub_opwr 引用)
    q_ph = p.add_node("线路故障现象?\n(按 PA 盘 ILS 与\nEOSC 盘 RLOS 组合判定)", STYLE_DECISION, x=CX+150, y=265, w=250, h=95)
    j_lf = p.add_node("现象1 光纤中断:\n公共-线路故障排查", STYLE_JUMP, x=CX+440, y=240, w=240, h=60, link="pub_linefault")
    j_lp = p.add_node("现象2 光功率异常:\n公共-光功率异常排查", STYLE_JUMP, x=CX+440, y=330, w=240, h=60, link="pub_lpwr")

    # 步骤3: 处理后告警消除? (跳转返回后 + 无上游误码, 均汇入此结果判断)
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-130, y=410, w=260, h=90)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX-85, y=545, w=170, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=80, y=425, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_up, src_side="bottom", tgt_side="top")

    # q_up: 有(右出)->现象分流; 无(下出)->q_done 主列直下
    p.add_edge(q_up, q_ph, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_up, q_done, label="否", src_side="bottom", tgt_side="top")
    # q_ph: 现象1/现象2 双跳转; 处理后下行入 q_done 右侧 (通道 x=745 在 q_done 右外)
    p.add_edge(q_ph, j_lf, label="现象1 光纤中断", src_side="right", tgt_side="top")
    p.add_edge(q_ph, j_lp, label="现象2 光功率异常", src_side="bottom", tgt_side="left")
    p.add_edge(j_lf, q_done, anchors="exitX=0;exitY=0.5;entryX=1;entryY=0.25;", points=[(850, 455)])
    p.add_edge(j_lp, q_done, anchors="exitX=0.5;exitY=1;entryX=1;entryY=0.5;", points=[(990, 470)])

    # q_done: 是(下出)->end_ok; 否(左出)->end_b(右侧入)
    p.add_edge(q_done, end_ok, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(q_done, end_b, label="否", src_side="left", tgt_side="right")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("omsim_main", "OPU_MSIM-主流程", build_omsim_main),
]
INDEX_ENTRIES = [
    ('OPU_MSIM 告警\n(1 页面)', "omsim_main", "left"),
]
