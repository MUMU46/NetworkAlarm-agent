# -*- coding: utf-8 -*-
"""sop_api 引擎级契约测试 (真实索引数据冒烟 + LLM 隔离)。"""
import os
import ssl
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))

import sop_api  # noqa: E402
import sop_assistant  # noqa: E402
from sop_diagnose import normalize_alarm as sop_diagnose_normalize  # noqa: E402

HAS_INDEX = (_ROOT / "tools/sop_graph/alarm_index.json").is_file()


def no_llm():
    """隔离 LLM: 强制走正则/字典回退, 测试不依赖外部服务与密钥。"""
    return patch.object(sop_assistant, "llm_config", lambda: ("", "", "gpt-4o-mini", "测试隔离"))


@unittest.skipUnless(HAS_INDEX, "缺少 tools/sop_graph/alarm_index.json (先跑 sop_graph_build)")
class TestDiagnoseContract(unittest.TestCase):
    def test_diagnose_shape_and_scoring(self):
        with no_llm():
            r = sop_api.diagnose(["OTU_LOF", "ODU_AIS", "SM_BDI", "PM_BDI"])
        self.assertIn("alarms", r)
        self.assertIsInstance(r["suppressed"], list)
        self.assertIsInstance(r["layered"], list)
        self.assertIn("fingerprints", r)
        self.assertTrue(r["candidates"])
        top = r["candidates"][0]
        self.assertIn("alarm", top)
        self.assertIn("score", top)
        self.assertTrue(0.0 <= top["score"] <= 1.0)
        self.assertTrue(top["sop"])  # 顶名候选必有 SOP
        for c in r["candidates"]:
            self.assertIn("severity", c)  # P1: 受控词表告警级别

    def test_diagnose_unknown_alarm_no_crash(self):
        with no_llm():
            r = sop_api.diagnose(["NOT_A_REAL_ALARM_CODE"])
        self.assertIn("candidates", r)


@unittest.skipUnless(HAS_INDEX, "缺少 tools/sop_graph/alarm_index.json (先跑 sop_graph_build)")
class TestWizardContract(unittest.TestCase):
    def test_wizard_new_and_quit(self):
        w = sop_api.wizard_new("OTU_LOF")
        self.assertIn("session_id", w)
        self.assertIn("meta", w)
        self.assertEqual(w["meta"]["alarms"][0], "OTU_LOF")
        pk = w["peek"]
        self.assertIsNotNone(pk["step"])  # OTU_LOF 有步骤 4 序列
        for key in ("id", "title", "position", "risk", "source", "escalate",
                    "actions", "criteria"):
            self.assertIn(key, pk["step"])  # 渲染契约 (audit RENDER_KEYS)
        self.assertTrue(pk["options"])
        a = sop_api.wizard_answer(w["session_id"], "q")
        self.assertEqual(a["terminal"], "ABORTED")
        self.assertIn("session_id", a)
        # 终态后本会话被清理 (不断言全局为空, 其他测试可能持有会话)
        self.assertNotIn(w["session_id"], sop_api.wizard_sessions()["sessions"])

    def test_wizard_new_unknown_alarm_code(self):
        w = sop_api.wizard_new("NOT_A_REAL_ALARM_XYZ")
        self.assertEqual(w.get("code"), "ALARM_NOT_FOUND")
        self.assertIn("error", w)

    def test_wizard_choices_for_multi_library(self):
        # 同名双库告警 (如 LOS) 未指定 choice 时返回 choices
        idx = sop_api._index()
        w = sop_api.wizard_new("LOS", choice=None)
        if len(idx["alarms"].get("LOS", [])) > 1:
            self.assertIn("choices", w)
        # 无论如何指定 choice=1 都能建会话或返回错误
        w2 = sop_api.wizard_new("LOS", choice=1)
        self.assertTrue("session_id" in w2 or "error" in w2)
        # 清理本测试创建的会话, 保持测试相互隔离
        if "session_id" in w2:
            sop_api.wizard_answer(w2["session_id"], "q")

    def test_report_on_terminal(self):
        w = sop_api.wizard_new("OTU_LOF")
        # 一路选第一个选项直至终态 (路径由引擎决定, 只验证报告契约)
        sid = w["session_id"]
        a = {"peek": w["peek"], "terminal": None}
        for _ in range(200):  # 与 sop_audit STEP_LIMIT 一致
            pk = a.get("peek") or {}
            if pk.get("ask"):
                a = sop_api.wizard_answer(sid, {"action_clear": True})
            else:
                a = sop_api.wizard_answer(sid, "1")
            if a.get("terminal"):
                break
        self.assertTrue(a.get("terminal"))
        sop_api.wizard_answer(sid, "q")  # 终态后会话已清, 兜底清理无害
        report = a.get("report") or {}
        self.assertIn("term", report)
        self.assertIn("trace", report)
        self.assertIsInstance(report["trace"], list)


@unittest.skipUnless(HAS_INDEX, "缺少 tools/sop_graph/alarm_index.json (先跑 sop_graph_build)")
class TestAssistantContract(unittest.TestCase):
    def test_natural_language_no_llm(self):
        with no_llm():
            r = sop_api.assistant("支路盘报 ODU_AIS，对端还有 SM_BDI")
        self.assertTrue(r["alarms"])
        known = set(sop_api._index().get("alarms", {}))
        for a in r["alarms"]:
            self.assertIn(a, known)  # 提取结果必须 ⊆ 已知告警键 (防幻觉)
        self.assertIn("diagnosis", r)

    def test_no_alarm_returns_note(self):
        with no_llm():
            r = sop_api.assistant("今天天气不错")
        self.assertEqual(r["alarms"], [])
        self.assertIn("note", r)

    def test_phenomenon_hints_on_unresolvable(self):
        # 解析不出告警代码时: 按现象关键词给推测候选, 且明确标注为推测(非精确解析)
        with no_llm():
            r = sop_api.assistant("业务中断了，光路不通")
        self.assertEqual(r["alarms"], [])
        self.assertTrue(r.get("hints"), "应有现象候选")
        labels = {h["label"] for h in r["hints"]}
        self.assertIn("业务中断/光路", labels)
        alarms = {a for h in r["hints"] for a in h["alarms"]}
        self.assertTrue({"OTU_LOF", "ODU_LOF", "RLOS", "LOS"} & alarms)
        self.assertIn("推测", r["hint_note"])     # 层级提示单独字段 (前端高亮行)
        self.assertIn("非精确", r["hint_note"])

    def test_local_extract_short_circuits_llm(self):
        # 2026-08-21: 本地优先短路 —— 正则/中文名命中告警且无未覆盖疑似词时不调 LLM;
        # 本地无命中才调 LLM。锁死该行为, 防止回归成「永远先等 LLM」。
        calls = []
        with patch.object(sop_assistant, "llm_config",
                          lambda: ("k", "http://127.0.0.1:9", "m", "t")):
            with patch.object(sop_assistant, "llm_extract_alarms",
                              lambda text, index: calls.append(text) or ["OTU_LOF"]):
                idx = sop_api._index()
                # 本地命中、无未覆盖疑似词 → LLM 不被调用
                out = sop_assistant.extract_alarms("OTU_LOF 伴随 ODU_AIS", idx)
                self.assertIn("OTU_LOF", out)
                self.assertEqual(calls, [], "本地命中且无未覆盖疑似词时不应调用 LLM")
                # 本地命中但疑似词已被命中告警解释 (帧丢失→OTU_LOF) → 不调
                calls.clear()
                sop_assistant.extract_alarms("OTU_LOF 帧丢失告警", idx)
                self.assertEqual(calls, [], "疑似词被已命中告警解释时不应调用 LLM")
                # 本地无命中 → LLM 被调用 (口语理解补充)
                calls.clear()
                sop_assistant.extract_alarms("完全没有告警码的口语描述", idx)
                self.assertEqual(len(calls), 1, "本地无命中时应调用 LLM")

    def test_uncovered_hint_word_supplements_llm(self):
        # 2026-08-21: 本地命中但存在未被解释的疑似告警词 (光功率) → 补调 LLM 并并集
        calls = []
        with patch.object(sop_assistant, "llm_config",
                          lambda: ("k", "http://127.0.0.1:9", "m", "t")):
            with patch.object(sop_assistant, "llm_extract_alarms",
                              lambda text, index: calls.append(text) or ["IOP_LOW"]):
                idx = sop_api._index()
                out = sop_assistant.extract_alarms("OTU_LOF 并且光功率太低", idx)
                self.assertEqual(len(calls), 1, "存在未覆盖疑似词时应补调 LLM")
                self.assertIn("OTU_LOF", out)
                self.assertIn("IOP_LOW", out, "LLM 补全的口语告警应并入结果")

    def test_symptom_layer_hints(self):
        # 2026-08-21: 现象词未命中时, 症状词→可能原因告警 (第二层兜底)
        with no_llm():
            r = sop_api.assistant("面板上红灯亮了")
        self.assertEqual(r["alarms"], [])
        hints = r.get("hints") or []
        self.assertTrue(hints)
        self.assertEqual(hints[0].get("layer"), "symptom")
        alarms = {a for h in hints for a in h["alarms"]}
        self.assertIn("FAIL", alarms)
        self.assertIn("可能原因", r["hint_note"])

    def test_common_layer_hints_for_noise(self):
        # 2026-08-21: 任何关键词都未命中 → 常见根因告警短清单 (第三层, 永远非空)
        with no_llm():
            r = sop_api.assistant("xyzqwe 无关文本 123")
        self.assertEqual(r["alarms"], [])
        hints = r.get("hints") or []
        self.assertTrue(hints, "永远给出候选, 不再裸报错")
        self.assertEqual(hints[0].get("layer"), "common")
        self.assertTrue(hints[0]["alarms"])
        self.assertIn("常见根因", r["hint_note"])
        self.assertIn("常见根因", hints[0]["label"])

    def test_dual_lib_candidates_tagged(self):
        # 2026-08-21: 同名双库告警诊断候选区分 OTN/FW, 各展开一条
        # 2026-08-27 三库接入: AU_AIS 三库同码 → OTN/FW/CT 各展开一条
        # 2026-08-28 四库接入: AU_AIS 四库同码 → OTN/FW/CT/R800 各展开一条
        r = sop_api.diagnose(["AU_AIS"])
        libs = sorted(c.get("lib", "") for c in r["candidates"] if c["alarm"] == "AU_AIS")
        self.assertIn("OTN", libs)
        self.assertIn("FW", libs)
        self.assertIn("CT", libs)
        self.assertIn("R800", libs)
        self.assertEqual(len([c for c in r["candidates"] if c["alarm"] == "AU_AIS"]), 4)

    def test_dual_lib_otn_first(self):
        # 同名双库告警同分展开时 OTN 优先展示 (2026-08-21 页面优先显示 OTN)
        for name in ("OTRX_ABSENT", "AU_AIS", "LOS"):
            r = sop_api.diagnose([name])
            dup = [c for c in r["candidates"] if c["alarm"] == name and c.get("lib") in ("OTN", "FW", "CT", "R800")]
            if len(dup) >= 2:
                self.assertEqual(dup[0]["lib"], "OTN", name)
                self.assertEqual(dup[1]["lib"], "FW", name)
            self.assertEqual([c["lib"] for c in dup], sorted([c["lib"] for c in dup],
                                                             key=lambda l: 0 if l == "OTN" else 1))

    def test_all_candidates_have_lib(self):
        r = sop_api.diagnose(["RLOS", "MS_EXC"])
        self.assertTrue(r["candidates"])
        for c in r["candidates"]:
            self.assertIn(c.get("lib"), ("OTN", "FW", "CT", "R800"), c)
            self.assertTrue(c.get("sop"))


@unittest.skipUnless(HAS_INDEX, "缺少 tools/sop_graph/alarm_index.json (先跑 sop_graph_build)")
class TestExtractionAccuracy(unittest.TestCase):
    """输入识别准确度回归 (2026-09-04 重点地市工单会话移植: 820 行工单人工核对
    所得四类误识别根因 —— 码形态归一/笔误/泛化名抢命中/惯用名缺映射 —— 的确定性修复)。"""

    def _extract(self, text):
        idx = sop_api._index()
        with no_llm():
            return sop_assistant.extract_alarms_detail(text, idx)

    def test_dash_and_lowercase_code_forms(self):
        # 横杠/小写归一: 旧版「OTU-LOF」被拆成 OTU/LOF 两词错配 LOF
        d = self._extract("OTU-LOF")
        self.assertEqual([x["alarm"] for x in d], ["OTU_LOF"])
        self.assertIn("OTU_LOF", [x["alarm"] for x in self._extract("otu_lof")])

    def test_typo_aliases(self):
        # 笔误归正: 工单全量编辑距离≤1扫描所得误码, 每个误码唯一候选
        for typo, want in (("OUT_LOF", "OTU_LOF"), ("TOU_LOF", "OTU_LOF"),
                           ("LIK_LOS", "LINK_LOS"), ("SM_DBI", "SM_BDI"),
                           ("DBL_FAI", "DBL_FAIL")):
            d = self._extract(typo)
            self.assertIn(want, [x["alarm"] for x in d], typo)
            self.assertIn("归正", d[0]["why"], typo)   # 依据留痕

    def test_field_alias_overrides_generic_steal(self):
        # 惯用名精确归位: 「连接信号丢失」不再被短词「信号丢失」抢到 LOS
        self.assertEqual([x["alarm"] for x in self._extract("连接信号丢失")], ["LINK_LOS"])
        # 「连接确认信号丢失」→ LOC (旧版被 LOS 抢走)
        self.assertEqual([x["alarm"] for x in self._extract("连接确认信号丢失")], ["LOC"])
        # 词序倒写「连接信号中断」→ LINK_DOWN
        self.assertIn("LINK_DOWN", [x["alarm"] for x in self._extract("连接信号中断")])

    def test_generic_name_blacklist(self):
        # 泛化名拉黑: 「过高告警/过低告警」共用后缀不再跨域抢命中
        got = [x["alarm"] for x in self._extract("温度过高告警")]
        self.assertNotIn("DCVOLOVER", got)     # 电压过高告警不得抢温度文本
        got = [x["alarm"] for x in self._extract("电压过低告警")]
        self.assertNotIn("TEMP_LOW", got)      # 温度过低告警不得抢电压文本

    def test_pointer_alias_multi_code(self):
        # 指针(调整)越限 → 正/负调整越限两码 (FW/CT 库)
        got = [x["alarm"] for x in self._extract("指针调整越限")]
        self.assertTrue({"AU_PPJE_ALARM", "AU_NPJE_ALARM"} <= set(got))

    def test_loopl_collision_keeps_exact(self):
        # 去下划线共键 (LOOP_L/LOOPL): 精确键优先, 不静默改写
        idx = sop_api._index()
        self.assertEqual([x["alarm"] for x in self._extract("LOOP_L")], ["LOOP_L"])
        self.assertEqual(sop_diagnose_normalize(idx, "LOOP_L"), "LOOP_L")
        self.assertEqual(sop_diagnose_normalize(idx, "LOOPL"), "LOOPL")
        self.assertEqual(sop_diagnose_normalize(idx, "OTU-LOF"), "OTU_LOF")

    def test_english_word_not_code(self):
        # 普通小写英文词无分隔符/数字 → 不进码匹配, 也不触发近邻归正
        self.assertEqual(self._extract("ping不通 switch故障"), [])

    def test_lowercase_code_with_alarm_context(self):
        # 小写码 + 紧邻「告警」放行 (820 行工单评测: 「上报fail告警」「闪报los告警」);
        # 裸小写词仍排除 (unm/mongodb 为网管进程名, 不得误识别为告警码 UNM)
        self.assertIn("FAIL", [x["alarm"] for x in self._extract("上报fail告警，拔插无效")])
        self.assertIn("LOS", [x["alarm"] for x in self._extract("E1盘闪报los告警")])
        self.assertEqual(self._extract("网管服务matrixdb，unm，mongodb 异常掉线"), [])

    def test_lowercase_noseparator_unique(self):
        # 无分隔符小写长 token 仅走去下划线唯一命中 (linklos→LINK_LOS, 行134);
        # 不进近邻/笔误链 —— 普通英文词 (switch/soanloss) 零误入
        d = self._extract("33槽1LN4 linklos，与45、46槽交叉盘link异常")
        self.assertIn("LINK_LOS", [x["alarm"] for x in d])
        self.assertIn("无分隔符", d[0]["why"])
        self.assertEqual(self._extract("手动清除了一些soanloss 相关的告警"), [])
        self.assertEqual(self._extract("ping不通 switch故障"), [])

    def test_field_alias_round2(self):
        # 2026-09-04 工单评测第二轮漏配: 现网惯用名补映射
        self.assertIn("FAIL", [x["alarm"] for x in self._extract("单盘上报设备故障告警")])
        got = [x["alarm"] for x in self._extract("无人操作情况下上报环回告警")]
        self.assertTrue({"LOOP", "LOOPL"} <= set(got))
        self.assertIn("OSW_FAIL", [x["alarm"] for x in self._extract("光开关切换失效告警")])
        got = [x["alarm"] for x in self._extract("1TN4上报远端缺陷告警")]
        self.assertIn("RDI", got)

    def test_phenomenon_keywords_round2(self):
        # 现象词兜底层补词 (48 行全 miss 聚类: 托管/上管/帧丢失/失锁/增益)
        idx = sop_api._index()
        def labels(text):
            return [h["label"] for h in sop_assistant.phenomenon_hints(text, idx)]
        self.assertIn("单盘脱管/通信", labels("EFCU单盘出现托管问题"))
        self.assertIn("单盘脱管/通信", labels("设备无法上管"))
        self.assertIn("业务中断/光路", labels("OTU2S盘上报LOF帧丢失告警"))
        self.assertIn("时钟同步", labels("单盘升级后频报PTP时钟失锁告警"))
        self.assertIn("光功率", labels("OA盘上报增益不足告警"))

    def test_phenomenon_negation_guard(self):
        # 否定守卫 (2026-09-05 工单现象级穷尽审查移植): 否定陈述不作现象命中;
        # 「错误码」≠误码; 软件同步(主备/缓存)不入时钟族; 正向载体与「无故」不误伤
        idx = sop_api._index()
        def labels(text):
            return [h["label"] for h in sop_assistant.phenomenon_hints(text, idx)]
        self.assertEqual(labels("排查没有光缆中断，环回测试排除我司设备问题"), [])
        self.assertEqual(labels("查看性能正常无误码"), [])
        self.assertEqual(labels("下载失败，错误码：命令下发错误"), [])
        self.assertNotIn("时钟同步", labels("主备同步异常：清理空间删除软件包时错误"))
        self.assertIn("时钟同步", labels("CKU线路时钟闪丢失"))
        # 同句否定+正向: 业务中断被剔除, 脱管保留
        got = labels("设备脱管，无业务中断")
        self.assertIn("单盘脱管/通信", got)
        self.assertNotIn("业务中断/光路", got)
        self.assertIn("单盘脱管/通信", labels("单盘无故脱管"))

    def test_field_alias_round3(self):
        # 2026-09-05 LLM 逐单复判差异落地: 口语告警名变体 12+2 组
        sop_api._index()
        def alarms(text):
            return [x["alarm"] for x in self._extract(text)]
        self.assertIn("CLKIN_LOS", alarms("UXU2上报输入时钟丢失"))
        self.assertIn("BAK_5V_FAIL", alarms("EMU上报备用5V电源告警"))
        self.assertIn("CARD_ABSENT", alarms("4TN2G板卡报不在位告警"))
        self.assertIn("PTP_CLOCK_UNLOCK", alarms("EOSC频报PTP时钟失锁"))
        self.assertIn("LASER_TF", alarms("波长模块发送失败"))
        self.assertIn("COMFAIL", alarms("68槽1LN4C2上报通信中断告警"))
        self.assertIn("FAIL", alarms("XSADA16盘报Failed告警"))
        self.assertIn("OTU_SSF", alarms("新扩容波道端口上报SSF及LOF"))
        self.assertIn("ODU_LOF", alarms("添加保护导致主备都报odu lof"))
        self.assertIn("LASER_OFF", alarms("60波1LN4出现激光器关断告警"))

    def test_assistant_carries_input_evidence(self):
        # API 响应携带命中依据 (前端悬停输入 chip 可查, 识别可复核)
        with no_llm():
            r = sop_api.assistant("OUT_LOF 伴随 ODU_AIS")
        ev = r["diagnosis"]["input_evidence"]
        self.assertIn("OTU_LOF", ev)
        self.assertIn("归正", ev["OTU_LOF"])
        self.assertEqual(r["diagnosis"]["alarms"][0], "OTU_LOF")


class TestSslContext(unittest.TestCase):
    """LLM 端点 SSL 证书验证开关 (内网自签名场景, 2026-08-21)。"""

    def setUp(self):
        self._env = dict(os.environ)

    def tearDown(self):
        os.environ.clear(); os.environ.update(self._env)

    def test_default_verify(self):
        os.environ.pop("LLM_SSL_VERIFY", None)
        with patch.object(sop_assistant, "_read_config_file", lambda: {}):
            self.assertIsNone(sop_assistant.ssl_context())   # 默认验证 → None

    def test_env_disable(self):
        os.environ["LLM_SSL_VERIFY"] = "0"
        ctx = sop_assistant.ssl_context()
        self.assertIsNotNone(ctx)                            # 不验证 → context
        self.assertEqual(ctx.verify_mode, ssl.CERT_NONE)

    def test_config_disable(self):
        os.environ.pop("LLM_SSL_VERIFY", None)
        with patch.object(sop_assistant, "_read_config_file", lambda: {"verify": False}):
            ctx = sop_assistant.ssl_context()
        self.assertIsNotNone(ctx)
        self.assertEqual(ctx.verify_mode, ssl.CERT_NONE)


if __name__ == "__main__":
    unittest.main()
