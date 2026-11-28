# -*- coding: utf-8 -*-
"""sop_parser 纯函数单元测试 (路由语义解析的回归底线)。"""
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "tools"))

from sop_parser import (  # noqa: E402
    normalize_targets, parse_branches, split_clauses, expand_range,
    find_refs, parse_frontmatter, parse_header,
    normalize_severity, filter_flow_pages,
    parse_sop,
)


class TestBranchDedup(unittest.TestCase):
    def test_identical_branch_deduped(self):
        # 2026-08-22 P2: 链尾/双向环回同尾分支全等去重 (ODU_LOF 4-E-A、OSC_BER 4-B-1)
        brs, unresolved = parse_branches(
            "现象1 → 步骤 4-A-1；若 ODU_LOF 仍存在 → 步骤 4-E-B；"
            "现象2 → 步骤 4-A-2；若 ODU_LOF 仍存在 → 步骤 4-E-B")
        conds = [(b.get("if"), tuple(b.get("to") or [])) for b in brs]
        self.assertEqual(len(conds), len(set(conds)), f"存在全等重复分支: {conds}")
        self.assertEqual(conds.count(("若 ODU_LOF 仍存在", ("4-E-B",))), 1)
        self.assertEqual(unresolved, [])

    def test_same_cond_different_target_kept(self):
        # 条件相同去向不同的一律保留 (语义需人工甄别, 不得静默去重)
        brs, _ = parse_branches("仍存在 → 步骤 4-B；仍存在 → 步骤 4-C")
        self.assertEqual(len(brs), 2)


class TestExpandRange(unittest.TestCase):
    def test_alpha_range(self):
        self.assertEqual(expand_range("4-A", "4-C"), ["4-A", "4-B", "4-C"])

    def test_numeric_range(self):
        self.assertEqual(expand_range("4-1", "4-3"), ["4-1", "4-2", "4-3"])

    def test_prefix_mismatch_returns_empty(self):
        self.assertEqual(expand_range("4-A", "5-C"), [])

    def test_non_alpha_range_returns_empty(self):
        self.assertEqual(expand_range("4-A", "4-中文"), [])


class TestFindRefs(unittest.TestCase):
    def test_chain_refs(self):
        ids = find_refs("先 4-B-1 → 回检 → 仍存在 → 4-C")
        self.assertEqual(ids, ["4-B-1", "4-C"])

    def test_step_prefix_and_bare(self):
        self.assertIn("4-A", find_refs("参照步骤 4-A 处理"))
        self.assertIn("4-A", find_refs("转到 4-A"))

    def test_range_expansion(self):
        self.assertEqual(find_refs("走 4-A~4-C"), ["4-A", "4-B", "4-C"])

    def test_bad_prefix_filtered(self):
        # 「表 6-15」「原文 5-6」类误报必须被过滤
        self.assertEqual(find_refs("见表 6-15 与原文 5-6"), [])


class TestNormalizeTargets(unittest.TestCase):
    def test_terminals(self):
        self.assertEqual(normalize_targets("结束"), ["END_OK"])
        self.assertEqual(normalize_targets("无需处理"), ["END_NOP"])
        self.assertEqual(normalize_targets("下一步"), ["NEXT"])
        self.assertEqual(normalize_targets("联系售后"), ["END_ESCALATE"])
        self.assertEqual(normalize_targets("升级兜底"), ["END_ESCALATE"])
        self.assertEqual(normalize_targets("进入第 6 节"), ["VERIFY"])
        self.assertEqual(normalize_targets("进入第 5 节"), ["SECTION5"])
        self.assertEqual(normalize_targets("进入第 7 节"), ["END_ESCALATE"])

    def test_step_ref(self):
        self.assertEqual(normalize_targets("仍存在 → 步骤 4-B"), ["4-B"])

    def test_paren_step_ref(self):
        self.assertEqual(normalize_targets("（步骤 4-A）"), ["4-A"])

    def test_negation_not_end_ok(self):
        # 「未消除」类表述不得误判为 END_OK
        self.assertNotEqual(normalize_targets("告警未消除"), ["END_OK"])


class TestSplitClauses(unittest.TestCase):
    def test_paren_aware(self):
        out = split_clauses("A（含；分号）B；C")
        self.assertEqual(out, ["A（含；分号）B", "C"])

    def test_newline_split(self):
        self.assertEqual(split_clauses("A\nB"), ["A", "B"])


class TestParseBranches(unittest.TestCase):
    def test_term_branch(self):
        brs, _ = parse_branches("告警消除 → 结束")
        self.assertEqual(brs[0]["to"], ["END_OK"])

    def test_goto_branch(self):
        brs, _ = parse_branches("仍存在 → 步骤 4-B")
        self.assertEqual(brs[0]["to"], ["4-B"])

    def test_action_branch(self):
        brs, _ = parse_branches("不一致 → 配置为一致")
        self.assertEqual(brs[0]["action"], "配置为一致")
        self.assertEqual(brs[0]["to"], [])

    def test_no_arrow_escalate_sentence(self):
        brs, _ = parse_branches("进入第 7 节升级与兜底")
        self.assertEqual(brs[0]["to"], ["END_ESCALATE"])

    def test_yn_checkpoint(self):
        brs, _ = parse_branches("观察告警是否消失")
        self.assertTrue(brs[0].get("yn"))


class TestNormalizeSeverity(unittest.TestCase):
    def test_vocab_first(self):
        self.assertEqual(normalize_severity("混合(紧急/主要/次要/提示)"), "紧急")
        self.assertEqual(normalize_severity("次要告警"), "次要")

    def test_alias_important_to_major(self):
        # 电信惯例: 重要告警(major) ≡ 主要告警
        self.assertEqual(normalize_severity("重要告警"), "主要")

    def test_unknown(self):
        self.assertEqual(normalize_severity(""), "未标注")
        self.assertEqual(normalize_severity("原文未标注"), "未标注")


class TestFilterFlowPages(unittest.TestCase):
    def test_whitelist_filters_node_text(self):
        tokens = ["OTU_LOF-主流程", "交叉盘是否插入到位?", "依次更换 支路盘、线路盘"]
        known = {"OTU_LOF-主流程"}
        self.assertEqual(filter_flow_pages(tokens, known), ["OTU_LOF-主流程"])

    def test_no_whitelist_passthrough(self):
        tokens = ["OTU_LOF-主流程", "交叉盘是否插入到位?"]
        self.assertEqual(filter_flow_pages(tokens, None), tokens)


class TestParseFrontmatter(unittest.TestCase):
    def test_codes_with_variant(self):
        self.assertEqual(parse_frontmatter(["告警代码: OTU_LOF (OTN_LOF)"]),
                         ["OTU_LOF", "OTN_LOF"])

    def test_range_mark_code(self):
        # 手册范围记号 MON1～6 保持为单一代码键
        self.assertEqual(parse_frontmatter(["告警代码: MON1～6"]), ["MON1～6"])

    def test_family_skip(self):
        # 「等/大类」示例型主体跳过
        self.assertEqual(parse_frontmatter(["告警代码: MS_AIS 等"]), [])

    def test_no_alarm_line(self):
        self.assertEqual(parse_frontmatter(["告警名称: X"]), [])


class TestParseHeader(unittest.TestCase):
    def test_full_header(self):
        title, positions, risk, source = parse_header(
            "交叉盘检查【网管+下站·高危】 `[原文 步骤2]`"  # parse_blocks 已剥步骤 id, 此处只传余文
        )
        self.assertEqual(title, "交叉盘检查")
        self.assertEqual(positions, ["网管+下站"])
        self.assertTrue(risk)
        self.assertEqual(source, "[原文 步骤2]")

    def test_group_header_no_colon(self):
        title, positions, risk, source = parse_header("对端定位")
        self.assertEqual(title, "对端定位")
        self.assertFalse(risk)
        self.assertIsNone(source)


_SAME_ID_SOP = """\
---
名称: SAME_ID_TEST
告警名称: SAME_ID_TEST
告警级别: 提示
源文档章节: 测试
---
## 4. 核心排查流程

### 步骤 4-A：检查【网管】

- 操作内容：执行检查。
- 分支：是 → 进入子流程 4-A；否 → 结束。

#### 子流程 4-A：逐项检查

| # | 操作内容 | 分支 |
|---|---------|------|
| 1 | 检查 A | 正常 → 结束 |
| 2 | 检查 B | 仍存在 → 第 4 节 |
"""


class TestSameIdConflict(unittest.TestCase):
    def test_conflict_reported_in_stats(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "SOP-SAME_ID_TEST.md"
            p.write_text(_SAME_ID_SOP, encoding="utf-8")
            g = parse_sop(p)
        self.assertIn("4-A", g["stats"].get("same_id_conflicts") or [],
                      "步骤与子流程同名必须被解析器上报")
        # 步骤仍是步骤(已知行为: 引擎步骤优先会遮蔽子流程, 靠门禁防上线)
        self.assertTrue(any(st["id"] == "4-A" for st in g["steps"]))
        self.assertIn("4-A", g["subflows"])

    def test_no_conflict(self):
        import tempfile
        md = _SAME_ID_SOP.replace("#### 子流程 4-A：", "#### 子流程 4-A-1：").replace(
            "进入子流程 4-A", "进入子流程 4-A-1")
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "SOP-SAME_ID_TEST.md"
            p.write_text(md, encoding="utf-8")
            g = parse_sop(p)
        self.assertEqual(g["stats"].get("same_id_conflicts") or [], [])

    def test_duplicate_step_ids_reported(self):
        # 2026-08-21: 步骤间 id 重复 (FEC_D_SD/LOS 曾两个「4-E」) 必须被门禁捕获
        import tempfile
        md = """\
---
名称: DUP_TEST
告警名称: DUP_TEST
告警级别: 提示
源文档章节: 测试
---
## 4. 核心排查流程

### 步骤 4-A：单波末步

- 操作内容：更换机盘。
- 分支：已消除 → 结束；仍存在 → 升级兜底。

### 步骤 4-A：多波分流

- 操作内容：按现象分流。
- 分支：现象1 → 结束。
"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "SOP-DUP_TEST.md"
            p.write_text(md, encoding="utf-8")
            g = parse_sop(p)
        self.assertEqual(g["stats"].get("same_id_conflicts") or [], ["4-A"])


_AMBIG_SOP = """\
---
名称: AMBIG_TEST
告警名称: AMBIG_TEST
告警级别: 提示
源文档章节: 测试
---
## 4. 核心排查流程

### 步骤 4-A：检查【网管】

- 操作内容：执行检查。
- 分支：若告警仍存在 → 步骤 4-B；若告警仍存在 → 步骤 4-C；已消除 → 结束。
"""


class TestAmbiguousBranches(unittest.TestCase):
    def test_same_cond_diff_target_reported(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "SOP-AMBIG_TEST.md"
            p.write_text(_AMBIG_SOP, encoding="utf-8")
            g = parse_sop(p)
        amb = g["stats"].get("ambiguous_branches") or []
        self.assertTrue(any("4-A" in a for a in amb),
                        "同条件不同去向必须被解析器上报: %s" % amb)

    def test_distinct_cond_not_reported(self):
        import tempfile
        md = _AMBIG_SOP.replace("若告警仍存在 → 步骤 4-C；", "光功率异常 → 步骤 4-C；")
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "SOP-AMBIG_TEST.md"
            p.write_text(md, encoding="utf-8")
            g = parse_sop(p)
        self.assertEqual(g["stats"].get("ambiguous_branches") or [], [])


_SEC3_SOP = """\
---
名称: SEC3_TEST
告警名称: SEC3_TEST
告警级别: 提示
源文档章节: 测试
---
## 3. 第一步：告警定位与初步判断【网管】

### 3.1 确认并定位告警

1. 【网管】查看告警，确认网元、机盘和定位信息。

### 3.2 瞬态告警排除（对应原因1）

| 现象 | 判定 | 去向 |
|------|------|------|
| 告警在升级后上电期间**过会自行消失** | 瞬态告警 | → **无需处理**（仅记录、观察） |
| 告警为**持续告警** | 背板接触不良 | → **第 4 节** 重新拔插处理 |

## 4. 核心排查流程

### 步骤 4-A：确认物理槽位【网管】

- 操作内容：核对网管显示槽位。
- 分支：仍存在 → 步骤 4-B；消除 → 结束。

### 步骤 4-B：重新拔插机盘【下站·高危】

- 操作内容：重新拔插机盘。
- 分支：消除 → 结束；仍存在 → 第 7 节 升级兜底。
"""

_SEC3_RECORD_SOP = _SEC3_SOP.replace(
    "### 3.2 瞬态告警排除（对应原因1）",
    "### 3.2 记录上报位置与伴随告警").replace(
    "| 现象 | 判定 | 去向 |\n|------|------|------|\n"
    "| 告警在升级后上电期间**过会自行消失** | 瞬态告警 | → **无需处理**（仅记录、观察） |\n"
    "| 告警为**持续告警** | 背板接触不良 | → **第 4 节** 重新拔插处理 |",
    "- 产生告警的网元/机盘/定位信息。\n- 伴随告警清单。")


class TestSection3SubsectionRouting(unittest.TestCase):
    """第 3 节小节归属 (2026-08-21: SUBHDR_RE 丢编号致「3.2」数字匹配从未生效,
    GID_MISMATCH 无「分叉」关键词的 3.2 首问表被静默丢弃, 瞬态用户被迫走拔插高危)。"""

    def _parse(self, md):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "SOP-SEC3_TEST.md"
            p.write_text(md, encoding="utf-8")
            return parse_sop(p)

    def test_3_2_fork_table_without_keyword_routes(self):
        # 无「分叉」关键词的 3.2 分叉表 → 进 routing, 生成首问选项
        g = self._parse(_SEC3_SOP)
        self.assertEqual(len(g["entry"]["routing_opts"]), 2)
        self.assertEqual(g["entry"]["routing_opts"][0]["to"], "END_NOP")
        self.assertEqual(g["entry"]["routing_opts"][1]["to"], "4-A")

    def test_keyword_wins_over_3_2_number(self):
        # CRC_ERR 形态: 「3.2 记录上报位置」编号错位, 「记录」关键词必须优先
        g = self._parse(_SEC3_RECORD_SOP)
        self.assertEqual(g["entry"]["routing"], [])
        self.assertEqual(len(g["entry"]["record"]), 2)


class TestActionFallback(unittest.TestCase):
    """动作分支的回检去向解析 (2026-08-21: OTU_LOF 4-D 换盘后仍存在被误路由到多波 4-E 的根因)。"""

    def test_fallback_extracted_from_cond_suffix(self):
        line = ("**告警仍存在** → 本端机盘故障 → 【下站】**更换本端光模块**"
                "（如支持可插拔光模块）**或机盘**（高危），执行后回检 OTU_LOF 是否消除"
                "（仍存在 → 第 7 节 升级兜底）。")
        bs, _un = parse_branches(line)
        b = bs[0]
        self.assertEqual(b["to"], [])
        self.assertTrue(b.get("action"))
        self.assertEqual(b.get("fallback"), ["END_ESCALATE"])

    def test_mid_step_action_no_fallback(self):
        # 中部动作无「仍存在→去向」原文 → fallback None, 引擎用 next_of 顺序推进
        bs, _un = parse_branches("**伴随告警未消失** → 对端机盘故障 → 【下站】更换对端机盘的光模块和机盘")
        self.assertIsNone(bs[0].get("fallback"))

    def test_fallback_plain_step(self):
        # 括注去向是普通步骤: 由 _extract_fallback 提取 (虽此类常被 goto 路径抢先, 仍兜底覆盖)
        from sop_parser import _extract_fallback
        self.assertEqual(_extract_fallback("处理光缆故障（仍存在 → 步骤 4-D）"), ["4-D"])
        bs, _un = parse_branches("仍存在 → 处理光缆故障（仍存在 → 第 7 节 升级兜底）")
        self.assertEqual(bs[0].get("fallback"), ["END_ESCALATE"])

    def test_action_recheck_not_bare_goto(self):
        # 2026-08-21: 「动作 +（仍存在 → 步骤X）」→ action 分支带 fallback,
        # 不裸 goto 吞动作 (OTU_LOF 4-C 换对端盘后回检 → 4-D)
        bs, _un = parse_branches(
            "**伴随告警未消失** → 对端机盘故障 → 【下站】更换对端机盘的光模块和机盘"
            "（高危），执行后回检 OTU_LOF 是否消除（仍存在 → 步骤 4-D）。")
        b = bs[0]
        self.assertTrue(b.get("action"))
        self.assertEqual(b.get("to"), [])
        self.assertEqual(b.get("fallback"), ["4-D"])


class TestEscalateListCondition(unittest.TestCase):
    """第 7 节 7.1 升级条件的列表项必须进 condition (不得误收进 handoff)。
    2026-09-13 审计裁决: GFP_FDI 等 13 份「满足任一即联系售后：+ 条件列表」
    的冒号后条件曾被 elif 收进 handoff, 报告升级条件栏只剩半句。"""

    MD = """---
sop_id: SOP-X_ESC_TEST-测试
alarms: [X_ESC_TEST]
title: 测试
severity: 紧急
---

## 3. 处理步骤

### 步骤 4-A：检查【网管】

- 操作内容：
1. 查 X。
- 判断标准：X 是否消除
- 分支：
  - X 已消除 → 结束
  - X 仍存在 → 第 7 节

## 6. 处理验证

- [ ] X 已消除。

## 7. 升级与兜底

### 7.1 升级条件

满足任一即联系**烽火通信售后维护工程师**：
- 步骤 4-A 处理后 X **仍存在**。
- 对端无可见根因，X 持续存在。

### 7.2 交付售后信息清单 `[运维补充]`

- 网元名/ID
- 已执行步骤及结果
"""

    def _parse(self):
        import tempfile
        import os
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False,
                                         encoding="utf-8") as f:
            f.write(self.MD)
            p = f.name
        try:
            return parse_sop(p)
        finally:
            os.unlink(p)

    def test_list_conditions_in_condition(self):
        g = self._parse()
        esc = g["escalate"]
        self.assertIn("仍存在", esc["condition"])
        self.assertIn("对端无可见根因", esc["condition"])
        self.assertNotIn("网元名", esc["condition"])
        self.assertIn("网元名/ID", " ".join(esc["handoff"]))
        self.assertIn("已执行步骤及结果", " ".join(esc["handoff"]))


if __name__ == "__main__":
    unittest.main()
