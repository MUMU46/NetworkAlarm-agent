#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
regen_safe.py — 安全重生成: 先 diff 检测手动改动 → sync 导回 py(可合并的) → 重生成。

目标: 每次重生成都不丢你在 drawio 里手动改的布局/文字/增删节点。
流程:
  1. diff 所有内容页, 找出有手动改动的页
  2. 可合并的(直线型: 坐标/文字/节点增删/边label) → sync 回 py
     不可合并的(循环页/样式/锚点waypoint) → 警告, 不自动保留
  3. gen --force 全量重生成 (py 已含你的改动; .bak 备份兜底)
  4. 复核 diff (应 0; 不可合并项已丢, 见 .bak)

用法:
  python3 regen_safe.py          # 安全重生成(默认)
  python3 regen_safe.py --dry    # 只看会 sync/丢什么, 不动文件
  python3 regen_safe.py --strict # 有任何不可合并项则中止(零丢失)
"""
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# 项目根目录加入 sys.path (tools/ 下运行也能 import flowlib / flows)
_TOOLS_DIR = Path(__file__).resolve().parent   # tools/ (含 flowlib.py + flows/)
_PROJ_ROOT = _TOOLS_DIR.parent
for _p in (str(_TOOLS_DIR), str(_PROJ_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import gen_flow_library as G
from flows import PAGES
from flowlib_diff import diff_page, INDEX_IDS, DRAWIO
from sync_from_drawio import sync_page


def main():
    dry = "--dry" in sys.argv
    strict = "--strict" in sys.argv

    if not DRAWIO.exists():
        print(f"✗ {DRAWIO} 不存在, 无需安全重生成; 直接 gen --force 即可")
        return 2

    print("regen_safe — 安全重生成 (diff → sync → 生成)\n")
    actual = {d.get("id"): d for d in ET.parse(DRAWIO).getroot().findall("diagram")}

    # ---- [1] 检测手动改动 ----
    print("[1/3] 检测手动改动...")
    changed = []          # (key, name, fn, changes_summary)
    for key, name, fn in PAGES:
        did = G.PAGE_IDS.get(key)
        if did in INDEX_IDS or did not in actual:
            continue
        changes, counts = diff_page(name, fn, actual[did])
        if changes:
            summ = ", ".join(f"{counts[k]}{k}" for k in counts)
            changed.append((key, name, fn, summ))
    if not changed:
        print("  无手动改动 — 直接重生成即可\n")
        if not dry:
            subprocess.run([sys.executable, "gen_flow_library.py", "--force"])
        return 0
    for key, name, fn, summ in changed:
        print(f"  {name}: {summ}")

    # ---- [2] sync 可合并的; 标记不可合并的 ----
    print("\n[2/3] sync 可合并改动回 py...")
    synced, unmergeable = [], []
    for key, name, fn, summ in changed:
        res = sync_page(key, name, fn, actual[G.PAGE_IDS[key]], dry=dry)
        if res.get("skipped"):
            unmergeable.append((name, f"循环页无法自动 sync ({summ})"))
        elif res.get("unchanged"):
            pass
        else:
            flags = res.get("flags", [])
            # 区分: 真正丢失(样式/锚点) vs 仅提示
            loss_flags = [f for f in flags if "需人工确认" in f]
            if loss_flags:
                unmergeable.append((name, "; ".join(loss_flags)))
            if not dry:
                synced.append(f"  {name} ✓ ({res.get('ops',0)} 处)")
            else:
                synced.append(f"  {name} (dry) 将 sync {res.get('ops',0)} 处")
            if dry and res.get("diff_preview"):
                # dry 模式简短显示 py 改动
                for line in res["diff_preview"].splitlines():
                    if line.startswith("+") or line.startswith("-"):
                        print("    ", line[:90])

    for s in synced:
        print(s)

    # ---- 不可合并项处理 ----
    if unmergeable:
        print(f"\n⚠ {len(unmergeable)} 处无法自动保留 (重生成会丢, 见 .bak 备份):")
        for name, why in unmergeable:
            print(f"    [{name}] {why}")
        if strict:
            print("\n✗ --strict 模式: 存在不可合并项, 中止。请先手动处理上述页。")
            return 1

    if dry:
        print("\n[dry] 未写文件、未重生成。去掉 --dry 执行。")
        return 0

    # ---- [3] 重生成 ----
    print("\n[3/3] 重生成 (--force)...")
    r = subprocess.run([sys.executable, "gen_flow_library.py", "--force"],
                       capture_output=True, text=True)
    bak_line = [l for l in r.stdout.splitlines() if "备份" in l]
    gen_line = [l for l in r.stdout.splitlines() if "已生成" in l]
    for l in bak_line + gen_line:
        print(" ", l)

    # ---- 报告 ----
    print("\n" + "=" * 50)
    print(f"✓ 完成: sync {len(synced)} 页" + (f", 丢失 {len(unmergeable)} 项(见警告)" if unmergeable else ""))
    if bak_line:
        print(f"  备份: {bak_line[0].strip().replace('已备份到: ', '')} (可回滚)")
    if unmergeable:
        print("  ⚠ 上述不可合并项的手动改动已不在新 drawio 中, 需在 py 手动补或从 .bak 恢复")
    return 0


if __name__ == "__main__":
    sys.exit(main())
