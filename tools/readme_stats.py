#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
readme_stats.py — README 规模表自动生成 (D3: 单一数据来源 stats.json + 图集/笔记)。

数据来源:
  tools/sop_graph/stats.json       双库步骤图统计 (sop_graph_build --all 产物)
  tools/sop_graph/alarm_index.json 告警级别覆盖 (severity 映射)
  两个 drawio 图集                 页面数 (diagram 计数)
  FW 知识库笔记 frontmatter        中文全称计数
  OTN 04-附录/F-缩略语.md          缩略语数据行计数
  FW 缩略语并集 170 为 _kb_data_fw.json 常量 (三手册并集, 手册换版时更新此处)

用法:
  python3 tools/readme_stats.py            # 重写 README.md 中 <!-- STATS:BEGIN/END --> 块
  python3 tools/readme_stats.py --check    # CI: 只校验, 不一致非零退出
"""

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent

# 无法从仓库内稳定推导的常量 (来源注释, 手册换版时同步)
FW_ACRONYMS = 170   # _kb_data_fw.json 缩略语并集 (780CD/CDE 附录A); 手册换版后重跑 fw_merge_kb 更新


def _page_count(drawio):
    tree = ET.parse(drawio)
    return len(tree.getroot().findall("diagram"))


def _acronym_rows(path):
    """缩略语表格数据行 (排除表头与分隔行)。"""
    rows = sum(1 for ln in path.read_text(encoding="utf-8").split("\n")
               if ln.strip().startswith("|"))
    return rows - 2  # 表头 + 分隔行


def build_table():
    stats = json.loads((_ROOT / "tools/sop_graph/stats.json").read_text(encoding="utf-8"))
    index = json.loads((_ROOT / "tools/sop_graph/alarm_index.json").read_text(encoding="utf-8"))
    otn, fw, ct = stats["otn"], stats["fw"], stats.get("ct", {})
    r800, merged = stats.get("r800", {}), stats["merged"]
    otn_pages = _page_count(_ROOT / "OTN告警性能知识库/05-流程图/告警处理流程图集.drawio")
    fw_pages = _page_count(_ROOT / "FonsWeaver告警性能知识库/05-流程图/FonsWeaver告警处理流程图集.drawio")
    ct_pages = _page_count(_ROOT / "CiTRANS600告警性能知识库/05-流程图/CiTRANS600告警处理流程图集.drawio")
    r800_pages = _page_count(_ROOT / "CiTRANSR800告警性能知识库/05-流程图/CiTRANSR800告警处理流程图集.drawio")
    sev_covered = len(index.get("severity", {}))
    sev_total = len(index.get("alarms", {}))
    cn = sum(1 for p in (_ROOT / "FonsWeaver告警性能知识库/02-告警处理").glob("*.md")
             if re.search(r"^中文名:", p.read_text(encoding="utf-8")[:300], re.M))
    otn_acro = _acronym_rows(_ROOT / "OTN告警性能知识库/04-附录/F-缩略语.md")
    ct_acro = _acronym_rows(_ROOT / "CiTRANS600告警性能知识库/04-附录/A-缩略语.md")
    r800_acro = _acronym_rows(_ROOT / "CiTRANSR800告警性能知识库/04-附录/A-缩略语.md")
    lines = [
        "| 内容 | 数量 |",
        "|------|------|",
        "| 告警代码（统一索引） | {a}（OTN {o} + FonsWeaver {f} + CiTRANS600 {c_alarms} + CiTRANSR800 {r_alarms} 并集去重；多库同码 {s} 个可选型号） |".format(
            a=merged["alarm_codes"], o=otn["alarm_codes"], f=fw["alarm_codes"],
            c_alarms=ct.get("alarm_codes", "-"), r_alarms=r800.get("alarm_codes", "-"),
            s=merged["same_name_alarms"]),
        "| 处理 SOP | {m} 份（OTN {o} + FW {f} + CT {c_sops} + R800 {r_sops}；FW/CT/R800 为手册忠实转换版） |".format(
            m=merged["sops"], o=otn["sops"], f=fw["sops"], c_sops=ct.get("sops", "-"),
            r_sops=r800.get("sops", "-")),
        "| 流程图集 | OTN {o} 页 + FW {f} 页 + CT {ct} 页 + R800 {r8} 页（含导航/索引页） |".format(
            o=otn_pages, f=fw_pages, ct=ct_pages, r8=r800_pages),
        "| SOP 步骤图 | OTN {os} 步骤/{ob} 分支 + FW {fs} 步骤/{fb} 分支 + CT {cs} 步骤/{cb} 分支 + R800 {rs} 步骤/{rb} 分支（校验归零） |".format(
            os=otn["steps"], ob=otn["branches"], fs=fw["steps"], fb=fw["branches"],
            cs=ct.get("steps", "-"), cb=ct.get("branches", "-"),
            rs=r800.get("steps", "-"), rb=r800.get("branches", "-")),
        "| 全分支逻辑审查 | {m} SOP 全路径遍历 ERROR 0 / WARN 0（sop_audit，CI 双模式强制） |".format(m=merged["sops"]),
        "| 告警级别覆盖 | {c} / {t}（受控词表 紧急/主要/次要/提示/通信中断/未标注；笔记 frontmatter 权威；缺口见 docs/A2-告警级别补全清单.md 与 docs/CiTRANS600数据抽查备案.md） |".format(
            c=sev_covered, t=sev_total),
        "| FW 中文全称 | {n} 个（780B 相关信息表提取，中文识别增强） |".format(n=cn),
        "| 缩略语 | OTN {o} + FW {f} + CT {c} + R800 {r8} |".format(
            o=otn_acro, f=FW_ACRONYMS, c=ct_acro, r8=r800_acro),
    ]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="README 规模表自动生成 (D3)")
    ap.add_argument("--check", action="store_true", help="CI: 只校验一致性, 不一致非零退出")
    args = ap.parse_args()
    readme = _ROOT / "README.md"
    txt = readme.read_text(encoding="utf-8")
    table = build_table()
    block = "<!-- STATS:BEGIN -->\n" + table + "\n<!-- STATS:END -->"
    if "<!-- STATS:BEGIN -->" in txt:
        new = re.sub(r"<!-- STATS:BEGIN -->.*?<!-- STATS:END -->", block, txt, flags=re.S)
    else:
        marker = "## 当前规模\n\n"
        new = txt.replace(marker, marker + block + "\n\n", 1)
    if args.check:
        if new != txt:
            sys.exit("✗ README 规模表与生成预期不一致 (先跑 python3 tools/readme_stats.py 并提交)")
        print("✓ README 规模表与 stats.json 一致")
        return
    if new != txt:
        readme.write_text(new, encoding="utf-8")
        print("README 规模表已更新")
    else:
        print("README 规模表已是最新")


if __name__ == "__main__":
    main()
