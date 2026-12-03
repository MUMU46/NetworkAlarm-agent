"""One serial worker. Advisory lock prevents accidental overlapping processes only."""

import asyncio
import logging
import signal
from datetime import UTC, datetime

import psycopg
from langgraph.types import Command
from sqlalchemy import select

from netops.bootstrap import application
from netops.runtime.recovery import RecoveryRequired, classify, config, pending
from netops.storage.models import Incident, Job, Run
from netops.storage.repository import add_message_once, data, event

log = logging.getLogger(__name__)
WORKER_LOCK = 7193426103


class Worker:
    def __init__(self, app):
        self.app = app
        self.stopping = asyncio.Event()
        self.recovered = set()

    async def recover(self):
        # Only called under singleton guard after old process termination is confirmed by start.sh.
        async with self.app.sessions() as s:
            ids = list((await s.scalars(select(Job.id).where(Job.status == "RUNNING"))).all())
        for job_id in ids:
            async with self.app.sessions.begin() as s:
                old = await s.get(Job, job_id)
                run = await s.scalar(select(Run).where(Run.id == old.run_id).with_for_update())
                job = await s.scalar(select(Job).where(Job.id == job_id).with_for_update())
                if run.status == "RUNNING" and job.status == "RUNNING":
                    job.status, run.status = "READY", "QUEUED"
                    self.recovered.add(job.id)
                elif run.status != "CANCELLED":
                    run.status, job.status = "RECOVERY_REQUIRED", "FAILED"
                    run.error_code = "Inconsistent unfinished job/run state"

    async def claim(self):
        async with self.app.sessions() as s:
            candidate = await s.scalar(
                select(Job)
                .where(Job.status == "READY", Job.available_at <= datetime.now(UTC))
                .order_by(Job.available_at, Job.id)
                .limit(1)
            )
            if not candidate:
                return None
            job_id, run_id = candidate.id, candidate.run_id
        async with self.app.sessions.begin() as s:
            run = await s.scalar(select(Run).where(Run.id == run_id).with_for_update())
            job = await s.scalar(select(Job).where(Job.id == job_id).with_for_update())
            if job.status != "READY" or run.status != "QUEUED":
                return None
            if job.attempts >= 3:
                job.status, run.status = "FAILED", "RECOVERY_REQUIRED"
                run.error_code = job.last_error = (
                    "Job attempt budget exhausted; inspect checkpoint and original job"
                )
                await event(s, run_id, "recovery_required", {"error": "job_attempt_budget"})
                return None
            job.status, run.status = "RUNNING", "RUNNING"
            job.attempts += 1
            job.started_at = datetime.now(UTC)
            await event(
                s, run_id, "job_started", {"job_id": job_id, "kind": job.kind, "attempt": job.attempts}
            )
            return {**data(job), "recovered": job.id in self.recovered}

    async def execute(self, job):
        cfg = config(job["run_id"])
        run = await self.app.repository.get(Run, job["run_id"])
        if (
            run["status"] != "RUNNING"
            or run["model_mode"] != self.app.settings.model_mode
            or run["agent_version"] != self.app.runtime.versions["agent_version"]
        ):
            raise RecoveryRequired("Run state or model mode mismatch")
        snapshot = await self.app.graph.aget_state(cfg)
        checkpoint = await self.app.saver.aget_tuple(cfg)
        operation = classify(
            job,
            snapshot,
            self.app.knowledge.version,
            checkpoint.pending_writes if checkpoint else None,
            self.app.runtime.versions["agent_version"],
        )
        if operation == "start":
            initial = {
                "run_id": run["id"],
                "incident_id": run["incident_id"],
                "session_id": run["session_id"],
                "input_ref": run["initial_message_id"],
                "knowledge_version": run["knowledge_version"],
                "agent_version": run["agent_version"],
                "model_mode": run["model_mode"],
            }
            await self.app.graph.ainvoke(initial, cfg, durability="sync")
        elif operation == "resume":
            await self.app.graph.ainvoke(
                Command(resume={"request_id": job["request_id"], "message_id": job["input_message_id"]}),
                cfg,
                durability="sync",
            )
        elif operation == "continue":
            await self.app.graph.ainvoke(None, cfg, durability="sync")
        await self.publish(job)

    async def publish(self, job):
        snapshot = await self.app.graph.aget_state(config(job["run_id"]))
        request = pending(snapshot)
        outcome = snapshot.values.get("outcome")
        report = await self.app.repository.report(job["run_id"]) if outcome else None
        if not request and (
            snapshot.next or not outcome or not report or outcome["report_id"] != report["id"]
        ):
            raise RecoveryRequired("Graph returned without a valid persisted interrupt/report")
        async with self.app.sessions.begin() as s:
            run = await s.scalar(select(Run).where(Run.id == job["run_id"]).with_for_update())
            row = await s.scalar(select(Job).where(Job.id == job["id"]).with_for_update())
            if run.status != "RUNNING" or row.status != "RUNNING":
                raise RecoveryRequired("Run/job changed while publishing")
            if request:
                run.status = "WAITING_HUMAN"
                await add_message_once(
                    s,
                    session_id=run.session_id,
                    run_id=run.id,
                    role="assistant",
                    kind="observation_request",
                    content=request["instructions"],
                    request_id=request["request_id"],
                    dedup_key=f"{run.id}:{request['request_id']}:question",
                    details=request,
                )
                await event(s, run.id, "waiting_human", {"request_id": request["request_id"]})
            else:
                run.status = "SUCCEEDED"
                incident = await s.get(Incident, run.incident_id)
                incident.status = (
                    "AWAITING_REPAIR" if report["outcome"] in {"SUSPECTED", "CONFIRMED"} else "OPEN"
                )
                await add_message_once(
                    s,
                    session_id=run.session_id,
                    run_id=run.id,
                    role="assistant",
                    kind="report",
                    content=f"诊断报告 · {report['outcome']}\n{report['content']['summary']}\n尚未验证实际恢复。",
                    dedup_key=f"{run.id}:{report['id']}:report",
                    details={"report_id": report["id"]},
                )
                await event(
                    s, run.id, "report_ready", {"report_id": report["id"], "outcome": report["outcome"]}
                )
            row.status, row.finished_at = "DONE", datetime.now(UTC)

    async def fail(self, job, exc):
        log.error("Job %s needs reconciliation: %s", job["id"], type(exc).__name__)
        async with self.app.sessions.begin() as s:
            run = await s.scalar(select(Run).where(Run.id == job["run_id"]).with_for_update())
            row = await s.scalar(select(Job).where(Job.id == job["id"]).with_for_update())
            run.status, row.status = "RECOVERY_REQUIRED", "FAILED"
            # Exception class only; detailed untrusted responses/credentials are not logged.
            run.error_code = row.last_error = (
                f"RecoveryRequired: {exc}" if isinstance(exc, RecoveryRequired) else type(exc).__name__
            )
            await event(s, run.id, "recovery_required", {"error": type(exc).__name__})

    async def loop(self):
        await self.recover()
        while not self.stopping.is_set():
            job = await self.claim()
            if job:
                try:
                    await self.execute(job)
                except (RecoveryRequired, ValueError, KeyError) as exc:
                    await self.fail(job, exc)
            else:
                try:
                    await asyncio.wait_for(self.stopping.wait(), self.app.settings.worker_poll_seconds)
                except TimeoutError:
                    pass


async def guard_connection(dsn):
    connection = await psycopg.AsyncConnection.connect(
        dsn, autocommit=True, connect_timeout=5, application_name="netops-single-worker"
    )
    cursor = await connection.execute("SELECT pg_try_advisory_lock(%s)", (WORKER_LOCK,))
    if not (await cursor.fetchone())[0]:
        await connection.close()
        raise RuntimeError("Another NetOps worker is already running")
    return connection


async def watch_guard(connection):
    while True:
        await asyncio.sleep(1)
        async with asyncio.timeout(5):
            await connection.execute("SELECT 1")


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    async with application() as app:
        connection = await guard_connection(app.settings.dsn)
        worker = Worker(app)
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, worker.stopping.set)
        job_task = asyncio.create_task(worker.loop())
        guard_task = asyncio.create_task(watch_guard(connection))
        try:
            done, _ = await asyncio.wait({job_task, guard_task}, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in (job_task, guard_task):
                task.cancel()
            await asyncio.gather(job_task, guard_task, return_exceptions=True)
            await connection.close()


if __name__ == "__main__":
    asyncio.run(main())
