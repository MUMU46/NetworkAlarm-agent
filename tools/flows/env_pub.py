# -*- coding: utf-8 -*-
"""
flows/env_pub.py — 电源/风扇/温度类公共检查子流程 4 页。

被环境类多个告警页复用的公共检查(参照 public.py 模式, 调用方返回区由 CALLERS 自动生成):
  pub_env_temp 公共-环境温度/制冷检查 (6 告警引用): 查机房空调/制冷设备; 单盘高温可排除环境因素; 改善运行环境温度
  pub_env_fan  公共-风扇健康检查      (6 告警引用):  查 FANALM; 风扇档位全速/控制模式; 防尘网清洁; 假面板插全
  pub_env_pwr  公共-外部供电检查      (4 告警引用):  查外部-48V供电电压; PDP与电源盘连接; 端子紧固/开关
  pub_env_thr  公共-门限/电平检查     (6 告警引用):  查告警门限/电平设置(直流电压门限 41/56, 防雷电平, 风扇电平, 激光器温度限值)
源: 各环境类告警笔记(6.38/6.60/6.224/6.226 等)的共性检查步骤; 具体数值原文已给处才标注。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_DECISION,
                     STYLE_ACTION, STYLE_JUMP)
from . import public as pub_mod
from .public import _add_return_zone


# ============================================================
# 公共-环境温度/制冷检查 (env_temp)
# ============================================================
def build_env_temp():
    p = Page("pub_env_temp")
    p.add_title("公共子流程: 环境温度/制冷检查", x=200, y=15, w=760)
    p.add_note("全文件唯一副本 | 被环境类温度告警复用(TEMP_ABNORMAL/CASETEMP_HIGH·CARD_TCT/DEV_TEMP_HIGH/TEMP_HIGH·LOW/LASER_TCT/PUMP_TCT 等)\n"
               "核心: 查机房空调/制冷设备是否正常工作; 单盘高温可排除机房环境因素; 环境温度异常则改善(制冷设备维修/散热) | 源: 各温度告警笔记共性步骤",
               x=100, y=52, w=960, h=48)

    QX = 200; AX = 560
    start = p.add_node("进入子流程\n(环境温度/制冷检查)", STYLE_START, x=185, y=105, w=240, h=45)
    q1 = p.add_node("机房空调等制冷\n设备工作正常?", STYLE_DECISION, x=QX, y=175, w=210, h=80)
    a1 = p.add_node("维修/恢复机房制冷\n设备(空调故障处理)", STYLE_ACTION, x=AX, y=180, w=220, h=65)

    q2 = p.add_node("温度过高机盘\n只有一块?", STYLE_DECISION, x=QX, y=300, w=210, h=80)
    a2 = p.add_node("可排除机房环境因素\n直接怀疑该机盘故障\n(返回调用方走换盘链)", STYLE_ACTION, x=AX, y=305, w=220, h=75)

    a3 = p.add_node("多盘高温: 改善设备运行环境温度\n(制冷恢复/散热整改)", STYLE_ACTION, x=QX-10, y=430, w=230, h=65)
    q_end = p.add_node("检查后\n环境温度正常?", STYLE_DECISION, x=QX+10, y=525, w=200, h=75)
    end_ok = p.add_node("环境正常\n返回调用方", STYLE_END_OK, x=560, y=430, w=190, h=60)
    first = _add_return_zone(p, pub_mod.CALLERS.get("pub_env_temp", []))

    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, a1, label="否,故障", src_side="right", tgt_side="left")
    p.add_edge(q1, q2, label="是,正常", src_side="bottom", tgt_side="top")
    p.add_edge(a1, q2, src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=0;")
    # q2: 是(单盘高温)->排除环境(右); 否(多盘)->改善环境
    p.add_edge(q2, a2, label="是,单盘", src_side="right", tgt_side="left")
    p.add_edge(q2, a3, label="否,多盘", src_side="bottom", tgt_side="top")
    p.add_edge(a2, end_ok, src_side="top", tgt_side="bottom")
    p.add_edge(a3, q_end, src_side="bottom", tgt_side="top")
    p.add_edge(q_end, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_end, first, label="否", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 公共-风扇健康检查 (env_fan)
# ============================================================
def build_env_fan():
    p = Page("pub_env_fan")
    p.add_title("公共子流程: 风扇健康检查", x=200, y=15, w=760)
    p.add_note("全文件唯一副本 | 被环境类告警复用(FanSpeedAdd/CASETEMP_HIGH·CARD_TCT/DEV_TEMP_HIGH/TEMP_HIGH·LOW/LASER_TCT/PUMP_TCT 等)\n"
               "核心: 查 FANALM 并处理; 风扇档位/控制模式全速; 防尘网积灰清洁(手试出风温度与顺畅度); 子框假面板插全 | 源: 6.60/6.40 等共性步骤",
               x=100, y=52, w=960, h=48)

    QX = 200; AX = 560
    start = p.add_node("进入子流程\n(风扇健康检查)", STYLE_START, x=185, y=105, w=240, h=45)
    q1 = p.add_node("子框是否存在\nFANALM 告警?", STYLE_DECISION, x=QX, y=175, w=210, h=80)
    j1 = p.add_node("是 转风扇告警处理\n(FANALM-主流程)", STYLE_JUMP, x=AX, y=180, w=230, h=60, link="fanalm_main")

    q2 = p.add_node("风扇档位/控制模式\n为全速或智能?", STYLE_DECISION, x=QX, y=300, w=210, h=80)
    a2 = p.add_node("调整风扇控制模式:\n「慢速」改「全速」或\n「智能控制」【网管】", STYLE_ACTION, x=AX, y=300, w=230, h=75)

    q3 = p.add_node("防尘网是否积灰\n堵塞?", STYLE_DECISION, x=QX, y=425, w=210, h=80)
    a3 = p.add_node("取出并清洁防尘网\n(手试出风温度/顺畅度)", STYLE_ACTION, x=AX, y=430, w=230, h=60)

    q4 = p.add_node("子框假面板\n是否插全?", STYLE_DECISION, x=QX, y=550, w=210, h=80)
    a4 = p.add_node("补插缺失的假面板\n(保证风道完整)", STYLE_ACTION, x=AX, y=555, w=230, h=60)

    q_end = p.add_node("检查后\n风扇散热正常?", STYLE_DECISION, x=QX+10, y=675, w=200, h=75)
    end_ok = p.add_node("风扇正常\n返回调用方", STYLE_END_OK, x=560, y=675, w=190, h=60)
    first = _add_return_zone(p, pub_mod.CALLERS.get("pub_env_fan", []))

    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, j1, label="是", src_side="right", tgt_side="left")
    p.add_edge(q1, q2, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(q2, a2, label="否,慢速", src_side="right", tgt_side="left")
    p.add_edge(q2, q3, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a2, q3, src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=0;")
    p.add_edge(q3, a3, label="是,积灰", src_side="right", tgt_side="left")
    p.add_edge(q3, q4, label="否", src_side="bottom", tgt_side="top")
    p.add_edge(a3, q4, src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=0;")
    p.add_edge(q4, a4, label="否,缺", src_side="right", tgt_side="left")
    p.add_edge(q4, q_end, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a4, q_end, src_side="bottom", tgt_side="left", points=[(675, 640), (210, 640)])
    p.add_edge(q_end, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_end, first, label="否", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 公共-外部供电检查 (env_pwr)
# ============================================================
def build_env_pwr():
    p = Page("pub_env_pwr")
    p.add_title("公共子流程: 外部供电检查", x=200, y=15, w=760)
    p.add_note("全文件唯一副本 | 被电源类告警复用(DCVOLDOWN·OVER/POWER_HIGH·LOW_48V/POWERALARM_M·S/POWER_LACK 等)\n"
               "核心: 查外部供电(-48V)电压是否过高/过低并调整; 查 PDP 与电源盘连接; 输入端子连接紧固/开关打开 | 源: 6.38/6.224/6.228 等共性步骤",
               x=100, y=52, w=960, h=48)

    QX = 200; AX = 560
    start = p.add_node("进入子流程\n(外部供电检查)", STYLE_START, x=185, y=105, w=240, h=45)
    q1 = p.add_node("外部供电(-48V)\n电压正常?", STYLE_DECISION, x=QX, y=175, w=210, h=80)
    a1 = p.add_node("调整外部供电电压\n至符合要求【高危】", STYLE_ACTION, x=AX, y=180, w=220, h=60)

    q2 = p.add_node("PDP 与电源盘之间\n连接正常?", STYLE_DECISION, x=QX, y=300, w=210, h=80)
    a2 = p.add_node("重新插拔 PDP 与电源盘\n之间的连接线【高危】", STYLE_ACTION, x=AX, y=305, w=220, h=60)

    q3 = p.add_node("电源盘输入端子连接\n良好且开关打开?", STYLE_DECISION, x=QX, y=425, w=210, h=80)
    a3 = p.add_node("紧固输入端子\n/ 打开开关", STYLE_ACTION, x=AX, y=430, w=220, h=55)

    q_end = p.add_node("检查后\n供电正常?", STYLE_DECISION, x=QX+10, y=550, w=200, h=75)
    end_ok = p.add_node("供电正常\n返回调用方", STYLE_END_OK, x=560, y=550, w=190, h=60)
    first = _add_return_zone(p, pub_mod.CALLERS.get("pub_env_pwr", []))

    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, a1, label="否,过欠压", src_side="right", tgt_side="left")
    p.add_edge(q1, q2, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a1, q2, src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=0;")
    p.add_edge(q2, a2, label="否", src_side="right", tgt_side="left")
    p.add_edge(q2, q3, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a2, q3, src_side="bottom", anchors="exitX=0.5;exitY=1;entryX=0.25;entryY=0;")
    p.add_edge(q3, a3, label="否", src_side="right", tgt_side="left")
    p.add_edge(q3, q_end, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a3, q_end, src_side="bottom", tgt_side="left", points=[(670, 517.5), (210, 517.5)])
    p.add_edge(q_end, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_end, first, label="否", src_side="bottom", tgt_side="top")
    return p


# ============================================================
# 公共-门限/电平检查 (env_thr)
# ============================================================
def build_env_thr():
    p = Page("pub_env_thr")
    p.add_title("公共子流程: 门限/电平检查", x=200, y=15, w=760)
    p.add_note("全文件唯一副本 | 被电源/风扇/温度告警复用(DCVOLDOWN·OVER/POWER_HIGH·LOW_48V/FANALM/POWER_LIGHTNING_FAIL/PDP_LIGHTNING_FAIL/TEMP_HIGH·LOW)\n"
               "核心: 查告警门限/电平设置并修正(按告警对应项)。配置路径: CCU盘「单盘配置→告警门限及告警电平配置块」/ EMU盘「单盘配置→告警屏蔽配置块→告警设置」\n"
               "常见门限(原文已给): 直流电压过低 41 / 过高 56; 电源盘防雷失效电平 高→低; PDP 防雷失效电平 高→低; 风扇告警电平 低→高; 激光器温度上/下限按盘核对",
               x=100, y=52, w=960, h=70)

    QX = 180; AX = 540
    start = p.add_node("进入子流程\n(门限/电平检查, 按调用方告警)", STYLE_START, x=QX+5, y=125, w=260, h=45)
    q1 = p.add_node("对应告警项门限/电平\n设置正确?", STYLE_DECISION, x=QX+10, y=200, w=230, h=85)
    a1 = p.add_node("按告警修正设置:\n· DCVOLDOWN/OVER 门限(41/56)\n· POWER_LIGHTNING_FAIL 电平(高→低)\n· PDP_LIGHTNING_FAIL 电平(高→低)\n· FANALM 风扇告警电平(低→高): CCU盘「单盘配置→告警门限及告警电平配置块→风扇告警1/2/3/4...电平」, EMU盘「单盘配置→告警屏蔽配置块→告警设置→FANALM1/2/3...」\n· TEMP_HIGH/LOW 激光器温度限值", STYLE_ACTION, x=AX, y=170, w=280, h=150)

    q_end = p.add_node("修正后\n告警消除?", STYLE_DECISION, x=QX+20, y=340, w=220, h=75)
    end_ok = p.add_node("设置正确\n返回调用方", STYLE_END_OK, x=AX, y=345, w=200, h=60)
    first = _add_return_zone(p, pub_mod.CALLERS.get("pub_env_thr", []))

    p.add_edge(start, q1, src_side="bottom", tgt_side="top")
    p.add_edge(q1, a1, label="否,设置错误", src_side="right", tgt_side="left")
    p.add_edge(q1, q_end, label="是", src_side="bottom", tgt_side="top")
    p.add_edge(a1, q_end, src_side="bottom", tgt_side="right", points=[(650, 330), (420, 330)])
    p.add_edge(q_end, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_end, first, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("pub_env_temp", "公共-环境温度/制冷检查", build_env_temp),
    ("pub_env_fan", "公共-风扇健康检查", build_env_fan),
    ("pub_env_pwr", "公共-外部供电检查", build_env_pwr),
    ("pub_env_thr", "公共-门限/电平检查", build_env_thr),
]
INDEX_ENTRIES = [
    ('公共: 环境温度/制冷检查\n被环境类温度告警引用', "pub_env_temp", "right"),
    ('公共: 风扇健康检查\n被环境类告警引用', "pub_env_fan", "right"),
    ('公共: 外部供电检查\n被电源类告警引用', "pub_env_pwr", "right"),
    ('公共: 门限/电平检查\n被电源/风扇/温度告警引用', "pub_env_thr", "right"),
]
