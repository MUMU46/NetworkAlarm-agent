#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_diagnose.py — 多告警根因诊断入口 (方案 C 最小可用形态)。

输入一组告警 (逗号/空格分隔) → 抑制过滤 → 伴随覆盖评分 → 候选根因排序 → 接逐步向导。

评分依据: 每份 SOP 的关联告警集 (alarm_index.json relations, 由 SOP 全文双链构建)。
规则: 若告警 g 的伴随告警大量出现在输入集中, g 大概率是根因 (如 OTU_LOF 伴随
ODU_AIS/SM_BDI/PM_BDI, 三者同现时 OTU_LOF 覆盖度=100%)。

用法: python3 sop_diagnose.py "OTU_LOF, ODU_AIS, SM_BDI, PM_BDI"
"""

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_GRAPH_DIR = _ROOT / "tools/sop_graph"

# 告警抑制关系 (来源: 00-概述/告警抑制关系.md 文本示例; 完整抑制图在 PDF 图2-1, 待补充)
SUPPRESSION = {
    # OTN B08 图 2-1 (文字提取)
    "OTRX_ABSENT": ["RLOS"],
    "RLOS": ["IOPM_HIGH", "IOPM_LOW"],
}
# FonsWeaver 780 手册第 2 章「SDH业务类告警抑制」关系图转录 (位图 OCR+人工核对, 2026-08-15)
for _src, _dsts in {
    "OTRX_ABSENT": ["LASER_TF", "LASER_CCT", "LASER_OFF", "LDTALM", "LASER_TCT",
                    "OOP_LOW", "OOP_HIGH"],
    "RLOS": ["RS_LOF"],
    "RS_LOF": ["RS_TIU", "RS_SF", "RS_LOC"],
    "RS_TIU": ["RS_TIM"],
    "RS_SF": ["RS_EXC"],
    "RS_EXC": ["RS_SD"],
    "RS_SD": ["RS_UAS_LIMIT", "RS_SES_LIMIT", "RS_ES_LIMIT", "RS_BBE_LIMIT"],
    "RS_LOC": ["MS_AIS"],
    "MS_AIS": ["MS_RDI", "MS_UAS_LIMIT", "MS_SES_LIMIT", "MS_ES_LIMIT", "MS_BBE_LIMIT",
               "MS_EXC", "AU_LOP"],
    "MS_EXC": ["MS_SD"],
    "AU_LOP": ["AU_AIS"],
    "AU_AIS": ["HP_RDI", "HP_SLM", "HP_TIU", "HP_PLM", "AU_PPJE", "AU_NPJE",
               "HP_BBE_LIMIT", "HP_UAS_LIMIT", "HP_ES_LIMIT", "HP_SD", "HP_EXC",
               "HP_UNEQ", "TU_LOM"],
    "TU_LOM": ["TU_LOP", "TU_AIS", "LP_EXC"],
    "TU_LOP": ["LP_TIM", "LP_RDI", "LP_PLMI", "LP_SLM", "LP_UNEQ"],
    "LP_EXC": ["LP_UAS_LIMIT", "LP_SES_LIMIT", "LP_ES_LIMIT", "LP_BBE_LIMIT"],
    "LP_BBE_LIMIT": ["LP_SD"],
}.items():
    _cur = SUPPRESSION.setdefault(_src, [])
    for _d in _dsts:
        if _d not in _cur:
            _cur.append(_d)

# 信号流层次顺序 (上游→下游) [运维补充: 依据「误码/性能劣化排查-总入口」分层定位
# FEC→SM→PM/TCMi→SDH→客户/包 的顺序组织, 用于分层视图与上游先验]
LAYER_PRIOR = [
    "RLOS", "IOP", "OSC", "OTP", "OSNR", "OCH", "EYESAFE", "ILS",   # 光层/物理层
    "FEC",                                                          # 纠错层(最接近线路)
    "OTU_", "SM_",                                                  # OTUk 帧/段层
    "ODU",                                                          # ODUk 层
    "PM_", "TCMi",                                                  # PM/TCMi 段层
    "FLEXO", "OSU",                                                 # FlexO/OSU 层
    "RS_", "MS_", "AU_", "TU_", "VC_",                              # SDH 段层
    "ETH", "GFP", "PCS", "PKT", "LINK", "LOC_", "VP_", "SF", "SD", "FAR",  # 客户/包/以太网层
]


# FonsWeaver 780 补充层 → 锚点前缀 (取锚点 rank, 不改 LAYER_PRIOR 顺序, OTN 评分不受影响)
# 依据: FW 手册第 3 章「SDH 告警包括 RS 层、MS 层、HP/AU 层、LP 层以及保护的告警」
FW_LAYER_ANCHOR = {
    "HP_": "AU_",     # HP/AU 高阶通道层
    "LP_": "TU_",     # LP 低阶通道层
    "E1_": "ETH",     # PDH E1 支路接入 → 客户/接入层
    "RPR_": "ETH",    # 以太网环 → 客户/包层
}

# CiTRANS 600 补充层 → 锚点前缀 (2026-08-27 三库接入; 依据 D05 第2章「告警定位」
# SDH/MPLS-TP(VP/VC/LSP-PW)/MTN/风扇 分节 与第6章代码家族分布; 仅锚点映射, 不动 OTN 序)
CT_LAYER_ANCHOR = {
    "MTN_": "ODU",      # MTN(SPN 切片通道)层 → 邻近 ODU 传送层
    "GID_MISMATCH": "ODU",
    "RING_": "ETH",     # 环网保护(以太网环) → 客户/包层
    # CES/CSES/CONTEXT → ETH (客户/接入层): 锚点值必须是 LAYER_PRIOR 条目——
    # 曾误写 "E1_"/"APS" (二者非 LAYER_PRIOR 成员), 搜索 CONTEXT_PACKET_LOS 等即
    # layer_rank 抛 ValueError → Web /api/analyze 500 (2026-08-29 修复)
    "CES": "ETH",       # CES 电路仿真 → E1/PDH 客户接入 (对齐 FW E1_ 锚点)
    "CSES": "ETH",
    "CONTEXT": "ETH",   # 仿真业务上下文(建链) → 接入侧
    "ISIS": "VP_",      # 路由 / SPN 控制面 → 包层
    "BGP": "VP_", "BFD": "VP_", "OSPF": "VP_", "VRRP": "VP_",
    "ECMP": "VP_", "L3_": "VP_", "PCC": "VP_", "SR_": "VP_", "SID_": "VP_",
    "WRAPPING": "ETH",  # Wrapping 环保护(以太网环 G.8132) → 客户/包层 (对齐 RING_)
}

# CiTRANS R800 补充层 → 锚点前缀 (2026-08-28 四库接入; 依据 A02 第1章分类列表与
# 代码家族分布; FLEXE 为 FlexE 客户层, 仅锚点映射, 不动 OTN 序; 1.5 抑制关系为位图
# 不转录 SUPPRESSION, 见 docs/CiTRANSR800手册研究-适配评估.md §5)
R800_LAYER_ANCHOR = {
    "FLEXE": "PCS",     # FlexE 客户/日历层 → 以太网物理编码层
    "EFM": "ETH",       # EFM OAM → 客户/以太网层
    "LACP": "ETH",      # 链路聚合控制 → 客户/以太网层
    "V4_": "VP_",       # IPv4/IPv6 控制面 (ARP/NDP/路由) → 包层
    "V6_": "VP_",
    "MCC": "OSC",       # 管理通信 (MCC/ECC) → 管控开销邻近层
}

# 锚点门禁: 锚点表的 value 必须是 LAYER_PRIOR 条目, 违者 import 即报——
# 否则 layer_rank 在搜索该层告警时才抛 ValueError (Web 侧 INTERNAL_ERROR, 2026-08-29)
for _tbl_name, _tbl in (("FW", FW_LAYER_ANCHOR), ("CT", CT_LAYER_ANCHOR),
                        ("R800", R800_LAYER_ANCHOR)):
    for _p, _anchor in _tbl.items():
        if _anchor not in LAYER_PRIOR:
            raise ValueError(
                f"{_tbl_name}_LAYER_ANCHOR[{_p!r}] 锚点 {_anchor!r} 不在 LAYER_PRIOR, "
                f"layer_rank 将抛 ValueError——请改锚到既有层前缀或先扩 LAYER_PRIOR")

# CiTRANS R800 补充层 → 锚点前缀 (2026-08-28 四库接入; 依据 A02 第1章分类列表与
# 代码家族分布; FLEXE 为 FlexE 客户层, 仅锚点映射, 不动 OTN 序; 1.5 抑制关系为位图
# 不转录 SUPPRESSION, 见 docs/CiTRANSR800手册研究-适配评估.md §5)
R800_LAYER_ANCHOR = {
    "FLEXE": "PCS",     # FlexE 客户/日历层 → 以太网物理编码层
    "EFM": "ETH",       # EFM OAM → 客户/以太网层
    "LACP": "ETH",      # 链路聚合控制 → 客户/以太网层
    "V4_": "VP_",       # IPv4/IPv6 控制面 (ARP/NDP/路由) → 包层
    "V6_": "VP_",
    "MCC": "OSC",       # 管理通信 (MCC/ECC) → 管控开销邻近层
}


def layer_rank(alarm):
    for i, p in enumerate(LAYER_PRIOR):
        if alarm.startswith(p):
            return i / max(1, len(LAYER_PRIOR) - 1)
    for fw_p, anchor in FW_LAYER_ANCHOR.items():   # FW 补充层 (锚点 rank)
        if alarm.startswith(fw_p):
            i = LAYER_PRIOR.index(anchor)
            return i / max(1, len(LAYER_PRIOR) - 1)
    for ct_p, anchor in CT_LAYER_ANCHOR.items():   # CT600 补充层 (锚点 rank)
        if alarm.startswith(ct_p):
            i = LAYER_PRIOR.index(anchor)
            return i / max(1, len(LAYER_PRIOR) - 1)
    for r800_p, anchor in R800_LAYER_ANCHOR.items():   # R800 补充层 (锚点 rank)
        if alarm.startswith(r800_p):
            i = LAYER_PRIOR.index(anchor)
            return i / max(1, len(LAYER_PRIOR) - 1)
    return 0.5  # 无层归属(设备/其他): 中性


def load_index():
    return json.loads((_GRAPH_DIR / "alarm_index.json").read_text(encoding="utf-8"))


def normalize_alarm(index, a):
    """告警名/笔记名/斜杠名 → 标准键。
    精确键优先, 横杠归一 (OTU-LOF→OTU_LOF); 去下划线宽松匹配只在**唯一**命中时
    采用 —— LOOP_L/LOOPL 去下划线共键, 旧版首个命中曾把 LOOP_L 静默吞成 LOOPL
    (2026-09-04 工单匹配会话教训), 多义时返回原词交上层提示。"""
    a = index.get("notes", {}).get(a, a)
    a = a.strip().replace("-", "_")
    relations = index.get("relations", {})
    if a in relations:
        return a
    an = a.upper().replace("_", "")
    cands = [key for key in relations if key.upper().replace("_", "") == an]
    if len(cands) == 1:
        return cands[0]
    for part in a.split("/"):
        pn = part.strip().upper().replace("_", "")
        if not pn:
            continue
        pcands = [key for key in relations if key.upper().replace("_", "") == pn]
        if len(pcands) == 1:
            return pcands[0]
    return a


def norm(a):
    return a.upper().replace("_", "")


def match_fingerprints(fp_data, alarms):
    """输入告警组 vs 29 条组合指纹: 返回 (exact, partial)。
    exact = 指纹覆盖了输入全集(精确组合命中); partial = 部分命中(按命中数降序)。"""
    exact, partial = [], []
    for e in fp_data["entries"]:
        fp_set = {norm(t) for t in e["cust"] + e["trib"] + e["line"]}
        hit = sorted(a for a in alarms if norm(a) in fp_set)
        if not hit:
            continue
        row = {"biz": e["biz"], "hits": hit, "fix": e["fix"], "pages": e["pages"]}
        if len(hit) == len(alarms):
            exact.append(row)
        else:
            partial.append(row)
    partial.sort(key=lambda r: -len(r["hits"]))
    return exact, partial


def diagnose(index, alarms):
    """返回 (suppressed, scored) — scored 按得分降序。"""
    active = list(alarms)
    suppressed = []
    for src, dsts in SUPPRESSION.items():
        if src in active:
            for d in dsts:
                if d in active:
                    suppressed.append((d, src))
                    active.remove(d)
    relations = index.get("relations", {})
    scored = []
    for a in active:
        rel = relations.get(a)
        if not rel:
            scored.append({"alarm": a, "sop": None, "hits": [], "score": 0.0,
                           "n_related": 0, "note": "无关联数据（未做 SOP 或族合并页成员）"})
            continue
        related = set(rel["related"])
        hits = sorted(x for x in related if x in alarms)  # 含被抑制的伴随 (仍是证据)
        coverage = len(hits) / max(1, len(related))
        # 伴随覆盖为主 + 上游层先验 + 关联集大小 (上游告警倾向引发一串伴随)
        lr = layer_rank(a)
        score = coverage * 0.7 + (1 - lr) * 0.15 + min(len(related), 12) / 12 * 0.15
        scored.append({"alarm": a, "sop": rel["sop"], "hits": hits, "score": round(score, 3),
                       "n_related": len(related), "note": "",
                       "parts": {"coverage": round(coverage * 0.7, 3),
                                 "layer": round((1 - lr) * 0.15, 3),
                                 "size": round(min(len(related), 12) / 12 * 0.15, 3)}})
    scored.sort(key=lambda x: -x["score"])
    return suppressed, scored


def parse_alarms(raw):
    return [a.strip() for a in raw.replace("，", ",").replace("、", ",").replace(" ", ",").split(",") if a.strip()]


def print_diagnosis(index, alarms, out=print):
    """诊断输出 (薄壳: 委托 sop_api.diagnosis_text, 保持本模块可直接运行)。"""
    from sop_api import diagnose as api_diagnose, diagnosis_text
    result = api_diagnose(alarms)
    out(diagnosis_text(result))
    suppressed = [(s["alarm"], s["by"]) for s in result["suppressed"]]
    scored = result["candidates"]
    return suppressed, scored


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    index = load_index()
    alarms = [normalize_alarm(index, a) for a in parse_alarms(sys.argv[1])]
    _, scored = print_diagnosis(index, alarms)

    if not scored or all(not r["sop"] for r in scored):
        print("\n无可进向导的候选（输入告警均无 SOP 步骤图）。")
        return

    # 接向导
    from sop_wizard import load_sop, Wizard, finish
    while True:
        c = input("\n选择候选编号进入向导（直接回车=第1名, q 退出）> ").strip().lower()
        if c == "q":
            return
        idx = 1 if not c else (int(c) if c.isdigit() and 1 <= int(c) <= len(scored) else 0)
        if not idx:
            print("  无效选择")
            continue
        r = scored[idx - 1]
        if not r["sop"]:
            print("  该告警无 SOP 步骤图")
            continue
        g = load_sop(r["sop"])
        trace = []
        w = Wizard(g, trace, index)
        term = w.run()
        finish(g, term, trace)
        print("\n——— 诊断结束 ———")
        return


if __name__ == "__main__":
    main()
