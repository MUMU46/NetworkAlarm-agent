# -*- coding: utf-8 -*-
"""
flows/gfp_rdi.py — GFP_RDI 告警(GFP 反向客户信号缺陷指示)处理流程。
源: 02-告警处理/GFP_RDI.md (章节 6.85, p236)。

GFP_RDI 为 GFP 层反向客户信号缺陷指示告警(次要): 对端设备支路盘接入
10GE/40GE/100GE 业务并采用 GFP-F 方式映射到 OTN 信号时, 若对端客户侧接收到
REM_FAULT 告警, 则本端支路盘背板侧产生 GFP_RDI 告警。即对端客户侧收到 REM_FAULT
后向我司设备反插远端缺陷指示, 故障点在对端/客户侧(上报 REM_FAULT 处), 需消除对端
REM_FAULT 根因。对应业务中断。与 GFP_FDI 同质(后者为前向客户信号缺陷指示, 引用
LOC_FAULT; GFP_RDI 为反向, 引用 REM_FAULT)。

原文处理步骤(2 步, 纯线性、仅引用单一告警 REM_FAULT):
  1. 进入网管查看 GFP_RDI 告警, 确认网元/机盘/定位信息, 定位哪个支路盘的哪路业务
  2. 参考 REM_FAULT 告警处理步骤, 清除对端站点 REM_FAULT 告警, 确认本端 GFP_RDI
     应消除(消除则结束, 仍存在则联系售后)

引用仅一个告警 REM_FAULT 且已有独立流程图(remflt_main), 故采用单页主流程
(参照 gfp_fdi.py / odu_lck.py 的线性汇聚几何): 定位 -> 跳转 REM_FAULT 处理
(规则2 引用展开为跳转) -> 判消除, 是->结束; 否->联系售后。
key 前缀 grdi(单页 grdi_main)。本告警无光功率测量步骤, 不复用 pub_*。
"""
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_WARN)


def build_grdi_main():
    p = Page("grdi_main")
    p.add_title("GFP_RDI 告警处理 - 主流程", x=250, y=15, w=660)
    p.add_note("次要告警 | GFP 反向客户信号缺陷指示(对端客户侧收到 REM_FAULT 时本端支路盘背板侧上报), 业务中断 | 10GE/40GE/100GE GFP-F 业务 | 源: 02-告警处理/GFP_RDI.md p236\n"
               "根因在对端/客户侧: 对端客户侧接收 REM_FAULT 后向我司反插远端缺陷指示; 参照 REM_FAULT 处理步骤清除对端站点告警 -> 判本端消除, 仍存在则联系售后",
               x=90, y=52, w=960, h=52)

    CX = 430
    start = p.add_node("收到 GFP_RDI 告警\n(GFP 反向客户信号缺陷\n业务中断)", STYLE_START, x=CX-140, y=95, w=280, h=70)
    # 步骤1: 进入网管定位
    s1 = p.add_node("进入网管查看 GFP_RDI 告警\n确认网元/机盘/定位信息\n(定位哪个支路盘的哪路业务)",
                    STYLE_ACTION, x=CX-140, y=200, w=280, h=65)

    # 步骤2: 参照 REM_FAULT 告警处理步骤, 清除对端站点 REM_FAULT 告警
    # (REM_FAULT 已有独立流程图 remflt_main, 规则2 引用展开为跨页跳转)
    j_rem = p.add_node("参照 REM_FAULT 告警处理步骤\n清除对端站点 REM_FAULT 告警\n(点击跳转 REM_FAULT 流程)",
                       STYLE_JUMP, x=CX-150, y=300, w=300, h=65, link="remflt_main")

    # 步骤2 后置结果判断: 处理后本端 GFP_RDI 消除?
    q_done = p.add_node("处理后\n告警消除?", STYLE_DECISION, x=CX-130, y=410, w=260, h=90)

    # ---- 终止节点 ----
    end_ok = p.add_node("告警消除\n处理结束", STYLE_END_OK, x=CX+200, y=425, w=170, h=60)
    end_b  = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-95, y=540, w=190, h=60)

    # ---- 边 ----
    p.add_edge(start, s1, src_side="bottom", tgt_side="top")
    p.add_edge(s1, j_rem, src_side="bottom", tgt_side="top")
    p.add_edge(j_rem, q_done, src_side="bottom", tgt_side="top")

    # q_done: 是(右出)->end_ok 左侧(同高直入); 否(下出)->end_b
    p.add_edge(q_done, end_ok, label="是", src_side="right", tgt_side="left")
    p.add_edge(q_done, end_b, label="否", src_side="bottom", tgt_side="top")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("grdi_main", "GFP_RDI-主流程", build_grdi_main),
]
INDEX_ENTRIES = [
    ('GFP_RDI 告警\n(1 页面)', "grdi_main", "left"),
]
