"""HTTP-stub engineering tests with real PostgreSQL/Saver, never model-effect claims."""

import json
import uuid
from datetime import UTC, datetime

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select
from test_runtime import create, next_job

from netops.api.app import UserMessage
from netops.bootstrap import application
from netops.runtime.recovery import config
from netops.runtime.worker import Worker
from netops.storage.models import ToolCall
from simulator.environment import NetworkEnvironment

pytestmark = pytest.mark.integration


class PolicyStub:
    def __init__(self, strategy):
        self.strategy, self.contexts = strategy, []

    def __call__(self, request):
        c = json.loads(json.loads(request.content)["messages"][1]["content"])
        self.contexts.append(c)
        assert "scenario" not in c and "hidden_root_causes" not in c
        if self.strategy == "react":
            assert "plan" not in c and "hypotheses" not in c
        if not c["evidence"]:
            action = {
                "kind": "BATCH_TOOLS",
                "calls": [
                    {
                        "kind": "CALL_TOOL",
                        "tool_name": name,
                        "arguments": {"device_id": "RO002", "port": "P1"},
                    }
                    for name in ["query_device_status", "query_alarms", "query_topology"]
                ],
            }
        elif not c["knowledge_refs"]:
            action = {"kind": "RETRIEVE", "query": "RLOS", "knowledge_kind": "sop"}
        elif not any(e["source_type"] == "human" for e in c["evidence"]):
            action = {
                "kind": "ASK_HUMAN",
                "target_ref": "RO002",
                "instructions": "本端ODF接收光功率及测量时间？",
                "expected_fields": ["local_rx_dbm"],
            }
        else:
            action = {
                "kind": "ESCALATE",
                "reason": "工程测试结束，未确认根因",
                "missing_observations": ["对端实测"],
            }
        data = {"action": action}
        if self.strategy == "current":
            items = action["calls"] if action["kind"] == "BATCH_TOOLS" else [action]
            steps = []
            for i, item in enumerate(items):
                if item["kind"] in {"CALL_TOOL", "RETRIEVE", "ASK_HUMAN"}:
                    sid = f"s{c['budget']['decisions']}-{i}"
                    item["step_id"] = sid
                    steps.append({"id": sid, "objective": "工程查询", "action_type": item["kind"]})
            if steps:
                data["plan_update"] = {"upsert": steps}
        elif self.strategy == "lightweight":
            data.update(current_goal="检查观测", hypothesis_updates=[])
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(data)}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
            },
        )


def real_cfg(cfg, strategy):
    return cfg.model_copy(
        update={
            "model_mode": "openai",
            "model_api_key": SecretStr("engineering-stub"),
            "planner_strategy": strategy,
            "tool_batch_size": 3,
        }
    )


@pytest.mark.parametrize("strategy", ["current", "react", "lightweight"])
async def test_all_policies_batch_interrupt_and_restart(cfg, strategy):
    cfg = real_cfg(cfg, strategy)
    stub = PolicyStub(strategy)
    async with application(cfg, model_transport=httpx.MockTransport(stub)) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert view["status"] == "WAITING_HUMAN" and len(view["evidence"]) == 3
        rid = view["pending_observation"]["request_id"]
        calls = view["execution"]["tool_calls"]
        assert calls == 3
        assert view["budget"]["decisions"] == 3 and view["model_usage"]["calls"] == 3
    async with application(cfg, model_transport=httpx.MockTransport(stub)) as app:
        await app.runtime.submit(
            ids["session_id"],
            UserMessage(
                content="本端ODF接收 -48 dBm",
                observed_at=datetime.now(UTC),
                request_id=rid,
                client_message_id=str(uuid.uuid4()),
            ),
        )
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert view["status"] == "SUCCEEDED" and view["report"]["outcome"] == "ESCALATED"
        assert view["execution"]["tool_calls"] == calls and view["model_usage"]["calls"] == 4
        assert set(app.graph.get_graph().nodes) == {
            "__start__",
            "__end__",
            "initialize",
            "decide",
            "execute_tool",
            "retrieve",
            "wait_human",
            "observe",
            "finalize",
        }


async def test_process_exit_mid_batch_resumes_only_missing_calls(cfg, monkeypatch):
    cfg = real_cfg(cfg, "lightweight")
    stub = PolicyStub("lightweight")
    original = NetworkEnvironment.query
    seen = []

    async def crash(self, name, args):
        seen.append(name)
        if len(seen) == 2:
            raise RuntimeError("injected process death before second tool")
        return await original(self, name, args)

    monkeypatch.setattr(NetworkEnvironment, "query", crash)
    async with application(cfg, model_transport=httpx.MockTransport(stub)) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        with pytest.raises(RuntimeError, match="injected process death"):
            await worker.execute(job)
        snap = await app.graph.aget_state(config(ids["run_id"]))
        assert snap.next == ("execute_tool",)
        async with app.sessions() as s:
            rows = list((await s.scalars(select(ToolCall))).all())
            assert len(rows) == 1 and rows[0].action_id.endswith(":tool:1")
            original_id = rows[0].id
    monkeypatch.setattr(NetworkEnvironment, "query", original)
    async with application(cfg, model_transport=httpx.MockTransport(stub)) as app:
        worker = Worker(app)
        await worker.recover()
        job = await worker.claim()
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert view["status"] == "WAITING_HUMAN" and view["execution"]["tool_calls"] == 3
        assert len(view["evidence"]) == 3 and len(stub.contexts) == 3
        async with app.sessions() as s:
            rows = list((await s.scalars(select(ToolCall))).all())
            assert len(rows) == 3 and original_id in [r.id for r in rows]


async def test_no_data_batch_status_is_visible_and_not_measured_evidence(cfg):
    cfg = real_cfg(cfg, "react")
    contexts = []

    def handler(request):
        c = json.loads(json.loads(request.content)["messages"][1]["content"])
        contexts.append(c)
        if len(contexts) == 1:
            a = {
                "kind": "BATCH_TOOLS",
                "calls": [
                    {"kind": "CALL_TOOL", "tool_name": n, "arguments": {"device_id": "RO002", "port": "P1"}}
                    for n in ["query_performance", "query_device_status"]
                ],
            }
        else:
            assert c["last_result"]["results"][0]["status"] == "NO_DATA"
            assert c["unavailable_tool_results"][0]["status"] == "NO_DATA"
            candidate = next(
                x for x in c["legal_action_space"]["tool_candidates"] if x["tool_name"] == "query_performance"
            )
            assert candidate["status"] == "UNAVAILABLE_RECENT"
            assert all(e["observation_type"] != "query_performance" for e in c["evidence"])
            a = {
                "kind": "ESCALATE",
                "reason": "性能数据缺失，不当作正常值",
                "missing_observations": ["性能数据"],
            }
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"action": a})}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
            },
        )

    async with application(cfg, model_transport=httpx.MockTransport(handler)) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert view["execution"]["tool_calls"] == 2 and view["model_usage"]["calls"] == 2
        assert view["report"]["outcome"] == "ESCALATED"
        assert {p["status"] for p in view["plan"]} == {"DONE", "BLOCKED"}


async def test_http_retry_reservation_recomposes_terminal_context_and_counts_decisions(cfg):
    cfg = real_cfg(cfg, "react").model_copy(update={"max_model_calls": 2, "model_request_attempts": 2})
    requests = []

    def handler(request):
        c = json.loads(json.loads(request.content)["messages"][1]["content"])
        requests.append(c)
        if len(requests) == 1:
            assert not c["legal_action_space"]["final_only"]
            return httpx.Response(503)
        assert c["legal_action_space"]["final_only"] and c["tools"] == []
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {
                                    "action": {
                                        "kind": "ESCALATE",
                                        "reason": "预算内不能补齐观测",
                                        "missing_observations": ["当前告警"],
                                    }
                                }
                            )
                        },
                    }
                ],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
            },
        )

    async with application(cfg, model_transport=httpx.MockTransport(handler)) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        v = await app.runtime.run_view(ids["run_id"])
        assert v["budget"]["decisions"] == v["execution"]["logical_decisions"] == 2
        assert v["budget"]["invalid"] == 0 and v["execution"]["tool_calls"] == 0
        assert v["model_usage"]["calls"] == 2 and len(requests) == 2
        assert v["report"]["outcome"] == "ESCALATED"
