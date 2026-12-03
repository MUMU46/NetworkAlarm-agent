import json
from copy import deepcopy
from datetime import UTC, datetime

import pytest

from netops.agent.actions import Decision
from netops.agent.model import decision_json_schema
from netops.agent.planner import merge_plan
from netops.agent.references import resolve_decision, selector
from netops.agent.token_budget import messages
from netops.config import ROOT
from netops.domain.diagnosis import build_report
from netops.evaluation import DiagnosisTask, RetrievalSample, retrieval_metrics, validate_partition
from simulator.environment import NetworkEnvironment, catalog, seed
from simulator.operator import load_profile, respond


@pytest.fixture(scope="module")
def kb():
    from netops.config import settings
    from netops.knowledge.service import KnowledgeService

    return KnowledgeService(settings().kb_root)


def test_candidate_contracts_partition_and_source_hashes(kb):
    import hashlib

    data = json.loads((ROOT / "evals/retrieval-candidates-v2.json").read_text())["queries"]
    assert len(data) == 200
    assert {s["split"] for s in data} == {"dev", "test"}
    assert {s["route"] for s in data} == {"known", "predicted", "unknown", "exact"}
    for sample in data:
        RetrievalSample.model_validate(sample)
        for ref in sample["relevant_sources"]:
            path = kb.root / ref["source_path"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == ref["source_sha256"]
    validate_partition(data)
    tasks = json.loads((ROOT / "evals/diagnosis-candidates.json").read_text())["tasks"]
    assert len(tasks) == 60
    for task in tasks:
        DiagnosisTask.model_validate(task)
        assert task["scenario_id"] in catalog()
        assert set(task["available_field_observations"]) <= {
            m["id"] for m in load_profile(task["operator_profile"])
        }
    validate_partition(tasks)


def test_partition_rejects_shared_documents_and_near_duplicate_queries():
    shared = {
        "id": "a",
        "group_id": "a",
        "split": "dev",
        "query": "同一报障",
        "relevant_sources": [{"source_path": "x"}],
    }
    other = {**shared, "id": "b", "group_id": "b", "split": "test"}
    with pytest.raises(ValueError, match="leakage"):
        validate_partition([shared, other])


def test_true_recall_is_not_hit_and_graded_ndcg_penalizes_low_relevance():
    row = {
        "sources": ["a"],
        "gold": ["a", "b"],
        "grades": {"a": 1, "b": 3},
        "latency_ms": 1,
        "integrity": True,
        "status": "OK",
        "answerable": True,
    }
    m = retrieval_metrics([row])
    assert m["hit_at_5"] == 1 and m["parent_recall_at_5"] == 0.5
    assert 0 < m["ndcg_at_5"] < 0.2 and m["mrr_at_20"] == 1


def test_negative_nearest_neighbor_is_not_treated_as_correct_abstention():
    row = {
        "sources": ["irrelevant"],
        "gold": [],
        "grades": {},
        "status": "OK",
        "answerable": False,
        "latency_ms": 1,
        "integrity": True,
    }
    assert retrieval_metrics([row])["no_answer_accuracy"] == 0
    row.update(sources=[], status="NO_MATCH")
    assert retrieval_metrics([row])["no_answer_accuracy"] == 1


async def test_schedule_multiport_and_unavailable_do_not_mutate_snapshot():
    snapshot = seed("transient")
    original = deepcopy(snapshot)
    env = NetworkEnvironment(snapshot)
    args = {"device_id": "RO002", "port": "P1"}
    assert (await env.query("query_optical_power", args, at_seconds=0))["data"]["rx_dbm"] == -48
    assert (await env.query("query_optical_power", args, at_seconds=31))["data"]["rx_dbm"] == -18
    assert (
        snapshot == original
        and (await env.query("query_optical_power", args, at_seconds=0))["data"]["rx_dbm"] == -48
    )
    ports = (await env.query("query_topology", args))["data"]["links"]
    assert any(link["a_port"] == "P2" or link["b_port"] == "P2" for link in ports)
    assert (await NetworkEnvironment(seed("unreachable")).query("query_alarms", args))[
        "status"
    ] == "UNAVAILABLE"
    assert (await NetworkEnvironment(seed("unknown")).query("query_optical_power", args))[
        "status"
    ] == "UNAVAILABLE"
    assert (await env.query("query_alarms", {"device_id": "RO002", "port": "missing"}))["status"] == "NO_DATA"


async def test_structured_alarms_performance_and_measurement_age():
    args = {"device_id": "RO002", "port": "P1"}
    alarm = (
        await NetworkEnvironment(seed("laser_off")).query(
            "query_alarms", {"device_id": "RO001", "port": "P1"}
        )
    )["data"]
    assert alarm["alarms"] == ["LASER_OFF"] and alarm["alarm_records"][0]["severity"] == "critical"
    value = (await NetworkEnvironment(seed("performance")).query("query_performance", args))["data"]
    assert value["metrics"][0]["code"] == "CHAN_BER" and value["metrics"][0]["unit"] == "ratio"
    stale = (await NetworkEnvironment(seed("fiber-v2")).query("query_optical_power", args, at_seconds=0))[
        "data"
    ]
    assert (datetime.now(UTC) - datetime.fromisoformat(stale["measurement_time"])).total_seconds() >= 300


def test_operator_only_answers_requested_fields_and_preserves_unknown_conflict():
    profile = load_profile("fiber")
    reply = respond(
        {"expected_fields": ["local_rx_dbm"], "instructions": "请测本侧 ODF 接收，暂不需要对站发送。"},
        profile,
    )
    assert (
        reply["delivered_ids"] == ["local_rx"]
        and "63.5" not in reply["content"]
        and "1 dBm" not in reply["content"]
    )
    missing = respond({"expected_fields": ["local_rx_dbm"], "instructions": "ODF"}, profile, unavailable=True)
    assert missing["delivered_ids"] == [] and "-48" not in missing["content"]
    conflict = respond(
        {"expected_fields": ["local_rx_dbm"], "instructions": "本侧 ODF 接收"}, load_profile("conflict")
    )
    assert set(conflict["delivered_ids"]) == {"local_rx_low", "local_rx_normal"}
    assert "-48" in conflict["content"] and "-18" in conflict["content"]


def test_plan_delta_retains_unedited_pending_and_rejects_done_rewrite():
    base = {"objective": "read", "action_type": "CALL_TOOL", "dependencies": [], "evidence_ids": []}
    old = [{**base, "id": "done", "status": "DONE"}, {**base, "id": "keep", "status": "PENDING"}]
    delta = {"upsert": [{**base, "id": "new", "status": "PENDING"}], "supersede": []}
    assert {p["id"] for p in merge_plan(old, delta)} == {"done", "keep", "new"}
    with pytest.raises(ValueError, match="immutable"):
        merge_plan(old, {"upsert": [{**base, "id": "done", "status": "PENDING"}], "supersede": []})
    with pytest.raises(ValueError):
        merge_plan(old, {"upsert": [], "supersede": ["done"]})


def test_short_sop_wire_ids_resolve_to_authoritative_hash_and_reject_unknown(kb):
    ref = kb.lookup("RLOS", "OTN")[0]
    context = {"knowledge_refs": [ref], "sops": [{"ref": ref, "graph": kb.get_sop(ref)}]}
    wire = messages("system", decision_json_schema(context), context)
    assert ref["content_hash"] not in wire[1]["content"] and "sop_selectors" in wire[1]["content"]
    decision = Decision(
        action={"kind": "RETRIEVE", "query": "RLOS", "sop_ref": {"ref": selector(ref), "step_id": None}}
    )
    assert resolve_decision(decision, [ref]).action.sop_ref.ref.model_dump() == ref
    with pytest.raises(ValueError, match="Unknown SOP"):
        resolve_decision(decision, [])


def test_real_report_never_uses_legacy_fixed_threshold_root_rules():
    class KB:
        def get_sop(self, ref):
            return {}

    state = {
        "target": {"device_id": "RO002", "port": "P1"},
        "model_mode": "openai",
        "action": {"kind": "FINALIZE", "conclusion_draft": "待复核模型草案", "repair_plan": ["复核"]},
        "hypotheses": [],
        "knowledge_refs": [],
    }
    report = build_report(state, [], KB())
    assert report["root_causes"] == [] and report["summary"] == "待复核模型草案"
    state["action"] = {"kind": "ESCALATE", "reason": "未知"}
    state["termination"] = {"code": "MODEL_ESCALATION"}
    assert build_report(state, [], KB())["outcome"] == "ESCALATED"


def test_numeric_audit_flags_invented_loss_without_using_oracle():
    from netops.evaluation import numeric_grounding_proxy

    evidence = [{"freshness": "FRESH", "value": {"rx_dbm": -18, "tx_dbm": 1}}]
    assert numeric_grounding_proxy("收光 -18 dBm，损耗 66 dB", evidence)["unsupported_numeric_claims"] == [
        {"value": 66.0, "unit": "dB"}
    ]
    assert not numeric_grounding_proxy("差值 19 dB", evidence)["unsupported_numeric_claims"]


def test_operator_rejects_wrong_port_and_does_not_leak_unrequested_inspection():
    profile = load_profile("fiber-v3")
    pending = {"expected_fields": ["local_rx_dbm"], "instructions": "测 RO002/P1 的 ODF 收光"}
    assert not respond(pending, profile)["delivered_ids"]
    pending["instructions"] = "测 RO002/P2 的 ODF 收光"
    result = respond(pending, profile)
    assert result["delivered_ids"] == ["local_rx"] and "连接器" not in result["content"]


def test_no_finalize_cannot_be_rescued_by_a_program_indication():
    class KB:
        def get_sop(self, ref):
            return {}

    state = {
        "target": {"device_id": "RO002", "port": "P1"},
        "model_mode": "openai",
        "action": {"kind": "ESCALATE", "reason": "预算用尽"},
        "hypotheses": [],
        "knowledge_refs": [],
        "termination": {"code": "DECISION_BUDGET"},
    }
    report = build_report(state, [], KB(), "预算用尽")
    assert (
        report["outcome"] == "INCONCLUSIVE" and report["model_draft"] is None and report["root_causes"] == []
    )


def test_fan_feedback_has_provenance_and_unknown_fields_do_not_complete_request():
    from netops.domain.observations import extract_feedback, feedback_has_requested_observation

    text = "RO002/P1 风扇检查：风扇停转；模拟现场测量时间 2026-12-03T09:00:00+00:00"
    value = extract_feedback(text, {"device_id": "RO002", "port": "P1"})
    assert value["fan_status"] == "停转"
    item = value["observations"][0]
    start, end = item["source_span"]
    assert text[start:end] == item["source_quote"]
    assert feedback_has_requested_observation(value, ["fan_status", "measurement_time_with_tz"])
    assert not feedback_has_requested_observation(value, ["fan_status", "laser_status"])


def test_stale_duplicate_rows_are_not_progress_but_new_measurement_is():
    from netops.agent.graph import observation_count

    e = {
        "id": "a",
        "entity_id": "RO002",
        "observation_type": "query_optical_power",
        "observed_at": "2026-12-03T09:00:00+00:00",
        "value": {"rx_dbm": -48},
    }
    assert observation_count([e, {**e, "id": "b"}]) == 1
    assert observation_count([e, {**e, "id": "b", "observed_at": "2026-12-03T09:01:00+00:00"}]) == 2


def test_plan_delta_cannot_mark_existing_step_running():
    step = {
        "id": "a",
        "status": "PENDING",
        "objective": "read",
        "action_type": "CALL_TOOL",
        "dependencies": [],
        "evidence_ids": [],
    }
    with pytest.raises(ValueError, match="program-owned"):
        merge_plan([step], {"upsert": [{**step, "status": "RUNNING"}], "supersede": []})


def test_multi_fault_preserves_primary_port_and_uses_independent_second_port():
    tasks = json.loads((ROOT / "evals/diagnosis-candidates.json").read_text())["tasks"]
    for task in tasks:
        if task["task_type"] != "multi_fault":
            continue
        state = seed(task["scenario_id"])
        port = task["target"]["port"]
        other = "P1" if port == "P2" else "P2"
        assert "FANALM" not in [a["code"] for a in state["devices"]["RO002"]["ports"][port]["alarms"]]
        assert "FANALM" in [a["code"] for a in state["devices"]["RO002"]["ports"][other]["alarms"]]


def test_operator_handles_real_provider_generic_rx_and_chinese_fields():
    config = {
        "target_ref": "RO002",
        "expected_fields": [
            "P1_ODF_rx_dbm",
            "measure_time_with_tz",
            "test_origin",
            "test_direction",
            "otdr_distance_km(可选)",
        ],
        "instructions": "请在 ODF 对 RO002/P1 收光方向实测收光功率；若做 OTDR 请说明起点。",
    }
    assert respond(config, load_profile("config"))["delivered_ids"] == ["local_rx"]
    module = {
        "target_ref": "RO002",
        "expected_fields": ["测试起点", "测试方向", "测试波长", "实测光功率(dBm)", "测量时间(含时区)"],
        "instructions": "请现场在 RO002 侧 ODF 对应 P1 纤芯处实测接收光功率。",
    }
    result = respond(module, load_profile("module"))
    assert result["delivered_ids"] == ["local_rx"] and "-42" not in result["content"]
    assert "1550" not in result["content"]


def test_operator_optional_otdr_does_not_reveal_distance_with_rx_only_request():
    pending = {
        "target_ref": "RO002",
        "expected_fields": ["P1_ODF_rx_dbm", "otdr_distance(可选)"],
        "instructions": "测 RO002/P1 ODF 收光；若做 OTDR 再提供距离。",
    }
    assert respond(pending, load_profile("fiber"))["delivered_ids"] == ["local_rx"]


def test_partition_rejects_same_alarm_family_even_with_different_wording_and_libraries():
    samples = [
        {
            "id": "a",
            "group_id": "first",
            "split": "dev",
            "query": "接口无光",
            "relevant_sources": [{"source_path": "OTN/02/RLOS.md"}],
        },
        {
            "id": "b",
            "group_id": "second",
            "split": "test",
            "query": "接收没有信号",
            "relevant_sources": [{"source_path": "FW/02/RLOS.md"}],
        },
    ]
    with pytest.raises(ValueError, match="family"):
        validate_partition(samples)


async def test_stale_metric_cache_does_not_backdate_current_alarm_records():
    env = NetworkEnvironment(seed("fiber-v2"))
    args = {"device_id": "RO002", "port": "P1"}
    power = await env.query("query_optical_power", args, at_seconds=0)
    alarms = await env.query("query_alarms", args, at_seconds=0)
    assert "measurement_time" in power["data"]
    assert "measurement_time" not in alarms["data"]
    assert alarms["data"]["alarm_records"][0]["occurred_at"]


async def test_failed_dev_gate_never_enters_database_worker_or_model(tmp_path, monkeypatch):
    import hashlib
    import importlib.util
    from types import SimpleNamespace

    from netops.config import Settings

    spec = importlib.util.spec_from_file_location(
        "offline_diagnosis_gate_test", ROOT / "scripts/evaluate_diagnosis.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cfg = Settings(_env_file=None, model_mode="openai", model_api_key="unit-test-placeholder")
    monkeypatch.setattr(module, "Settings", lambda: cfg)

    def forbidden_application(*args, **kwargs):
        raise AssertionError("Database/model application must not be constructed")

    async def forbidden_guard(*args, **kwargs):
        raise AssertionError("Worker/database connection must not be entered")

    monkeypatch.setattr(module, "application", forbidden_application)
    monkeypatch.setattr(module, "guard_connection", forbidden_guard)
    previous = tmp_path / "failed-dev.json"
    previous.write_text(
        json.dumps(
            {
                "dataset_sha256": hashlib.sha256(
                    (ROOT / "evals/diagnosis-candidates.json").read_bytes()
                ).hexdigest(),
                "fixture_fingerprints": module.fixture_fingerprints(),
                "protocol_stable": False,
            }
        )
    )
    args = SimpleNamespace(phase="test", dev_report=str(previous), resume_report=None)
    with pytest.raises(SystemExit, match="gate not passed"):
        await module.main(args)
