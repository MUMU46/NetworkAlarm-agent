#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fw_merge_kb.py — FonsWeaver 三手册中间数据并集合并 (任务1)。

输入: _kb_data_cd.json / _kb_data_cde.json / _kb_data_b.json (build_kb --manual 产物)
输出: _kb_data_fw.json (并集, 供 generate_kb --manual FW-UNION --data 生成)

合并规则:
  - 告警/性能按代码并集; 同代码多手册时取信息最全者(含义+处理步骤长度)为主,
    其余手册记入 来源手册; 章节号跟随主条目 (章节字段覆盖 generate 的手册级默认)
  - 780B「相关信息」表解析出 中文全称 (提升中文告警识别) 与 相关机盘
  - 缩略语并集 (CD/CDE 附录A 同表)
"""

import json
import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_SOURCES = [
    ("780CD-A02", _ROOT / "_kb_data_cd.json"),
    ("780CDE-A02", _ROOT / "_kb_data_cde.json"),
    ("780B-C", _ROOT / "_kb_data_b.json"),
]
_CJK = re.compile(r"^[一-龥][一-龥A-Za-z0-9（）()·、/\-]*$")


def parse_info_table(text):
    """780B 相关信息表 → (中文全称, 相关机盘)。表: 表头4行 + 值(代码/全称/级别/机盘多行)。"""
    if not text:
        return "", ""
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    if len(lines) < 7 or lines[:4] != ["告警代码", "中文全称", "告警级别", "相关机盘"]:
        return "", ""
    vals = lines[4:]
    if len(vals) < 3:
        return "", ""
    full = vals[1].strip()
    boards = " ".join(vals[3:]).strip()
    if not _CJK.match(full):          # 第二值行应是中文全称 (非代码/级别)
        return "", boards
    return full, boards


def score(e):
    return len(e["subsections"].get("含义", "")) + len(e["subsections"].get("处理步骤", ""))


def norm_code(name):
    """780B 书签变体归一: 'FAIL/FAIL./FAIL_P' → 'FAIL', '.MS_EXC.' → 'MS_EXC',
    'AIS./AIS' → 'AIS', 'CARD_TCT/CARD_TCT.' → 'CARD_TCT' (取斜杠首段并剥首尾点号)。"""
    return name.split("/")[0].strip(".").strip()


def merge(kind):
    merged = {}
    for tag, path in _SOURCES:
        data = json.loads(path.read_text(encoding="utf-8"))
        for e in data[f"{kind}_entries"]:
            code = norm_code(e["name"])
            src_ch = "7" if tag != "780B-C" else "3"
            chapter = f"{src_ch}.{e['number']}"
            if code not in merged:
                merged[code] = {
                    **e,
                    "name": code,
                    "来源手册": [tag],
                    "章节": chapter,
                    "中文全称": "",
                    "相关机盘": "",
                }
            else:
                m = merged[code]
                m["来源手册"].append(tag)
                # 更全者为主 (字段级择优)
                if score(e) > score({"subsections": m["subsections"]}):
                    keep_src = m["来源手册"][:]
                    keep_ch = m["章节"]
                    merged[code] = {**e, "来源手册": keep_src, "章节": keep_ch}
                    m = merged[code]
                for k in ("severity",):
                    if not m.get(k) and e.get(k):
                        m[k] = e[k]
                for sk in ("含义", "可能原因", "对系统的影响", "相关告警"):
                    if not m["subsections"].get(sk) and e["subsections"].get(sk):
                        m["subsections"][sk] = e["subsections"][sk]
            # 780B 信息表 → 中文全称/机盘
            info = e["subsections"].get("相关信息", "")
            full, boards = parse_info_table(info)
            if full and not merged[code].get("中文全称"):
                merged[code]["中文全称"] = full
                merged[code]["相关机盘"] = boards
    out = sorted(merged.values(), key=lambda e: e["章节"])
    return out


def norm_netop_text(v):
    """网管名统一: OTNM2000 → 网管 (先连写后单名, 防 '网管网管')。"""
    return str(v).replace("OTNM2000网管", "网管").replace("OTNM2000", "网管")


def main():
    alarms = [dict(e, subsections={k: norm_netop_text(v) for k, v in e["subsections"].items()})
              for e in merge("alarm")]
    perfs = [dict(e, subsections={k: norm_netop_text(v) for k, v in e["subsections"].items()})
             for e in merge("perf")]
    acronyms = {}
    for tag, path in _SOURCES:
        data = json.loads(path.read_text(encoding="utf-8"))
        for k, v in (data.get("acronyms") or {}).items():
            acronyms.setdefault(k, v)
    all_names = sorted([e["name"] for e in alarms] + [e["name"] for e in perfs])
    sections = json.loads(_SOURCES[0][1].read_text(encoding="utf-8"))["sections"]

    n_full = sum(1 for e in alarms if e.get("中文全称"))
    n_multi = sum(1 for e in alarms if len(set(e["来源手册"])) > 1)
    data = {"acronyms": acronyms, "acronyms_text": "",
            "alarm_entries": alarms, "perf_entries": perfs,
            "all_names": all_names, "sections": sections,
            "_merge_meta": {"alarms": len(alarms), "perfs": len(perfs),
                            "multi_source_alarms": n_multi, "cn_full": n_full}}
    out = _ROOT / "_kb_data_fw.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"并集: 告警 {len(alarms)} (多源 {n_multi}, 含中文全称 {n_full}) | 性能 {len(perfs)} | 缩略语 {len(acronyms)}")
    print(f"输出: {out}")


if __name__ == "__main__":
    main()
