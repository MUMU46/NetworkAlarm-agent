from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest

from netops.agent.actions import Decision
from netops.agent.context import compact_sop, compose_context, cost
from netops.agent.planner import accept_decision
from netops.agent.token_budget import ContextBudgetExceeded, estimate, input_limit, messages
from netops.config import Settings
from netops.domain.evidence import allowed_targets, conflicts, freshness, reusable

NOW = datetime(2026, 12, 3, 9, tzinfo=UTC)


def sample(key="e", **updates):
    e = {
        "id": key,
        "run_id": "r",
        "source_type": "tool",
        "source_ref": key,
        "entity_id": "D",
        "observation_type": "query_optical_power",
        "value": {
            "_query": {"device_id": "D", "port": "P"},
            "rx_dbm": -48,
            "tx_dbm": 0,
            "enabled": False,
            "location": "device_port",
            "direction": "receive",
            "detection_limit": {"operator": "<", "value": -45, "unit": "dBm"},
        },
        "observed_at": NOW,
        "valid_until": NOW + timedelta(seconds=120),
        "verification_status": "OBSERVED",
    }
    return {**e, **updates}


def state():
    return {
        "run_id": "r",
        "target": {"device_id": "D", "port": "P"},
        "plan": [],
        "hypotheses": [],
        "knowledge_refs": [],
        "evidence_ids": [],
        "budget": {"decisions": 0},
        "plan_version": 0,
    }


class Repo:
    def __init__(self, evidence=(), text="RLOS", recent=()):
        self.items, self.text, self.recent = list(evidence), text, list(recent)

    async def evidence(self, *a):
        return self.items

    async def input(self, *a):
        return {"content": self.text}

    async def context_messages(self, *a):
        return self.recent


@pytest.mark.parametrize("offset,expected", [(0, "FRESH"), (121, "STALE")])
def test_freshness_uses_controlled_clock(offset, expected):
    assert freshness(sample(), NOW + timedelta(seconds=offset)) == expected


def test_unknown_human_time_future_invalid_and_different_measurement_points():
    h = sample(source_type="human", value={"time_status": "UNKNOWN", "location": "ODF"})
    assert freshness(h, NOW) == "UNKNOWN"
    assert freshness(sample(observed_at=NOW + timedelta(seconds=1)), NOW) == "UNKNOWN"
    assert freshness(sample(verification_status="INVALID"), NOW) == "STALE"
    assert not reusable(h, "query_optical_power", {"device_id": "D", "port": "P"}, NOW)
    assert reusable(sample(), "query_optical_power", {"device_id": "D", "port": "P"}, NOW)
    assert not reusable(sample(), "query_optical_power", {"device_id": "D", "port": "Q"}, NOW)


def test_conflicts_preserve_both_ids_and_distinguish_time_and_location():
    a, b = sample("a"), sample("b")
    b["value"]["rx_dbm"] = -20
    assert conflicts([a, b])[0]["evidence_ids"] == ["a", "b"]
    b["value"]["location"] = "ODF"
    assert conflicts([a, b]) == []
    b["value"]["location"] = "device_port"
    b["observed_at"] += timedelta(seconds=1)
    assert conflicts([a, b]) == []


async def test_projection_preserves_values_sources_and_authoritative_records():
    e = sample()
    original = deepcopy(e)
    ctx, _ = await compose_context(state(), Repo([e]), None, now=NOW)
    view = ctx["evidence"][0]
    assert view["value"]["rx_dbm"] == -48 and view["value"]["tx_dbm"] == 0
    assert view["value"]["enabled"] is False and view["value"]["detection_limit"]["operator"] == "<"
    assert view["source_ref"] == "e" and view["freshness"] == "FRESH"
    assert e == original
    assert ctx["_context_diagnostics"]["mandatory_complete"]


async def test_deterministic_selection_and_full_wire_budget():
    a, _ = await compose_context(state(), Repo([sample()]), None, now=NOW)
    b, _ = await compose_context(state(), Repo([sample()]), None, now=NOW)
    assert cost(a) == cost(b)
    assert (
        a["_context_diagnostics"]["selected_evidence_ids"]
        == b["_context_diagnostics"]["selected_evidence_ids"]
    )
    assert estimate(messages("system", {"tools": ["schema"]}, {"text": "中文"})) > 0
    assert input_limit(Settings(_env_file=None, context_input_cap=12000)) == 12000
    with pytest.raises(ValueError, match="MODEL_CONTEXT_WINDOW"):
        input_limit(Settings(_env_file=None, model_name="unknown"))


async def test_l2_prunes_only_optional_messages_and_records_refs():
    cfg = Settings(_env_file=None)
    base, _ = await compose_context(state(), Repo([sample()]), None, now=NOW)
    cfg.context_input_cap = cost(base) + 150
    recent = [{"id": "old", "content": "历史背景。" * 1000}, {"id": "accepted", "content": "未测量"}]
    ctx, _ = await compose_context(state(), Repo([sample()], recent=recent), None, cfg, NOW)
    diag = ctx["_context_diagnostics"]
    assert "L2" in diag["levels"] and {"kind": "message", "ref": "old"} in diag["omitted_refs"]
    assert ctx["recent_user_messages"][0]["id"] == "accepted"
    assert ctx["evidence"][0]["id"] == "e" and diag["after_tokens"] <= diag["input_limit"]


async def test_l4_does_not_call_models_or_cut_required_evidence():
    with pytest.raises(ContextBudgetExceeded) as error:
        await compose_context(
            state(), Repo([sample()]), None, Settings(_env_file=None, context_input_cap=200), NOW
        )
    assert error.value.diagnostics["levels"][-1] == "L4"
    assert error.value.diagnostics["mandatory_complete"]


def test_sop_skeleton_preserves_all_conditions_edges_risks_and_sources():
    graph = {
        "entry": "a",
        "steps": [
            {
                "id": "a",
                "actions": ["检查 -30 dBm，不允许写操作"],
                "risk": True,
                "source": "manual",
                "branches": [{"if": "否", "to": ["b"], "to_sop": ["other"]}],
            },
            {"id": "b", "actions": ["测量 ODF -48 dBm"], "branches": [{"if": "是", "to": ["END"]}]},
        ],
        "verification": ["告警消除"],
        "subflows": {},
    }
    original = deepcopy(graph)
    view = compact_sop(graph, {"b"})
    assert view["steps"][0]["branches"] == graph["steps"][0]["branches"]
    assert view["steps"][0]["risk"] and view["steps"][0]["source"] == "manual"
    assert view["steps"][0]["actions"] == graph["steps"][0]["actions"]
    assert "不允许" in view["steps"][0]["actions"][0]
    assert view["steps"][1] == graph["steps"][1]
    assert view["verification"] == graph["verification"] and graph == original


def test_model_cannot_use_omitted_evidence():
    d = Decision(
        action={
            "kind": "FINALIZE",
            "evidence_ids": ["e"],
            "conclusion_draft": "suspected",
            "repair_plan": ["verify"],
        }
    )
    with pytest.raises(ValueError, match="existing evidence"):
        accept_decision(state(), d, None, [sample()], visible_evidence_ids=set())


def test_scope_never_invents_peer_without_fresh_matching_topology():
    assert allowed_targets(state()["target"], []) == {("D", "P")}
    topo = sample(
        observation_type="query_topology",
        value={"links": [{"a": "D", "a_port": "P", "b": "B", "b_port": "Q"}]},
    )
    assert ("B", "Q") in allowed_targets(state()["target"], [topo], NOW)
    assert ("B", "Q") not in allowed_targets(state()["target"], [topo], NOW + timedelta(seconds=121))


def test_feedback_preserves_detection_limit_and_explicit_timezone():
    from netops.domain.observations import extract_feedback

    value = extract_feedback(
        "本侧ODF收光 < -45 dBm；测量时间2026-12-03T09:00:00+00:00", {"device_id": "D", "port": "P"}
    )
    assert "local_rx_dbm" not in value
    assert value["observations"][0]["operator"] == "<" and value["observations"][0]["status"] == "BOUND"
    assert value["time_status"] == "PROVIDED"
    unknown = extract_feedback("本侧ODF收光 -48 dBm，昨天测的", {"device_id": "D", "port": "P"})
    assert unknown["time_status"] == "UNKNOWN"


async def test_other_port_is_not_current_target_context():
    other = sample("other")
    other["value"]["_query"]["port"] = "Q"
    ctx, _ = await compose_context(state(), Repo([sample(), other]), None, now=NOW)
    assert [e["id"] for e in ctx["evidence"]] == ["e"]


async def test_progressive_parent_rank_priority_and_explicit_section_survive_budget():
    refs = [{"index_version": "v", "parent_id": str(i)} for i in range(5)]
    body = (
        "# 流程\n"
        + "不可更换模块。若 < -30 dBm 先清洁。来源手册。\n" * 2000
        + "\n操作步骤（光功率正常）\n若光功率正常，检查速率；禁止写配置。来源 p12。"
    )

    class KB:
        async def get_parent(self, ref):
            return {"ref": ref, "text": body, "coverage": "whole_document"}

    s = state()
    s["text_knowledge_refs"] = refs
    s["result_ref"] = {"kind": "knowledge", "text_refs": refs}

    class ParentRepo(Repo):
        async def last_result_summary(self, *a):
            return {"kind": "knowledge"}

    cfg = Settings(_env_file=None)
    ctx, _ = await compose_context(s, ParentRepo([sample()]), KB(), cfg, NOW)
    assert ctx["text_knowledge"][0]["ref"] == "0"
    assert ctx["text_knowledge_refs"] == [{"parent_id": r["parent_id"]} for r in refs]
    assert any(r["kind"] == "optional_parent_content" for r in ctx["_context_diagnostics"]["omitted_refs"])
    assert "L3" in ctx["_context_diagnostics"]["levels"]
    assert all("text" not in p and "navigation_only" in p["context_view"] for p in ctx["text_knowledge"])
    assert any("操作步骤" in sec for sec in ctx["knowledge_section_catalog"][ctx["text_knowledge"][0]["ref"]])
    from netops.knowledge.ingestion import sections

    key, section = sections(body)[-1]
    s["action"] = {"kind": "RETRIEVE", "text_ref": refs[-1]}
    s["section_refs"] = [{"kind": "text_section", "text_ref": refs[-1], "section_id": key}]
    ctx, _ = await compose_context(s, ParentRepo([sample()]), KB(), cfg, NOW)
    assert ctx["text_knowledge"][0]["ref"] == refs[-1]["parent_id"]
    assert ctx["knowledge_sections"][0]["text"] == section
    assert "禁止" in ctx["knowledge_sections"][0]["text"]
    assert body.count("-30 dBm") == 2000


def test_plain_pdf_process_titles_are_complete_sections():
    from netops.knowledge.ingestion import sections

    text = "# 附录\n总原则。\n操作步骤（线路中断）\n1.测量；若低于 -30 dBm 跳第3步。\n2.否则检查配置。\n3.禁止直接更换。\n操作步骤（线路误码）\n1.检查误码。"
    parts = sections(text)
    assert len(parts) == 3
    assert "第3步" in parts[1][1] and "3.禁止直接更换。" in parts[1][1]
    assert parts[2][1].endswith("1.检查误码。")


def test_unexpanded_sop_preserves_negation_even_without_numeric_thresholds():
    graph = {
        "steps": [{"id": "a", "actions": ["不允许直接断电；未测不等于无告警。"], "branches": []}],
        "subflows": {},
    }
    assert compact_sop(graph, set())["steps"][0]["actions"] == graph["steps"][0]["actions"]


async def test_completed_plan_and_latest_knowledge_envelope_are_projected_without_state_mutation():
    s = state()
    done = {
        "id": "already-read",
        "status": "DONE",
        "objective": "旧目标" * 200,
        "action_type": "RETRIEVE",
        "dependencies": [],
        "evidence_ids": ["e"],
        "target_hypothesis_ids": [],
        "sop_ref": None,
    }
    s["plan"] = [done]
    ref = {"parent_id": "p", "index_version": "v"}
    s["text_knowledge_refs"] = [ref]
    s["result_ref"] = {
        "kind": "knowledge",
        "status": "OK",
        "route": "parent_section",
        "refs": [],
        "text_refs": [ref],
        "section_refs": [],
        "limitations": None,
    }
    original = deepcopy(s)

    class KB:
        async def get_parent(self, ref):
            return {"ref": ref, "text": "# 规则\n未测不等于无告警。"}

    class R(Repo):
        async def last_result_summary(self, *a):
            return s["result_ref"]

    ctx, _ = await compose_context(s, R([sample()]), KB(), now=NOW)
    assert ctx["plan"][0] == {
        "id": "already-read",
        "status": "DONE",
        "action_type": "RETRIEVE",
        "evidence_ids": ["e"],
    }
    assert ctx["last_result"]["parent_ids"] == ["p"] and "text_refs" not in ctx["last_result"]
    assert ctx["text_knowledge_refs"] == [{"parent_id": "p"}] and ctx["last_result"]["status"] == "OK"
    assert s == original


def test_dynamic_action_schema_excludes_completed_step_ids():
    from netops.agent.model import decision_json_schema

    context = {"plan": [{"id": "old", "status": "DONE"}, {"id": "future", "status": "PENDING"}]}
    schema = decision_json_schema(context)
    assert schema["$defs"]["UnfinishedStepId"]["not"] == {"enum": ["old"]}
    for name, field in [("ToolAction", "step_id"), ("HumanAction", "step_id"), ("PlanStep", "id")]:
        assert schema["$defs"][name]["properties"][field]["$ref"] == "#/$defs/UnfinishedStepId"
    assert (
        schema["$defs"]["RetrieveAction"]["properties"]["step_id"]["anyOf"][0]["$ref"]
        == "#/$defs/UnfinishedStepId"
    )


async def test_duplicate_tool_time_projection_retains_timestamp_and_mismatches():
    tool = sample()
    tool["value"]["measurement_time"] = NOW.isoformat()
    tool["value"]["time_source"] = "tool_snapshot"
    original = deepcopy(tool)
    ctx, _ = await compose_context(state(), Repo([tool]), None, now=NOW)
    assert ctx["evidence"][0]["observed_at"] == NOW and "measurement_time" not in ctx["evidence"][0]["value"]
    assert tool == original
    tool["value"]["measurement_time"] = (NOW - timedelta(seconds=2)).isoformat()
    ctx, _ = await compose_context(state(), Repo([tool]), None, now=NOW)
    assert ctx["evidence"][0]["value"]["measurement_time"] == tool["value"]["measurement_time"]
