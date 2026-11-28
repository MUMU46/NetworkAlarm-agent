#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
flow_mermaid.py — 告警处理流程图(py 真相源)→ mermaid 文本, 含子流程递归。

数据通路: import gen_flow_library(注册 PAGE_IDS/NAMES) + flows._MODULES,
逐 build_xxx() 取 Page.cells(vertex/edge/UserObject link), 不解析 drawio XML。

用法:
  python3 tools/flow_mermaid.py RLOS                 # 主流程 + 递归子流程
  python3 tools/flow_mermaid.py RLOS --main-only     # 仅该告警自有页面
  python3 tools/flow_mermaid.py --list OTU           # 列出可匹配的告警页面
"""

import re
import sys
import json
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "tools"))

import kb_registry  # noqa: E402  三库注册表 (OTN/FW/CT; 图目录与 drawio 真相源单一事实源)

_PAGES = None          # key → {key, name, nodes[], edges[]}
_ALARM_PAGES = {}      # (alarm, main_only) → [page dict] 缓存

# 页面名匹配时的告警名变体归一(手册/知识库中的常见等价写法)
_VARIANTS = [
    (re.compile(r"^OTN_"), "OTU_"),      # OTN_LOF ↔ OTU_LOF 页面名
    (re.compile(r"_IOPM_"), "_IOP"),     # IOP_LOW_IOPM_LOW ↔ IOP_LOW
]


# ---------------------------------------------------------------- 页面加载

def _cell_style(cell):
    if cell.tag == "UserObject":
        mc = cell.find("mxCell")
        return (mc.get("style", "") if mc is not None else "")
    return cell.get("style", "")


def _cell_label(cell):
    return (cell.get("label") if cell.tag == "UserObject" else cell.get("value")) or ""


def _node_kind(style):
    """style 串 → 语义类型(与 flowlib STYLE_* 一一对应)。"""
    s = style or ""
    if s.startswith("text"):
        return "text"                       # title/note → 过滤
    if "rhombus" in s:
        return "decision"
    if s.startswith("ellipse"):
        if "#f8cecc" in s:
            return "end_bad"
        return "start" if "fontSize=13" in s else "end_ok"
    if s.startswith("shape=process"):
        return "jump"
    if "strokeColor=#b85450" in s and s.startswith("rounded=1"):
        return "action_risk"
    if s.startswith("rounded=1"):
        return "action"
    return "action"


def load_pages():
    """构建 key → page dict。进程内缓存(gen_flow_library import 一次)。
    遍历 flows.PAGES 注册表(与 gen_flow_library 同源) — 兼容数据驱动模块
    (partial(build_chain_page, spec) 无 build_ 函数, 2026-08-21)。"""
    global _PAGES
    if _PAGES is not None:
        return _PAGES
    import gen_flow_library as _g           # noqa: F401  模块级注入 flowlib.PAGE_IDS/NAMES
    import flows
    from flowlib import PAGE_NAMES
    pages = {}
    for _key, _name, fn in flows.PAGES:
        try:
            p = fn()
        except Exception as e:
            # 构建失败不阻断其余页面, 但必须留痕(此前静默 continue, 页面消失无从排查)
            print(f"[flow_mermaid] 构建失败 {_key}: {e}", file=sys.stderr)
            continue
        nodes, edges = [], []
        for c in p.cells:
            if c.get("edge"):
                edges.append({"src": c.get("source"), "tgt": c.get("target"),
                              "label": c.get("value") or ""})
                continue
            cid = c.get("id")
            if cid is None:
                continue                # UserObject 子 mxCell(无 id)等
            style = _cell_style(c)
            if _node_kind(style) == "text":
                continue                # 标题/说明文本节点
            label = _cell_label(c).strip()
            if not label:
                continue                # 空 label 装饰节点 (mermaid 不接受空串标签)
            if "返回告警索引" in label:
                continue                # 自动注入的返回导航节点
            m = re.search(r"data:page/id,page_([\w-]+)", c.get("link") or "")
            nodes.append({"id": cid, "label": label, "kind": _node_kind(style),
                          "link": m.group(1) if m else None})
        if not nodes:
            continue                    # 纯索引/空页不入图
        pages[p.key] = {"key": p.key, "name": PAGE_NAMES.get(p.key, p.key),
                        "nodes": nodes, "edges": edges}
    _PAGES = pages
    return pages


# ---------------------------------------------------------------- 告警 → 页面集合

def _norm(alarm):
    a = alarm.strip().upper().replace("-", "_").replace("/", "_")
    return a


def _match_main(alarm):
    """告警名(含变体) → 自有页面列表(页名「<告警>-xxx」前缀匹配)。"""
    pages = load_pages()
    norms = {_norm(alarm)}
    for pat, rep in _VARIANTS:
        for n in list(norms):
            if pat.search(n):
                norms.add(pat.sub(rep, n))
    hit = {}
    for pg in pages.values():
        nm = pg["name"].upper().replace("-", "_").replace("/", "_")
        for n in norms:
            if nm.startswith(n + "_"):
                hit[pg["key"]] = pg
                break
    return hit


def _sop_flow_pages(alarm):
    """告警无专属页面 → 查 SOP meta.alarms 命中的 SOP 的 flow_pages(页名匹配)。
    2026-08-21: 优先读统一索引 alarm_index.json 的 sops[].flow_pages(0 次全量读盘),
    索引缺失时回退逐个 glob 解析。"""
    au = alarm.upper()
    pages = load_pages()
    by_name = {pg["name"]: pg for pg in pages.values()}
    hit = {}
    idx_fp = _ROOT / "tools/sop_graph/alarm_index.json"
    try:
        idx = json.loads(idx_fp.read_text("utf-8"))
    except Exception as e:
        print(f"[flow_mermaid] alarm_index 读取失败, 回退 glob: {e}", file=sys.stderr)
        idx = None
    if idx is not None:
        sops_idx = idx.get("sops") or {}
        alarms_idx = idx.get("alarms") or {}
        for a in (au, au + "-FW"):
            sop_ids = alarms_idx.get(a) or []
            if isinstance(sop_ids, str):
                sop_ids = [sop_ids]
            for sid in sop_ids:
                for nm in (sops_idx.get(sid) or {}).get("flow_pages") or []:
                    if nm in by_name:
                        hit[by_name[nm]["key"]] = by_name[nm]
            if hit:
                break
        return hit
    import glob
    for fp in glob.glob(str(_ROOT / "tools/sop_graph/SOP-*.json")):
        try:
            d = json.loads(Path(fp).read_text("utf-8"))
        except Exception as e:
            print(f"[flow_mermaid] SOP 图解析失败(跳过): {Path(fp).name}: {e}", file=sys.stderr)
            continue
        meta = d.get("meta") or {}
        alarms = [a.upper() for a in (meta.get("alarms") or [])]
        if au not in alarms and not any(a.startswith(au + "/") or au in a.split("/") for a in alarms):
            continue
        for nm in meta.get("flow_pages") or []:
            if nm in by_name:
                hit[by_name[nm]["key"]] = by_name[nm]
        if hit:
            break
    return hit


# ---------------------------------------------------------------- FW 步骤图渲染 (2026-08-21)

_LIB_GRAPHS = {}       # tag -> (by_alarm, by_sop) 步骤图缓存 (2026-08-27 多库注册表化)


def _lib_graphs(tag):
    """tag 库的步骤图 → (告警名→图 dict, sop_id→图 dict)。"""
    if tag in _LIB_GRAPHS:
        return _LIB_GRAPHS[tag]
    import glob
    lib = kb_registry.lib_by_tag(tag)
    m, mso = {}, {}
    for fp in glob.glob(str(kb_registry.graph_dir_path(lib) / "SOP-*.json")):
        try:
            d = json.loads(Path(fp).read_text("utf-8"))
        except Exception as e:
            print(f"[flow_mermaid] {tag} 步骤图解析失败(跳过): {Path(fp).name}: {e}", file=sys.stderr)
            continue
        for a in (d.get("meta") or {}).get("alarms") or []:
            m.setdefault(a.upper(), d)
        mso[(d.get("meta") or {}).get("sop_id") or Path(fp).stem] = d
    _LIB_GRAPHS[tag] = (m, mso)
    return m, mso


def _fw_graphs():
    return _lib_graphs("FW")[0]


def _ct_graphs():
    return _lib_graphs("CT")


def _graph_for_sop(sop):
    """sop_id → (tag, 图dict) 或 (None, None); 非 OTN 命中按注册表序 FW>CT>R800。"""
    for lib in kb_registry.LIBS:
        tag = lib["tag"]
        if tag == "OTN":
            continue
        _mso = _lib_graphs(tag)[1]
        if sop in _mso:
            return tag, _mso[sop]
    return None, None


_FW_TERMINAL_KIND = {"END_OK": "end_ok", "END_NOP": "end_ok", "VERIFY": "end_ok",
                     "END_ESCALATE": "end_bad", "SECTION5": "end_bad", "ABORTED": "end_bad"}
_FW_TERMINAL_LABEL = {"END_OK": "告警消除\n处理结束", "END_NOP": "正常提示\n无需处理",
                      "VERIFY": "告警消除验证", "END_ESCALATE": "升级兜底\n联系售后",
                      "SECTION5": "旁路排查", "ABORTED": "会话中止"}


def _fw_pseudo_page(d, prefix="FW"):
    """非 OTN 步骤图 JSON → 伪页面 (steps→节点, branches→边, 终态→样式节点, NEXT→顺序推进)。
    prefix 决定默认页名与 key 前缀 ('FW-'/'CT-'), 节点 id 前缀共用 fws_ (页内作用域)。"""
    meta = d.get("meta") or {}
    code = (meta.get("alarms") or [prefix])[0]
    name = (meta.get("flow_pages") or [f"{prefix}-{code}-主流程"])[0]
    key = prefix.lower() + "_" + re.sub(r"\W+", "_", code).lower() + "_main"

    def _nid(sid):
        return "fws_" + re.sub(r"\W+", "_", sid)

    nodes, edges = [], []
    ent = d.get("entry") or {}
    conf = (ent.get("confirm") or "").strip()
    conf = re.sub(r"`[^`]*`", "", conf).strip()          # 去 [运维补充] 类标记
    nodes.append({"id": _nid("entry"), "label": (conf[:60] or "进入排查"),
                  "kind": "start", "link": None})
    steps = d.get("steps") or []
    node_ids = set()
    for s in steps:
        lbl = (s.get("title") or s.get("id") or "").strip()[:44]
        pos = "/".join(s.get("position") or [])
        if pos:
            lbl = f"{lbl}【{pos}】"
        nid = _nid(s["id"])
        node_ids.add(nid)
        # 2026-08-21: 判别分支 = 多 goto 目标或 action 回检; 通用回检(已消除/未消除/该侧告警消失)
        # 不算判别 → 查看/更换类步骤为矩形, 仅真正分流步骤为菱形 (FW OTRX_ABSENT 4-B 可拔插)
        goto_tgts = {t for b in s.get("branches") or [] for t in (b.get("to") or [])
                     if t not in ("NEXT", "END_OK", "END_ESCALATE", "END_NOP", "VERIFY", "SECTION5")}
        has_branch = len(goto_tgts) >= 2 or any(b.get("action") for b in s.get("branches") or [])
        kind = ("decision" if has_branch
                else "action_risk" if s.get("risk") else "action")
        nodes.append({"id": nid, "label": lbl, "kind": kind, "link": None})
    term_ids = {}

    def _term(t):
        if t not in term_ids:
            nid = _nid(t)
            term_ids[t] = nid
            nodes.append({"id": nid, "label": _FW_TERMINAL_LABEL.get(t, t),
                          "kind": _FW_TERMINAL_KIND.get(t, "end_ok"), "link": None})
        return term_ids[t]

    for i, s in enumerate(steps):
        sid = _nid(s["id"])
        nxt = _nid(steps[i + 1]["id"]) if i + 1 < len(steps) else _term("END_ESCALATE")
        # 判别分支 = 多 goto 目标 (去往不同步骤, 如「可拔插→重装/不可拔插→拔插机盘」) 或 action 回检;
        # 「已消除/未消除/该侧告警消失」为 fw_sop_gen 统一加的通用回检出口, 不算判别 (2026-08-21)
        goto_tgts = {t for b in s.get("branches") or [] for t in (b.get("to") or [])
                     if t not in ("NEXT", "END_OK", "END_ESCALATE", "END_NOP", "VERIFY", "SECTION5")}
        has_branch = len(goto_tgts) >= 2 or any(b.get("action") for b in s.get("branches") or [])
        for b in s.get("branches") or []:
            tos = b.get("to") or []
            if not tos:
                continue
            lbl = re.sub(r"`[^`]*`", "", b.get("if") or "").strip()[:26]
            if tos == ["NEXT"]:
                # NEXT 顺序边仅无判别分支时保留 (判别步骤 real/action 边已覆盖去向, 避免出边重复)
                if not has_branch:
                    edges.append({"src": sid, "tgt": nxt, "label": lbl})
                continue
            for t in tos:
                if t in _FW_TERMINAL_KIND:
                    edges.append({"src": sid, "tgt": _term(t), "label": lbl})
                elif _nid(t) in node_ids:
                    edges.append({"src": sid, "tgt": _nid(t), "label": lbl})
                # 其余未知目标不应出现(步骤图悬空校验为 0)
    if steps:
        edges.append({"src": _nid("entry"), "tgt": _nid(steps[0]["id"]), "label": ""})
    return {"key": key, "name": name, "nodes": nodes, "edges": edges}


# ---------------------------------------------------------------- FW drawio 页加载 (2026-08-21)

_LIB_DRAWIO = {}       # tag → {key: page} drawio 内容页缓存 (多库通用, 2026-08-27)


def _lib_drawio_pages(tag):
    """解析指定库 drawio 图集内容页 → {key: page}。真相源机制同 FW 原版,
    页名前缀/缓存键随库注册表走 ('FW-'/'CT-')。"""
    if tag in _LIB_DRAWIO:
        return _LIB_DRAWIO[tag]
    import xml.etree.ElementTree as ET
    lib = kb_registry.lib_by_tag(tag)
    fp = kb_registry.drawio_path(lib)
    prefix = lib.get("page_prefix") or tag
    out = {}
    try:
        root = ET.parse(str(fp)).getroot()
        for d in root.iter("diagram"):
            name = d.get("name") or ""
            m = re.match(rf"{prefix}-([\w/]+)-", name)
            if not m:
                continue
            key = prefix.lower() + "_" + re.sub(r"\W+", "_", m.group(1)).lower()
            nodes, edges = [], []
            for cell in d.iter():
                if cell.tag == "UserObject":
                    # 高危/跳转节点: label/link 在 UserObject 上, mxCell 子元素仅 style/geo
                    mc = cell.find("mxCell")
                    if mc is None or mc.get("edge") == "1":
                        continue
                    style = mc.get("style") or ""
                    if _node_kind(style) == "text":
                        continue
                    label = (cell.get("label") or "").strip()
                    if not label:
                        continue
                    cid = cell.get("id")
                    lk = re.search(r"data:page/id,page_([\w-]+)", cell.get("link") or "")
                    nodes.append({"id": cid, "label": label, "kind": _node_kind(style),
                                  "link": lk.group(1) if lk else None})
                elif cell.tag == "mxCell":
                    cid = cell.get("id")
                    if not cid or cid in ("0", "1"):
                        continue
                    if cell.get("edge") == "1":
                        edges.append({"src": cell.get("source"), "tgt": cell.get("target"),
                                      "label": cell.get("value") or ""})
                        continue
                    style = cell.get("style") or ""
                    if _node_kind(style) == "text":
                        continue
                    label = (cell.get("value") or "").strip()
                    if not label:
                        continue
                    lk = re.search(r"data:page/id,page_([\w-]+)", cell.get("link") or "")
                    nodes.append({"id": cid, "label": label, "kind": _node_kind(style),
                                  "link": lk.group(1) if lk else None})
            if nodes:
                out[key] = {"key": key, "name": name, "nodes": nodes, "edges": edges}
    except Exception as e:
        print(f"[flow_mermaid] {tag} drawio 解析失败, 回退伪页面: {e}", file=sys.stderr)
    _LIB_DRAWIO[tag] = out
    return out


def _fw_drawio_pages():
    return _lib_drawio_pages("FW")


def _ct_drawio_pages():
    return _lib_drawio_pages("CT")


def _lib_alarm_pages(alarm, tag):
    """非 OTN 库告警 → 页面映射 {key: page}: 优先该库 drawio 真相源, 无则伪页面;
    支持 <告警>-FW / <告警>-CT 写法选取多库同名的指定库侧。"""
    lib = kb_registry.lib_by_tag(tag)
    prefix = lib.get("page_prefix") or tag
    au = alarm.strip().upper()
    if au.endswith("-" + tag):
        au = au[: -(len(tag) + 1)]
    dw = _lib_drawio_pages(tag)
    hit = {k: v for k, v in dw.items() if v["name"].startswith(f"{prefix}-{au}-")}
    if hit:
        return hit
    d = _lib_graphs(tag)[0].get(au)
    if not d:
        return {}
    pg = _fw_pseudo_page(d, prefix)
    return {pg["key"]: pg}


def _fw_alarm_pages(alarm):
    """FW 告警 → 页面映射 {key: page}: 优先 FW drawio 真相源, 无则伪页面;
    支持 <告警>-FW 写法选取双库同名的 FW 侧。"""
    au = alarm.strip().upper()
    if au.endswith("-FW"):
        au = au[:-3]
    dw = _fw_drawio_pages()
    hit = {k: v for k, v in dw.items() if v["name"].startswith(f"FW-{au}-")}
    if hit:
        return hit
    d = _fw_graphs().get(au)
    if not d:
        return {}
    pg = _fw_pseudo_page(d)
    return {pg["key"]: pg}


def alarm_pages(alarm, main_only=False):
    """主页面 + 递归跳转子流程(公共子流程/他告警页)。返回按发现序的页面列表。
    无专属页面时回退该告警 SOP 声明的 flow_pages(如 PM_BDI 复用 OTU_LOF 页)。"""
    ck = (alarm.upper(), main_only)
    if ck in _ALARM_PAGES:
        return _ALARM_PAGES[ck]
    main = _match_main(alarm)
    fallback = False
    if not main:
        main = _sop_flow_pages(alarm)      # 回退: SOP meta.flow_pages 声明的关联页
        fallback = True
    if not main:
        main = _fw_alarm_pages(alarm)      # FW 告警: 步骤图 JSON → 伪页面 (2026-08-21)
        fallback = False                   # FW 原生图, 非借用
    if not main:
        main = _lib_alarm_pages(alarm, "CT")   # CT 告警: drawio 真相源/伪页面 (2026-08-27)
        fallback = False
    if not main:
        main = _lib_alarm_pages(alarm, "R800")  # R800 告警: drawio 真相源/伪页面 (2026-08-28)
        fallback = False
    if not main:
        return []
    pages = load_pages()
    result, seen, stack = [], set(main), list(main.values())
    while stack:
        pg = stack.pop(0)
        result.append(pg)
        if main_only:
            continue
        for n in pg["nodes"]:
            lk = n["link"]
            # 回退场景(告警无专属页, 借用他告警 SOP 关联页)不深递归他告警专属页,
            # 只跟公共子流程(pub_*), 防全图失控 (如 PM_BDI 借 OTU_LOF 页递归出 60+ 页)
            if fallback and not (lk or "").startswith("pub_"):
                continue
            if lk and lk in pages and lk not in seen:
                seen.add(lk)
                stack.append(pages[lk])
    _ALARM_PAGES[ck] = result
    return result


# ---------------------------------------------------------------- mermaid 生成

def _esc(text):
    t = (text or "").replace("\r", "")
    # mermaid markdown label: 行首「-/*」列表符与「1. 」编号会被当 markdown list,
    # 渲染成「Unsupported markdown: list」(2026-08-21: FW 伪页面 entry 以「1. 」开头触发)
    t = re.sub(r"(?m)^[ \t]*[-*+]\s+", "• ", t)
    t = re.sub(r"(?m)^[ \t]*\d+[.、]\s*", "", t)
    t = t.replace("\n", "<br/>")
    return (t.replace('"', "″").replace("'", "′")
             .replace("|", "∕").replace("#", "＃"))


_THEME_CLASSES = {
    # 浅色主题: 浅底深字 (高对比)
    "light": {
        "danger": "fill:#fde7e7,stroke:#b85450,stroke-width:2px,color:#7a1f1f",
        "done":   "fill:#e7f5e0,stroke:#82b366,color:#2f5d33",
        # 跳转/子流程: 明显偏紫 + 粗边框, 与默认节点淡蓝 #ECECFF 区分 (浅紫太淡易混淆)
        "jump":   "fill:#d5b3ee,stroke:#7d4fa8,stroke-width:2px,color:#382050",
        # 向导当前步骤定位: 亮黄底 + 橙描边 (最醒目, 深色主题下也可见)
        "highlight": "fill:#fff3c4,stroke:#e8a33d,stroke-width:3px,color:#7a5200",
    },
    # 深色主题: 深底亮字 + 亮边框 (深色背景下可见)
    "dark": {
        "danger": "fill:#4a1d1d,stroke:#e08a8a,stroke-width:2px,color:#ffd9d9",
        "done":   "fill:#1e3a24,stroke:#8ac49a,color:#d8f5dd",
        "jump":   "fill:#33244a,stroke:#b39ddb,color:#e8dcf7",
        "highlight": "fill:#4a3b0a,stroke:#f0c060,stroke-width:3px,color:#ffe9a8",
    },
}


def _blend_hl(kind_cls, hl_cls):
    """类型类 × 高亮 → 组合类: 高亮底色 + 类型描边/文字色 + 4px 加粗描边。
    mermaid 11 对同节点多 class 按赋值顺序编译进内联样式 (属性名 Map, 后到整组覆盖),
    同发 highlight+danger 时后赋值的 danger 会完全压掉黄色高亮 —— 高危/跳转/完成节点
    命中高亮时必须改发单一组合类, 两种语义 (当前步骤/高危红框) 同时可见 (2026-08-31)。"""
    def _parse(s):
        d = {}
        for kv in s.split(","):
            k, _, v = kv.partition(":")
            d[k.strip()] = v.strip()
        return d
    d = _parse(kind_cls)
    d["fill"] = _parse(hl_cls)["fill"]
    d["stroke-width"] = "4px"
    return ",".join(f"{k}:{v}" for k, v in d.items())


for _t, _c in _THEME_CLASSES.items():
    for _k in ("danger", "done", "jump"):
        _c[f"{_k}_hl"] = _blend_hl(_c[_k], _c["highlight"])


def _render(pgs, clickable=False, theme="light", direction="TD", highlight=None):
    """页面列表 → mermaid 文本 + 跳转表。clickable: 跳转节点生成 click 回调行。
    direction: TD(默认, 竖向) / LR(横向) 等 mermaid 合法流向。
    highlight: 需高亮的节点 id 列表 (向导当前步骤定位, 2026-08-21)。"""
    ids = {n["id"] for pg in pgs for n in pg["nodes"]}
    danger, green, jump, end_bad, jumps = [], [], [], [], {}
    hl = set(highlight or []) & ids
    cls = _THEME_CLASSES.get(theme, _THEME_CLASSES["light"])
    lines = [f"graph {direction}"]
    for pg in pgs:
        lines.append(f'  subgraph {pg["key"]}["{_esc(pg["name"])}"]')
        for n in pg["nodes"]:
            lbl = _esc(n["label"])
            if n["kind"] == "decision":
                lines.append(f'    {n["id"]}{{"{lbl}"}}')
            elif n["kind"] in ("start", "end_ok", "end_bad"):
                lines.append(f'    {n["id"]}(["{lbl}"])')
            else:
                lines.append(f'    {n["id"]}["{lbl}"]')
            if n["kind"] == "action_risk":
                danger.append(n["id"])
            elif n["kind"] == "end_ok":
                green.append(n["id"])
            elif n["kind"] == "jump":
                jump.append(n["id"])
                if n["link"]:
                    jumps[n["id"]] = n["link"]
            elif n["kind"] == "end_bad":
                end_bad.append(n["id"])
        lines.append("  end")
    for pg in pgs:
        for e in pg["edges"]:
            if e["src"] not in ids or e["tgt"] not in ids:
                continue                    # 悬边(连到被过滤的文本/导航节点)
            lbl = _esc(e["label"])
            # 边标签必须加引号: 未引号的 |label| 中半角括号会破坏 mermaid 解析
            # (存量标签 LINK_LOS 4-F「…需考虑以下情况（1) 光模块…」, SSM_SD→LINK_LOS
            # 转入子向导 2026-08-29 首次进入该页, 整页渲染失败; 引号内 _esc 已防 ")
            lines.append(f'  {e["src"]} -->|"{lbl}"| {e["tgt"]}' if lbl
                         else f'  {e["src"]} --> {e["tgt"]}')
    lines += [
        f"  classDef danger {cls['danger']}",
        f"  classDef done {cls['done']}",
        f"  classDef jump {cls['jump']}",
        f"  classDef highlight {cls['highlight']}",
    ]
    if hl:
        # 命中高亮的类型节点 (高危/跳转/结束) 改发 *_hl 组合类, 不同节点双发
        # highlight+类型类 (mermaid 后赋值者覆盖 → 高亮被整组压制, 2026-08-31);
        # 纯 highlight 仅留给无类型类的普通节点
        lines += [f"  classDef {k}_hl {cls[f'{k}_hl']}"
                  for k in ("danger", "done", "jump")]
        typed = set(danger) | set(green) | set(jump) | set(end_bad)
        pure = sorted(hl - typed)
        if pure:
            lines.append("  class " + ",".join(pure) + " highlight")
    for arr, c in ((danger, "danger"), (green, "done"),
                   (jump, "jump"), (end_bad, "danger")):
        plain = [i for i in arr if i not in hl]
        hot = [i for i in arr if i in hl]
        if plain:
            lines.append("  class " + ",".join(plain) + f" {c}")
        if hot:
            lines.append("  class " + ",".join(hot) + f" {c}_hl")
    if clickable and jumps:                 # securityLevel:'loose' 下生效
        for nid in jumps:
            lines.append(f"  click {nid} _flowJump \"进入子流程\"")
    return "\n".join(lines), jumps


def main_page(alarm):
    """告警 → 主流程页 dict(页名「<告警>-主流程」优先, 否则首页/回退页)。"""
    pgs = alarm_pages(alarm)
    if not pgs:
        return None
    for pg in pgs:
        if pg["name"].endswith("-主流程"):
            return pg
    return pgs[0]


def _alarm_sop_candidates(alarm):
    """告警名 → 全部候选 SOP id (alarm_index.alarms, 多 SOP 告警按索引序)。
    大小写变体键全收 (fDISABLE/Fdisable 双键各指向一份 SOP, 只取首个会漏)。"""
    try:
        idx = json.loads((_ROOT / "tools/sop_graph/alarm_index.json").read_text("utf-8"))
        alarms = idx.get("alarms") or {}
        au = alarm.upper()
        variants = [v for k, v in alarms.items() if k.upper() == au]
        exact = alarms.get(alarm) or alarms.get(au) or []
        seen, out = set(), []
        for grp in list(exact) + variants:
            for sid in grp:
                if sid not in seen:
                    seen.add(sid)
                    out.append(sid)
        return out
    except Exception:
        return []


def _sop_has_step(sid, step_id):
    """该 SOP 步骤图是否含此步骤 id (子流程行 id 取 # 前基名; 含子流程壳)。
    按注册表遍历四库图目录 (2026-08-28: 此前硬编码 fw+otn 漏 CT/R800)。"""
    for lib in kb_registry.LIBS:
        p = kb_registry.graph_dir_path(lib) / f"{sid}.json"
        if not p.exists():
            continue
        try:
            g = json.loads(p.read_text("utf-8"))
        except Exception:
            continue
        base = step_id.split("#")[0]
        if any(isinstance(s, dict) and s.get("id") == base for s in g.get("steps", [])) \
                or base in (g.get("subflows") or {}):
            return True
    return False


def _hl_pick(pg, st):
    """页面内精选「向导当前步骤」对应节点 (2026-08-31 收紧)。
    此前页面名主题词/关键词路径点亮目标页内全部主题相关节点 (4-C 一步点亮 6 个,
    其中 4 个高危), 高危组合类上线后集体变黄, 误读为多步同时执行 —— 定位语义是
    「当前走到的一步」, 只应点亮对应节点。
    计分: 步骤标题 token (中文 2 字滑窗 + 拉丁词) 逐节点数命中数, risk 一致性 +1
    (SOP 步骤高危 ↔ 图节点 action_risk, 区分「对端/本端」同构句); 取最高分并列者,
    最高分 < 3 视为泛标题不精选 (返回 None 由调用方回退主题集兜底)。"""
    title = (st.get("title") or "").strip()
    kws = set()
    for w in re.findall(r"[\u4e00-\u9fff]{2,}", title):
        for i in range(len(w) - 1):
            kws.add(w[i:i + 2])
    for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]+", title):
        kws.add(w.upper())
    if not kws:
        return None
    risk = bool(st.get("risk"))
    scored = []
    for n in pg["nodes"]:
        if n["kind"] == "text":
            continue
        s = sum(1 for w in kws if w in n["label"])
        if s <= 0:
            continue
        if risk == (n["kind"] == "action_risk"):
            s += 1
        scored.append((s, n["id"]))
    if not scored:
        return None
    top = max(s for s, _ in scored)
    if top < 3:
        return None
    return sorted(i for s, i in scored if s == top)


def _step_loc(alarm, step_id, sop=None):
    """向导当前步骤 → 流程图定位 (2026-08-21 左右分栏实时关联)。
    返回 {pages: 面包屑页 key 路径, nodes: 高亮节点 id, step} 或 None。
    匹配限定在当前告警 SOP 的 flow_pages 页面集内 (防跨告警误配, 如 4-C 硬环回
    曾命中 FLEXO 页); 步骤文本含「公共子流程: X」/「子流程: X」时定位到跳转 link 页。
    多 SOP 告警 (索引多命中, 如 IOP_LOW→OTN族SOP+FW专属): 未显式给 sop 上下文时
    逐候选试到步骤 id 命中为止, 不再只赌第一命中 (2026-08-21, 39 个 FW 图曾落空)。"""
    if sop:
        sid = sop
    else:
        cands = _alarm_sop_candidates(alarm)
        if not cands:
            return None
        sid = next((c for c in cands if _sop_has_step(c, step_id)), cands[0])
    # 库路由: sop_id 所在库由注册表寻址 (OTN 走注册表页, FW/CT 走各自 drawio 真相源)
    _lib = kb_registry.lib_of_graph(sid)
    if _lib is None:
        return None
    tag = _lib["tag"]
    if tag != "OTN":
        # FW/CT: 优先本库 drawio 页 (节点文本「4-B 检查…」前缀匹配步骤 id), 无则伪页面
        prefix = _lib.get("page_prefix") or tag
        try:
            g = json.loads((kb_registry.graph_dir_path(_lib) / f"{sid}.json").read_text("utf-8"))
        except Exception as e:
            print(f"[flow_mermaid] {tag} 步骤图读取失败 {sid}: {e}", file=sys.stderr)
            return None
        code = (g["meta"].get("alarms") or ["?"])[0]
        dw = _lib_drawio_pages(tag)
        pg = next((v for k, v in dw.items() if v["name"].startswith(f"{prefix}-{code}-")), None)
        base_id = step_id.split("#")[0]
        if pg is not None:
            nid = next((n["id"] for n in pg["nodes"]
                        if n["label"].lstrip().startswith(base_id + " ")), None)
            if nid is None:
                # 特制页节点无「4-B 」id 前缀: 用步骤标题关键词匹配节点 (2026-08-21)
                st = next((s for s in g.get("steps", []) if s["id"] == base_id), None)
                if st:
                    kws = set()
                    for w in re.findall(r"[\u4e00-\u9fff]{2,}", st.get("title") or ""):
                        for i in range(len(w) - 1):
                            kws.add(w[i:i + 2])          # 中文 2 字滑窗 (防中英混排整词)
                    kws |= set(re.findall(r"[A-Za-z]{2,}", (st.get("title") or "").upper()))
                    best = max(((sum(1 for w in kws if w in n["label"]), n["id"])
                                for n in pg["nodes"] if any(w in n["label"] for w in kws)),
                               default=None)
                    if best:
                        nid = best[1]
            return {"pages": [pg["key"]], "nodes": [nid] if nid else [], "step": step_id,
                    "lib": tag}
        pg2 = _fw_pseudo_page(g, prefix)
        nid = "fws_" + re.sub(r"\W+", "_", step_id)
        return {"pages": [pg2["key"]], "nodes": [nid] if any(n["id"] == nid for n in pg2["nodes"]) else [],
                "step": step_id, "lib": tag}
    g = None
    try:
        g = json.loads((kb_registry.graph_dir_path(_lib) / f"{sid}.json").read_text("utf-8"))
    except Exception as e:
        print(f"[flow_mermaid] 步骤图读取失败 {sid}: {e}", file=sys.stderr)
        return None
    base_id = step_id.split("#")[0]                     # 子流程行 id「4-E-1#1」→ 子流程 id「4-E-1」
    st = next((s for s in g.get("steps", []) if s["id"] == base_id), None)
    if st is None:
        # 子流程步骤: 用 title + 前几行 action 匹配 (2026-08-21 修复子流程无流程图)
        sf = (g.get("subflows") or {}).get(base_id)
        if sf:
            st = {"id": base_id, "title": sf.get("title") or "",
                  "actions": [" ".join(str(r.get("action", "")) for r in (sf.get("rows") or [])[:3])]}
    if not st:
        return None
    text = (st.get("title") or "") + " " + " ".join(str(a) for a in (st.get("actions") or [])[:1])
    pages = load_pages()
    # -L/-H 后缀仅对「成对拆分的 IOP 子流程」生效 (图内同时存在 base-L 与 base-H);
    # 恰好以 -L 结尾的其他子流程 (如 LOC 4-B-L 逐层 Layer 表) 不套用, 走标题主题词匹配
    _sfs = g.get("subflows") or {}
    _is_iop_pair = base_id.endswith(("-L", "-H")) and \
        (base_id[:-2] + "-H" in _sfs and base_id[:-2] + "-L" in _sfs)
    # 子流程 -L/-H 后缀: IOP_LOW 处理 → pub_low, IOP_HIGH 处理 → pub_high (2026-08-21 批量拆分)
    if _is_iop_pair:
        pub_key = "pub_low" if base_id.endswith("-L") else "pub_high"
        tgt = pages.get(pub_key)
        if tgt:
            maink = (main_page(alarm) or {}).get("key")
            return {"pages": ([maink] if maink and maink != tgt["key"] else []) + [tgt["key"]],
                    "nodes": [], "step": step_id}
    # 子流程行按行号分段定位公共页: 4-A-1-T 行 3-11 IOP_LOW→pub_low / 12-16 IOP_HIGH→pub_high,
    # 其余行(测量/判断)→pub_opwr 入口 (2026-08-21 处理步骤时右侧流程图跟随子流程推进)
    # 行号区间兜底仅对成对 -L/-H IOP 子流程生效, 防误伤逐层排查表等行 3+ 的普通子流程
    if "#" in step_id and base_id.startswith("4-") and _is_iop_pair:
        sf0 = (g.get("subflows") or {}).get(base_id)
        if sf0:
            mrow = re.search(r"#(\d+)$", step_id)
            if mrow:
                rn = int(mrow.group(1))
                row_txt = next((str(r.get("action", "")) for r in sf0.get("rows") or []
                                if str(r.get("no")) == str(rn)), "")
                pub = None
                for pk, pg in pages.items():
                    if pk.startswith("pub_"):
                        name = pg.get("name", "")
                        if "IOP_LOW" in row_txt and "过低" in name:
                            pub = pk
                        elif "IOP_HIGH" in row_txt and "过高" in name:
                            pub = pk
                        elif "IOP_LOW" in row_txt and "光功率过低" in name:
                            pub = pk
                        elif "IOP_HIGH" in row_txt and "光功率过高" in name:
                            pub = pk
                if pub is None:
                    # 兜底: 行 3-11 默认 IOP_LOW, 12+ 默认 IOP_HIGH (行号区间已知模板)
                    if rn >= 12:
                        pub = next((k for k in pages if k == "pub_high"), None)
                    elif rn >= 3:
                        pub = next((k for k in pages if k == "pub_low"), None)
                if pub:
                    tgt = pages.get(pub)
                    if tgt:
                        maink = (main_page(alarm) or {}).get("key")
                        return {"pages": ([maink] if maink and maink != tgt["key"] else []) + [tgt["key"]],
                                "nodes": [], "step": step_id}
    # 子流程引用公共页: 「复用公共子流程 pub_linefault」→ 直接定位 pub_ 页 (2026-08-21)
    em = re.search(r"\b(pub_[a-z_]+)\b", text)
    if em:
        tgt = pages.get(em.group(1))
        if tgt:
            maink = (main_page(alarm) or {}).get("key")
            return {"pages": ([maink] if maink and maink != tgt["key"] else []) + [tgt["key"]],
                    "nodes": [], "step": base_id}
    fps = (g.get("meta") or {}).get("flow_pages") or []
    cand = {pg["key"]: pg for pg in pages.values()
            if any(fp in pg["name"] or pg["name"] in fp for fp in fps)}
    maink = (main_page(alarm) or {}).get("key")     # 面包屑主流程 (全库)
    # 跳转步骤: 文本含「公共子流程: X」/「子流程: X」 → 定位到跳转 link 目标页 (全库, 不限于 cand)
    jm = re.search(r"(?:公共子流程|子流程)[:：]\s*([^\n（(]{1,12})", text)
    if jm:
        kw = jm.group(1).strip()
        for pg in pages.values():
            for n in pg["nodes"]:
                if n.get("link") and kw in n["label"]:
                    tgt = pages.get(n["link"])
                    if tgt:
                        return {"pages": ([maink] if maink and maink != tgt["key"] else []) + [tgt["key"]],
                                "nodes": [n["id"]], "step": step_id}
    # 页面名主题词优先 (2026-08-21): 步骤标题含「多波/单波/光功率/线路…」→ 直接定位到
    # 页面名含该主题词的页 (页面名短且主题明确, 比节点文本匹配稳: 4-E 多波分流→多波页,
    # 4-B 光功率→公共-光功率检查页; 节点文本匹配曾把 4-E 误配到单波页)
    # 候选含全库公共页 (pub_*), 供子流程引用 (如 4-B-1 光功率过低 → pub_low, 不在 flow_pages 里)
    search_pool = dict(cand)
    for k, pg in pages.items():
        if k.startswith("pub_") and k not in search_pool:
            search_pool[k] = pg
    title = st.get("title") or ""
    for kw in ("支路侧", "支路", "线路盘", "过低", "过高", "多波", "单波", "光功率", "线路", "环回",
               "机盘", "环境", "门限", "光纤", "色散", "时钟", "电源", "风扇", "激光器", "交叉"):
        if kw in title:
            page_hits = [k for k in search_pool if kw in search_pool[k]["name"]]
            if page_hits:
                tgt = search_pool[page_hits[0]]
                # 只点当前步骤对应节点 (标题 token 精选, 2026-08-31); 泛标题回退主题集
                nodes = _hl_pick(tgt, st) or [
                    n["id"] for n in tgt["nodes"]
                    if any(w in n["label"] for w in (kw, title[:6]))
                    and n["kind"] != "text"][:6]
                return {"pages": ([maink] if maink and maink != tgt["key"] else []) + [tgt["key"]],
                        "nodes": nodes, "step": step_id}
    # 文本关键词匹配 (限定 cand 页面集内; 中文无空格 → 2 字滑窗切词)
    _STOP = {"检查", "排查", "处理", "进入", "判断", "查询", "查看", "操作", "确认",
             "进行", "是否", "应该", "一个", "对应", "步骤", "告警", "然后", "回检",
             "完成", "消除", "消失", "正常", "异常", "故障", "错误", "解决"}
    kws = []
    for w in re.findall(r"[\u4e00-\u9fffA-Za-z_]{2,}", text):
        if w in _STOP:
            continue
        for i in range(len(w) - 1):
            k = w[i:i + 2]
            if k not in _STOP:
                kws.append(k)
        if len(w) >= 3:
            kws.append(w)
    kws = list(dict.fromkeys(kws))
    if not kws:
        return None
    best = []
    for pk, pg in cand.items():
        for n in pg["nodes"]:
            score = sum(1 for w in kws if w in n["label"])
            if score >= 2 or (score == 1 and len(kws) <= 3):
                best.append((score, pk, n["id"]))
    if not best:
        return None
    top = max(b[0] for b in best)
    hits = [b for b in best if b[0] == top]
    target = hits[0][1]
    # 同页面名路径收紧 (2026-08-31): 目标页确定后按标题精选当前节点, 并列最高分保留
    nodes = _hl_pick(cand[target], st) or sorted({b[2] for b in hits if b[1] == target})
    return {"pages": ([maink] if maink and maink != target else []) + [target],
            "nodes": nodes, "step": step_id}


def _alarm_sop_id(alarm):
    """告警名 → OTN SOP id (alarm_index.alarms)。"""
    try:
        idx = json.loads((_ROOT / "tools/sop_graph/alarm_index.json").read_text("utf-8"))
        alarms = idx.get("alarms") or {}
        ids = alarms.get(alarm.upper()) or []
        if not ids:  # 大小写回退 (TCMi_BIP8_SD 索引精确名, upper 不命中)
            ids = next((v for k, v in alarms.items() if k.upper() == alarm.upper()), []) or []
        return ids[0] if ids else None
    except Exception:
        return None


def _loc_page_names(keys):
    """面包屑页 key 链 → 显示名 (2026-08-25)。
    loc.pages 是完整定位链 (如 [swf_main, pub_linefault]), 而响应 pages 只含被渲染的
    末页 — 前端按 pages 反查名字会漏链上父页, 面包屑显示成原始 key (swf_main ▸ …)。
    全页表解析: OTN 注册表 + FW/CT drawio 页表; 未知 key 原样返回。"""
    names = []
    for k in keys:
        pg = (load_pages().get(k) or _fw_drawio_pages().get(k)
              or _ct_drawio_pages().get(k))
        names.append(pg["name"] if pg else k)
    return names


def flow_graph(alarm, page=None, main_only=False, all_pages=False, theme="light", sop=None,
               direction="TD", step=None):
    """统一入口。
    默认 → 主流程单页(clickable, 紫色跳转节点可点下钻);
    page → 渲染该页(clickable); all_pages → 全量递归; main_only → 自有页面集合;
    sop → SOP id 上下文: 命中 FW 步骤图时优先渲染 FW 侧(双库同名告警选库, 2026-08-21);
    direction → mermaid 流向 (TD 竖向默认 / LR 横向, 供「复制源码」出横向排版);
    step → 向导当前步骤 id: 定位到该步骤对应的流程图页面并高亮命中节点, 返回 loc
           {pages 面包屑, nodes 高亮节点, step} (左右分栏实时关联, 2026-08-21)。"""
    loc = _step_loc(alarm, step, sop) if step else None
    if loc:
        page = loc["pages"][-1] if loc["pages"] else page
        loc["names"] = _loc_page_names(loc["pages"])   # 平行显示名, 免前端反查漏父页
    # 定位与渲染共用同一 SOP 选择: 多候选告警 (如 BACKUP_DOWN→OTN族+FW专属) 无显式
    # sop 上下文时, 按步骤 id 命中者选库渲染, 否则定位落到 FW 页而渲染仍查 OTN 页表
    if step and not sop:
        _cands = _alarm_sop_candidates(alarm)
        _hit = next((c for c in _cands if _sop_has_step(c, step)), None)
        if _hit:
            sop = _hit
    tag_d, fw_d = None, None
    if sop:
        tag_d, fw_d = _graph_for_sop(sop)     # 非 OTN 命中 (FW>CT), 2026-08-27
    if fw_d is not None:
        lib = kb_registry.lib_by_tag(tag_d)
        prefix = lib.get("page_prefix") or tag_d
        code = (fw_d["meta"].get("alarms") or ["?"])[0]
        dw = _lib_drawio_pages(tag_d)
        pg = next((v for k, v in dw.items() if v["name"].startswith(f"{prefix}-{code}-")), None)
        if pg is None:
            pg = _fw_pseudo_page(fw_d, prefix)   # drawio 页缺失回退伪页面
        text, jumps = _render([pg], True, theme, direction,
                              highlight=(loc["nodes"] if loc else None))
        stats = {"n_pages": 1,
                 "nodes": len(pg["nodes"]),
                 "edges": len(pg["edges"])}
        return {"mermaid": text,
                "pages": [{"key": pg["key"], "name": pg["name"]}],
                "jumps": jumps,
                "main": pg["key"],
                "fallback": False,
                "fw": True,
                "lib": tag_d,
                "loc": loc,
                **stats}
    pgs = alarm_pages(alarm, main_only) if main_only else alarm_pages(alarm)
    if not pgs:
        return {"error": f"未找到告警 [{alarm}] 的流程图页面(含 SOP 关联页回退)",
                "code": "FLOW_NOT_FOUND"}
    fallback = not _match_main(alarm)         # 无专属页, 借用 SOP 声明的关联页 → 前端需提示
    mp = main_page(alarm)
    clickable = True                          # 全模式开放跳转点击 (单页下钻 / 全景图点子图)
    if page:
        pg = next((p for p in pgs if p["key"] == page), None)
        if pg is None:                      # 下钻目标页不在初始集合(跨告警/公共页)
            pg = load_pages().get(page)
        if pg is None:
            return {"error": f"页面 [{page}] 不存在", "code": "PAGE_NOT_FOUND"}
        pgs = [pg]
    elif not all_pages and not main_only and mp:
        pgs = [mp]
    hl = loc["nodes"] if loc else None
    text, jumps = _render(pgs, clickable, theme, direction, highlight=hl)
    mp = main_page(alarm)
    stats = {"n_pages": len(pgs),
             "nodes": sum(len(p["nodes"]) for p in pgs),
             "edges": sum(1 for p in pgs for e in p["edges"]
                          if e["src"] in {n["id"] for n in p["nodes"]}
                          and e["tgt"] in {n["id"] for n in p["nodes"]})}
    return {"mermaid": text,
            "pages": [{"key": p["key"], "name": p["name"]} for p in pgs],
            "jumps": jumps,
            "main": (mp or {}).get("key"),
            "fallback": fallback,
            "fw": bool(pgs and pgs[0].get("key", "").startswith(("fw_", "ct_"))),
            "lib": ("OTN" if not (pgs and pgs[0].get("key", "").startswith(("fw_", "ct_")))
                    else ("FW" if pgs[0]["key"].startswith("fw_") else "CT")),
            "loc": loc,
            **stats}


def to_mermaid(alarm, main_only=False):
    """兼容旧入口: 全量/仅自有页。"""
    return flow_graph(alarm, main_only=main_only)


# ---------------------------------------------------------------- CLI

def _cli():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main_only = "--main-only" in sys.argv
    if not args:
        print(__doc__)
        return 1
    if args[0] == "--list":
        kw = _norm(args[1]) if len(args) > 1 else ""
        for pg in load_pages().values():
            if not kw or kw in pg["name"].upper().replace("-", "_"):
                print(f'{pg["key"]:24} {pg["name"]}')
        return 0
    r = to_mermaid(args[0], main_only)
    if "error" in r:
        print(r["error"], file=sys.stderr)
        return 1
    print(r["mermaid"])
    print(f"\n%% {r['nodes']} 节点 / {r['edges']} 边 / {r['n_pages']} 页: "
          + ", ".join(p["name"] for p in r["pages"]), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
