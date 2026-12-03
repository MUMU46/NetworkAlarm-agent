from datetime import UTC, datetime, timedelta

import pytest

from netops.agent.actions import Decision
from netops.agent.context import compose_context
from netops.agent.planner import accept_decision, signature


def state():
    return {
        "run_id": "r",
        "target": {"device_id": "RO002", "port": "P1", "model": "known"},
        "plan": [],
        "plan_version": 0,
        "hypotheses": [],
        "budget": {"decisions": 0},
        "knowledge_refs": [],
        "evidence_ids": [],
    }


def evidence(key="e", created=None):
    now = datetime.now(UTC)
    return {
        "id": key,
        "source_type": "tool",
        "source_ref": key,
        "entity_id": "RO002",
        "observation_type": "query_config",
        "value": {"_query": {"device_id": "RO002", "port": "P1"}, "loss_threshold_dbm": -30},
        "observed_at": now,
        "created_at": created or now,
        "valid_until": now + timedelta(minutes=5),
        "verification_status": "OBSERVED",
    }


def query(**kwargs):
    return Decision(
        plan_update=[{"id": "s", "objective": "check", "action_type": "CALL_TOOL"}],
        action={
            "kind": "CALL_TOOL",
            "step_id": "s",
            "tool_name": "query_config",
            "arguments": {"device_id": "RO002", "port": "P1"},
            **kwargs,
        },
    )


def test_reuse_fresh_evidence_requires_reason_and_new_observation():
    e = evidence()
    with pytest.raises(ValueError, match="Reuse fresh"):
        accept_decision(state(), query(), None, [e])
    with pytest.raises(ValueError, match="Reuse fresh"):
        accept_decision(state(), query(refresh_reason="please retry"), None, [e])
    new = {
        **evidence("e2", e["created_at"] + timedelta(seconds=1)),
        "observation_type": "field_observation",
        "source_type": "human",
    }
    assert (
        accept_decision(state(), query(refresh_reason="新现场观测与门限不一致"), None, [e, new])[0]["kind"]
        == "CALL_TOOL"
    )
    expired = {**e, "valid_until": datetime.now(UTC) - timedelta(seconds=1)}
    assert accept_decision(state(), query(), None, [expired])[0]["kind"] == "CALL_TOOL"


@pytest.mark.parametrize("where", ["hypothesis", "plan", "finalize"])
def test_invented_evidence_reference_is_rejected(where):
    d = query().model_dump()
    if where == "hypothesis":
        d["hypothesis_updates"] = [
            {"id": "h", "cause": "unsupported", "target_entity": "RO002", "supporting_evidence": ["invented"]}
        ]
    elif where == "plan":
        d["plan_update"][0]["evidence_ids"] = ["invented"]
    else:
        d["action"] = {
            "kind": "FINALIZE",
            "conclusion_draft": "confirmed",
            "evidence_ids": ["invented"],
            "repair_plan": ["check"],
        }
    with pytest.raises(ValueError, match="evidence"):
        accept_decision(state(), Decision.model_validate(d), None, [])


def test_action_signature_cannot_be_changed_by_new_step_or_refresh_wording():
    a = query().action.model_dump()
    b = {**a, "step_id": "renamed", "refresh_reason": "different", "sop_ref": {"different": True}}
    assert signature(a) == signature(b)


def test_selected_existing_step_survives_replacement_of_future_plan():
    selected = query().plan_update[0].model_dump()
    future = {**selected, "id": "future"}
    s = {**state(), "plan": [selected, future]}
    d = query().model_copy(update={"plan_update": []})
    action, plan, _, _ = accept_decision(s, d, None, [])
    assert next(p for p in plan if p["id"] == "s")["status"] == "RUNNING"
    assert next(p for p in plan if p["id"] == "future")["status"] == "SUPERSEDED"
    assert action["step_id"] == "s"


def test_selected_done_or_unknown_step_cannot_be_created_implicitly():
    s = {**state(), "plan": [{**query().plan_update[0].model_dump(), "status": "DONE"}]}
    with pytest.raises(ValueError, match="action.step_id"):
        accept_decision(s, query().model_copy(update={"plan_update": []}), None, [])
    with pytest.raises(ValueError, match="MISSING"):
        accept_decision(state(), query().model_copy(update={"plan_update": []}), None, [])


def test_rewording_same_alarm_retrieval_is_not_new_progress():
    assert signature({"kind": "RETRIEVE", "knowledge_kind": "sop", "query": "RLOS 排查 SOP"}) == signature(
        {"kind": "RETRIEVE", "knowledge_kind": "sop", "query": "RLOS 收光丢失故障 SOP"}
    )


def test_unknown_model_retrieval_requires_device_observation():
    s = state()
    s["target"].pop("model")
    with pytest.raises(ValueError, match="query_device_status"):
        accept_decision(s, Decision(action={"kind": "RETRIEVE", "query": "RLOS"}), None, [])


def test_unbound_retrieval_records_unique_ready_plan_step_but_not_ambiguous_one():
    step = {**query().plan_update[0].model_dump(), "id": "read-sop", "action_type": "RETRIEVE"}
    d = Decision(action={"kind": "RETRIEVE", "query": "RLOS"})
    action, _, _, _ = accept_decision({**state(), "plan": [step]}, d, None, [])
    assert action["step_id"] == "read-sop"
    action, _, _, _ = accept_decision({**state(), "plan": [step, {**step, "id": "other-sop"}]}, d, None, [])
    assert action["step_id"] is None


def test_incomplete_human_step_can_be_asked_again_without_reopening_done_work():
    step = {**query().plan_update[0].model_dump(), "action_type": "ASK_HUMAN", "status": "BLOCKED"}
    d = Decision(
        plan_update=[],
        action={
            "kind": "ASK_HUMAN",
            "step_id": "s",
            "target_ref": "RO002",
            "instructions": "请补充实测",
            "expected_fields": ["local_rx_dbm"],
        },
    )
    action, plan, _, pending = accept_decision({**state(), "plan": [step]}, d, None, [])
    assert plan[0]["status"] == "WAITING" and pending["step_id"] == "s"
    with pytest.raises(ValueError, match="DONE"):
        accept_decision({**state(), "plan": [{**step, "status": "DONE"}]}, d, None, [])


async def test_context_keeps_latest_response_refs_and_one_whole_sop():
    old, new = evidence("old"), evidence("new")
    graph = {
        "steps": [{"id": "a", "branches": [{"to": ["b"], "to_sop": ["other"]}]}, {"id": "b"}],
        "subflows": {"x": {"id": "nested"}},
    }

    class Repo:
        async def evidence(self, *args):
            return [old, new]

        async def input(self, *args):
            return {"content": "same initial report"}

        async def recent_user_messages(self, *args):
            return [{"id": "m", "content": "自然语言反馈"}]

        async def last_result_summary(self, *args):
            return {"tool_name": "query_alarms", "status": "UNAVAILABLE", "error": "Device unmanaged"}

    class Knowledge:
        def get_sop(self, ref):
            return graph

    s = {
        **state(),
        "knowledge_refs": [{"sop_id": "first"}, {"sop_id": "second"}],
        "active_sop_ref": {"sop_id": "second"},
        "result_ref": {"kind": "tool", "id": "failed-call"},
    }
    context, actual_evidence = await compose_context(s, Repo(), Knowledge())
    assert len(context["evidence"]) == 1 and context["evidence"][0]["id"] == "new"
    assert (
        context["historical_evidence_refs"][0]["id"] == "old"
        and "value" not in context["historical_evidence_refs"][0]
    )
    assert len(context["sops"]) == 1 and context["sops"][0]["graph"] == graph
    assert len(actual_evidence) == 2
    assert context["last_result"]["status"] == "UNAVAILABLE"
