# -*- coding: utf-8 -*-
"""netops 提取器契约: 判断语义句分流 (不入能力清单, 留在 detail 供判定规则表取材)。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))

from sop_netops_extract import collect, is_judgment_line  # noqa: E402


class TestJudgmentSplit(unittest.TestCase):
    def test_judgment_patterns(self):
        for t in ["现象1：PA 盘 ILS 且 EOSC 盘 RLOS → 线路光纤中断",
                  "根据告警组合判断故障现象", "多波上报 FLEXO_LOF（常伴 RLOS / OTU_LOM）→ 判定为线路故障"]:
            self.assertTrue(is_judgment_line(t), t)
        for t in ["查询本端收光功率是否在正常范围内", "观察 AU_LOP 告警是否消失",
                  "修改两端业务类型使一致"]:
            self.assertFalse(is_judgment_line(t), t)

    def test_collect_labels_judgment_cat(self):
        g = {"meta": {"sop_id": "SOP-X", "alarms": ["X"]},
             "steps": [{"id": "4-A", "title": "排查", "position": ["网管"],
                        "actions": ["现象1：PA 盘 ILS 且 EOSC 盘 RLOS → 线路光纤中断",
                                    "查询本端收光功率是否在正常范围内"]}]}
        with tempfile.TemporaryDirectory() as td:
            Path(td, "SOP-X.json").write_text(json.dumps(g, ensure_ascii=False), "utf-8")
            ops, n, _, _ = collect(Path(td))
        cats = {o["text"]: o["cat"] for o in ops}
        self.assertEqual(cats["查询本端收光功率是否在正常范围内"], "查询/查看")
        self.assertEqual(cats["现象1：PA 盘 ILS 且 EOSC 盘 RLOS → 线路光纤中断"], "判断语义")
