from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from netops.config import version_manifest
from netops.domain.evidence import freshness
from netops.runtime.recovery import config, pending
from netops.storage.models import Incident, Job, Message, Run, RunEvent, Session, SimulatorInstance, uid
from netops.storage.repository import add_message_once, data, event
from simulator.environment import seed


class Conflict(ValueError):
    pass


class NotFound(ValueError):
    pass


class RuntimeService:
    def __init__(self, repository, graph, knowledge, settings):
        self.repository, self.sessions = repository, repository.sessions
        self.graph, self.knowledge, self.settings = graph, knowledge, settings
        self.versions = version_manifest(settings, knowledge.version)

    async def create(self, request):
        try:
            async with self.sessions.begin() as s:
                existing = await s.scalar(
                    select(Incident).where(Incident.client_request_id == request.client_request_id)
                )
                if existing:
                    return await self.existing_creation(s, existing, request)
                incident_id, session_id, run_id, message_id = [uid() for _ in range(4)]
                incident = Incident(
                    id=incident_id,
                    title=request.content[:70],
                    report_text=request.content,
                    target_hint={"device_id": request.device_id, "port": request.port},
                    client_request_id=request.client_request_id,
                )
                s.add(incident)
                await s.flush()
                s.add(Session(id=session_id, incident_id=incident_id))
                await s.flush()
                s.add(
                    Run(
                        id=run_id,
                        incident_id=incident_id,
                        session_id=session_id,
                        initial_message_id=message_id,
                        agent_version=self.versions["agent_version"],
                        knowledge_version=self.knowledge.version,
                        model_mode=self.settings.model_mode,
                    )
                )
                await s.flush()
                s.add(
                    Message(
                        id=message_id,
                        session_id=session_id,
                        run_id=run_id,
                        role="user",
                        kind="report",
                        content=request.content,
                        client_message_id=request.client_request_id,
                        details={
                            "target": incident.target_hint,
                            "scenario": request.scenario,
                            "versions": self.versions,
                        },
                    )
                )
                s.add(SimulatorInstance(incident_id=incident_id, state=seed(request.scenario)))
                await s.flush()
                s.add(Job(run_id=run_id, kind="START", input_message_id=message_id))
                await event(s, run_id, "queued", {"kind": "START"})
                return {"incident_id": incident_id, "session_id": session_id, "run_id": run_id}
        except IntegrityError:
            async with self.sessions() as s:
                existing = await s.scalar(
                    select(Incident).where(Incident.client_request_id == request.client_request_id)
                )
                if not existing:
                    raise
                return await self.existing_creation(s, existing, request)

    async def existing_creation(self, session, incident, request):
        run = await session.scalar(select(Run).where(Run.incident_id == incident.id).order_by(Run.created_at))
        msg = await session.get(Message, run.initial_message_id)
        if (
            incident.report_text != request.content
            or incident.target_hint != {"device_id": request.device_id, "port": request.port}
            or msg.details["scenario"] != request.scenario
        ):
            raise Conflict("同一请求标识对应的内容不同")
        return {"incident_id": incident.id, "session_id": run.session_id, "run_id": run.id}

    async def list_sessions(self):
        async with self.sessions() as s:
            rows = (
                await s.execute(
                    select(Session, Incident, Run)
                    .join(Incident, Session.incident_id == Incident.id)
                    .join(Run, Run.session_id == Session.id)
                    .order_by(Session.updated_at.desc())
                    .limit(100)
                )
            ).all()
            return [
                {
                    "id": x.id,
                    "incident_id": i.id,
                    "title": i.title,
                    "run_id": r.id,
                    "status": r.status,
                    "model_mode": r.model_mode,
                    "created_at": x.created_at,
                }
                for x, i, r in rows
            ]

    async def messages(self, session_id, after=None):
        async with self.sessions() as s:
            if not await s.get(Session, session_id):
                raise NotFound("会话不存在")
            query = select(Message).where(Message.session_id == session_id)
            if after:
                anchor = await s.get(Message, after)
                if not anchor or anchor.session_id != session_id:
                    raise NotFound("消息游标不存在")
                query = query.where(
                    (Message.created_at > anchor.created_at)
                    | ((Message.created_at == anchor.created_at) & (Message.id > anchor.id))
                )
            return [
                data(m)
                for m in (await s.scalars(query.order_by(Message.created_at, Message.id).limit(200))).all()
            ]

    async def run_view(self, run_id):
        async with self.sessions() as s:
            run = await s.get(Run, run_id)
            if not run:
                raise NotFound("Run 不存在")
            snapshot = await self.graph.aget_state(config(run_id))
            state = snapshot.values
            request = pending(snapshot) if run.status == "WAITING_HUMAN" else None
            if request:
                published = await s.scalar(
                    select(Message).where(Message.dedup_key == f"{run_id}:{request['request_id']}:question")
                )
                if not published:
                    request = None
            incident = await s.get(Incident, run.incident_id)
            input_message = await s.get(Message, run.initial_message_id)
            return {
                **data(run),
                "model_name": input_message.details.get("versions", {}).get(
                    "model_name", "OpenAI compatible" if run.model_mode == "openai" else "scripted-v1"
                ),
                "incident_status": incident.status,
                "target": state.get("target", incident.target_hint),
                "planner_strategy": state.get("planner_strategy", "current"),
                "plan": state.get("plan", []),
                "plan_version": state.get("plan_version", 0),
                "hypotheses": state.get("hypotheses", []),
                "pending_observation": request,
                "budget": state.get("budget", {}),
                "evidence": [
                    {
                        **e,
                        "freshness": freshness(e),
                        "measurement_time": e["value"].get("measurement_time", e["observed_at"])
                        if e["value"].get("time_status") != "UNKNOWN"
                        else None,
                    }
                    for e in await self.repository.evidence(run_id)
                ],
                "knowledge_refs": state.get("knowledge_refs", []),
                "text_knowledge_refs": state.get("text_knowledge_refs", []),
                "report": await self.repository.report(run_id),
                "model_usage": await self.repository.model_usage(run_id),
                "execution": {
                    **await self.repository.execution_summary(run_id),
                    "logical_decisions": state.get("budget", {}).get("decisions", 0),
                    "active_seconds": state.get("budget", {}).get("active_seconds", 0.0),
                },
            }

    async def submit(self, session_id, request):
        async with self.sessions.begin() as s:
            run = await s.scalar(
                select(Run)
                .where(Run.session_id == session_id)
                .order_by(Run.created_at.desc())
                .limit(1)
                .with_for_update()
            )
            if not run:
                raise NotFound("会话不存在")
            existing = await s.scalar(
                select(Message).where(
                    Message.session_id == session_id, Message.client_message_id == request.client_message_id
                )
            )
            if existing:
                if (
                    existing.content != request.content
                    or existing.request_id != request.request_id
                    or existing.kind != request.intent
                ):
                    raise Conflict("同一消息标识对应的内容或请求不同")
                return {"message_id": existing.id, "run_id": run.id, "duplicate": True}
            if request.intent == "progress":
                msg = Message(
                    session_id=session_id,
                    run_id=run.id,
                    role="user",
                    kind="progress",
                    content=request.content,
                    client_message_id=request.client_message_id,
                )
                s.add(msg)
                await s.flush()
                await add_message_once(
                    s,
                    session_id=session_id,
                    run_id=run.id,
                    role="assistant",
                    kind="progress",
                    content=f"当前诊断状态：{run.status}",
                    dedup_key=f"{msg.id}:progress",
                )
                return {"message_id": msg.id, "run_id": run.id}
            if run.status != "WAITING_HUMAN":
                raise Conflict("当前不在等待现场反馈状态")
            snapshot = await self.graph.aget_state(config(run.id))
            p = pending(snapshot)
            if not p or request.request_id != p["request_id"]:
                raise Conflict("请求已过期或与当前观测请求不匹配")
            published = await s.scalar(
                select(Message).where(Message.dedup_key == f"{run.id}:{p['request_id']}:question")
            )
            if not published:
                raise Conflict("等待请求尚未发布")
            # Explicit progress intent is read-only; common progress questions do not consume observations either.
            if request.content.strip().rstrip("？?") in {"进度", "当前进度", "什么进度", "现在什么情况"}:
                raise Conflict("请使用“查询进度”，该消息不作为现场检测结果")
            now = datetime.now(UTC)
            observed = request.observed_at or now
            if observed > now.replace(microsecond=0) + timedelta(seconds=60):
                raise Conflict("实际观测时间不能位于未来")
            msg = Message(
                session_id=session_id,
                run_id=run.id,
                role="user",
                kind="feedback",
                content=request.content,
                request_id=p["request_id"],
                client_message_id=request.client_message_id,
                details={
                    "observed_at": observed.isoformat(),
                    "observed_at_source": "user" if request.observed_at else "submission_time",
                    "pending_observation": p,
                    "submitted_by": "local-engineer",
                    "target": p["target_ref"],
                },
            )
            s.add(msg)
            await s.flush()
            s.add(Job(run_id=run.id, kind="RESUME", input_message_id=msg.id, request_id=p["request_id"]))
            run.status = "QUEUED"
            await event(s, run.id, "feedback_queued", {"message_id": msg.id, "request_id": p["request_id"]})
            return {"message_id": msg.id, "run_id": run.id}

    async def cancel(self, run_id):
        async with self.sessions.begin() as s:
            run = await s.scalar(select(Run).where(Run.id == run_id).with_for_update())
            if not run:
                raise NotFound("Run 不存在")
            if run.status not in {"QUEUED", "WAITING_HUMAN", "RECOVERY_REQUIRED"}:
                raise Conflict("当前执行片段结束后才能取消")
            jobs = (
                await s.scalars(
                    select(Job)
                    .where(Job.run_id == run_id, Job.status.in_(["READY", "RUNNING"]))
                    .with_for_update()
                )
            ).all()
            if any(j.status == "RUNNING" for j in jobs):
                raise Conflict("Worker 正在执行")
            run.status = "CANCELLED"
            for job in jobs:
                job.status = "CANCELLED"
            await event(s, run_id, "cancelled", {})
        return {"status": "CANCELLED"}

    async def events(self, run_id, after=0):
        async with self.sessions() as s:
            return [
                data(e)
                for e in (
                    await s.scalars(
                        select(RunEvent)
                        .where(RunEvent.run_id == run_id, RunEvent.seq > after)
                        .order_by(RunEvent.seq)
                        .limit(200)
                    )
                ).all()
            ]
