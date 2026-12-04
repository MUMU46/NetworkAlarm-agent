import json

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from netops.agent.model import ModelOutputError, ModelUnavailable, OpenAIModel, decision_json_schema
from netops.config import Settings


def cfg(**kw):
    return Settings(
        _env_file=None, model_mode="openai", model_api_key=SecretStr("test-key-never-persist"), **kw
    )


def envelope(value, finish="stop", usage=True):
    body = {"choices": [{"finish_reason": finish, "message": {"content": json.dumps(value)}}]}
    if usage:
        body["usage"] = {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}
    return body


ESCALATE = {"action": {"kind": "ESCALATE", "reason": "证据不足", "missing_observations": ["ODF"]}}


class Audit:
    def __init__(self):
        self.calls = []

    async def audit(self, run_id, kind, payload):
        self.calls.append(payload)

    async def model_usage(self, run_id):
        return {"calls": len(self.calls)}


@pytest.mark.parametrize(
    "action",
    [
        ESCALATE["action"],
        {"kind": "FINALIZE", "conclusion_draft": "待复核", "evidence_ids": ["e"], "repair_plan": ["复测"]},
        {"kind": "RETRIEVE", "query": "RLOS"},
        {
            "kind": "CALL_TOOL",
            "step_id": "s",
            "tool_name": "query_alarms",
            "arguments": {"device_id": "RO002", "port": "P1"},
        },
        {
            "kind": "ASK_HUMAN",
            "step_id": "s",
            "target_ref": "RO002",
            "instructions": "复测",
            "expected_fields": ["local_rx_dbm"],
        },
    ],
)
async def test_json_output_transport_all_action_shapes_and_telemetry(action):
    audit = Audit()

    def handler(request):
        assert str(request.url) == "https://api.deepseek.com/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "deepseek-flash"
        assert body["response_format"] == {"type": "json_object"}
        assert body["thinking"] == {"type": "disabled"}
        assert "JSON schema" in body["messages"][0]["content"]
        return httpx.Response(200, json=envelope({"action": action}))

    result = await OpenAIModel(cfg(), audit, transport=httpx.MockTransport(handler)).decide({}, run_id="r")
    assert result.action.kind == action["kind"]
    assert len(audit.calls) == 1 and audit.calls[0]["usage"]["total_tokens"] == 120
    assert audit.calls[0]["latency_ms"] >= 0 and audit.calls[0]["status"] == "OK"
    assert "test-key" not in json.dumps(audit.calls)


@pytest.mark.parametrize(
    "value,finish",
    [
        ({"action": {"kind": "REBOOT"}}, "stop"),
        ({"action": {**ESCALATE["action"], "unknown": True}}, "stop"),
        (ESCALATE, "length"),
        (ESCALATE, "content_filter"),
    ],
)
async def test_invalid_schema_and_incomplete_generation_not_accepted(value, finish):
    audit = Audit()
    model = OpenAIModel(
        cfg(),
        audit,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=envelope(value, finish))),
    )
    with pytest.raises(ModelOutputError):
        await model.decide({}, run_id="r")
    assert audit.calls[0]["status"] == "FAILED" and audit.calls[0]["usage"]["total_tokens"] == 120


@pytest.mark.parametrize("failure", [429, 503, "timeout"])
async def test_transient_failure_is_bounded_and_accounted(failure):
    audit = Audit()
    count = 0

    def handler(request):
        nonlocal count
        count += 1
        if count == 1:
            if failure == "timeout":
                raise httpx.ReadTimeout("test-key-never-persist", request=request)
            return httpx.Response(failure, json={"error": "test-key-never-persist"})
        return httpx.Response(200, json=envelope(ESCALATE))

    await OpenAIModel(cfg(), audit, transport=httpx.MockTransport(handler)).decide({}, run_id="r")
    assert count == 2 and len(audit.calls) == 2
    assert audit.calls[0]["usage"] is None
    assert "test-key" not in json.dumps(audit.calls)


@pytest.mark.parametrize("status", [400, 401, 403])
async def test_permanent_provider_error_never_retries_or_falls_back(status):
    audit = Audit()
    model = OpenAIModel(
        cfg(),
        audit,
        transport=httpx.MockTransport(lambda _: httpx.Response(status, text="test-key-never-persist")),
    )
    with pytest.raises(ModelUnavailable, match=f"provider_http_{status}"):
        await model.decide({}, run_id="r")
    assert len(audit.calls) == 1


async def test_exhausted_network_and_call_budget():
    audit = Audit()
    model = OpenAIModel(
        cfg(max_model_calls=1), audit, transport=httpx.MockTransport(lambda _: httpx.Response(503))
    )
    with pytest.raises(ModelUnavailable, match="budget"):
        await model.decide({}, run_id="r")
    assert len(audit.calls) == 1


async def test_missing_usage_is_unknown_not_zero_usage():
    audit = Audit()
    await OpenAIModel(
        cfg(),
        audit,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=envelope(ESCALATE, usage=False))),
    ).decide({}, run_id="r")
    assert audit.calls[0]["usage"] is None


def test_missing_key_and_unsafe_endpoint_fail_explicitly():
    with pytest.raises(ValueError, match="no Fake fallback"):
        OpenAIModel(cfg().model_copy(update={"model_api_key": SecretStr("")}))
    for endpoint in (
        "https://key:secret@example.com",
        "http://example.com",
        "https://example.com?api_key=secret",
    ):
        with pytest.raises(ValidationError):
            cfg(model_base_url=endpoint)


@pytest.mark.parametrize(
    "body",
    [
        [],
        {"choices": []},
        {"choices": [None]},
        {"choices": [{"finish_reason": "stop", "message": {"content": "   "}}]},
    ],
)
async def test_malformed_or_empty_provider_envelope_is_a_bounded_output_error(body):
    model = OpenAIModel(cfg(), transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body)))
    with pytest.raises(ModelOutputError):
        await model.decide({})


def test_model_schema_makes_runtime_owned_status_and_device_scope_explicit():
    schema = decision_json_schema({"target": {"device_id": "RO002", "port": "P1"}})
    assert schema["$defs"]["PlanStep"]["properties"]["status"]["const"] == "PENDING"
    assert schema["$defs"]["HypothesisUpdate"]["properties"]["target_entity"]["const"] == "RO002"
    assert schema["$defs"]["HumanAction"]["properties"]["target_ref"]["const"] == "RO002"
    assert schema["$defs"]["HypothesisUpdate"]["properties"]["supporting_evidence"]["maxItems"] == 0
    schema = decision_json_schema({"evidence": [{"id": "e1"}]})
    assert schema["$defs"]["HypothesisUpdate"]["properties"]["supporting_evidence"]["items"]["enum"] == ["e1"]


async def test_transport_retry_cannot_spend_last_request_on_exploration():
    from netops.agent.model import TerminalRequestReserved
    from netops.agent.policy import action_space

    config = cfg(max_model_calls=2, model_request_attempts=2)
    state = {
        "target": {"device_id": "RO002", "port": "P1"},
        "plan": [],
        "budget": {"decisions": 0, "actions": 0},
    }
    audit = Audit()
    seen = []

    def transport(request):
        body = json.loads(request.content)
        seen.append(json.loads(body["messages"][1]["content"]))
        return httpx.Response(503) if len(seen) == 1 else httpx.Response(200, json=envelope(ESCALATE))

    model = OpenAIModel(config, audit, transport=httpx.MockTransport(transport))
    with pytest.raises(TerminalRequestReserved):
        await model.decide({"legal_action_space": action_space(state, [], config)}, run_id="r")
    assert len(seen) == 1
    result = await model.decide(
        {"legal_action_space": action_space(state, [], config, model_calls=1)}, run_id="r"
    )
    assert result.action.kind == "ESCALATE" and len(seen) == 2
    assert seen[-1]["legal_action_space"]["final_only"]
