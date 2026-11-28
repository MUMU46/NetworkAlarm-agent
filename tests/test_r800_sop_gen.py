# -*- coding: utf-8 -*-
"""r800_sop_gen 单元测试 (R800 第四库生成链回归, 2026-08-28)。

覆盖: 四库撞码 -R800 后缀 / 无显式续步条件的结构推进分支补齐 (G0 黑洞修复) /
多分段分流首步段首对位。生成骨架承 ct_sop_gen, 机制件复用 fw_sop_gen。
"""
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))

import r800_sop_gen as g  # noqa: E402


class TestSafeName(unittest.TestCase):
    def test_collision_suffix_r800(self):
        # OTN 库已有 SOP-AU_AIS → R800 撞码必须加 -R800 (四库遮蔽防护)
        self.assertEqual(g.safe_name("AU_AIS"), "SOP-AU_AIS-R800")

    def test_unique_code_plain(self):
        # R800 独有码不加后缀
        self.assertEqual(g.safe_name("FLEXE_LOF"), "SOP-FLEXE_LOF")

    def test_slash_normalized(self):
        self.assertEqual(g.safe_name("SCK_LOS/SCLK_LOS"), "SOP-SCK_LOS_SCLK_LOS-R800")


class TestStructAdvanceBranch(unittest.TestCase):
    """无显式续步条件步骤 (仅终态分支) 必须补结构推进分支, 否则向导黑洞 (G0)。"""

    def _gen(self, steps_text):
        e = {"name": "T_ALM", "number": 1, "page": 1, "severity": "紧急",
             "subsections": {"含义": "测试用告警。", "处理步骤": steps_text}}
        return g.gen_sop(e)

    def test_terminal_only_step_gets_advance(self):
        # 步骤1 含「仍存在➔步骤4(升级)」→ 终态分支无续步 → 补推进到 4-B
        md = self._gen(
            "1. 排查链路问题。若告警仍存在，➔步骤4。\n"
            "2. 检查配置。\n"
            "3. 拔插机盘。\n"
            "4. 汇总信息，联系烽火通信售后维护工程师。")
        self.assertIn("本步处置完成且未出现上述升级情形 → 进入**步骤 4-B**", md)

    def test_default_next_no_advance(self):
        # 无 goto 步骤由 step_branches 默认「已消除/未消除→下一步」承接, 不补推进
        md = self._gen(
            "1. 排查链路问题，检查端口状态。\n"
            "2. 汇总信息，联系烽火通信售后维护工程师。")
        self.assertNotIn("[结构推进]", md)


class TestMultisegDispatch(unittest.TestCase):
    def test_dispatch_targets_segment_firsts(self):
        e = {"name": "T_MS", "number": 2, "page": 2, "severity": "主要",
             "subsections": {"含义": "测试多分段。", "处理步骤":
                 "【处理步骤-支路盘告警】\n"
                 "1. 进入网管查看T_MS告警。\n"
                 "2. 拔插告警支路盘。若告警仍存在，➔步骤3。\n"
                 "3. 更换告警支路盘。若告警仍存在，➔步骤4。\n"
                 "4. 汇总信息，联系烽火通信售后维护工程师。\n"
                 "【处理步骤-线路盘告警】\n"
                 "1. 进入网管查看T_MS告警。\n"
                 "2. 环回定位。若告警仍存在，➔步骤3。\n"
                 "3. 汇总信息，联系烽火通信售后维护工程师。\n"}}
        md = g.gen_sop(e)
        self.assertIn("处理步骤-支路盘告警 → 进入**步骤 4-B**", md)
        # 线路盘段首: 升级步被剔出 main_steps 后段首按 main_steps 位次推导
        # (dispatch + 支路3步 + 线路升级步剔除 → 线路段首位次 4 → 4-E)
        self.assertIn("处理步骤-线路盘告警 → 进入**步骤 4-E**", md)
        # 段末步 (4-D 支路段末) 不得跨段推进到线路盘段首
        self.assertNotIn("进入**步骤 4-E** `[结构推进]`", md)


if __name__ == "__main__":
    unittest.main()
