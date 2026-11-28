#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_merged_index.py — 四库合并索引规模断言 (2026-08-29 走查事故固化)。

背景: 单库 `sop_graph_build` (OTN 默认 --out-dir 即合并索引所在 tools/sop_graph)
会把 tools/sop_graph/alarm_index.json 覆盖成单库索引 (692告警/1054SOP → 339/218),
当日两次并行会话踩坑 (表现为 audit 只审 218 SOP / unittest diagnose 断言失败 /
invariants 大量违例)。本断言校验合并索引覆盖注册表全部库的步骤图, 覆盖不全即失败。

用法:
  python3 tools/check_merged_index.py          # 退出码 0=覆盖完整 / 1=缺失
  (sop_graph_build 单库构建后自动调用; ci.sh 第 6b 步独立调用)

修复方式: python3 tools/sop_graph_build.py --all
"""
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "tools"))
import kb_registry  # noqa: E402

_MERGED = _ROOT / "tools/sop_graph/alarm_index.json"


def lib_sop_ids(graph_dir: Path):
    """图目录内真 SOP 步骤图文件名集合 (排除 alarm_index/fingerprints/netops/stats/
    audit_report 等产物文件 —— 以 json 含 meta+steps 结构为准)。"""
    ids = set()
    for p in sorted(graph_dir.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and isinstance(d.get("meta"), dict) \
                and isinstance(d.get("steps"), list):
            ids.add(p.stem)
    return ids


def main() -> int:
    if not _MERGED.is_file():
        print(f"✗ 合并索引不存在: {_MERGED} (运行 python3 tools/sop_graph_build.py --all)")
        return 1
    idx = json.loads(_MERGED.read_text(encoding="utf-8"))
    merged_sops = set(idx.get("sops") or {})
    merged_alarms = idx.get("alarms") or {}
    ok = True
    total = 0
    for lib in kb_registry.LIBS:
        tag = lib["tag"]
        ids = lib_sop_ids(kb_registry.graph_dir_path(lib))
        total = len(merged_sops) if not total else total
        missing = sorted(ids - merged_sops)
        print(f"  [{tag}] 图 {len(ids)} 份 → 合并索引命中 {len(ids) - len(missing)}"
              + (f"  缺 {len(missing)}: {missing[:5]}{'…' if len(missing) > 5 else ''}" if missing else ""))
        if missing:
            ok = False
    if len(merged_alarms) < 100:
        print(f"✗ 合并索引告警数异常: {len(merged_alarms)} (<100, 疑单库索引覆盖)")
        ok = False
    print(f"  [合并] 告警 {len(merged_alarms)} | SOP {len(merged_sops)}")
    if ok:
        print("✓ 合并索引覆盖注册表全部库")
        return 0
    print("✗ 合并索引未覆盖全部库的步骤图 (单库 build 覆盖回归?) —— "
          "运行 python3 tools/sop_graph_build.py --all 恢复")
    return 1


if __name__ == "__main__":
    sys.exit(main())
