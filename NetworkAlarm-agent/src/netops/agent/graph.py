import json
import time
from copy import deepcopy

import httpx
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import ValidationError

from netops.agent.context import compose_context
from netops.agent.model import ModelOutputError, ModelUnavailable, TerminalRequestReserved, validation_hint
from netops.agent.planner import accept_decision, signature
from netops.agent.state import AgentState
from netops.agent.token_budget import ContextBudgetExceeded
from netops.domain.diagnosis import build_report
from netops.domain.observations import feedback_has_requested_observation
from netops.knowledge.service import KnowledgeRequest


def budget_termination(state, settings):
    budget = state["budget"]
    checks = [
        (budget["repeats"] >= 2, "NO_PROGRESS_LIMIT", "重复行动未取得新观测", state.get("decision_error")),
        (
            budget["invalid"] >= 2,
            "DECISION_VALIDATION_LIMIT",
            "连续两次模型决策未通过校验",
            state.get("decision_error"),
        ),
        (budget["decisions"] >= settings.max_decisions, "DECISION_BUDGET", "已达到决策次数上限", None),
        (budget["actions"] >= settings.max_actions, "ACTION_BUDGET", "已达到行动次数上限", None),
        (budget["active_seconds"] > 600, "ACTIVE_TIME_BUDGET", "已达到实际执行时间上限", None),
    ]
    for exceeded, code, detail, last_error in checks:
        if exceeded:
            return {
                "code": code,
                "detail": detail + (f"；最近错误：{last_error}" if last_error else ""),
                "last_error": last_error,
                "budget": deepcopy(budget),
            }
    return None


def observation_count(evidence):
    """New row IDs for the same cached reading do not constitute progress."""
    return len(
        {
            json.dumps(
                [e["entity_id"], e["observation_type"], str(e.get("observed_at")), e["value"]],
                sort_keys=True,
                default=str,
            )
            for e in evidence
        }
    )


def build_graph(model, knowledge, tools, repository, settings, checkpointer):
    async def initialize(state):
        message = await repository.input(state)
        target = message["details"]["target"]
        return {
            "target": target,
            "planner_strategy": settings.planner_strategy,
            "current_goal": "定位故障并收集必要证据",
            "plan": [],
            "plan_version": 0,
            "hypotheses": [],
            "evidence_ids": [],
            "knowledge_refs": [],
            "action": None,
            "result_ref": None,
            "pending_observation": None,
            "last_consumed_message_id": None,
            "decision_error": None,
            "rejected_decision": None,
            "action_history": [],
            "outcome": None,
            "termination": None,
            "budget": {"decisions": 0, "actions": 0, "invalid": 0, "repeats": 0, "active_seconds": 0.0},
        }

    async def decide(state):
        budget = deepcopy(state["budget"])
        termination = budget_termination(state, settings)
        if termination:
            return {
                "action": {
                    "kind": "ESCALATE",
                    "reason": termination["detail"],
                    "missing_observations": [],
                },
                "termination": termination,
            }
        started = time.monotonic()
        decision = None
        try:
            usage = await repository.model_usage(state["run_id"])
            context, evidence = await compose_context(
                {**state, "_model_calls": usage["calls"]}, repository, knowledge, settings
            )
            await repository.audit(state["run_id"], "context_composed", context["_context_diagnostics"])
            # Adapter owns bounded per-request timeout and transport retries.
            decision = await model.decide(context, run_id=state["run_id"])
            from netops.agent.references import resolve_decision

            decision = resolve_decision(decision, state["knowledge_refs"])
            from netops.agent.planner import validate_text_navigation
            from netops.agent.policy import validate_space

            validate_text_navigation(decision.action, context)
            selected_actions = (
                decision.action.calls if decision.action.kind == "BATCH_TOOLS" else [decision.action]
            )
            for selected_action in selected_actions:
                wrapped = selected_action.model_dump().get("sop_ref")
                if wrapped and wrapped.get("step_id") and selected_action.kind != "RETRIEVE":
                    view = next((s for s in context["sops"] if s["ref"] == wrapped["ref"]), None)
                    if not view or (
                        "expanded_steps" in view and wrapped["step_id"] not in view["expanded_steps"]
                    ):
                        raise ValueError(
                            "SOP step is not expanded in this context; RETRIEVE that step before using its operations"
                        )
            action, plan, hypotheses, pending = accept_decision(
                state,
                decision,
                knowledge,
                evidence,
                visible_evidence_ids={e["id"] for e in context["evidence"]},
            )
            validate_space(decision, context["legal_action_space"])
            progress_count = observation_count(evidence)
            signatures = (
                [signature(c) for c in action["calls"]]
                if action["kind"] == "BATCH_TOOLS"
                else [signature(action)]
            )
            repeat_count = max(
                sum(
                    h["signature"] == sig and h["evidence_count"] == progress_count
                    for h in state.get("action_history", [])
                )
                for sig in signatures
            )
            if repeat_count >= 2:
                budget["repeats"] += 1
                raise ValueError(
                    "Repeated action without new evidence; choose another observation or escalate"
                )
            budget["invalid"] = 0
            if action["kind"] in {"CALL_TOOL", "RETRIEVE", "ASK_HUMAN", "BATCH_TOOLS"}:
                budget["actions"] += len(action["calls"]) if action["kind"] == "BATCH_TOOLS" else 1
            version = state["plan_version"] + (plan != state["plan"])
            patch = {
                "action": action,
                "current_goal": next(
                    (p["objective"] for p in plan if p["status"] in {"RUNNING", "WAITING"}),
                    state.get("current_goal", "定位故障"),
                ),
                "plan": plan,
                "plan_version": version,
                "hypotheses": hypotheses,
                "pending_observation": pending,
                "decision_error": None,
                "rejected_decision": None,
                "termination": {"code": "MODEL_ESCALATION", "detail": action["reason"]}
                if action["kind"] == "ESCALATE"
                else None,
                "action_history": state.get("action_history", [])
                + [{"signature": sig, "evidence_count": progress_count} for sig in signatures],
            }
            await repository.audit(
                state["run_id"],
                "decision",
                {
                    "kind": action["kind"],
                    "action_id": action["action_id"],
                    "plan_version": version,
                    "model_mode": state["model_mode"],
                    "planner_strategy": state.get("planner_strategy", "current"),
                    "action": action,
                    "hypothesis_updates": decision.model_dump()["hypothesis_updates"],
                    "plan": plan,
                },
            )
        except ContextBudgetExceeded as exc:
            await repository.audit(state["run_id"], "context_composed", exc.diagnostics)
            patch = {
                "action": {"kind": "ESCALATE", "reason": str(exc), "missing_observations": []},
                "termination": {"code": "CONTEXT_BUDGET_EXCEEDED", "detail": str(exc)},
            }
        except TerminalRequestReserved as exc:
            # No extra request and no tool action: next decision sees only terminal choices.
            patch = {"action": None, "decision_error": str(exc), "rejected_decision": None}
        except ModelUnavailable as exc:
            patch = {
                "action": {"kind": "ESCALATE", "reason": str(exc), "missing_observations": []},
                "decision_error": str(exc),
                "termination": {"code": "MODEL_UNAVAILABLE", "detail": str(exc)},
            }
            await repository.audit(state["run_id"], "model_unavailable", {"reason": str(exc)})
        except (ValueError, ValidationError, TimeoutError, httpx.HTTPError) as exc:
            budget["invalid"] += 1
            # Avoid persisting HTTP request headers or model credentials in errors.
            hint = (
                validation_hint(exc)
                if isinstance(exc, ValidationError)
                else str(exc)[:800]
                if isinstance(exc, (ModelOutputError, ValueError))
                else "network/timeout failure"
            )
            patch = {
                "action": None,
                "decision_error": hint,
                "rejected_decision": decision.model_dump() if decision else None,
            }
            await repository.audit(
                state["run_id"],
                "decision_rejected",
                {
                    "type": type(exc).__name__,
                    "hint": hint,
                    "proposal": decision.model_dump() if decision else None,
                },
            )
        budget["decisions"] += 1
        budget["active_seconds"] += time.monotonic() - started
        return {**patch, "budget": budget}

    async def execute_tool(state):
        started = time.monotonic()
        result = await tools.execute(state)
        return {
            "result_ref": result,
            "budget": {
                **state["budget"],
                "active_seconds": state["budget"]["active_seconds"] + time.monotonic() - started,
            },
        }

    async def retrieve(state):
        started = time.monotonic()
        action = state["action"]
        wrapped = action.get("sop_ref")
        result = await knowledge.asearch(
            KnowledgeRequest(
                query=action["query"],
                knowledge_kind=action["knowledge_kind"],
                device_model=state["target"].get("model"),
                sop_ref=wrapped["ref"] if wrapped else None,
                reference=action.get("reference"),
                text_ref=action.get("text_ref"),
            )
        )
        refs = result.get("refs", []) if result.get("applicable", True) else []
        resolution = result.get("result")
        status = result.get("status") or (
            "OK" if refs or (resolution and resolution["kind"] == "control") else "NO_MATCH"
        )
        candidates = []
        if len(refs) > 3:
            candidates, refs, status = refs, [], "AMBIGUOUS"
        for ref in refs:
            knowledge.get_sop(ref)
        await repository.audit(
            state["run_id"],
            "knowledge_access",
            {
                "route": result["route"],
                "refs": refs,
                "status": status,
                "candidate_count": result.get("candidate_count", len(candidates)),
                "text_refs": result.get("text_refs", []),
                "latency_ms": result.get("latency_ms"),
                "parents": [
                    {"ref": p["ref"], "hits": p.get("hits", []), "score": p.get("score")}
                    for p in result.get("parents", [])
                ],
                "degradation": result.get("degradation", []),
                "gpu_metrics": result.get("gpu_metrics", []),
                "pipeline": result.get("pipeline", []),
            },
        )
        return {
            "result_ref": {
                "kind": "knowledge",
                "refs": refs,
                "route": result["route"],
                "resolution": resolution,
                "status": status,
                "candidates": candidates,
                "text_refs": result.get("text_refs", []),
                "section_refs": result.get("section_refs", []),
                "limitations": result.get("limitations"),
            },
            "budget": {
                **state["budget"],
                "active_seconds": state["budget"]["active_seconds"] + time.monotonic() - started,
            },
        }

    async def wait_human(state):
        # No side effects before interrupt; re-entry on resume is intentional.
        reply = interrupt(state["pending_observation"])
        msg = await repository.validate_reply(state, reply)
        return {
            "result_ref": {"kind": "human", "id": msg["id"]},
            "last_consumed_message_id": msg["id"],
            "pending_observation": None,
        }

    async def observe(state):
        new_evidence = await repository.observe(state)
        ids = list(dict.fromkeys(state["evidence_ids"] + [e["id"] for e in new_evidence]))
        refs = state["knowledge_refs"]
        if state["result_ref"]["kind"] == "knowledge":
            refs = list({(r["library"], r["sop_id"]): r for r in refs + state["result_ref"]["refs"]}.values())
        target = deepcopy(state["target"])
        for e in new_evidence:
            if e["observation_type"] == "query_device_status" and e["entity_id"] == target["device_id"]:
                target["model"] = e["value"].get("model")
        hypotheses = state["hypotheses"]
        if not hypotheses and state.get("planner_strategy", "current") != "react":
            ev = await repository.evidence(state["run_id"], ids)
            codes = [
                a
                for e in ev
                if e["observation_type"] == "query_alarms" and e["entity_id"] == target["device_id"]
                for a in e["value"].get("alarms", [])
            ]
            hypotheses = knowledge.initial_hypotheses(codes, target.get("model"), target["device_id"])
        plan = deepcopy(state["plan"])
        batch_steps = {c["step_id"]: c for c in state["result_ref"].get("results", [])}
        for step in plan:
            if step["id"] in batch_steps:
                child_evidence = [e for e in new_evidence if e["source_ref"] == batch_steps[step["id"]]["id"]]
                step["status"] = "DONE" if child_evidence else "BLOCKED"
                step["evidence_ids"] = [e["id"] for e in child_evidence]
            elif step["id"] == state["action"].get("step_id"):
                human_incomplete = state["result_ref"]["kind"] == "human" and not all(
                    feedback_has_requested_observation(e["value"], state["action"]["expected_fields"])
                    for e in new_evidence
                )
                step["status"] = (
                    "DONE"
                    if (new_evidence and not human_incomplete)
                    or (
                        state["result_ref"]["kind"] == "knowledge"
                        and state["result_ref"].get("status") == "OK"
                    )
                    else "BLOCKED"
                )
                step["evidence_ids"] = [e["id"] for e in new_evidence]
        text_refs_by_id = {}
        for ref in state["result_ref"].get("text_refs", []) + state.get("text_knowledge_refs", []):
            text_refs_by_id.setdefault((ref["index_version"], ref["parent_id"]), ref)
        section_refs_by_id = {}
        for ref in state.get("section_refs", []) + state["result_ref"].get("section_refs", []):
            key = (str(ref.get("ref") or ref.get("text_ref")), ref["section_id"])
            section_refs_by_id.pop(key, None)
            section_refs_by_id[key] = ref
        return {
            "target": target,
            "hypotheses": hypotheses,
            "plan": plan,
            "evidence_ids": ids,
            "knowledge_refs": refs,
            "text_knowledge_refs": list(text_refs_by_id.values()),
            "section_refs": list(section_refs_by_id.values()),
            "active_sop_ref": state["result_ref"]["refs"][0]
            if state["result_ref"]["kind"] == "knowledge" and state["result_ref"]["refs"]
            else state.get("active_sop_ref"),
        }

    async def finalize(state):
        report = await repository.report(state["run_id"])
        if report is None:
            evidence = await repository.evidence(state["run_id"], state["evidence_ids"])
            content = build_report(state, evidence, knowledge, (state.get("action") or {}).get("reason"))
            report = await repository.save_report(state["run_id"], content)
        return {"outcome": {"report_id": report["id"], "status": report["outcome"]}}

    graph = StateGraph(AgentState)
    for name, node in [
        ("initialize", initialize),
        ("decide", decide),
        ("execute_tool", execute_tool),
        ("retrieve", retrieve),
        ("wait_human", wait_human),
        ("observe", observe),
        ("finalize", finalize),
    ]:
        graph.add_node(name, node)
    graph.add_edge(START, "initialize")
    graph.add_edge("initialize", "decide")

    def route(state):
        action = state.get("action")
        if action is None:
            return "decide"
        return {
            "CALL_TOOL": "execute_tool",
            "BATCH_TOOLS": "execute_tool",
            "RETRIEVE": "retrieve",
            "ASK_HUMAN": "wait_human",
            "FINALIZE": "finalize",
            "ESCALATE": "finalize",
        }[action["kind"]]

    graph.add_conditional_edges("decide", route)
    for node in ["execute_tool", "retrieve", "wait_human"]:
        graph.add_edge(node, "observe")
    graph.add_edge("observe", "decide")
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)
