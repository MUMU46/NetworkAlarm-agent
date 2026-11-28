# -*- coding: utf-8 -*-
"""
flows/laser_off.py — FP_LASER_OFF / RP_LASER_OFF 告警(正/反向保护激光器关断)处理流程。
源: 02-告警处理/FP_LASER_OFF.md (6.79, p229) + RP_LASER_OFF.md (6.266, p456) + 附录A ALS触发告警。
两告警逻辑相同(仅正/反向), 合并单页: 定位 -> 查是否收到 ALS 触发告警(SF/SD/BDI/BEI 类)
-> 按对应告警处理(跳转网格) -> 回检消除即结束, 仍存在售后。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP)


def build_laser_off():
    p = Page("laser_off")
    p.add_title("FP_LASER_OFF / RP_LASER_OFF 告警处理 - 主流程", x=230, y=15, w=700)
    p.add_note("正/反向保护激光器关断告警 | 业务倒向备用 | 源: 02-告警处理/FP_LASER_OFF.md p229 + RP_LASER_OFF.md p456\n"
               "触发: 「正/反向自动光路保护」激活且线路盘/OTU盘/支路盘侧收到「激光器自动关断」告警(见附录A ALS触发告警)\n"
               "处理: 检查对应侧是否收到 ALS 触发告警 -> 按对应告警处理(点击跳转) -> 回检消除即结束, 仍存在售后",
               x=100, y=50, w=980, h=58)

    QX = 60
    start = p.add_node("收到 FP_LASER_OFF / RP_LASER_OFF\n(正/反向保护激光器关断)", STYLE_START, x=30, y=120, w=280, h=55)
    s1 = p.add_node("进入网管查看告警\n确认网元/机盘/定位信息\n(线路盘/OTU盘/支路盘侧)", STYLE_ACTION, x=30, y=205, w=280, h=70)

    q_als = p.add_node("对应线路盘/OTU盘/支路盘侧\n是否收到 ALS 触发告警?\n(SF/SD/BDI/BEI 类, 见附录A)", STYLE_DECISION, x=30, y=310, w=280, h=95)

    # ALS 触发告警代表跳转(SF 类为首, 其余参考跳转)
    JX, JY, JW, JH, GAP = 430, 130, 200, 55, 12
    j_sf = p.add_node("SF 类: RLOS/OTU_LOF/\nODU_LOF (进 RLOS)", STYLE_JUMP, x=340, y=205, w=JW, h=JH, link="rlos_main")
    j_sd = p.add_node("SD 类: SM_BIP8_SD/\nFEC_D_SD/PM_BIP8_SD", STYLE_JUMP, x=760, y=205, w=JW, h=JH, link="smbip_main")
    j_bdi = p.add_node("BDI 类: SM_BDI/PM_BDI", STYLE_JUMP, x=550, y=205, w=JW, h=JH, link="smbdi_main")
    j_bei = p.add_node("BEI 类: SM_BEI_SD/PM_BEI_SD", STYLE_JUMP, x=969, y=205, w=JW, h=JH, link="smbeisd_main")

    # 回检判断(右列网格正下方, 跳转 bottom 直连)
    q_done = p.add_node("对应告警处理后\n本告警消除?", STYLE_DECISION, x=650, y=370, w=260, h=80)
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=900, y=570, w=180, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=665, y=570, w=230, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, q_als, src_side="bottom", tgt_side="top")
    # q_als: 是(右出)->SF 类代表告警处理(其余参考跳转); 否(下出绕左侧)->售后
    p.add_edge(q_als, j_sf, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_als, end_b, label="否", src_side="bottom", tgt_side="left")

    # 各告警处理 -> 回检 q_done top(entryX 错位, 竖线 x 各异避免共线)
    p.add_edge(j_sf, q_done, src_side="bottom", tgt_side="left")
    p.add_edge(j_sd, q_done, src_side="bottom", tgt_side="top", anchors="entryX=0.8;entryY=0")
    p.add_edge(j_bdi, q_done, anchors="exitX=0.5;exitY=1;entryX=0.1;entryY=0;")
    p.add_edge(j_bei, q_done, anchors="exitX=0.5;exitY=1;entryX=0.831;entryY=0.325;")

    # q_done: 是->结束; 否->售后
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="top")
    p.add_edge(q_done, end_b, label="否", anchors="exitX=0.5;exitY=1;")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("laser_off", "FP/RP_LASER_OFF-主流程", build_laser_off),
]
INDEX_ENTRIES = [
    ('FP/RP_LASER_OFF 告警\n(1 页面)', "laser_off", "left"),
]
