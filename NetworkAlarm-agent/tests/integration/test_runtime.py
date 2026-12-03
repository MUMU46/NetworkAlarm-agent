import uuid

import pytest
from langgraph.types import Command
from sqlalchemy import select

from netops.api.app import NewIncident, UserMessage
from netops.bootstrap import application
from netops.runtime.recovery import config
from netops.runtime.service import Conflict
from netops.runtime.worker import Worker, guard_connection
from netops.storage.models import ToolCall

pytestmark = pytest.mark.integration


async def create(app, scenario="fiber"):
    return await app.runtime.create(
        NewIncident(
            content="集成测试 RO002/P1 RLOS，业务中断", client_request_id=str(uuid.uuid4()), scenario=scenario
        )
    )


async def next_job(app):
    worker = Worker(app)
    job = await worker.claim()
    assert job
    return worker, job


@pytest.mark.parametrize(
    "scenario,feedback,expected",
    [
        (
            "fiber",
            "本端ODF接收 -48 dBm，对端ODF发送 1 dBm，连接器检查正常，OTDR 63.5 km处异常终止",
            "线路光纤",
        ),
        ("module", "本端ODF接收 -48 dBm，对端ODF发送 -42 dBm，连接器检查正常", "发送链路"),
        ("config", "本端ODF接收 -18 dBm，对端ODF发送 1 dBm，连接器检查正常", "门限"),
    ],
)
async def test_real_postgres_interrupt_restart_resume(cfg, scenario, feedback, expected):
    async with application(cfg) as app:
        ids = await create(app, scenario)
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert view["status"] == "WAITING_HUMAN"
        assert len(view["evidence"]) == 8 and len(view["hypotheses"]) >= 4
        assert (await worker.claim()) is None  # waiting releases the worker
        request_id = view["pending_observation"]["request_id"]
        before = await app.runtime.messages(ids["session_id"])
    # All connections and compiled graph are closed; load from the official saver again.
    async with application(cfg) as app:
        view = await app.runtime.run_view(ids["run_id"])
        assert view["pending_observation"]["request_id"] == request_id
        assert len(await app.runtime.messages(ids["session_id"])) == len(before)
        reply = UserMessage(content=feedback, client_message_id=str(uuid.uuid4()), request_id=request_id)
        receipt = await app.runtime.submit(ids["session_id"], reply)
        duplicate = await app.runtime.submit(ids["session_id"], reply)
        assert duplicate["duplicate"] and duplicate["message_id"] == receipt["message_id"]
        with pytest.raises(Conflict):
            await app.runtime.submit(ids["session_id"], reply.model_copy(update={"content": "different"}))
        worker, job = await next_job(app)
        await worker.execute(job)
        result = await app.runtime.run_view(ids["run_id"])
        assert result["id"] == ids["run_id"] and result["status"] == "SUCCEEDED"
        assert expected in result["report"]["content"]["summary"]
        assert result["report"]["outcome"] == "SUSPECTED"
        assert result["incident_status"] == "AWAITING_REPAIR"
        assert not result["report"]["content"]["incident_resolved"]
        assert result["report"]["content"]["verification"]


async def test_wait_publication_crash_window_reconciles_without_duplicate(cfg):
    async with application(cfg) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        original_publish = worker.publish

        async def crash(_):
            raise RuntimeError("simulate process exit before T3")

        worker.publish = crash
        with pytest.raises(RuntimeError):
            await worker.execute(job)
        snapshot = await app.graph.aget_state(config(ids["run_id"]))
        assert snapshot.next == ("wait_human",)
        assert not any(
            m["kind"] == "observation_request" for m in await app.runtime.messages(ids["session_id"])
        )
        worker.publish = original_publish
    async with application(cfg) as app:
        worker = Worker(app)
        await worker.recover()
        job = await worker.claim()
        await worker.execute(job)
        messages = await app.runtime.messages(ids["session_id"])
        assert sum(m["kind"] == "observation_request" for m in messages) == 1
        assert (await app.runtime.run_view(ids["run_id"]))["status"] == "WAITING_HUMAN"


async def test_consumed_resume_before_publish_is_not_delivered_twice(cfg):
    async with application(cfg) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        reply = UserMessage(
            content="本端ODF接收 -48 dBm，对端ODF发送 1 dBm",
            client_message_id=str(uuid.uuid4()),
            request_id=view["pending_observation"]["request_id"],
        )
        await app.runtime.submit(ids["session_id"], reply)
        worker, job = await next_job(app)
        await app.graph.ainvoke(
            Command(resume={"request_id": job["request_id"], "message_id": job["input_message_id"]}),
            config(ids["run_id"]),
            durability="sync",
        )
        assert (await app.graph.aget_state(config(ids["run_id"]))).values["last_consumed_message_id"] == job[
            "input_message_id"
        ]
    async with application(cfg) as app:
        worker = Worker(app)
        await worker.recover()
        job = await worker.claim()
        await worker.execute(job)
        assert (await app.runtime.run_view(ids["run_id"]))["status"] == "SUCCEEDED"
        messages = await app.runtime.messages(ids["session_id"])
        assert sum(m["kind"] == "report" and m["role"] == "assistant" for m in messages) == 1


async def test_singleton_guard_and_tool_result_idempotence(cfg):
    connection = await guard_connection(cfg.dsn)
    try:
        with pytest.raises(RuntimeError):
            await guard_connection(cfg.dsn)
    finally:
        await connection.close()
    async with application(cfg) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        snapshot = await app.graph.aget_state(config(ids["run_id"]))
        async with app.sessions() as s:
            call = await s.scalar(select(ToolCall).where(ToolCall.run_id == ids["run_id"]).limit(1))
            from netops.tools.gateway import ToolGateway

            gateway = ToolGateway(app.repository, 1)
            ref = await gateway.execute(
                {
                    **snapshot.values,
                    "action": {
                        "action_id": call.action_id,
                        "tool_name": call.tool_name,
                        "arguments": call.arguments,
                    },
                }
            )
            assert ref["id"] == call.id


async def test_partial_feedback_new_request_and_progress_not_consumed(cfg):
    async with application(cfg) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        old = (await app.runtime.run_view(ids["run_id"]))["pending_observation"]["request_id"]
        old_step = (await app.runtime.run_view(ids["run_id"]))["pending_observation"]["step_id"]
        await app.runtime.submit(
            ids["session_id"],
            UserMessage(content="查询进度", client_message_id=str(uuid.uuid4()), intent="progress"),
        )
        assert (await app.runtime.run_view(ids["run_id"]))["pending_observation"]["request_id"] == old
        await app.runtime.submit(
            ids["session_id"],
            UserMessage(content="应该正常，但未测量", client_message_id=str(uuid.uuid4()), request_id=old),
        )
        worker, job = await next_job(app)
        await worker.execute(job)
        new = (await app.runtime.run_view(ids["run_id"]))["pending_observation"]["request_id"]
        assert new != old
        assert (
            next(p for p in (await app.runtime.run_view(ids["run_id"]))["plan"] if p["id"] == old_step)[
                "status"
            ]
            == "BLOCKED"
        )
        with pytest.raises(Conflict):
            await app.runtime.submit(
                ids["session_id"],
                UserMessage(content="旧回复", client_message_id=str(uuid.uuid4()), request_id=old),
            )


async def test_concurrent_feedback_accepts_one_and_cancel_refuses_running(cfg):
    import asyncio

    async with application(cfg) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        with pytest.raises(Conflict):
            await app.runtime.cancel(ids["run_id"])
        await worker.execute(job)
        p = (await app.runtime.run_view(ids["run_id"]))["pending_observation"]
        replies = [
            UserMessage(
                content=f"本端ODF接收 -48 dBm，对端ODF发送 {n} dBm",
                client_message_id=str(uuid.uuid4()),
                request_id=p["request_id"],
            )
            for n in (1, 2)
        ]
        results = await asyncio.gather(
            *(app.runtime.submit(ids["session_id"], reply) for reply in replies), return_exceptions=True
        )
        assert sum(isinstance(x, dict) for x in results) == 1
        assert sum(isinstance(x, Conflict) for x in results) == 1
        await app.runtime.cancel(ids["run_id"])
        assert (await app.runtime.run_view(ids["run_id"]))["status"] == "CANCELLED"
        assert await worker.claim() is None


async def test_tool_saved_before_checkpoint_reused_after_recovery(cfg):
    async with application(cfg) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        save = app.repository.save_tool

        async def persist_then_crash(*args):
            await save(*args)
            raise RuntimeError("exit after tool persistence, before node checkpoint")

        app.repository.save_tool = persist_then_crash
        with pytest.raises(RuntimeError):
            await worker.execute(job)
        async with app.sessions() as s:
            first = await s.scalar(select(ToolCall).where(ToolCall.run_id == ids["run_id"]))
            first_id, action_id = first.id, first.action_id
    async with application(cfg) as app:
        worker = Worker(app)
        await worker.recover()
        job = await worker.claim()
        await worker.execute(job)
        async with app.sessions() as s:
            rows = (
                await s.scalars(
                    select(ToolCall).where(ToolCall.run_id == ids["run_id"], ToolCall.action_id == action_id)
                )
            ).all()
            assert len(rows) == 1 and rows[0].id == first_id
        assert (await app.runtime.run_view(ids["run_id"]))["status"] == "WAITING_HUMAN"


async def test_input_checkpoint_continues_without_new_initial_input(cfg):
    async with application(cfg) as app:
        ids = await create(app)
        worker, job = await next_job(app)

        async def crash_input(_):
            raise RuntimeError("exit inside initialize")

        app.repository.input = crash_input
        with pytest.raises(RuntimeError):
            await worker.execute(job)
        snapshot = await app.graph.aget_state(config(ids["run_id"]))
        assert snapshot.next == ("initialize",) and snapshot.values["run_id"] == ids["run_id"]
    async with application(cfg) as app:
        worker = Worker(app)
        await worker.recover()
        job = await worker.claim()
        await worker.execute(job)
        assert (await app.runtime.run_view(ids["run_id"]))["status"] == "WAITING_HUMAN"


async def test_decision_budget_produces_inconclusive_report(cfg):
    async with application(cfg.model_copy(update={"max_decisions": 1})) as app:
        ids = await create(app)
        worker, job = await next_job(app)
        await worker.execute(job)
        view = await app.runtime.run_view(ids["run_id"])
        assert view["status"] == "SUCCEEDED" and view["report"]["outcome"] == "INCONCLUSIVE"
        assert view["budget"]["decisions"] == 1 and view["incident_status"] == "OPEN"
