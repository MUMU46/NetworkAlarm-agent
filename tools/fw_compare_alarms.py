#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fw_compare_alarms.py — FonsWeaver 三手册 与 现有 OTN 知识库 同名告警比对 (只读)。

用途: 合并入库前的语义比对决策清单。
  - 从三本 FonsWeaver PDF (按 TOC 书签) 提取每告警的 含义/处理步骤 文本
  - 与现有 OTN 库 (02-告警处理/*.md 的 含义 节) 按代码精确匹配 (剥 . 点号)
  - difflib 相似度初判: ≥0.70 疑似一致 / 0.35~0.70 相近待确认 / <0.35 疑似不同
  - 输出 docs/FonsWeaver同名告警比对清单.md (人工确认) + tools/sop_graph/fw_compare.json

用法: python3 tools/fw_compare_alarms.py
"""

import difflib
import json
import re
from pathlib import Path

import fitz

_ROOT = Path(__file__).resolve().parent.parent
_OTN_NOTES = _ROOT / "OTN告警性能知识库/02-告警处理"

MANUALS = [
    ("780CD-A02", "FonsWeaver 780 CD 自动交换光网络节点设备 告警与性能参考 A02.pdf", 7),
    ("780B-C", "FonsWeaver 780B 自动交换光网络节点设备 告警与性能参考 C.pdf", 3),
    ("780CDE-A02", "FonsWeaver 780CDE 自动交换光网络节点设备 告警与性能参考 A02.pdf", 7),
]

ANNOT_RE = re.compile(r"^[\w.\-]+ \d{4}-\d{2}-\d{2}$")
VERSION_RE = re.compile(r"^手册版本：[A-Z]/\d+$")
CHAPTER_RE = re.compile(r"^\d+\s+(概述|SDH|保护|告警|性能|附)")


def clean_lines(text):
    out = []
    for ln in text.split("\n"):
        s = ln.strip()
        if not s or ANNOT_RE.match(s) or VERSION_RE.match(s) \
           or re.match(r"^\d{1,4}$", s) or CHAPTER_RE.match(s):
            continue
        out.append(s)
    return "\n".join(out)


def subfield(text, start_kw, stop_kws):
    """提取子标题之间的文本 (含义 → 下一个子标题)。"""
    lines = text.split("\n")
    buf, on = [], False
    for ln in lines:
        s = ln.strip()
        if s == start_kw:
            on = True
            continue
        if on and any(s == k for k in stop_kws):
            break
        if on:
            buf.append(s)
    return "".join(buf)


STOP_KWS = ["含义", "告警属性", "告警级别", "告警类型", "对系统的影响", "对系统影响",
            "可能原因", "相关告警", "处理步骤", "相关信息", "背景信息", "告警参数"]


def extract_manual(tag, fname, alarm_ch):
    """整章文本流按 'N.M 代码' 定位条目 (书签页码在 780B/CDE 有错位, 不用)。"""
    doc = fitz.open(_ROOT / fname)
    toc = doc.get_toc()
    # 告警处理章节范围: L1 标题含「告警处理」且编号 == alarm_ch
    ch_start = None
    for lv, t, pg in toc:
        if lv == 1 and re.match(rf"^{alarm_ch}\s", t.strip()) and "告警处理" in t:
            ch_start = pg
        elif ch_start and lv == 1:
            ch_end = pg
            break
    else:
        ch_end = doc.page_count + 1
    # 条目书签 (用于获得全部条目代码与顺序)
    entries = [t.strip() for lv, t, pg in toc
               if lv == 2 and re.match(rf"^{alarm_ch}\.\d+", t.strip())]
    raw = "\n".join(doc[p].get_text() for p in range(ch_start - 1, min(ch_end - 1, doc.page_count)))
    doc.close()
    text = clean_lines(raw)
    lines = text.split("\n")

    # 文本流中定位每个条目起点: 行匹配 "N.M" (单独一行), 其后 1~2 行内是代码
    idxs = []
    for i, ln in enumerate(lines):
        if re.match(rf"^{alarm_ch}\.\d+$", ln.strip()):
            idxs.append(i)
    out = {}
    for k, i in enumerate(idxs):
        j = idxs[k + 1] if k + 1 < len(idxs) else len(lines)
        seg = lines[i:j]
        # 条目代码: seg[0]="N.M", seg[1]=代码 (可能带 . 点号); 兼容粘连
        code = seg[1].strip().strip(".").strip() if len(seg) > 1 else ""
        bookmark = entries[k] if k < len(entries) else ""
        bm_code = re.sub(rf"^{alarm_ch}\.\d+\s*", "", bookmark).strip().strip(".").strip()
        if not code or not re.match(r"^[A-Za-z0-9_/.\-]+$", code) or len(code) < 2:
            code = bm_code  # 提取失败时退回书签代码
        body = "\n".join(seg[2:] if len(seg) > 2 else [])
        meaning = subfield(body, "含义", STOP_KWS)
        steps = subfield(body, "处理步骤", STOP_KWS + ["处理建议"])
        e = out.setdefault(code, {"meaning": "", "steps": "", "src": []})
        if meaning and not e["meaning"]:
            e["meaning"] = meaning
        if steps and not e["steps"]:
            e["steps"] = steps
        e["src"].append(f"{tag}:{alarm_ch}.{k+1}")
    return out


def load_otn_notes():
    """现有 OTN 库: 代码 → 含义 (markdown ## 含义 节)。"""
    out = {}
    for p in _OTN_NOTES.glob("*.md"):
        t = p.read_text(encoding="utf-8")
        m = re.search(r"^名称:\s*(.+)$", t[:300], re.M)
        code = m.group(1).strip() if m else p.stem
        seg = re.search(r"## 含义\s*\n(.*?)(?=\n## |\Z)", t, re.S)
        meaning = re.sub(r"[^一-龥A-Za-z0-9，。；、：]", "", seg.group(1)) if seg else ""
        out[code] = meaning.strip()[:400]
    return out


def norm_text(s):
    return re.sub(r"[^一-龥A-Za-z0-9]", "", s)


def main():
    fw = {}
    for tag, fname, ch in MANUALS:
        fw.update(extract_manual(tag, fname, ch))
    otn = load_otn_notes()
    same = sorted(set(fw) & set(otn))
    fw_only = sorted(set(fw) - set(otn))

    rows = []
    for code in same:
        a, b = norm_text(otn[code]), norm_text(fw[code]["meaning"])
        ratio = difflib.SequenceMatcher(None, a[:220], b[:220]).ratio() if (a and b) else 0.0
        verdict = "疑似一致" if ratio >= 0.70 else ("相近待确认" if ratio >= 0.35 else "疑似不同")
        rows.append({"code": code, "ratio": round(ratio, 2), "verdict": verdict,
                     "otn": otn[code][:150], "fw": fw[code]["meaning"][:150],
                     "src": fw[code]["src"]})
    rows.sort(key=lambda r: r["ratio"])

    # 汇总
    from collections import Counter
    vc = Counter(r["verdict"] for r in rows)
    (_ROOT / "tools/sop_graph/fw_compare.json").write_text(
        json.dumps({"same": rows, "fw_only": fw_only, "summary": dict(vc),
                    "fw_total": len(fw)}, ensure_ascii=False, indent=1), encoding="utf-8")

    L = ["# FonsWeaver 同名告警比对清单（合并入库前确认）\n",
         "> 生成：`tools/fw_compare_alarms.py`（含义文本 difflib 相似度初判，**需人工确认**）",
         f"> FonsWeaver 唯一告警 **{len(fw)}** 个，其中与 OTN 现有库同名 **{len(same)}** 个，FonsWeaver 独有 **{len(fw_only)}** 个\n",
         f"> 初判分布：{dict(vc)}\n",
         "判定口径：≥0.70 疑似一致（可直接合并）；0.35~0.70 相近（语义同、表述异，合并+互补充实）；<0.35 疑似不同（需逐个核对，可能要型号消歧）\n",
         "---\n"]
    L.append("\n## 疑似不同（优先人工核对）\n")
    L.append("| 代码 | 相似度 | OTN 含义 | FonsWeaver 含义 | 手册 |")
    L.append("|------|-------|---------|----------------|------|")
    for r in rows:
        if r["verdict"] == "疑似不同":
            L.append(f"| {r['code']} | {r['ratio']} | {r['otn'][:40]} | {r['fw'][:40]} | {r['src'][0].split(':')[0]} |")
    L.append("\n## 相近待确认\n")
    L.append("| 代码 | 相似度 | OTN 含义 | FonsWeaver 含义 |")
    L.append("|------|-------|---------|----------------|")
    for r in rows:
        if r["verdict"] == "相近待确认":
            L.append(f"| {r['code']} | {r['ratio']} | {r['otn'][:44]} | {r['fw'][:44]} |")
    L.append("\n## 疑似一致（可直接合并，抽检即可）\n")
    L.append("| 代码 | 相似度 |")
    L.append("|------|-------|")
    for r in rows:
        if r["verdict"] == "疑似一致":
            L.append(f"| {r['code']} | {r['ratio']} |")
    L.append(f"\n## FonsWeaver 独有（{len(fw_only)} 个，直接新增）\n")
    L.append("、".join(fw_only))
    (_ROOT / "docs/FonsWeaver同名告警比对清单.md").write_text("\n".join(L), encoding="utf-8")

    print(f"FonsWeaver 唯一告警 {len(fw)} | 同名 {len(same)} | 独有 {len(fw_only)}")
    print(f"初判: {dict(vc)}")
    print("清单: docs/FonsWeaver同名告警比对清单.md")


if __name__ == "__main__":
    main()
