# -*- coding: utf-8 -*-
"""fw_sop_gen + flowlib 高危/清洗纯函数单元测试 (生成链回归底线, 2026-08-21)。

覆盖: 变体点号归一 / 高危词表单一来源判定(引用剥离·可插拔·描述性短语) /
『4』项目符乱码清洗 / NOP 正常场景出口 / 环回诊断模板 / 步骤解析。
这些行为此前仅靠全量重建+人眼 diff 回归 (极性提取历史上修过 5 轮)。
"""
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))

from flowlib import high_risk_hit, HIGH_RISK_KEYWORDS  # noqa: E402
from fw_sop_gen import (  # noqa: E402
    clean_code_dots, preprocess_steps_text, parse_steps,
    NOP_RE, NOP_SCENE_RE, _risk_hit,
    extract_gotos,
)
from fw_sop_gen import _step_branches_core  # noqa: E402


class TestCleanCodeDots(unittest.TestCase):
    def test_wrap_dots(self):
        self.assertEqual(clean_code_dots("产生.MS_EXC.的复用段误码过大"), "产生MS_EXC的复用段误码过大")

    def test_trailing_dot_before_slash(self):
        # 中文字符后无 \b 词边界 (中文亦属 \w), 前导不用 \b 是关键
        self.assertEqual(clean_code_dots("产生AIS./AIS告警"), "产生AIS/AIS告警")

    def test_trailing_dot_cn(self):
        self.assertEqual(clean_code_dots("参照IOP_LOW.处理"), "参照IOP_LOW处理")

    def test_normal_sentence_kept(self):
        self.assertEqual(clean_code_dots("接收端通常设为15dB。"), "接收端通常设为15dB。")


class TestHighRiskHit(unittest.TestCase):
    def test_bare_replace(self):
        self.assertTrue(high_risk_hit("更换A站提取线路时钟的光盘"))

    def test_quoted_check_context_not_risk(self):
        self.assertFalse(high_risk_hit("检查是否执行了“关激光器”网管控制命令"))

    def test_quoted_menu_path_is_risk(self):
        self.assertTrue(high_risk_hit("选择“控制命令”＞“两纤/四纤复用段保护倒换控制”＞“倒换”"))

    def test_pluggable_adjective(self):
        self.assertFalse(high_risk_hit("确认告警单盘是否支持可插拔光模块"))

    def test_descriptive_alarm_phrase(self):
        self.assertFalse(high_risk_hit("检查备用通道业务是否有触发倒换操作的告警"))

    def test_descriptive_paren(self):
        self.assertFalse(high_risk_hit("按其处理步骤清除（PM_BIP8_SD-主流程，含多波排查、换盘等）"))

    def test_real_risk_ops(self):
        for t in ("重新插拔告警机盘", "持续执行倒换指令", "通过修改配置进行状态修复",
                  "通过网管清除倒换操作，恢复主用状态"):
            self.assertTrue(high_risk_hit(t), t)

    def test_keywords_union(self):
        # 裸词层与规则复合词都在同一来源里 (三处词表合一的底线)
        for kw in ("更换", "倒换", "自环", "下电", "关电", "软件升级", "重启单盘", "修改配置"):
            self.assertIn(kw, HIGH_RISK_KEYWORDS, kw)


class TestPreprocessStepsText(unittest.TestCase):
    def test_bullet4_inline(self):
        self.assertEqual(preprocess_steps_text("检查误码。 4 是：参照RS_BBE处理。"),
                         "检查误码。是：参照RS_BBE处理。")

    def test_bullet4_line_start(self):
        self.assertEqual(preprocess_steps_text("若告警仍存在，➔步骤4。\n4 否：➔步骤4。"),
                         "若告警仍存在，➔步骤4。\n否：➔步骤4。")

    def test_menu_arrow_fullwidth(self):
        out = preprocess_steps_text('选择“控制命令”→“保护倒换控制”')
        self.assertIn("＞", out)
        self.assertNotIn('”→“', out)

    def test_manual_ref_line(self):
        # 2026-08-28 FW 复核: 页脚页码行(3-121 等)是伪引用 (非正文指向),
        # 由「参见手册条目」改写改为直接删除
        self.assertEqual(preprocess_steps_text("3-121"), "")

    def test_step_number_4_not_stripped(self):
        # 编号行「4. 」不受『4』清洗影响
        self.assertEqual(preprocess_steps_text("4. 将对端线路侧光口自环"), "4. 将对端线路侧光口自环")


class TestParseSteps(unittest.TestCase):
    def test_numbered(self):
        steps = parse_steps("1. 查看告警。\n2. 检查光功率。")
        self.assertEqual([n for n, _ in steps], [1, 2])
        self.assertIn("光功率", steps[1][1])

    def test_paren_numbered(self):
        steps = parse_steps("1) 查看告警。")
        self.assertEqual(steps[0][0], 1)


class TestBranchesCore(unittest.TestCase):
    STEPS = [("1", "查看告警。"), ("2", "检查是否为正常需求。非正常需求，设置成自动倒换。"),
             ("3", "联系烽火售后。")]

    def test_nop_scene_branch(self):
        crit, brs = _step_branches_core(self.STEPS[1][1], 1, self.STEPS, ["3"], "第 7 节 升级兜底")
        self.assertIn("正常", crit)
        self.assertTrue(any("无需处理" in b for b in brs), brs)
        self.assertTrue(any("处理结束" in b for b in brs), brs)

    def test_nop_re(self):
        self.assertTrue(NOP_RE.search("属于计划内测试，无需处理"))
        self.assertFalse(NOP_RE.search("更换机盘"))
        self.assertTrue(NOP_SCENE_RE.search("检查下发强制倒换配置是否为正常需求"))

    def test_loop_diagnostic_template(self):
        crit, brs = _step_branches_core("对 OTU(B) 盘进行波分侧硬环回", 0,
                                        [("1", "硬环回")], [], "步骤 4-B")
        self.assertIn("环回", crit)
        self.assertEqual(len(brs), 2)
        self.assertIn("解除环回", brs[0])          # 消失侧必须继续定位, 不得处理结束
        self.assertIn("仍存在", brs[1])

    def test_goto_resolves_next(self):
        crit, brs = _step_branches_core("操作后，若告警仍存在，➔步骤2。", 0,
                                        self.STEPS, ["3"], "步骤 4-B")
        joined = " ".join(brs)
        self.assertIn("4-B", joined)               # ➔步骤2 → SOP 步骤 4-B


class TestRiskHitAlias(unittest.TestCase):
    def test_alias(self):
        # fw_sop_gen._risk_hit 即 flowlib.high_risk_hit (单一来源)
        self.assertIs(_risk_hit, high_risk_hit)


class TestGotoDisambiguation(unittest.TestCase):
    def test_same_cond_diff_target_get_distinct_cond(self):
        # 「是:拔插光模块。仍存在→步4 / 否:拔插机盘。仍存在→步5」: 两个 goto 条件雷同
        # 但前置动作不同 —— 提取后条件必须带上各自动作, 否则向导选项无法区分 (2026-08-21)
        content = ("检查告警光口的光模块是否可插拔。 是：拔插告警光口的光模块。"
                   "操作后，若告警仍存在，➔步骤4。 否：拔插告警机盘。操作后，若告警仍存在，➔步骤5。")
        gotos = extract_gotos(content)
        conds = [g[0] for g in gotos]
        self.assertEqual(len(conds), 2)
        self.assertNotEqual(conds[0], conds[1], "同条件不同去向必须被动作区分")
        self.assertIn("光模块", conds[0])
        self.assertIn("机盘", conds[1])

    def test_single_goto_cond_kept(self):
        gotos = extract_gotos("检查光功率。操作后，若告警仍存在，➔步骤2。")
        self.assertEqual(len(gotos), 1)
        self.assertIn("仍存在", gotos[0][0])

    def test_single_goto_not_confused_by_title_word(self):
        # 2026-08-21 RLOS 回归: 单 goto 的「若无光功率或光功率过低，说明…➔步骤5」——
        # 标题句「是否正常」不得覆盖本子句极性(曾错配 pos、cond 取标题+页眉)
        content = ("在ODF架上使用光功率计检测告警光口的接收光功率是否正常。"
                   " 若无光功率或光功率过低，说明光纤线路故障或对端设备发送故障，➔步骤5。")
        gotos = extract_gotos(content)
        self.assertEqual(len(gotos), 1)
        cond, tgt, side = gotos[0]
        self.assertIn("无光功率", cond)
        self.assertEqual(tgt, 5)
        self.assertEqual(side, "neg")

    def test_preprocess_strips_header_line(self):
        out = preprocess_steps_text("在ODF架上检测接收光功率是否正常。\n"
                                    "FonsWeaver 780C / D/ E 自动交换光网络节点设备告警与性能参考\n"
                                    "若无光功率或光功率过低，➔步骤5。")
        self.assertNotIn("FonsWeaver", out)
        self.assertIn("无光功率", out)


class TestJudgmentStepOptions(unittest.TestCase):
    """判断步「检查…是否X。是：动作。若告警仍存在，➔N / 否：动作。若告警仍存在，➔M」:
    选项须承载判断结果词(可拔插/不可拔插)+动作回检括注, 不得再用动作句整句
    (OTRX_ABSENT 4-B / LASER_CCT 4-C 同型, 2026-08-21 对齐 OTN 判断步选项风格)。"""

    def test_otrx_absent_judgment_options(self):
        content = ("检查告警光口的光模块是否可拔插。 是：重新安装光模块。若告警仍存在，"
                   "➔步骤3。 否：拔插告警机盘。若告警仍存在，➔步骤4。")
        gotos = extract_gotos(content)
        conds = [g[0] for g in gotos]
        self.assertEqual(conds, ["可拔插（重新安装光模块后仍存在）",
                                 "不可拔插（拔插告警机盘后仍存在）"])

    def test_laser_cct_operation_after_recheck(self):
        content = ("检查确认告警光口的光模块是否可插拔。 是：拔插告警光口的光模块。"
                   "操作后，若告警仍存在，➔步骤4。 否：拔插告警机盘。操作后，若告警仍存在，➔步骤5。")
        gotos = extract_gotos(content)
        conds = [g[0] for g in gotos]
        self.assertEqual(conds, ["可插拔（拔插告警光口的光模块后仍存在）",
                                 "不可插拔（拔插告警机盘后仍存在）"])
        # 2026-08-28 极性修复: goto 条件从句自含「仍存在」= 处置后回检的负向侧,
        # 前置是/否标记只精炼条件不覆盖极性 —— 两向都 neg, 消失侧由
        # _step_branches_core 补「该侧告警消失→处理结束」出口
        # (旧行为 [pos, neg] 使消失出口缺失, LASER_CCT 4-C 判断菱形无消除侧)
        self.assertEqual([g[2] for g in gotos], ["neg", "neg"])

    def test_judge_crit_question(self):
        from fw_sop_gen import _judge_crit
        self.assertEqual(_judge_crit("检查告警光口的光模块是否可拔插。 是：重新安装光模块。"),
                         "告警光口的光模块是否可拔插")
        # 菜单路径/长句头不作判断标准, 回退原文条件判断
        self.assertEqual(_judge_crit("进入网元管理器界面，在操作树上单击“运维调测”→“光功率管理”"
                                     "查看门限值设置是否合理。"),
                         "该步执行后按操作内容原文条件判断")
        self.assertEqual(_judge_crit("检查该槽位上对应的机盘与网管配置是否一致。"),
                         "该槽位上对应的机盘与网管配置是否一致")


if __name__ == "__main__":
    unittest.main()
