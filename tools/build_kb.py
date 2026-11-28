#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_kb.py — 将《OTNPOTN 系列产品 告警与性能参考 B08.pdf》拆解为 Obsidian 知识库。

输出: OTN告警性能知识库/
  - 00-概述/          第1,2,3,5章
  - 01-告警信号流/    第4章
  - 02-告警处理/      第6章 告警笔记
  - 03-性能处理/      第7章 性能笔记
  - 04-附录/          附录 A-F
  - MOC-首页索引.md
  - README.md
  - .obsidian/

章节页码边界全部基于 PDF 书签(TOC)动态定位，换新版本(如 B09)无需改页码。

用法: python3 build_kb.py
"""

import fitz
import re
import json
from pathlib import Path

# 项目根目录 (tools/ 下运行也能定位资料/输出)
_PROJ_ROOT = Path(__file__).resolve().parent.parent
# ============================================================
# 配置
# ============================================================
MANUALS = {
    "B08": {
        "pdf": "OTNPOTN 系列产品 告警与性能参考 B08.pdf",
        "doc_name": "《OTNPOTN 系列产品 告警与性能参考 B08》",
        "vault": "OTN告警性能知识库",
        "alarm_ch": "6", "perf_ch": "7",
        "strip_dots": False,
        "subheadings": ["含义", "告警级别", "对系统的影响", "对系统影响", "可能原因", "相关告警", "处理步骤"],
        "header_noise": ["OTN/POTN 系列产品告警与性能参考"],
        "severity_in_table": False,
        "acronym_appendix": "F",
    },
    "780CD-A02": {
        "pdf": "FonsWeaver 780 CD 自动交换光网络节点设备 告警与性能参考 A02.pdf",
        "doc_name": "《FonsWeaver 780 CD 自动交换光网络节点设备 告警与性能参考 A02》",
        "vault": "FonsWeaver告警性能知识库",
        "alarm_ch": "7", "perf_ch": "8",
        "strip_dots": False,
        "subheadings": ["含义", "告警属性", "告警级别", "告警类型", "对系统的影响", "对系统影响",
                        "可能原因", "相关告警", "处理步骤", "背景信息"],
        "header_noise": ["FonsWeaver 780 CD 自动交换光网络节点设备告警与性能参考",
                         "FonsWeaver 780 CD 自动交换光网络节点设备 告警与性能参考"],
        "severity_in_table": True,   # 「告警属性」表: 告警级别/告警类型 两列
        "acronym_appendix": "A",
        "subhead_variant": True,     # 「处理步骤（个别光口…/各光口…）」括号变体归一 (MS_SD 族
                                      # 曾因变体头未识别致 subsections 缺处理步骤 → SOP/图页缺失)
    },
    "780CDE-A02": {
        "pdf": "FonsWeaver 780CDE 自动交换光网络节点设备 告警与性能参考 A02.pdf",
        "doc_name": "《FonsWeaver 780CDE 自动交换光网络节点设备 告警与性能参考 A02》",
        "vault": "FonsWeaver告警性能知识库",
        "alarm_ch": "7", "perf_ch": "8",
        "strip_dots": False,
        "subheadings": ["含义", "告警属性", "告警级别", "告警类型", "对系统的影响", "对系统影响",
                        "可能原因", "相关告警", "处理步骤", "背景信息"],
        "header_noise": ["FonsWeaver 780CDE 自动交换光网络节点设备告警与性能参考",
                         "FonsWeaver 780CDE 自动交换光网络节点设备 告警与性能参考"],
        "severity_in_table": True,
        "acronym_appendix": "A",
        "subhead_variant": True,     # 同 780CD-A02: 处理步骤括号变体归一
    },
    "780B-C": {
        "pdf": "FonsWeaver 780B 自动交换光网络节点设备 告警与性能参考 C.pdf",
        "doc_name": "《FonsWeaver 780B 自动交换光网络节点设备 告警与性能参考 C》",
        "vault": "FonsWeaver告警性能知识库",
        "alarm_ch": "3", "perf_ch": "4",
        "strip_dots": True,          # 条目代码 .MS_EXC. 剥点号
        "subheadings": ["相关信息", "含义", "对系统的影响", "对系统影响",
                        "可能原因", "相关告警", "处理步骤", "背景信息"],
        "header_noise": ["FonsWeaver 780B 自动交换光网络节点设备告警与性能参考",
                         "FonsWeaver 780B 自动交换光网络节点设备 告警与性能参考"],
        "severity_in_table": False,  # 长格式: 紧急告警/主要告警
        "acronym_appendix": None,   # 780B 无缩略语附录
        "subhead_variant": True,     # 同 780CD-A02: 处理步骤括号变体归一
    },
    "FW-UNION": {
        # 三手册并集 (fw_merge_kb.py 产物), 概念章节/页码取 CD 版
        "pdf": "FonsWeaver 780 CD 自动交换光网络节点设备 告警与性能参考 A02.pdf",
        "doc_name": "《FonsWeaver 780 系列 告警与性能参考》",
        "vault": "FonsWeaver告警性能知识库",
        "alarm_ch": "7", "perf_ch": "8",
        "strip_dots": False,
        "subheadings": ["含义", "告警属性", "告警级别", "告警类型", "对系统的影响", "对系统影响",
                        "可能原因", "相关告警", "处理步骤", "背景信息", "相关信息"],
        "header_noise": ["FonsWeaver 780 CD 自动交换光网络节点设备告警与性能参考",
                         "FonsWeaver 780 CD 自动交换光网络节点设备 告警与性能参考",
                         "FonsWeaver 780CDE 自动交换光网络节点设备告警与性能参考",
                         "FonsWeaver 780CDE 自动交换光网络节点设备 告警与性能参考",
                         "FonsWeaver 780B 自动交换光网络节点设备告警与性能参考",
                         "FonsWeaver 780B 自动交换光网络节点设备 告警与性能参考"],
        "severity_in_table": True,
        "acronym_appendix": "A",
    },
    "CT600-D05": {
        # CiTRANS 600 系列 (OTN/POTN/SPN 融合族), 独立第三库
        "pdf": "CiTRANS 600系列产品 告警与性能参考 D05.pdf",
        "doc_name": "《CiTRANS 600系列产品 告警与性能参考 D05》",
        "vault": "CiTRANS600告警性能知识库",
        "alarm_ch": "6", "perf_ch": "8",
        "event_ch": "7",             # 第7章 事件处理 (B08/FW 无此章型)
        "alarm_end_kw": "事件处理",   # 告警章文本流终止边界 = 下一章标题关键字
        "strip_dots": False,
        "normalize_entry_name_ws": True,  # 条目名内空白压缩 (6.156 斜杠四合一书签跨行)
        "subhead_variant": True,          # 「处理步骤-支路盘告警」等后缀变体归一并多段合并
                                          # (B08/FW 存在同类行但历史上按正文解析, 为保其产物
                                          #  稳定不回溯改语义, 故仅 D05 启用)
        "severity_tokens": True,          # 多级提取: 级别值独立成行精确匹配, 支持家族条目
                                          # 一条多级(H"<紧急/次要>")与「通信中断」非标级别,
        "biz_extra": True,                # 追加 CT600 专属业务类型族表 (SPN/L3/CES/E1 等)
        # —— generate_kb 侧配置 ——
        "vault_layout": "ct600",
        "concept_chapters": [             # (L1章号, 文件名, 笔记标题) → 00-概述/
            ("1", "告警基础概念.md", "第1章 概述"),
            ("2", "告警定位.md", "第2章 告警定位"),
            ("3", "保护倒换触发条件.md", "第3章 保护倒换触发条件/告警"),
            ("5", "告警性能基本操作.md", "第5章 告警/性能基本操作"),
        ],
        "appx_names": {                   # 附录文件名映射
            "A": "A-缩略语.md",
            "B": "B-MTN开销简介.md",
        },
        # —— MOC/README 文案 (ct600 布局参数化; CT 值=参数化前硬编码原串) ——
        "display_name": "CiTRANS 600 告警与性能知识库",
        "product_line": "用于快速查询烽火通信 CiTRANS 600 系列（OTN/POTN/SPN 融合族，覆盖 CiTRANS 610A～690 E30 共 12 个型号族）设备的告警、事件与性能信息。",
        "concept_blurb": "概述/告警定位/保护倒换触发条件/基本操作",
        "collision_note": "### 2. 与 OTN/FW 库撞码说明\n本库告警代码与 OTN/POTN B08 库高度同族（AU_AIS/AU_LOP/E1_LOS 等）。三库经统一向导索引并存，同名代码在向导中呈现为多库候选；比对结论见仓库 `docs/CiTRANS600同名告警比对清单.md`。",
        "severity_in_table": True,   # 「告警属性」表: 表头在前、级别/类型值在后
        "acronym_appendix": "A",
        "subheadings": ["含义", "告警含义", "告警属性", "告警级别", "告警类型", "背景信息",
                        "对系统的影响", "对系统影响", "可能原因", "相关告警", "处理步骤",
                        "事件级别"],
        "header_noise": ["CiTRANS 600 系列产品告警与性能参考",
                         "CiTRANS 600系列产品告警与性能参考"],
    },
    "R800-A02": {
        # CiTRANS R800/R8000 系列 (R800 世代), 独立第四库
        # 勘察底账: docs/CiTRANSR800手册研究-适配评估.md (558页, 285告警/196性能, 无事件章)
        "pdf": "CiTRANS R800 R8000 系列产品 告警与性能参考 中文 A02.pdf",
        "doc_name": "《CiTRANS R800 R8000 系列产品 告警与性能参考 中文 A02》",
        "vault": "CiTRANSR800告警性能知识库",
        "alarm_ch": "4", "perf_ch": "5",   # 无事件章 (D05 第7章为 D05 特有章型, R800 不存在)
        "strip_dots": False,
        "normalize_entry_name_ws": True,   # 条目名内空白压缩 (书签名带尾随空格)
        "subhead_variant": True,           # 「处理步骤-…」后缀变体归一并多段合并 (同 D05)
        "severity_tokens": True,           # 级别值独立成行 + 家族条目一条多级 + 「通信中断」非标级别
        "biz_extra_tables": ["CT600_BIZ_EXTRA", "R800_BIZ_EXTRA"],
        # —— generate_kb 侧配置 ——
        "vault_layout": "ct600",
        "concept_chapters": [             # (L1章号, 文件名, 笔记标题) → 00-概述/
            # 注: 第2章告警信号流不在此列 —— 由通用 01-告警信号流 拆分逻辑按章号动态承接
            ("1", "告警基础概念.md", "第1章 概述"),
            ("3", "告警性能基本操作.md", "第3章 告警/性能基本操作"),
        ],
        "appx_names": {                   # 附录文件名映射
            "A": "A-缩略语.md",
        },
        # —— MOC/README 文案 (ct600 布局参数化) ——
        "display_name": "CiTRANS R800/R8000 告警与性能知识库",
        "product_line": "用于快速查询烽火通信 CiTRANS R800/R8000 系列设备的告警与性能信息。",
        "concept_blurb": "概述/告警性能基本操作",
        "collision_note": "### 2. 与 OTN/FW/CT 库撞码说明\n本库告警代码与 OTN/FonsWeaver/CiTRANS600 三库高度同族（240/285 同码）。四库经统一向导索引并存，同名代码在向导中呈现为多库候选；比对结论见仓库 `docs/CiTRANSR800同名告警比对清单.md`。",
        "severity_in_table": True,   # 「告警属性」表: 表头在前、级别/类型值在后
        "acronym_appendix": "A",
        "subheadings": ["含义", "告警含义", "告警属性", "告警级别", "告警类型", "背景信息",
                        "对系统的影响", "对系统影响", "可能原因", "相关告警", "处理步骤"],
        "header_noise": ["R800/R8000 系列产品告警与性能参考"],
    },
}
PDF_PATH = str(_PROJ_ROOT / MANUALS["B08"]["pdf"])
VAULT_DIR = _PROJ_ROOT / "OTN告警性能知识库"
SOURCE_DOC_NAME = MANUALS["B08"]["doc_name"]
CFG = MANUALS["B08"]

# 全局：所有 TOC 章节（供 parse_entries 判断章节边界）
sections_global = []

# 需要清理的页眉/页脚模式（重复出现的噪音）
HEADER_NOISE = [
    "OTN/POTN 系列产品告警与性能参考",
]
# 章节页眉（如 "6 告警处理"、"7 性能处理"；alternation 覆盖三套手册全部一级章名）
CHAPTER_HEADER_RE = re.compile(r'^[1-8]\s+(概述|告警抑制关系|告警/性能线路号|告警定位|保护倒换触发条件/告警|告警信号流|监控告警和性能|告警/性能基本操作|告警处理|事件处理|性能处理|SDH)\s*$')
# PDF 批注噪音：B08 PDF 经批阅工具标注，"作者+日期" 戳记与版本戳散落于文本层
ANNOT_STAMP_RE = re.compile(r'^[\w.\-]+ \d{4}-\d{2}-\d{2}$')      # 如 "zhangxiaohui 2026-08-13"
VERSION_STAMP_RE = re.compile(r'^手册版本：[A-Z]/\d+$')            # 如 "手册版本：B/08"

# 告警/性能条目子标题（统一映射）
SUBHEADINGS = [
    "含义",
    "告警级别",
    "对系统的影响",
    "对系统影响",        # 变体
    "可能原因",
    "相关告警",
    "处理步骤",
]
# 子标题归一化映射
SUBHEAD_NORMALIZE = {
    "对系统影响": "对系统的影响",
    "告警含义": "含义",          # CT600 D05: CONTEXT_FAIL 等个别条目用「告警含义」
    "事件级别": "告警级别",       # CT600 D05 第7章: 事件条目级别字段归一到告警级别
}

# 业务类型识别（按告警名前缀）
BUSINESS_TYPES = [
    ("SDH/VC",     [r"^AU_", r"^TU_", r"^HP_", r"^MS_", r"^RS_", r"^STM", r"^VC_", r"^VC4", r"^LOF", r"^LOS", r"^RLOS", r"^LOM", r"^TIM", r"^SLM", r"^EXC", r"^SD_", r"^B[0-9]+", r"^MFI", r"^FEBE", r"^FERF"]),
    ("OTN/OTU/ODU",[r"^OTU_", r"^ODU_", r"^OPU_", r"^OTUk", r"^ODUk", r"^OPUk", r"^FEC", r"^IAE", r"^BDI_", r"^TTI", r"^CSF", r"^GCC", r"^ASCI"]),
    ("以太网/GE",   [r"^GE", r"^10GE", r"^40GE", r"^100GE", r"^ETH", r"^MAC", r"^PHY", r"^PCS", r"^PMA", r"^RS_FEC", r"^ALIGNMENT", r"^8B10B", r"^CRC", r"^MFI", r"^HI_BIP", r"^ETHER", r"^LINK", r"^PORT_UNAVAILABLE"]),
    ("MPLS-TP/分组",[r"^MPLS", r"^LSP", r"^PW", r"^OAM", r"^LM", r"^DM", r"^LB", r"^LOCK", r"^CSF", r"^APS"]),
    ("光层/光监控", [r"^OSC_", r"^OSC_", r"^OCH", r"^OMS", r"^OTS", r"^OA_", r"^RAMAN", r"^VOA", r"^OBA", r"^OPA", r"^OPT", r"^OCH_", r"^TMP", r"^WDM", r"^LASER", r"^TX_POWER", r"^RX_POWER", r"^OCI", r"^FDI", r"^BDI"]),
    ("时钟/同步",   [r"^1PPS", r"^SYNC", r"^CLK", r"^TIMING", r"^DNU", r"^S[1-4][NM]", r"^EXT", r"^FREQ", r"^PTP", r"^ANNOUNCE", r"^DELAY"]),
    ("电源/风扇",   [r"^POWER", r"^FAN", r"^BAK_", r"^BACKUP", r"^BOARD_POWER", r"^ADC_", r"^5V", r"^TEMP", r"^ENV"]),
    ("保护/APS",    [r"^APS", r"^PROTECTION", r"^PS", r"^MSP", r"^SNCP"]),
]

def detect_business_type(name):
    """根据告警/性能名推断业务类型 (内置表全手册共用; 手册配置追加族表参与匹配:
    biz_extra=True → CT600_BIZ_EXTRA (兼容旧键), biz_extra_tables=[表名...] → 依序叠加多张)"""
    names = CFG.get("biz_extra_tables")
    if names is None:
        names = ["CT600_BIZ_EXTRA"] if CFG.get("biz_extra") else []
    tables = BUSINESS_TYPES + [t for n in names for t in globals().get(n, [])]
    return _match_biz(name, tables)

def _match_biz(name, tables):
    for btype, patterns in tables:
        for pat in patterns:
            if re.search(pat, name):
                return btype
    return "其他"

# CiTRANS 600 特有代码家族的补充归类 —— 仅当手册配置了 biz_extra 才参与匹配,
# 追加在内置表之后 (先到先得), 故对未配置的老手册输出零影响
CT600_BIZ_EXTRA = [
    ("SPN/MTN",      [r"^MTN_", r"^RING_", r"^WRAPPING", r"^GID_MISMATCH"]),
    ("分组/MPLS-TP扩展",[r"^VP_", r"^VS_", r"^VPLB", r"^VSLB", r"^VCLB", r"^VPWS",
                      r"^PJEN_", r"^PJEP_", r"^RPJEN", r"^RPJEP"]),
    ("路由/L3",       [r"^ISIS", r"^BGP", r"^BFD", r"^OSPF", r"^VRRP", r"^IPV[46]_VRF",
                      r"^VRF_", r"^ECMP", r"^PCC", r"^PREFIX_", r"^SID_", r"^IPFRR",
                      r"^HYFRR", r"^VPNFRR", r"^L3_", r"^ARP", r"^BRIDGE"]),
    ("CES/E1电路仿真", [r"^CES", r"^CSES", r"^E1_", r"^CONTEXT", r"^RCONTEXT"]),
    ("SDH扩展",       [r"^LP_", r"^ES_", r"^SES_", r"^UAS_", r"^BBE_", r"^REI_", r"^FE_"]),
    ("时钟/同步",      []),   # 占位说明: 时钟族命中内置表, 此处不重复
    ("时钟/同步补充",   [r"^CLOCK", r"^ESMC", r"^FPLL"]),
    ("保护倒换操作",   [r"^FORCE_SWITCH", r"^MANUAL_SWITCH", r"^CUR_LOCK"]),
    ("性能计数器",     [r"^(RX|TX)_", r"^PACKDEL", r"^PDELY", r"^PDELAY", r"^STAT_", r"^FOLLOW"]),
    ("设备/资源",      [r"^BOARD_", r"^CARD_", r"^CPU", r"^MEMORY", r"^DISK", r"^VOLT",
                      r"^DCVOL", r"^MEM_USE", r"^MODULE_", r"^PORT_", r"^NE_", r"^BMC",
                      r"^ACCESS_CAPACITY", r"^ALN_ERR", r"^CFG_", r"^CFMOAM", r"^OUTSIDE",
                      r"^TOD", r"^LAG", r"^LOOP", r"^IOP_", r"^COMFAIL", r"^MCOMFAIL",
                      r"^NECOMFAIL", r"^DYING_GASP", r"^LTIE", r"^LTI$", r"^MON",
                      r"^MAIN_STANDBY", r"^MECH_ELEC"]),
]

# CiTRANS R800/R8000 特有代码家族的补充归类 —— 经 biz_extra_tables 叠加在 CT600_BIZ_EXTRA
# 之后 (先到先得, 与三库共有代码保持 D05 同归组), 只覆盖 A02 新增族 (spike 未命中 63 告警+13 性能)
R800_BIZ_EXTRA = [
    ("FLEXE 灵活以太", [r"^FLEXE"]),
    ("路由/L3",       [r"^V[46]_"]),   # V4_ARP_*/V6_NDP_*/V4_R_EXC 等 IPv4/IPv6 控制面
    ("设备/资源",      [r"^MCC", r"^OTRX", r"^STORAGECARD", r"^PROCESS_", r"^SYS_",
                      r"^UNCORR", r"^SHUT_", r"^RACK_POWER", r"^MEM_UTILIZATION",
                      r"^RAM_UTILIZATION", r"^SMART_FAN", r"^IOP$", r"^OOCR",
                      r"^CRITICAL_EVENT"]),
    ("交换/主控",      [r"^SW_FAIL", r"^SWR$", r"^SWTR$", r"^SWITCH_", r"^M_SWITCH",
                      r"^REF_"]),
    ("性能计数器",     [r"^PACK", r"^FRAGMENT", r"^JABBER"]),
]

# 告警级别关键词（从正文推断）
SEVERITY_KEYWORDS = {
    "紧急告警": "紧急",
    "主要告警": "主要",
    "次要告警": "次要",
    "提示告警": "提示",
    "警告告警": "警告",
}

# ============================================================
# 文本清理
# ============================================================
def clean_text(text):
    """清理页眉页脚、孤立页码等噪音"""
    lines = text.split('\n')
    cleaned = []
    for line in lines:
        s = line.strip()
        if not s:
            cleaned.append("")
            continue
        # 跳过已知页眉 (基础 + 手册级)
        if s in HEADER_NOISE or s in CFG["header_noise"]:
            continue
        # 跳过章节页眉（如 "6 告警处理"）
        if CHAPTER_HEADER_RE.match(s):
            continue
        # 跳过孤立页码（纯数字，通常单独一行）
        if re.match(r'^\d{1,4}$', s):
            continue
        # 跳过 PDF 批注戳记（作者+日期）与内嵌版本戳
        if ANNOT_STAMP_RE.match(s) or VERSION_STAMP_RE.match(s):
            continue
        cleaned.append(line)
    # 合并连续空行
    result = []
    prev_empty = False
    for line in cleaned:
        if line == "":
            if not prev_empty:
                result.append("")
            prev_empty = True
        else:
            result.append(line)
            prev_empty = False
    return '\n'.join(result).strip()

# ============================================================
# 章节边界提取
# ============================================================
def get_sections_by_toc(doc, toc):
    """按 TOC 书签提取各节的页码范围 [start_page_1indexed, end_page_1indexed)"""
    # toc: list of (level, title, page)  page 是 1-indexed
    # 计算每个条目的结束页 = 下一个同级或上级条目的起始页
    sections = []
    for i, (level, title, page) in enumerate(toc):
        # 找结束页：下一个 level <= current 的条目
        end_page = doc.page_count + 1
        for j in range(i + 1, len(toc)):
            l2, t2, p2 = toc[j]
            if l2 <= level:
                end_page = p2
                break
        sections.append({
            'level': level,
            'title': title.strip(),
            'start': page,       # 1-indexed
            'end': end_page,     # exclusive (1-indexed)
        })
    return sections

def find_chapter(sections, title_keyword):
    """按标题关键词定位 L1 章节，返回 (start, end) 页码（1-indexed, end exclusive）。
    用于动态获取第6/7章等边界，避免换 PDF 版本时硬编码页码。"""
    for s in sections:
        if s['level'] == 1 and title_keyword in s['title']:
            return s['start'], s['end']
    raise ValueError(f"未在 TOC 中找到 L1 章节: {title_keyword}")

def resolve_entry_end(sections, start_page, end_keyword, doc):
    """条目整章文本流的终止页 —— 与旧版 parse_entries 内联关键字扫描语义逐位一致：
    找不到含关键字的后续 L1 时回退 doc.page_count (注意不是 page_count+1,
    该差一位决定尾部物理末页是否纳入文本流, 是既有产物的既成事实, 必须保真)。"""
    for s in sections_global or sections:
        if s['level'] == 1 and s['start'] > start_page and end_keyword in s['title']:
            return s['start']
    return doc.page_count

def extract_section_text(doc, section):
    """提取一个 section 的文本（跨页拼接，物理页索引）"""
    texts = []
    for p in range(section['start'] - 1, min(section['end'] - 1, doc.page_count)):
        texts.append(doc[p].get_text())
    raw = '\n'.join(texts)
    return clean_text(raw)

# ============================================================
# 告警/性能条目解析
# ============================================================
# 条目类型 → 手册配置里的章号键
_TYPE_CH_KEY = {"告警": "alarm_ch", "事件": "event_ch", "性能": "perf_ch"}

def parse_entries(doc, entries_meta, entry_type, end_page=None):
    """
    按整章文本流切分告警/事件/性能条目。

    问题：51 个页面含多个条目（同页多个 "6.N"），按页边界提取会丢失
    同页第一个条目的文本。改为：提取整章全部页文本，在文本流中按
    "6.N" / "7.N" 编号标题正则定位每个条目的起点，切分到下一个条目。

    名称分离：TOC 条目按编号严格递增（6.1, 6.2, ..., 6.10, 6.11），
    标题形如 "6.{N}{NAME}"（编号与名称无分隔粘连）。用序号 i 反推前缀切分。

    end_page: 整章终止页（1-indexed, exclusive）。CT600 D05 告警章的下一章
    是「事件处理」而非性能处理，边界必须由 main() 显式传入；缺省时退回
    老关键字扫描逻辑（告警→「性能处理」，其余→「附」），老手册行为不变。
    """
    chapter_num = CFG[_TYPE_CH_KEY[entry_type]]
    if not entries_meta:
        return []

    # 1) 提取整章文本（从第一个条目起始页到本章节末尾）
    start_page = entries_meta[0]['start']
    # 本章节结束页 = 下一个一级章节的起始页（动态按标题定位，不硬编码页码）
    if end_page is None:
        end_page = doc.page_count
        end_keyword = ("性能处理" if entry_type == "告警" else "附")
        for s in sections_global:
            if s['level'] == 1 and s['start'] > start_page and end_keyword in s['title']:
                end_page = s['start']
                break

    full_text_parts = []
    for p in range(start_page - 1, min(end_page - 1, doc.page_count)):
        full_text_parts.append(doc[p].get_text())
    full_text = '\n'.join(full_text_parts)

    # 2) 为每个条目构建名称，并记录其编号
    entry_specs = []  # (number, name, title)
    for i, em in enumerate(entries_meta, 1):
        title = em['title']
        prefix = f"{chapter_num}.{i}"
        if title.startswith(prefix):
            name = title[len(prefix):].strip()
        else:
            name = re.sub(rf'^{chapter_num}\.\d+', '', title).strip()
        if CFG["strip_dots"]:
            name = name.strip(".")
        if CFG.get("normalize_entry_name_ws"):
            # CT600 D05: 斜杠四合一等书签跨行/夹空格 → 压缩为连续名, 文件名对齐 OTN 先例
            name = re.sub(r'\s+', '', name)
        if name:
            entry_specs.append((i, name, title))

    # 3) 在整章文本中定位每个条目的位置
    #    条目标题在正文中形如 "6.1\n1PPS_LOS" 或 "6.10\nBACKUP_FAULT"
    #    用正则找 "{chapter_num}.{number}" 后跟（换行）名称
    #    为避免 "6.1" 匹配到 "6.10"，用负向断言
    positions = []  # (start_pos, number, name)
    for number, name, title in entry_specs:
        # 构造匹配 "6.{number}" 且后面不是更多数字
        pat = re.compile(rf'{chapter_num}\.{number}(?!\d)')
        matches = list(pat.finditer(full_text))
        if not matches:
            positions.append((None, number, name))
            continue
        # 在匹配点附近确认名称出现（容错：名称可能在同行或下一行）
        best = None
        for m in matches:
            window = full_text[m.end():m.end() + len(name) + 10]
            if name[:5] in window:  # 名称前5字符应在标题后出现
                best = m
                break
        if best is None:
            best = matches[0]
        positions.append((best.start(), number, name))

    # 4) 按位置排序并切分文本块
    valid = [(pos, num, name) for pos, num, name in positions if pos is not None]
    valid.sort(key=lambda x: x[0])

    results = []
    for idx, (pos, number, name) in enumerate(valid):
        # 块结束位置 = 下一个条目起点
        end_pos = valid[idx + 1][0] if idx + 1 < len(valid) else len(full_text)
        block = full_text[pos:end_pos]
        block = clean_text(block)

        # 估算源页码：根据 pos 在整章文本中的比例
        approx_page = start_page + int((pos / len(full_text)) * (end_page - start_page)) if len(full_text) else start_page
        # 用 TOC 记录的精确页码更准
        exact_page = entries_meta[number - 1]['start'] if number - 1 < len(entries_meta) else approx_page

        subs = split_subsections(block, name)

        # 推断告警级别
        severity = ""
        sev_src = [subs.get("告警级别", ""), subs.get("告警属性", "")]
        if CFG.get("severity_tokens"):
            # CT600 D05 模式: 级别值可能为「通信中断」等非标准词, 且家族条目
            # (HP_PLM/HP_SLM、M_系列28码表)为逐代码行式表、一条含多个级别。
            # 注意: 「告警级别/告警类型」也在子标题白名单内, 表头行会各自成节,
            # 级别/类型值落在其后的节体中 —— 故扫描三节并集。
            # 只认「独立成行的级别词」(值列的排版形态), 去重后按固定档位序输出;
            # 零命中再走老兜底。老手册(未启用)行为不变。
            _RANK = {"紧急": 0, "主要": 1, "次要": 2, "提示": 3, "警告": 4, "通信中断": 5}
            _found = []

            def _collect(keys):
                toks = []
                for key in keys:
                    for ln in (subs.get(key, "") or "").split('\n'):
                        tok = ln.strip().rstrip('。')
                        if tok in _RANK and tok not in toks:
                            toks.append(tok)
                return toks

            # 先扫级别/属性/类型三节; 零命中时回扫含义节 —— 处理 M_系列这类
            # 表6-3 整表嵌在含义内、属性节仅「参见表6-3」的家族条目
            _found = _collect(["告警级别", "告警属性", "告警类型"])
            if not _found:
                _found = _collect(["含义"])
            if _found:
                severity = "/".join(sorted(_found, key=lambda t: _RANK[t]))
        else:
            for sev_text in sev_src:
                for kw, label in SEVERITY_KEYWORDS.items():
                    if kw in sev_text:
                        severity = label
                        break
                if severity:
                    break
        if not severity:  # 短词兜底 (CD「告警属性」表内级别单独成行/长格式含短词)
            for label in ("紧急", "主要", "次要", "提示", "警告"):
                if any(label in s for s in sev_src if s):
                    severity = label
                    break
        if not severity:
            for kw, label in SEVERITY_KEYWORDS.items():
                if kw in block[:600]:
                    severity = label
                    break
        if not severity:
            for label in ("紧急", "主要", "次要", "提示", "警告"):
                if label in block[:600]:
                    severity = label
                    break

        biz_type = detect_business_type(name)

        results.append({
            'name': name,
            'number': number,
            'type': entry_type,
            'business_type': biz_type,
            'severity': severity,
            'subsections': subs,
            'page': exact_page,
            'raw': block,
        })

    # 5) 处理未定位到文本的条目（极少见）
    for pos, number, name in positions:
        if pos is None:
            em = entries_meta[number - 1]
            section = {'level': 2, 'title': em['title'], 'start': em['start'], 'end': em['end']}
            raw = extract_section_text(doc, section)
            subs = split_subsections(raw, name)
            results.append({
                'name': name, 'number': number, 'type': entry_type,
                'business_type': detect_business_type(name), 'severity': '',
                'subsections': subs, 'page': em['start'], 'raw': raw,
            })

    results.sort(key=lambda x: x['number'])
    return results

def split_subsections(text, entry_name):
    """
    将条目文本按子标题切分。
    子标题: 含义/告警级别/对系统的影响/可能原因/相关告警/处理步骤 等 (按手册 CFG 白名单)
    返回 dict {子标题: 内容}

    CT600 D05 扩展 (2026-08-27):
    - 子标题带后缀变体: 「处理步骤-支路盘告警」「处理步骤（线路各光口均存在MS_SD告警）」
      → 归一到基础名, 同名小节多次出现时合并保留, 并在段首注入【原始小节头】标记防段落语义丢失;
    - 「告警含义」→含义、「事件级别」→告警级别 经 SUBHEAD_NORMALIZE 归一。
    老手册路径: 精确命中行为与旧实现逐字节一致 (基线 diff 验证)。
    """
    _SUBHEADS = CFG["subheadings"]
    lines = text.split('\n')

    # 去掉开头标题行（条目编号 + 名称）
    # 正文起点: 优先找条目编号行 (7.1 / 3.10) 之后 —— 兼容 780B「相关信息」表在含义之前;
    # 找不到编号行则退回找「含义」
    start_idx = 0
    ch_set = {CFG["alarm_ch"], CFG["perf_ch"]}
    if CFG.get("event_ch"):
        ch_set.add(CFG["event_ch"])
    ch_nums = "".join(sorted(ch_set))
    for i, line in enumerate(lines):
        if re.match(rf"^[{ch_nums}]\.\d+$", line.strip()):
            start_idx = i + 1
            break
    else:
        for i, line in enumerate(lines):
            if line.strip() == "含义":
                start_idx = i
                break
        else:
            return {"含义": text.strip()}

    def _match_subhead(s):
        """识别子标题行。返回 (归一基础名, 原始变体行或None); 非子标题返回 None。"""
        if s in _SUBHEADS:
            return SUBHEAD_NORMALIZE.get(s, s), None
        # 后缀变体: 基础名 + '-'/'—'/'－'/'（'/'(' 分隔 (如 处理步骤-支路盘告警)
        # 仅手册显式启用时生效 —— 老手册历史数据按正文解析, 关闭以保产物逐字节稳定
        if not CFG.get("subhead_variant"):
            return None
        for sh in sorted(_SUBHEADS, key=len, reverse=True):
            if len(s) > len(sh) and s.startswith(sh) and s[len(sh)] in '-—－（(':
                return SUBHEAD_NORMALIZE.get(sh, sh), s
        return None

    body_lines = lines[start_idx:]
    current_head = None
    current_buffer = []

    if CFG.get("subhead_variant"):
        # —— CT600 D05 路径: 变体归一 + 同名小节多段合并 (后到不覆盖, 保两套流程并存)
        parts_by_head = {}   # head -> [chunk, ...]

        def _flush():
            if current_head is None:
                return
            chunk = '\n'.join(current_buffer).strip()
            parts_by_head.setdefault(current_head, []).append(chunk)

        for line in body_lines:
            s = line.strip()
            hit = _match_subhead(s)
            if hit is not None:
                base, variant = hit
                _flush()
                current_head = base
                # 变体分段: 段首注入【原始小节头】标记, 保住「支路盘/线路盘两套流程」类语义
                current_buffer = ([f"【{variant}】"] if variant else [])
            else:
                if current_head is not None:
                    current_buffer.append(line)

        _flush()
        return {h: '\n\n'.join(chunks).strip() for h, chunks in parts_by_head.items()}

    # —— 老 手 册 路 径 (B08 / FW): 与旧实现逐字节一致, 重复小节头保持旧「后到覆盖」
    subsections = {}

    for line in body_lines:
        s = line.strip()
        # 检查是否是子标题
        normalized = SUBHEAD_NORMALIZE.get(s, s)
        if s in _SUBHEADS:
            # 保存上一个子节
            if current_head is not None:
                subsections[current_head] = '\n'.join(current_buffer).strip()
            current_head = normalized
            current_buffer = []
        else:
            if current_head is not None:
                current_buffer.append(line)
            # else: 标题区域，丢弃

    # 收尾
    if current_head is not None:
        subsections[current_head] = '\n'.join(current_buffer).strip()

    return subsections

# ============================================================
# 缩略语提取（附录 F）
# ============================================================
def extract_acronyms(doc, sections):
    """
    从附录 F 提取缩略语表。
    实际格式为三行一组：缩写 / 英文全称 / 中文全称，例如：
        ACB
        Air Circuit Breaker
        空气断路器
    返回 ({缩写: "英文 中文"}, 全文)
    """
    letter = CFG.get("acronym_appendix")
    if not letter:
        return {}, ""
    for s in sections:
        if letter in s['title'] and '缩略' in s['title']:
            text = extract_section_text(doc, s)
            acronyms = {}
            lines = [ln.strip() for ln in text.split('\n') if ln.strip()]
            # 跳过标题行 "附录F" "缩略语"
            j = 0
            while j < len(lines) - 2:
                abbr = lines[j]
                eng = lines[j + 1]
                chn = lines[j + 2]
                # 缩写行：大写字母/数字/连字符为主，长度合理
                if (re.match(r'^[A-Z][A-Z0-9_/\-\.]{0,19}$', abbr)
                        and not re.search(r'[\u4e00-\u9fff]', abbr)
                        and re.search(r'[a-zA-Z]', eng)):
                    full = f"{eng}（{chn}）" if chn else eng
                    acronyms[abbr] = full
                    j += 3
                else:
                    j += 1
            return acronyms, text
    return {}, ""

# ============================================================
# Markdown 生成
# ============================================================
def safe_filename(name):
    """生成安全的文件名"""
    # 替换文件系统不允许的字符
    return re.sub(r'[\\/:*?"<>|]', '_', name).strip()

def linkify_alarm_names(text, all_alarm_names):
    """将文本中出现的其他告警名转为 [[链接]]"""
    if not text:
        return text
    # 按长度降序排序，避免短名先匹配
    sorted_names = sorted(set(all_alarm_names), key=len, reverse=True)
    result = text
    for name in sorted_names:
        # 避免重复链接、避免链接自身标题
        # 用负向断言确保不是已有的 [[ 内部
        # 简化：直接替换，但跳过已在 [[ ]] 中的
        pattern = r'(?<!\[\[)(' + re.escape(name) + r')(?!\]\])'
        # 避免过度链接：只链接大写为主的告警名（长度>=4）
        if len(name) >= 4 and re.match(r'^[A-Z]', name):
            result = re.sub(pattern, f'[[{name}]]', result)
    return result

def generate_entry_md(entry, all_names_set):
    """生成单个告警/性能笔记的 Markdown"""
    name = entry['name']
    subs = entry['subsections']

    # frontmatter
    fm = f"""---
名称: {name}
类型: {entry['type']}
章节: {"6" if entry["type"]=="告警" else "7"}.{entry['number']}
业务类型: {entry['business_type']}
"""
    if entry['severity']:
        fm += f"告警级别: {entry['severity']}\n"
    fm += f"源页码: {entry['page']}\n"
    # 标签
    tags = [entry['type'], entry['business_type']]
    if entry['severity']:
        tags.append(entry['severity'])
    fm += f"tags: [{', '.join('#'+t for t in tags)}]\n"
    fm += "---\n\n"

    body = f"# {name}\n\n"

    # 各子节
    section_order = ["含义", "告警级别", "对系统的影响", "可能原因", "相关告警", "处理步骤"]
    section_titles = {
        "含义": "含义",
        "告警级别": "告警级别",
        "对系统的影响": "对系统的影响",
        "可能原因": "可能原因",
        "相关告警": "相关告警",
        "处理步骤": "处理步骤",
    }

    for key in section_order:
        if key in subs and subs[key].strip():
            content = subs[key].strip()
            # 对"相关告警"做链接化
            if key == "相关告警":
                content = linkify_alarm_names(content, all_names_set)
            # 对其他含告警名的也轻量链接（含义、原因、步骤）
            elif key in ("含义", "可能原因", "处理步骤"):
                content = linkify_alarm_names(content, all_names_set)
            body += f"## {section_titles[key]}\n\n{content}\n\n"

    # 源文档引用
    body += f"---\n> 源文档：{SOURCE_DOC_NAME} 第 {entry['page']} 页\n"

    return fm + body

# ============================================================
# 主流程
# ============================================================
def main():
    import argparse
    ap = argparse.ArgumentParser(description="告警与性能参考 PDF → 知识库中间数据")
    ap.add_argument("--manual", default="B08", choices=list(MANUALS),
                    help="手册 (默认 B08; FonsWeaver: 780CD-A02/780CDE-A02/780B-C)")
    ap.add_argument("--out", default="_kb_data.json", help="输出 JSON 路径")
    args = ap.parse_args()
    global PDF_PATH, VAULT_DIR, SOURCE_DOC_NAME, CFG, HEADER_NOISE
    cfg = MANUALS[args.manual]
    PDF_PATH = str(_PROJ_ROOT / cfg["pdf"])
    SOURCE_DOC_NAME = cfg["doc_name"]
    CFG = cfg
    if not PDF_PATH and False:
        pass
    print(f"手册: {args.manual} | 告警章 {cfg['alarm_ch']} / 性能章 {cfg['perf_ch']}")
    print(f"打开 PDF: {PDF_PATH}")
    doc = fitz.open(PDF_PATH)
    toc = doc.get_toc()
    print(f"总页数: {doc.page_count}, 书签数: {len(toc)}")

    sections = get_sections_by_toc(doc, toc)
    global sections_global
    sections_global = sections

    # 提取缩略语
    print("提取缩略语表 (附录F)...")
    acronyms, acronyms_text = extract_acronyms(doc, sections)
    print(f"  缩略语: {len(acronyms)} 条")

    # 章节边界动态定位（告警处理 / 性能处理 / 可选事件处理）
    ch_alarm_start, _ = find_chapter(sections, "告警处理")
    ch_perf_start, ch_perf_end = find_chapter(sections, "性能处理")
    ch_event_start = None
    if CFG.get("event_ch"):
        ch_event_start, _ = find_chapter(sections, "事件处理")

    # 条目文本流终止页: 老手册沿用旧关键字扫描语义(含回退哨兵值)保证产物逐字节稳定;
    # CT600 D05 告警章尾显式指定为「事件处理」(旧逻辑找「性能处理」会跨章误吞第7章)
    alarm_end_kw = CFG.get("alarm_end_kw", "性能处理")
    perf_end_kw = "附"
    alarm_end = (ch_event_start if CFG.get("alarm_end_kw") == "事件处理"
                 else resolve_entry_end(sections, ch_alarm_start, alarm_end_kw, doc))
    perf_end = resolve_entry_end(sections, ch_perf_start, perf_end_kw, doc)

    # 提取告警条目 (L2)
    alarm_ch = CFG["alarm_ch"]
    alarm_entries_meta = [s for s in sections if s['level'] == 2 and ch_alarm_start <= s['start'] < min(alarm_end, ch_perf_start)]
    print(f"解析告警条目: {len(alarm_entries_meta)} 个 (第{alarm_ch}章 p{ch_alarm_start}-{min(alarm_end, ch_perf_start) - 1})...")
    alarm_entries = parse_entries(doc, alarm_entries_meta, '告警', end_page=alarm_end)
    print(f"  成功: {len(alarm_entries)}")

    # 提取事件条目 (仅 CT600 D05 这类带第7章事件处理的手册)
    event_entries = []
    if ch_event_start is not None:
        event_ch = CFG["event_ch"]
        event_entries_meta = [s for s in sections if s['level'] == 2 and ch_event_start <= s['start'] < ch_perf_start]
        print(f"解析事件条目: {len(event_entries_meta)} 个 (第{event_ch}章 p{ch_event_start}-{ch_perf_start - 1})...")
        event_entries = parse_entries(doc, event_entries_meta, '事件', end_page=ch_perf_start)
        print(f"  成功: {len(event_entries)}")

    # 提取性能条目 (L2)
    perf_ch = CFG["perf_ch"]
    perf_entries_meta = [s for s in sections if s['level'] == 2 and ch_perf_start <= s['start'] < ch_perf_end]
    print(f"解析性能条目: {len(perf_entries_meta)} 个 (第{perf_ch}章 p{ch_perf_start}-{ch_perf_end - 1})...")
    perf_entries = parse_entries(doc, perf_entries_meta, '性能', end_page=perf_end)
    print(f"  成功: {len(perf_entries)}")

    # 收集所有条目名（用于链接化）
    all_names = set()
    for e in alarm_entries + event_entries + perf_entries:
        all_names.add(e['name'])

    # 保存中间数据，供后续生成文件用
    # (老手册无事件章: 不写 event_entries 键, 保持既有产物逐字节稳定)
    data = {
        'acronyms': acronyms,
        'acronyms_text': acronyms_text,
        'alarm_entries': alarm_entries,
        **({'event_entries': event_entries} if CFG.get("event_ch") else {}),
        'perf_entries': perf_entries,
        'all_names': sorted(all_names),
        'sections': [{'level': s['level'], 'title': s['title'], 'start': s['start'], 'end': s['end']} for s in sections],
    }

    out_json = Path(args.out)
    with open(out_json, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"\n中间数据已保存: {out_json}")
    n_ev = f", 事件: {len(event_entries)}" if CFG.get("event_ch") else ""
    print(f"告警: {len(alarm_entries)}{n_ev}, 性能: {len(perf_entries)}, 缩略语: {len(acronyms)}")

if __name__ == '__main__':
    main()
