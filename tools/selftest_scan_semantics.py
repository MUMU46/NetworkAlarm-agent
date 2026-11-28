#!/usr/bin/env python3
"""
selftest_scan_semantics.py — 走查产物语义扫描 (2026-08-27)。

输入: selftest_walk.py 的 <tag>_views.jsonl + <tag>_edges.jsonl
输出: docs/selftest-walk-<TAG>.md 问题分级样例 + /tmp/selftest_walk/<tag>_issues.json

判定口径 (防编造红线前提):
  A1 空动作卡      步骤卡 actions 全为空壳 却挂非终态选项 —— 选完不知道该做什么
  A2 裸结果确认     选项文本只有极性/结果词 但指向的下游卡同为空壳 (A1×边 配对)
  A3 动作缺失分支   kind=action 的「执行→回检」分支, 其 action 文本不含任何操作动词
  INFO-C 默认判断标准模板计数;  INFO-D 占位条件计数 (已按操作内容执行/继续)
判定只做「结构上缺信息」检测, 是否忠实原文交人工/子代理复核。
"""

import json
import re
import sys
from pathlib import Path

WALK = Path("/tmp/selftest_walk")
_VERB = ("更换", "拔插", "插拔", "清洁", "复位", "重启", "检查", "测试", "切换", "修改",
         "设置", "环回", "自环", "紧固", "处理", "排除", "观察", "确认", "联系", "记录",
         "恢复", "插入", "替换", "调整", "清除", "倒换", "配置", "清洗", "吹尘", "除尘",
         "查看", "查询", "核对", "测量", "分析", "定位", "等待", "整改", "加固", "巡检",
         # 2026-08-28 子代理裁决补词: 计算类工程动作 / 导航与回检类路由动词
         "计算", "补偿", "回检", "进入")
_NOOP_TXT = re.compile(r"\[运维补充\]|`[^`]*`")


def strip_marks(t):
    return _NOOP_TXT.sub("", t or "").strip()


def has_verb(text):
    return any(v in text for v in _VERB)


def scan_tag(tag):
    views_file = WALK / f"{tag}_views.jsonl"
    if not views_file.exists():
        return None
    by_sk = {}
    for ln in views_file.read_text(encoding="utf-8").split("\n"):
        if not ln.strip():
            continue
        v = json.loads(ln)
        by_sk[v["sk"]] = v

    def card_has_content(sk):
        """卡片是否有实质性操作内容 (actions 任一行 ≥4 字符即算, 编号行合并前的原文保留)"""
        v = by_sk.get(sk)
        if not v:
            return False          # 目标不在走查视图集 = 终态前离场, 视作有内容兜底
        acts = [a for a in ((v.get("step") or {}).get("actions") or [])
                if len(strip_marks(a)) >= 4]
        return bool(acts)
    issues_a1, issues_a2, issues_a3 = [], [], []
    info_c = info_d = 0
    for sk, v in by_sk.items():
        step = v.get("step") or {}
        opts = v.get("options") or []
        nonterm = [o for o in opts if o.get("kind") != "term"]
        body = "".join(strip_marks(a) for a in (step.get("actions") or []))
        # 2026-08-27: 步骤级表格 (告警→操作映射) 与非空判断标准都算实质内容 ——
        # 后者是分流判定步 (criteria+goto 语义完整), 不是「操作不明」缺陷
        body += "".join(strip_marks(c) for tb in (step.get("tables") or [])
                        for row in tb for c in row if isinstance(c, str))
        crit_body = "".join(strip_marks(c) for c in (step.get("criteria") or []))
        if not body and not crit_body and nonterm:
            issues_a1.append({"sk": sk, "alarm": v.get("alarm"), "sop": v["sop"],
                              "title": (step.get("title") or "")[:40],
                              "options": [(o.get("kind"), o.get("label", "")[:36]) for o in opts]})
        crit = " ".join(step.get("criteria") or [])
        if crit.startswith("该步执行后按操作内容原文条件判断"):
            info_c += 1
        for o in opts:
            lbl = o.get("label", "")
            cond = o.get("cond", "")
            if strip_marks(cond) in ("已按操作内容执行", "继续"):
                info_d += 1
            if o.get("kind") == "action":
                act = o.get("action") or lbl
                if not has_verb(strip_marks(act)) and ("仍存在" in act or "未消" in act):
                    issues_a3.append({"sk": sk, "alarm": v.get("alarm"), "sop": v["sop"],
                                      "label": lbl[:48], "action": act[:80]})
    # A2 需要边表: 裸极性 edge + 目标卡为 A1 空壳
    edges_f = WALK / f"{tag}_edges.jsonl"
    a1_keys = {i["sk"] for i in issues_a1}
    bare = re.compile(r"^(已消除|未消除|未消失|已消失|仍存在|已恢复|正常|异常|不正常|是|否|已按操作内容执行|继续|完成|未恢复)[:：]?$")
    for ln in edges_f.read_text(encoding="utf-8").split("\n"):
        if not ln.strip():
            continue
        e = json.loads(ln)
        opt = e.get("opt") or {}
        cond = strip_marks(opt.get("cond", ""))
        to_st = e.get("to_state")
        if e.get("terminal"):
            continue
        if bare.fullmatch(cond) and to_st in a1_keys:
            issues_a2.append({"from": e["from"], "idx": e.get("idx"),
                              "cond": cond, "to": to_st,
                              "to_title": ((by_sk.get(to_st) or {}).get("step") or {}).get("title", "")[:40],
                              "alarm": e.get("alarms")})

    out = {"tag": tag,
           "cards_total": len(by_sk),
           "A1_empty_action_cards": {"count": len(issues_a1), "samples": issues_a1[:25]},
           "A2_bare_choice_to_empty": {"count": len(issues_a2), "samples": issues_a2[:25]},
           "A3_action_branch_missing_verb": {"count": len(issues_a3), "samples": issues_a3[:25]},
           "INFO_C_default_criteria_count": info_c,
           "INFO_D_placeholder_cond_count": info_d}
    (WALK / f"{tag}_issues.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main():
    args = [a for a in sys.argv[1:]]
    walk_dir = None
    if args and args[0] == "--dir":
        walk_dir, args = args[1], args[2:]
    if walk_dir:
        global WALK
        WALK = Path(walk_dir)
    result = {}
    for tag in args or ["OTN", "FW", "CT"]:
        r = scan_tag(tag.upper())
        if r:
            result[tag] = r
            print(f"[{tag}] 卡片 {r['cards_total']} | A1空动作卡 {r['A1_empty_action_cards']['count']}"
                  f" | A2裸确认→空壳 {r['A2_bare_choice_to_empty']['count']}"
                  f" | A3无动词action分支 {r['A3_action_branch_missing_verb']['count']}"
                  f" | 默认criteria {r['INFO_C_default_criteria_count']}"
                  f" | 占位cond {r['INFO_D_placeholder_cond_count']}")
    return result


if __name__ == "__main__":
    main()
