#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sync_from_drawio.py — 把 drawio 里的手动改动"导回" flows/*.py (方案 A)。

原理: py 是唯一真相源。sync 把 drawio 与 py 预期的差异 patch 进 py(原地改参数,
保留注释/变量名/函数结构), 然后 --update 重生成该页让 drawio 与 py 重新对齐。

支持的手动改动:
  ✓ 坐标变动 (x/y/w/h) → 替换为字面值 (丢失 CX-130 符号化, 几何正确)
  ✓ 文字变动 (节点 label)
  ✓ 删除节点 (+ 引用它的边)
  ✓ 新增节点 (+ 可选边)
  ✓ 边 变动 (label) / 新增 / 删除
  △ 边 锚点/waypoint/样式 变动 → 标记"需人工确认"(不自动改, 太易错)
  ✗ 节点 样式变动 → 跳过并标记(不自动改)

限制:
  - 仅支持"直线型" builder(顺序 add_* 调用)。循环型(ocsf_upstream/pub_low/pub_high)
    无法按调用顺序匹配 cell id, 报错跳过, 请手动改 py。
  - 新增节点插入位置在 return 前; 变量名 n_<seq>。

关键实现: ast 的 col_offset 是 UTF-8 字节偏移, 故全程用字节操作源码。

用法:
  python3 sync_from_drawio.py <页key>        # sync 单页
  python3 sync_from_drawio.py --all          # sync 所有有改动的页
  python3 sync_from_drawio.py <页key> --dry  # 只显示会改什么, 不写文件
"""
import ast
import inspect
from functools import partial
import re
import subprocess
import sys
from pathlib import Path

# 项目根目录加入 sys.path (tools/ 下运行也能 import flowlib / flows)
_TOOLS_DIR = Path(__file__).resolve().parent   # tools/ (含 flowlib.py + flows/)
_PROJ_ROOT = _TOOLS_DIR.parent
for _p in (str(_TOOLS_DIR), str(_PROJ_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import flowlib
import gen_flow_library as G
from flows import PAGES

# 注入公共子流程调用方 (公共页返回区由 CALLERS 生成, 与 gen 保持一致)
import flows.public as _pub
_pub.CALLERS = G.collect_public_callers()
from flowlib_diff import parse_cells, INDEX_IDS, DRAWIO

COORD_TOL = 1.0


class UnsupportedForSync(Exception):
    pass


# ============================================================
# 字面量/样式 辅助
# ============================================================
def _q(s):
    """双引号 Python 字符串字面量 (str)。"""
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


_STYLE_REVERSE = [
    ("STYLE_HIGH_RISK", flowlib.STYLE_HIGH_RISK),
    ("STYLE_END_BAD", flowlib.STYLE_END_BAD),
    ("STYLE_END_OK", flowlib.STYLE_END_OK),
    ("STYLE_START", flowlib.STYLE_START),
    ("STYLE_JUMP", flowlib.STYLE_JUMP),
    ("STYLE_DECISION", flowlib.STYLE_DECISION),
    ("STYLE_ACTION", flowlib.STYLE_ACTION),
    ("STYLE_WARN", flowlib.STYLE_WARN),
    ("STYLE_TITLE", flowlib.STYLE_TITLE),
    ("STYLE_NOTE", flowlib.STYLE_NOTE),
]


def style_to_const(style_str):
    for name, val in _STYLE_REVERSE:
        if style_str == val:
            return name
    return None


def _build_anchor_reverse():
    ex_map, en_map = {}, {}
    for key, (ex_str, en_str) in flowlib.ANCHOR.items():
        if ex_str != "_":
            m = re.search(r"exitX=([\d.]+);exitY=([\d.]+)", ex_str)
            if m:
                ex_map[(m.group(1), m.group(2))] = key
        if en_str and en_str != "_":
            m = re.search(r"entryX=([\d.]+);entryY=([\d.]+)", en_str)
            if m:
                en_map[(m.group(1), m.group(2))] = key
    return ex_map, en_map


_EX_MAP, _EN_MAP = _build_anchor_reverse()


def edge_style_to_kwargs(style_str):
    kw = {}
    sex = re.search(r"exitX=([\d.]+);exitY=([\d.]+)", style_str)
    sen = re.search(r"entryX=([\d.]+);entryY=([\d.]+)", style_str)
    if sex:
        kw["src_side"] = _EX_MAP.get((sex.group(1), sex.group(2)))
    if sen:
        kw["tgt_side"] = _EN_MAP.get((sen.group(1), sen.group(2)))
    if "strokeColor=#82b366" in style_str:
        kw["color"] = "green"
    elif "strokeColor=#b85450" in style_str:
        kw["color"] = "red"
    return kw


def edge_anchor_mode(style_str):
    """判定 edge 锚点同步模式 (用于 sync 时保留 drawio 路由)。
    返回 (mode, payload):
      ("semantic", (src_key, tgt_key)) — 两端均映射到语义 ANCHOR key
      ("raw", "exitX=..;exitY=..;entryX=..;entryY=..;") — 含自定义/角点锚点, 用原始串(anchors=)
      ("auto", None) — 无锚点(完全自动路由)
    """
    ex = re.search(r"exitX=([\d.]+);exitY=([\d.]+)", style_str)
    en = re.search(r"entryX=([\d.]+);entryY=([\d.]+)", style_str)
    ex_str = f"exitX={ex.group(1)};exitY={ex.group(2)};" if ex else ""
    en_str = f"entryX={en.group(1)};entryY={en.group(2)};" if en else ""
    ex_key = _EX_MAP.get((ex.group(1), ex.group(2))) if ex else None
    en_key = _EN_MAP.get((en.group(1), en.group(2))) if en else None
    if ex_key and en_key:
        return ("semantic", (ex_key, en_key))
    if ex or en:
        return ("raw", ex_str + en_str)
    return ("auto", None)


def rebuild_edge_call(src_var, tgt_var, cell):
    """根据 drawio cell 重建 add_edge 调用文本 (保留 drawio 的 label/锚点/waypoint/颜色)。"""
    mode, payload = edge_anchor_mode(cell["style"])
    parts = [f"p.add_edge({src_var}, {tgt_var}"]
    if cell["label"]:
        parts.append(f", label={_q(cell['label'])}")
    if mode == "raw":
        parts.append(f", anchors={_q(payload)}")
    elif mode == "semantic":
        sk, tk = payload
        if sk:
            parts.append(f', src_side="{sk}"')
        if tk:
            parts.append(f', tgt_side="{tk}"')
    # auto: 不加 src_side/tgt_side/anchors (完全自动路由)
    if cell["points"]:
        pts = ", ".join(f"({int(x)}, {int(y)})" for x, y in cell["points"])
        parts.append(f", points=[{pts}]")
    col = edge_style_to_kwargs(cell["style"]).get("color")
    if col:
        parts.append(f', color="{col}"')
    parts.append(")")
    return "".join(parts), mode


# ============================================================
# builder 解析
# ============================================================
_ADD_KIND = {"add_node": "node", "add_title": "title", "add_note": "note", "add_edge": "edge"}


def _is_add_call(call):
    f = call.func
    return (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
            and f.value.id == "p" and f.attr in _ADD_KIND)


def collect_calls(func_node):
    calls = []
    for stmt in func_node.body:
        if isinstance(stmt, (ast.For, ast.While, ast.If, ast.With, ast.Try)):
            raise UnsupportedForSync("builder 含循环/条件块, 无法自动 sync")
        call, var = None, None
        if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
            call = stmt.value
            if stmt.targets and isinstance(stmt.targets[0], ast.Name):
                var = stmt.targets[0].id
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            call = stmt.value
        if call is not None and _is_add_call(call):
            calls.append({"node": call, "stmt": stmt, "var": var,
                          "kind": _ADD_KIND[call.func.attr]})
    return calls


def get_builder_ast(fn):
    if isinstance(fn, partial):
        # 数据驱动页(2026-08-21 起家族 *_alarms.py 用 _chain spec): 显式拒绝而非崩溃
        raise UnsupportedForSync(
            "该页为数据驱动 spec(_chain.build_chain_page), 暂不支持自动回写; "
            "请按 diff 手改家族文件 _PAGES_DATA 的 nodes/edges 数据(几何字段 4/5=x/y)")
    fpath = Path(inspect.getsourcefile(fn))
    src = fpath.read_bytes()  # 字节! ast col_offset 是字节偏移
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == fn.__name__:
            return fpath, src, node
    raise RuntimeError(f"未找到函数 {fn.__name__}")


def build_id_maps(calls, page_key):
    id2call, id2var, var2id = {}, {}, {}
    for k, c in enumerate(calls):
        cid = f"{page_key}_{10 + k}"
        id2call[cid] = c
        if c["var"]:
            id2var[cid] = c["var"]
            var2id[c["var"]] = cid
    return id2call, id2var, var2id


# ============================================================
# 字节偏移编辑
# ============================================================
def line_starts_of(src_bytes):
    ls = [0]
    for i, b in enumerate(src_bytes):
        if b == 0x0A:  # \n
            ls.append(i + 1)
    return ls


def to_off(ls, lineno, col):
    return ls[lineno - 1] + col  # col 已是字节偏移


def apply_edits(src_bytes, edits):
    """edits: [(start_byte, end_byte, replacement_bytes)]。倒序应用。"""
    for s, e, txt in sorted(edits, key=lambda x: x[0], reverse=True):
        src_bytes = src_bytes[:s] + txt + src_bytes[e:]
    return src_bytes


def node_span(node, ls):
    return to_off(ls, node.lineno, node.col_offset), to_off(ls, node.end_lineno, node.end_col_offset)


def find_kw(call, name):
    for kw in call.keywords:
        if kw.arg == name:
            return kw
    return None


# ============================================================
# diff → ops
# ============================================================
def compute_ops(page_key, builder, actual_diag):
    fpath, src, func_node = get_builder_ast(builder)
    calls = collect_calls(func_node)
    id2call, id2var, var2id = build_id_maps(calls, page_key)

    exp = builder().build()
    ev, ee = parse_cells(exp)
    av, ae = parse_cells(actual_diag)

    ops = []
    for cid in sorted(set(ev) | set(av), key=lambda x: (len(x), x)):
        if cid in ev and cid in av:
            e, a = ev[cid], av[cid]
            coord = {k: a[k] for k in ("x", "y", "w", "h") if abs(e[k] - a[k]) > COORD_TOL}
            if coord:
                ops.append({"op": "coord", "id": cid, "vals": coord})
            if (e["text"] or "") != (a["text"] or ""):
                ops.append({"op": "text", "id": cid, "new": a["text"]})
            if e["style"] != a["style"]:
                ops.append({"op": "style_skip", "id": cid})
        elif cid in av:
            # 忽略自动注入的"返回告警索引-字母序"节点(由 Page.build() 统一加, 不该 sync 进 builder)
            if (av[cid]["text"] or "").strip() == "返回告警索引-字母序":
                continue
            ops.append({"op": "add_node", "id": cid, "cell": av[cid]})
        else:
            ops.append({"op": "del_node", "id": cid})

    for pair in sorted(set(ee) | set(ae), key=lambda p: (len(p[0]), p[0], len(p[1]), p[1])):
        if pair in ee and pair in ae:
            e, a = ee[pair], ae[pair]
            if (e["label"] or "") != (a["label"] or "") or e["style"] != a["style"] or e["points"] != a["points"]:
                ops.append({"op": "edge_change", "pair": pair, "cell": a})
        elif pair in ae:
            ops.append({"op": "edge_add", "pair": pair, "cell": ae[pair]})
        else:
            ops.append({"op": "edge_del", "pair": pair})
    return ops, (fpath, src, func_node, calls, id2call, id2var, var2id)


# ============================================================
# ops → 字节补丁
# ============================================================
def patch_ops(src, func_node, calls, id2call, id2var, var2id, ops):
    ls = line_starts_of(src)
    edits = []        # (start, end, bytes)
    inserts = []      # text(str) → 锚点插入
    deletions = []    # stmt 节点
    flags = []
    seq = 1000

    def span(nd):
        return node_span(nd, ls)

    for o in ops:
        kind = o["op"]
        if kind == "coord":
            c = id2call.get(o["id"])
            if not c:
                flags.append(f"{o['id']}: 找不到调用(可能循环型), 跳过坐标")
                continue
            for dim, val in o["vals"].items():
                kw = find_kw(c["node"], dim)
                if kw is None:
                    flags.append(f"{o['id']}: 无 {dim}= 参数, 跳过")
                    continue
                s, e = span(kw.value)
                v = int(val) if float(val).is_integer() else val
                edits.append((s, e, str(v).encode("utf-8")))
        elif kind == "text":
            c = id2call.get(o["id"])
            if not c or not c["node"].args:
                flags.append(f"{o['id']}: 找不到文字参数, 跳过")
                continue
            s, e = span(c["node"].args[0])
            edits.append((s, e, _q(o["new"]).encode("utf-8")))
        elif kind == "style_skip":
            flags.append(f"{o['id']}: 样式变动, 需人工确认(未自动改)")
        elif kind == "del_node":
            c = id2call.get(o["id"])
            if c:
                deletions.append(c["stmt"])
                # 连带删除引用该节点 var 的边 (否则重生成 NameError)
                del_var = c["var"]
                if del_var:
                    for ec in calls:
                        if ec["kind"] != "edge":
                            continue
                        a = ec["node"].args
                        if len(a) >= 2:
                            sn = a[0].id if isinstance(a[0], ast.Name) else None
                            tn = a[1].id if isinstance(a[1], ast.Name) else None
                            if sn == del_var or tn == del_var:
                                deletions.append(ec["stmt"])
        elif kind == "add_node":
            cell = o["cell"]
            const = style_to_const(cell["style"])
            style_arg = const if const else _q(cell["style"])
            var = f"n_{seq}"; seq += 1
            id2var[o["id"]] = var
            parts = [f'    {var} = p.add_node({_q(cell["text"])}, {style_arg}, '
                     f'x={int(cell["x"])}, y={int(cell["y"])}, w={int(cell["w"])}, h={int(cell["h"])}']
            if cell["link"]:
                m = re.search(r"data:page/(?:id|d),(\w+)", cell["link"])
                if m:
                    parts.append(f', link="{m.group(1)}"')
            if cell["attrs"]:
                attrs_str = ", ".join(f"{_q(k)}: {_q(v)}" for k, v in cell["attrs"].items())
                parts.append(f", attrs={{{attrs_str}}}")
            parts.append(")")
            inserts.append("".join(parts))
        elif kind == "edge_change":
            # 整调用重建: 按 drawio cell 重建 add_edge (保留 label/锚点/waypoint/颜色)
            # 角点/自定义锚点用 anchors= 保留 drawio 原始路由 (无法用语义 src_side 表达时)
            ec = _find_edge_call(calls, o["pair"], var2id)
            if ec is None:
                flags.append(f"边 {o['pair']}: 找不到 add_edge, 跳过")
                continue
            call = ec["node"]
            a = call.args
            sv = a[0].id if a and isinstance(a[0], ast.Name) else None
            tv = a[1].id if len(a) > 1 and isinstance(a[1], ast.Name) else None
            if not sv or not tv:
                flags.append(f"边 {o['pair']}: 端点非变量名, 跳过")
                continue
            new_text, mode = rebuild_edge_call(sv, tv, o["cell"])
            s, e = span(call)
            edits.append((s, e, new_text.encode("utf-8")))
            if mode == "raw":
                flags.append(f"边 {o['pair']}: 角点锚点→anchors= 保留 drawio 路由")
        elif kind == "edge_add":
            cell = o["cell"]
            sv = id2var.get(o["pair"][0]) or f"n_{o['pair'][0].rsplit('_',1)[-1]}"
            tv = id2var.get(o["pair"][1]) or f"n_{o['pair'][1].rsplit('_',1)[-1]}"
            kw = edge_style_to_kwargs(cell["style"])
            parts = [f"    p.add_edge({sv}, {tv}"]
            if cell["label"]:
                parts.append(f', label={_q(cell["label"])}')
            if kw.get("src_side"):
                parts.append(f', src_side="{kw["src_side"]}"')
            if kw.get("tgt_side"):
                parts.append(f', tgt_side="{kw["tgt_side"]}"')
            if cell["points"]:
                pts = ", ".join(f"({int(x)}, {int(y)})" for x, y in cell["points"])
                parts.append(f", points=[{pts}]")
            if kw.get("color"):
                parts.append(f', color="{kw["color"]}"')
            parts.append(")")
            inserts.append("".join(parts))
        elif kind == "edge_del":
            ec = _find_edge_call(calls, o["pair"], var2id)
            if ec is not None:
                deletions.append(ec["stmt"])

    # 删除: 整行(到下一行起点)
    for stmt in deletions:
        s = to_off(ls, stmt.lineno, 0)
        en = ls[stmt.end_lineno] if stmt.end_lineno < len(ls) else len(src)
        edits.append((s, en, b""))

    out = apply_edits(src, edits)
    # 插入: 在 "    return p" 行前逐个插入(用文本锚点, 操作解码后的 str 再编码)
    out_str = out.decode("utf-8")
    for txt in inserts:
        m = re.search(r"(^[ \t]*return p\b)", out_str, re.M)
        if m:
            out_str = out_str[:m.start()] + txt + "\n" + out_str[m.start():]
        else:
            out_str += "\n" + txt
    return out_str, flags


def _find_edge_call(calls, pair, var2id):
    sid, tid = pair
    for c in calls:
        if c["kind"] != "edge":
            continue
        a = c["node"].args
        if len(a) < 2:
            continue
        sn = a[0].id if isinstance(a[0], ast.Name) else None
        tn = a[1].id if isinstance(a[1], ast.Name) else None
        if var2id.get(sn) == sid and var2id.get(tn) == tid:
            return c
    return None


# ============================================================
# 主流程
# ============================================================
def sync_page(page_key, name, builder, actual_diag, dry=False):
    try:
        ops, ctx = compute_ops(page_key, builder, actual_diag)
    except UnsupportedForSync as e:
        return {"skipped": f"循环/条件型 builder: {e}", "flags": []}
    if not ops:
        return {"unchanged": True, "flags": []}

    fpath, src, func_node, calls, id2call, id2var, var2id = ctx
    new_src, flags = patch_ops(src, func_node, calls, id2call, id2var, var2id, ops)

    orig_str = src.decode("utf-8")
    if dry:
        return {"dry": True, "ops": len(ops), "flags": flags,
                "diff_preview": _unified_diff(orig_str, new_src, str(fpath))}
    if new_src != orig_str:
        fpath.write_text(new_src, encoding="utf-8")
    return {"written": fpath, "ops": len(ops), "flags": flags}


def _unified_diff(a, b, label):
    import difflib
    return "\n".join(difflib.unified_diff(a.splitlines(), b.splitlines(),
                                          fromfile=label, tofile=label + " (synced)", lineterm="", n=1))


def main():
    args = sys.argv[1:]
    dry = "--dry" in args
    do_all = "--all" in args
    targets = [a for a in args if not a.startswith("--")]

    if not DRAWIO.exists():
        print(f"✗ {DRAWIO} 不存在"); return 2
    import xml.etree.ElementTree as ET
    actual = {d.get("id"): d for d in ET.parse(DRAWIO).getroot().findall("diagram")}

    if do_all:
        pages = [(k, n, f) for k, n, f in PAGES if G.PAGE_IDS.get(k) in actual
                 and G.PAGE_IDS.get(k) not in INDEX_IDS]
    else:
        if not targets:
            print("用法: sync_from_drawio.py <页key> | --all [--dry]"); return 2
        pages = [(k, n, f) for k, n, f in PAGES if k == targets[0] or n == targets[0]]
        if not pages:
            print(f"✗ 未找到页面: {targets[0]}"); return 2

    any_change = False
    for key, name, fn in pages:
        did = G.PAGE_IDS[key]
        if did not in actual:
            print(f"[{name}] drawio 中无此页, 跳过"); continue
        res = sync_page(key, name, fn, actual[did], dry=dry)
        if res.get("skipped"):
            print(f"[{name}] ⚠ 跳过 — {res['skipped']}")
        elif res.get("unchanged"):
            print(f"[{name}] 无改动")
        elif res.get("dry"):
            print(f"[{name}] (dry) 将应用 {res['ops']} 处改动:")
            for fl in res["flags"]:
                print(f"    ⚠ {fl}")
            print(res["diff_preview"][:2000])
        else:
            any_change = True
            print(f"[{name}] ✓ 已写入 {res['written']} ({res['ops']} 处)")
            for fl in res["flags"]:
                print(f"    ⚠ {fl}")

    if any_change and not dry:
        print("\n[重生成变更页以对齐 id]")
        for key, name, fn in pages:
            r = subprocess.run([sys.executable, str(_TOOLS_DIR / "gen_flow_library.py"), "--update", key],
                               capture_output=True, text=True)
            print(f"  {name}: {'已重生成' if '更新' in r.stdout else '重生成失败'}")
        print("\n[复核 diff]")
        subprocess.run([sys.executable, str(_TOOLS_DIR / "flowlib_diff.py")] +
                       ([targets[0]] if (targets and not do_all) else []))
    return 0


if __name__ == "__main__":
    sys.exit(main())
