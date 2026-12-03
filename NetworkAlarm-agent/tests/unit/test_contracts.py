from copy import deepcopy
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from netops.agent.actions import Decision
from netops.agent.planner import merge_plan
from netops.config import VERSION, settings
from netops.domain.diagnosis import findings, parse_field_feedback
from netops.knowledge.service import KnowledgeService
from netops.runtime.recovery import RecoveryRequired, classify
from netops.tools.gateway import validate_tool
from simulator.environment import NetworkEnvironment, seed


@pytest.fixture(scope="module")
def kb():
    return KnowledgeService(settings().kb_root)


def step(key="a", dependencies=None):
    return {
        "id": key,
        "objective": "check",
        "action_type": "CALL_TOOL",
        "dependencies": dependencies or [],
        "status": "PENDING",
        "evidence_ids": [],
        "target_hypothesis_ids": [],
        "sop_ref": None,
    }


def test_exact_sop_is_scoped_and_complete(kb):
    for model, tag in [
        ("FONST 3000", "OTN"),
        ("FonsWeaver 780", "FW"),
        ("CiTRANS600", "CT"),
        ("R8000", "R800"),
    ]:
        result = kb.search(
            __import__("netops.knowledge.service", fromlist=["KnowledgeRequest"]).KnowledgeRequest(
                alarm_codes=["RLOS"], device_model=model
            )
        )
        assert result["refs"] and {r["library"] for r in result["refs"]} == {tag}
    graph = kb.get_sop(kb.lookup("RLOS", "OTN")[0])
    assert graph["subflows"] and graph["verification"]
    assert {"4-B-4", "4-B-2"} <= {
        x for b in kb.get_step(kb.lookup("RLOS", "OTN")[0], "4-B-1")["branches"] for x in b["to"]
    }


def test_unknown_model_cannot_be_applicable(kb):
    from netops.knowledge.service import KnowledgeRequest

    result = kb.search(KnowledgeRequest(alarm_codes=["RLOS"], device_model="UNKNOWN"))
    assert not result["applicable"] and len({r["library"] for r in result["refs"]}) == 4


def test_subflow_and_cross_sop_reference(kb):
    ref = kb.lookup("RLOS", "OTN")[0]
    assert kb.resolve_reference(ref, "4-B-4-1")["kind"] == "step"
    assert kb.resolve_reference(ref, "NEXT")["kind"] == "control"
    parent = kb.lookup("NBR_DOWN", "OTN")[0]
    linked = kb.resolve_reference(parent, "SOP-OSC中断类告警处理")
    assert linked["kind"] == "sop"
    assert kb.resolve_reference(parent, "SOP-no-such-file")["kind"] == "unresolved"
    from netops.knowledge.service import KnowledgeRequest

    linked = kb.search(KnowledgeRequest(sop_ref=parent, reference="SOP-OSC中断类告警处理"))
    assert linked["refs"] == linked["result"]["refs"]
    assert kb.search(KnowledgeRequest(sop_ref=ref, reference="4-B-4-1"))["refs"] == [ref]


def test_hash_mismatch_rejected(kb):
    ref = {**kb.lookup("RLOS", "OTN")[0], "content_hash": "wrong"}
    with pytest.raises(ValueError):
        kb.get_sop(ref)


def test_full_sop_and_step_reference_shapes_preserve_validation(kb):
    from netops.agent.planner import accept_decision

    ref = kb.lookup("RLOS", "OTN")[0]
    d = Decision(action={"kind": "RETRIEVE", "query": "RLOS", "sop_ref": ref})
    assert d.action.sop_ref.ref.model_dump() == ref and d.action.sop_ref.step_id is None
    s = {
        "run_id": "r",
        "plan": [],
        "hypotheses": [],
        "target": {"device_id": "RO002", "port": "P1", "model": "FONST 3000"},
        "budget": {"decisions": 0},
    }
    update = {
        "id": "h",
        "cause": "待验证",
        "target_entity": "RO002",
        "sop_refs": [{"ref": ref, "step_id": "4-B-1"}],
    }
    d = Decision(hypothesis_updates=[update], action={"kind": "RETRIEVE", "query": "RLOS"})
    assert accept_decision(s, d, kb, [])[2][0]["sop_refs"] == [ref]
    update["sop_refs"][0]["step_id"] = "invented-step"
    with pytest.raises(ValueError, match="Unknown SOP step"):
        accept_decision(
            s, Decision(hypothesis_updates=[update], action={"kind": "RETRIEVE", "query": "RLOS"}), kb, []
        )


def test_plan_cycle_missing_dependency_and_done_history():
    with pytest.raises(ValueError):
        merge_plan([], [step("a", ["b"]), step("b", ["a"])])
    with pytest.raises(ValueError):
        merge_plan([], [step("a", ["missing"])])
    old = {**step(), "status": "DONE", "evidence_ids": ["e1"]}
    assert merge_plan([old], [step("b")])[-1] == old
    assert old["evidence_ids"] == ["e1"]
    with pytest.raises(ValueError):
        merge_plan([old], [step()])


@pytest.mark.parametrize(
    "name,args",
    [
        ("reboot", {"device_id": "RO002", "port": "P1"}),
        ("query_config", {"device_id": "RO002", "port": "P1", "write": True}),
        ("query_alarms", {"device_id": "x; rm", "port": "P1"}),
    ],
)
def test_write_unregistered_and_invalid_parameters_rejected(name, args):
    with pytest.raises(ValueError):
        validate_tool(name, args)


def test_model_cannot_assign_ids_or_confirm_state():
    with pytest.raises(ValidationError):
        Decision(
            action={
                "kind": "CALL_TOOL",
                "step_id": "a",
                "tool_name": "query_config",
                "arguments": {},
                "action_id": "invented",
            }
        )


def test_ambiguous_feedback_does_not_invent_values():
    values = parse_field_feedback("应该没问题，未测试光功率", "RO002")
    assert values["unknown_fields"] == ["local_rx_dbm", "peer_tx_dbm"]
    values = parse_field_feedback("本端ODF接收 -48 dBm，对端ODF发送 1 dBm，OTDR 63.5 km处异常终止", "RO002")
    assert values["local_rx_dbm"] == -48 and values["otdr_break_km"] == 63.5


def test_stale_evidence_and_device_power_cannot_replace_odf():
    now = datetime.now(UTC)
    evidence = {
        "id": "e",
        "source_type": "human",
        "entity_id": "RO002",
        "observation_type": "field_observation",
        "value": {"location": "ODF", "local_rx_dbm": -48, "peer_tx_dbm": 1},
        "valid_until": now - timedelta(seconds=1),
        "verification_status": "OBSERVED",
    }
    assert findings([evidence], {"device_id": "RO002"}) == []
    evidence["valid_until"] = now + timedelta(minutes=5)
    assert findings([evidence], {"device_id": "RO002"})
    evidence["source_type"], evidence["value"]["location"] = "tool", "device_port"
    assert findings([evidence], {"device_id": "RO002"}) == []


@pytest.mark.asyncio
async def test_simulator_state_changes_consistently_and_no_gold_leak():
    raw = seed("fiber")
    baseline = deepcopy(raw)
    environment = NetworkEnvironment(raw)
    raw["devices"]["RO002"]["managed"] = False
    power = await environment.query("query_optical_power", {"device_id": "RO002", "port": "P1"})
    assert power["status"] == "OK"
    assert not {"scenario", "gold", "root_cause"} & set(power)
    assert baseline["devices"]["RO002"]["power"]["rx_dbm"] == power["data"]["rx_dbm"]
    assert (await environment.query("query_alarms", {"device_id": "unknown", "port": "P1"}))[
        "status"
    ] == "NO_DATA"


def test_recovery_refuses_ambiguous_resume():
    state = {
        "agent_version": VERSION,
        "knowledge_version": "kb",
        "run_id": "r",
        "pending_observation": {"request_id": "q"},
    }
    snap = SimpleNamespace(
        config={"configurable": {}},
        values=state,
        tasks=[SimpleNamespace(interrupts=[SimpleNamespace(value={"request_id": "q"})])],
        next=("wait_human",),
    )
    job = {"run_id": "r", "kind": "RESUME", "request_id": "q", "input_message_id": "m"}
    assert classify(job, snap, "kb") == "resume"
    with pytest.raises(RecoveryRequired):
        classify({**job, "recovered": True}, snap, "kb")
    with pytest.raises(RecoveryRequired):
        classify(job, snap, "kb", [("task", "__resume__", {"request_id": "q"})])
    with pytest.raises(RecoveryRequired):
        classify({**job, "request_id": "wrong"}, snap, "kb")
