# -*- coding: utf-8 -*-
"""flowlib 共享库单元测试 (高危识别 / Page 构建器契约)。"""
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))

from flowlib import (  # noqa: E402
    Page, STYLE_ACTION, STYLE_DECISION, STYLE_HIGH_RISK,
    detect_high_risk, HIGH_RISK_RULES,
)
import flowlib  # noqa: E402  模块属性引用 (gen_flow_library 重赋值 PAGE_IDS 时 from-import 绑定会失效)


class TestDetectHighRisk(unittest.TestCase):
    def test_plain_action_untouched(self):
        st, attrs = detect_high_risk("检查光功率是否正常", STYLE_ACTION, None)
        self.assertEqual(st, STYLE_ACTION)

    def test_keyword_hit(self):
        st, attrs = detect_high_risk("对光口进行环回", STYLE_ACTION, None)
        self.assertEqual(st, STYLE_HIGH_RISK)
        self.assertEqual(attrs["risk_level"], "high")
        self.assertIn("环回", attrs["risk_note"])

    def test_keyword_gap_fallback_noun(self):
        # 历史教训: 「更换告警机盘」不命中「更换机盘」关键词, 必须靠兜底名词规则命中
        st, attrs = detect_high_risk("更换告警机盘", STYLE_ACTION, None)
        self.assertEqual(st, STYLE_HIGH_RISK)
        self.assertIn("更换", attrs["risk_note"])

    def test_inspect_not_swap(self):
        st, _ = detect_high_risk("检查光缆完好情况", STYLE_ACTION, None)
        self.assertEqual(st, STYLE_ACTION)

    def test_decision_node_never_flagged(self):
        st, _ = detect_high_risk("是否环回?", STYLE_DECISION, None)
        self.assertEqual(st, STYLE_DECISION)

    def test_rules_have_keywords(self):
        self.assertTrue(all(kws for kws, _ in HIGH_RISK_RULES))


class TestPage(unittest.TestCase):
    def setUp(self):
        # 注入占位 PAGE_IDS/PAGE_NAMES (与 gen_flow_library 生成前注入同机制)
        flowlib.PAGE_IDS.update({"t_main": "page_t_main", "index_alpha": "page_index_alpha"})
        flowlib.PAGE_NAMES.update({"t_main": "测试页"})

    def test_unique_ids_and_return_node(self):
        p = Page("t_main")
        a = p.add_node("开始", "style-a", x=0, y=0)
        b = p.add_node("结束", "style-b", x=100, y=100)
        p.add_edge(a, b, label="是")
        ids = [c.get("id") for c in p.cells]
        self.assertEqual(len(ids), len(set(ids)))
        d = p.build()
        self.assertEqual(d.get("id"), "page_t_main")
        # 内容页默认注入返回索引节点
        labels = [el.get("label") for el in d.findall(".//UserObject")]
        self.assertIn("返回告警索引-字母序", labels)

    def test_return_node_suppressed(self):
        p = Page("t_main")
        p.return_node = False
        p.add_node("开始", "style-a", x=0, y=0)
        d = p.build()
        labels = [el.get("label") for el in d.findall(".//UserObject")]
        self.assertNotIn("返回告警索引-字母序", labels)

    def test_link_userobject(self):
        p = Page("t_main")
        p.add_node("跳转", "style-j", x=0, y=0, link="t_main")
        d = p.build()
        uos = [el for el in d.findall(".//UserObject") if el.get("label") == "跳转"]
        self.assertEqual(len(uos), 1)
        self.assertEqual(uos[0].get("link"), "data:page/id,page_t_main")

    def test_high_risk_auto_upgrade(self):
        p = Page("t_main")
        p.add_node("更换机盘", STYLE_ACTION, x=0, y=0)
        d = p.build()
        styles = [el.find("mxCell").get("style") for el in d.findall(".//UserObject")
                  if el.get("label") == "更换机盘"]
        self.assertEqual(styles[0], STYLE_HIGH_RISK)


if __name__ == "__main__":
    unittest.main()
