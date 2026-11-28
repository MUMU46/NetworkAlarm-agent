#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
kb_registry.py — 知识库注册表 (OTN / FonsWeaver / CiTRANS600 / CiTRANSR800 四库单一事实源)。

2026-08-27 CiTRANS600 接入: 向导/Web/诊断/流程图渲染各处的「库」枚举原本是
OTN/FW 二元硬编码散落五处; 本表收敛后按序遍历即可扩展下一库。
2026-08-28 CiTRANSR800 接入: LIBS 尾部追加第四库 (docs/CiTRANSR800手册研究-适配评估.md)。
优先级约定 (引擎回退链与索引覆盖次序一致): OTN > FW > CT > R800。

字段:
  tag          库标签 (索引/前端 library 字段)
  vault        库目录名 (仓库根相对)
  graph        步骤图目录 (tools/ 下)
  md_dir       SOP markdown 目录 (vault 相对子路径)
  drawio_file  流程图集文件名 (05-流程图/ 下)
  page_prefix  流程图页名前缀 (CT-AU_AIS-主流程); OTN 无固定前缀(注册表页名)
"""

from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent

LIBS = [
    {"tag": "OTN", "vault": "OTN告警性能知识库",
     "graph": "tools/sop_graph",
     "md_dir": "06-告警处理流程SOP",
     "drawio_file": "告警处理流程图集.drawio",
     "flow_subdir": "05-流程图", "page_prefix": None},
    {"tag": "FW", "vault": "FonsWeaver告警性能知识库",
     "graph": "tools/sop_graph_fw",
     "md_dir": "06-告警处理流程SOP",
     "drawio_file": "FonsWeaver告警处理流程图集.drawio",
     "flow_subdir": "05-流程图", "page_prefix": "FW"},
    {"tag": "CT", "vault": "CiTRANS600告警性能知识库",
     "graph": "tools/sop_graph_ct",
     "md_dir": "06-告警处理流程SOP",
     "drawio_file": "CiTRANS600告警处理流程图集.drawio",
     "flow_subdir": "05-流程图", "page_prefix": "CT"},
    {"tag": "R800", "vault": "CiTRANSR800告警性能知识库",
     "graph": "tools/sop_graph_r800",
     "md_dir": "06-告警处理流程SOP",
     "drawio_file": "CiTRANSR800告警处理流程图集.drawio",
     "flow_subdir": "05-流程图", "page_prefix": "R800"},
]

# 网元型号 → 库 (2026-09-14 自动化方案 B3: 多库同码告警的型号先验消歧)
# 顺序敏感: R8000 在 R800 前防前缀吞; 匹配为「型号串包含关键词」(小写)
MODEL_ALIASES = [
    ("fonsw", "FW"), ("780", "FW"),
    ("fonst", "OTN"),   # FONST 系列为经典 OTN 产品线 (B08 手册), 工单 product 常见
    ("citrans600", "CT"), ("citrans 600", "CT"), ("ct600", "CT"),
    ("r8000", "R800"), ("r800", "R800"),
    ("potn", "OTN"), ("otn", "OTN"),
]


def resolve_lib(model):
    """网元型号串 → 库 tag (包含匹配); 无命中 None。"""
    if not model:
        return None
    m = str(model).lower()
    for kw, tag in MODEL_ALIASES:
        if kw in m:
            return tag
    return None


def root():
    return _ROOT


def graph_dir_path(lib):
    return _ROOT / lib["graph"]


def md_dir_path(lib):
    return _ROOT / lib["vault"] / lib["md_dir"]


def drawio_path(lib):
    return _ROOT / lib["vault"] / lib["flow_subdir"] / lib["drawio_file"]


def default_flow_page(lib, code):
    """无 meta.flow_pages 时的默认页名。"""
    pfx = lib.get("page_prefix")
    return f"{pfx}-{code}-主流程" if pfx else None


def graph_json_path(sop_id):
    """sop_id → 已存在的步骤图路径 (按 OTN>FW>CT 优先级), 未命中返回 None。
    与 sop_wizard.load_sop 回退链保持同序 —— 引擎读图唯一寻址入口。"""
    for lib in LIBS:
        p = graph_dir_path(lib) / f"{sop_id}.json"
        if p.is_file():
            return p
    return None


def lib_of_graph(sop_id):
    """sop_id → 命中的 lib dict 或 None (取第一个存在者)。"""
    for lib in LIBS:
        if (graph_dir_path(lib) / f"{sop_id}.json").is_file():
            return lib
    return None


def lib_by_tag(tag):
    """tag → lib dict (未注册返回 None)。"""
    tag = (tag or "").upper()
    for lib in LIBS:
        if lib["tag"] == tag:
            return lib
    return None
