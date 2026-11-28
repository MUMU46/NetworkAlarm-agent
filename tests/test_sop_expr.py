# -*- coding: utf-8 -*-
"""sop_expr AI 表述缓存层测试: 校验器规则逐条 + overlay 命中/回落 + 真实图冒烟。"""
import json
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))

import sop_expr  # noqa: E402

HAS_OTU_LOF = (_ROOT / "tools/sop_graph/SOP-OTU_LOF-OTU帧丢失告警处理.json").is_file()
HAS_CACHE = (_ROOT / "tools/sop_graph_expr/OTN/SOP-OTU_LOF-OTU帧丢失告警处理.json").is_file()


class CheckActionsTest(unittest.TestCase):
    """确定性校验器: 每条规则 正例 + 违例。"""

    ORIG = ["1. 【网管】查询 网管＞配置＞OTU 管理 中**线路盘**的接收光功率，对照 -18dBm 门限。",
            "2. 若异常，按 [[OTU_LOF]] 处理流程更换光模块。"]

    def _ok(self, new):
        self.assertEqual(sop_expr.check_actions(self.ORIG, new), [])

    def _bad(self, new, keyword):
        v = sop_expr.check_actions(self.ORIG, new)
        self.assertTrue(v and any(keyword in x for x in v),
                        f"期望违例含「{keyword}」, 实得 {v}")

    def test_identical_pass(self):
        self._ok(list(self.ORIG))

    def test_smooth_rewrite_pass(self):
        """典型合法润色: 措辞通顺化, 全部锚点保留。"""
        self._ok(["1. 【网管】进入 网管＞配置＞OTU 管理 查询**线路盘**的接收光功率当前值，并与 -18dBm 门限对照。",
                  "2. 若确认异常，参照 [[OTU_LOF]] 的处理流程，更换光模块。"])

    def test_count_change(self):
        self._bad([self.ORIG[0]], "条数")

    def test_number_lost(self):
        new = [self.ORIG[0].replace("-18", "-"), self.ORIG[1]]
        self._bad(new, "数字")

    def test_number_added(self):
        self._bad([self.ORIG[0] + "（约 30 秒后复测）", self.ORIG[1]], "新增数字")

    def test_tag_lost(self):
        self._bad([self.ORIG[0].replace("【网管】", "在网管侧"), self.ORIG[1]], "标记丢失")

    def test_tag_added(self):
        self._bad(["1. 【下站】" + self.ORIG[0][3:], self.ORIG[1]], "新增标记")

    def test_ref_lost(self):
        self._bad([self.ORIG[0], self.ORIG[1].replace("[[OTU_LOF]]", "OTU_LOF")], "标记丢失")

    def test_menu_path_changed(self):
        self._bad([self.ORIG[0].replace("网管＞配置＞OTU 管理", "网管＞配置＞OTU参数"),
                   self.ORIG[1]], "菜单路径")

    def test_quoted_path_survives_sentence_rewrite(self):
        """引号菜单路径嵌长句: 句子其余部分改写、路径本体不变 → 应通过
        (整句 token 假阳性回归, CT/R800 170 条教训)。"""
        orig = ["1. 在网管主界面中右键单击逻辑树中的目标网元，从快捷菜单中选择“性能”＞“清网元性能”，观察15分钟。"]
        new = ["1. 在网管主界面的逻辑树中右键单击目标网元，从快捷菜单中选择“性能”＞“清网元性能”，持续观察15分钟。"]
        self.assertEqual(sop_expr.check_actions(orig, new), [])

    def test_quoted_path_renamed(self):
        orig = ["1. 从快捷菜单中选择“性能”＞“清网元性能”，观察15分钟。"]
        new = ["1. 从快捷菜单中选择“性能”＞“清除性能”，观察15分钟。"]
        self.assertTrue(sop_expr.check_actions(orig, new))

    def test_code_lost(self):
        self._bad([self.ORIG[0], self.ORIG[1].replace("OTU_LOF", "OTU-LOF")], "告警码")

    def test_code_added(self):
        self._bad([self.ORIG[0], self.ORIG[1] + " 并核查 ODU_AIS。"], "新增告警码")

    def test_risk_word_lost(self):
        new = [self.ORIG[0], self.ORIG[1].replace("更换光模块", "处理光模块")]
        self._bad(new, "高危词")

    def test_ratio_bounds(self):
        self._bad(["1. 查。" * 1, "2. 换。"], "长度比")
        self._bad([self.ORIG[0] * 4, self.ORIG[1] * 4], "长度比")

    def test_bold_reduced(self):
        self._bad([self.ORIG[0].replace("**线路盘**", "线路盘"), self.ORIG[1]], "加粗")

    def test_renumber(self):
        self._bad(["2. " + self.ORIG[0][3:], "1. " + self.ORIG[1][3:]], "编号")


class OrigActionsTest(unittest.TestCase):
    """图 JSON → 视图 id 原文定位 (步骤/子流程行/未知)。"""

    G = {"meta": {"sop_id": "SOP-X_TEST-测试"},
         "steps": [{"id": "4-A", "actions": ["1. 查询。"], "title": "A"}],
         "subflows": {"4-A-1": {"rows": [
             {"no": "1", "action": "实测光功率"},
             {"no": "2", "action": ""}, {"action": "无编号行"}]}}}

    def test_step(self):
        self.assertEqual(sop_expr.orig_actions(self.G, "4-A"), ["1. 查询。"])

    def test_row_by_no(self):
        self.assertEqual(sop_expr.orig_actions(self.G, "4-A-1#1"), ["实测光功率"])

    def test_row_by_index_when_no_missing(self):
        self.assertEqual(sop_expr.orig_actions(self.G, "4-A-1#3"), ["无编号行"])

    def test_empty_row_and_unknown(self):
        self.assertIsNone(sop_expr.orig_actions(self.G, "4-A-1#2"))
        self.assertIsNone(sop_expr.orig_actions(self.G, "9-Z"))
        self.assertIsNone(sop_expr.orig_actions(self.G, "3.2"))


class ApplyExprTest(unittest.TestCase):
    """overlay: 命中替换 + 原文保留; 失配/手改缓存回落。"""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.g = {"meta": {"sop_id": "SOP-X_TEST-测试"},
                  "steps": [{"id": "4-A", "actions": ["1. 查询 -18dBm。"], "title": "A"}],
                  "subflows": {}}
        h = sop_expr.unit_hash(["1. 查询 -18dBm。"])
        cache = {"prompt_version": sop_expr.PROMPT_VERSION,
                 "units": {"4-A": {"hash": h,
                                   "actions": ["1. 查询当前值, 对照 -18dBm 门限。"]}}}
        d = self.root / "OTN"
        d.mkdir(parents=True)
        (d / "SOP-X_TEST-测试.json").write_text(
            json.dumps(cache, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_hit(self):
        peek = {"step": {"id": "4-A", "actions": ["1. 查询 -18dBm。"], "title": "A"}}
        self.assertTrue(sop_expr.apply_expr(self.g, peek, root=self.root))
        st = peek["step"]
        self.assertEqual(st["actions"], ["1. 查询当前值, 对照 -18dBm 门限。"])
        self.assertEqual(st["orig"]["actions"], ["1. 查询 -18dBm。"])
        self.assertTrue(st["expr"])

    def test_hash_mismatch_falls_back(self):
        g2 = {"meta": self.g["meta"],
              "steps": [{"id": "4-A", "actions": ["1. 改过的原文。"], "title": "A"}],
              "subflows": {}}
        peek = {"step": {"id": "4-A", "actions": ["1. 改过的原文。"]}}
        self.assertFalse(sop_expr.apply_expr(g2, peek, root=self.root))

    def test_hand_edited_cache_revalidated(self):
        p = self.root / "OTN" / "SOP-X_TEST-测试.json"
        cache = json.loads(p.read_text(encoding="utf-8"))
        cache["units"]["4-A"]["actions"] = ["编造 99dBm 门限"]   # 破坏校验
        p.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        sop_expr._CACHE_MEMO.clear()
        peek = {"step": {"id": "4-A", "actions": ["1. 查询 -18dBm。"]}}
        self.assertFalse(sop_expr.apply_expr(self.g, peek, root=self.root))
        self.assertNotIn("orig", peek["step"])

    def test_no_step_or_no_cache(self):
        self.assertFalse(sop_expr.apply_expr(self.g, {"step": None}, root=self.root))
        self.assertFalse(sop_expr.apply_expr(
            self.g, {"step": {"id": "9-Z", "actions": ["x"]}}, root=self.root))
        g3 = {"meta": {"sop_id": "SOP-NONE"}, "steps": [], "subflows": {}}
        self.assertFalse(sop_expr.apply_expr(
            g3, {"step": {"id": "4-A", "actions": ["x"]}}, root=self.root))


@unittest.skipUnless(HAS_OTU_LOF, "无 OTU_LOF 步骤图")
class OtulofSmokeTest(unittest.TestCase):
    """真实图冒烟: gen_units 键形态 + (有缓存时) apply 覆盖率与逐条复验。"""

    def setUp(self):
        self.g = json.loads((_ROOT / "tools/sop_graph/"
                             "SOP-OTU_LOF-OTU帧丢失告警处理.json").read_text("utf-8"))

    def test_gen_units_key_shapes(self):
        units = sop_expr.gen_units(self.g)
        self.assertIn("4-A", units)
        self.assertTrue(any("#" in k for k in units), "应包含子流程行键 (如 4-B-1#1)")

    @unittest.skipUnless(HAS_CACHE, "无 OTU_LOF 表述缓存 (未跑 sop_expr_gen)")
    def test_cache_units_all_valid(self):
        cache = json.loads((_ROOT / "tools/sop_graph_expr/OTN/"
                            "SOP-OTU_LOF-OTU帧丢失告警处理.json").read_text("utf-8"))
        units = sop_expr.gen_units(self.g)
        self.assertEqual(cache["prompt_version"], sop_expr.PROMPT_VERSION)
        bad = []
        for vid, u in cache["units"].items():
            orig = units.get(vid)
            if orig is None or u.get("hash") != sop_expr.unit_hash(orig):
                bad.append(f"{vid}: 原文漂移")
            elif sop_expr.check_actions(orig, u["actions"]):
                bad.append(f"{vid}: 校验不过")
        self.assertEqual(bad, [], f"缓存与图数据失配: {bad[:5]}")


if __name__ == "__main__":
    unittest.main()
