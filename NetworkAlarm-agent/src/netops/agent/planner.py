import json
import re
from copy import deepcopy

from netops.agent.actions import PendingObservation
from netops.domain.diagnosis import fresh
from netops.domain.evidence import allowed_targets
from netops.tools.gateway import validate_tool


def merge_plan(old, proposed, selected_step_id=None):
    if proposed is None:
        return deepcopy(old)
    if isinstance(proposed, dict):
        upsert = proposed["upsert"]
        if any(p["status"] != "PENDING" for p in upsert):
            raise ValueError("Plan delta status must be PENDING; execution status is program-owned")
        removed = set(proposed["supersede"])
        editable = {p["id"] for p in old if p["status"] not in {"DONE", "SUPERSEDED"}}
        done = {p["id"] for p in old if p["status"] == "DONE"}
        if removed - editable or {p["id"] for p in upsert} & done:
            raise ValueError("Plan delta can only update unfinished steps; DONE IDs are immutable")
        if selected_step_id in removed:
            raise ValueError("Cannot supersede the selected step")
        ids = {p["id"] for p in upsert}
        proposed = [deepcopy(p) for p in old if p["id"] in editable - removed - ids] + upsert
    candidate = {p["id"]: p for p in proposed}
    if len(candidate) != len(proposed):
        raise ValueError("Duplicate plan step IDs")
    # Selecting an existing executable step explicitly retains it. LLMs often
    # omit the currently selected step while updating the remaining plan.
    selected = next((p for p in old if p["id"] == selected_step_id), None)
    if (
        selected
        and selected["status"] in {"PENDING", "RUNNING", "WAITING", "BLOCKED"}
        and selected_step_id not in candidate
    ):
        candidate[selected_step_id] = deepcopy(selected)
    for step in old:
        if step["status"] == "DONE":
            if step["id"] in candidate and candidate[step["id"]] != step:
                raise ValueError(
                    f"Completed plan step {step['id']} is immutable and already DONE. Omit it from plan_update; declare a new unique PENDING id for a different action/section, and use that new id as action.step_id."
                )
            candidate[step["id"]] = deepcopy(step)
        elif step["id"] not in candidate:
            candidate[step["id"]] = {**step, "status": "SUPERSEDED"}
    visiting, visited = set(), set()

    def visit(key):
        if key not in candidate or key in visiting:
            raise ValueError("Missing or cyclic plan dependency")
        if key in visited:
            return
        visiting.add(key)
        for dep in candidate[key]["dependencies"]:
            visit(dep)
        visiting.remove(key)
        visited.add(key)

    for key in candidate:
        visit(key)
    return list(candidate.values())


def check_sop_ref(wrapped, knowledge, target):
    if not wrapped:
        return
    if not isinstance(wrapped, dict) or not {"ref", "step_id"} <= wrapped.keys():
        raise ValueError("SOP reference requires ref and step_id")
    ref = wrapped["ref"]
    if not isinstance(ref, dict) or not {"library", "sop_id", "content_hash"} <= ref.keys():
        raise ValueError("SOP reference requires full SOP identity")
    if knowledge.registry.resolve_lib(target.get("model")) != ref["library"]:
        raise ValueError("SOP is not applicable to the verified device model")
    knowledge.get_sop(ref)
    if wrapped["step_id"] is not None:
        knowledge.get_step(ref, wrapped["step_id"])


def accept_decision(state, decision, knowledge, evidence, visible_evidence_ids=None):
    from netops.agent.references import resolve_decision

    decision = resolve_decision(decision, state.get("knowledge_refs", []))
    proposal = decision.model_dump()
    if decision.action.kind == "BATCH_TOOLS":
        from netops.agent.actions import Decision

        calls = proposal["action"]["calls"]
        if len({c["step_id"] for c in calls}) != len(calls) or len({signature(c) for c in calls}) != len(
            calls
        ):
            raise ValueError("Batch calls need distinct steps and distinct independent queries")
        accepted = [
            accept_decision(
                state, Decision(**{**proposal, "action": c}), knowledge, evidence, visible_evidence_ids
            )
            for c in calls
        ]
        action_id = f"{state['run_id']}:{state['budget']['decisions'] + 1}"
        plan = accepted[0][1]
        for step in plan:
            if step["id"] in {c["step_id"] for c in calls}:
                step["status"] = "RUNNING"
        action = {
            "kind": "BATCH_TOOLS",
            "action_id": action_id,
            "calls": [
                {**result[0], "action_id": f"{action_id}:tool:{i + 1}"} for i, result in enumerate(accepted)
            ],
        }
        return action, plan, accepted[0][2], None
    action = proposal["action"]
    plan = merge_plan(state["plan"], proposal["plan_update"], action.get("step_id"))
    if action["kind"] == "RETRIEVE" and not action.get("step_id"):
        ready = [
            p
            for p in plan
            if p["action_type"] == "RETRIEVE"
            and p["status"] == "PENDING"
            and all(next(s for s in plan if s["id"] == d)["status"] == "DONE" for d in p["dependencies"])
        ]
        if len(ready) == 1:
            # The model already chose the retrieval. Bind its unique ready plan
            # entry for bookkeeping; never guess between multiple objectives.
            action["step_id"] = ready[0]["id"]
    allowed_evidence = {e["id"] for e in evidence}
    visible = allowed_evidence if visible_evidence_ids is None else visible_evidence_ids
    old = {p["id"]: p for p in state["plan"]}
    for step in plan:
        if step["id"] not in old and step["status"] != "PENDING":
            raise ValueError(
                f"plan_update[{step['id']}].status must be PENDING for a new step (received {step['status']}); the program sets execution status after accepting the action"
            )
        if step["id"] in old and old[step["id"]]["status"] != "DONE" and step["status"] == "DONE":
            raise ValueError("A model cannot mark an unobserved step complete")
        if not set(step["evidence_ids"]) <= allowed_evidence:
            raise ValueError("Plan references unknown evidence")
        if step != old.get(step["id"]) and not set(step["evidence_ids"]) <= visible:
            raise ValueError("Plan references omitted evidence; retrieve evidence before using it")
        check_sop_ref(step.get("sop_ref"), knowledge, state["target"])
    if action["kind"] == "CALL_TOOL":
        validate_tool(action["tool_name"], action["arguments"])
        if (action["arguments"]["device_id"], action["arguments"]["port"]) not in allowed_targets(
            state["target"], evidence
        ):
            raise ValueError(
                "Tool target is outside verified scope; refresh target topology before querying a peer"
            )
        same = [
            e
            for e in evidence
            if e["source_type"] == "tool"
            and e["observation_type"] == action["tool_name"]
            and e["entity_id"] == action["arguments"]["device_id"]
            and e["value"].get("_query", {}).get("port") == action["arguments"]["port"]
        ]
        if same and fresh(same[-1]):
            newest = same[-1]
            new_observation = any(
                e["created_at"] > newest["created_at"]
                and fresh(e)
                and e["entity_id"] in {action["arguments"]["device_id"], state["target"]["device_id"]}
                for e in evidence
                if e["id"] != newest["id"]
            )
            if not action.get("refresh_reason", "") or not new_observation:
                raise ValueError(
                    f"Reuse fresh evidence {newest['id']}; refresh requires reason and newer observations"
                )
    if action["kind"] == "RETRIEVE" and not state["target"].get("model"):
        raise ValueError(
            "SOP retrieval requires a verified device model: first CALL_TOOL query_device_status for the target device/port; rewording the retrieval query cannot establish applicability"
        )
    if action["kind"] == "RETRIEVE" and isinstance(action.get("text_ref"), str):
        known = next(
            (r for r in state.get("text_knowledge_refs", []) if r["parent_id"] == action["text_ref"]), None
        )
        if known is None:
            raise ValueError("Unknown parent_id; select a previously returned text_knowledge_refs.parent_id")
        action["text_ref"] = deepcopy(known)
    if action["kind"] == "RETRIEVE" and action.get("text_ref"):
        if action["text_ref"] not in state.get("text_knowledge_refs", []):
            raise ValueError("Unknown text reference; use a previously returned versioned TextRef")
    if action.get("step_id"):
        step = next((p for p in plan if p["id"] == action["step_id"]), None)
        if (
            not step
            or step["status"]
            not in (
                {"PENDING", "RUNNING", "WAITING", "BLOCKED"}
                if action["kind"] == "ASK_HUMAN"
                else {"PENDING", "RUNNING", "WAITING"}
            )
            or step["action_type"] != action["kind"]
        ):
            raise ValueError(
                f"action.step_id={action['step_id']} must select a PENDING step with action_type={action['kind']}; declare a missing new step in plan_update, keep DONE steps immutable (current selection status: {step['status'] if step else 'MISSING'}, action_type: {step['action_type'] if step else 'MISSING'})"
            )
        missing = {
            d: next(p for p in plan if p["id"] == d)["status"]
            for d in step["dependencies"]
            if next(p for p in plan if p["id"] == d)["status"] != "DONE"
        }
        if missing:
            raise ValueError(
                f"Plan dependencies are not complete for {step['id']}: {missing}; execute these prerequisites first or explicitly replan dependencies using already acquired evidence/knowledge; do not mark unexecuted steps DONE"
            )
    check_sop_ref(action.get("sop_ref"), knowledge, state["target"])
    if action["kind"] == "FINALIZE":
        if not set(action["evidence_ids"]) <= visible or not action["evidence_ids"]:
            raise ValueError("Finalization requires existing evidence references")
        if not action["repair_plan"]:
            raise ValueError("Finalization requires repair/verification suggestions")
        if not state["knowledge_refs"]:
            raise ValueError(
                "Before FINALIZE, RETRIEVE an applicable SOP using an observed alarm code; unavailable knowledge requires ESCALATE"
            )
    hypotheses = {h["id"]: deepcopy(h) for h in state["hypotheses"]}
    for update in proposal["hypothesis_updates"]:
        if update["target_entity"] != state["target"]["device_id"]:
            raise ValueError(
                f"hypothesis_updates[{update['id']}].target_entity must equal target.device_id={state['target']['device_id']}; do not append /{state['target']['port']} or use a peer/link as target_entity"
            )
        if not set(update["supporting_evidence"] + update["contradicting_evidence"]) <= visible:
            raise ValueError(
                f"Hypothesis references unknown evidence: supporting_evidence/contradicting_evidence must contain only evidence[].id from {sorted(allowed_evidence)}; use [] when no evidence has been acquired, never report text"
            )
        for ref in update["sop_refs"]:
            check_sop_ref(ref, knowledge, state["target"])
        hypotheses[update["id"]] = {
            **update,
            "sop_refs": [ref["ref"] for ref in update["sop_refs"]],
            "status": "CONFLICTED"
            if update["supporting_evidence"] and update["contradicting_evidence"]
            else "CONTRADICTED"
            if update["contradicting_evidence"]
            else "SUPPORTED"
            if update["supporting_evidence"]
            else "CANDIDATE",
        }
    # IDs are allocated by the program before a sync checkpoint, never by the model.
    action["action_id"] = f"{state['run_id']}:{state['budget']['decisions'] + 1}"
    pending = None
    if action["kind"] == "ASK_HUMAN":
        if state.get("pending_observation"):
            raise ValueError("Only one observation request may be active")
        if action["target_ref"] != state["target"]["device_id"]:
            raise ValueError(
                f"ASK_HUMAN.target_ref must equal target.device_id={state['target']['device_id']}; do not append a port"
            )
        pending = PendingObservation(
            request_id=action["action_id"] + ":observation",
            step_id=action["step_id"],
            target_ref=action["target_ref"],
            instructions=action["instructions"],
            expected_fields=action["expected_fields"],
            sop_ref=action.get("sop_ref"),
        ).model_dump()
    for step in plan:
        if step["id"] == action.get("step_id"):
            step["status"] = "WAITING" if action["kind"] == "ASK_HUMAN" else "RUNNING"
    return action, plan, list(hypotheses.values()), pending


def signature(action):
    if action["kind"] == "BATCH_TOOLS":
        return json.dumps({"kind": "BATCH_TOOLS", "queries": sorted(signature(c) for c in action["calls"])}, sort_keys=True)
    if action["kind"] == "CALL_TOOL":
        return json.dumps({k: action[k] for k in ("kind", "tool_name", "arguments")}, sort_keys=True)
    if action["kind"] == "RETRIEVE":
        codes = sorted(
            set(re.findall(r"(?<![A-Z0-9_])[A-Z][A-Z0-9_]+(?![A-Z0-9_])", action["query"].upper()))
            - {"SOP", "JSON", "OTN"}
        )
        return json.dumps(
            {
                "kind": "RETRIEVE",
                "codes_or_query": codes or action["query"].strip().lower(),
                "knowledge_kind": action["knowledge_kind"],
                "sop_ref": action.get("sop_ref"),
                "reference": action.get("reference"),
                "text_ref": action.get("text_ref"),
            },
            sort_keys=True,
            ensure_ascii=False,
        )
    return json.dumps(
        {k: v for k, v in action.items() if k not in {"action_id", "step_id"}},
        sort_keys=True,
        ensure_ascii=False,
    )


def validate_text_navigation(action, context):
    if action.kind != "RETRIEVE" or not action.text_ref:
        return
    parent_id = action.text_ref if isinstance(action.text_ref, str) else action.text_ref.parent_id
    available = context.get("knowledge_section_catalog", {}).get(parent_id)
    reference = action.reference
    addresses = ["section:" + s for s in available] if available else []
    if reference and (
        not available or not reference.startswith("section:") or reference[8:] not in available
    ):
        raise ValueError(
            f"Unknown Parent section. Child IDs are ranking views, not section IDs. Available for {parent_id}: {addresses or 'activate Parent by text_ref first'}"
        )
    if not reference and available:
        raise ValueError(
            f"Parent already loaded or navigation-only. Create a new PENDING step and RETRIEVE reference=section:<id>; action.reference values: {addresses}"
        )
