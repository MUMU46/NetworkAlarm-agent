# -*- coding: utf-8 -*-
"""_action_ask 展示层契约: 箭头头段动词守卫 (动作在前形态保主句, 条件在前形态维持剥头)。"""
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))

from sop_wizard import _action_ask  # noqa: E402

OTU_LOF_ACT = ("【网管】修改配置使两端一致（对齐到同一业务类型 / 同一 FEC 类型）"
               "→ 等待告警刷新 → 回检 OTU_LOF。`[运维补充] 配置变更属配置下发`")


class TestActionAsk(unittest.TestCase):
    def test_action_first_form_keeps_main_clause(self):
        ask = _action_ask(OTU_LOF_ACT)
        self.assertIn("修改配置使两端一致", ask)      # 写动作主句保留 (缺陷修复点)
        self.assertNotIn("等待告警刷新", ask)         # 后续说明不进问句
        self.assertNotIn("网管】", ask)               # 位置标记剥离不回归 (ask 自身格式含【)

    def test_condition_first_form_still_stripped(self):
        ask = _action_ask("若告警仍存在 → 更换线路盘并观察")
        self.assertIn("更换线路盘", ask)
        self.assertNotIn("若告警仍存在", ask)

    def test_noun_head_without_verb_still_stripped(self):
        ask = _action_ask("光功率异常 → 调整衰减器使收光正常")
        self.assertIn("调整衰减器", ask)
        self.assertNotIn("光功率异常", ask)

    def test_plain_action_unchanged(self):
        self.assertIn("清洁光纤连接器", _action_ask("清洁光纤连接器"))

    def test_empty_falls_back(self):
        self.assertIn("执行上述动作", _action_ask("【网管】"))


if __name__ == "__main__":
    unittest.main()
