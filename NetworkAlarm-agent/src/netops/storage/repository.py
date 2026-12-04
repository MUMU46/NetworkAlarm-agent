from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from netops.domain.diagnosis import fresh, parse_field_feedback
from netops.domain.evidence import TOOL_TTLS
from netops.storage.models import (
    DiagnosisReport,
    Evidence,
    Incident,
    Message,
    Run,
    RunEvent,
    SimulatorInstance,
    ToolCall,
    uid,
)


def data(row):
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


async def event(session, run_id, kind, payload):
    # All callers acquire Run before Job; serializes seq allocation and commits.
    await session.execute(select(Run.id).where(Run.id == run_id).with_for_update())
    seq = (await session.scalar(select(func.max(RunEvent.seq)).where(RunEvent.run_id == run_id)) or 0) + 1
    session.add(RunEvent(run_id=run_id, seq=seq, kind=kind, payload=payload))


async def add_message_once(session, **values):
    await session.execute(
        insert(Message).values(id=uid(), **values).on_conflict_do_nothing(index_elements=[Message.dedup_key])
    )


class Repository:
    def __init__(self, sessions, ttl):
        self.sessions, self.ttl = sessions, ttl

    async def get(self, cls, row_id):
        async with self.sessions() as s:
            row = await s.get(cls, row_id)
            if row is None:
                raise ValueError(f"Missing {cls.__tablename__} row")
            return data(row)

    async def input(self, state):
        message = await self.get(Message, state["input_ref"])
        if message["run_id"] != state["run_id"]:
            raise ValueError("Input does not belong to run")
        return message

    async def evidence(self, run_id, ids=None):
        async with self.sessions() as s:
            query = select(Evidence).where(Evidence.run_id == run_id)
            if ids is not None:
                query = query.where(Evidence.id.in_(ids))
            return [
                data(e) for e in (await s.scalars(query.order_by(Evidence.created_at, Evidence.id))).all()
            ]

    async def recent_user_messages(self, run_id, limit=6):
        async with self.sessions() as s:
            rows = (
                await s.scalars(
                    select(Message)
                    .where(Message.run_id == run_id, Message.role == "user", Message.kind == "feedback")
                    .order_by(Message.created_at.desc(), Message.id.desc())
                    .limit(limit)
                )
            ).all()
            return [
                {"id": m.id, "content": m.content, "request_id": m.request_id, "created_at": m.created_at}
                for m in reversed(rows)
            ]

    async def context_messages(self, state, limit=6):
        """Only checkpoint-consumed feedback; never a queued future reply."""
        boundary = state.get("last_consumed_message_id")
        if not boundary:
            return []
        from sqlalchemy import and_, or_

        async with self.sessions() as s:
            accepted = await s.get(Message, boundary)
            if not accepted or accepted.run_id != state["run_id"] or accepted.kind != "feedback":
                raise ValueError("Consumed message boundary mismatch")
            rows = (
                await s.scalars(
                    select(Message)
                    .where(
                        Message.run_id == state["run_id"],
                        Message.role == "user",
                        Message.kind == "feedback",
                        or_(
                            Message.created_at < accepted.created_at,
                            and_(Message.created_at == accepted.created_at, Message.id <= accepted.id),
                        ),
                    )
                    .order_by(Message.created_at.desc(), Message.id.desc())
                    .limit(limit)
                )
            ).all()
            return [
                {
                    "id": m.id,
                    "content": m.content,
                    "request_id": m.request_id,
                    "created_at": m.created_at,
                    "question": m.details.get("pending_observation", {}).get("instructions"),
                }
                for m in reversed(rows)
            ]

    async def model_usage(self, run_id):
        async with self.sessions() as s:
            calls = list(
                (
                    await s.scalars(
                        select(RunEvent.payload).where(
                            RunEvent.run_id == run_id, RunEvent.kind == "model_call"
                        )
                    )
                ).all()
            )
        totals = {
            k: sum((c.get("usage") or {}).get(k, 0) for c in calls)
            for k in (
                "prompt_tokens",
                "completion_tokens",
                "total_tokens",
                "prompt_cache_hit_tokens",
                "prompt_cache_miss_tokens",
            )
        }
        return {
            "calls": len(calls),
            "successful_calls": sum(c["status"] == "OK" for c in calls),
            "usage_missing_calls": sum(
                not {"prompt_tokens", "completion_tokens", "total_tokens"} <= (c.get("usage") or {}).keys()
                for c in calls
            ),
            "latency_ms": round(sum(c.get("latency_ms", 0) for c in calls), 2),
            **totals,
            "cost": None,
            "cost_status": "NOT_PRICED",
        }

    async def tool_outcomes(self, run_id):
        # ToolCall is authoritative even when no measured Evidence was produced.
        async with self.sessions() as s:
            rows = (
                await s.scalars(
                    select(ToolCall)
                    .where(ToolCall.run_id == run_id)
                    .order_by(ToolCall.created_at, ToolCall.id)
                )
            ).all()
        return [
            {k: data(row)[k] for k in ("id", "tool_name", "arguments", "status", "error", "observed_at")}
            for row in rows
        ]

    async def last_result_summary(self, state):
        ref = state.get("result_ref")
        if ref and ref["kind"] == "batch":
            return {
                "kind": "batch",
                "results": [
                    await self.last_result_summary({**state, "result_ref": child}) for child in ref["results"]
                ],
            }
        if not ref or ref["kind"] != "tool":
            return ref
        call = await self.get(ToolCall, ref["id"])
        if call["run_id"] != state["run_id"]:
            raise ValueError("Tool result ownership mismatch")
        return {
            "kind": "tool",
            "id": call["id"],
            "tool_name": call["tool_name"],
            "arguments": call["arguments"],
            "status": call["status"],
            "error": call["error"],
        }

    async def execution_summary(self, run_id):
        async with self.sessions() as s:
            rows = (
                await s.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq))
            ).all()
        recent = []
        for row in rows:
            p = row.payload
            detail = None
            if row.kind == "model_call":
                detail = (
                    f"模型请求 · HTTP {p.get('http_status') or '未收到响应'} · {p.get('latency_ms', 0)} ms"
                )
            elif row.kind == "decision_rejected":
                detail = "决策未通过校验：" + p.get("hint", p.get("type", "未知原因"))
            elif row.kind == "decision":
                action = p.get("action", {})
                detail = "选择下一行动：" + action.get("tool_name", p.get("kind", "未知"))
            elif row.kind == "tool_completed":
                detail = f"工具执行：{p['tool_name']} · {p['status']}"
            elif row.kind == "knowledge_access":
                detail = f"知识访问：{p['route']} · {p.get('status', '已记录')} · {len(p['refs'])} 份 SOP / {len(p.get('text_refs', []))} 个父块 · {p.get('latency_ms') or 0} ms"
            elif row.kind == "context_composed":
                detail = f"上下文 {'→'.join(p['levels'])} · 估算 {p.get('before_tokens', 0)}→{p.get('after_tokens', 0)} Token / {p.get('input_limit', 0)} · 必要信息 {'完整' if p.get('mandatory_complete') else '需核对'}"
            elif row.kind == "tool_reused":
                detail = "复用有效观测：" + p["evidence_id"]
            elif row.kind == "model_unavailable":
                detail = "模型不可用：" + p["reason"]
            if detail:
                recent.append(
                    {"seq": row.seq, "kind": row.kind, "detail": detail, "created_at": row.created_at}
                )
        return {
            "accepted_decisions": sum(r.kind == "decision" for r in rows),
            "rejected_decisions": sum(r.kind == "decision_rejected" for r in rows),
            "tool_calls": sum(r.kind == "tool_completed" for r in rows),
            "logical_decisions": sum(
                r.kind in {"decision", "decision_rejected", "model_unavailable"} for r in rows
            ),
            "tool_latency_ms": round(
                sum(r.payload.get("latency_ms", 0) for r in rows if r.kind == "tool_timing"), 2
            ),
            "recent_events": recent[-20:],
        }

    async def simulator_state(self, run_id):
        async with self.sessions() as s:
            run = await s.get(Run, run_id)
            return (await s.get(SimulatorInstance, run.incident_id)).state

    async def tool_result(self, run_id, action_id):
        async with self.sessions() as s:
            row = await s.scalar(
                select(ToolCall).where(ToolCall.run_id == run_id, ToolCall.action_id == action_id)
            )
            return data(row) if row else None

    async def save_tool(self, state, result, observed_at):
        action = state["action"]
        async with self.sessions.begin() as s:
            row = ToolCall(
                run_id=state["run_id"],
                action_id=action["action_id"],
                tool_name=action["tool_name"],
                arguments=action["arguments"],
                status=result["status"],
                result=result,
                observed_at=observed_at,
                error=result.get("error"),
            )
            s.add(row)
            await s.flush()
            await event(
                s,
                state["run_id"],
                "tool_completed",
                {"action_id": action["action_id"], "tool_name": action["tool_name"], "status": row.status},
            )
            await add_message_once(
                s,
                session_id=state["session_id"],
                run_id=state["run_id"],
                role="tool",
                kind="tool_result",
                content=f"{action['tool_name']}({action['arguments']['device_id']}/{action['arguments']['port']}) · {row.status}",
                dedup_key=f"{state['run_id']}:{action['action_id']}:tool",
                details={"call_id": row.id, "result": result},
            )
            return data(row)

    async def validate_reply(self, state, reply):
        pending = state["pending_observation"]
        msg = await self.get(Message, reply["message_id"])
        if (
            reply["request_id"] != pending["request_id"]
            or msg["request_id"] != pending["request_id"]
            or msg["run_id"] != state["run_id"]
            or msg["session_id"] != state["session_id"]
            or msg["kind"] != "feedback"
        ):
            raise ValueError("Feedback ownership/request mismatch")
        return msg

    async def observe(self, state):
        ref = state["result_ref"]
        if ref["kind"] == "batch":
            observed = []
            for child in ref["results"]:
                observed.extend(await self.observe({**state, "result_ref": child}))
            return observed
        if ref["kind"] == "knowledge":
            return []
        if ref["kind"] == "tool":
            call = await self.get(ToolCall, ref["id"])
            if call["run_id"] != state["run_id"]:
                raise ValueError("Tool result ownership mismatch")
            if call["status"] != "OK":
                return []
            source_type, source_ref = "tool", call["id"]
            value, observed = {**call["result"]["data"], "_query": call["arguments"]}, call["observed_at"]
            # A stale sampled value is not refreshed merely by querying its cache.
            if value.get("measurement_time"):
                from netops.domain.evidence import utc

                measured = utc(value["measurement_time"])
                if measured is None:
                    raise ValueError("Invalid tool measurement timestamp")
                observed = measured
            entity, observation_type = call["arguments"]["device_id"], call["tool_name"]
        else:
            msg = await self.get(Message, ref["id"])
            if msg["run_id"] != state["run_id"]:
                raise ValueError("Human result ownership mismatch")
            source_type, source_ref = "human", msg["id"]
            prior = await self.evidence(state["run_id"], state["evidence_ids"])
            peer = None
            for e in prior:
                if e["observation_type"] == "query_topology" and fresh(e):
                    for link in e["value"].get("links", []):
                        target = state["target"]
                        if link["a"] == target["device_id"] and link["a_port"] == target["port"]:
                            peer = {"device_id": link["b"], "port": link["b_port"]}
                        elif link["b"] == target["device_id"] and link["b_port"] == target["port"]:
                            peer = {"device_id": link["a"], "port": link["a_port"]}
            value = parse_field_feedback(
                msg["content"],
                state["target"],
                peer=peer,
                pending=msg["details"].get("pending_observation"),
                observed_at=msg["details"]["observed_at"]
                if msg["details"].get("observed_at_source") == "user"
                else None,
            )
            value["source_message_id"] = msg["id"]
            observed = datetime.fromisoformat(msg["details"]["observed_at"])
            if value.get("observed_at"):
                observed = datetime.fromisoformat(value["observed_at"])
            entity, observation_type = state["target"]["device_id"], "field_observation"
        value["time_source"] = (
            "tool_snapshot"
            if source_type == "tool"
            else "user_measurement"
            if value.get("observed_at")
            else "UNKNOWN"
        )
        # Preserve the existing non-null legacy columns as collection envelope;
        # true measurement time is explicit in value and used by the shared policy.
        value["measurement_time"] = (
            observed.isoformat() if source_type == "tool" or value.get("time_status") != "UNKNOWN" else None
        )
        async with self.sessions.begin() as s:
            await s.execute(
                insert(Evidence)
                .values(
                    id=uid(),
                    run_id=state["run_id"],
                    source_type=source_type,
                    source_ref=source_ref,
                    source_item_key="0",
                    entity_id=entity,
                    observation_type=observation_type,
                    value=value,
                    observed_at=observed,
                    valid_until=observed + timedelta(seconds=TOOL_TTLS.get(observation_type, self.ttl)),
                    verification_status="OBSERVED",
                )
                .on_conflict_do_nothing(
                    index_elements=[
                        Evidence.run_id,
                        Evidence.source_type,
                        Evidence.source_ref,
                        Evidence.source_item_key,
                    ]
                )
            )
            evidence = await s.scalar(
                select(Evidence).where(
                    Evidence.run_id == state["run_id"],
                    Evidence.source_type == source_type,
                    Evidence.source_ref == source_ref,
                    Evidence.source_item_key == "0",
                )
            )
            return [data(evidence)]

    async def report(self, run_id):
        async with self.sessions() as s:
            row = await s.scalar(select(DiagnosisReport).where(DiagnosisReport.run_id == run_id))
            return data(row) if row else None

    async def save_report(self, run_id, report):
        # JSONB stores UTC ISO timestamps; never overwrite an already rendered report.
        import json

        content = json.loads(json.dumps(report, default=str, ensure_ascii=False))
        async with self.sessions.begin() as s:
            await s.execute(
                insert(DiagnosisReport)
                .values(id=uid(), run_id=run_id, outcome=report["outcome"], content=content)
                .on_conflict_do_nothing(index_elements=[DiagnosisReport.run_id])
            )
        return await self.report(run_id)

    async def audit(self, run_id, kind, payload):
        async with self.sessions.begin() as s:
            await event(s, run_id, kind, payload)

    async def incident(self, incident_id):
        return await self.get(Incident, incident_id)
