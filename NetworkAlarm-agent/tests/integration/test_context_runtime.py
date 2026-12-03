import uuid

import pytest

from netops.api.app import NewIncident, UserMessage
from netops.bootstrap import application
from netops.runtime.recovery import config
from netops.runtime.worker import Worker

pytestmark = pytest.mark.integration


async def test_context_reads_only_consumed_feedback_not_future_queue_or_progress(cfg):
    async with application(cfg) as app:
        ids = await app.runtime.create(NewIncident(content="RLOS", client_request_id=str(uuid.uuid4())))
        worker = Worker(app)
        await worker.execute(await worker.claim())
        v = await app.runtime.run_view(ids["run_id"])
        assert v["status"] == "WAITING_HUMAN"
        await app.runtime.submit(
            ids["session_id"],
            UserMessage(content="查看进度", intent="progress", client_message_id=str(uuid.uuid4())),
        )
        await app.runtime.submit(
            ids["session_id"],
            UserMessage(
                content="还未测量",
                request_id=v["pending_observation"]["request_id"],
                client_message_id=str(uuid.uuid4()),
            ),
        )
        state = (await app.graph.aget_state(config(ids["run_id"]))).values
        assert await app.repository.context_messages(state) == []
        await worker.execute(await worker.claim())
        state = (await app.graph.aget_state(config(ids["run_id"]))).values
        assert [m["content"] for m in await app.repository.context_messages(state)] == ["还未测量"]
        assert state["last_consumed_message_id"]
    async with application(cfg) as reopened:
        restored = (await reopened.graph.aget_state(config(ids["run_id"]))).values
        assert restored["last_consumed_message_id"] == state["last_consumed_message_id"]
        assert [m["content"] for m in await reopened.repository.context_messages(restored)] == ["还未测量"]
        assert restored["budget"] == state["budget"]


async def test_context_budget_exhaustion_is_explicit_and_never_calls_model(cfg):
    cfg = cfg.model_copy(update={"context_input_cap": 100})
    async with application(cfg) as app:
        ids = await app.runtime.create(NewIncident(content="RLOS", client_request_id=str(uuid.uuid4())))
        worker = Worker(app)
        await worker.execute(await worker.claim())
        v = await app.runtime.run_view(ids["run_id"])
        assert v["report"]["content"]["termination"]["code"] == "CONTEXT_BUDGET_EXCEEDED"
        assert v["report"]["outcome"] == "INCONCLUSIVE" and v["model_usage"]["calls"] == 0


async def test_gateway_reuses_fresh_evidence_and_refreshes_expired_with_new_action(cfg):
    from copy import deepcopy
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import select

    from netops.storage.models import Evidence, ToolCall
    from netops.tools.gateway import ToolGateway

    async with application(cfg) as app:
        ids = await app.runtime.create(NewIncident(content="RLOS", client_request_id=str(uuid.uuid4())))
        worker = Worker(app)
        await worker.execute(await worker.claim())
        state = deepcopy((await app.graph.aget_state(config(ids["run_id"]))).values)
        original = next(
            e
            for e in await app.repository.evidence(ids["run_id"])
            if e["observation_type"] == "query_device_status"
        )
        state["action"] = {
            "kind": "CALL_TOOL",
            "action_id": "reuse-test",
            "tool_name": "query_device_status",
            "arguments": original["value"]["_query"],
        }
        gateway = ToolGateway(app.repository, 8)
        reused = await gateway.execute(state)
        assert reused["id"] == original["source_ref"]
        async with app.sessions.begin() as s:
            row = await s.get(Evidence, original["id"])
            row.valid_until = datetime.now(UTC) - timedelta(seconds=1)
        state["action"]["action_id"] = "refresh-test"
        refreshed = await gateway.execute(state)
        assert refreshed["id"] != reused["id"]
        async with app.sessions() as s:
            assert await s.scalar(
                select(ToolCall).where(ToolCall.run_id == ids["run_id"], ToolCall.action_id == "refresh-test")
            )
        observed = await app.repository.observe({**state, "result_ref": refreshed})
        assert observed and observed[0]["valid_until"] > datetime.now(UTC)
