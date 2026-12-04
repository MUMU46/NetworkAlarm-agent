from copy import deepcopy

import pytest
from pydantic import ValidationError

from netops.agent.actions import Decision, PlanStep
from netops.agent.model import decision_json_schema
from netops.agent.planner import accept_decision
from netops.agent.policy import ReactDecision, action_space, normalize, output_type, validate_space
from netops.config import Settings


def state():
    return {
        "run_id": "r",
        "target": {"device_id": "RO002", "port": "P1"},
        "plan": [],
        "hypotheses": [],
        "knowledge_refs": [],
        "evidence_ids": [],
        "budget": {"decisions": 0, "actions": 0},
    }


def call(name="query_device_status", device="RO002", step="a"):
    return {
        "kind": "CALL_TOOL",
        "tool_name": name,
        "arguments": {"device_id": device, "port": "P1"},
        "step_id": step,
    }


def batch(calls):
    return Decision(
        action={"kind": "BATCH_TOOLS", "calls": calls},
        plan_update={
            "upsert": [PlanStep(id=c["step_id"], objective="observe", action_type="CALL_TOOL") for c in calls]
        },
    )


def test_batch_independent_ids_and_no_mutation():
    s = state()
    original = deepcopy(s)
    d = batch([call(), call("query_alarms", step="b"), call("query_topology", step="c")])
    a, plan, _, pending = accept_decision(s, d, None, [])
    assert [c["action_id"] for c in a["calls"]] == ["r:1:tool:1", "r:1:tool:2", "r:1:tool:3"]
    assert all(p["status"] == "RUNNING" for p in plan) and pending is None
    assert s == original


@pytest.mark.parametrize(
    "calls", [[call(), call(step="b")], [call(), call("query_alarms", device="RO001", step="b")]]
)
def test_batch_rejects_duplicate_or_undiscovered_peer(calls):
    with pytest.raises(ValueError):
        accept_decision(state(), batch(calls), None, [])


def test_batch_dependency_on_same_group_is_not_independent():
    d = batch([call(), call("query_alarms", step="b")]).model_dump()
    d["plan_update"]["upsert"][1]["dependencies"] = ["a"]
    with pytest.raises(ValueError, match="dependencies"):
        accept_decision(state(), Decision.model_validate(d), None, [])


def test_batch_hard_three_limit():
    with pytest.raises(ValidationError):
        batch([call(step=str(i)) for i in range(4)])


@pytest.mark.parametrize("strategy", ["react", "lightweight"])
def test_light_protocol_assigns_steps_without_plan_or_state_ids(strategy):
    a = call()
    a.pop("step_id")
    data = {"action": {"kind": "BATCH_TOOLS", "calls": [a]}}
    if strategy == "lightweight":
        data["current_goal"] = "检查设备"
    proposal = output_type(strategy).model_validate(data)
    normalized = normalize(proposal, state())
    assert normalized.action.calls[0].step_id == "auto-1-1"
    a, _, _, _ = accept_decision(state(), normalized, None, [])
    assert a["calls"][0]["action_id"] == "r:1:tool:1"
    schema = decision_json_schema({**state(), "planner_strategy": strategy})
    assert "PlanStep" not in schema["$defs"] and "PlanChanges" not in schema["$defs"]
    assert "step_id" not in schema["$defs"]["NextTool"]["properties"]
    if strategy == "react":
        assert "HypothesisUpdate" not in schema["$defs"] and list(schema["properties"]) == ["action"]


@pytest.mark.parametrize("field,value", [("decisions", 4), ("actions", 4)])
def test_last_decision_schema_and_server_guard(field, value):
    s = state()
    s["budget"][field] = value
    cfg = Settings(_env_file=None, max_decisions=5, max_actions=5)
    space = action_space(s, [], cfg)
    assert space["allowed_kinds"] == ["FINALIZE", "ESCALATE"] and not space["tool_candidates"]
    with pytest.raises(ValueError, match="Last decision"):
        validate_space(batch([call()]), space)
    schema = decision_json_schema({**s, "legal_action_space": space})
    assert set(schema["properties"]["action"]["discriminator"]["mapping"]) == {"FINALIZE", "ESCALATE"}
    assert "ToolAction" not in schema["$defs"]


def test_http_last_request_and_batch_action_cost():
    cfg = Settings(_env_file=None, max_model_calls=3, max_actions=3, tool_batch_size=3)
    assert action_space(state(), [], cfg, 2)["final_only"]
    space = action_space(state(), [], cfg)
    assert space["max_batch_size"] == 2
    with pytest.raises(ValueError, match="action budget"):
        validate_space(
            batch([call(), call("query_alarms", step="b"), call("query_topology", step="c")]), space
        )


def test_react_cannot_inject_plan_or_hypotheses():
    with pytest.raises(ValidationError):
        ReactDecision.model_validate(
            {
                "action": {"kind": "ESCALATE", "reason": "unknown", "missing_observations": []},
                "plan_update": [],
            }
        )


def test_batch_signature_ignores_program_ids_and_order():
    from netops.agent.planner import signature

    a = {"kind": "BATCH_TOOLS", "action_id": "r:1", "calls": [call(), call("query_alarms", step="b")]}
    b = deepcopy(a)
    b["action_id"] = "r:2"
    b["calls"].reverse()
    for c in b["calls"]:
        c.update(step_id="different", action_id="different")
    assert signature(a) == signature(b)


def test_failed_results_remain_unknown_and_retry_is_bounded():
    from datetime import UTC, datetime, timedelta

    cfg = Settings(_env_file=None, tool_batch_size=3)
    now = datetime.now(UTC)
    outcome = {
        "id": "missing-call",
        "tool_name": "query_performance",
        "arguments": {"device_id": "RO002", "port": "P1"},
        "status": "NO_DATA",
        "observed_at": now,
    }
    space = action_space(state(), [], cfg, now=now, outcomes=[outcome])
    candidate = next(c for c in space["tool_candidates"] if c["tool_name"] == "query_performance")
    assert candidate["status"] == "UNAVAILABLE_RECENT" and candidate["result_id"] == "missing-call"
    decision = batch([call("query_performance")])
    with pytest.raises(ValueError):
        validate_space(decision, space)
    later = action_space(state(), [], cfg, now=now + timedelta(seconds=121), outcomes=[outcome])
    with pytest.raises(ValueError, match="Refresh"):
        validate_space(decision, later)
    decision.action.calls[0].refresh_reason = "冷却期结束，重新确认先前不可用的数据"
    validate_space(decision, later)


def test_default_batch_is_disabled_until_explicit_opt_in():
    cfg = Settings(_env_file=None)
    space = action_space(state(), [], cfg)
    assert "BATCH_TOOLS" not in space["allowed_kinds"]
    schema = decision_json_schema({**state(), "legal_action_space": space})
    assert "BatchToolAction" not in schema["$defs"]
    with pytest.raises(ValueError, match="disabled"):
        validate_space(batch([call()]), space)
    enabled = action_space(state(), [], cfg.model_copy(update={"tool_batch_size": 3}))
    validate_space(batch([call(), call("query_alarms", step="b")]), enabled)


@pytest.mark.parametrize("strategy", ["react", "lightweight"])
async def test_scripted_fake_cannot_be_mislabeled_as_a_policy_comparison(strategy):
    from netops.bootstrap import application

    with pytest.raises(ValueError, match="scripted current-policy demo"):
        async with application(Settings(_env_file=None, planner_strategy=strategy)):
            pytest.fail("Must stop before opening database or running Fake")


def test_version_hash_uses_actual_selected_system_instructions(monkeypatch):
    from netops.agent import policy
    from netops.config import version_manifest

    cfg = Settings(_env_file=None)
    before = version_manifest(cfg, "fixture-knowledge")
    original = policy.system_prompt
    monkeypatch.setattr(
        policy, "system_prompt", lambda strategy: original(strategy) + "\nChanged instruction"
    )
    after = version_manifest(cfg, "fixture-knowledge")
    assert before["prompt"] != after["prompt"] and before["agent_version"] != after["agent_version"]
