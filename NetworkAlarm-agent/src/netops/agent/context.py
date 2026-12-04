"""Deterministic, read-only context views over existing authoritative stores."""

import json
import re
import time
from copy import deepcopy
from datetime import UTC, datetime

from netops.agent.token_budget import POLICY, ContextBudgetExceeded, estimate, input_limit, messages
from netops.domain.diagnosis import numeric_comparisons
from netops.domain.evidence import allowed_targets, conflicts, freshness, utc
from netops.tools.gateway import tool_schemas


def compact_sop(graph, expanded=None):
    result = deepcopy(graph)
    result.pop("stats", None)
    if expanded is None:
        return result

    def project(node):
        if not isinstance(node, dict):
            return node
        if node.get("id") in expanded:
            return node
        # Full branch predicates, edges, risk, position and provenance survive.
        kept = {
            k: v
            for k, v in node.items()
            if k not in {"actions", "operations", "description", "content"}
            or re.search(
                r"\d|若|如果|当|则|不|无|未|否|禁止|风险|警告|注意|小于|大于|高于|低于|[<>≤≥]",
                json.dumps(v, ensure_ascii=False),
            )
        }
        omitted = sorted(set(node) - set(kept))
        if omitted:
            kept["unexpanded_fields"] = omitted
            kept["requires_retrieve"] = True
        return kept

    result["steps"] = [project(n) for n in graph.get("steps", [])]
    result["subflows"] = {k: project(v) for k, v in graph.get("subflows", {}).items()}
    result["context_view"] = "control_flow_skeleton; unexpanded operations require RETRIEVE"
    return result


def visible_payload(context):
    return {k: v for k, v in context.items() if not k.startswith("_")}


def cost(context):
    # Shared wire serialization: system, output protocol, tools and all data.
    from netops.agent.model import decision_json_schema
    from netops.agent.policy import system_prompt

    payload = visible_payload(context)
    return estimate(
        messages(
            system_prompt(payload.get("planner_strategy", "current")), decision_json_schema(payload), payload
        )
    )


async def compose_context(state, repository, knowledge, settings=None, now=None):
    from netops.config import Settings

    cfg = settings or Settings(_env_file=None)
    now = now or datetime.now(UTC)
    started = time.monotonic()
    evidence = await repository.evidence(state["run_id"], state["evidence_ids"])
    relevant = {pair[0] for pair in allowed_targets(state["target"], evidence, now)}
    for e in evidence:
        if (
            e["observation_type"] == "query_topology"
            and e["entity_id"] in relevant
            and freshness(e, now) == "FRESH"
        ):
            for link in e["value"].get("links", []):
                if (link["a"], link["a_port"]) == (state["target"]["device_id"], state["target"]["port"]) or (
                    link["b"],
                    link["b_port"],
                ) == (state["target"]["device_id"], state["target"]["port"]):
                    relevant.update((link["a"], link["b"]))
    target_pairs = allowed_targets(state["target"], evidence, now)
    related = [
        e
        for e in evidence
        if e["entity_id"] in relevant
        and (
            not e["value"].get("_query", {}).get("port")
            or (e["entity_id"], e["value"]["_query"]["port"]) in target_pairs
        )
    ]
    conflict_list = conflicts(related)
    mandatory = {i for c in conflict_list for i in c["evidence_ids"]}
    for h in state["hypotheses"]:
        if h.get("status") not in {"CONTRADICTED", "REJECTED"}:
            mandatory.update(h.get("supporting_evidence", []) + h.get("contradicting_evidence", []))
    for p in state["plan"]:
        if p["status"] in {"RUNNING", "WAITING", "BLOCKED"}:
            mandatory.update(p.get("evidence_ids", []))
    latest = {}
    for e in related:
        q = e["value"].get("_query", {})
        latest[(e["entity_id"], e["observation_type"], q.get("port"))] = e["id"]
    mandatory.update(e["id"] for e in related if e["id"] in latest.values() and freshness(e, now) == "FRESH")
    if related:
        mandatory.add(related[-1]["id"])
    selected = [
        e
        for e in related
        if e["id"] in mandatory or e["id"] in latest.values() or e["source_type"] == "human"
    ]
    ids = {e["id"] for e in selected}
    history = [
        {
            k: e.get(k)
            for k in ("id", "entity_id", "observation_type", "observed_at", "valid_until", "source_ref")
        }
        for e in evidence
        if e["id"] not in ids
    ]
    # Compatibility with small test repositories; production fixes the accepted boundary in SQL.
    if hasattr(repository, "context_messages"):
        recent = await repository.context_messages(state)
    else:
        recent = await repository.recent_user_messages(state["run_id"])
    active = (state.get("action") or {}).get("sop_ref")
    chosen = (
        active["ref"]
        if active
        else state.get("active_sop_ref") or (state["knowledge_refs"][0] if state["knowledge_refs"] else None)
    )
    context = {
        "report": (await repository.input(state))["content"],
        "goal": "定位当前故障的候选根因、收集可追溯证据并给出修复和验证建议",
        "target": state["target"],
        "plan": deepcopy(state["plan"]),
        "plan_version": state["plan_version"],
        "hypotheses": deepcopy(state["hypotheses"]),
        "executable_steps": [
            {"id": p["id"], "objective": p["objective"], "action_type": p["action_type"]}
            for p in state["plan"]
            if (
                p["status"] in {"PENDING", "RUNNING", "WAITING"}
                or (p["status"] == "BLOCKED" and p["action_type"] == "ASK_HUMAN")
            )
            and all(
                any(q["id"] == d and q["status"] == "DONE" for q in state["plan"]) for d in p["dependencies"]
            )
        ],
        "evidence": deepcopy(selected),
        "evidence_conflicts": conflict_list,
        "historical_evidence_refs": history,
        "tools": tool_schemas(),
        "sops": [{"ref": chosen, "graph": knowledge.get_sop(chosen)}] if chosen else [],
        "knowledge_refs": state["knowledge_refs"],
        "budget": state["budget"],
        "last_error": state.get("decision_error"),
        "pending_observation": state.get("pending_observation"),
        "recent_user_messages": recent,
        "last_result": await repository.last_result_summary(state) if state.get("result_ref") else None,
    }
    # Existing references only: no hidden search, model invocation or GPU work.
    text_refs = state.get("text_knowledge_refs", [])
    context["text_knowledge_refs"] = text_refs
    # The most recent result is rank ordered. An explicitly requested Parent
    # takes precedence over old references; preserving dict insertion order alone
    # would leave a reread outside the selected window indefinitely.
    requested = (state.get("action") or {}).get("text_ref")
    priority = (
        ([requested] if requested else []) + (state.get("result_ref") or {}).get("text_refs", []) + text_refs
    )
    selected_text = []
    seen_text = set()
    for ref in priority:
        key = (ref["index_version"], ref["parent_id"])
        if key not in seen_text:
            selected_text.append(ref)
            seen_text.add(key)
        if len(selected_text) == 3:
            break
    context["text_knowledge"] = [await knowledge.get_parent(r) for r in selected_text]
    from netops.knowledge.ingestion import sections

    context["knowledge_section_catalog"] = {
        item["ref"]["parent_id"]: [a for a, _ in sections(item["text"])] for item in context["text_knowledge"]
    }
    context["knowledge_sections"] = []
    for r in state.get("section_refs", [])[-3:]:
        if r.get("kind") == "text_section":
            parent = await knowledge.get_parent(r["text_ref"])
            from netops.knowledge.ingestion import sections

            parts = dict(sections(parent["text"]))
            if r["section_id"] not in parts:
                raise ValueError("Referenced parent section missing")
            context["knowledge_sections"].append({**r, "text": parts[r["section_id"]]})
        else:
            part = knowledge.get_sop_section(r["ref"], r["section_id"])
            if part["content_hash"] != r["content_hash"]:
                raise ValueError("Direct section source changed")
            context["knowledge_sections"].append(part)
    from netops.agent.policy import action_space

    strategy = state.get("planner_strategy", cfg.planner_strategy)
    context["planner_strategy"] = strategy
    outcomes = await repository.tool_outcomes(state["run_id"]) if hasattr(repository, "tool_outcomes") else []
    outcomes = [o for o in outcomes if (o["arguments"]["device_id"], o["arguments"]["port"]) in target_pairs]
    latest_outcomes = {
        (o["tool_name"], o["arguments"]["device_id"], o["arguments"]["port"]): o for o in outcomes
    }
    context["unavailable_tool_results"] = [o for o in latest_outcomes.values() if o["status"] != "OK"]
    context["legal_action_space"] = action_space(
        state, evidence, cfg, state.get("_model_calls", 0), now, outcomes
    )
    context["current_goal"] = state.get("current_goal", context["goal"])
    context["_program_plan"] = deepcopy(state["plan"])
    if strategy != "current":
        context.pop("plan")
        context.pop("plan_version")
        context.pop("executable_steps")
        if strategy == "lightweight":
            for hypothesis in context["hypotheses"]:
                hypothesis.pop("status", None)
        if strategy == "react":
            context.pop("hypotheses")
            context.pop("current_goal")
    # A rejected proposal is not factual memory. Preserve the precise error, not a repeated full plan.
    before = cost(context)
    levels = ["L0", "L1"]
    for e in context["evidence"]:
        e["value"].pop("raw_text", None)
        if (
            e["source_type"] == "tool"
            and utc(e["value"].get("measurement_time")) is not None
            and utc(e["value"]["measurement_time"]) == utc(e.get("observed_at"))
        ):
            # One measurement timestamp, retained in the outer evidence envelope.
            e["value"].pop("measurement_time")
        # No generic JSON slicing: unknown fields (including negative findings) survive.
        for key in ("run_id", "created_at", "collected_at", "source_item_key"):
            e.pop(key, None)
        e["freshness"] = freshness(e, now)
        e["fresh"] = e["freshness"] == "FRESH"
        if e["source_type"] == "human" and e["value"].get("time_status") == "UNKNOWN":
            e["observed_at"] = None
        e["use"] = (
            "current_observation" if e["fresh"] else "historical_or_time_unknown; verify before current use"
        )
    context["numeric_comparisons"] = numeric_comparisons(selected)
    for p in context.get("plan", []):
        if p["status"] in {"DONE", "SUPERSEDED"}:
            for key in ("target_hypothesis_ids", "sop_ref", "objective", "dependencies"):
                p.pop(key, None)
    # Model-facing Parent selectors carry semantic provenance; all integrity
    # hashes and Child hits remain authoritative in State/Store and audit.
    context["knowledge_snapshot"] = {
        "knowledge_version": state.get("knowledge_version"),
        "index_version": cfg.rag_index_version or None,
    }
    context["text_knowledge_refs"] = [
        {k: r[k] for k in ("parent_id", "library", "source_path", "section") if k in r} for r in text_refs
    ]
    for item in context["text_knowledge"]:
        item["ref"] = item["ref"]["parent_id"]
    for item in context["knowledge_sections"]:
        if item.get("kind") == "text_section":
            item["text_ref"] = item["text_ref"]["parent_id"]
    last_result = context.get("last_result")
    if last_result and last_result.get("kind") == "knowledge":
        # Full identities/bodies already live in the corresponding context stores.
        # Preserve status, unresolved candidates and limitations; avoid repeating
        # every hash and hit list in the most recent result envelope.
        last_result = deepcopy(last_result)
        if "refs" in last_result:
            last_result["sop_ids"] = [
                {"library": r["library"], "sop_id": r["sop_id"]} for r in last_result.pop("refs")
            ]
        if "text_refs" in last_result:
            last_result["parent_ids"] = [r["parent_id"] for r in last_result.pop("text_refs")]
        if "section_refs" in last_result:
            last_result["section_ids"] = [r["section_id"] for r in last_result.pop("section_refs")]
        resolution = last_result.get("resolution")
        if resolution and resolution.get("kind") == "step":
            last_result["resolution"] = {
                "kind": "step",
                "step_id": resolution["step"]["id"],
                "sop_id": resolution["ref"]["sop_id"],
                "library": resolution["ref"]["library"],
            }
        context["last_result"] = last_result
    for h in context.get("hypotheses", []):
        h.pop("prior", None)
        if h.get("sop_refs"):
            h["sop_refs"] = [{"sop_id": r["sop_id"], "library": r["library"]} for r in h["sop_refs"]]
    for item in context["sops"]:
        item["graph"] = compact_sop(item["graph"])
    # The current read-only tools share exactly one parameter contract. Keep it once
    # with explicit JSON pointers; every allowed tool remains discoverable.
    shared_arguments = context["tools"][0]["arguments"]
    if all(t["arguments"] == shared_arguments for t in context["tools"]):
        context["tool_argument_schemas"] = {"QueryArguments": shared_arguments}
        for tool in context["tools"]:
            tool["arguments"] = {"$ref": "#/tool_argument_schemas/QueryArguments"}
    if context["legal_action_space"]["final_only"]:
        context["tools"] = []
        context.pop("tool_argument_schemas", None)
        context["executable_steps"] = []
    for key in (
        "last_error",
        "pending_observation",
        "historical_evidence_refs",
        "knowledge_sections",
        "evidence_conflicts",
        "recent_user_messages",
    ):
        if context.get(key) is None or context.get(key) == []:
            context.pop(key, None)
    limit = input_limit(cfg)
    omitted = [{"kind": "parent_content_not_selected", "ref": r} for r in text_refs if r not in selected_text]
    omitted.extend(
        {"kind": "sop_content_not_selected", "ref": r} for r in state["knowledge_refs"] if r != chosen
    )
    if cost(context) > limit:
        levels.append("L2")
        # Drop whole optional units, oldest first. Never truncate user text, a value or a predicate.
        while len(context.get("recent_user_messages", [])) > 1 and cost(context) > limit:
            omitted.append({"kind": "message", "ref": context["recent_user_messages"].pop(0)["id"]})
        omitted.extend(
            {"kind": "historical_evidence_ref", "ref": r["id"]}
            for r in context.get("historical_evidence_refs", [])
        )
        context.pop("historical_evidence_refs", None)
        for e in list(context["evidence"]):
            if cost(context) <= limit:
                break
            if e["id"] not in mandatory:
                context["evidence"].remove(e)
                omitted.append({"kind": "evidence", "ref": e["id"]})
        # Keep the current/first-ranked Parent. Other complete bodies are
        # optional under pressure; their versioned navigation references survive.
        for item in list(reversed(context["text_knowledge"][1:])):
            if cost(context) <= limit:
                break
            context["text_knowledge"].remove(item)
            omitted.append({"kind": "optional_parent_content", "ref": item["ref"]})
        bound_hypotheses = {
            i
            for p in state["plan"]
            if p["status"] in {"RUNNING", "WAITING", "BLOCKED"}
            for i in p.get("target_hypothesis_ids", [])
        }
        for h in list(reversed(context.get("hypotheses", []))):
            if (
                cost(context) > limit
                and len(context["hypotheses"]) > 1
                and h["id"] not in bound_hypotheses
                and not h.get("supporting_evidence")
                and not h.get("contradicting_evidence")
            ):
                context["hypotheses"].remove(h)
                omitted.append({"kind": "hypothesis", "ref": h["id"]})
    if cost(context) > limit:
        levels.append("L3")
        for item in context["sops"]:
            current = active.get("step_id") if active else None
            current = current or (state.get("action") or {}).get("reference")
            expanded = {current} if current else set()
            for node in item["graph"].get("steps", []):
                if node.get("id") == current:
                    for b in node.get("branches", []):
                        expanded.update(b.get("to", []))
                if any(current in b.get("to", []) for b in node.get("branches", [])):
                    expanded.add(node.get("id"))
            item["graph"] = compact_sop(item["graph"], expanded)
            expanded.update(
                n.get("id") for n in item["graph"].get("steps", []) if not n.get("requires_retrieve")
            )
            item["expanded_steps"] = sorted(x for x in expanded if x)
        # Progressive loading preserves headings and versioned references. Omitted
        # operations/conditions may only be used after explicit section retrieval.
        from netops.knowledge.ingestion import sections

        for item in context["text_knowledge"]:
            if cost(context) <= limit:
                break
            item.pop("text")
            item["context_view"] = (
                "navigation_only; RETRIEVE text_ref with reference=section:<id> before using content"
            )
            item["section_catalog_ref"] = item["ref"]
            omitted.append({"kind": "parent_body", "ref": item["ref"]})
    after = cost(context)
    diagnostics = {
        "policy": POLICY,
        "levels": levels,
        "estimator": "utf8_bytes_div2.5_plus_envelope_CONSERVATIVE_ESTIMATE",
        "before_tokens": before,
        "after_tokens": after,
        "input_limit": limit,
        "output_reserve": cfg.model_max_tokens,
        "safety_margin": cfg.context_safety_margin,
        "selected_evidence_ids": [e["id"] for e in context["evidence"]],
        "selected_knowledge_refs": context["knowledge_refs"]
        + [r for r in text_refs if r["parent_id"] in {i["ref"] for i in context["text_knowledge"]}],
        "knowledge_snapshot": context["knowledge_snapshot"],
        "omitted_refs": omitted,
        "freshness_counts": {
            k: sum(e["freshness"] == k for e in context["evidence"]) for k in ("FRESH", "STALE", "UNKNOWN")
        },
        "conflict_count": len(conflict_list),
        "mandatory_evidence_ids": sorted(mandatory),
        "mandatory_complete": mandatory <= {e["id"] for e in context["evidence"]},
        "compression_ratio": round(1 - after / before, 4) if before else 0,
        "build_ms": round((time.monotonic() - started) * 1000, 2),
    }
    if after > limit:
        diagnostics["levels"].append("L4")
        diagnostics["reason"] = "minimum_required_context_exceeds_budget"
        raise ContextBudgetExceeded(diagnostics)
    context["_context_diagnostics"] = diagnostics
    return context, evidence
