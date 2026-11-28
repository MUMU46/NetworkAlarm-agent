#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fw_flow_gen.py — FonsWeaver 告警处理流程图自动生成 (233 页 + 导航)。

从 tools/sop_graph_fw/*.json 步骤图自动渲染 drawio 多页面文件, 复用 flowlib
固定语义色/锚点/高危自动识别, 遵循 OTN 图集规范(无图标/垂直主链/编号统一/
引用展开/高危红框)。

布局(每页, 2026-08-28 重构): 菱形内嵌主链(紧跟其节点正下方, 消除/仍存在
均为短直段); 终态列在右侧 x=940(每菱形一个「处理完成」, 「无需处理」在其
下方); 跳转/升级边走独立车道(左 45+25k, 溢出右 655+25k', 每条分支独享,
无共线重叠); 升级兜底在页底。遮挡检查四类 (A 穿端点/B 共线/C 标签压节点/
X 穿第三方) 归零。

输出: FonsWeaver告警性能知识库/05-流程图/FonsWeaver告警处理流程图集.drawio
页面: 「FW 使用说明」+ 「FW 告警索引-字母序」+ 每告警一页 FW-{code}-主流程
"""

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "tools"))
import flowlib  # noqa: E402
from flowlib import (Page, STYLE_START, STYLE_END_OK, STYLE_END_BAD,  # noqa: E402
                     STYLE_ACTION, STYLE_DECISION, STYLE_JUMP, STYLE_HIGH_RISK)

_GRAPH = _ROOT / "tools/sop_graph_fw"
_OUT = _ROOT / "FonsWeaver告警性能知识库/05-流程图/FonsWeaver告警处理流程图集.drawio"

X_MAIN = 320          # 主链动作节点 x (w=300)
X_DIA = 360           # 菱形 x (w=220)
X_ENDOK = 940         # 右侧终态列 x (处理完成 w=170 / 无需处理 w=160)
X_JUMP = 1160         # to_sop 跳转节点列 x (终态列右侧, 200 宽)
W_ACT, H_ACT = 300, 64
W_DIA, H_DIA = 220, 66
GAP = 36
LANE_LEFT0 = 45       # 左侧跳转/升级车道起点 x (每分支 +25 独享)
LANE_RIGHT0 = 655     # 右侧溢出车道起点 (仅车道数 > 11 的页面用到)
LANE_STEP = 25
LANE_LEFT_MAX = 11    # 左侧车道数上限 (45..295, 不侵入主链列 320 与页边)


def brief(text, n=64):
    t = re.sub(r"\s+", " ", str(text)).strip()
    return (t[:n] + "…") if len(t) > n else t


# ── 节点正文显示净化 (body_clause_cut 模式, R800 2026-08-28 用户反馈启用) ──────
# 旧 brief(70) 硬截断出现「…时钟状态为Acq…」类词中切断, 且编号前缀/生成标记/
# PDF 子弹残片(「。 4 时钟状态…」的 4)原样进节点。此模式: 剥残片 → 标题前缀
# 去重 → 首句优先/子句界截断, 全文仍以 SOP 操作内容为准 (节点只是摘要)。

def _disp_clean(t):
    """剥编号前缀 / 生成标记 / 句读后 PDF 子弹残片。"""
    t = re.sub(r"`\[[^\]]*\]`", "", str(t))                          # `[手册 步骤N]` 等标记
    t = re.sub(r"^\s*\d+[.、]\s*", "", t)                            # 行首编号 1.
    t = re.sub(r"(?<=[。；，：])\s*[34](?=\s+[^\s\d.、)])", " ", t)   # 子弹残片「。 4 …」
    return re.sub(r"\s+", " ", t).strip()


def _strip_title_dup(t, title):
    """正文与节点标题同头时去重 (标题已承载该子句, 正文重复占位)。"""
    if not title or len(title) < 6:
        return t
    i = j = 0
    while i < len(t) and j < len(title):
        if t[i].isspace():
            i += 1
            continue
        if t[i] == title[j]:
            i += 1
            j += 1
        else:
            break
    if j == len(title):
        rest = t[i:].lstrip(" ，,：:。")
        return rest if len(rest) >= 12 else t
    return t


def _clause_cut(t, n=76):
    """首句优先 / 子句界截断, 不在词中间硬切。"""
    if len(t) <= n:
        return t
    first_sent = re.search(r"[。；]", t)
    if first_sent and first_sent.end() <= n:
        return t[:first_sent.end()] + "…"
    head = t[:n]
    cut = max(head.rfind(ch) for ch in "。；，、）")
    if cut >= 24:
        return head[:cut + 1] + "…"
    return head + "…"


def page_key(code):
    return f"fw_{code.lower()}"


_JUMP_PAGE_CODES = None


def _fw_page_link(code):
    """to_sop 目标 → 本图集页 link id。2026-08-29 fw_sop_gen 移植清单式引用
    路由化 (阶段 F) 后 FW 步骤图出现 to_sop 分支, 对齐 r800_flow_gen 接线
    (规范「引用必须展开」); 目标须在本图集有 SOP 页, 无则 None 不画跳转节点。"""
    global _JUMP_PAGE_CODES
    if _JUMP_PAGE_CODES is None:
        _JUMP_PAGE_CODES = set()
        for f in _GRAPH.glob("SOP-*.json"):
            g = json.loads(f.read_text(encoding="utf-8"))
            for a in (g.get("meta") or {}).get("alarms") or []:
                _JUMP_PAGE_CODES.add(a)
    if code not in _JUMP_PAGE_CODES:
        return None
    return f"page_{page_key(code)}"


def gen_alarm_page_common(g, key, source_tag, body_clause_cut=False, page_link_fn=None):
    """三库通用告警页渲染 (FW/CT/R800 共用, 2026-08-28 布局重构)。

    body_clause_cut=True (R800 2026-08-28): 步骤节点/3.1 节点正文走
    _disp_clean+_clause_cut 显示净化 (词中不硬切/剥残片/标题去重),
    默认 False 保持 FW/CT 既有 brief(70) 行为不变。

    page_link_fn (R800 2026-08-28): code → drawio 页 link id 的映射函数;
    传入时步骤图 to_sop 分支 (转入他告警 SOP) 渲染为右侧跳转节点
    (STYLE_JUMP, 规范「引用必须展开为跳转节点」): 多目标并列入节点文本、
    链接首个目标页 (对齐 OTN FP/RP_LASER_OFF 分类跳转画法); 默认 None
    完全不渲染 (FW/CT 步骤图暂无 to_sop 分支, 零影响)。

    旧布局把菱形全部堆到页底 esc 同位置, 节点→菱形长竖线贯穿中间全部节点
    (X 穿第三方) 且互相共线重叠 (B), 菱形与 esc 节点重叠。新布局:
      - 菱形内嵌主链: 含分支步骤的菱形紧跟其节点正下方, 节点→菱形 / 菱形→
        下一节点 / 消除→终态均为短直段;
      - 终态列右侧 x=940: 每个菱形一个「处理完成」(同排), 「无需处理」在其
        下方 (右下角出口避开处理完成), 水平直段连接;
      - 车道: 每条跳转/升级分支独享一条垂直车道 (左 45+25k, 溢出右 655+25k'),
        经菱形左(右)侧错位出口进入目标节点左(右)侧错位入口, 车道互不共线;
        标签 labelPosition=0.15 落在近源端水平段;
      - 升级兜底: 页底, 升级边经车道进入其左缘 (入口错位防同 y 汇聚)。
    """
    meta = g["meta"]
    code = "/".join(meta["alarms"]) if meta["alarms"] else meta["sop_id"]
    p = Page(key)
    cn = ""
    m = re.search(r"[（(]([^）)]+)[）)]", meta.get("title", ""))
    if m:
        cn = m.group(1)
    p.add_title(f"{code}{'（' + cn + '）' if cn else ''} 处理流程")

    steps = g["steps"]
    y = 70
    start = p.add_node(f"告警上报\n{code}", STYLE_START, X_MAIN + 60, y, 180, 46)
    y += 46 + GAP
    # 3.1 节点文本优先取图谱 entry.confirm (真正的定位句); 多分段 SOP steps[0]
    # 是分流首步, 其 actions[-1] 是「小节…见下方步骤」子弹, 作定位摘要会误导
    _loc_src = ((g.get("entry", {}).get("confirm") or "").strip()
                or (steps[0]["actions"] or [""])[-1] if steps else "")
    first_txt = (_clause_cut(_disp_clean(_loc_src))
                 if body_clause_cut else brief(_loc_src, 70))
    loc = p.add_node(f"3.1 定位【网管】\n{first_txt}", STYLE_ACTION,
                     X_MAIN, y, W_ACT, H_ACT)
    p.add_edge(start, loc, "", "bottom", "top")
    y += H_ACT + GAP

    # pass 1: 节点 + 菱形内嵌 (含分支步骤的菱形紧跟其节点下方)
    nodes, node_idx, node_y = [], {}, {}
    dia, dia_y = {}, {}
    for i, st in enumerate(steps):
        if body_clause_cut:
            act_txt = _clause_cut(_strip_title_dup(
                _disp_clean((st["actions"] or [""])[-1]), st.get("title", "")))
        else:
            act_txt = brief((st["actions"] or [""])[-1], 70)
        # auto_risk=False: 红框唯一权威 = STYLE_HIGH_RISK_CHK (JSON risk +
        # high_risk_hit 语境剥离), 防 add_node 内置 detect_high_risk 粗匹配
        # 二次加红 (SW_FAIL 4-C 纯引用「参考保护倒换触发条件」同型);
        # 命中时补 risk_level/risk_note 属性 (规范 4.2, 原 detect 路径的备注能力保留)
        _st_style = STYLE_HIGH_RISK_CHK(st)
        node = p.add_node(f"{st['id']} {st['title']}\n{act_txt}",
                          _st_style, X_MAIN, y, W_ACT, H_ACT, auto_risk=False,
                          attrs=({"risk_level": "high",
                                  "risk_note": "高危操作，可能引起业务短暂中断，需人工二次确认"}
                                 if _st_style == STYLE_HIGH_RISK else None))
        node_idx[st["id"]] = len(nodes)
        nodes.append(node)
        node_y[node] = y
        y += H_ACT + GAP
        real = [b for b in st["branches"] if b.get("to") and set(b["to"]) != {"NEXT"}]
        acts = [b for b in st["branches"] if b.get("action")]
        if real or acts:
            # 判定网关文本 = 完整谓词 (规范 2.3): 优先步骤图 criteria (判断标准,
            # 已问句化); meta 兜底句与空值统一用回检谓词。旧实现用步骤标题截断
            # 拼 "?" (动作句+?, 且 20 字截断常切断括号, 648 处非谓词) 已弃用。
            crit = st.get("criteria")
            crit = crit[0] if isinstance(crit, list) and crit else (crit if isinstance(crit, str) else "")
            crit = re.sub(r"`\[[^]]*\]`", "", str(crit)).strip()
            if crit.startswith("环回/自环后按操作内容原文") or crit.startswith("环回后按操作内容原文"):
                crit = "环回后本端告警是否消失"
            elif not crit or crit.startswith("该步执行后按操作内容原文"):
                crit = "执行该步操作后告警是否消除"
            qtxt = brief(crit, 26).rstrip("?？。；;，,") + "?"
            d = p.add_node(qtxt, STYLE_DECISION, X_DIA, y, W_DIA, H_DIA)
            dia[i] = d
            dia_y[d] = y
            y += H_DIA + GAP

    esc = p.add_node("升级兜底\n联系烽火通信售后维护工程师", STYLE_END_BAD,
                     X_MAIN + 40, y, 220, 56)
    esc_y = y
    y += 56 + 30  # 页脚注预留

    # 车道分配: 左侧 45+25k (k<LANE_LEFT_MAX), 溢出右侧 655+25k'
    lanes = []

    def lane_pos():
        k = len(lanes)
        x = (LANE_LEFT0 + LANE_STEP * k if k < LANE_LEFT_MAX
             else LANE_RIGHT0 + LANE_STEP * (k - LANE_LEFT_MAX))
        lanes.append(x)
        return x

    def nxt_node(i):
        return nodes[i + 1] if i + 1 < len(nodes) else esc

    endok_cache, nop_cache = {}, {}

    def endok_node(d):
        if d not in endok_cache:
            endok_cache[d] = p.add_node("处理完成\n(告警消除, 第6节验证)", STYLE_END_OK,
                                        X_ENDOK, dia_y[d] + 3, 170, 60)
        return endok_cache[d]

    def nop_node(d):
        if d not in nop_cache:
            nop_cache[d] = p.add_node("无需处理\n(正常提示)", STYLE_END_OK,
                                      X_ENDOK, dia_y[d] + 70, 160, 56)
        return nop_cache[d]

    in_entry = {}  # 目标节点 → 车道入口计数 (错位 entryY 防同 y 汇聚)

    def lane_entry(node):
        n = in_entry.get(node, 0)
        in_entry[node] = n + 1
        return 0.3 + 0.25 * (n % 3)

    esc_n = 0  # 升级边计数 (esc 左缘入口 5 槽错位; 单页最多 4 条升级边)
    for i, st in enumerate(steps):
        if i not in dia:
            p.add_edge(nodes[i], nxt_node(i), "", "bottom", "top")
            continue
        d = dia[i]
        yy = dia_y[d]
        p.add_edge(nodes[i], d, "", "bottom", "top")
        real = [b for b in st["branches"] if b.get("to") and set(b["to"]) != {"NEXT"}]
        acts = [b for b in st["branches"] if b.get("action")]
        # 边聚合: 固定几何边 (消除→终态 / 无需处理 / 仍存在→下一节点) 按
        # (目标, 几何类) 合并标签 — real 分支与 action 分支可能指向同一几何
        # (如「无告警→4-D」与 action「仍存在→4-D」), 逐条各画一条必完全重叠;
        # 车道边 (跨步跳转) 每条独享车道, 无需合并
        fixed = {}  # (target, kind) -> [labels]
        lane_edges, escalate_edges = [], []
        for b in real:
            lbl = brief(b.get("if", ""), 12)
            for t in b["to"]:
                if t == "NEXT":
                    continue
                if t == "END_OK":
                    fixed.setdefault((endok_node(d), "ok"), []).append(lbl)
                elif t == "END_NOP":
                    fixed.setdefault((nop_node(d), "nop"), []).append(lbl)
                elif t in ("END_ESCALATE", "VERIFY", "SECTION5"):
                    escalate_edges.append(lbl)
                elif t in node_idx:
                    j = node_idx[t]
                    if j == i + 1:
                        fixed.setdefault((nodes[j], "bottom"), []).append(lbl)
                    else:
                        lane_edges.append((nodes[j], lbl))
                else:
                    fixed.setdefault((nxt_node(i), "bottom"), []).append(lbl)
        # action 分支 = 引擎「执行动作后回检」: 消失/消除侧 → 处理完成,
        # 仍存在侧 → 继续排查。多条 action 分支按 if 文本分流两侧 (旧版每分支
        # 都画两侧边, 同几何重复 → B 类共线; 单「仍存在」分支还把仍存在标到
        # 处理完成侧, 语义颠倒)
        if acts:
            ok_lbls, next_lbls = [], []
            for b in acts:
                t = brief(b.get("if") or "", 10)
                if re.search(r"仍存在|未消除|未消失|仍报", t):
                    next_lbls.append(t)
                else:
                    ok_lbls.append(t + "·消除")
            ok_key, bt_key = (endok_node(d), "ok"), (nxt_node(i), "bottom")
            if ok_lbls:
                fixed.setdefault(ok_key, []).extend(ok_lbls)
            elif ok_key not in fixed:
                fixed[ok_key] = ["已消除"]
            if next_lbls:
                fixed.setdefault(bt_key, []).extend(next_lbls)
            elif bt_key not in fixed:
                fixed[bt_key] = ["仍存在"]
        # 隐式消除侧边 (2026-08-28 CT 复核, 规范 2.3/2.5 与引擎对齐): 引擎对无
        # 显式消除侧分支的非升级步骤自动追加「告警已消除→结束处理」、环回诊断步
        # 改补「消失→继续」(sop_wizard._options_view) — 图上不画则菱形单出边、
        # 页缺「处理完成」标准结束出口 (CT 39 页同型); 升级型步骤引擎抑制自动
        # 出口, 同样不画
        if not any(k[1] in ("ok", "nop") for k in fixed) and not st.get("escalate"):
            _diag = re.search(r"环回|自环", (st.get("title") or "") + " " +
                              " ".join(str(a) for a in (st.get("actions") or [])))
            if _diag:
                fixed.setdefault((nxt_node(i), "bottom"), []).append("消失·继续")
            else:
                fixed.setdefault((endok_node(d), "ok"), []).append("已消除")
        ex_r, ex_l = 0, 0  # 右/左侧车道出口槽位 (右 0.65 起/左 0.5 起, 0.15 递进)
        for (tgt, kind), lbls in fixed.items():
            lbl = " / ".join(dict.fromkeys(lbls))
            if kind == "ok":
                p.add_edge(d, tgt, lbl, "right", "left")
            elif kind == "nop":
                # 右下角出口 → 终态列「无需处理」, 避开同排「处理完成」
                p.add_edge(d, tgt, lbl,
                           anchors="exitX=1;exitY=1;entryX=0;entryY=0.5;")
            else:
                p.add_edge(d, tgt, lbl, "bottom", "top")
        for tgt, lbl in lane_edges:
            lx = lane_pos()
            side = "left" if lx < X_MAIN else "right"
            exy = (0.5 + 0.15 * ex_l) if side == "left" else (0.65 + 0.15 * ex_r)
            if side == "left":
                ex_l += 1
            else:
                ex_r += 1
            ey = lane_entry(tgt)
            exa = "0" if side == "left" else "1"
            ena = "0" if side == "left" else "1"
            p.add_edge(d, tgt, lbl,
                       anchors=(f"exitX={exa};exitY={exy};"
                                f"entryX={ena};entryY={ey};"),
                       points=[(lx, yy + H_DIA * exy),
                               (lx, node_y[tgt] + H_ACT * ey)],
                       label_pos=0.15)
        # 同菱形多条升级分支合并为一条车道边 (标签并联, 对齐 fixed 边聚合口径):
        # 独立车道实测共线 (2026-08-28 复核 R800 TU_AIS 4-K 双升级边 B 类 165px);
        # 向导选项不受影响, 条件文字并联保真
        if len(escalate_edges) > 1:
            escalate_edges = [" / ".join(dict.fromkeys(escalate_edges))]
        for lbl in escalate_edges:
            lx = lane_pos()
            exy = 0.5 + 0.15 * ex_l
            ex_l += 1
            ety = 0.25 + 0.18 * (esc_n % 5)  # esc 左缘错位入口 (5 槽)
            esc_n += 1
            p.add_edge(d, esc, lbl,
                       anchors=f"exitX=0;exitY={exy};entryX=0;entryY={ety};",
                       points=[(lx, yy + H_DIA * exy), (lx, esc_y + 56 * ety)],
                       label_pos=0.15)
        # to_sop 分支 → 右侧跳转节点 (page_link_fn, 规范「引用必须展开」):
        # 多目标并列入节点文本、链接首个目标页; 单节点单边 (多目标各画边必
        # 共线/穿越终态列), 去向枚举由 SOP/向导承载
        if page_link_fn:
            sops_b = [b for b in st["branches"] if b.get("to_sop")]
            if sops_b:
                tgts = []
                for b in sops_b:
                    for s in b["to_sop"]:
                        if s not in tgts:
                            tgts.append(s)
                link = page_link_fn(tgts[0])
                if link:
                    txt = "转入相关告警处理\n" + brief(" / ".join(tgts), 44)
                    # 同菱形带「无需处理」终态 (NOP 模板步 + 清单式引用共存,
                    # FW BRIDGE 4-C 实测) 时跳转车道下沉避开其节点 (终态列
                    # dia_y+70..126); R800 无此组合, 布局不变
                    has_nop = any(k[1] == "nop" for k in fixed)
                    jy = dia_y[d] + (139 if has_nop else 99)
                    jn = p.add_node(txt, STYLE_JUMP, X_JUMP, jy - 24,
                                    200, 48, link=link)
                    p.add_edge(d, jn, brief(sops_b[0].get("if", ""), 12),
                               "right", "left",
                               anchors="exitX=1;exitY=0.78;entryX=0;entryY=0.5;",
                               points=[(760, yy + H_DIA * 0.78), (760, jy)],
                               label_pos=0.2)
    # 3.1 定位 → 首步骤 (旧版缺失此边, 主链断裂)
    if nodes:
        p.add_edge(loc, nodes[0], "", "bottom", "top")
    p.add_note(f"来源: {source_tag} | {meta.get('source') or ''} | SOP: {meta['sop_id'][:60]}",
               X_MAIN - 60, y, 560, 20)
    return p, key


def gen_alarm_page(g):
    """一份 FW SOP 步骤图 → 一页 drawio (返回 Page, 页面已填充)。
    2026-08-16 分支保真: 按步骤图真实分支连边 (goto 跳转/终态/action 回检),
    不再把所有分支压成「消除/仍存在」二分。
    2026-08-21: 复杂告警走特制页 (SPECIAL_PAGES, 参照 OTN 画法), 其余走通用模板。
    2026-08-28: 布局重构入 gen_alarm_page_common (菱形内嵌主链/终态列/独立车道)。"""
    meta = g["meta"]
    key = page_key(meta["alarms"][0] if meta["alarms"] else meta["sop_id"])
    if meta["alarms"] and meta["alarms"][0] in SPECIAL_PAGES:
        return SPECIAL_PAGES[meta["alarms"][0]](meta, g)
    return gen_alarm_page_common(g, key, "FonsWeaver 780 手册",
                                 page_link_fn=_fw_page_link)


def _HR():
    """特制页高危动作节点样式 (重装/拔插/更换均中断业务, 规范 4.1/4.2 红框)。"""
    from flowlib import STYLE_HIGH_RISK
    return STYLE_HIGH_RISK


def build_otrx_absent_special(meta, g):
    """FW OTRX_ABSENT 特制页 (2026-08-21, 参照 OTN otrx_absent.py 画法):
    收到告警 → 定位 → 光模块可拔插判断(菱形) → 可拔插:重装光模块 / 不可拔插:拔插机盘
    → 逐级回检(更换光模块 → 更换机盘) → 处理完成 / 售后兜底。
    按 FW 步骤图语义 (4-B 可拔插分流), 用 OTN 的「判断+逐级回检+结束/售后」布局。"""
    code = meta["alarms"][0]
    p = Page(page_key(code))
    p.add_title(f"{code} 处理流程")
    p.add_note("光模块不在位: 可拔插光模块→重新安装→更换光模块→更换机盘; "
               "不可拔插→拔插告警机盘→更换机盘; 各级处理后回检, 仍存在逐级升级",
               x=160, y=52, w=900, h=36)

    CX = 430
    start = p.add_node("收到 OTRX_ABSENT 告警\n(光模块不在位)", STYLE_START, x=CX-130, y=85, w=260, h=50)
    s1 = p.add_node("通过网管查看告警\n确认网元/单盘/光口信息", STYLE_ACTION, x=CX-130, y=155, w=260, h=50)

    # 可拔插判断 (菱形): 是→重装光模块; 否→拔插告警机盘
    q_plug = p.add_node("告警光口的光模块\n是否可拔插?", STYLE_DECISION, x=CX-115, y=240, w=230, h=85)
    a_reseat = p.add_node("重新安装告警光口\n的光模块", _HR(), x=CX-115, y=355, w=230, h=55)
    a_plug = p.add_node("拔插告警机盘", _HR(), x=CX-370, y=355, w=180, h=50)

    # 逐级回检: 重装/拔插后仍存在? → 更换光模块 → 更换机盘 → 售后
    q1 = p.add_node("重新安装后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=445, w=200, h=80)
    q1b = p.add_node("拔插机盘后\n告警仍存在?", STYLE_DECISION, x=CX-370, y=445, w=200, h=80)
    a_mod = p.add_node("更换告警光口\n的光模块", _HR(), x=CX-100, y=560, w=200, h=55)
    q2 = p.add_node("更换光模块后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=645, w=200, h=80)
    a_board = p.add_node("更换告警机盘", _HR(), x=CX-100, y=755, w=200, h=55)
    q3 = p.add_node("更换机盘后\n告警仍存在?", STYLE_DECISION, x=CX-100, y=840, w=200, h=80)

    end_ok = p.add_node("处理完成\n(告警消除)", STYLE_END_OK, x=CX+230, y=500, w=170, h=60)
    end_b = p.add_node("联系烽火通信\n售后维护工程师", STYLE_END_BAD, x=CX-360, y=855, w=180, h=60)

    p.add_edge(start, s1, "", "bottom", "top")
    p.add_edge(s1, q_plug, "", "bottom", "top")
    # 可拔插判断: 是→重装(下); 否→拔插机盘(左)
    p.add_edge(q_plug, a_reseat, "是", "bottom", "top")
    p.add_edge(q_plug, a_plug, "否", "left", "right")
    # 重装链
    p.add_edge(a_reseat, q1, "", "bottom", "top")
    p.add_edge(q1, a_mod, "是", "bottom", "top")
    p.add_edge(q1, end_ok, "否", "right", "left")
    # 拔插机盘链 → 汇聚到更换机盘
    p.add_edge(a_plug, q1b, "", "bottom", "top")
    # 是 → 更换机盘: 底部出口 → 左侧车道 x=20 → 机盘行左侧进入, 避开 q2/q3
    p.add_edge(q1b, a_board, "是", "bottom", "left",
               points=[(20, 525), (20, 782)])
    # 否 → 处理完成: 底部出口下行到 y=530 再右行进终态, 避开 q1/中间节点
    p.add_edge(q1b, end_ok, "否", "bottom", "left", points=[(170, 530)])
    # 更换光模块 → 更换机盘 (仍存在)
    p.add_edge(a_mod, q2, "", "bottom", "top")
    p.add_edge(q2, a_board, "是", "bottom", "top")
    # 否 → 处理完成: 右出口 → 车道下行 → 终态左缘 0.75 错位入点 (防与 q1b/q3 汇聚)
    p.add_edge(q2, end_ok, "否", "right", "left",
               anchors="exitX=1;exitY=0.5;entryX=0;entryY=0.75;",
               points=[(CX + 120, 685), (CX + 120, 545)])
    # 更换机盘后
    p.add_edge(a_board, q3, "", "bottom", "top")
    p.add_edge(q3, end_b, "是", "left", "right")
    # 否 → 处理完成: 右出口 → 车道下行 → 终态左缘 0.9 错位入点 (旧版 entryX=1 直穿终态内部)
    p.add_edge(q3, end_ok, "否", "right", "left",
               anchors="exitX=1;exitY=0.5;entryX=0;entryY=0.9;",
               points=[(CX + 160, 880), (CX + 160, 554)])
    p.add_note(f"来源: FonsWeaver 780 手册 | {meta.get('source') or ''} | SOP: {meta['sop_id'][:60]}",
               CX-330, 950, 560, 20)
    return p, page_key(code)


SPECIAL_PAGES = {
    "OTRX_ABSENT": build_otrx_absent_special,
}


def STYLE_HIGH_RISK_CHK(st):
    """红框判定: 优先 JSON risk (SOP 高危标注, 三方一致), 文本兜底换 high_risk_hit。

    2026-08-28: detect_high_risk 裸关键词曾被「请参考保护倒换触发条件」类纯引用
    文本误命中 (BACKUP_FAULT 4-C 查看步被标红, 与 SOP 8.3「无高危操作」矛盾);
    high_risk_hit 含 参考/检查语境剥离, 与 fw_sop_gen/sop_audit 同源。"""
    from flowlib import STYLE_ACTION, STYLE_HIGH_RISK, high_risk_hit
    txt = " ".join(str(a) for a in (st.get("actions") or [])) + " " + st.get("title", "")
    if st.get("risk") or high_risk_hit(txt):
        return STYLE_HIGH_RISK
    return STYLE_ACTION


# 对齐 OTN 告警索引-字母序: 9 列 / 字母分组彩色标题条 / 自适应高度 / 导航行
ALPHA_COL_X = [20, 245, 470, 695, 920, 1145, 1370, 1595, 1820]
ALPHA_MAX_PART = 10
IDX_HDR = "rounded=0;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;fontSize=12;fontStyle=1;fontColor=#1e4e79;"
IDX_NODE_W, IDX_HDR_H, IDX_NODE_H = 215, 30, 46


def _split_parts(groups, max_part):
    """字母组超过 max_part 条拆为 1/N 连续列 (保序)。"""
    parts = []
    for label, items in groups:
        if len(items) <= max_part:
            parts.append((label, items))
        else:
            n = (len(items) + max_part - 1) // max_part
            size = (len(items) + n - 1) // n
            for k in range(n):
                chunk = items[k * size:(k + 1) * size]
                parts.append((f"{label} {k + 1}/{n}" if k else label, chunk))
    return parts


def _layout_alpha_columns(p, parts, codes_cn, y_start=150):
    """9 列均分放置分组头+节点 (对齐 OTN _layout_columns)。"""
    by_key = {k: (code, cn) for code, cn, k in codes_cn}
    ncol = len(ALPHA_COL_X)
    cols = [[] for _ in range(ncol)]
    for i, (label, items) in enumerate(parts):
        cols[i % ncol].append((label, items))
    for ci, groups in enumerate(cols):
        x, y = ALPHA_COL_X[ci], y_start
        for label, items in groups:
            p.add_node(label, IDX_HDR, x, y, IDX_NODE_W, IDX_HDR_H)
            y += IDX_HDR_H + 6
            for code, key in items:
                cn = by_key.get(key, ("", ""))[1]
                text = f"{code} 告警" + (f"\n（{cn[:10]}）" if cn and "未给" not in cn else "")
                p.add_node(text, STYLE_JUMP, x, y, IDX_NODE_W,
                           IDX_NODE_H + (18 if cn else 0), link=f"page_{key}")
                y += IDX_NODE_H + (18 if cn else 0) + 6
            y += 14


def gen_index_pages(codes_cn):
    """说明页 + 字母序索引页 (对齐 OTN 索引页布局)。"""
    pages = []
    # 说明页
    flowlib.PAGE_IDS["fw_readme"] = "page_fw_readme"
    flowlib.PAGE_NAMES["fw_readme"] = "FW 使用说明"
    p0 = Page("fw_readme")
    p0.add_title("FonsWeaver 780 告警处理流程图集")
    p0.add_note("来源: FonsWeaver 780 系列《告警与性能参考》(780CD-A02 / 780CDE-A02 / 780B-C 三手册并集)。",
                120, 90, 640, 20)
    p0.add_note("每告警一页 FW-{代码}-主流程: 垂直主链=手册处理步骤顺序; 含回检步骤后接「告警消除?」菱形,",
                120, 118, 640, 20)
    p0.add_note("消除→右侧「处理完成」, 仍存在→下一步; 全部排查完仍存在→「升级兜底」。高危操作红框。",
                120, 146, 640, 20)
    p0.add_note("配套: SOP 在 06-告警处理流程SOP/; 网页向导 python3 tools/sop_web.py (同名告警可选 OTN/FW 型号)。",
                120, 174, 640, 20)
    p0.add_node("进入 FW 告警索引-字母序 →", STYLE_JUMP, 120, 220, 260, 40,
                link="page_fw_index")
    pages.append((p0, "fw_readme"))
    # 字母序索引 (对齐 OTN: 标题/说明/导航行/9 列分组)
    flowlib.PAGE_IDS["fw_index"] = "page_fw_index"
    flowlib.PAGE_NAMES["fw_index"] = "FW 告警索引-字母序"
    p1 = Page("fw_index")
    p1.add_title("FonsWeaver 告警处理流程图集 (按字母顺序)", x=300, y=12, w=660)
    p1.add_note("全部告警按告警代码字母序排列。点击节点进入对应流程。"
                "告警较多的字母组拆为 1/2、1/3 连续列, 按列号顺序阅读。",
                x=130, y=52, w=860, h=22)
    # 导航行 (对齐 OTN 位置 y=90; FW 无分层/场景入口, 用使用说明/索引互链)
    p1.add_node("← FW 使用说明", STYLE_JUMP, 20, 90, 190, 40, link="page_fw_readme")
    p1.add_node("FW 告警索引-字母序", STYLE_JUMP, 230, 90, 190, 40, link="page_fw_index")
    # 字母分组 (A-Z + 其他), 排序同 OTN (首 token ASCII 自然序)
    sorted_items = sorted(codes_cn, key=lambda x: x[0].lower())
    groups, order = {}, []
    for code, cn, key in sorted_items:
        ch = code[0].upper() if code and code[0].isascii() and code[0].isalpha() else "其他"
        groups.setdefault(ch, []).append((code, key))
        if ch not in order:
            order.append(ch)
    parts = _split_parts([(ch, groups[ch]) for ch in order], ALPHA_MAX_PART)
    _layout_alpha_columns(p1, parts, codes_cn)
    pages.append((p1, "fw_index"))
    return pages


def main():
    files = sorted(_GRAPH.glob("SOP-*.json"))
    # 注入 PAGE_IDS/PAGE_NAMES (Page 构造依赖)
    pages = []
    codes_cn = []
    for f in files:
        g = json.loads(f.read_text(encoding="utf-8"))
        code = g["meta"]["alarms"][0] if g["meta"]["alarms"] else g["meta"]["sop_id"]
        key = page_key(code)
        flowlib.PAGE_IDS[key] = f"page_{key}"
        m = re.search(r"[（(]([^）)]+)[）)]", g["meta"].get("title", ""))
        flowlib.PAGE_NAMES[key] = f"FW-{code}-主流程"
        codes_cn.append((code, m.group(1) if m else "", key))
    nav = gen_index_pages(codes_cn)
    pages.extend(nav)

    mx = ET.Element("mxfile")
    mx.set("host", "Electron")
    mx.set("modified", "2026-08-15T00:00:00.000Z")
    mx.set("version", "26.0.0")
    mx.set("pages", str(len(files) + len(nav)))
    order = ["fw_readme", "fw_index"] + [page_key(c) for c, _, _ in
                                         sorted(codes_cn, key=lambda x: x[0].lower())]
    by_key = {}
    for f in files:
        g = json.loads(f.read_text(encoding="utf-8"))
        code = g["meta"]["alarms"][0] if g["meta"]["alarms"] else g["meta"]["sop_id"]
        p, key = gen_alarm_page(g)
        by_key[key] = p
    for p0, key in nav:
        by_key[key] = p0
    for key in order:
        p = by_key[key]
        d = ET.SubElement(mx, "diagram")
        d.set("id", flowlib.PAGE_IDS[key])
        d.set("name", flowlib.PAGE_NAMES[key])
        gm = ET.SubElement(d, "mxGraphModel")
        gm.set("dx", "1422"); gm.set("dy", "762"); gm.set("grid", "1")
        gm.set("gridSize", "10"); gm.set("guides", "1"); gm.set("tooltips", "1")
        gm.set("connect", "1"); gm.set("arrows", "1"); gm.set("fold", "1")
        gm.set("page", "1"); gm.set("pageScale", "1")
        gm.set("pageWidth", "1169"); gm.set("pageHeight", "827")
        gm.set("math", "0"); gm.set("shadow", "0")
        root = ET.SubElement(gm, "root")
        r1 = ET.SubElement(root, "mxCell"); r1.set("id", "0")
        r2 = ET.SubElement(root, "mxCell"); r2.set("id", "1"); r2.set("parent", "0")
        for c in p.cells:
            root.append(c)
    ET.indent(mx, space="  ")
    _OUT.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(mx).write(_OUT, encoding="utf-8", xml_declaration=True)
    print(f"生成: {_OUT.name} | 页面 {len(order)} (说明+索引+{len(files)} 告警)")


if __name__ == "__main__":
    main()
