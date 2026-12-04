"""Engineering tests through the real adapter + HTTP stub, NOT LLM evaluation."""

import json
import uuid
from datetime import UTC, datetime

import httpx
import pytest
from pydantic import SecretStr

# Reuse the existing isolated PostgreSQL fixtures and Runtime helpers.
from test_runtime import create, next_job

from netops.api.app import UserMessage
from netops.bootstrap import application
from netops.config import ROOT

pytestmark = pytest.mark.integration


class ObservationDrivenStub:
    """Explicit test policy; only sees the outbound context, never hidden causes."""

    def __init__(self, invalid_first=False):
        self.contexts = []
        self.invalid_first = invalid_first

    def __call__(self, request):
        body = json.loads(request.content)
        context = json.loads(body["messages"][1]["content"])
        assert "scenario" not in context and "gold" not in context
        self.contexts.append(context)
        if self.invalid_first and len(self.contexts) == 1:
            decision = {
                "action": {
                    "kind": "CALL_TOOL",
                    "step_id": "illegal",
                    "tool_name": "reboot",
                    "arguments": {"device_id": "RO002", "port": "P1"},
                },
                "plan_update": [{"id": "illegal", "objective": "bad", "action_type": "CALL_TOOL"}],
            }
        elif context.get("legal_action_space", {}).get("final_only"):
            decision = {"action": {"kind": "ESCALATE", "reason": "测试终止轮", "missing_observations": []}}
        else:
            decision = self.plan(context)
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(decision)}}],
                "usage": {"prompt_tokens": 200, "completion_tokens": 80, "total_tokens": 280},
            },
        )

    def plan(self, c):
        target = c["target"]
        device, port = target["device_id"], target["port"]
        evidence = [e for e in c["evidence"] if e["fresh"]]
        by_key = {(e["observation_type"], e["entity_id"]): e for e in evidence}
        # Completed context rows are read-only projections, not executable PlanStep proposals.
        plan = [p for p in c["plan"] if p["status"] not in {"DONE", "SUPERSEDED"}] or [
            {"id": "line-check", "objective": "现场核对线路假设", "action_type": "ASK_HUMAN"}
        ]

        def tool(name, dev):
            key = f"{name}-{dev}"
            return {
                "plan_update": plan + [{"id": key, "objective": name, "action_type": "CALL_TOOL"}],
                "action": {
                    "kind": "CALL_TOOL",
                    "step_id": key,
                    "tool_name": name,
                    "arguments": {"device_id": dev, "port": port},
                },
            }

        for name in [
            "query_device_status",
            "query_alarms",
            "query_topology",
            "query_optical_power",
            "query_config",
        ]:
            if (name, device) not in by_key:
                result = tool(name, device)
                power = by_key.get(("query_optical_power", device))
                result["hypothesis_updates"] = [
                    {
                        "id": "h-line",
                        "cause": "线路异常",
                        "target_entity": device,
                        "supporting_evidence": [power["id"]]
                        if power and power["value"]["rx_dbm"] < -30
                        else [],
                    }
                ]
                return result
        if not c["knowledge_refs"]:
            return {"action": {"kind": "RETRIEVE", "query": "RLOS"}}
        cfg_value = by_key[("query_config", device)]["value"]
        if cfg_value["loss_threshold_dbm"] > cfg_value["approved_threshold_dbm"]:
            branch = "check-config"
        else:
            link = by_key[("query_topology", device)]["value"]["links"][0]
            peer = link["a"] if link["b"] == device else link["b"]
            if ("query_optical_power", peer) not in by_key:
                return tool("query_optical_power", peer)
            peer_power = by_key[("query_optical_power", peer)]
            branch = "check-transmit" if peer_power["value"]["tx_dbm"] < -30 else "line-check"
            if branch == "check-transmit" and ("query_alarms", peer) not in by_key:
                result = tool("query_alarms", peer)
                result["hypothesis_updates"] = [
                    {
                        "id": "h-line",
                        "cause": "线路异常",
                        "target_entity": device,
                        "contradicting_evidence": [peer_power["id"]],
                    }
                ]
                return result
        human = [e for e in evidence if e["source_type"] == "human" and not e["value"]["unknown_fields"]]
        if human:
            return {
                "action": {
                    "kind": "FINALIZE",
                    "conclusion_draft": "基于观测形成候选，等待复核",
                    "evidence_ids": [e["id"] for e in evidence],
                    "repair_plan": ["授权人员复测并验证业务恢复"],
                }
            }
        if branch != "line-check":
            plan = [p for p in plan if p["id"] != "line-check"]
            plan.append({"id": branch, "objective": branch, "action_type": "ASK_HUMAN"})
        return {
            "plan_update": plan,
            "action": {
                "kind": "ASK_HUMAN",
                "step_id": branch,
                "target_ref": device,
                "instructions": f"{branch}: 请提供本端 ODF 接收、对端 ODF 发送的现场实测及对象和时间",
                "expected_fields": ["local_rx_dbm", "peer_tx_dbm"],
            },
        }


@pytest.mark.parametrize(
    "scenario,feedback,branch",
    [
        ("fiber", "本侧ODF收光测了 -48 dBm，对站ODF发光为 1 dBm", "line-check"),
        ("module", "本侧ODF收光测了 -48 dBm，对站ODF发光为 -42 dBm", "check-transmit"),
        ("config", "本侧ODF收光测了 -18 dBm，对站ODF发光为 1 dBm", "check-config"),
    ],
)
async def test_openai_mode_stub_different_paths_replan_and_same_run_resume(cfg, scenario, feedback, branch):
    cfg = cfg.model_copy(update={"model_mode": "openai", "model_api_key": SecretStr("stub-key")})
    stub = ObservationDrivenStub()
    transport = httpx.MockTransport(stub)
    async with application(cfg, model_transport=transport) as app:
        ids = await create(app, scenario)
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert view["status"] == "WAITING_HUMAN" and view["pending_observation"]["step_id"] == branch
        assert len(stub.contexts[-1]["sops"]) == 1
        if scenario == "module":
            assert next(h for h in view["hypotheses"] if h["id"] == "h-line")["status"] == "CONTRADICTED"
        if scenario != "fiber":
            assert next(p for p in view["plan"] if p["id"] == "line-check")["status"] == "SUPERSEDED"
        calls_before = view["model_usage"]["calls"]
        request_id = view["pending_observation"]["request_id"]
    # Actual saver/connection teardown; same real-mode manifest and Run on reopen.
    async with application(cfg, model_transport=transport) as app:
        assert (await app.runtime.run_view(ids["run_id"]))["pending_observation"]["request_id"] == request_id
        await app.runtime.submit(
            ids["session_id"],
            UserMessage(
                content=feedback,
                request_id=request_id,
                client_message_id=str(uuid.uuid4()),
                observed_at=datetime.now(UTC),
            ),
        )
        worker, job = await next_job(app)
        await worker.execute(job)
        completed = await app.runtime.run_view(ids["run_id"])
        assert completed["id"] == ids["run_id"] and completed["status"] == "SUCCEEDED"
        assert completed["report"]["outcome"] == "SUSPECTED" and completed["model_mode"] == "openai"
        # Explicit simulated measurement time makes this a genuine FINALIZE test;
        # legacy program hints must not mask a budget-stopped stub.
        assert any(
            e["kind"] == "decision" and e["payload"]["action"]["kind"] == "FINALIZE"
            for e in await app.runtime.events(ids["run_id"])
        )
        assert completed["model_usage"]["calls"] > calls_before
        assert completed["model_usage"]["total_tokens"] == completed["model_usage"]["calls"] * 280
        human = next(e for e in completed["evidence"] if e["source_type"] == "human")
        assert human["source_ref"] == human["value"]["source_message_id"]
        assert human["value"]["request_id"] == request_id
        assert stub.contexts[-1]["recent_user_messages"][-1]["content"] == feedback
        output = ROOT / "artifacts" / "engineering-phase2a"
        output.mkdir(parents=True, exist_ok=True)
        (output / f"{scenario}.json").write_text(
            json.dumps(
                {
                    "experiment_type": "DETERMINISTIC_HTTP_STUB_NOT_REAL_LLM",
                    "usage_kind": "SYNTHETIC_TEST_COUNTERS",
                    "external_provider_cost": 0,
                    "scenario": scenario,
                    "run_id": ids["run_id"],
                    "selected_branch": branch,
                    "view": completed,
                    "events": await app.runtime.events(ids["run_id"]),
                    "messages": await app.runtime.messages(ids["session_id"]),
                },
                ensure_ascii=False,
                indent=2,
                default=str,
            )
        )


async def test_invalid_action_feedback_corrected_before_tool_execution(cfg):
    cfg = cfg.model_copy(
        update={"model_mode": "openai", "model_api_key": SecretStr("stub-key"), "max_decisions": 3}
    )
    stub = ObservationDrivenStub(invalid_first=True)
    async with application(cfg, model_transport=httpx.MockTransport(stub)) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert "Unregistered" in stub.contexts[1]["last_error"]
        events = await app.runtime.events(ids["run_id"])
        tools = [e for e in events if e["kind"] == "tool_completed"]
        assert len(tools) == 1 and tools[0]["payload"]["tool_name"] == "query_device_status"
        assert view["report"]["outcome"] == "ESCALATED"
        assert view["budget"]["decisions"] == 3


async def test_invalid_json_is_corrected_only_within_harness_budget(cfg):
    cfg = cfg.model_copy(update={"model_mode": "openai", "model_api_key": SecretStr("stub-key")})
    contexts = []

    def broken(request):
        contexts.append(json.loads(json.loads(request.content)["messages"][1]["content"]))
        return httpx.Response(
            200, json={"choices": [{"finish_reason": "stop", "message": {"content": "{bad json"}}]}
        )

    async with application(cfg, model_transport=httpx.MockTransport(broken)) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert len(contexts) == 2 and contexts[1]["last_error"]
        assert view["budget"]["invalid"] == 2 and view["report"]["outcome"] == "INCONCLUSIVE"
        assert view["model_usage"]["usage_missing_calls"] == 2


async def test_http_401_does_not_switch_to_fake_or_produce_diagnosis(cfg):
    cfg = cfg.model_copy(update={"model_mode": "openai", "model_api_key": SecretStr("stub-key")})
    async with application(cfg, model_transport=httpx.MockTransport(lambda _: httpx.Response(401))) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert view["model_usage"]["calls"] == 1 and not view["evidence"]
        assert (
            view["report"]["outcome"] == "INCONCLUSIVE"
            and "provider_http_401" in view["report"]["content"]["summary"]
        )


async def test_repeated_action_without_observation_is_bounded(cfg):
    cfg = cfg.model_copy(update={"model_mode": "openai", "model_api_key": SecretStr("stub-key")})
    payload = {"action": {"kind": "RETRIEVE", "query": "not-a-known-alarm"}}
    count = 0

    def repeated(_):
        nonlocal count
        count += 1
        current = (
            {
                "plan_update": [{"id": "model", "objective": "取得型号", "action_type": "CALL_TOOL"}],
                "action": {
                    "kind": "CALL_TOOL",
                    "step_id": "model",
                    "tool_name": "query_device_status",
                    "arguments": {"device_id": "RO002", "port": "P1"},
                },
            }
            if count == 1
            else payload
        )
        return httpx.Response(
            200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(current)}}]}
        )

    async with application(cfg, model_transport=httpx.MockTransport(repeated)) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert view["report"]["outcome"] == "INCONCLUSIVE"
        assert view["budget"]["repeats"] == 2 and view["model_usage"]["calls"] == 5


async def test_partial_provider_usage_is_explicitly_unknown(cfg):
    cfg = cfg.model_copy(update={"model_mode": "openai", "model_api_key": SecretStr("stub-key")})
    body = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps(
                        {
                            "action": {
                                "kind": "ESCALATE",
                                "reason": "insufficient evidence",
                                "missing_observations": [],
                            }
                        }
                    )
                },
            }
        ],
        "usage": {"prompt_tokens": 100},
    }
    async with application(
        cfg, model_transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body))
    ) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        usage = (await app.runtime.run_view(ids["run_id"]))["model_usage"]
        assert usage["calls"] == usage["usage_missing_calls"] == 1
        assert usage["prompt_tokens"] == 100 and usage["cost"] is None


@pytest.mark.parametrize("failure", ["plan_status", "hypothesis_target"])
async def test_observed_real_provider_contract_error_has_actionable_correction(cfg, failure):
    cfg = cfg.model_copy(
        update={"model_mode": "openai", "model_api_key": SecretStr("stub-key"), "max_decisions": 3}
    )
    contexts = []

    def handler(request):
        c = json.loads(json.loads(request.content)["messages"][1]["content"])
        contexts.append(c)
        decision = {
            "plan_update": [{"id": "check", "objective": "读取状态", "action_type": "CALL_TOOL"}],
            "action": {
                "kind": "CALL_TOOL",
                "step_id": "check",
                "tool_name": "query_device_status",
                "arguments": {"device_id": "RO002", "port": "P1"},
            },
        }
        if len(contexts) == 1:
            if failure == "plan_status":
                decision["plan_update"][0]["status"] = "RUNNING"
            else:
                decision["hypothesis_updates"] = [{"id": "h", "cause": "待查", "target_entity": "RO002/P1"}]
        if c.get("legal_action_space", {}).get("final_only"):
            decision = {"action": {"kind": "ESCALATE", "reason": "测试终止轮", "missing_observations": []}}
        return httpx.Response(
            200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(decision)}}]}
        )

    async with application(cfg, model_transport=httpx.MockTransport(handler)) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert view["execution"]["rejected_decisions"] == 1 and view["execution"]["tool_calls"] == 1
        assert (
            "PENDING" in contexts[1]["last_error"]
            if failure == "plan_status"
            else "target.device_id=RO002" in contexts[1]["last_error"]
        )
        events = await app.runtime.events(ids["run_id"])
        assert next(e for e in events if e["kind"] == "decision_rejected")["payload"]["proposal"]
        assert view["report"]["content"]["termination"]["code"] == "MODEL_ESCALATION"
        assert view["budget"]["decisions"] == 3


async def test_rejected_decisions_report_exact_stop_reason_and_no_fake_tool_calls(cfg):
    cfg = cfg.model_copy(update={"model_mode": "openai", "model_api_key": SecretStr("stub-key")})
    payload = {
        "hypothesis_updates": [{"id": "h", "cause": "unknown", "target_entity": "wrong-device"}],
        "action": {"kind": "ESCALATE", "reason": "stop", "missing_observations": []},
    }

    def handler(_):
        return httpx.Response(
            200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(payload)}}]}
        )

    async with application(cfg, model_transport=httpx.MockTransport(handler)) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert view["execution"]["tool_calls"] == 0 and view["execution"]["rejected_decisions"] == 2
        assert view["report"]["content"]["termination"]["code"] == "DECISION_VALIDATION_LIMIT"
        assert "target.device_id=RO002" in view["report"]["content"]["summary"]
