# -*- coding: utf-8 -*-
"""sop_diagnose 根因诊断单元测试 (合成索引, 不依赖真实数据)。"""
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))

from sop_diagnose import (  # noqa: E402
    CT_LAYER_ANCHOR, FW_LAYER_ANCHOR, LAYER_PRIOR, R800_LAYER_ANCHOR,
    diagnose, layer_rank, normalize_alarm, match_fingerprints,
    parse_alarms, SUPPRESSION,
)


def make_index(relations):
    return {"relations": relations, "notes": {"别名告警": "REAL_ALM"}}


class TestSuppression(unittest.TestCase):
    def test_suppression_filters_active(self):
        index = make_index({"OTRX_ABSENT": {"sop": "S1", "related": ["RLOS"]}})
        suppressed, scored = diagnose(index, ["OTRX_ABSENT", "RLOS"])
        self.assertEqual(suppressed, [("RLOS", "OTRX_ABSENT")])
        self.assertEqual([s["alarm"] for s in scored], ["OTRX_ABSENT"])

    def test_suppression_edges_defined(self):
        self.assertIn("RLOS", SUPPRESSION.get("OTRX_ABSENT", []))
        # FW 抑制链 (转录自 780 手册第 2 章)
        self.assertIn("RS_LOF", SUPPRESSION.get("RLOS", []))


class TestScoring(unittest.TestCase):
    def test_full_coverage_scores_highest(self):
        index = make_index({
            "ROOT": {"sop": "S-ROOT", "related": ["B1", "B2"]},
            "B1": {"sop": "S-B1", "related": ["ROOT"]},
        })
        _, scored = diagnose(index, ["ROOT", "B1", "B2"])
        by = {s["alarm"]: s for s in scored}
        self.assertEqual(by["ROOT"]["hits"], ["B1", "B2"])
        self.assertGreater(by["ROOT"]["score"], by["B1"]["score"])
        self.assertEqual(by["ROOT"]["parts"]["coverage"], 0.7)

    def test_no_relation_note(self):
        index = make_index({"A": {"sop": "S", "related": []}})
        _, scored = diagnose(index, ["A", "UNKNOWN_ALARM"])
        self.assertTrue(any("无关联数据" in s.get("note", "") for s in scored))


class TestLayerRank(unittest.TestCase):
    def test_upstream_order(self):
        # FEC 比 ODU 更上游 → rank 更小
        self.assertLess(layer_rank("FEC_D_SD"), layer_rank("ODU_AIS"))
        self.assertLess(layer_rank("ODU_AIS"), layer_rank("ETH_LOS"))

    def test_fw_anchor(self):
        self.assertEqual(layer_rank("HP_RDI"), layer_rank("AU_AIS"))
        self.assertEqual(layer_rank("LP_EXC"), layer_rank("TU_LOM"))
        self.assertEqual(layer_rank("E1_LOS"), layer_rank("ETH_LOS"))

    def test_ct_anchor_no_crash(self):
        # 回归 (2026-08-29): CES/CSES/CONTEXT 曾锚到非 LAYER_PRIOR 的 "E1_",
        # layer_rank 抛 ValueError → Web 搜索 CONTEXT_PACKET_LOS 即 500
        for a in ("CES_LOFS", "CSES_SYNC_LOST", "CONTEXT_PACKET_LOS",
                  "CONTEXT_FAIL", "WRAPPING_SWITCH_FAIL"):
            self.assertEqual(layer_rank(a), layer_rank("ETH_LOS"), a)

    def test_anchor_values_in_layer_prior(self):
        # 锚点表 value 必须是 LAYER_PRIOR 条目 (模块加载即有同款门禁, 此处固化契约)
        for name, tbl in (("FW", FW_LAYER_ANCHOR), ("CT", CT_LAYER_ANCHOR),
                          ("R800", R800_LAYER_ANCHOR)):
            for p, anchor in tbl.items():
                self.assertIn(anchor, LAYER_PRIOR, f"{name}[{p!r}] -> {anchor!r}")

    def test_unknown_neutral(self):
        self.assertEqual(layer_rank("SOMETHING_NEW"), 0.5)


class TestNormalizeAlarm(unittest.TestCase):
    def test_note_map(self):
        index = make_index({})
        self.assertEqual(normalize_alarm(index, "别名告警"), "REAL_ALM")

    def test_case_underscore_normalized(self):
        index = make_index({"OtuLof": {"sop": "S", "related": []}})
        self.assertEqual(normalize_alarm(index, "otu_lof"), "OtuLof")

    def test_slash_parts(self):
        index = make_index({"AAA": {"sop": "S", "related": []}})
        self.assertEqual(normalize_alarm(index, "XXX/AAA"), "AAA")


class TestFingerprints(unittest.TestCase):
    def test_exact_and_partial(self):
        fp = {"entries": [
            {"biz": "OTN", "cust": ["ODU_AIS"], "trib": ["SM_BDI"], "line": [],
             "fix": "A端支路盘", "pages": ["RLOS-主流程"]},
        ]}
        exact, partial = match_fingerprints(fp, ["ODU_AIS", "SM_BDI"])
        self.assertEqual(len(exact), 1)
        self.assertEqual(exact[0]["biz"], "OTN")
        exact2, partial2 = match_fingerprints(fp, ["ODU_AIS", "SM_BDI", "EXTRA"])
        self.assertEqual(exact2, [])
        self.assertEqual(partial2[0]["hits"], ["ODU_AIS", "SM_BDI"])


class TestParseAlarms(unittest.TestCase):
    def test_separators(self):
        self.assertEqual(parse_alarms("OTU_LOF, ODU_AIS，SM_BDI、PM_BDI"),
                         ["OTU_LOF", "ODU_AIS", "SM_BDI", "PM_BDI"])


if __name__ == "__main__":
    unittest.main()
