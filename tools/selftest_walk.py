#!/usr/bin/env python3
"""
selftest_walk.py — selftest 式全量分支走查器 (2026-08-27)。

与 Web ?selftest=1 同源语义 (确定性 WizardEngine), 但覆盖**全部告警 × 全部去重分支**,
每条分支通过引擎真实 answer() 推进到终态/endcase, 途中采集每个问题卡 (peek) 与
每条选项路由, 供语义审查 (空动作卡 / 裸结果确认 / 占位条件等)。

方法 (BFS 状态图):
  - statekey = f"{lib}|{sop_id}|{step_id}" (同一步骤不同来路的视图合并, 选项由步骤
    定义唯一决定, 合并不丢信息); 跨 SOP 跳转后 sop_id 取引擎链最内层的真实 SOP
    (active_sop), 否则会话标签错标产生假状态 (2026-08-27 修复);
  - 出边 (statekey, optIdx) 去重 → 每条分支真实执行一次;
  - 深度跟随 engine.answer() 真实链路 (含 to_sop 子向导 / action 回检);
  - 终态分支不再入队, 非终态目标的下游状态入队继续走 → 所有可达 endcase 必达。

用法:
  python3 tools/selftest_walk.py [--libs OTN,FW,CT] [--out /tmp/selftest_walk]
  python3 tools/selftest_walk.py --only SOP-AU_AIS   # 调试单份

输出: <out>/<tag>_views.jsonl + <tag>_edges.jsonl + <tag>_summary.json
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "tools"))

from sop_wizard import WizardEngine, load_index, load_sop  # noqa: E402


def state_key(tag, sop_id, view):
    st = view.get("step") or {}
    # 选项签名人 sk: 区分同一步骤的 action 二段式确认子视图 / 不同来路的条件文案差异
    sig = "|".join(o.get("label", "") for o in (view.get("options") or []))
    h = hashlib.md5(sig.encode("utf-8")).hexdigest()[:8]
    return f"{tag}|{sop_id}|{st.get('id')}|{int(bool(st.get('risk')))}{int(bool(st.get('escalate')))}|{h}"


def active_sop(eng, session_sop):
    """跨 SOP 修复 (2026-08-27): to_sop 跳转后视图属于子引擎的 SOP。
    此前一律用会话 sop_id 标注, RLOS/LINK_LOS 等被套上 CSF 标签 → 语义扫描
    「空动作卡」大量假阳性。现按引擎链最内层如实归属。"""
    try:
        cur = eng.active()
    except AttributeError:
        return session_sop
    return ((cur.g.get("meta") or {}).get("sop_id") or session_sop)


def walk_lib(tag, index, out_dir, only=None, max_depth=40, max_edges_per_sop=5000):
    import kb_registry
    gd = kb_registry.graph_dir_path(kb_registry.lib_by_tag(tag))
    alarms = {a: [i for i in ids if (gd / f"{i}.json").is_file()]
              for a, ids in index["alarms"].items()}
    alarms = {a: v for a, v in alarms.items() if v}
    sop_map = {sid: m for sid, m in index["sops"].items()
               if (gd / f"{sid}.json").is_file()}
    v_f = open(out_dir / f"{tag}_views.jsonl", "w", encoding="utf-8")
    e_f = open(out_dir / f"{tag}_edges.jsonl", "w", encoding="utf-8")

    alarm_of = {}
    for a, ids in alarms.items():
        for sid in ids:
            alarm_of.setdefault(sid, []).append(a)

    seen_states, n_edges_total, n_term = set(), 0, 0
    cycles = 0
    skipped_over_budget = []
    sops = sorted(sop_map.keys()) if not only else [s for s in sorted(sop_map) if s in only]
    n_sop = 0
    for sop_id in sops:
        try:
            g = load_sop(sop_id)
        except FileNotFoundError as e:
            print(f"[{tag}] ✗ {sop_id}: {e}", file=sys.stderr)
            continue
        root = f"{tag}|{sop_id}|__ROOT__"
        queue = [(root, [])]
        local_states = {root}
        local_edges = set()
        n_sop += 1
        while queue:
            from_sk, choices = queue.pop(0)
            if len(local_edges) > max_edges_per_sop:
                skipped_over_budget.append(sop_id)
                break
            eng = WizardEngine(g, [], index)
            view, term, ok = None, None, True
            for c in choices:
                try:
                    view, term = eng.answer(c)
                except Exception as ex:      # 引擎防御分支抛错也如实记录
                    print(f"[{tag}] replay error {sop_id} seq={choices[-1:] if choices else []}: {ex}",
                          file=sys.stderr)
                    ok = False
                    break
            if not ok or term:
                continue
            if view is None and not choices:
                # 根视图 (未作任何选择): 3.1 定位 → 首问
                view, term = eng.peek(), None
            if view is None:
                continue
            cur_sop = active_sop(eng, sop_id)
            sk = state_key(tag, cur_sop, view)
            if sk in seen_states:
                continue
            seen_states.add(sk)
            cur_alarms = (eng.active().g.get("meta") or {}).get("alarms") \
                if cur_sop != sop_id else None
            first = {
                "sk": sk, "alarm": ",".join(cur_alarms or alarm_of.get(sop_id, [])),
                "sop": cur_sop, "session_sop": sop_id,
                "step": view.get("step"), "options": view.get("options"),
            }
            v_f.write(json.dumps(first, ensure_ascii=False) + "\n")
            depth = len(choices)
            for i, opt in enumerate(view.get("options") or [], 1):
                ekey = (sk, i)
                if ekey in local_edges:
                    continue
                local_edges.add(ekey)
                n_edges_total += 1
                nxt_choices = choices + [str(i)]
                try:
                    eng2 = WizardEngine(g, [], index)
                    cv, cterm = None, None
                    for c in nxt_choices:
                        cv, cterm = eng2.answer(c)
                except Exception as ex:
                    e_f.write(json.dumps({"tag": tag, "sop": sop_id, "from": sk, "idx": i,
                                          "opt": opt, "error": str(ex)[:120],
                                          "alarms": first["alarm"]}, ensure_ascii=False) + "\n")
                    continue
                rec = {"tag": tag, "sop": active_sop(eng2, sop_id), "from": sk, "idx": i,
                       "depth": depth + 1,
                       "opt": opt, "terminal": cterm,
                       "to_state": state_key(tag, active_sop(eng2, sop_id), cv)
                       if isinstance(cv, dict) else None,
                       "alarms": first["alarm"]}
                e_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                if cterm:
                    n_term += 1
                    continue
                if isinstance(cv, dict) and cv.get("options") is not None and depth + 1 <= max_depth:
                    tsk = rec["to_state"]
                    if tsk in local_states:
                        cycles += 1          # 合法环回(向导支持 b 返回), 记录但不重复展开
                        continue
                    local_states.add(tsk)
                    queue.append((tsk, nxt_choices))
                elif isinstance(cv, dict) and depth + 1 > max_depth:
                    e_f.write(json.dumps({"tag": tag, "sop": sop_id, "from": sk, "idx": i,
                                          "opt": opt, "error": "DEPTH_CAP",
                                          "alarms": first["alarm"]}, ensure_ascii=False) + "\n")
        if n_sop % 50 == 0:
            print(f"[{tag}] 已走 {n_sop}/{len(sops)} 份 · 去重边 {n_edges_total}", file=sys.stderr)

    v_f.close()
    e_f.close()
    summary = {"tag": tag, "sops": n_sop, "unique_views": len(seen_states),
               "branches_executed": n_edges_total, "terminal_hits": n_term,
               "loops_detected": cycles, "budget_capped": skipped_over_budget[:10]}
    (out_dir / f"{tag}_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--libs", default="OTN,FW,CT,R800")
    ap.add_argument("--out", default="/tmp/selftest_walk")
    ap.add_argument("--only", default=None, help="调试: 限定 sop_id (逗号分隔)")
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    index = load_index()
    only = set(args.only.split(",")) if args.only else None
    summaries = {}
    for tag in [t.strip().upper() for t in args.libs.split(",")]:
        summaries[tag] = walk_lib(tag, index, out_dir, only=only)
        print(json.dumps(summaries[tag], ensure_ascii=False))


if __name__ == "__main__":
    main()
