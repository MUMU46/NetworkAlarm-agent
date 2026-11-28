#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_expr_gen.py — SOP 步骤「AI 表述优化」缓存生成 (离线批量, 2026-09-12 试点)。

对指定 SOP 的步骤 actions / 子流程行 action 逐条调 LLM 改写, 逐条过
sop_expr.check_actions 确定性校验器 (数字/标记/引用/高危词/条数零漂移),
只把通过校验的条目写入 tools/sop_graph_expr/{库tag}/{sop_id}.json。
校验不过/解析失败 → 该条不进缓存 (Web 侧自动回落 SOP 原文)。

用法:
  python3 tools/sop_expr_gen.py OTU_LOF            # 按 SOP 前缀生成 (OTN 库)
  python3 tools/sop_expr_gen.py RLOS --lib FW      # 指定库
  python3 tools/sop_expr_gen.py --all --lib OTN    # 整库
  python3 tools/sop_expr_gen.py OTU_LOF --force    # 已有缓存也重生成
  python3 tools/sop_expr_gen.py OTU_LOF --dry      # 只试跑不落盘

批处理口径 (LLM 差分实战经验): 单条直调不走 llm_chat 熔断, 超时默认 60s
(SOP_EXPR_TIMEOUT 可调), 重试 2 次带退避, 条间限速 0.3s。
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kb_registry
import sop_expr
from sop_assistant import _norm_base, llm_config, ssl_context


def _chat(prompt, timeout, retries=2, max_tokens=2000, effort="low"):
    key, base, model, _src = llm_config()
    if not key:
        sys.exit("未配置 LLM 密钥 (llm_config.json 或 LLM_API_KEY 环境变量)")
    # GLM-5.3 系列强制思考 (默认 max 档, 小任务会把 max_tokens 全花在推理上),
    # 顶层 reasoning_effort 控制档位; 端点不认该参数 (HTTP 400) 时去掉重试
    for extra in ({"reasoning_effort": effort}, {}):
        req = urllib.request.Request(
            _norm_base(base) + "/chat/completions",
            data=json.dumps({"model": model, "temperature": 0.2,
                             "max_tokens": max_tokens,
                             "messages": [{"role": "user", "content": prompt}],
                             **extra}).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {key}"})
        out = _try(req, timeout, retries)
        if out is not None:
            return out
    return None


def _try(req, timeout, retries):
    last = None
    for attempt in range(max(1, retries)):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as r:
                out = json.loads(r.read())
                return out["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            if e.code == 400:
                return None          # 参数不认 → 上层换参数形态重试
            last = e
            if attempt + 1 < max(1, retries):
                time.sleep(2 * (attempt + 1))
        except Exception as e:
            last = e
            if attempt + 1 < max(1, retries):
                time.sleep(2 * (attempt + 1))
    print(f"    [调用失败: {last}]", file=sys.stderr)
    return None


def _sop_files(libs, codes, want_all):
    """{sop_id: path} — 按库 tag 过滤 + SOP 前缀匹配 (OTU_LOF 匹配 SOP-OTU_LOF-*)。"""
    out = {}
    for lib in libs:
        d = kb_registry.graph_dir_path(lib)
        for p in sorted(d.glob("SOP-*.json")):
            sid = p.stem
            if not want_all and not codes:
                continue
            if want_all or any(sid.upper().startswith(f"SOP-{c.upper()}") for c in codes):
                out[sid] = (lib["tag"], p)
    return out


def _rewrite_one(vid, orig, timeout):
    """单条改写: LLM 调用 + 解析 + 校验。返回 (vid, unit|None, 失败原因|None)。"""
    text = "\n".join(str(x) for x in orig)
    risk_words = [w for w in sop_expr._RISK_WORDS if w in text]
    resp = _chat(sop_expr.build_prompt(orig, risk_words), timeout)
    parsed = sop_expr.parse_llm_json(resp)
    if not parsed:
        return vid, None, "LLM 返回不可解析"
    actions = parsed["actions"]
    if sop_expr.check_actions(orig, actions):
        # LLM 凭空新增位置标记类 → 确定性剥离后复检 (只删原文没有的标记)
        stripped = sop_expr.strip_added_marks(orig, actions)
        if not sop_expr.check_actions(orig, stripped):
            actions = stripped
    bad = sop_expr.check_actions(orig, actions)
    if bad:
        return vid, None, "; ".join(bad[:3])
    return vid, {"hash": sop_expr.unit_hash(orig),
                 "actions": [str(x) for x in actions]}, None


def gen_sop(tag, sop_id, path, timeout, force, dry, concurrency):
    g = json.loads(path.read_text(encoding="utf-8"))
    units = sop_expr.gen_units(g)
    cache_p = sop_expr.EXPR_DIR / tag / f"{sop_id}.json"
    old = None
    if cache_p.is_file():
        try:
            old = json.loads(cache_p.read_text(encoding="utf-8"))
        except Exception:
            old = None
    if old and old.get("prompt_version") != sop_expr.PROMPT_VERSION:
        old = None
    out_units, fails, skipped = {}, [], 0
    todo = []
    for vid, orig in units.items():
        if not force and old:
            u = (old.get("units") or {}).get(vid)
            if u and u.get("hash") == sop_expr.unit_hash(orig):
                out_units[vid] = u          # 原文未变, 沿用旧改写
                skipped += 1
                continue
        todo.append((vid, orig))
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as ex:
        for vid, unit, why in ex.map(lambda a: _rewrite_one(a[0], a[1], timeout), todo):
            if unit:
                out_units[vid] = unit
            else:
                fails.append((vid, why))
    total = len(units)
    ok = len(out_units)
    print(f"[{tag}] {sop_id}: {total} 条 | 调用 {len(todo)} 沿用 {skipped} "
          f"| 通过 {ok} | 未过 {len(fails)}", flush=True)
    for vid, msg in fails[:5]:
        print(f"    ✗ {vid}: {msg}")
    if len(fails) > 5:
        print(f"    ... 其余 {len(fails) - 5} 条略")
    if not dry and out_units:
        cache_p.parent.mkdir(parents=True, exist_ok=True)
        cache_p.write_text(json.dumps(
            {"prompt_version": sop_expr.PROMPT_VERSION, "sop_id": sop_id,
             "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
             "units": dict(sorted(out_units.items()))},
            ensure_ascii=False, indent=1), encoding="utf-8")
    return total, ok, len(fails), skipped


def main():
    ap = argparse.ArgumentParser(description="SOP 表述优化缓存生成")
    ap.add_argument("codes", nargs="*", help="SOP 前缀 (如 OTU_LOF); 省略须配 --all")
    ap.add_argument("--lib", help="限定库 (OTN/FW/CT/R800), 默认全库按前缀找")
    ap.add_argument("--all", action="store_true", help="整库 (配合 --lib)")
    ap.add_argument("--force", action="store_true", help="原文未变也重新改写")
    ap.add_argument("--dry", action="store_true", help="不落盘")
    ap.add_argument("--limit", type=int, default=0, help="最多处理 N 份 (试跑)")
    ap.add_argument("--concurrency", type=int, default=1,
                    help="LLM 并发数 (整库放量建议 5)")
    ap.add_argument("--timeout", type=float,
                    default=float(__import__("os").environ.get("SOP_EXPR_TIMEOUT", "60")))
    args = ap.parse_args()
    if not args.codes and not args.all:
        ap.error("请给出 SOP 前缀, 或用 --all 整库")
    libs = kb_registry.LIBS
    if args.lib:
        lib = kb_registry.lib_by_tag(args.lib)
        if not lib:
            ap.error(f"未知库 {args.lib} (可选 {'/'.join(l['tag'] for l in libs)})")
        libs = [lib]
    files = _sop_files(libs, args.codes, args.all)
    if not files:
        sys.exit("未匹配到 SOP (前缀需形如 OTU_LOF, 匹配 SOP-OTU_LOF-*)")
    if args.limit:
        files = dict(list(files.items())[:args.limit])
    print(f"共 {len(files)} 份 SOP; 超时 {args.timeout}s, 并发 {args.concurrency}, "
          f"prompt {sop_expr.PROMPT_VERSION}, 落盘 {'否(dry)' if args.dry else '是'}")
    T = OK = F = S = 0
    t0 = time.time()
    for sid, (tag, p) in files.items():
        t, ok, f, s = gen_sop(tag, sid, p, args.timeout, args.force, args.dry,
                              args.concurrency)
        T, OK, F, S = T + t, OK + ok, F + f, S + s
    print(f"合计: {T} 条 | 通过 {OK} | 未过 {F} | 沿用 {S} | 耗时 {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
