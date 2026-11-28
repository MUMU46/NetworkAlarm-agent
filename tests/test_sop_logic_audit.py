# -*- coding: utf-8 -*-
"""sop_logic_audit 审计通道测试: 序列化定位 + 后处理归一/过滤 + 真实图冒烟。"""
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))

import sop_logic_audit as sla  # noqa: E402

HAS_OTU_LOF = (_ROOT / "tools/sop_graph/SOP-OTU_LOF-OTU帧丢失告警处理.json").is_file()

G = {
    "meta": {"sop_id": "SOP-X_TEST-测试", "alarms": ["X_TEST"], "title": "测试"},
    "entry": {"routing": [["现象", "判定", "去向"],
                          ["单波", "单波", "→ 步骤 4-A"]]},
    "steps": [
        {"id": "4-A", "title": "检查", "position": ["网管"], "risk": False,
         "escalate": False, "actions": ["1. 查 X。"], "criteria": ["X 是否正常"],
         "branches": [{"if": "正常", "to": ["NEXT"], "to_sop": []},
                      {"if": "异常", "action": "更换机盘后回检", "to": [], "to_sop": []}]},
        {"id": "4-B", "title": "推进", "position": [], "risk": False, "escalate": False,
         "actions": [], "criteria": [],
         "branches": [{"if": "本步处置完成 [结构推进]", "to": ["NEXT"], "to_sop": []}]},
    ],
    "subflows": {"4-A-1": {"title": "子流程", "rows": [
        {"no": "1", "position": ["下站·高危"], "action": "实测", "branch": "—"},
        {"action": "无编号行", "branch": "仍存在→下一步"}]}},
    "escalate": {"condition": "仍存在 → 联系售后", "handoff": []},
}


class SerializeTest(unittest.TestCase):
    def test_ids_and_targets_present(self):
        s = sla.serialize_sop(G)
        for frag in ("[4-A]", "[4-B]", "4-A-1", "#2", "仍存在→下一步",
                     "[动作回检] 更换机盘后回检", "[结构推进]", "[入口 3.2 分叉]", "[升级]"):
            self.assertIn(frag, s)


class NormWhereTest(unittest.TestCase):
    def test_exact_and_fuzzy(self):
        self.assertEqual(sla._norm_where("4-A", G), "4-A")
        self.assertEqual(sla._norm_where("步骤 4-A", G), "4-A")
        self.assertEqual(sla._norm_where("4-A-1#1", G), "4-A-1#1")
        self.assertEqual(sla._norm_where("子流程 4-A-1 第 2 行", G), "4-A-1#2")
        self.assertEqual(sla._norm_where("入口分叉", G), "entry")
        self.assertIsNone(sla._norm_where("9-ZZ 不存在", G))
        self.assertIsNone(sla._norm_where("", G))


class PostprocessTest(unittest.TestCase):
    def test_normalize_and_keep(self):
        raw = [{"where": "步骤 4-A", "kind": "compound_cond", "severity": "MEDIUM",
                "desc": "复合条件", "suggest": "拆分"}]
        kept, dropped = sla.postprocess("SOP-X", raw, G)
        self.assertEqual(len(kept), 1)
        self.assertEqual((kept[0]["where"], kept[0]["kind"], kept[0]["severity"]),
                         ("4-A", "compound_cond", "MED"))

    def test_hallucinated_where_dropped(self):
        raw = [{"where": "步骤 9-Z", "kind": "order", "severity": "HIGH", "desc": "x"}]
        kept, dropped = sla.postprocess("SOP-X", raw, G)
        self.assertEqual(kept, [])
        self.assertIn("幻觉", dropped[0]["_drop"])

    def test_unknown_kind_sev_normalized(self):
        raw = [{"where": "4-A", "kind": "乱写的", "severity": "critical", "desc": "d"}]
        kept, _ = sla.postprocess("SOP-X", raw, G)
        self.assertEqual((kept[0]["kind"], kept[0]["severity"]), ("other", "LOW"))

    def test_structural_push_exempt(self):
        """结构推进步骤不报断链/回检缺失 (设计使然)。"""
        raw = [{"where": "4-B", "kind": "link_break", "severity": "HIGH", "desc": "断"}]
        kept, dropped = sla.postprocess("SOP-X", raw, G)
        self.assertEqual(kept, [])
        self.assertIn("设计使然", dropped[0]["_drop"])
        raw2 = [{"where": "4-B", "kind": "order", "severity": "MED", "desc": "序"}]
        kept2, _ = sla.postprocess("SOP-X", raw2, G)
        self.assertEqual(len(kept2), 1)       # 其他类型不受豁免影响

    def test_empty_desc_dropped(self):
        raw = [{"where": "4-A", "kind": "order", "severity": "MED", "desc": ""}]
        kept, dropped = sla.postprocess("SOP-X", raw, G)
        self.assertEqual(kept, [])


class ParseTest(unittest.TestCase):
    def test_parse_fenced(self):
        out = sla.parse_findings('```json\n{"findings": [{"where": "4-A"}]}\n```')
        self.assertEqual(out, [{"where": "4-A"}])

    def test_parse_garbage(self):
        self.assertIsNone(sla.parse_findings("我认为没有问题"))
        self.assertIsNone(sla.parse_findings(""))


@unittest.skipUnless(HAS_OTU_LOF, "无 OTU_LOF 步骤图")
class OtulofSmokeTest(unittest.TestCase):
    def test_serialize_real(self):
        import json
        g = json.loads((_ROOT / "tools/sop_graph/" /
                        "SOP-OTU_LOF-OTU帧丢失告警处理.json").read_text("utf-8"))
        s = sla.serialize_sop(g)
        self.assertIn("[4-A]", s)
        self.assertIn("4-E-1", s)
        self.assertLess(len(s), 30000, "序列化应紧凑")


if __name__ == "__main__":
    unittest.main()
