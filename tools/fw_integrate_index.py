#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fw_integrate_index.py — OTN + FonsWeaver + CiTRANS600 + CiTRANSR800 告警索引同库合并。

读取 tools/sop_graph/alarm_index.json (OTN) 与
     tools/sop_graph_fw/alarm_index.json (FW) 与
     tools/sop_graph_ct/alarm_index.json (CT) 与
     tools/sop_graph_r800/alarm_index.json (R800)
合并写回 tools/sop_graph/alarm_index.json (引擎唯一索引):
  - alarms: 代码 → [OTN sop_ids..., FW sop_ids..., CT sop_ids..., R800 sop_ids...]
    (同码多 SOP → 向导 choices 选库/型号)
  - sops / relations / names: 并集, 覆盖优先级 OTN > FW > CT > R800
  - severity: 受控词表, 优先级 OTN > FW > CT > R800
FW/CT/R800 步骤图 JSON 各留原目录, 由 sop_wizard.load_sop 目录回退链加载。

用法: 先跑各库 sop_graph_build, 再跑本脚本 (或直接 sop_graph_build --all)。
"""

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
# (键名, 索引路径) —— 按优先级次序 (OTN 最后覆写即最高优先, 历史行为保持)
_LIBS = [
    ("otn", _ROOT / "tools/sop_graph/alarm_index.json"),
    ("fw", _ROOT / "tools/sop_graph_fw/alarm_index.json"),
    ("ct", _ROOT / "tools/sop_graph_ct/alarm_index.json"),
    ("r800", _ROOT / "tools/sop_graph_r800/alarm_index.json"),
]
_EMPTY = {"alarms": {}, "sops": {}, "notes": {}, "relations": {},
          "names": {"full": {}, "short": {}}, "lookup": {}, "severity": {}}


def merge_dict_of_lists(*dicts):
    out = {}
    for d in dicts:
        for k, v in d.items():
            out.setdefault(k, [])
            for x in v:
                if x not in out[k]:
                    out[k].append(x)
    return out


def _graph_ids(graph_dir):
    """图目录内真 SOP 步骤图文件名集合 (与 check_merged_index 同口径)。"""
    import json as _json
    ids = set()
    for p in sorted(Path(graph_dir).glob("*.json")):
        try:
            d = _json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and isinstance(d.get("meta"), dict) \
                and isinstance(d.get("steps"), list):
            ids.add(p.stem)
    return ids


def main():
    libs = {}
    for key, path in _LIBS:
        libs[key] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else json.loads(json.dumps(_EMPTY))

    # 输入槽纯度校验 (2026-08-29 ILS 轮 --all 守卫放大事故固化): 每个库槽位只允许
    # 含本库图 id —— OTN 槽若被合并结果占用 (sops 混入他库 id), 合并会把全量当
    # OTN 扁平值吞入 (OTN 1054/同码 500 放大)。违即失败并给恢复指令。
    for key, path in _LIBS:
        sops = set((libs[key].get("sops") or {}).keys())
        if not sops:
            continue
        foreign = sops - _graph_ids(_ROOT / f"tools/sop_graph{'_' + key if key != 'otn' else ''}")
        if foreign:
            print(f"✗ [{key}] 索引槽混入他库条目 {len(foreign)} 个 (如 {sorted(foreign)[:3]}) —— "
                  f"索引槽被合并结果/他库产物占用。恢复: 重跑该库 sop_graph_build 后再合并",
                  file=sys.stderr)
            return 1

    rev = list(reversed(_LIBS))   # 低优先级在前 → 高优先级最后覆写

    def _overlay(get):
        """按库优先级次序合并 dict 键 (高优先级最后覆写)。"""
        out = {}
        for k, _ in rev:
            out.update(get(libs[k]))
        return out

    merged = {
        "alarms": merge_dict_of_lists(*[libs[k]["alarms"] for k, _ in _LIBS]),
        # sop_id 键冲突覆盖次序 = 库优先级次序 (OTN 最后覆写即最高优先, 历史行为保持)
        "sops": _overlay(lambda lib: lib["sops"]),
        "notes": _overlay(lambda lib: lib.get("notes", {})),
        "relations": _overlay(lambda lib: lib.get("relations", {})),
        "names": {
            "full": _overlay(lambda lib: lib.get("names", {}).get("full", {})),
            "short": merge_dict_of_lists(*[libs[k].get("names", {}).get("short", {})
                                           for k, _ in rev]),
        },
        # P1: 归一键 → 原始键 预计算查找表 (sop_wizard.lookup O(1) 快路径)
        "lookup": merge_dict_of_lists(*[libs[k].get("lookup", {}) for k, _ in rev]),
        # P1: 告警级别受控词表 (来自知识库笔记 frontmatter; 优先级 OTN > FW > CT > R800)
        "severity": _overlay(lambda lib: lib.get("severity", {})),
        "coverage": {
            "alarm_codes": len(merge_dict_of_lists(*[libs[k]["alarms"] for k, _ in _LIBS])),
            "sops": len(_overlay(lambda lib: lib["sops"])),
            **{f"{k}_sops": len(libs[k]["sops"]) for k, _ in _LIBS},
        },
    }
    _LIBS[0][1].write_text(json.dumps(merged, ensure_ascii=False, indent=1), encoding="utf-8")
    in_lib = [set(libs[k]["sops"]) for k, _ in _LIBS]
    multi_lib = [c for c, v in merged["alarms"].items()
                 if sum(any(s in x for s in v) for x in in_lib) >= 2]
    per_lib = " + ".join(f"{k.upper()} {len(libs[k]['sops'])}" for k, _ in _LIBS)
    print(f"合并索引: 告警 {merged['coverage']['alarm_codes']} | SOP {merged['coverage']['sops']}"
          f" ({per_lib})"
          f" | 多库同码告警 {len(multi_lib)}")

    # P1: 合并规模统计 (确定性, 供 /api/meta 与文档引用单一来源)
    # 各库 stats.json 均为本库构建产出的扁平结构; 合并包裹只写 OTN_DIR 一份,
    # 但 OTN_DIR 同时也是 OTN 本库目录 —— 故读取本库扁平值须在覆盖写之前完成。
    def _read_flat(p):
        """读扁平 stats; 若读到历史合并包裹(缺 steps 且含 otn 块)则取其 otn 子块兜底。"""
        if not p.exists():
            return {}
        s = json.loads(p.read_text(encoding="utf-8"))
        if "steps" not in s and isinstance(s.get("otn"), dict):
            return s["otn"]
        return s

    lib_stats = {}
    for k, _ in _LIBS:
        p = _ROOT / f"tools/sop_graph{'_' + k if k != 'otn' else ''}/stats.json"
        lib_stats[k] = _read_flat(p)
    merged_stats = {k: v for k, v in lib_stats.items()}
    merged_stats["merged"] = {"alarm_codes": merged["coverage"]["alarm_codes"],
                              "sops": merged["coverage"]["sops"],
                              "same_name_alarms": len(multi_lib)}
    (_ROOT / "tools/sop_graph/stats.json").write_text(
        json.dumps(merged_stats, ensure_ascii=False, indent=1), encoding="utf-8")

    def _fmt(s):
        return f"{s.get('steps', '-')}步骤/{s.get('branches', '-')}分支"
    print("合并统计: " + " | ".join(f"{k.upper()} {_fmt(v)}" for k, v in lib_stats.items())
          + " → stats.json")


if __name__ == "__main__":
    main()
