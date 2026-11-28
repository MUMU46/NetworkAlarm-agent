# -*- coding: utf-8 -*-
"""WizardEngine 确定性路由状态机单元测试 (合成步骤图, 不依赖真实 SOP 数据)。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))

from sop_wizard import WizardEngine, step_options, finish_data, finish, lookup, TERMINALS, _xref_codes  # noqa: E402


def make_graph(steps=None, subflows=None, escalate=None, verification=None):
    return {
        "meta": {"sop_id": "SOP-TEST", "alarms": ["TEST_ALM"], "title": "测试告警",
                 "severity": "提示", "source": "[测试]", "flow_pages": []},
        "entry": {"confirm": "定位", "routing": [["位置", "判定", "去向"]], "record": ["记录1"]},
        "steps": steps or [],
        "subflows": subflows or {},
        "escalate": escalate or {"condition": "仍存在", "handoff": ["交付清单"]},
        "verification": verification or ["验证1"],
        "side_paths": "旁路排查",
    }


BASIC_STEPS = [
    {"id": "4-A", "title": "分组标题", "position": ["网管"], "risk": False,
     "source": "s", "escalate": False, "actions": [], "criteria": [], "branches": []},
    {"id": "4-A-1", "title": "检查配置", "position": ["网管"], "risk": False,
     "source": "s", "escalate": False, "actions": ["操作"], "criteria": ["观察"],
     "branches": [{"if": "消除", "to": ["END_OK"]},
                  {"if": "仍存在", "to": ["4-B"]}]},
    {"id": "4-B", "title": "顺序步", "position": ["下站"], "risk": True,
     "source": "s", "escalate": False, "actions": ["动作"], "criteria": ["回检"],
     "branches": []},
    {"id": "4-C", "title": "末步", "position": ["网管"], "risk": False,
     "source": "s", "escalate": True, "actions": [], "criteria": [], "branches": []},
]


class TestStepOptions(unittest.TestCase):
    def test_term_and_goto_and_auto_end_ok(self):
        st = BASIC_STEPS[1]
        opts = step_options(st)
        kinds = [(o["kind"], o["target"]) for o in opts]
        self.assertIn(("term", "END_OK"), kinds)
        self.assertIn(("goto", "4-B"), kinds)

    def test_escalate_step_options(self):
        opts = step_options(BASIC_STEPS[3])
        self.assertEqual(opts[0]["kind"], "term")
        self.assertEqual(opts[0]["target"], "END_ESCALATE")

    def test_chain_option(self):
        st = {"id": "4-1", "title": "t", "position": [], "risk": False, "source": "",
              "escalate": False, "actions": [], "criteria": [],
              "branches": [{"if": "仍存在", "to": ["4-B-1", "4-C"]}]}
        opts = step_options(st)
        self.assertEqual(opts[0]["target"], "4-B-1")
        self.assertEqual(opts[0]["chain"], ["4-C"])

    def test_label_strips_step_numbers(self):
        # 2026-08-21: 选项只承载答案(条件), 不暴露内部步骤号; 终态保留结果语义
        st = {"id": "4-A-1", "title": "检查配置", "position": ["网管"], "risk": False,
              "source": "s", "escalate": False, "actions": [], "criteria": [],
              "branches": [{"if": "消除", "to": ["END_OK"]},
                           {"if": "仍存在", "to": ["4-B"]},
                           {"if": "上报 ODU_AIS", "to_sop": ["SOP-ODU_AIS-ODU告警指示信号"]},
                           {"if": "光功率异常", "action": "按 IOP_LOW 处理"}]}
        opts = {o["cond"]: o for o in step_options(st)}
        g = opts["仍存在"]
        self.assertEqual(g["label"], "仍存在")                 # goto: 剥「→ 步骤 4-B」
        self.assertEqual(g["target"], "4-B")                   # 路由仍在后端
        self.assertNotIn("4-B", g["label"])
        self.assertNotIn("步骤", g["label"])
        t = opts["消除"]
        self.assertIn("处理完成", t["label"])                  # 终态: 保留结果语义
        self.assertNotIn("END_OK", t["label"])
        s = opts["上报 ODU_AIS"]
        self.assertIn("转入", s["label"])                      # 跨SOP: 保留去向告警(结果确认)
        a = opts["光功率异常"]
        self.assertEqual(a["label"], "光功率异常")             # action: 剥动作(操作内容已展示)
        self.assertNotIn("IOP_LOW", a["label"])

    def test_action_fallback_routes_to_escalate(self):
        # 2026-08-21: 动作分支回检「否」优先走原文指定去向 (OTU_LOF 4-D 类),
        # 不再盲目 next_of 顺序推进(曾把单波链误路由进多波 4-E)
        steps = [
            {"id": "4-C", "title": "本端环回", "position": ["下站"], "risk": True,
             "source": "s", "escalate": False, "actions": [], "criteria": [],
             "branches": [{"if": "告警仍存在", "action": "更换本端光模块或机盘",
                           "to": [], "to_sop": [], "fallback": ["END_ESCALATE"]}]},
            {"id": "4-D", "title": "多波分流", "position": ["网管"], "risk": False,
             "source": "s", "escalate": False, "actions": [], "criteria": [],
             "branches": []},
        ]
        g = make_graph(steps=steps)
        eng = WizardEngine(g, [], {})
        eng.answer("1")                          # 选「告警仍存在」→ action 换盘
        pk, term = eng.answer({"action_clear": False})   # 回检否 → fallback 升级
        self.assertEqual(term, "END_ESCALATE")
        self.assertIsNone(pk["step"])

    def test_action_without_fallback_uses_next(self):
        steps = [
            {"id": "4-C", "title": "对端环回", "position": ["下站"], "risk": True,
             "source": "s", "escalate": False, "actions": [], "criteria": [],
             "branches": [{"if": "告警未消失", "action": "更换对端机盘",
                           "to": [], "to_sop": [], "fallback": None}]},
            {"id": "4-D", "title": "本端环回", "position": ["下站"], "risk": True,
             "source": "s", "escalate": False, "actions": [], "criteria": [],
             "branches": []},
        ]
        g = make_graph(steps=steps)
        eng = WizardEngine(g, [], {})
        eng.answer("1")
        pk, term = eng.answer({"action_clear": False})
        self.assertIsNone(term)
        self.assertEqual(pk["step"]["id"], "4-D")   # 无 fallback → next_of 顺序推进

    def test_action_ask_names_the_action(self):
        # 2026-08-21: 回检 ask 必须点明动作 (分支动作可能不在步骤操作内容, 如 4-C「更换对端盘」)
        steps = [
            {"id": "4-C", "title": "对端环回", "position": ["下站"], "risk": True,
             "source": "s", "escalate": False, "actions": [], "criteria": [],
             "branches": [{"if": "告警未消失",
                           "action": "对端机盘故障 → 【下站】更换对端机盘的光模块和机盘（高危），执行后回检",
                           "to": [], "to_sop": [], "fallback": ["4-D"]}]},
            {"id": "4-D", "title": "本端环回", "position": ["下站"], "risk": True,
             "source": "s", "escalate": False, "actions": [], "criteria": [], "branches": []},
        ]
        g = make_graph(steps=steps)
        eng = WizardEngine(g, [], {})
        pk, _term = eng.answer("1")
        self.assertIn("更换对端机盘的光模块和机盘", pk["ask"])
        self.assertNotIn("对端机盘故障", pk["ask"])       # 原因前缀已剥离
        self.assertNotIn("下站", pk["ask"])               # 【位置】标记已剥离
        self.assertNotIn("执行后回检", pk["ask"])         # 括注尾巴已截断


class TestWizardEngineBasic(unittest.TestCase):
    def test_group_skip_and_term(self):
        g = make_graph(steps=BASIC_STEPS)
        eng = WizardEngine(g, [], {})
        pk = eng.peek()
        self.assertEqual(pk["step"]["id"], "4-A-1")
        self.assertEqual(pk["step"]["group"]["id"], "4-A")
        pk2, term = eng.answer("1")  # 消除 -> END_OK
        self.assertEqual(term, "END_OK")
        self.assertIsNone(pk2["step"])

    def test_goto_then_back(self):
        g = make_graph(steps=BASIC_STEPS)
        eng = WizardEngine(g, [], {})
        pk, term = eng.answer("2")  # 仍存在 -> 4-B
        self.assertIsNone(term)
        self.assertEqual(pk["step"]["id"], "4-B")
        pk, term = eng.answer("b")  # 回退
        self.assertEqual(pk["step"]["id"], "4-A-1")

    def test_next_escalate_chain(self):
        g = make_graph(steps=BASIC_STEPS)
        eng = WizardEngine(g, [], {})
        eng.answer("2")          # -> 4-B
        pk, term = eng.answer("1")   # 完成，继续下一步 -> 4-C
        self.assertEqual(pk["step"]["id"], "4-C")
        _, term = eng.answer("1")    # 联系售后
        self.assertEqual(term, "END_ESCALATE")
        report = finish_data(g, term, eng.trace)
        self.assertEqual(report["result"], "升级售后（附交付清单）")
        self.assertTrue(report["escalate"]["handoff"])

    def test_quit_aborted(self):
        g = make_graph(steps=BASIC_STEPS)
        eng = WizardEngine(g, [], {})
        _, term = eng.answer("q")
        self.assertEqual(term, "ABORTED")

    def test_action_clear_yes_and_no(self):
        steps = [{"id": "4-1", "title": "动作回检", "position": [], "risk": False,
                  "source": "", "escalate": False, "actions": ["配置"], "criteria": [],
                  "branches": [{"if": "不一致", "action": "设置为一致"}]},
                 {"id": "4-2", "title": "下一步", "position": [], "risk": False,
                  "source": "", "escalate": True, "actions": [], "criteria": [], "branches": []}]
        g = make_graph(steps=steps)
        eng = WizardEngine(g, [], {})
        pk, term = eng.answer("1")          # 选动作分支
        self.assertIn("ask", pk)
        _, term = eng.answer({"action_clear": True})
        self.assertEqual(term, "END_OK")
        # 仍存在 -> 下一节点
        eng2 = WizardEngine(g, [], {})
        pk, term = eng2.answer("1")
        pk, term = eng2.answer({"action_clear": False})
        self.assertIsNone(term)
        self.assertEqual(pk["step"]["id"], "4-2")


class TestSubflow(unittest.TestCase):
    def test_subflow_rows_and_tail_escalate(self):
        subflows = {"4-B-1": {"title": "子流程B", "position": ["下站"], "risk": False,
                              "source": "s",
                              "rows": [{"no": "1", "position": ["下站"], "action": "行1", "branch": ""},
                                       {"no": "2", "position": ["下站"], "action": "行2 售后", "branch": "兜底"}]}}
        steps = [{"id": "4-1", "title": "入口", "position": [], "risk": False, "source": "",
                  "escalate": False, "actions": [], "criteria": [],
                  "branches": [{"if": "异常", "to": ["4-B-1"]}]}]
        g = make_graph(steps=steps, subflows=subflows)
        eng = WizardEngine(g, [], {})
        pk, term = eng.answer("1")
        self.assertIsNone(term)
        self.assertEqual(pk["step"]["id"], "4-B-1#1")
        pk, term = eng.answer("2")     # 仍存在 -> 第 2 项
        self.assertEqual(pk["step"]["id"], "4-B-1#2")
        _, term = eng.answer("2")      # 末行兜底 -> 升级
        self.assertEqual(term, "END_ESCALATE")

    def test_subflow_row_risk_from_position(self):
        # S2 (2026-08-22): 子流程行高危三通道归一 — 行 position「下站·高危」也必须渲染 risk
        # (MS_RDI 15 行高危曾只标 position, 引擎只查 action → Web risk=false)
        subflows = {"4-A-1": {"title": "环回定位", "position": [], "risk": False, "source": "s",
                              "rows": [
                                  {"no": "1", "position": ["下站·高危"], "action": "环回定位操作", "branch": ""},
                                  {"no": "2", "position": ["下站"], "action": "更换告警机盘（高危）", "branch": "兜底"}]}}
        steps = [{"id": "4-1", "title": "入口", "position": [], "risk": False, "source": "",
                  "escalate": False, "actions": [], "criteria": [],
                  "branches": [{"if": "异常", "to": ["4-A-1"]}]}]
        eng = WizardEngine(make_graph(steps=steps, subflows=subflows), [], {})
        pk, _ = eng.answer("1")
        self.assertTrue(pk["step"]["risk"])          # 行1: position 下站·高危
        pk, _ = eng.answer("2")
        self.assertTrue(pk["step"]["risk"])          # 行2: action 文本高危 (既有通道不回归)


class TestRowActionBranch(unittest.TestCase):
    """行级处置分支交互化 (2026-08-27): 行分支列「条件 → 处置动作(+回检说明)」
    此前被引擎静默丢弃 (OTU_LOF 4-E-1 用户实测), 现解析为动作回检选项。"""

    def _eng(self, rows):
        subflows = {"4-A-1": {"title": "排查", "position": ["下站"], "risk": False,
                              "source": "s", "rows": rows}}
        steps = [{"id": "4-1", "title": "入口", "position": [], "risk": False, "source": "",
                  "escalate": False, "actions": [], "criteria": [],
                  "branches": [{"if": "异常", "to": ["4-A-1"]}]}]
        eng = WizardEngine(make_graph(steps=steps, subflows=subflows), [], {})
        eng.answer("1")
        return eng

    ROWS_STD = [
        {"no": "1", "position": ["下站"], "action": "检查光纤四项要求",
         "branch": "→ 下一步判断"},
        {"no": "2", "position": ["下站"], "action": "光纤是否满足上述要求？",
         "branch": "**否** → 清洁光纤连接器或更换光纤，回检步骤2；**是** → 下一步"},
        {"no": "3", "position": ["外线"], "action": "处理后告警消失？",
         "branch": "**否** → 处理光缆故障（定位断点/损耗点，光缆抢修·高危），回检步骤3；**是** → 下一步"},
        {"no": "4", "position": [], "action": "排查后告警仍存在？",
         "branch": "**否，已消除** → 处理结束；**仍存在** → 下一步"},
    ]

    def test_action_and_explicit_advance_options(self):
        eng = self._eng(self.ROWS_STD)
        eng.answer("2")                       # 行1 → 行2
        pk, _ = eng.peek(), None
        pk = eng.peek()
        acts = [o for o in pk["options"] if o["kind"] == "action"]
        self.assertEqual(len(acts), 1)
        self.assertIn("执行【清洁光纤连接器或更换光纤】后回检", acts[0]["label"])
        advs = [o for o in pk["options"] if o["label"].startswith("是")]
        self.assertTrue(advs and "第 3 项" in advs[0]["label"])
        self.assertFalse(any(o["label"].startswith("仍存在") for o in pk["options"]),
                         "显式对向存在时不再叠加通用「仍存在」出口")

    def test_recheck_no_back_to_row_yes_ends_ok(self):
        eng = self._eng(self.ROWS_STD)
        eng.answer("2")
        _, _ = eng.answer("2")                # 动作选项 → ask
        pk, _ = eng.answer({"action_clear": False})
        self.assertEqual(pk["step"]["id"], "4-A-1#2")   # 回本行复查
        _, _ = eng.answer("2")                # 再次选动作
        _, term = eng.answer({"action_clear": True})
        self.assertEqual(term, "END_OK")

    def test_high_risk_clause_lights_card(self):
        eng = self._eng(self.ROWS_STD)
        eng.answer("2"); eng.answer("3")      # 行2「是 → 第 3 项」
        pk = eng.peek()
        self.assertTrue(pk["step"]["risk"])   # 光缆抢修·高危 行卡联动
        act = next(o for o in pk["options"] if o["kind"] == "action")
        self.assertIn("处理光缆故障", act["label"])

    def test_ask_names_the_action(self):
        eng = self._eng(self.ROWS_STD)
        eng.answer("2")
        pk, _ = eng.answer("2")
        self.assertIn("执行动作【清洁光纤连接器或更换光纤】后回检", pk["ask"])

    def test_cross_row_fallback_and_diag_suppression(self):
        # 跨行回检 + 环回诊断行 (FLEXO_LOM 家族): 未消失→换盘/机盘, 告警消失/仍存在→下一步;
        # 环回诊断行不渲染自动「告警已消除→结束处理」出口 (诊断语义不等于处理完成)
        rows = [{"no": "1", "position": ["对端"], "action": "对端环回，观察本端告警",
                 "branch": "环回后对端机盘上报告警未消失 → 该机盘故障，尝试更换光模块和机盘；告警消失/仍存在 → 下一步"}]
        subflows = {"4-A-1": {"title": "排查", "position": ["对端"], "risk": False,
                              "source": "s", "rows": rows}}
        steps = [{"id": "4-1", "title": "入口", "position": [], "risk": False, "source": "",
                  "escalate": False, "actions": [], "criteria": [],
                  "branches": [{"if": "异常", "to": ["4-A-1"]}]},
                 {"id": "4-B", "title": "续查", "position": [], "risk": False, "source": "",
                  "escalate": False, "actions": [], "criteria": [], "branches": []}]
        eng = WizardEngine(make_graph(steps=steps, subflows=subflows), [], {})
        eng.answer("1")
        pk = eng.peek()
        self.assertFalse(any(o["kind"] == "term" and o["target"] == "END_OK"
                             for o in pk["options"]))
        act = next(o for o in pk["options"] if o["kind"] == "action")
        self.assertIn("尝试更换光模块和机盘", act["label"])
        adv = next(o for o in pk["options"] if o["kind"] == "goto"
                   and o["target"] == "4-B")
        self.assertTrue(adv["label"].startswith("告警消失/仍存在"))

    def test_digit_target_goto(self):
        # OSC_BER 家族: 「满足 → 2」裸数字 = 行内第 N 项去向
        rows = [{"no": "1", "position": ["下站"], "action": "检查四项",
                 "branch": "不满足 → 清洁光纤连接器或更换光纤（高危）→ 回检 4 项；满足 → 2"},
                {"no": "2", "position": ["下站"], "action": "复查", "branch": ""}]
        eng = self._eng(rows)
        gotos = [o for o in eng.peek()["options"] if o["kind"] == "goto"]
        self.assertTrue(gotos and gotos[0]["target"] == "4-A-1#2")

    def test_diag_single_action_row_keeps_both_exits(self):
        # 复查回归修复 (2026-08-27): 环回单动作条款行 (OTU1_OOF 4-4'#2 形态)
        # 除动作回检外必须保留旧引擎的「消失(定位成功)」与「仍存在(继续)」两向出口
        subflows = {"4-A-1": {"title": "环回判断", "position": [], "risk": False,
                              "source": "s",
                              "rows": [{"no": "1", "position": [], "action": "观察告警",
                                        "branch": ""},
                                       {"no": "2", "position": ["对端"],
                                        "action": "对端环回，观察本端是否上报",
                                        "branch": "环回后对端单盘上报告警未消失 → 该单盘故障，尝试更换光模块和单盘"}]}}
        steps = [{"id": "4-1", "title": "入口", "position": [], "risk": False, "source": "",
                  "escalate": False, "actions": [], "criteria": [],
                  "branches": [{"if": "异常", "to": ["4-A-1"]}]},
                 {"id": "4-B", "title": "续查", "position": [], "risk": False, "source": "",
                  "escalate": False, "actions": [], "criteria": [], "branches": []}]
        eng = WizardEngine(make_graph(steps=steps, subflows=subflows), [], {})
        eng.answer("1")
        eng.answer("2")                        # 行1「仍存在」推进到行2
        pk = eng.peek()
        labels = [o["label"] for o in pk["options"]]
        self.assertIn("action", [o["kind"] for o in pk["options"]])
        self.assertTrue(any(l.startswith("告警消失（按行分支原文继续）") for l in labels),
                        f"消失侧正向出口丢失: {labels}")
        self.assertTrue(any(l.startswith("仍存在（按原文继续）") for l in labels))
        self.assertFalse(any(o["kind"] == "term" for o in pk["options"]))


class TestCrossSop(unittest.TestCase):
    def test_nested_child_term_bubbles(self):
        steps = [{"id": "4-1", "title": "跨SOP", "position": [], "risk": False, "source": "",
                  "escalate": False, "actions": [], "criteria": [],
                  "branches": [{"if": "转", "to": [], "to_sop": ["CHILD_ALM"]}]}]
        g = make_graph(steps=steps)
        child = make_graph(steps=[{"id": "4-1", "title": "子步骤", "position": [], "risk": False,
                                   "source": "", "escalate": False, "actions": [], "criteria": [],
                                   "branches": [{"if": "消除", "to": ["END_OK"]}]}])
        child["meta"]["sop_id"] = "SOP-CHILD"
        index = {"alarms": {"CHILD_ALM": ["SOP-CHILD"]}, "notes": {}}
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "SOP-CHILD.json").write_text(json.dumps(child, ensure_ascii=False), encoding="utf-8")
            with patch("sop_wizard._GRAPH_DIR", Path(td)):
                eng = WizardEngine(g, [], index)
                pk, term = eng.answer("1")   # 进入子引擎
                self.assertEqual(pk["step"]["id"], "4-1")
                # 2026-08-28 语义: 步骤级 to_sop 子引擎终态回父步回检主告警,
                # 不再以子终态闭合会话 (SSM_SD「参照X处理…仍存在➔步骤N」回检续走)
                pk, term = eng.answer("1")   # 子引擎消除 -> 回父步 (term=None)
                self.assertIsNone(term)
                self.assertEqual(pk["step"]["id"], "4-1")
                self.assertIsNone(eng.finished_term)
                # 父步回检: 自动「告警已消除→结束处理」出口 -> END_OK
                idx = next(i for i, o in enumerate(pk["options"], 1)
                           if "结束" in o["label"])
                _pk, term = eng.answer(str(idx))
                self.assertEqual(term, "END_OK")
                self.assertEqual(eng.finished_term, "END_OK")


class TestLookup(unittest.TestCase):
    def _scan(self, index, alarm):
        # 旧全量扫描逻辑 (对照基准)
        alarm = index.get("notes", {}).get(alarm, alarm)
        target = alarm.upper().replace("_", "")
        hits = []
        for key, sops in index["alarms"].items():
            if key.upper().replace("_", "") == target:
                hits += [(s, key) for s in sops]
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

    def test_lookup_fast_path_equals_scan(self):
        index = {
            "alarms": {"OTU_LOF": ["S-A"], "OTN_LOF": ["S-A"], "LOS": ["S-B"]},
            "notes": {"别名": "OTU_LOF"},
            "lookup": {"OTULOF": ["OTU_LOF"], "OTNLOF": ["OTN_LOF"], "LOS": ["LOS"]},
        }
        for a in ("OTU_LOF", "otu_lof", "别名", "OTU_LOF/OTN_LOF", "LOS"):
            self.assertEqual(lookup(index, a), self._scan(index, a))

    def test_lookup_fallback_without_map(self):
        index = {"alarms": {"OTU_LOF": ["S-A"]}, "notes": {}}
        self.assertEqual(lookup(index, "otu_lof"), [("S-A", "OTU_LOF")])


class TestCliAudit(unittest.TestCase):
    def test_finish_writes_audit_when_env_set(self):
        import json as _json
        import tempfile as _tf
        with _tf.TemporaryDirectory() as td:
            logf = str(Path(td) / "audit.jsonl")
            g = make_graph(steps=BASIC_STEPS)
            with patch.dict("os.environ", {"SOP_AUDIT_LOG": logf}):
                finish(g, "END_OK", [("4-A-1", "消除", "END_OK")])
            lines = Path(logf).read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 1)
            rec = _json.loads(lines[0])
            self.assertTrue(rec["session_id"].startswith("cli-"))
            self.assertEqual(rec["terminal"], "END_OK")
            self.assertEqual(rec["sop_id"], "SOP-TEST")

    def test_finish_no_audit_without_env(self):
        with patch.dict("os.environ", {}, clear=False):
            import os as _os
            _os.environ.pop("SOP_AUDIT_LOG", None)
            finish(make_graph(steps=BASIC_STEPS), "END_OK", [])


class TestTerminals(unittest.TestCase):
    def test_terminals_set(self):
        for t in ("END_OK", "VERIFY", "END_ESCALATE", "SECTION5", "END_NOP", "ABORTED"):
            self.assertIn(t, TERMINALS)


class TestRowUxAnnotations(unittest.TestCase):
    """2026-08-28 UX 三点: 纯检查行推进措辞 / 重复执行动作提示 / 分流卡防呆标注。"""

    def _graph(self):
        subflows = {"4-A-1": {"title": "光纤排查", "position": [], "risk": False, "source": "s",
                              "rows": [
                                  {"no": "1", "position": [], "action": "检查光纤是否满足要求",
                                   "branch": "→ 下一步判断"},
                                  {"no": "2", "position": [], "action": "光纤是否满足上述要求",
                                   "branch": "否 → 清洁光纤连接器或更换光纤，回检步骤2；是 → 下一步"},
                                  {"no": "3", "position": [], "action": "处理后告警消失",
                                   "branch": "否 → 处理光缆故障，回检步骤3；是 → 下一步"},
                                  {"no": "4", "position": [], "action": "排查后告警仍存在",
                                   "branch": "已消除 → 处理结束；仍存在 → 进入步骤 4-A"}]}}
        steps = [{"id": "4-A", "title": "多波分流", "position": [], "risk": False, "source": "",
                  "escalate": False, "actions": [], "criteria": [],
                  "branches": [{"if": "现象1", "to": ["4-A-1"]}]}]
        return make_graph(steps=steps, subflows=subflows)

    def _pick(self, pk, frag, kind=None):
        for i, o in enumerate(pk["options"], 1):
            if frag in o["label"] and (kind is None or o["kind"] == kind):
                return str(i)
        raise AssertionError(f"选项未找到: {frag} in {[o['label'] for o in pk['options']]}")

    def test_plain_check_row_advance_wording(self):
        eng = WizardEngine(self._graph(), [], {})
        pk, _ = eng.answer("1")            # → 4-A-1#1
        labels = [o["label"] for o in pk["options"]]
        self.assertTrue(any("本项完成 → 第 2 项" in l for l in labels),
                        labels)
        self.assertFalse(any(l.startswith("仍存在 → 第 2 项") for l in labels))

    def test_repeat_action_hint_names_advance(self):
        eng = WizardEngine(self._graph(), [], {})
        pk, _ = eng.answer("1")
        pk, _ = eng.answer(self._pick(pk, "第 2 项", kind="goto"))
        pk, _ = eng.answer(self._pick(pk, "否", kind="action"))
        pk, _ = eng.answer({"action_clear": False})    # 回检仍存在
        act = next(o for o in pk["options"] if o["kind"] == "action")
        self.assertIn("已执行 1 次仍存在", act["label"])
        self.assertIn("是 → 第 3 项", act["label"])     # 指名推进出口
        pk, _ = eng.answer(self._pick(pk, "否", kind="action"))
        pk, _ = eng.answer({"action_clear": False})
        act = next(o for o in pk["options"] if o["kind"] == "action")
        self.assertIn("已执行 2 次仍存在", act["label"])

    def test_unresolved_sub_marked_on_dispatch(self):
        eng = WizardEngine(self._graph(), [], {})
        pk, _ = eng.answer("1")
        pk, _ = eng.answer(self._pick(pk, "第 2 项", kind="goto"))
        pk, _ = eng.answer(self._pick(pk, "第 3 项", kind="goto"))
        pk, _ = eng.answer(self._pick(pk, "是", kind="goto"))
        pk, _ = eng.answer(self._pick(pk, "仍存在"))   # 末行 仍存在 → 步骤 4-A
        self.assertEqual(pk["step"]["id"], "4-A")
        opt1 = next(o for o in pk["options"] if o.get("target") == "4-A-1")
        self.assertIn("（已排查·未消除）", opt1["label"])

    def test_positive_exit_not_marked(self):
        subflows = {"4-A-1": {"title": "配置核对", "position": [], "risk": False, "source": "s",
                              "rows": [{"no": "1", "position": [], "action": "核对配置",
                                        "branch": "正常 → 返回主流程步骤 4-A"}]}}
        steps = [{"id": "4-A", "title": "分流", "position": [], "risk": False, "source": "",
                  "escalate": False, "actions": [], "criteria": [],
                  "branches": [{"if": "现象1", "to": ["4-A-1"]}]}]
        eng = WizardEngine(make_graph(steps=steps, subflows=subflows), [], {})
        pk, _ = eng.answer("1")
        pk, _ = eng.answer(self._pick(pk, "正常"))
        opt1 = next(o for o in pk["options"] if o.get("target") == "4-A-1")
        self.assertNotIn("已排查", opt1["label"])


class TestXrefSynthesis(unittest.TestCase):
    """叙述式跨SOP引用 → sop 选项合成 (L1 路由化, 2026-08-30)。
    动作文本「按 [[X]] 处理 / 参见 [[X]] / 转 X SOP」此前仅是文字, 向导不可达
    (OTN 走查 L1 族 28 条); 引擎级合成: 解析到实库 SOP 才生成, 不编造。"""

    def setUp(self):
        self.index = {"alarms": {"CHILD_ALM": ["SOP-CHILD"], "TEST2": ["SOP-T2"],
                                 "AIS": ["SOP-AIS"]},
                      "notes": {}}

    def _steps(self, actions):
        return [{"id": "4-A", "title": "引用步", "position": [], "risk": False, "source": "",
                 "escalate": False, "actions": actions, "criteria": [],
                 "branches": [{"if": "仍存在", "to": ["END_ESCALATE"]}]}]

    def test_xref_codes_forms(self):
        text = ("参见 [[OSC_LOF]] 和 [[OTN_LOF_OTU_LOF|OTU_LOF]]；"
                "按 `SOP-COMFAIL-机盘通信中断告警处理` 处理，"
                "另有裸码 LINK_LOS 与 [[OTN_LOM_OTU_LOM]]")
        self.assertEqual(_xref_codes(text),
                         ["OSC_LOF", "OTN_LOF_OTU_LOF", "OTU_LOF",
                          "OTN_LOM_OTU_LOM", "COMFAIL", "LINK_LOS"])

    def test_step_synthesis_and_nested_child(self):
        child = make_graph(steps=[{"id": "4-1", "title": "子步", "position": [], "risk": False,
                                   "source": "", "escalate": False, "actions": [], "criteria": [],
                                   "branches": [{"if": "消除", "to": ["END_OK"]}]}])
        child["meta"]["sop_id"] = "SOP-CHILD"
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "SOP-CHILD.json").write_text(json.dumps(child, ensure_ascii=False),
                                                     encoding="utf-8")
            with patch("sop_wizard._GRAPH_DIR", Path(td)):
                eng = WizardEngine(make_graph(steps=self._steps(
                    ["对端盘收信号劣化，处理步骤参见 [[CHILD_ALM]]。"])), [], self.index)
                pk = eng.peek()
                sop_opts = [o for o in pk["options"] if o["kind"] == "sop"]
                self.assertEqual([o["target"] for o in sop_opts], ["CHILD_ALM"])
                self.assertIn("跨SOP", sop_opts[0]["label"])
                i = next(i for i, o in enumerate(pk["options"], 1) if o["kind"] == "sop")
                pk, term = eng.answer(str(i))       # 合成选项 → 嵌套子向导
                self.assertIsNone(term)
                self.assertEqual(pk["step"]["id"], "4-1")
                pk, term = eng.answer("1")          # 子终态 → 回父步回检 (不闭合)
                self.assertIsNone(term)
                self.assertEqual(pk["step"]["id"], "4-A")
                self.assertIsNone(eng.finished_term)

    def test_guards_self_unresolvable_negative(self):
        eng = WizardEngine(make_graph(steps=self._steps([
            "TEST_ALM 告警的处理参见原文。",                 # 自身: 不路由
            "UNKNOWN_CODE 按 UNKNOWN_CODE 处理。",           # 解析不到: 不编造
            "未上报 [[TEST2]] 告警，进入下一步。",           # 否定语境: 不路由
            "按 [[CHILD_ALM]] 的处理步骤处理。",             # 唯一应合成项
        ])), [], self.index)
        got = [o["target"] for o in eng.peek()["options"] if o["kind"] == "sop"]
        self.assertEqual(got, ["CHILD_ALM"])

    def test_word_boundary_sentence_loc(self):
        # 分句定位词边界: 码只以子串出现 (ODU_AIS 里的 "AIS") 的分句不得放行
        eng = WizardEngine(make_graph(steps=self._steps([
            "存在 ODU_AIS 告警时优先处理（伴随场景）。",
            "仪表可插入 AIS。",
        ])), [], self.index)
        got = [o["target"] for o in eng.peek()["options"] if o["kind"] == "sop"]
        self.assertEqual(got, [])

    def test_row_level_and_explicit_dedupe(self):
        subflows = {"4-A-1": {"title": "逐项消除", "position": [], "risk": False, "source": "s",
                              "rows": [
                                  {"no": "1", "position": [],
                                   "action": "处理 [[CHILD_ALM]] 告警：检查是否上报",
                                   "branch": "**上报该告警** → 转入 [[CHILD_ALM]] 处理"},
                                  {"no": "2", "position": [],
                                   "action": "是则按 [[CHILD_ALM]] 处理方法消除",
                                   "branch": "处理后回检 → 消除？是→第 6 节；否→第 3 项"}]}}
        steps = [{"id": "4-A", "title": "分流", "position": [], "risk": False, "source": "",
                  "escalate": False, "actions": [], "criteria": [],
                  "branches": [{"if": "现象", "to": ["4-A-1"]}]}]
        eng = WizardEngine(make_graph(steps=steps, subflows=subflows), [], self.index)
        eng.sub = {"id": "4-A-1", "row": 0, "after": [], "parent": "4-A"}
        eng.cur = "4-A"
        pk = eng._sub_view()
        sop1 = [o["target"] for o in pk["options"] if o["kind"] == "sop"]
        self.assertEqual(sop1, ["CHILD_ALM"])     # 显式「转入」已有, 合成不重复
        eng.sub = {"id": "4-A-1", "row": 1, "after": [], "parent": "4-A"}
        pk = eng._sub_view()
        sop2 = [o["target"] for o in pk["options"] if o["kind"] == "sop"]
        self.assertEqual(sop2, ["CHILD_ALM"])     # 行2 纯叙述引用被合成


if __name__ == "__main__":
    unittest.main()


class TestPendingAskPeek(unittest.TestCase):
    """挂起态 peek 契约 (2026-09-14 演示实测暴露): 已选动作选项等回检时,
    peek 必须如实返回 ask 问卡 (此前只由 answer() 携带, 恢复/接管会话看不到回检问句);
    非回检应答不推进, 重申同一张问卡。"""

    GRAPH = make_graph(steps=[
        {"id": "4-A", "title": "配置一致性", "position": ["网管"], "risk": False,
         "source": "s", "escalate": False, "actions": ["查询两端配置"],
         "criteria": ["两端是否一致"],
         "branches": [{"if": "不一致", "action": "修改配置使两端一致（a / b）→ 等待告警刷新 → 回检",
                       "to": [], "fallback": None},
                      {"if": "一致", "to": ["END_OK"]}]},
        {"id": "4-B", "title": "末步", "position": ["网管"], "risk": False,
         "source": "s", "escalate": True, "actions": [], "criteria": [], "branches": []},
    ])

    def _eng_at_ask(self):
        eng = WizardEngine(self.GRAPH, [], None)
        pk = eng.peek()
        idx = next(i for i, o in enumerate(pk["options"], 1) if o.get("kind") == "action")
        ask_view, _ = eng.answer(str(idx))
        self.assertTrue(ask_view.get("ask"))          # 首次由 answer 返回 ask
        return eng, ask_view["ask"]

    def test_peek_returns_pending_ask(self):
        eng, ask = self._eng_at_ask()
        self.assertEqual(eng.peek().get("ask"), ask)  # 再取视图仍是同一张问卡
        self.assertIsNone(eng.peek().get("step"))     # 不是陈旧步骤卡

    def test_non_recheck_choice_reasks(self):
        eng, ask = self._eng_at_ask()
        view, term = eng.answer("1")                  # 误点选项: 不推进
        self.assertIsNone(term)
        self.assertEqual(view.get("ask"), ask)

    def test_recheck_choice_consumes(self):
        eng, _ = self._eng_at_ask()
        view, term = eng.answer({"action_clear": True})
        self.assertEqual(term, "END_OK")
        self.assertIsNone(eng.peek().get("ask"))      # 挂起态已消费, 不再重申
