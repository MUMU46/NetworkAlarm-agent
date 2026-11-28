# -*- coding: utf-8 -*-
"""flow_mermaid 步骤定位 (向导左右分栏实时关联) 单测, 2026-08-21。"""
import re
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))

from flow_mermaid import _step_loc, flow_graph  # noqa: E402


class TestStepLocOTN(unittest.TestCase):
    def test_locate_single_wave_step(self):
        # 4-B 线路盘波分侧光功率 → 线路盘单波页 (2026-08-21 单波按上报位置拆两路)
        loc = _step_loc("OTU_LOF", "4-B")
        self.assertIsNotNone(loc)
        self.assertIn("otu_main", loc["pages"])       # 面包屑含主流程
        self.assertIn("otu_single_line", loc["pages"])  # 目标页=线路盘单波页
        self.assertTrue(loc["nodes"])
        # 高亮节点必须存在 (flow_graph 渲染后 mermaid 里有 highlight/*_hl class,
        # 2026-08-31 起高危/跳转节点走组合类 danger_hl 等)
        r = flow_graph("OTU_LOF", step="4-B")
        self.assertEqual(r["loc"]["step"], "4-B")
        self.assertIn("classDef highlight", r["mermaid"])
        cls_line = [l for l in r["mermaid"].splitlines()
                    if l.startswith("  class ") and
                    (l.rstrip().endswith("highlight") or l.rstrip().endswith("_hl"))]
        self.assertTrue(cls_line, "必须有节点被高亮")

    def test_branch_side_steps_to_cli_page(self):
        # 支路侧链 4-A'/4-B'/4-C'/4-D' → 支路侧单波页 (不得误配线路盘页)
        for st in ("4-A'", "4-B'", "4-C'", "4-D'"):
            loc = _step_loc("OTU_LOF", st)
            self.assertIsNotNone(loc, st)
            self.assertIn("otu_single_cli", loc["pages"], st)

    def test_multi_wave_step_to_multi_page(self):
        # 4-E 多波分流 → 多波页 (曾误配到单波页)
        loc = _step_loc("OTU_LOF", "4-E")
        self.assertIsNotNone(loc)
        self.assertIn("otu_multi", loc["pages"])

    def test_no_cross_alarm_mismatch(self):
        # 4-C「对端机盘波分侧光口硬环回」不得定位到 FLEXO 页 (跨告警误配防护)
        loc = _step_loc("OTU_LOF", "4-C")
        self.assertIsNotNone(loc)
        self.assertTrue(all(k.startswith("otu") for k in loc["pages"]),
                        f"定位页超出本告警: {loc['pages']}")

    def test_subflow_step(self):
        loc = _step_loc("FEC_D_SD", "4-E-4")
        self.assertIsNotNone(loc)
        self.assertIn("fecdsd_multi", loc["pages"])

    def test_subflow_row_and_pub_ref(self):
        # 子流程行 id (4-E-1#1) 与复用公共子流程 (pub_linefault) → 定位公共页
        loc = _step_loc("OTU_LOF", "4-E-1#1")
        self.assertIsNotNone(loc)
        self.assertIn("pub_linefault", loc["pages"])
        loc2 = _step_loc("OTU_LOF", "4-E-1")
        self.assertEqual(loc2["pages"], loc["pages"])

    def test_subflow_iop_low(self):
        loc = _step_loc("OTU_LOF", "4-B-1")
        self.assertIsNotNone(loc)
        self.assertIn("pub_low", loc["pages"])   # 光功率过低 → 公共-光功率过低页

    def test_pm_bip8_subflow_rows_follow_pub_pages(self):
        # 4-A-1 光功率分支子流程独立: 过低→4-A-1-T-L(pub_low IOP_LOW) /
        # 过高→4-A-1-T-H(pub_high IOP_HIGH), 行推进跟随对应公共页 (2026-08-21)
        for row, expect in (("4-A-1", "pub_opwr"),
                            ("4-A-1-T-L", "pub_low"), ("4-A-1-T-L#3", "pub_low"),
                            ("4-A-1-T-H", "pub_high"), ("4-A-1-T-H#2", "pub_high")):
            loc = _step_loc("PM_BIP8_SD", row)
            self.assertIsNotNone(loc, row)
            self.assertEqual(loc["pages"][-1], expect, row)

    def test_split_iop_subflow_locs(self):
        # 批量拆分后 -L/-H 子流程定位到对应公共页 (2026-08-21)
        for alarm, sf, expect in (("SM_BIP8_SD", "4-B-1-L", "pub_low"),
                                  ("SM_BIP8_SD", "4-B-1-H", "pub_high"),
                                  ("GFP_SD", "4-A-1-L", "pub_low"),
                                  ("CRC_ERR", "4-C-1-H", "pub_high"),
                                  ("MS_EXC", "4-A-2-N-L", "pub_low"),
                                  ("LINK_LOS", "4-1-A-H", "pub_high"),
                                  ("TCMi_BIP8_SD", "4-B-1-L", "pub_low")):
            loc = _step_loc(alarm, sf)
            self.assertIsNotNone(loc, f"{alarm} {sf}")
            self.assertEqual(loc["pages"][-1], expect, f"{alarm} {sf}")


class TestStepLocFW(unittest.TestCase):
    def test_fw_step_direct_map(self):
        loc = _step_loc("RLOS", "4-D", sop="SOP-RLOS")
        self.assertIsNotNone(loc)
        self.assertEqual(loc["pages"], ["fw_rlos"])    # FW drawio 页 (fw_<code>)
        self.assertTrue(loc["nodes"])          # FW drawio 页节点 (前缀/关键词匹配)

    def test_fw_flow_graph_highlight(self):
        r = flow_graph("RLOS", sop="SOP-RLOS", step="4-D")
        self.assertTrue(r.get("fw"))
        self.assertIn("classDef highlight", r["mermaid"])
        self.assertTrue(r["loc"]["nodes"])                 # FW drawio 页节点被高亮
        # RLOS 4-D 命中节点全为高危/跳转 → 走 *_hl 组合类 (2026-08-31)
        cls_line = [l for l in r["mermaid"].splitlines()
                    if l.startswith("  class ") and
                    (l.rstrip().endswith("highlight") or l.rstrip().endswith("_hl"))]
        self.assertTrue(cls_line)


class TestStepLocR800(unittest.TestCase):
    """R800 步骤图 → r800_* 伪页面定位 (2026-08-28 四库接入)。"""

    def test_r800_step_map(self):
        # R800 AU_AIS 多分段: 4-A 分流首步, 4-B 支路盘段首
        loc = _step_loc("AU_AIS", "4-B", sop="SOP-AU_AIS-R800")
        self.assertIsNotNone(loc)
        self.assertEqual(loc["pages"], ["r800_au_ais"])   # R800 drawio 页 (r800_<code>)

    def test_r800_flow_graph(self):
        r = flow_graph("AU_AIS", sop="SOP-AU_AIS-R800", step="4-B")
        self.assertTrue(r.get("mermaid"))
        self.assertTrue(r["loc"]["nodes"])


class TestHighlightBlend(unittest.TestCase):
    """高亮 × 类型类组合 (2026-08-31): 高危节点高亮不得被 danger 类整组压制。"""

    @staticmethod
    def _class_assigns(mermaid):
        """收集 class 赋值行 → {类名: 节点 id 集} (classDef 行不匹配)。"""
        out = {}
        for l in mermaid.splitlines():
            mm = re.match(r"\s*class\s+([\w,]+)\s+(\w+)\s*$", l)
            if mm:
                out.setdefault(mm.group(2), set()).update(mm.group(1).split(","))
        return out

    def test_risk_node_highlight_uses_combined_class(self):
        # OTU_LOF 4-C「对端线路盘波分侧光口硬环回」: 高亮收紧后只点当前步骤节点
        # (单高危节点, 与 4-D 本端环回区分), 该节点须发 danger_hl 组合类,
        # 且不得同节点双发 highlight+danger (mermaid 后赋值者覆盖 → 高亮不可见)
        loc = _step_loc("OTU_LOF", "4-C")
        self.assertEqual(len(loc["nodes"]), 1, "只点当前走到的高危节点")
        m = flow_graph("OTU_LOF", step="4-C")["mermaid"]
        self.assertIn("classDef danger_hl", m)
        ca = self._class_assigns(m)
        self.assertEqual(ca["danger_hl"], set(loc["nodes"]),
                         "当前高危节点须命中 danger_hl")
        for k in ("danger", "highlight", "jump", "done"):
            self.assertFalse(ca["danger_hl"] & ca.get(k, set()),
                             f"danger_hl 节点不得再发 {k} (双类压制)")

    def test_near_far_risk_steps_pick_own_nodes(self):
        # 对端/本端同构高危句 (4-C vs 4-D) 必须各点各的节点, 不得互相带上
        c = _step_loc("OTU_LOF", "4-C")["nodes"]
        d = _step_loc("OTU_LOF", "4-D")["nodes"]
        self.assertEqual(len(c), 1)
        self.assertEqual(len(d), 1)
        self.assertNotEqual(c, d)

    def test_pure_highlight_for_plain_nodes(self):
        # 非高危步骤 (4-B 光功率) 落普通节点, 仍走纯 highlight
        m = flow_graph("OTU_LOF", step="4-B")["mermaid"]
        ca = self._class_assigns(m)
        self.assertTrue(ca.get("highlight"), "普通节点仍须有纯 highlight")

    def test_no_highlight_render_has_no_blend_classdefs(self):
        # 非高亮渲染 (无 step) 不出现 *_hl classDef, 输出与旧版逐字节一致
        m = flow_graph("OTU_LOF")["mermaid"]
        self.assertNotIn("_hl", m)


if __name__ == "__main__":
    unittest.main()
