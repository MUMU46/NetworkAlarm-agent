#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sop_audit.py — Web 入口驱动的全分支遍历审查 (只读)。

以网页入口链路为执行器 (sop_api 四接口, 与页面渲染同源), 对全部告警的每个
分支选项做全路径遍历, 逐路径验证流程合理性:
  ERROR  死路 / 无出口环 / 意外升级 / 渲染契约缺失 / 路径超限
  WARN   终态语义矛盾 / 高危标记遗漏 / 升级出口遗漏
  INFO   路径数与终态分布统计

用法:
  python3 tools/sop_audit.py            # HTTP 模式: 自动起 sop_web.py 驱动
  python3 tools/sop_audit.py --direct   # 直驱 sop_api (快速回归/CI)
  python3 tools/sop_audit.py --only ERROR
输出: console 分级摘要 + tools/sop_graph/audit_report.json
"""

import argparse
import json
import random
import re
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_TOOLS = _ROOT / "tools"
_GRAPH = _TOOLS / "sop_graph"
sys.path.insert(0, str(_TOOLS))

TERMINALS = ("END_OK", "VERIFY", "END_ESCALATE", "SECTION5", "END_NOP", "ABORTED")
RENDER_KEYS = ("id", "title", "position", "risk", "source", "escalate", "actions", "criteria")
STEP_LIMIT = 200          # 单路径步数上限

# 高危判定单一来源: 统一引用 flowlib.high_risk_hit (2026-08-21 三处词表合一; 原本地
# 6 词与 flowlib 规则表/fw_sop_gen 互有缺失)。含引用剥离(引号内命令名/可插拔形容词),
# 与 _strip_conditional (条件从句剥离) 叠加。
from flowlib import high_risk_hit
ESCALATE_KW = ("售后", "升级", "联系烽火")
# 软件升级类「升级」是网管操作不是升级兜底 (与 fw_sop_gen._escalate_kw_hit 同口径)
_SW_UPGRADE_RE = re.compile(r"[软固]件包?升级|版本升级|升级确认|升级操作|升级包")


def _SW_UPGRADE_ONLY(acts):
    stripped = _SW_UPGRADE_RE.sub("", re.sub(r"\s+", "", acts))
    return not any(k in stripped for k in ESCALATE_KW)


# ============================================================
# 驱动层: HTTP (网页链路) / Direct (同一引擎)
# ============================================================
class Driver:
    def wizard_new(self, alarm, choice):
        raise NotImplementedError

    def wizard_answer(self, sid, choice):
        raise NotImplementedError


class HTTPDriver(Driver):
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"

    def _post(self, path, body):
        req = urllib.request.Request(self.base + path,
                                     json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8"))

    def wizard_new(self, alarm, choice):
        return self._post("/api/wizard/new", {"alarm": alarm, "choice": choice})

    def wizard_answer(self, sid, choice):
        return self._post("/api/wizard/answer", {"session_id": sid, "choice": choice})


class DirectDriver(Driver):
    def __init__(self):
        import sop_api
        self.api = sop_api

    def wizard_new(self, alarm, choice):
        return self.api.wizard_new(alarm, choice)

    def wizard_answer(self, sid, choice):
        return self.api.wizard_answer(sid, choice)


# ============================================================
# 遍历: 选择序列枚举 + 每路径重放 (会话单路径有状态, 不可在会话内回溯;
# 路由确定性 → 重放必达, 同状态子树只展开一次)
# choices 元素: ("opt", 1..N) 选项编号 / ("ask", bool) 动作回检结果
# ============================================================
class Audit:
    def __init__(self, driver):
        self.drv = driver
        self.report = {}

    def _add(self, sop_id, level, type_, detail):
        self.report.setdefault(sop_id, {"errors": [], "warns": [], "infos": []})
        entry = {"type": type_, "detail": detail}
        if entry not in self.report[sop_id][level + "s"]:
            self.report[sop_id][level + "s"].append(entry)

    def _replay(self, alarm, sop_id, choices):
        """按选择序列重放: wizard_new + 逐 answer。返回 (r, labels, last_step_id)。"""
        r = self.drv.wizard_new(alarm, None)
        if "choices" in r:
            for i, c in enumerate(r["choices"], 1):
                if c["sop_id"] == sop_id:
                    r = self.drv.wizard_new(alarm, i)
                    break
        if "error" in r:
            return r, [], None
        labels, last = [], None
        for c in choices:
            if r.get("terminal"):
                break
            pk = r.get("peek") or {}
            if pk.get("step"):
                last = pk["step"].get("id")
            if pk.get("ask"):
                labels.append("回检:" + ("已消除" if c[1] else "仍存在"))
                r = self.drv.wizard_answer(r["session_id"], {"action_clear": c[1]})
            else:
                i = c[1]
                opts = pk.get("options") or []
                labels.append(opts[i - 1]["label"] if 0 < i <= len(opts) else f"opt{i}")
                r = self.drv.wizard_answer(r["session_id"], str(i))
        pk = r.get("peek") or {}
        if pk.get("step"):
            last = pk["step"].get("id")
        return r, labels, last

    def audit_sop(self, sop_id, entry_alarm):
        stats = {"paths": 0, "terms": Counter(), "cycles": 0}
        visited = set()   # 全局剪枝: 状态首次展开后, 同状态子树不再重复枚举
        stack = [((), frozenset())]   # (choices, path_states 环检测)
        while stack:
            choices, path_states = stack.pop()
            if len(choices) >= STEP_LIMIT:
                self._add(sop_id, "error", "path_overflow",
                          f"选择序列超过 {STEP_LIMIT} 步未达终态 @ {choices[-8:]}")
                continue
            r, labels, last = self._replay(entry_alarm, sop_id, choices)
            if "error" in r:
                self._add(sop_id, "error", "answer_error",
                          f"{r['error']} @ 序列 {choices[-6:]}")
                continue
            pk = r.get("peek") or {}
            if r.get("terminal"):
                self._term(sop_id, r, labels, last, stats)
                continue
            if pk.get("ask"):
                # 动作回检: 不推进状态, 两个分支 (回检必推进或终止, 无环风险)
                for clear in (True, False):
                    stack.append((choices + (("ask", clear),), path_states))
                continue
            st = pk.get("step") or {}
            sk = st.get("id") if st else last
            opts = pk.get("options") or []
            if not opts:
                self._add(sop_id, "error", "dead_end",
                          f"步骤 {sk} 无选项且无终态 @ 序列 {choices[-8:]}")
                continue
            if sk in path_states:
                stats["cycles"] += 1
                continue
            if sk in visited:
                continue
            if st:  # 渲染契约: 页面渲染所需字段必须齐全
                missing = [k for k in RENDER_KEYS if k not in st]
                if missing:
                    self._add(sop_id, "error", "render_contract",
                              f"peek.step 缺字段 {missing} @ {st.get('id')}")
            visited.add(sk)
            new_states = path_states | {sk}
            for i, _ in enumerate(opts, 1):
                stack.append((choices + (("opt", i),), new_states))
        self.report.setdefault(sop_id, {"errors": [], "warns": [], "infos": []})
        self.report[sop_id]["infos"] = [{
            "paths": stats["paths"], "terms": dict(stats["terms"]),
            "cycles": stats["cycles"], "states": len(visited)}]

    def _term(self, sop_id, r, labels, last, stats):
        term = r["terminal"]
        stats["paths"] += 1
        stats["terms"][term] += 1
        last_opt = labels[-1] if labels else ""
        if term == "END_ESCALATE" and not last_opt.startswith("回检:") \
                and "完成，继续下一步" not in last_opt \
                and not any(k in last_opt for k in ESCALATE_KW):
            # 回检:仍存在 / 完成下一步(末尾无分支步骤) 的升级降级是引擎第7节兜底语义, 放行;
            # 其余非显式升级路径到达升级兜底 → 疑似数据缺口/未知id顺延
            self._add(sop_id, "error", "unexpected_escalate",
                      f"非显式升级选项到达升级兜底: {last_opt[:60]} @ {last}")
        if term == "END_OK" and any(k in last_opt for k in ("仍存在", "未消除", "无法")):
            self._add(sop_id, "warn", "term_semantics",
                      f"条件含'仍存在/未消除'却到达 END_OK: {last_opt[:60]} @ {last}")


# ============================================================
# 语义启发 (静态, 遍历之外)
# ============================================================
_COND_RE = [re.compile(r"若[^。；]*?(?:则|，)[^。；]*"),   # 若…则更换 (备选)
            re.compile(r"如果[^。；]*?(?:则|，)[^。；]*"),
            re.compile(r"必要时[^。；]*"),
            re.compile(r"参见|参照[^。；]*"),               # 引用他处处理
            re.compile(r"（更换为高危）"),
            re.compile(r"环回判定为[^。；]*"),               # 环回判定为…后, 检查 (引用环回结果)
            re.compile(r"(?:设置|取消)[^。；]*环回[^。；]*"),  # 网管环回控制命令 (非物理环回)
            re.compile(r"或更换[^。；]*"),                    # 备选: 排除故障或更换放大盘
            re.compile(r"（[^）]*环回[^）]*）"),              # 括号内环回 (步骤名/引用说明)
            re.compile(r"环回帧"),                           # PTN 环回帧配置项名
            re.compile(r"对应(?:进行)?处理[^。；]*"),         # 「对应进行处理（重新连接/更换电缆）」条件处置从句
            re.compile(r"原文步骤\d+[^。；]*"),               # 「原文步骤4 为「更换…」」引用说明, 非本步操作
            re.compile(r"异常则[^。；]*")]                    # 「异常则处理上游（维护/更换上游设备）」条件处置


def _strip_conditional(acts):
    """剥除备选/引用从句: 「若故障则更换」「必要时更换」「参见 XX 处理」等不算主操作高危。"""
    for rx in _COND_RE:
        acts = rx.sub("", acts)
    return acts


def semantic_checks(sop_id, g, audit):
    """高危/升级标记遗漏 (WARN)。基于步骤图 JSON, 不依赖遍历。
    表格行文本(子流程行兜底等)不参与关键词扫描——其出口由行机制承载。"""
    for st in g.get("steps", []):
        acts = _strip_conditional(" ".join(
            str(a) for a in (st.get("actions") or []) if not str(a).lstrip().startswith("|")))
        if not st.get("risk") and high_risk_hit(acts):
            # 注: 光缆/光纤检查类不含高危关键词, 由统一词表天然放行 (2026-08-17 FEC 4-E-2 同型场景)
            audit._add(sop_id, "warn", "risk_missing",
                       f"含高危关键词但未标 risk: {acts[:40]} @ {st['id']}")
        if not st.get("escalate") and any(k in acts for k in ESCALATE_KW):
            has_esc = any("END_ESCALATE" in (b.get("to") or []) for b in (st.get("branches") or []))
            # 「仍存在 → 进入第 7 节升级兜底」是原文描述性文本(分支已建模回检), 放行;
            # 关键词须落在句首区才视为升级步信号 (与 fw_sop_gen.is_escalate_step 同口径,
            # 2026-08-28 CT 复核: SWR 步骤2 提示块「软件升级」为倒换命令用途说明;
            # 软件升级类操作同样不是升级兜底语义)
            if (not has_esc and "第 7 节" not in acts
                    and any(k in acts[:60] for k in ESCALATE_KW)
                    and not _SW_UPGRADE_ONLY(acts)):
                audit._add(sop_id, "warn", "escalate_missing",
                           f"含升级关键词但无 END_ESCALATE 出口: {acts[:40]} @ {st['id']}")


# ============================================================
# 主流程
# ============================================================
def load_index():
    return json.loads((_GRAPH / "alarm_index.json").read_text(encoding="utf-8"))


def unique_sops(index):
    """全部 SOP (以 sops 索引为准), 每 SOP 配一个入口告警 (其 alarms 首成员)。"""
    out = []
    for sop_id in sorted(index.get("sops", {})):
        alarms = index["sops"][sop_id].get("alarms") or []
        entry = alarms[0] if alarms else None
        out.append((sop_id, entry))
    return out


def main():
    ap = argparse.ArgumentParser(description="Web 入口驱动的全分支遍历审查 (只读)")
    ap.add_argument("--direct", action="store_true", help="直驱 sop_api (默认 HTTP 起 sop_web.py)")
    ap.add_argument("--only", default=None, help="只输出指定级别 (ERROR/WARN)")
    ap.add_argument("--json", action="store_true", help="打印完整 JSON 报告")
    ap.add_argument("--sop", default=None, help="只审指定 SOP (前缀匹配, 调试用)")
    ap.add_argument("--graph-dir", default=None,
                    help="步骤图目录 (默认 tools/sop_graph; FonsWeaver 传 tools/sop_graph_fw)")
    ap.add_argument("--ci", action="store_true",
                    help="CI 模式: 不写 audit_report.json (产物含时间戳, 避免脏工作区)")
    args = ap.parse_args()
    global _GRAPH
    if args.graph_dir:
        import sop_wizard
        _GRAPH = Path(args.graph_dir)
        sop_wizard._GRAPH_DIR = _GRAPH          # 引擎读图目录 (load_index/load_sop)
        if args.direct:
            import sop_api
            sop_api._INDEX = None               # 清索引缓存, 强制重载 FW 索引

    port = random.randint(18700, 18900)
    proc = None
    if args.direct:
        drv = DirectDriver()
    else:
        proc = subprocess.Popen([sys.executable, str(_TOOLS / "sop_web.py"),
                                 "--no-open", "--port", str(port)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/meta", timeout=1):
                    break
            except Exception:
                time.sleep(0.2)
        else:
            proc.terminate()
            sys.exit("HTTP 服务启动失败")
        drv = HTTPDriver(port)

    try:
        index = load_index()
        audit = Audit(drv)
        sops = unique_sops(index)
        if args.sop:
            sops = [(s, a) for s, a in sops if s.startswith(args.sop)]
        t0 = time.time()
        for i, (sop_id, alarm) in enumerate(sops, 1):
            if alarm is None:
                audit._add(sop_id, "info", "no_entry",
                           "SOP 无告警代码(族处理页性质), 网页向导无入口, 跳过遍历")
                continue
            audit.audit_sop(sop_id, alarm)
            try:
                gf = _GRAPH / (sop_id + ".json")
                if not gf.exists():
                    import kb_registry
                    gf2 = kb_registry.graph_json_path(sop_id)   # 注册表链 OTN→FW→CT
                    if gf2 is None:
                        raise FileNotFoundError(sop_id)
                    gf = gf2
                g = json.loads(gf.read_text(encoding="utf-8"))
                semantic_checks(sop_id, g, audit)
            except FileNotFoundError:
                audit._add(sop_id, "error", "entry", "SOP JSON 不存在")
            if i % 40 == 0:
                print(f"  已审 {i}/{len(sops)} ...", file=sys.stderr)
        report = audit.report
        report["_meta"] = {"generated_at": datetime.now().isoformat(timespec="seconds"),
                           "sops": len(sops), "seconds": round(time.time() - t0, 1),
                           "mode": "direct" if args.direct else "http"}
    finally:
        if proc:
            proc.terminate()

    n_err = sum(len(v["errors"]) for k, v in report.items()
                if isinstance(v, dict) and not k.startswith("_"))
    n_warn = sum(len(v["warns"]) for k, v in report.items()
                 if isinstance(v, dict) and not k.startswith("_"))
    print(f"\n=== 全分支遍历审查完成 ({report['_meta']['mode']}, "
          f"{report['_meta']['sops']} SOP, {report['_meta']['seconds']}s) ===")
    print(f"ERROR {n_err} / WARN {n_warn}")
    level = (args.only or "ALL").upper()
    shown = 0
    for sop_id, v in sorted(report.items()):
        if not isinstance(v, dict) or sop_id.startswith("_"):
            continue
        items = v["errors"] if level in ("ERROR", "ALL") else []
        if level == "ALL":
            items = items + v["warns"]
        elif level == "WARN":
            items = v["warns"]
        if not items:
            continue
        print(f"\n[{sop_id}]")
        for e in items:
            print(f"  {e['type']}: {e.get('detail', '')}")
            shown += 1
        if shown > 300:
            print("  ... (省略, 完整见 audit_report.json)")
            break
    if not args.ci:
        (_GRAPH / "audit_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n报告已写入: {_GRAPH / 'audit_report.json'}")
    else:
        print("\n[--ci] 报告不落盘 (audit_report.json 含时间戳, 保持工作区干净)")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    sys.exit(1 if n_err else 0)


if __name__ == "__main__":
    main()
