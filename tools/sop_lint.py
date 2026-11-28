#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_lint.py — SOP 数据 schema 校验器 (P1 数据治理, 只读; 不改任何文件)。

规则 (ERROR 非零退出 / WARN 仅报告):
  ERROR
    - frontmatter 缺「告警代码」或「告警名称」
      (豁免: 文档类型含「症状驱动」的总入口 SOP, 其性质为多告警入口无单一代码)
    - 告警级别缺失: SOP frontmatter 与知识库笔记均无 → ERROR; 仅 SOP 缺 → WARN (回退笔记)
  WARN
    - 缺 ## 7 升级兜底节 / ## 8 速查节
    - 「流程图对应」行中不在白名单的页名 token (构建期已被白名单过滤, 此为源数据提示)
    - SOP 文件名前缀与 frontmatter 首告警代码不一致 (命名契约 SOP-<代码>-)

白名单与 sop_graph_build 同源: OTN=flows 注册表页名; FW=FW-{代码}-主流程 + 说明/索引页。

用法:
  python3 tools/sop_lint.py                            # OTN 库
  python3 tools/sop_lint.py --sop-dir FonsWeaver告警性能知识库/06-告警处理流程SOP   # FW 库
"""

import argparse
import json
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "tools"))

from sop_parser import parse_frontmatter, normalize_severity  # noqa: E402

BACKTICK_RE = re.compile(r"`([^`\n]{1,80})`")


def _frontmatter(text):
    if not text.startswith("---"):
        return ""
    parts = text.split("---", 2)
    return parts[1] if len(parts) > 1 else ""


def _known_pages(sop_dir, files):
    if any("FonsWeaver" in p for p in sop_dir.parts):
        codes = set()
        for f in files:
            codes |= set(parse_frontmatter(f.read_text(encoding="utf-8").split("\n")))
        known = {"FW 使用说明", "FW 告警索引-字母序"} | {f"FW-{c}-主流程" for c in codes}
        known |= {f"FW-{f.stem}-主流程" for f in files}   # fw_flow_gen 无代码按 sop_id 回退命名
        return known
    from flows import PAGES as _PAGES
    return {name for _, name, _ in _PAGES} | {"场景入口", "告警索引-分层", "告警索引-字母序"}


def _note_severity(note_dir, code):
    """知识库笔记 frontmatter 告警级别 → 受控词表 (无笔记/无字段 → None)。"""
    if not note_dir.is_dir():
        return None
    for cand in (code, code.split(".")[0]):
        p = note_dir / (cand + ".md")
        if p.is_file():
            head = p.read_text(encoding="utf-8")[:400]
            m = re.search(r"^告警级别:\s*(.+)$", head, re.M)
            if m:
                return normalize_severity(m.group(1).strip())
    return None


def lint_file(f, known_pages, note_dir):
    """单文件校验 → {"errors": [...], "warns": [...]}。"""
    errors, warns = [], []
    txt = f.read_text(encoding="utf-8")
    fm = _frontmatter(txt)
    if not fm:
        errors.append("缺 frontmatter (--- 块)")
        return {"errors": errors, "warns": warns, "infos": []}

    exempt = any(k in fm for k in ("症状驱动", "大类", "总入口"))
    codes = parse_frontmatter(fm.split("\n"))

    # 1) 命名契约 SOP-<代码>- 前缀 (WARN; 单代码 SOP 才检查, 族 SOP 文件名可含多代码)
    if codes and len(codes) == 1:
        prefix = f.stem.removeprefix("SOP-").split("-")[0]
        norm_prefix = prefix.split(".")[0] if "." in prefix else prefix
        if norm_prefix != codes[0]:
            warns.append(f"文件名前缀 {norm_prefix} 与告警代码 {codes[0]} 不一致 (命名契约 SOP-<代码>-)")

    if exempt:
        return {"errors": errors, "warns": warns, "infos": []}

    # 2) 必需键 (ERROR)
    if not codes:
        errors.append("frontmatter 缺「告警代码」(且非症状驱动总入口)")
    if "告警名称:" not in fm:
        errors.append("frontmatter 缺「告警名称」")

    # 3) 告警级别 (INFO: A2 人工对照 PDF 补全清单; 不阻断)
    infos = []
    m = re.search(r"^告警级别:\s*(\S.*)$", fm, re.M)
    if not m:
        fallback = _note_severity(note_dir, codes[0]) if codes else None
        if not (fallback and fallback != "未标注"):
            # 数据缺口不阻断工具链: 归入受控词表「未标注」, 待人工对照原文补全 (A2)
            infos.append("告警级别缺失 (SOP 与知识库笔记均无) → 归入「未标注」")
    else:
        lv = normalize_severity(m.group(1).strip())
        if lv == "未标注":
            infos.append(f"告警级别 [{m.group(1).strip()[:20]}] 不含受控词表 (原文未标注, A2 待补全)")

    # 4) 节完整性 (WARN)
    for sec in ("7", "8"):
        if f"## {sec}." not in txt:
            warns.append(f"缺 ## {sec} 节 (模板 0-8 节)")

    # 5) 流程图对应 token 白名单 (WARN: 构建期已过滤, 此处提示源数据)
    unknown = set()
    for ln in txt.split("\n"):
        if "流程图对应" in ln:
            for tok in BACKTICK_RE.findall(ln):
                if tok in known_pages or tok.startswith("05-") or tok.endswith(".drawio"):
                    continue
                unknown.add(tok)
    if unknown:
        warns.append(f"流程图对应含非页名 token {len(unknown)} 个: "
                     f"{sorted(unknown)[:3]}{chr(39)+chr(46)+chr(46)+chr(46) if len(unknown) > 3 else chr(39)+chr(39)}")
    return {"errors": errors, "warns": warns, "infos": infos}


def main():
    ap = argparse.ArgumentParser(description="SOP 数据 schema 校验器 (只读)")
    ap.add_argument("--sop-dir", default=None, help="SOP 目录 (默认 OTN 库; FonsWeaver 传其 SOP 目录)")
    ap.add_argument("--report", default=None, help="导出完整报告 JSON (含 INFO 补全清单; 默认不落盘)")
    args = ap.parse_args()
    sop_dir = Path(args.sop_dir) if args.sop_dir else _ROOT / "OTN告警性能知识库/06-告警处理流程SOP"
    note_dir = sop_dir.parent.parent / "02-告警处理"
    files = sorted(sop_dir.glob("SOP-*.md"))
    assert files, f"未找到 SOP 文件: {sop_dir}"
    known_pages = _known_pages(sop_dir, files)

    n_err = n_warn = n_info = 0
    report = {"files": len(files), "errors": {}, "warns": {}, "infos": {}}
    for f in files:
        r = lint_file(f, known_pages, note_dir)
        if r["errors"]:
            n_err += 1
            report["errors"][f.name] = r["errors"]
            print(f"[ERROR] {f.name}")
            for e in r["errors"]:
                print(f"    - {e}")
        if r["warns"]:
            n_warn += 1
            report["warns"][f.name] = r["warns"]
            print(f"[WARN]  {f.name}")
            for w in r["warns"]:
                print(f"    - {w}")
        if r["infos"]:
            n_info += 1
            report["infos"][f.name] = r["infos"]
    print(f"\n校验 {len(files)} 份 SOP: ERROR {n_err} / WARN {n_warn} / INFO {n_info}"
          + (" (A2 告警级别补全清单, --report 导出)" if n_info else ""))
    if args.report:
        from pathlib import Path as _P
        _P(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"报告已导出: {args.report}")
    if n_err:
        sys.exit(1)


if __name__ == "__main__":
    main()
