#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_expr.py — SOP 步骤「AI 表述优化」缓存层 (2026-09-12 试点)。

定位: 步骤图 JSON 是路由真相源 (引擎/sop_audit/sop_invariants 全链不动);
本模块在 **sop_api 序列化层** 旁挂一份 LLM 离线改写的表述缓存 —— 有缓存且
hash 对得上时把 peek.step.actions 换成润色文本 (原文本存 step.orig 供前端
切换), 无缓存/hash 不匹配回落原文, 向导行为与今日完全一致。

安全模型 (防编造红线, 全确定性零 LLM):
  - 只改写 actions (步骤操作内容 / 子流程行 action); title/criteria/分支/
    选项/goto/risk 等路由与结构字段一律不送 LLM、不替换;
  - 改写产物必须过 check_actions 校验器: 数字/单位零增删、位置标记与引用
    类 token 零增删、高危词表词不丢、条数与编号不变、长度比 0.5~2.5、
    加粗标记不减; 任一不过即弃用该条 (生成时拦截 + apply 时防御性复验);
  - 缓存按「原文 hash」键控: SOP 数据一变 hash 即失配, 陈旧缓存自然失效。

产物目录: tools/sop_graph_expr/{库tag}/{sop_id}.json (生成工具 sop_expr_gen.py)。
"""

import hashlib
import json
import re
from pathlib import Path

import kb_registry
from flowlib import HIGH_RISK_RULES

PROMPT_VERSION = "v1"
EXPR_DIR = Path(__file__).resolve().parent / "sop_graph_expr"

# 高危词表 (与 flowlib.HIGH_RISK_RULES 单一事实源, 此处摊平供文本校验)
_RISK_WORDS = sorted({w for words, _ in HIGH_RISK_RULES for w in words},
                     key=len, reverse=True)

_NUM_RE = re.compile(r"\d+(?:\.\d+)?")
_BRACKET_RES = (re.compile(r"【[^】]*】"), re.compile(r"\[\[[^\]]+\]\]"),
                re.compile(r"《[^》]*》"))
_CODE_RE = re.compile(r"[A-Z][A-Z0-9_]{2,}")
_ITEM_NO_RE = re.compile(r"^\s*(\d+)")


# ---------------- 原文定位 (引擎视图 id → 图 JSON 原文) ----------------

def _steps_map(g):
    return {s.get("id"): s for s in (g.get("steps") or [])}


def orig_actions(g, view_id):
    """引擎 peek.step.id → 图 JSON 里的原文 actions 列表; 未知/占位返回 None。
    行 id 形如 "4-B-1#2" (子流程 sid#行no), 步骤 id 形如 "4-B"。"""
    if not view_id:
        return None
    if "#" in str(view_id):
        sid, _, no = str(view_id).rpartition("#")
        rows = ((g.get("subflows") or {}).get(sid) or {}).get("rows") or []
        for i, r in enumerate(rows):
            if str(r.get("no") or i + 1) == str(no):
                act = r.get("action")
                return [act] if str(act or "").strip() else None
        return None
    st = _steps_map(g).get(view_id)
    if st is not None:
        acts = [a for a in (st.get("actions") or []) if str(a).strip()]
        return acts or None
    return None          # 子流程占位视图 (rows 空, 引擎合成文案) / 虚拟首问等


def unit_hash(actions):
    return hashlib.sha1(json.dumps(list(actions), ensure_ascii=False,
                                   sort_keys=False).encode("utf-8")).hexdigest()[:16]


def gen_units(g):
    """生成侧: 图 JSON → {视图id: 原文actions} 待改写清单 (步骤 + 子流程行)。"""
    units = {}
    for s in g.get("steps") or []:
        acts = [a for a in (s.get("actions") or []) if str(a).strip()]
        if acts:
            units[s["id"]] = acts
    for sid, sub in (g.get("subflows") or {}).items():
        for i, r in enumerate(sub.get("rows") or []):
            a = str(r.get("action") or "").strip()
            if a and a != "—":
                units[f"{sid}#{r.get('no') or i + 1}"] = [a]
    return units


# ---------------- 确定性校验器 (零 LLM) ----------------

def _tokens(text):
    return [t for t in re.split(r"\s+", text) if t]


def _norm_path_tok(t):
    # 菜单路径归一: 剥加粗与首尾中英引号 (路径本体仍须逐字一致,
    # 只是不让加粗/引号位置移动造成假阳性)
    return t.replace('**', '').strip("\u0022“”‘’「」")


_QPATH_RE = re.compile("[\u201c\u0022][^\u201c\u201d\u0022]{1,40}[\u201d\u0022](?:\uff1e[\u201c\u0022][^\u201c\u201d\u0022]{1,40}[\u201d\u0022])+")



def _extract_paths(text):
    # 提取菜单路径集合: 引号菜单序列整段提取 (路径嵌长句中不再把整句当
    # token, 整句改写曾致批量假阳性); 其余含全角大于号的空白 token 兜底
    out = set()
    for m in _QPATH_RE.finditer(text or ''):
        out.add(_norm_path_tok(m.group(0)))
    rest = _QPATH_RE.sub(' ', text or '')
    for t in _tokens(rest):
        if '\uff1e' in t:
            out.add(_norm_path_tok(t))
    return out



def _extract(text, rx):
    return set(rx.findall(text or ""))


def check_actions(orig, new):
    """改写合规校验。返回违例列表 (空 = 通过)。
    双向集合比较: 原文有的不能丢 (数字/标记/引用/码/菜单路径), 新文本不能
    无中生有同类 token —— 防编造数值、编造菜单路径、编造告警码。"""
    v = []
    o_all = "\n".join(str(x) for x in orig)
    n_all = "\n".join(str(x) for x in new)
    if len(new) != len(orig):
        v.append(f"条数变化 {len(orig)}→{len(new)}")
        return v
    for i, (a, b) in enumerate(zip(orig, new)):
        ma, mb = _ITEM_NO_RE.match(str(a).strip()), _ITEM_NO_RE.match(str(b).strip())
        if ma and mb and ma.group(1) != mb.group(1):
            v.append(f"第{i + 1}条编号 {ma.group(1)}→{mb.group(1)}")
    o_nums, n_nums = _extract(o_all, _NUM_RE), _extract(n_all, _NUM_RE)
    if o_nums - n_nums:
        v.append(f"数字丢失: {sorted(o_nums - n_nums)[:5]}")
    if n_nums - o_nums:
        v.append(f"新增数字: {sorted(n_nums - o_nums)[:5]}")
    for rx in _BRACKET_RES:
        o_t, n_t = _extract(o_all, rx), _extract(n_all, rx)
        if o_t - n_t:
            v.append(f"标记丢失: {sorted(o_t - n_t)[:3]}")
        if n_t - o_t:
            v.append(f"新增标记: {sorted(n_t - o_t)[:3]}")
    o_codes, n_codes = _extract(o_all, _CODE_RE), _extract(n_all, _CODE_RE)
    if o_codes - n_codes:
        v.append(f"告警码丢失: {sorted(o_codes - n_codes)[:5]}")
    if n_codes - o_codes:
        v.append(f"新增告警码: {sorted(n_codes - o_codes)[:5]}")
    o_paths, n_paths = _extract_paths(o_all), _extract_paths(n_all)
    if o_paths - n_paths or n_paths - o_paths:
        v.append(f"菜单路径变动: {sorted((o_paths - n_paths) | (n_paths - o_paths))[:3]}")
    for w in _RISK_WORDS:
        if w in o_all and w not in n_all:
            v.append(f"高危词丢失: {w}")
            break
    ratio = len(n_all) / max(1, len(o_all))
    if not 0.5 <= ratio <= 2.5:
        v.append(f"长度比越界 {ratio:.2f}")
    if n_all.count("**") < o_all.count("**"):
        v.append("加粗标记减少")
    return v


def strip_added_marks(orig, new):
    """LLM 凭空新增的【】/[[...]]/《...》标记确定性剥离 (只删原文没有的, 原文
    本有的不动), 供生成侧复检 —— 位置标记是冗余装饰, 删除无损语义零风险;
    数字/路径/告警码不适用此机制 (语义承载, 不可自动剥)。"""
    text_o = "\n".join(str(x) for x in orig)
    allow = set()
    for rx in _BRACKET_RES:
        allow |= set(rx.findall(text_o))
    out = []
    for item in new:
        s = str(item)
        for rx in _BRACKET_RES:
            for m in set(rx.findall(s)):
                if m not in allow:
                    s = s.replace(m, "", 1)
        s = re.sub(r"\s{2,}", " ", s)
        out.append(s)
    return out


# ---------------- 缓存读取与视图 overlay ----------------

_CACHE_MEMO = {}      # sop_id → (mtime, data)


def cache_path(sop_id, root=None):
    base = Path(root) if root else EXPR_DIR
    for lib in kb_registry.LIBS:
        p = base / lib["tag"] / f"{sop_id}.json"
        if p.is_file():
            return p
    return None


def load_cache(sop_id, root=None):
    p = cache_path(sop_id, root)
    if not p:
        return None
    mtime = p.stat().st_mtime
    hit = _CACHE_MEMO.get(sop_id)
    if hit and hit[0] == mtime and (root is None or Path(hit[2]) == p):
        return hit[1]
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict) or data.get("prompt_version") != PROMPT_VERSION:
        return None
    _CACHE_MEMO[sop_id] = (mtime, data, str(p))
    return data


def apply_expr(g, peek, root=None):
    """把表述缓存 overlay 到引擎 peek 上 (原地)。命中返回 True。
    失配/无缓存/防御性复验不过 → 不动 peek, 返回 False (回落原文)。"""
    step = (peek or {}).get("step") or {}
    vid = step.get("id")
    orig = orig_actions(g, vid)
    if not orig or not step.get("actions"):
        return False
    sop_id = (g.get("meta") or {}).get("sop_id")
    cache = load_cache(sop_id, root)
    if not cache:
        return False
    unit = (cache.get("units") or {}).get(vid)
    if not isinstance(unit, dict) or unit.get("hash") != unit_hash(orig):
        return False
    new = unit.get("actions")
    if not isinstance(new, list) or not new:
        return False
    if check_actions(orig, new):        # 缓存被手改/数据漂移的防御性复验
        return False
    step["orig"] = {"actions": list(orig)}
    step["actions"] = [str(x) for x in new]
    step["expr"] = True
    return True


# ---------------- LLM prompt (生成侧共用) ----------------

def build_prompt(actions, risk_words=None):
    risk_line = ""
    if risk_words:
        risk_line = ("\n0. 本条包含以下高危操作关键词, 改写后必须**逐字保留** (一字不差, "
                     "不得同义替换): " + "、".join(risk_words) + ";")
    return (
        "你是资深光传输网络(OTN)运维文档编辑。请把下面的 SOP 步骤操作内容改写得"
        "通顺、易读、动作导向, 只改表述, 不改事实与结构。硬性约束:"
        + risk_line +
        "\n1. 所有数字/阈值/单位/编号一个不能增、删、改 (如 -18dBm、10^-3、第 4 项、"
        "步骤 4-B、3.2 节); 不要补充任何原文没有的数字、时长、次数;\n"
        "2. 【网管】【下站】等位置标记、[[...]] 引用、《...》手册名、含全角＞的"
        "网管菜单路径、CLI 命令、大写告警码 (如 OTU_LOF/IOP_LOW) 必须原样保留, "
        "不得新增同类标记;\n"
        "3. 子项条数不变, 保持每条开头的编号 (1. 2. 3.), 不合并、不拆分;\n"
        "4. **加粗**标记只能多不能少; 语义、条件、执行者、工具一律不变, "
        "不补充原文没有的操作经验或建议;\n"
        "5. 只输出 JSON: {\"actions\": [\"...\", ...]}, 不要输出任何其他文字。\n"
        "待改写操作内容:\n" + json.dumps(list(actions), ensure_ascii=False)
    )


def parse_llm_json(text):
    """LLM 返回 → {"actions": [...]} | None (剥代码围栏/截取首尾花括号)。"""
    if not text:
        return None
    s = re.sub(r"```(?:json)?|```", "", str(text)).strip()
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        return None
    try:
        out = json.loads(s[i:j + 1])
    except Exception:
        return None
    if isinstance(out, dict) and isinstance(out.get("actions"), list):
        return out
    return None
