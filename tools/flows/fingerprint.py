# -*- coding: utf-8 -*-
"""
flows/fingerprint.py — 业务类型-告警指纹速查(症状驱动速查页)。

来源: 旧手工图 OTN-业务中断-故障处理流程-new.drawio 页5-11(OTN/SDH/GE/10GE LAN/10GE WAN/VC/MPLS-TP 七个业务类型
告警组合指纹表), 已核对 B08 无此组织维度(按业务类型横向组织的告警组合→故障点映射), 标 [运维补充: 旧手工图]。

用途: 拿到"一组告警组合"反查故障点/处理去向的速查视图 —— 与各告警页(纵向)互补, 是横断面速查。
页面为速查参考(节点不连边, 点击"处理流程"列的告警按钮可跳转到对应告警处理流程),
经 业务中断排查-告警收集与降噪 页参考跳转接入。

布局: 每业务类型一个表格面板 —— 业务标题条 + 表头行(客户侧表现|支路盘告警|线路盘告警|故障点/处理|处理流程)
+ 每组合一行(三位置单元格 + 故障点/处理单元格 + 告警跳转按钮)。无位置归属的组合(封装配置/两端定位法)
以整行通栏显示。单元格高度按文字行数自适应(1-2 行 h=46, 3 行 h=64)。
"""
from flowlib import Page, STYLE_JUMP

# ---- 速查表专用样式 (表格结构, 色系与规范色一致, 不属流程 STYLE_* 常量) ----
FP_BIZ_BAR  = "rounded=0;whiteSpace=wrap;html=1;fillColor=#6c8ebf;strokeColor=#4a6b99;fontSize=13;fontStyle=1;fontColor=#ffffff;"
FP_HDR_CUST = "rounded=0;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;fontSize=12;fontStyle=1;fontColor=#1e4e79;"
FP_HDR_TRIB = "rounded=0;whiteSpace=wrap;html=1;fillColor=#fff2cc;strokeColor=#d6b656;fontSize=12;fontStyle=1;fontColor=#7f5200;"
FP_HDR_LINE = "rounded=0;whiteSpace=wrap;html=1;fillColor=#ffe6cc;strokeColor=#d79b00;fontSize=12;fontStyle=1;fontColor=#7f5200;"
FP_HDR_FIX  = "rounded=0;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;fontSize=12;fontStyle=1;fontColor=#1e4e79;"
FP_HDR_JUMP = "rounded=0;whiteSpace=wrap;html=1;fillColor=#e1d5e7;strokeColor=#9673a6;fontSize=12;fontStyle=1;fontColor=#5b3a6e;"
FP_CELL     = "rounded=0;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor=#b0b0b0;fontSize=11;align=center;"
FP_CELL_SP  = "rounded=0;whiteSpace=wrap;html=1;fillColor=#f5f5f5;strokeColor=#b0b0b0;fontSize=11;align=center;"
FP_FIX_CELL = "rounded=0;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;fontSize=11;align=center;fontColor=#1e4e79;"


def _est_lines(text, w):
    """估算 fontSize=11 文本在宽 w 盒内的行数 (CJK≈11px, ASCII≈6.5px, 左右边距≈8px)。"""
    usable = max(20, w - 8)
    lines = 0
    for seg in text.split("\n"):
        width = sum(11.0 if ord(c) > 0x2E7F else 6.5 for c in seg)
        lines += max(1, int(-(-width // usable)))
    return lines


ROWS = [
    ("OTN 业务 (含两端定位)", [
        ("A端 SM_BDI；C端 ODU_AIS", "C端 ODU_AIS\nA端 RLOS/OTRX_ABSENT", "",
         "A端支路盘↔客户\n查A端支路盘光接口/跳纤, 或更换支路盘", ["rlos_main", "otrx_main"]),
        ("C端 ODU_AIS", "C端 ODU_AIS", "A端 SM_BDI；C端 RLOS/OTRX_ABSENT",
         "C端线路盘↔对端\n查C端线路盘光接口/跳纤, 或更换线路盘", ["rlos_main", "otrx_main"]),
        ("C端 误码", "C端 PM_BIP8_SD", "A端 SM_BIP8_SD(高阶误码引发)",
         "线路传输劣化\n高阶SM误码引发低阶PM, 查线路/光功率", ["smbip_main", "pmbip_main"]),
        ("[两端定位] 找业务A~Z端支路盘, 该盘\n应见 RLOS/OTRX_ABSENT/LINK_LOS/LINK_DOWN/PACKET_SD", None, None,
         "两端支路盘都报→查两端光接口/跳纤/换支路盘;\n同网元业务经过的支路盘/线路盘都报→查该网元线路盘", ["ll_main", "pktsd_main"]),
    ]),
    ("SDH 业务", [
        ("C端 RS_LOF", "C端 OPU_CSF\nA端 RLOS/OTRX_ABSENT/RS_LOF", "",
         "A端支路盘↔客户\n查A端支路盘光接口/跳纤, 或更换支路盘", ["rs_main", "rlos_main"]),
        ("C端 B1误码", "A端 RS_SD/RS_ES·SES·UAS_LIMIT", "",
         "A端支路盘段\n查支路盘光接口/跳纤/更换", ["rssd_main", "rslimit_main"]),
        ("C端 RLOS", "C端 ODU_AIS", "A端 SM_BDI；C端 OTU_LOF/OTU_AIS",
         "C端线路盘↔对端\n查C端线路盘光接口/跳纤/更换", ["otu_main", "smbdi_main"]),
        ("", "", "C端 OPU_PLM/MSIM",
         "映射配置(NNI对接)\n查两端OPU映射/业务配置一致性", ["oplm_main", "omsim_main"]),
    ]),
    ("GE 业务", [
        ("A端 链路up/down；C端 链路down", "C端 GFP_CSF\nA端 RLOS/LINK_LOS/PACKET_SD", "",
         "A端支路盘↔客户\n查A端支路盘光接口/跳纤/更换", ["gcsf_main", "ll_main"]),
        ("C端 链路up", "C端 ODU_AIS", "A端 SM_BDI；C端 OTU_LOF",
         "C端线路盘↔对端\n查C端线路盘光接口/跳纤/更换", ["smbdi_main", "otu_main"]),
        ("C端 误码", "C端 PM_BIP8_SD", "A端 SM_BIP8_SD",
         "线路传输劣化\n查线路/光功率", ["smbip_main", "pmbip_main"]),
        ("GFP-F/GFP-T 封装模式不一致", None, None,
         "封装配置\n统一GFP-F/GFP-T封装(ALS×双向断组合见速查笔记)", ["gcsf_main"]),
    ]),
    ("10GE/40GE/100GE LAN业务", [
        ("C端 链路down", "C端 GFP_CSF\nA端 RLOS/OTRX_ABSENT\nLOC_FAULT/REM_FAULT", "",
         "A端支路盘↔客户\n查A端支路盘光接口/跳纤/更换", ["gcsf_main", "locflt_main"]),
        ("C端 链路up", "C端 ODU_AIS", "A端 SM_BDI；C端 OTU_LOF",
         "C端线路盘↔对端\n查C端线路盘光接口/跳纤/更换", ["smbdi_main", "otu_main"]),
        ("C端 链路down", "A端 REM_FAULT", "",
         "对端客户侧\n查对端客户设备链路", ["remflt_main"]),
        ("GFP-F / BMP·GMP 封装模式", None, None,
         "封装配置\n统一封装模式(NNI对接)", ["gcsf_main"]),
    ]),
    ("10GE WAN 业务", [
        ("C端 RS_LOF", "C端 OPU_CSF\nA端 RLOS/OTRX_ABSENT/RS_LOF", "",
         "A端支路盘↔客户\n查A端支路盘光接口/跳纤/更换", ["rs_main", "rlos_main"]),
        ("C端 B1误码", "A端 RS_SD/RS_ES·SES·UAS_LIMIT", "",
         "A端支路盘段\n查支路盘光接口/跳纤/更换", ["rssd_main", "rslimit_main"]),
        ("C端 RS_LOF", "C端 ODU_AIS", "A端 SM_BDI；C端 OTU_LOF",
         "C端线路盘↔对端\n查C端线路盘光接口/跳纤/更换", ["otu_main", "smbdi_main"]),
    ]),
    ("VC 业务", [
        ("C端 RS_LOF", "A端 RS_LOF/RS_OOF", "",
         "A端支路盘↔客户\n查客户设备光模块/接口、A站支路盘Client口、链路光纤", ["rs_main", "roof_main"]),
        ("", "A端 无RS_LOF", "B站 RS_LOF/RS_OOF",
         "A-B光路\n查A-B光路光功率/损耗、A站线路盘发光模块、两端再生段时钟·J0", ["rs_main", "rlos_main"]),
        ("", "", "RS_SES_LIMIT/ES·BBE·UAS_LIMIT",
         "线路盘/光路\n查线路盘及对端光模块性能(收光/偏置)、光纤衰耗色散", ["rslimit_main"]),
        ("", "", "RS_TIM；两端J0不一致",
         "J0 配置\n核查两端线路盘J0字节与规划值一致\n(段链路误码/衰耗致J0丢失)", ["smtim_main"]),
        ("", "", "B端 MS_EXC/SD或MS_SES·ES·BBE·UAS_LIMIT\nA端 MS_RDI",
         "A-B线路盘段\n查A/B站线路盘光模块与链路质量(衰耗/色散)", ["msexc_main", "msrdi_main"]),
    ]),
    ("MPLS-TP 分组", [
        ("A端 无RLOS/LINK_DOWN", "C端 VC_LOC；A端 VC_RDI", "",
         "PW标签/拥塞\n查PW标签配置、链路拥塞", ["loc_main"]),
        ("", "C端 VC_AIS；中间站点 VP_LOC/VP_AIS", "",
         "LSP层配置\n查有VP告警点的LSP层配置", []),
        ("", "C端 VC_CSF\nA端 RLOS/OTRX_ABSENT\nLINK_LOS/LINK_DOWN", "",
         "A端支路盘↔客户\n查A端支路盘光接口/跳纤/更换", ["ll_main", "ld_main"]),
        ("", "C端 VP_LOC；A端 VP_RDI", "",
         "线路盘LSP层\n查路由点线路盘LSP层配置、线路侧光模块/尾纤", ["loc_main"]),
        ("", "C端 TX_BYTES 异常", "",
         "支路盘/VLAN\n查支路盘TX_BYTES性能、VLAN配置", ["ll_main"]),
    ]),
    ]


def build_fp_main():
    p = Page("fingerprint_main")
    p.add_title("业务类型-告警指纹速查", x=300, y=12, w=700)
    p.add_note("[运维补充: 旧手工图页5-11] 按业务类型横向组织的告警组合→故障点速查(B08 无此组织维度)\n"
               "用法: 取网管告警列表中 客户侧/支路盘/线路盘 三位置告警组合 → 对照表格行定位故障点 → 点击\"处理流程\"列紫色按钮进入对应告警处理流程\n"
               "A端/C端 = 业务两端站; — = 该位置无告警; 封装配置/两端定位法为无位置归属组合, 通栏显示",
               x=60, y=44, w=1150, h=64)

# 每行: (业务类型标签, [指纹条目])  指纹条目 = (客户侧, 支路盘, 线路盘, 故障点/处理, [跳转key])
# 位置无内容填 ""; 支路盘/线路盘均为 None 时该条为无位置归属组合 → 三位置通栏显示
# (模块级: 指纹速查数据同时被 sop_graph_build 指纹诊断复用)

    # ---- 布局: 每业务类型一个表格面板 ----
    X0 = 30
    XS = [30, 240, 510, 770, 1110]          # 五列 x 起点
    WS = [200, 260, 250, 330, 180]          # 客户侧/支路盘/线路盘/故障点/处理流程
    HDRS = ["客户侧表现", "支路盘告警", "线路盘告警", "故障点/处理", "处理流程"]
    HDR_STYLES = [FP_HDR_CUST, FP_HDR_TRIB, FP_HDR_LINE, FP_HDR_FIX, FP_HDR_JUMP]
    JUMP_W, JUMP_H = 88, 40
    Y = 122
    for biz, entries in ROWS:
        # 业务标题条 (通栏)
        p.add_node(f"{biz} · {len(entries)} 条组合", FP_BIZ_BAR, x=X0, y=Y, w=1260, h=26)
        Y += 30
        # 表头行
        for x, w, hdr, sty in zip(XS, WS, HDRS, HDR_STYLES):
            p.add_node(hdr, sty, x=x, y=Y, w=w, h=24)
        Y += 28
        # 指纹条目行
        for cust, trib, line, fix, keys in entries:
            span = trib is None                       # 无位置归属组合 → 三位置通栏
            lines = max(_est_lines(fix, WS[3]),
                        max((_est_lines(cust, WS[0]), _est_lines(trib, WS[1]), _est_lines(line, WS[2]))
                            if not span else (_est_lines(cust, sum(WS[:3]) + 20),)))
            h = 64 if lines >= 3 else 42
            if span:
                p.add_node(cust, FP_CELL_SP, x=XS[0], y=Y, w=sum(WS[:3]) + 20, h=h)
            else:
                for x, w, txt in ((XS[0], WS[0], cust), (XS[1], WS[1], trib), (XS[2], WS[2], line)):
                    p.add_node(txt or "—", FP_CELL, x=x, y=Y, w=w, h=h)
            p.add_node(fix, FP_FIX_CELL, x=XS[3], y=Y, w=WS[3], h=h)
            for j, k in enumerate(keys):
                name = {"rlos_main": "RLOS", "otrx_main": "OTRX_ABSENT", "smbip_main": "SM_BIP8_SD",
                        "pmbip_main": "PM_BIP8_SD", "rs_main": "RS_LOF", "rssd_main": "RS_SD",
                        "rslimit_main": "RS_LIMIT", "otu_main": "OTU_LOF", "smbdi_main": "SM_BDI",
                        "oplm_main": "OPU_PLM", "omsim_main": "OPU_MSIM", "gcsf_main": "GFP_CSF",
                        "ll_main": "LINK_LOS", "locflt_main": "LOC_FAULT", "remflt_main": "REM_FAULT",
                        "roof_main": "RS_OOF", "smtim_main": "SM_TIM", "msexc_main": "MS_EXC",
                        "msrdi_main": "MS_RDI", "loc_main": "LOC", "ld_main": "LINK_DOWN",
                        "pktsd_main": "PACKET_SD"}.get(k, k)
                p.add_node(name, STYLE_JUMP, x=XS[4] + min(j, 1) * (JUMP_W + 4), y=Y + (h - JUMP_H) // 2,
                           w=JUMP_W, h=JUMP_H, link=k)
            Y += h + 4
        Y += 16

    # 页尾说明(跳转到降噪页)
    p.add_node("返回: 业务中断排查-告警收集与降噪 (参考跳转入口)", STYLE_JUMP,
               x=X0, y=Y + 10, w=360, h=45, link="intr_denoise")
    return p


# ---- 本模块注册表 ----
PAGES = [
    ("fingerprint_main", "业务类型-告警指纹速查", build_fp_main),
]
INDEX_ENTRIES = [
    ('业务类型-告警指纹速查\n(速查, 源旧手工图页5-11)', "fingerprint_main", "left"),
]
