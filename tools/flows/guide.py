# -*- coding: utf-8 -*-
"""
flows/guide.py — 流程图集使用说明与图例页(第1页, 告警索引之前)。

整本流程图的入口页: 整体介绍 + 节点图例 + 使用指南 + 分层速览。
用现有 STYLE_* 常量画图例节点, 与真实页面视觉一致; 纯展示, 无边。
key 前缀 guide(单页 guide_main)。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD, STYLE_ACTION,
                     STYLE_DECISION, STYLE_JUMP, STYLE_WARN, STYLE_NOTE,
                     STYLE_HIGH_RISK, STYLE_TITLE, LAYER_ORDER)


def build_guide_main():
    p = Page("guide_main")
    p.return_node = False  # 说明页不需"返回告警索引-字母序"节点
    p.add_title("告警处理流程图集 - 使用说明与图例", x=250, y=15, w=660)

    # ---- 1. 整体简介 ----
    p.add_note("本文件包含全部告警处理流程 (单文件多页面), 按 OTN 信号栈分层组织。\n"
               "打开顺序: 本页(说明/图例) → 场景入口 → 告警索引(分层/字母序) → 各告警流程; 业务中断排查为症状驱动的诊断总入口。",
               x=90, y=52, w=1000, h=46)

    # ---- 2. 图例 ----
    p.add_note("--- 节点图例 (颜色/形状固定, 全文件一致) ---", x=90, y=112, w=400, h=20)
    legend = [
        (STYLE_START,      "开始 / 成功结束", "流程起点 / 业务恢复处理完成"),
        (STYLE_END_BAD,    "失败 / 兜底结束", "联系售后 / 升级处理"),
        (STYLE_ACTION,     "操作动作",        "执行步骤 (动词+对象)"),
        (STYLE_HIGH_RISK,  "高危操作",        "红色粗边框 = 高危, 需人工二次确认 (含风险备注)"),
        (STYLE_DECISION,   "判断",            "是/否分支 (完整谓词+阈值)"),
        (STYLE_JUMP,       "子流程跳转",      "process 框图, 点击跳转其他页面"),
        (STYLE_WARN,       "警告/注意",       "注意事项 (如禁操作)"),
        (STYLE_NOTE,       "说明文字",        "灰色文本, 溯源/背景说明 (不对应执行步骤)"),
    ]
    # 两列图例 (每列 4 项: 左侧样式节点 + 右侧说明文字)
    for i, (style, name, desc) in enumerate(legend):
        col = i // 4
        row = i % 4
        lx = 90 + col * 520
        ly = 140 + row * 75
        p.add_node(name, style, x=lx, y=ly, w=200, h=50)
        p.add_note(desc, x=lx + 220, y=ly + 12, w=280, h=26)

    # ---- 3. 使用指南 ----
    p.add_note("--- 使用指南 ---", x=90, y=450, w=300, h=20)
    guide = [
        "告警索引-分层: 按 OTN 信号栈 8 层组织全部告警; 告警索引-字母序: 按 A-Z 排列。",
        "业务中断排查-总入口: 症状驱动, 从'业务中断现象'定位根因层并分发到各告警流程。",
        "公共子流程(公共-前缀): 全文件唯一, 多流程共用; 通过'返回调用流程'回告警索引继续。",
        "点击紫色 process 框图跳转; 每个内容页右下角有'返回告警索引-字母序'。",
        "节点规范: 判断=完整谓词+阈值, 动作=动词+对象, 开始=标注触发告警。",
    ]
    for i, g in enumerate(guide):
        p.add_note(g, x=90, y=475 + i * 26, w=1000, h=24)

    # ---- 4. 分层速览 ----
    p.add_note("--- OTN 分层速览 (信号栈: 下层故障影响上层, 下层恢复上层告警自动清除) ---",
               x=90, y=625, w=1000, h=22)
    p.add_note(" → ".join(LAYER_ORDER), x=90, y=652, w=1000, h=30)
    p.add_note("排查心法: 伴随告警(AIS/BDI/SSF)是定位线索不是目标; 根因在原发告警或物理层。先外部后设备, 先抢通后修复。",
               x=90, y=695, w=1000, h=28)
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("guide_main", "使用说明与图例", build_guide_main),
]
INDEX_ENTRIES = []
