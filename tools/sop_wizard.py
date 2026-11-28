#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_wizard.py — 告警处理逐步向导 (CLI 薄壳) + WizardEngine (确定性路由引擎)。

输入告警代码 → 反查步骤图 → 交互式逐步执行:
  定位(3.1) → 第一分叉(3.2) → 步骤循环(动作/检查点/分支选项) → 终态出报告。

分层 (供 sop_api/网管/agent 复用):
  WizardEngine — 纯路由状态机 (无 print/input, peek()/answer() 返回 dict)
  Wizard       — 交互 CLI 薄壳 (渲染 Engine 数据 + input 循环, 行为与原版一致)
  finish_data  — 终态结构化 (verification/escalate/report)
  finish       — 终态渲染 (CLI 用)

分支语义 (与 sop_parser 对应):
  路由 to=[步骤id] / 终态 END_OK(消除)/VERIFY(第6节验证)/END_ESCALATE(升级兜底)/
  SECTION5(第5节旁路)/END_NOP(无需处理) / NEXT(顺序下一节点)
  跨SOP to_sop → 嵌套向导 (递归) / 动作 action → 执行后回检 (消除→结束 / 仍存在→继续)

用法: python3 sop_wizard.py [告警代码]  (省略则交互输入; 支持 q 退出, b 返回)
"""

import copy
import json
import os
import re
import sys
from pathlib import Path

from sop_parser import find_refs

_ROOT = Path(__file__).resolve().parent.parent
_GRAPH_DIR = _ROOT / "tools/sop_graph"
ARROW = "→"

import kb_registry  # noqa: E402  三库注册表 (OTN/FW/CT; load_sop 回退链单一事实源)

TERMINAL_NAMES = {
    "END_OK": "✅ 处理完成（告警消除）",
    "VERIFY": "进入第 6 节告警消除验证",
    "END_ESCALATE": "🆙 升级兜底（联系烽火通信售后维护工程师）",
    "SECTION5": "进入第 5 节旁路排查",
    "END_NOP": "无需处理（正常提示告警）",
    "ABORTED": "⏹️ 已中止",
}
TERMINALS = set(TERMINAL_NAMES)


# P1 (2026-09-03 走查簇2 M3, 71 HIGH + ~410 MED): 高危换盘动词词元 —— 预览截断
# 不得切半/整段丢 («更换机盘/光模块/线路盘/支路盘（高危）» 在报告判词全文不可见曾致
# OSC/MS/RS/OTU 误码族 HIGH 71 条)。判词层 _ACTION_NAME cap=56 + 本词元保护。
_RISK_VERB_RE = re.compile(
    r"(?:更换|(?<!可)拔插|(?<!可)插拔|重装|重新安装)[^，。；]{0,12}?(?:机盘|光模块|线路盘|支路盘|盘)(?:（高危）)?")
    # (?<!可): 排除「可插拔光模块」描述性子串 (括注说明非处置动词, MS_LIMIT/RS_LOF 误报)


def _ACTION_NAME(raw, cap=28):
    """action 选项去向的动作本体命名 (2026-08-29 FW/CT 走查 M3):
    取首子句 (。，；为界; 不用顿号 —— 括号内枚举「换对端光模块/机盘」防切半),
    首子句超 cap 字再截, 截点落在未闭合括号内则延至闭合处 (配平), 仍无闭合则
    回退到开括号前。空串返回空串。
    2026-09-03 P1: ①截点落在【位置】标记内延至】闭合 (防「→【下站·高危」半标);
    ②高危换盘动词保护 —— 窗口边缘跨界或落在窗口外的换盘动词, 延伸至词元末尾
    (判定句+处置动词完整可见, 上限为词元自然结束不吞后续子句)。"""
    if not raw:
        return ""
    raw = raw.replace("**", "").replace("`", "")
    # 子句边界不得落在【位置】/（括注）内 (「【下站，在对端站】…」的逗号非边界,
    # 2026-09-03 P1: 曾把子句切在标记内致后续换盘动词整段丢失, PM_LOM 4-D 型)
    m = None
    for mm in re.finditer(r"[。，；]", raw):
        pre = raw[:mm.start()]
        if pre.count("【") - pre.count("】") > 0 or pre.count("（") - pre.count("）") > 0:
            continue
        m = mm
        break
    seg = raw[:m.start()] if m and m.start() <= 40 else raw
    # 首子句不含高危换盘词元而全文含 → 延伸至**末个**词元末尾 (覆盖全部换盘枚举:
    # «远程复位，更换单盘（高危）» 型 / «…更换发光模块…或更换本端线路盘（高危）» 型,
    # 2026-09-03 P1: 判词必须含处置动词, 保护倒换异常 4-B-3#6 / RS_OOF 4-E-C 走查 HIGH)
    if not _RISK_VERB_RE.search(seg):
        ms = list(_RISK_VERB_RE.finditer(raw))
        if ms:
            seg = raw[:ms[-1].end()]
    # 子句截断切进括号 (子句边界在 ( … 内): 延至闭合处保配平, 附近无闭合则退开括号前
    depth = seg.count("（") - seg.count("）")
    if depth > 0:
        close = raw.find("）", len(seg))
        if 0 <= close <= len(seg) + 14:
            seg = raw[:close + 1]
        else:
            open_at = seg.rfind("（")
            if open_at > 8:
                seg = seg[:open_at]
    if len(seg) <= cap:
        return seg
    cut = seg[:cap]
    depth = cut.count("（") - cut.count("）")
    if depth > 0:
        close = seg.find("）", cap)
        if 0 <= close <= cap + 14:
            cut = seg[:close + 1]
        else:
            open_at = cut.rfind("（")
            if open_at > 8:
                cut = cut[:open_at]
    # 【位置】标记配平: 截点落在【…】内 → 延至】后 (附近无闭合则退开标前)
    if cut.count("【") - cut.count("】") > 0:
        close = seg.find("】", cap)
        if 0 <= close <= cap + 10:
            cut = seg[:close + 1]
        else:
            open_at = cut.rfind("【")
            if open_at > 8:
                cut = cut[:open_at]
    # 高危换盘动词保护: 窗口边缘起 (cap-8) 仍有词元跨界/落在窗外 → 延伸至该词元末尾
    m2s = [mm for mm in _RISK_VERB_RE.finditer(seg) if mm.end() > cap - 8]
    if m2s and m2s[-1].end() > len(cut):
        cut = seg[:m2s[-1].end()]
    return cut


def load_index():
    return json.loads((_GRAPH_DIR / "alarm_index.json").read_text(encoding="utf-8"))


# (2026-08-27 评审 P2-8: 原此处 _GRAPH_FW_DIR 为死变量已删; FW/CT 图一律经 kb_registry 寻址)


_SOP_CACHE = {}   # 文件路径 → 已解析图 (进程内; deepcopy 返回防消费方变异污染缓存)


def load_sop(sop_id):
    """sop_id → 步骤图 dict。寻址顺序: 显式覆盖目录 (--graph-dir / 测试注入, 向后兼容)
    → 注册表回退链 (OTN→FW→CT, 2026-08-27); 无命中显式抛 FileNotFoundError。"""
    f = _GRAPH_DIR / (sop_id + ".json")
    if not f.exists():
        p = kb_registry.graph_json_path(sop_id)
        if p is None:
            raise FileNotFoundError(f"未找到步骤图: {sop_id} (三库均无)")
        f = p
    key = str(f)
    d = _SOP_CACHE.get(key)
    if d is None:
        d = json.loads(f.read_text(encoding="utf-8"))
        _SOP_CACHE[key] = d
    return copy.deepcopy(d)


def lookup(index, alarm):
    """告警代码/笔记名 → [(sop_id, key)]: 笔记名先归一为告警名, 精确优先再斜杠拆词。
    P1: index["lookup"] 归一键预计算表提供 O(1) 快路径; 无表时回退全量扫描 (向后兼容)。
    2026-08-29 FW/CT 走查: 归一 (去下划线) 会让 LOOP_L 与 LOOPL 共键 —— 候选被族
    SOP 吞并, choice 永远选不到 LOOP_L 自己的 SOP (整文件错走 LOOPL 族, HIGH)。
    原始码在 alarms 表精确命中时直接返回该键候选, 归一/拆词仅作未命中回退。"""
    alarm = index.get("notes", {}).get(alarm, alarm)
    if alarm in index.get("alarms", {}):
        return [(s, alarm) for s in index["alarms"][alarm]]
    lm = index.get("lookup")
    if lm is not None:
        hits = []
        for t in [alarm.upper().replace("_", "")] + [p.upper().replace("_", "")
                                                     for p in alarm.split("/") if p]:
            for key in lm.get(t, []):
                hits += [(s, key) for s in index["alarms"].get(key, [])]
        seen, out = set(), []
        for s, k in hits:
            if s not in seen:
                seen.add(s)
                out.append((s, k))
        return out
    # 回退: 全量扫描 (旧索引无 lookup 字段)
    target = alarm.upper().replace("_", "")
    hits = []
    for key, sops in index["alarms"].items():
        if key.upper().replace("_", "") == target:
            hits += [(s, key) for s in sops]
    if hits:
        return hits
    for part in [p for p in alarm.split("/") if p]:
        t = part.upper().replace("_", "")
        for key, sops in index["alarms"].items():
            if key.upper().replace("_", "") == t:
                hits += [(s, key) for s in sops]
    seen, out = set(), []
    for s, k in hits:
        if s not in seen:
            seen.add(s)
            out.append((s, k))
    return out


# ---------- 叙述式跨SOP引用 → sop 选项合成 (L1 路由化 2026-08-30) ----------
# 动作文本里「按 X 处理 / 参见 [[X]] / 转 X SOP / 处理对端 X 告警」型引用此前仅是
# 文字, 向导不可达 (OTN 走查 L1 族 28 条: FERF/FLAT_EXC/DEV_TEMP_HIGH/SM_BDI 行4/
# AU_AIS 伴生 7 告警等)。引擎级合成: 候选码解析到实库 SOP (非自身) 才生成选项,
# 解析不到不编造; 显式「→ 转入 [[X]]」分支 (既有路由) 优先, 合成仅补缺。
_XREF_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])([A-Z][A-Z0-9_]{2,24})(?![A-Za-z0-9_])")
_XREF_WIKI_RE = re.compile(r"\[\[([^\]]+)\]\]")
# 信号语境: 码所在分句须有处理/参照类语汇 (纯列举/伴随说明不路由);
# 「是否有/是否上报 X 告警」是「查到即按其处理」的意图句, 单独成句也计 (AU_AIS_TUX 4-B 型)。
# 不收「独立流程」——「X 暂无独立流程页」是页面可用性括注, SOP 存在仍应路由 (L1 本意)
_XREF_SIGNAL_RE = re.compile(
    r"参照|参见|参考|按照|处理|排查|排除|消除|清除|转入|SOP|流程图|流程页"
    r"|是否有|是否上报|是否存在|是否出现")
# 否定语境: 码前紧邻否定词不路由 (「无 X 上报」「不存在 X」)
_XREF_NEG_RE = re.compile(r"(?:无|不存在|未上报|未出现|未检测到)$")
_XREF_STOP = {"SOP"}  # 裸 token 噪声 (SOP-XXX 拆词), 永非告警码


def _xref_codes(text):
    """动作文本 → 候选告警码: wiki 链接优先 (SOP- 链接抽码段, [[NOTE|显示]] 两段
    都试), 裸码次之 (wiki 段去除后扫描, 反正去重)。"""
    codes = []

    def _add(c):
        if c and c not in codes:
            codes.append(c)

    for m in _XREF_WIKI_RE.finditer(text or ""):
        for part in m.group(1).split("|"):
            part = part.strip()
            if part.startswith("SOP-"):
                mm = re.match(r"SOP-([A-Za-z0-9_]+?)-", part)
                if mm:
                    _add(mm.group(1))
            elif _XREF_TOKEN_RE.fullmatch(part):
                _add(part)
    for m in _XREF_TOKEN_RE.finditer(_XREF_WIKI_RE.sub(" ", text or "")):
        if m.group(1) not in _XREF_STOP:
            _add(m.group(1))
    return codes


def step_options(st, nxt=None):
    """步骤 → 选项列表 [{label, kind, target, cond}]。纯函数, CLI 与 API 共用。
    kind: term(终态)/goto(路由)/sop(跨SOP)/action(动作回检)/next(顺序)。
    nxt: 顺序下一步骤 id (诊断步「消失」兜底出口用, 无则不加)。"""
    opts = []
    for b in st["branches"]:
        if b.get("yn"):
            continue  # 观察提示, 不占选项
        if b.get("to") and set(b["to"]) & TERMINALS:
            for t in b["to"]:
                if t not in ("NEXT",):
                    opts.append({"label": f"{b['if']} → {TERMINAL_NAMES.get(t, t)}",
                                 "kind": "term", "target": t, "cond": b["if"]})
        elif b.get("to"):
            # 多目标 = 顺序链 (原文「先 4-B-1 → 回检 → 仍存在 → 4-C」), 合并为单选项
            first, rest = b["to"][0], b["to"][1:]
            # 2026-08-21: 选项只承载答案(条件), 去向由引擎按 target 自动路由 —— 不暴露内部步骤号
            # (链式「然后 → 步骤X」同样剥离, chain 字段仍由引擎在子流程走完后续走)
            o = {"label": b["if"], "kind": "goto", "target": first, "cond": b["if"]}
            if rest:
                o["chain"] = rest  # 链尾由引擎在子流程走完后续走
            opts.append(o)
        elif b.get("to_sop"):
            # 多目标 = 同一跨SOP引用去重后逐个展开 (不同目标才是不同选项)
            seen_t = []
            for s in b["to_sop"]:
                if s not in seen_t:
                    seen_t.append(s)
            for s in seen_t:
                opts.append({"label": f"{b['if']} → 转入 {s}",
                             "kind": "sop", "target": s, "cond": b["if"]})
        elif b.get("action"):
            # 2026-08-21: 动作已展示在步骤「操作内容」, 选项只留答案(条件); 条件为空时兜底用动作
            o = {"label": b["if"] or b["action"],
                 "kind": "action", "target": None, "cond": b["if"]}
            if b.get("fallback"):
                o["fallback"] = b["fallback"]   # 回检「否」的去向 (原文指定, 如 4-D 换盘后→第7节)
            if b.get("action"):
                o["action"] = b["action"]       # 回检 ask 提示用 (动作可能不在步骤操作内容, 而在分支)
            opts.append(o)
    if not opts:
        if st.get("escalate"):
            opts.append({"label": "联系烽火通信售后维护工程师",
                         "kind": "term", "target": "END_ESCALATE", "cond": "仍存在"})
        else:
            opts.append({"label": "完成，继续下一步",
                         "kind": "next", "target": None, "cond": "完成，继续下一步"})
    if opts and not st.get("escalate"):
        if _has_diag_clear_branch(st):
            pass  # 已有消除/消失侧去向, 不再追加自动出口
        elif _is_diag_step(st):
            # 环回/自环诊断步但无消除侧分支: 补「消失→继续」兜底出口
            # (原文该步两向都继续定位/处置, 不该结束, 也不该只有负向出口)
            if nxt and nxt != st.get("id"):
                opts.append({"label": "告警消失（环回定位信息，按原文继续）",
                             "kind": "goto", "target": nxt, "cond": "消失"})
        else:
            # 诊断型步骤不再追加语义矛盾的「告警已消除→结束处理」(2026-08-16 复审回归修复)
            opts.append({"label": "告警已消除 → 结束处理",
                         "kind": "term", "target": "END_OK", "cond": "消除"})
    return opts


def _is_diag_step(st):
    """环回/自环动作本身即诊断手段 (判定轴未必是告警消除, 如「对端光口是否出现本告警」),
    该类步骤「消除/消失」不应直接结束处理。"""
    txt = (st.get("title") or "") + " " + " ".join(str(a) for a in (st.get("actions") or []))
    return bool(re.search(r"环回|自环", txt))


def _has_diag_clear_branch(st):
    """存在「条件落在消除/消失侧」的分支 (含 action 型) → 该步已有消除去向,
    抑制自动「告警已消除→结束处理」, 防与诊断/处置分支语义冲突或重复出口。
    「未消除→下一步」类负向分支不算消除侧。"""
    for b in st["branches"]:
        if b.get("yn"):
            continue
        ifs = (b.get("if") or "").strip()
        if not re.search(r"消除|消失", ifs):
            continue
        if ifs.startswith("未") or ifs.startswith("不"):
            continue
        return True
    return False


def _action_ask(raw):
    """动作回检问句 (点明动作主句): 步骤级与子流程行级共用。
    清洗: 去【位置】标记与场景括注 (完整动作仍在选项标签里), 截到动作主句,
    避免在括注内部断句出现半边括号 (如「处理光缆故障（定位断点/损耗点」)。
    箭头头段剥离 (条件→动作 型) 仅在头段**不含操作动词**时执行 —— 头段含操作动词
    说明是「动作→等待/回检」形态 (如「修改配置使两端一致（…）→ 等待告警刷新」),
    剥头会把写动作主句整段吃掉 (2026-09-14 检查点②暴露, 执行器误判 L1)。"""
    act = re.sub(r"【[^】]*】", "", raw or "").strip()
    act = re.sub(r"[*`]", "", act)
    if _ACT_VERB_HEAD_RE.search(act.split("→", 1)[0].split("➔", 1)[0]):
        act = re.split(r"[→➔]", act, 1)[0].strip()      # 动作在前: 截到动作主句
    else:
        act = re.sub(r"^[^→➔]*[→➔]\s*", "", act)       # 条件在前: 剥条件头 (原行为)
    act = re.sub(r"（[^）]*）", "", act)
    act = re.sub(r"^(?:否则|则|那么|如[^，。；]{0,8}则)", "", act).strip()
    act = re.split(r"[；,，：:]", act)[0].strip()
    return (f"执行动作【{act[:40]}】后回检：告警是否消除？(y/n)"
            if act else "执行上述动作后回检：告警是否消除？(y/n)")


# 箭头头段操作动词 (动作在前形态判据; 展示层专用, 与分类器词表独立)
_ACT_VERB_HEAD_RE = re.compile(
    r"修改|更换|调整|设置|清洁|复位|倒换|环回|重启|插拔|紧固|熔接|恢复|启用|禁用|"
    r"清洗|校准|升级|下电|加电|切换|对齐|更换|关闭|打开")


def _act_core(raw):
    """动作短语 → 选项标签用主句 (与 _action_ask 同清洗)。"""
    act = re.sub(r"【[^】]*】", "", raw or "").strip()
    act = re.sub(r"[*`]", "", act)
    act = re.sub(r"^[^→➔]*[→➔]\s*", "", act)
    act = re.split(r"（如[^）]*）", act)[0].strip()
    return act[:36]


# 行级处置分支识别 (2026-08-27): 子流程表格行的「条件 → 处置动作(+回检说明)」交互化。
# 此前这类条款在 _sub_view 里被静默丢弃 —— 操作内容只剩问句、处理动作全程不可见
# (OTU_LOF 4-E-1 用户实测暴露; 全库 14 文件 53 行同型)。
ROW_ACT_VERB_RE = re.compile(
    r"清洁|更换|抢修|插拔|重装|重新安装|复位|紧固|熔接|重复|尝试|找故障点|测量")
_ROW_ADV_ONLY_RE = re.compile(r"^(?:下一步判断|进入下一步|下一步)$")
_ROW_TAIL_NOISE_RE = re.compile(   # 尾段里的纯条件/回检说明词, 不是处置对象
    r"^(?:仍|若|如|否则|无效|依旧|还是|回检).{0,6}$")


def parse_row_branch(sid, rows, rowi, targets):
    """子流程行「判断 / 分支」列 → 结构化交互规格。引擎渲染与不变量门禁共用。

    只认「条件 → …」且条款内无可路由 id 引用的行级分支 —— 有引用的条款
    由 _sub_view 既有显式跳转解析承接。返回 list[dict] (保持原文条款顺序):
      {"t": "act", "cond","act","fb_no"(None=回本行),"risk"}  处置动作+回检说明
      {"t": "adv", "cond"}                                    显式对向 (满足→下一步)
      {"t": "row", "cond","no"}                               行内数字去向 (X → 第N项/N)
    叙述/观察类条款不出条目。"""

    def row_no_of(k):
        return str(rows[k].get("no") or k + 1)

    rb = str(rows[rowi].get("branch", "") or "")
    out = []
    for raw_c in re.split(r"[；;]", rb):
        c = raw_c.strip().rstrip("。")
        if ARROW not in c:
            continue
        if any(t in targets for t in find_refs(c)):
            continue                     # 引用型去向: 既有 goto 解析已承接
        parts = [p.strip().strip("*`").strip() for p in c.split(ARROW)]
        cond = parts[0].strip(" *`").strip()
        tail = [p for p in parts[1:] if p]
        if not cond or not tail:
            continue
        if len(tail) == 1 and _ROW_ADV_ONLY_RE.match(tail[-1]):
            out.append({"t": "adv", "cond": cond})
            continue
        m = re.fullmatch(r"(?:第\s*)?(\d+)\s*项?", tail[-1]) if len(tail) == 1 else None
        if m:
            out.append({"t": "row", "cond": cond, "no": m.group(1)})
            continue
        # P3 (2026-09-03 走查 J2): 「条件 → 结论段 → 第N项」多段型 —— 末段是行号去向
        # 且中间段无处置动词时产出 row 型选项 (label 只含 条件+第N项, 中间结论按
        # 规则 10-5 不预览)。此前整条款被动词过滤丢弃, 观察行双向分支只剩通用出口
        # (MS_RDI 4-A-1#3「消失→第4项/未消失→第5项」曾折成 仍存在→下一行 方向颠倒)。
        m2 = re.fullmatch(r"(?:第\s*)?(\d+)\s*项?", tail[-1].strip()) if len(tail) >= 2 else None
        if m2 and not ROW_ACT_VERB_RE.search("，".join(tail[:-1])):
            out.append({"t": "row", "cond": cond, "no": m2.group(1)})
            continue
        fbm = re.search(r"回检\s*(?:步骤|第)?\s*(\d+)", c)
        fb_no = None
        if fbm:
            no = fbm.group(1)
            hits = [row_no_of(k) for k in range(len(rows)) if row_no_of(k) == no]
            # 认不出/即本行 → 回本行复查 (「回检步骤N」多为自查闭环语义)
            if hits and hits[0] != row_no_of(rowi):
                fb_no = hits[0]
        act = "，".join(p for p in tail if not _ROW_TAIL_NOISE_RE.match(p)).strip()
        if not ROW_ACT_VERB_RE.search(act):
            continue                     # 非处置类条款 (叙述/观察), 保持现状
        act = re.sub(r"，?\s*回检[^，；]*$", "", act).strip().rstrip("，,")
        out.append({"t": "act", "cond": cond, "act": act,
                    "fb_no": fb_no, "risk": "高危" in c})
    return out


def finish_data(g, term, trace):
    """终态 → 结构化 dict (CLI finish 与 API 共用)。"""
    out = {"term": term, "term_name": TERMINAL_NAMES.get(term, term),
           "alarms": g["meta"]["alarms"], "title": g["meta"]["title"],
           "trace": [{"step": s, "cond": c, "to": t} for s, c, t in trace]}
    if term in ("END_OK", "VERIFY"):
        out["verification"] = g.get("verification", [])
        # 2026-09-03 P4: VERIFY (持续观察验证) 与 END_OK 区分, 不套「处理完成」
        out["result"] = "处置已执行，告警消除，进入观察验证" if term == "VERIFY" else "处理完成，告警消除"
    elif term == "END_ESCALATE":
        out["escalate"] = g.get("escalate", {"condition": "", "handoff": []})
        out["result"] = "升级售后（附交付清单）"
    elif term == "SECTION5":
        out["side_paths"] = g.get("side_paths") or "（见 SOP 文档第 5 节）"
        out["result"] = "进入第 5 节旁路排查"
    elif term == "END_NOP":
        out["result"] = "该告警为正常提示，无需处理"
    elif term == "ABORTED":
        out["result"] = "会话中止"
    return out


ROUTING_ID = "3.2"
ROUTING_TITLE = "第一分叉判断"


class WizardEngine:
    """纯路由状态机 (无 print/input)。peek() 返回当前步骤+选项; answer(choice) 推进。
    choice: 1..N 选项编号 / "b" 返回 / "q" 中止 / {"action_clear": bool} 动作回检结果。
    3.2 第一分叉可路由时 (entry.routing_opts 非空) 先渲染虚拟首问, 选中后跳目标步骤。
    跨 SOP 跳转时嵌套子 Engine, term 冒泡; trace 跨层共享。"""

    def __init__(self, sop, trace, index, depth=0):
        self.g = sop
        self.trace = trace
        self.index = index
        self.depth = depth
        self.steps = {s["id"]: s for s in sop["steps"]}
        self.order = [s["id"] for s in sop["steps"]]
        self.subflows = sop.get("subflows") or {}
        self.sub = None      # 活动子流程 {"id","row","after","parent"}
        self._sub_ctx = {}   # sid → {"after","parent"} 入口上下文 (b 回退还原用)
        self.history = []      # [(step_id, cond)] 返回栈
        self._group = None     # 直通的组标题节点 id (作为下一步骤的 group 上下文)
        self.cur = next((s["id"] for s in sop["steps"] if s["id"].startswith("4")), None)
        self.done = self.cur is None  # 无步骤 4 序列
        if self.done and depth == 0:
            # 子引擎无步骤时不再占独立 trace 行 —— 前端第二章按行号与服务端对齐,
            # 无应答对应的行会把后续判词整体错位 (2026-08-29 浏览器全路径走查修复 M1)
            self.trace.append(("-", "无步骤 4 序列", "END_OK"))
        self.child = None      # 跨 SOP 嵌套引擎
        # 2026-08-28 UX 三点: ①行内动作重复执行计数 (回检仍存在后同选项带推进提示)
        # ②已排查未消除的子流程集合 (回分流卡时选项防呆标注)
        self._row_act_count = {}     # (sub_id, rowi, action_text) -> 已执行次数
        self._sub_unresolved = set() # 行分支负向出口离开过的子流程 id
        self.finished_term = "END_OK" if self.done else None
        self._ropts = (sop.get("entry") or {}).get("routing_opts") or []
        self._routing = bool(self._ropts) and not self.done
        self._entry_cur = self.cur

    # ---------- 3.2 第一分叉 (虚拟首问) ----------
    def _merge_bubble(self, term):
        """跨SOP子向导终态回泡: 不追加独立 trace 行, 改把回泡语义合并进末行去向。

        前端报告第二章用「本次应答推一行」的前端轨迹与服务端 trace 按行号对齐,
        回泡无用户应答、原先的独立行会让后续所有行的判断/去向整体错位一格,
        真实终判被引擎内部术语顶掉 (2026-08-29 浏览器全路径走查 59 告警实锤, M1)。"""
        if self.trace:
            s, c, t = self.trace[-1]
            tag = f"子SOP终态:{term}·回检主告警"
            self.trace[-1] = (s, c, f"{t}（{tag}）" if t else tag)

    def _routing_view(self):
        st = {"id": ROUTING_ID, "title": ROUTING_TITLE, "position": ["网管"],
              "risk": False, "source": "", "escalate": False,
              "actions": ["按告警现象/上报位置选择对应的分支入口（SOP 3.2 第一分叉判断）"],
              "criteria": ["对照告警实际上报位置与现象选择入口"]}
        opts = []
        for o in self._ropts:
            t = o["to"]
            # 2026-08-21: 选项只承载答案(条件), 去向由引擎路由 —— 不暴露步骤号/终态名
            opts.append({"label": o["cond"], "kind": "routing", "target": t, "cond": o["cond"]})
        return {"step": st, "options": opts}

    def _answer_routing(self, choice):
        pk = self._routing_view()
        opts = pk["options"]
        if choice == "q":
            self.finished_term = "ABORTED"
            return {"step": None, "options": []}, "ABORTED"
        if choice == "b":
            return pk, None  # 已在起点
        if not (isinstance(choice, str) and choice.isdigit() and 1 <= int(choice) <= len(opts)):
            return pk, None
        o = opts[int(choice) - 1]
        self.history.append((ROUTING_ID, o["cond"]))
        self._routing = False
        t = o["target"]
        self.trace.append((ROUTING_ID, o["cond"], t))
        if t in TERMINALS:
            self.finished_term = t
            return {"step": None, "options": []}, t
        if t != self.cur:
            self._goto(t, [])
        return self.peek(), None

    # ---------- 视图 ----------
    def _is_group(self, sid):
        """组标题直通节点: 无分支/动作/观察, 仅起分组作用 (如「4-A 端口配置一致性检查」)。
        2026-08-27: 放开 risk 限制 —— 「4-A 本端排查【下站·高危】」类容器步标题带高危
        (高危语义由子步各自承载), 此前被 risk 挡住直通, 渲染成零上下文空卡。"""
        st = self.steps.get(sid)
        return (bool(st) and not st.get("branches") and not st.get("actions")
                and not st.get("criteria")
                and not st.get("escalate"))

    def active(self):
        """当前活动引擎 (跨 SOP 跳转时为最内层子引擎) —— 视图与 SOP 元数据归属依据。"""
        e = self
        while e.child is not None:
            e = e.child
        return e

    # ---------- 叙述式跨SOP引用路由 (L1, 2026-08-30) ----------
    def _xref_own(self):
        """自身告警码集合 (meta.alarms + sop_id 抽码): 自我引用不合成选项 (10.6b 自我转入不路由)。"""
        own = set((self.g.get("meta") or {}).get("alarms") or [])
        m = re.match(r"SOP-([A-Za-z0-9_]+?)-", (self.g.get("meta") or {}).get("sop_id") or "")
        if m:
            own.add(m.group(1))
        return own

    def _xref_resolve(self, code, own):
        """候选码 → 可路由告警码。lookup 自带 notes 归一 (OTN_LOF_OTU_LOF→OTU_LOF),
        取首个非自身 SOP 且非自身告警的命中键; 多库同码由 _make_child 同库优先。"""
        own_id = (self.g.get("meta") or {}).get("sop_id")
        for s, k in lookup(self.index, code):
            if s != own_id and k not in own:
                return k
        return None

    def _xref_opts(self, text, opts):
        """动作文本叙述式引用 → 追加 sop 选项 (显式 to_sop/转入分支已路由的不重复)。
        候选码须落在处理/参照语汇的分句里且前方无否定词; depth>2 封顶 ——
        合成选项开启的子向导内不再级联合成, 防跨引用链失控。"""
        if not text or self.depth > 2:
            return []
        own = self._xref_own()
        have = {o.get("target") for o in opts if o.get("kind") == "sop"}
        sents = re.split(r"[。；\n]", text)
        out = []
        for code in _xref_codes(text):
            tgt = self._xref_resolve(code, own)
            if not tgt or tgt in own or tgt in have:
                continue
            ok = False
            for s in sents:
                # 词边界定位 (find 子串会把 ODU_AIS 里的 "AIS" 误放行)
                m = re.search(r"(?<![A-Za-z0-9_])" + re.escape(code) + r"(?![A-Za-z0-9_])", s)
                if not m or not _XREF_SIGNAL_RE.search(s):
                    continue
                if not _XREF_NEG_RE.search(s[max(0, m.start() - 5):m.start()]):
                    ok = True
                    break
            if not ok:
                continue
            have.add(tgt)
            out.append({"label": f"上报 {tgt} 告警 → 转入 {tgt} 处理（跨SOP）",
                        "kind": "sop", "target": tgt, "cond": f"上报 {tgt} 告警"})
        return out

    def peek(self):
        """当前节点渲染数据: {step, options}。终态/无步骤时 step=None。
        3.2 分叉可路由时先出虚拟首问; 组标题直通节点不占一步: 自动顺延并携带 group 上下文。
        跨 SOP 子引擎活动时委托子引擎 —— 外层 peek 必须如实反映当前视图 (否则
        会话中途取 peek 会拿到外层旧步骤, 走查器/Web 恢复场景均错位)。"""
        if self.child is not None:
            return self.child.peek()
        # 挂起的动作回检 (2026-09-14): 会话处于「已选动作选项, 等回检应答」态时, peek 必须
        # 如实返回当时的 ask 问卡 —— 此前 ask 只由 answer() 返回值携带, 挂起/恢复会话
        # (Web 接管、跨进程重放、执行器 suspend 后再取视图) 调 peek 拿到的是陈旧步骤卡,
        # 客户端无从得知该答回检 (演示实测暴露; 行级 _pending_row_act 走 _sub_view 原路径)
        if getattr(self, "_pending_action", None) is not None:
            return {"step": None, "options": [],
                    "ask": _action_ask(self._pending_action.get("ask"))}
        if self.finished_term or self.done:
            return {"step": None, "options": []}
        if self._routing:
            return self._routing_view()
        if self.sub is not None:
            return self._sub_view()
        while self.cur not in self.steps:  # 数据缺口: 顺延到下一已定义步骤
            nxt = self.next_of(self.cur)
            if nxt == self.cur:
                self.done = True
                self.finished_term = "END_ESCALATE"
                return {"step": None, "options": []}
            self.cur = nxt
        while self._is_group(self.cur):    # 组标题: 顺延, 记为分组上下文
            nxt = self.next_of(self.cur)
            if nxt == self.cur:
                break
            self._group = self.cur
            self.cur = nxt
        st = self.steps[self.cur]
        view = {k: st[k] for k in ("id", "title", "position", "risk", "source",
                                   "escalate", "actions", "criteria")}
        if st.get("tables"):
            # 2026-08-27: 步骤级表格 (告警→操作映射等) 一并下发, 否则操作全在表里的
            # 步骤 (如 LOOP 族 4-2 复位/更换机盘) 向导卡零操作
            view["tables"] = st["tables"]
        if self._group and self._group in self.steps and self.cur.startswith(self._group + "-"):
            view["group"] = {"id": self._group, "title": self.steps[self._group]["title"]}
        opts = step_options(st, self.next_of(self.cur))
        # 叙述式跨SOP引用合成 (L1): 操作内容里「按 [[X]] 处理/转 X SOP」型文字引用
        # → sop 选项 (解析到实库才生成; FERF 4-B/DEV_TEMP_HIGH 4-A/AU_AIS 4-B 族)
        opts += self._xref_opts("\n".join(st.get("actions") or []), opts)
        # 2026-08-28 UX: 已排查未消除的子流程入口 (如多波分流卡的「现象1」) 带防呆标注,
        # 引导改选其他现象而非重复进入
        if self._sub_unresolved:
            opts = [dict(o, label=o["label"] + "（已排查·未消除）")
                    if o.get("kind") == "goto" and o.get("target") in self._sub_unresolved
                    else o for o in opts]
        return {"step": view, "options": opts}

    # ---------- 路由 ----------
    def answer(self, choice):
        """推进一步。返回 (peek, terminal|None); terminal 时会话结束。
        嵌套子引擎存在时转发给子引擎 (term 冒泡后回到本层)。"""
        if self._routing and self.child is None:
            return self._answer_routing(choice)
        if self.child is not None:
            # 子向导起点回退 (2026-08-29 SSM_SD→LINK_LOS 用户反馈): 子引擎尚无已答
            # 历史时 "b" 上浮为退出子流程, 回退父层转入选择 —— 此前 "b" 无条件转发给
            # 子引擎, 子引擎在起点把 "b" 当「已在起点」吞掉, 永远回不到父流程
            if choice == "b" and not self.child.history:
                self.child = None
                return self._back(), None
            pk, term = self.child.answer(choice)
            if term:
                self.child = None
                if term in ("ABORTED",):
                    return self.peek(), term
                if self.sub is not None:
                    # 子流程行内 to_sop (如 SM_BDI 逐项消除根因告警): 目标 SOP 处理到终态后
                    # 回父行回检主告警, 不闭合会话 —— 主告警是否消除仍由本行选项判定
                    self._merge_bubble(term)
                    return self.peek(), None
                # 步骤级 to_sop 同语义 (2026-08-28 SSM_SD 用户反馈): 子引擎终态回本步骤
                # 回检主告警, 不再以子终态闭合会话 —— 原文「参照X处理告警。操作后若
                # 仍存在➔步骤N」的回检续走由本步选项承载 (RS_LOF/RS_OOF 4-E-B
                # 「返回本步骤重新排查」/ SHUT_DOWN_48V「处理后回检本告警」的既有
                # 分支承诺一并兑现)
                self._merge_bubble(term)
                return self.peek(), None
            return pk, None
        if self.finished_term or self.done:
            return self.peek(), self.finished_term
        if choice == "q":
            self.finished_term = "ABORTED"
            return self.peek(), "ABORTED"
        if choice == "b":
            return self._back(), None
        if self.sub is not None:
            return self._answer_sub(choice)
        # 等回检态: 非回检应答 (再点步骤选项等) 不推进, 重申同一张 ask 问卡
        if getattr(self, "_pending_action", None) is not None and not (
                isinstance(choice, dict) and "action_clear" in choice):
            return self.peek(), None
        opts = self.peek()["options"]
        if isinstance(choice, dict) and "action_clear" in choice:
            # 动作分支回检: True=消除 → 结束; False=仍存在 → 原文指定去向(优先)或下一节点
            pend = getattr(self, "_pending_action", None)
            if pend is None:
                return self.peek(), None
            cur, cond = pend.get("cur"), pend.get("cond")
            # 回检应答行判词带回应答词 (2026-08-29 走查修复): 此前复用动作选项标签,
            # 用户答「仍存在」报告却显示「环回后告警消失→END_OK」字面自相矛盾
            cond = f"{cond}·回检{'已消除' if choice['action_clear'] else '仍存在'}"
            fb = pend.get("fallback")
            self._pending_action = None
            if choice["action_clear"]:
                self.trace.append((cur, cond, "END_OK"))
                self.finished_term = "END_OK"
                return {"step": None, "options": []}, "END_OK"
            if fb:
                # 2026-08-21: 回检「否」优先走原文指定去向 (如 OTU_LOF 4-D 换盘后→第7节升级),
                # 不再盲目 next_of 顺序推进 (曾把单波链误路由进多波 4-E)
                t = fb[0]
                self.trace.append((cur, cond, t))
                if t in TERMINALS:
                    self.finished_term = t
                    return {"step": None, "options": []}, t
                self._goto(t)
                return self.peek(), None
            nxt = self.next_of(cur)
            self.trace.append((cur, cond, nxt))
            if nxt == cur:
                self.finished_term = "END_ESCALATE"
                return {"step": None, "options": []}, "END_ESCALATE"
            self.cur = nxt
            return self.peek(), None
        if not (isinstance(choice, str) and choice.isdigit() and 1 <= int(choice) <= len(opts)):
            return self.peek(), None  # 无效选择 (调用方按需提示)
        o = opts[int(choice) - 1]
        cur = self.cur
        self.history.append((cur, o["cond"]))
        kind, target, cond = o["kind"], o["target"], o["cond"]
        # action 选项无 target: 去向点名动作本体 (此前裸显内部 kind 词「action」,
        # 后改泛化「执行动作后回检」仍不指名动作 —— TU_LOM「解除环回」等处置在
        # 报告第二章不可见, 2026-08-29 走查)
        if kind == "action":
            # 2026-08-29 FW/CT 走查 M3: 24 字硬截把「…完成后回检」切成「完成后回」半句
            # 突断/半边括号 (34 处)。改句读感知: 取首子句 (。，；为界, 不用顿号防
            # 括号内枚举被切), 超长再截并保持括号配平。
            # 2026-09-03 P1 (走查簇2 M3): 判词层 cap 放宽 28→56 —— 判定句+处置动词
            # (含高危换盘词元) 整段可见, 高危动词整段丢失曾致报告全文不可见 (HIGH 71);
            # UI 选项 label 短版不受影响 (见 _sub_view/_act_core)。
            # 2026-09-03 W2 (MED 131 主体): 报告 trace 的 to 改存完整动作全文 ——
            # 非高危尾缀 (如「，升级后回检（第 6 节）」) 此前仍被 56 字截成「…】后回检」;
            # 预览截断仅用于 UI, 报告全文须完整 (重放实测 124 路径含截断尾)
            _raw = re.sub(r"\s+", "", str(o.get("action") or ""))
            _to = f"执行动作【{_raw}】后回检" if _raw else "执行动作后回检"
        else:
            # next 裸词不进报告 (OTN 走查 J3: GFP_RDI「已执行 → next」); VERIFY 等
            # 终态词经 _TERM_TO 文案映射
            _to = (TERMINAL_NAMES.get(kind) or
                   ("进入下一步" if kind == "next" else target or kind))
        self.trace.append((cur, cond, _to))
        if kind == "goto":
            self._goto(target, o.get("chain") or [])
            return self.peek(), None
        if kind == "next":
            nxt = self.next_of(cur)
            if nxt == cur:
                self.finished_term = "END_ESCALATE"
                return {"step": None, "options": []}, "END_ESCALATE"
            self.cur = nxt
            return self.peek(), None
        if kind == "sop":
            child = self._make_child(target)
            if child is None:  # 目标缺失: 顺延
                nxt = self.next_of(cur)
                if nxt == cur:
                    self.finished_term = "END_ESCALATE"
                    return {"step": None, "options": []}, "END_ESCALATE"
                self.cur = nxt
                return self.peek(), None
            self.child = child
            return child.peek(), None
        if kind == "action":
            self._pending_action = {"cond": cond, "cur": cur, "fallback": o.get("fallback"),
                                    "ask": o.get("action")}
            # 2026-08-21: 回检 ask 必须点明动作 (分支动作可能不在步骤操作内容, 如 4-C「更换对端盘」)
            return {"step": None, "options": [],
                    "ask": _action_ask(o.get("action"))}, None
        if kind == "term":
            self.finished_term = target
            return {"step": None, "options": []}, target
        return self.peek(), None

    def _back(self):
        """回退一步: 弹出最近已答选择, 恢复该步骤/子流程行并回滚 trace。

        2026-08-29 从 answer 内联体提取为方法: 子向导起点回退 (child.history 空)
        时 "b" 需上浮退出子流程并回退父层转入选择, 与本层回退共用此逻辑
        (SSM_SD 4-C 转入 LINK_LOS 后返回上一步应回 SSM_SD 4-C, 用户反馈)。"""
        if not self.history:
            return self.peek()  # 已在起点 (调用方按需提示)
        prev = self.history.pop()
        if prev[0] == ROUTING_ID:
            # 回退到 3.2 首问
            if self.trace and self.trace[-1][0] == ROUTING_ID:
                self.trace.pop()
            self._routing = True
            self.cur, self.sub, self._group = self._entry_cur, None, None
            return self.peek()
        self.cur, self.sub = self._restore(prev[0])
        # 回退 trace 中该步记录
        if self.trace and self.trace[-1][0] == prev[0]:
            self.trace.pop()
        return self.peek()

    def next_of(self, cur):
        if cur in self.order:
            i = self.order.index(cur)
            if i + 1 < len(self.order):
                return self.order[i + 1]
        return cur  # 末尾: 停留(由用户选择结束/升级)

    # ---------- 子流程 (#### 子流程 4-X-N 表格) ----------
    # 目标 id 同时存在于 steps 与 subflows 时步骤优先 (保持既有行为)。
    def _goto(self, target, chain=()):
        if target in self.steps and target in self.subflows:
            # 步骤与子流程同名: 引擎优先步骤会遮蔽子流程(历史缺陷, 曾 5 轮 17+ 个案改名)。
            # 构建期已把同名冲突纳入硬性失败门禁; 此处防御: 优先进子流程(行推进更具体)
            # 并留痕, 避免存量 SOP 在门禁修复前被静默错路由。
            print(f"[wizard] 同名冲突 {target}: 步骤/子流程同名, 按子流程处理", file=sys.stderr)
        if target in self.subflows:
            parent = self.sub["parent"] if self.sub else self.cur
            self.sub = {"id": target, "row": 0, "after": list(chain), "parent": parent}
            self._sub_ctx[target] = {"after": list(chain), "parent": parent}
        elif target in self.steps:
            self.cur = target
        else:
            self.cur = target  # 未知 id: 维持原「数据缺口顺延」行为

    def _row_id(self, sid, rowi):
        no = self.subflows[sid]["rows"][rowi].get("no") or rowi + 1
        return f"{sid}#{no}"

    def _restore(self, pid):
        """b 回退: 行伪 id (sid#no) → 还原子流程行; 否则回步骤并退出子流程。"""
        sid, _, no = pid.rpartition("#")
        if sid in self.subflows:
            rows = self.subflows[sid]["rows"]
            rowi = next((i for i in range(len(rows)) if self._row_id(sid, i) == pid), 0)
            ctx = self._sub_ctx.get(sid, {})
            return (self.cur,
                    {"id": sid, "row": rowi,
                     "after": ctx.get("after", []), "parent": ctx.get("parent", self.cur)})
        return pid, None

    def _sub_alarm(self, sid):
        """子流程 source 的 [[笔记]] → 异名目标告警 (与主告警同名/不可解析 → None)。"""
        m = re.search(r"\[\[([^\]]+)\]\]", self.subflows[sid].get("source") or "")
        if not m:
            return None
        alarm = self.index.get("notes", {}).get(m.group(1))
        return alarm if alarm and alarm not in self.g["meta"]["alarms"] else None

    def _route_targets(self):
        """全库可路由 id 集 (步骤 ∪ 子流程 ∪ 行伪 id): 行分支引用型条款判定用。"""
        valid_rows = set()
        for s0, sf0 in self.subflows.items():
            for k0 in range(len(sf0.get("rows") or [])):
                valid_rows.add(self._row_id(s0, k0))
        return valid_rows | set(self.steps) | set(self.subflows)

    def _sub_view(self):
        st = self.sub
        sid, rowi = st["id"], st["row"]
        sub = self.subflows[sid]
        rows = sub["rows"]
        if not rows:  # 引用型子流程 (未展开为行, 如复用 pub_* 公共流程)
            view = {"id": sid, "title": sub["title"], "position": sub.get("position") or [],
                    "risk": bool(sub.get("risk")), "source": sub.get("source") or "",
                    "escalate": False,
                    "actions": ["（该子流程在 SOP 中未展开为行步骤，请按标题与溯源查阅 SOP 原文执行）"],
                    "criteria": ["该子流程执行后回检：告警是否消除"]}
        else:
            r = rows[rowi]
            rid = self._row_id(sid, rowi)
            view = {"id": rid,
                    "title": f"{sub['title']}（第 {r.get('no') or rowi + 1}/{len(rows)} 项）",
                    "position": r.get("position") or sub.get("position") or [],
                    # risk 三通道归一 (2026-08-22 S2): 子流程级 risk / 行 action 高危 / 行 position「下站·高危」
                    # (15 行高危曾只标在 position, 引擎不渲染 → Web risk=false, 如 MS_RDI 换告警机盘行)
                    "risk": bool(sub.get("risk")) or "高危" in str(r.get("action", ""))                         or "高危" in str(r.get("position", "")),
                    "source": sub.get("source") or "", "escalate": False,
                    "actions": [r.get("action", "")],
                    "criteria": ["该步执行后回检：告警是否消除"]}
        nxt_label, nxt_kind, nxt_target = self._sub_next()
        # 末行行分支显式引用 (如「仍存在 → 进入步骤 4-E（继续下一现象分流）」):
        # 把「仍存在」默认出口指向该引用, 否则末行兜底成升级, 续查链断裂 (2026-08-17 OTU_LOF 修复)
        # P3 (2026-09-03 J2 型3): 负向条件词扩全 (否/未消除/未消失) —— LOC 4-B-L#6
        # 「否→返回主流程（→步骤 4-C）」曾不接管默认出口, 默认仍按父步顺序推进 4-B-1
        # 误入光功率链, 4-C 查光纤错连整步不可达 (走查 HIGH ×2)
        if rows and rowi + 1 >= len(rows):
            rb = str(rows[rowi].get("branch", "") or "")
            for clause in re.split(r"[；;。]", rb):
                _neg_head = re.match(r"^\s*\*{0,2}(?:否|仍存在|告警仍存在|未消除|未消失)", clause)
                if not _neg_head and "是" != clause.strip():
                    continue
                refs = [r for r in find_refs(clause) if r in self.steps or r in self.subflows]
                if refs:
                    lab = clause.split(ARROW)[0].strip(" *")[:22]
                    # 接管条件与默认出口同为「仍存在」时不重复带前缀,
                    # 否则默认选项拼成「仍存在 → 仍存在 → 步骤 X」(2026-08-17 双重拼接修复)
                    if re.sub(r"[\s\*，,。]", "", lab) in ("仍存在", "告警仍存在", "是,仍存在", "是，仍存在", "否"):
                        nxt_label = f"步骤 {refs[0]}"
                    else:
                        nxt_label = f"{lab} → 步骤 {refs[0]}"
                    nxt_kind, nxt_target = "goto", refs[0]
                    break
        row_txt = ""
        if rows:
            r = rows[rowi]
            row_txt = f"{r.get('action', '')} {r.get('branch', '')}"
        # P3 (2026-09-03 走查 J2): 环回动作行即诊断行 —— 回检词「消失/消除」常在子流程
        # 执行规则引语而非行内 (MS_RDI 4-A-1#1 尾纤环回 Client 口行「→ 第 2 项」, 消失侧
        # 曾被配通用「已消除→结束」违反分支句式契约第 3 条: 环回未解除即宣告完成)。
        # 治理型 (取消/撤销/解除/关闭/复旧 + 环回) 不套诊断模板 (规则 10-3)。
        _diag_act = rows and any(
            m for m in re.finditer(r"环回|自环", str(rows[rowi].get("action", "") or ""))
            if not re.search(r"取消|撤销|解除|关闭|复旧",
                             str(rows[rowi].get("action", ""))[max(0, m.start() - 3):m.start()]))
        is_diag_row = bool(_diag_act) or \
            (("环回" in row_txt or "自环" in row_txt) and
             re.search(r"消除|消失", row_txt))
        # 行级处置分支交互化 (2026-08-27): 「否 → 清洁光纤连接器或更换光纤，回检步骤2」类
        # 条款此前被静默丢弃, 卡片只剩问句、处理动作全程不可见 —— 现解析为动作回检选项。
        spec = parse_row_branch(sid, rows, rowi, self._route_targets()) if rows else []
        spec_opts, spec_risk, sup_still = [], False, False
        adv_lbl = None
        next_rid = self._row_id(sid, rowi + 1) if (rows and rowi + 1 < len(rows)) else None
        cur_rid = self._row_id(sid, rowi)
        for e in spec:
            if e["t"] == "adv":
                adv_lbl = f"{e['cond']} → {nxt_label}"
                spec_opts.append({"label": adv_lbl, "kind": nxt_kind,
                                  "target": nxt_target, "cond": e["cond"]})
                sup_still = True
            elif e["t"] == "row":
                hit = next((self._row_id(sid, k) for k in range(len(rows))
                            if str(rows[k].get("no") or k + 1) == e["no"]), None)
                if hit and hit != cur_rid:
                    spec_opts.append({"label": f"{e['cond']} → 第 {e['no']} 项",
                                      "kind": "goto", "target": hit, "cond": e["cond"]})
                    if hit == next_rid:
                        sup_still = True
            else:
                fb_i = None
                if e["fb_no"]:
                    fb_i = next((k for k in range(len(rows))
                                 if str(rows[k].get("no") or k + 1) == e["fb_no"]), None)
                if fb_i == rowi:
                    fb_i = None                      # 回本行复查 = 默认自环语义
                spec_risk = spec_risk or e["risk"]
                spec_opts.append({
                    "label": f"{e['cond']} → 执行【{_act_core(e['act'])}】后回检",
                    "kind": "action", "target": None, "cond": e["cond"],
                    "action": e["act"], "_fb_rowi": fb_i})
        if spec_risk:
            view["risk"] = True     # 处置动作含高危 (如光缆抢修): 行卡高危通道联动
        # 2026-08-28 UX: 同一动作回检仍存在已发生过 → 选项带重复执行提示,
        # 并指名推进出口 (如「是 → 第 3 项」), 防无限重复执行同一动作
        if adv_lbl or spec_opts:
            _adv = adv_lbl or next(
                (o["label"] for o in spec_opts if o["kind"] == "goto"), None)
            if _adv:
                for o in spec_opts:
                    if o["kind"] != "action":
                        continue
                    n = self._row_act_count.get((sid, rowi, o.get("action") or ""), 0)
                    if n:
                        o["label"] += (f"（已执行 {n} 次仍存在；"
                                       f"若复查仍不满足，建议改选「{_adv}」）")
        if spec_opts:
            opts = []
            # P3 (2026-09-03 J2): 行分支已有显式「消失/消除」条件选项时不再配通用
            # 「已消除→结束」(观察行双向分支的消失侧语义由显式选项承载, 通用出口
            # 曾与「消失→第4项」并存致方向混乱); 负向显式选项 (未消失/仍存在) 存在时
            # 同理抑制通用「仍存在」默认出口
            _pos_done = any(re.fullmatch(r"消除|消失|告警已消除|告警消失",
                                         str(o.get("cond") or "").strip()) for o in spec_opts)
            # 负向抑制只认纯路由出口 (row/adv/goto); act 动作回检不是去向, 诊断行
            # 动作条款仍需「仍存在」通用出口兜底推进 (OTU1_OOF 4-4'#2 回归测试)
            _neg_done = any(re.search(r"未消失|未消除|仍存在", str(o.get("cond") or ""))
                            for o in spec_opts if o.get("kind") != "action")
            if not is_diag_row and not _pos_done:
                opts.append({"label": "告警已消除 → 结束处理", "kind": "term",
                             "target": "END_OK", "cond": "消除"})
            opts += spec_opts                       # 分支条款原文顺序
            has_adv = any(e["t"] == "adv" for e in spec)
            if is_diag_row and not has_adv and nxt_kind != "term":
                # 环回诊断行旧引擎自动补的「消失」正向出口不能丢:
                # 单动作条款行 (如 OTU1_OOF 4-4'#2 / FLEXO_LOM 4-3'#2) 无显式对向时,
                # 定位成功(消失/通)也须有路可走 —— 两向都保留 (2026-08-27 复查回归修复)
                opts.append({"label": f"告警消失（按行分支原文继续）→ {nxt_label}",
                             "kind": nxt_kind, "target": nxt_target, "cond": "消失"})
                if not sup_still and not _neg_done:
                    opts.append({"label": f"仍存在（按原文继续）→ {nxt_label}",
                                 "kind": nxt_kind, "target": nxt_target, "cond": "仍存在"})
            elif not sup_still and not _neg_done:
                # 2026-08-28 UX: 默认推进出口的应答词按行语义分型——
                # 行分支原文含负向极性或行内有处置动作 → 仍存在; 纯检查行
                # (无条件推进, 如「→ 下一步判断」) → 本项完成 (不加「仍存在」)
                _neg = bool(re.search(r"仍存在|未消失|未消除|仍不", row_txt))
                _has_act = any(e["t"] == "act" for e in spec)
                lab_pre = ("仍存在（按原文继续）" if is_diag_row
                           else "仍存在" if (_neg or _has_act) else "本项完成")
                opts.append({"label": f"{lab_pre} → {nxt_label}", "kind": nxt_kind,
                             "target": nxt_target,
                             # 2026-09-03 W2 (J1): 判词与按钮同词 —— cond 此前硬编码「仍存在」,
                             # 纯检查行用户答「本项完成」报告判词却显示「仍存在」(21 条 MED)
                             "cond": lab_pre})
        elif is_diag_row:
            # 环回/自环诊断行: 「告警消失」是定位信息不是处理完成, 抑制自动 END_OK,
            # 两向都推进 (行分支原文「消失/仍存在 → 下一步」语义)
            opts = [{"label": f"仍存在 → {nxt_label}", "kind": nxt_kind,
                     "target": nxt_target, "cond": "仍存在"}]
            if nxt_kind != "term":
                opts.insert(0, {"label": "告警消失（按行分支原文继续）→ " + nxt_label,
                                "kind": nxt_kind, "target": nxt_target, "cond": "消失"})
        else:
            # 无行分支条款的行: 应答词同上分型 (负向极性 → 仍存在; 纯检查/无条件推进 → 本项完成)
            _neg = bool(re.search(r"仍存在|未消失|未消除|仍不", row_txt))
            _lab_pre = "仍存在" if (_neg or is_diag_row) else "本项完成"
            opts = [{"label": "告警已消除 → 结束处理", "kind": "term",
                     "target": "END_OK", "cond": "消除"},
                    {"label": f"{_lab_pre} → {nxt_label}", "kind": nxt_kind,
                     "target": nxt_target, "cond": _lab_pre}]   # 判词与按钮同词 (J1, 2026-09-03)
        # 行分支显式引用步骤/子流程 (如「正常 → 返回主流程（步骤 4-1 末）」):
        # 提供显式跳转选项, 否则「正常」应答被拖入后续行 (2026-08-16 复审回归修复)
        if rows:
            rb = str(rows[rowi].get("branch", "") or "")
            valid_rows = {self._row_id(sid, k) for k in range(len(rows))}
            for clause in re.split(r"[；;。]", rb):
                refs = [r for r in find_refs(clause)
                        if r in self.steps or r in self.subflows]
                if refs and ARROW in clause:
                    cond = clause.split(ARROW)[0]
                    cond = re.sub(r"[*\s]+", "", cond)[:20]
                    if cond and refs[0] != rid and not any(
                            o.get("kind") == "goto" and o.get("target") == refs[0]
                            for o in opts):  # 末行接管已生成的去向不重复追加 (双「仍存在→X」修复)
                        opts.append({"label": f"{cond} → {TERMINAL_NAMES.get(refs[0], '步骤 ' + refs[0])}",
                                     "kind": "goto", "target": refs[0],
                                     "cond": clause[:30]})
            # 行分支「第 N 项」引用 (如「过高 → 第 12 项（IOP_HIGH 处理）」)
            for m2 in re.finditer(r"(正常|过低|过高)[^→；;]*→\s*第\s*(\d+)\s*项", rb):
                rid2 = f"{sid}#{m2.group(2)}"
                if rid2 != rid and rid2 in valid_rows:
                    opts.append({"label": f"{m2.group(1)} → 第 {m2.group(2)} 项",
                                 "kind": "goto", "target": rid2,
                                 "cond": m2.group(1)})
            # 行分支跨 SOP 跳转 (如「上报该告警 → 转入 [[RLOS]] 处理」):
            # 根因告警逐项消除模式的交互入口, 目标 SOP 终态后回本行回检主告警
            for m3 in re.finditer(r"([^→；;。]*)→\s*转入\s*\[\[([^\]]+)\]\]", rb):
                cond3 = re.sub(r"[*\s]+", "", m3.group(1))[:20]
                alarm3 = m3.group(2)
                if cond3 and not any(o.get("target") == alarm3 for o in opts):
                    opts.append({"label": f"{cond3} → 转入 {alarm3} 处理（跨SOP）",
                                 "kind": "sop", "target": alarm3, "cond": cond3})
            # 叙述式引用合成 (L1): 行动作/分支列里「按 [[X]] 处理」型文字引用 → sop 选项
            # (显式「→ 转入 [[X]]」上块已收, 此处仅补缺; SM_BDI 4-B-1 行4 / OTU_SSF
            # 4-C-1 行3-4 型同表路由不一致根治)
            opts += self._xref_opts(
                "{}。{}".format(rows[rowi].get("action") or "",
                                rows[rowi].get("branch") or ""), opts)
        sub_alarm = self._sub_alarm(sid)
        if sub_alarm:  # 子流程有自己的目标告警 (如 IOP_LOW): 目标达成即可完成子流程
            # 逃脱去向: 伴随告警消除但主告警仍存在 → 回主流程续查, 不直接升级兜底
            after = (st.get("after") or [])
            if after:
                t_label = f"进入 {after[0]}"
            else:
                nxt_main = self.next_of(st["parent"])
                t_label = ("升级兜底（联系烽火通信售后维护工程师）" if nxt_main == st["parent"]
                           else f"返回主流程 → 步骤 {nxt_main}")
            # 标签按行段提到的 IOP 代号区分: 先向前找段头(确认 IOP_LOW/HIGH 行), 再向后
            # (2026-08-22 P1 修正: 仅当子流程目标告警本身是 IOP 族时才做行段 token 区分;
            #  SM_TIM 4-D-1 目标是 SM_BIP8_SD, 行文引用 IOP_LOW 曾把逃脱口错标成 IOP_LOW)
            tok = None
            rx_iop = re.compile(r"IOPM?_(?:LOW|HIGH)(?:_IOPM_(?:LOW|HIGH))?") if "IOP" in sub_alarm else None
            for r2 in reversed(rows[:rowi + 1]) if rx_iop else ():
                m2 = rx_iop.search(str(r2.get("action", "")) + str(r2.get("branch", "")))
                if m2:
                    tok = m2.group(0)
                    break
            if not tok and rx_iop:
                for r2 in rows[rowi + 1:]:
                    m2 = rx_iop.search(str(r2.get("action", "")) + str(r2.get("branch", "")))
                    if m2:
                        tok = m2.group(0)
                        break
            disp = tok or sub_alarm
            opts.append({"label": f"{disp} 已消除、"
                         f"{'/'.join(self.g['meta']['alarms'])} 仍存在 → 本子流程完成，{t_label}",
                         "kind": "sub_done", "target": None,
                         "cond": f"{disp}消除"})
        return {"step": view, "options": opts}

    def _sub_next(self):
        """当前行「仍存在」的去向: (label, kind, target)。行推进/完成两段。"""
        st = self.sub
        sid, rowi = st["id"], st["row"]
        rows = self.subflows[sid]["rows"]
        if rows and rowi + 1 < len(rows):
            nr = rows[rowi + 1]
            # 选项只承载「结果确认 + 去向编号」, 不预览下一行操作内容
            # (选中后视图自会展示该行完整动作, 括注截断反而像处理步骤混入选项)
            return (f"第 {nr.get('no') or rowi + 2} 项",
                    "goto", self._row_id(sid, rowi + 1))
        return self._sub_tail()

    def _parent_has_resume(self, st):
        """P3 (2026-09-03 走查 J2 型2): 父步骤是否带明文续查分支 —— 分支条件为负向极性
        (仍存在/未消除/未消失/全部未消除) 且去向为可路由目标。有则子流程末行兜底不得
        直接升级, 应回父链让父步骤分支接管 (pub_opwr 光功率子表末行「联系售后」曾吞掉
        4-A「全部未消除→步骤 4-B」父链, 两个高危换盘步骤整步被跳过而报告称已查)。"""
        p = self.steps.get(st.get("parent"))
        if not p:
            return False
        for b in p.get("branches") or []:
            if not re.search(r"仍存在|未消除|未消失", str(b.get("if", ""))):
                continue
            to = b.get("to") or []
            if any(t in self.steps or t in self.subflows for t in to if t):
                return True
        return False

    def _sub_tail(self):
        """子流程完成后的去向: 链尾 → 末行兜底 → 主流程父步骤顺序下一步。"""
        st = self.sub
        rows = self.subflows[st["id"]]["rows"]
        after = st.get("after") or []
        if after:
            return (f"进入 {after[0]}", "goto", after[0])
        last = rows[-1] if rows else {}
        if ("兜底" in str(last.get("branch", "")) or "售后" in str(last.get("action", ""))) \
                and not self._parent_has_resume(st):
            return ("升级兜底（联系烽火通信售后维护工程师）", "term", "END_ESCALATE")
        nxt = self.next_of(st["parent"])
        if nxt == st["parent"]:
            return ("升级兜底（联系烽火通信售后维护工程师）", "term", "END_ESCALATE")
        return (f"返回主流程 → 步骤 {nxt}", "goto", nxt)

    def _finish_sub(self, rid, cond, via_sub_done=False):
        """子流程完成: 链尾续走 / 回主流程顺序下一步 / 末行兜底升级。
        via_sub_done: 伴随目标告警已消除但主告警仍存在 → 回主流程续查,
        不因末行「联系售后」直接升级 (排查未穷尽不应升级, 2026-08-16 复审修复)。"""
        st = self.sub
        rows = self.subflows[st["id"]]["rows"]
        after = st.get("after") or []
        self.sub = None
        if after:  # 链尾续走 (可能是下一个子流程或主流程步骤)
            t, rest = after[0], after[1:]
            self.trace.append((rid, cond, t))
            self._goto(t, rest)
            return self.peek(), None
        last = rows[-1] if rows else {}
        if not via_sub_done and \
                ("兜底" in str(last.get("branch", "")) or "售后" in str(last.get("action", ""))) \
                and not self._parent_has_resume(st):
            self.finished_term = "END_ESCALATE"
            self.trace.append((rid, cond, "END_ESCALATE"))
            return {"step": None, "options": []}, "END_ESCALATE"
        nxt = self.next_of(st["parent"])  # 无链: 回主流程顺序下一步
        self.trace.append((rid, cond, nxt))
        if nxt == st["parent"]:
            self.finished_term = "END_ESCALATE"
            return {"step": None, "options": []}, "END_ESCALATE"
        self.cur = nxt
        return self.peek(), None

    def _answer_sub(self, choice):
        pk = self._sub_view()
        opts = pk["options"]
        if isinstance(choice, dict) and "action_clear" in choice:
            # 行级动作回检 (2026-08-27): y=消除 → 结束; n=仍存在 → 指定行(缺省本行)复查
            pend = getattr(self, "_pending_row_act", None)
            self._pending_row_act = None
            if pend is None:
                return pk, None
            # 同步骤级: 行级回检应答行判词带回应答词 (2026-08-29)
            pend["cond"] = f"{pend['cond']}·回检{'已消除' if choice['action_clear'] else '仍存在'}"
            if choice["action_clear"]:
                self.trace.append((pend["rid"], pend["cond"], "END_OK"))
                self.finished_term = "END_OK"
                return {"step": None, "options": []}, "END_OK"
            st = self.sub
            rows = self.subflows[st["id"]]["rows"]
            tgt_i = pend["fb_rowi"] if pend.get("fb_rowi") is not None else st["row"]
            tgt_i = max(0, min(tgt_i, len(rows) - 1))
            st["row"] = tgt_i
            # 2026-08-28 UX: 回检仍存在 → 动作执行计数 +1, 行卡重渲时同选项带推进提示
            key = (pend.get("sid"), tgt_i, pend.get("act") or "")
            self._row_act_count[key] = self._row_act_count.get(key, 0) + 1
            self.trace.append((pend["rid"], pend["cond"], self._row_id(st["id"], tgt_i)))
            return self.peek(), None
        if not (isinstance(choice, str) and choice.isdigit() and 1 <= int(choice) <= len(opts)):
            return pk, None  # 无效选择 (调用方按需提示)
        o = opts[int(choice) - 1]
        rid = pk["step"]["id"]
        self._pending_row_act = None     # 新推进替代残留 pending (防御)
        self.history.append((rid, o["cond"]))
        if o["kind"] == "term":  # 消除→END_OK / 末行兜底→END_ESCALATE
            self.finished_term = o["target"]
            self.trace.append((rid, o["cond"], o["target"]))
            return {"step": None, "options": []}, self.finished_term
        if o["kind"] == "goto":
            tgt = o["target"]
            sid0 = (self.sub or {}).get("id")
            if "#" in tgt and tgt.rsplit("#", 1)[0] == sid0:
                # 行内跳转 (下一行/回跳本子流程某行): 换行, 不退出子流程
                rows = self.subflows[sid0]["rows"]
                rowi = next((i for i in range(len(rows)) if self._row_id(sid0, i) == tgt), None)
                if rowi is not None:
                    self.sub["row"] = rowi
                    self.trace.append((rid, o["cond"], tgt))
                    return self.peek(), None
            # 行分支显式跳转到步骤/其他子流程 (如「正常 → 返回主流程步骤 4-X」)
            self.trace.append((rid, o["cond"], tgt))
            # 2026-08-28 UX: 负向条件 (仍存在/未消除) 离开子流程 → 记「已排查未消除」,
            # 回到含该子流程入口的分流卡时选项带防呆标注 (「正常」类正向出口不标)
            if re.search(r"仍存在|未消除|未消失", f"{o.get('cond','')}{o.get('label','')}"):
                self._sub_unresolved.add(sid0)
            self.sub = None
            self._goto(tgt, [])
            return self.peek(), None
        if o["kind"] == "sop":  # 行分支 to_sop: 转入他告警 SOP (嵌套子引擎, 终态回本行回检)
            child = self._make_child(o["target"])
            self.trace.append((rid, o["cond"], f"转入 {o['target']}"))
            if child is None:  # 目标缺失: 视为该项不可排查, 行推进
                st0 = self.sub or {}
                rows0 = self.subflows.get(st0.get("id", ""), {}).get("rows") or []
                if rows0 and st0.get("row", 0) + 1 < len(rows0):
                    st0["row"] += 1
                    return self.peek(), None
                return self._finish_sub(rid, o["cond"])
            self.child = child
            return child.peek(), None
        if o["kind"] == "action":
            # 行级处置动作分支: 选择后 ask 回检 (复用步骤级 action 语义, 2026-08-27)
            self._pending_row_act = {"rid": rid, "cond": o["cond"],
                                     "fb_rowi": o.get("_fb_rowi"),
                                     "sid": (self.sub or {}).get("id"),
                                     "act": o.get("action") or ""}
            return {"step": None, "options": [],
                    "ask": _action_ask(o.get("action"))}, None
        if o["kind"] == "sub_done":  # 子流程目标告警消除: 完成子流程
            return self._finish_sub(rid, o["cond"], via_sub_done=True)
        st = self.sub
        sid, rowi = st["id"], st["row"]
        rows = self.subflows[sid]["rows"]
        if rows and rowi + 1 < len(rows):  # 下一行
            st["row"] += 1
            self.trace.append((rid, o["cond"], self._row_id(sid, st["row"])))
            return self.peek(), None
        return self._finish_sub(rid, o["cond"])

    def _make_child(self, target):
        sop_id = None
        hits = lookup(self.index, target)
        if hits:
            # 同库优先 (2026-08-28): 多库同码时优先取与本 SOP 同库的目标 ——
            # R800 SSM_SD 转入 LINK_LOS 应开 SOP-LINK_LOS-R800, 而非索引首位的 OTN 版
            my_lib = kb_registry.lib_of_graph(
                (self.g.get("meta") or {}).get("sop_id") or "")
            if my_lib is not None:
                sop_id = next((s for s, _k in hits
                               if kb_registry.lib_of_graph(s) is my_lib),
                              hits[0][0])
            else:
                sop_id = hits[0][0]
        else:
            # 2026-08-27 评审 P1-5: 跨 SOP 目标经 load_sop 三库寻址 (registry 回退链),
            # 此前直查 _GRAPH_DIR (OTN) —— 引用 FW/CT 图 id 时误报「未找到」
            try:
                return WizardEngine(load_sop(target), self.trace, self.index, self.depth + 1)
            except FileNotFoundError:
                sop_id = None
        if not sop_id:
            self.trace.append(("-", f"未找到目标 SOP/告警: {target}", "SKIP"))
            return None
        g2 = load_sop(sop_id)
        return WizardEngine(g2, self.trace, self.index, self.depth + 1)

    def entry_data(self):
        """3.1/3.2/3.3 数据 (peek 之外的会话入口信息)。"""
        e = self.g["entry"]
        return {"confirm": e.get("confirm", ""), "routing": e.get("routing", []),
                "record": e.get("record", []),
                "meta": {k: self.g["meta"][k] for k in
                         ("sop_id", "alarms", "title", "severity", "source", "flow_pages")}}


class Wizard:
    """交互 CLI 薄壳: 渲染 Engine 数据 + input 循环。行为与原版一致。"""

    def __init__(self, sop, trace, index, depth=0):
        self.eng = WizardEngine(sop, trace, index, depth)
        self.depth = depth
        self.g = sop

    def render_step(self, pk):
        st = pk["step"]
        g = st.get("group")
        if g:
            print(f"\n{'  ' * self.depth}〔{g['id']} {g['title']}〕")
        print(f"\n{'  ' * self.depth}━━━ 步骤 {st['id']}：{st['title']} ━━━")
        pos = "/".join(st["position"]) or "-"
        flags = []
        if st.get("risk"):
            flags.append("⚠️ 高危")
        if st.get("escalate"):
            flags.append("🆙 升级兜底")
        print(f"{'  ' * self.depth}位置【{pos}】 溯源 {st.get('source') or '-'} {' '.join(flags)}")
        if st["actions"]:
            print(f"{'  ' * self.depth}操作：")
            for a in st["actions"]:
                for line in str(a).split("\n"):
                    if line.strip():
                        print(f"{'  ' * self.depth}  ▸ {line}")
        for c in st["criteria"]:
            if ARROW in c:
                continue
            print(f"{'  ' * self.depth}观察：{c}")

    def render_options(self, pk):
        for i, o in enumerate(pk["options"], 1):
            print(f"{'  ' * self.depth}  [{i}] {o['label']}")
        print(f"{'  ' * self.depth}  [b] 返回上一步   [q] 退出")

    def run(self):
        g = self.g
        eng = self.eng
        print(f"\n{'=' * 60}\n『{g['meta']['title']}』({', '.join(g['meta']['alarms'])})\n"
              f"级别: {g['meta']['severity']} | 源: {g['meta']['source']}\n"
              f"流程图页: {', '.join(g['meta']['flow_pages']) or '无独立流程图'}\n{'=' * 60}")
        if g["entry"]["confirm"]:
            print(f"\n【第 3.1 步：告警定位】【网管】\n  {g['entry']['confirm']}")
            input(f"{'  ' * self.depth}确认完成按回车 …")
        if g["entry"]["routing"]:
            print("\n【第 3.2 步：第一分叉判断】")
            for row in g["entry"]["routing"]:
                print("  " + " | ".join(row))
            input("  确认分叉方向后按回车 …")
        if g["entry"]["record"]:
            print("\n【记录】")
            for r in g["entry"]["record"]:
                print(f"  □ {r}")
        if eng.done:
            print("该 SOP 无步骤 4 序列。")
            return "END_OK"
        cur_term = None
        while True:
            pk = eng.peek()
            if pk.get("ask"):
                print("  " + pk["ask"])
                a = input(f"{'  ' * self.depth}  > ").strip().lower()
                pk, cur_term = eng.answer({"action_clear": a == "y"})
            else:
                if pk["step"] is not None:
                    self.render_step(pk)
                print(f"\n{'  ' * self.depth}请选择：")
                self.render_options(pk)
                c = input(f"{'  ' * self.depth}> ").strip().lower()
                pk, cur_term = eng.answer(c)
                if c == "b" and pk["step"] is not None and not eng.history:
                    print("  已在起点")
                if c.isdigit() and not (1 <= int(c) <= len(pk.get("options", []) or [])) and cur_term is None:
                    print("  无效选择")
            if cur_term:
                return cur_term


def _cli_audit(g, term, trace):
    """CLI 终态留痕 (与 sop_api._audit_log 同源, 复用同一函数避免两套格式)。
    SOP_AUDIT_LOG 环境变量指向 JSONL 文件时生效; session_id 用 cli-<pid> 区分。"""
    try:
        from sop_api import _audit_log
        _audit_log(f"cli-{os.getpid()}", g, term, trace)
    except Exception as e:
        print(f"  [审计日志写入失败: {e}]", file=sys.stderr)


def finish(g, term, trace):
    _cli_audit(g, term, trace)
    print(f"\n{'=' * 60}\n{TERMINAL_NAMES.get(term, term)}\n{'=' * 60}")
    if term in ("END_OK", "VERIFY"):
        if g["verification"]:
            print("\n【第 6 节 告警消除验证】")
            for v in g["verification"]:
                print(f"  □ {v}")
        print("\n【处理报告】")
        print(f"  告警: {', '.join(g['meta']['alarms'])}（{g['meta']['title']}）")
        for sid, cond, tgt in trace:
            print(f"    {sid}: {cond} → {tgt}")
        print("  结果: 处理完成，告警消除")
    elif term == "END_ESCALATE":
        print("\n【第 7 节 升级兜底】")
        if g["escalate"]["condition"]:
            print(f"  条件: {g['escalate']['condition']}")
        if g["escalate"]["handoff"]:
            print("  交付售后信息清单：")
            for h in g["escalate"]["handoff"]:
                print(f"    □ {h}")
        print("\n【处理报告】")
        for sid, cond, tgt in trace:
            print(f"    {sid}: {cond} → {tgt}")
        print("  结果: 升级售后（附上述交付清单）")
    elif term == "SECTION5":
        print("\n【第 5 节 旁路排查】")
        print(g.get("side_paths") or "（见 SOP 文档第 5 节）")
    elif term == "END_NOP":
        print("\n该告警为正常提示，无需处理。")
    elif term == "ABORTED":
        print("\n会话已中止。")


def main():
    index = load_index()
    alarm = sys.argv[1] if len(sys.argv) > 1 else None
    while True:
        if not alarm:
            alarm = input("请输入告警代码（q 退出）> ").strip()
        if alarm.lower() == "q":
            return
        hits = lookup(index, alarm)
        if not hits:
            print(f"未找到告警 [{alarm}] 的 SOP（可检查 alarm_index 或斜杠拆词）")
            alarm = None
            continue
        if len(hits) == 1:
            sop_id = hits[0][0]
        else:
            print("匹配到多份 SOP：")
            for i, (s, k) in enumerate(hits, 1):
                print(f"  [{i}] {s}（键 {k}）")
            c = input("选择 > ").strip()
            if not c.isdigit() or not (1 <= int(c) <= len(hits)):
                print("无效选择")
                alarm = None
                continue
            sop_id = hits[int(c) - 1][0]
        g = load_sop(sop_id)
        trace = []
        w = Wizard(g, trace, index)
        term = w.run()
        finish(g, term, trace)
        print("\n——— 新一轮 ———")
        alarm = None


if __name__ == "__main__":
    main()
