"""Offline candidate schemas and metrics. Never imported by Agent/Runtime."""

import math
import re
import statistics
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RelevantSource(Strict):
    source_path: str
    grade: int = Field(ge=1, le=3)
    required_sections: list[str] = Field(default_factory=list)
    basis: str
    source_sha256: str


class RetrievalSample(Strict):
    id: str
    query: str
    query_type: str
    route: Literal["known", "predicted", "unknown", "exact"]
    library: str | None
    expected_libraries: list[str]
    device_hint: str | None
    group_id: str
    split: Literal["dev", "test"]
    review_status: Literal["CANDIDATE_UNREVIEWED"]
    relevant_sources: list[RelevantSource]
    answerable: bool
    expected_status: Literal["OK", "NO_MATCH", "SCOPE_REQUIRED"]


class RootCause(Strict):
    family: str
    entity_id: str
    acceptable_terms: list[str]


class DiagnosisTask(Strict):
    id: str
    scenario_id: str
    review_status: Literal["SIMULATED_CANDIDATE_UNREVIEWED"]
    split: Literal["dev", "test"]
    group_id: str
    difficulty: Literal["easy", "medium", "hard"]
    task_type: str
    initial_report: str
    target: dict[str, str]
    hidden_root_causes: list[RootCause]
    available_field_observations: list[str]
    operator_profile: str
    necessary_evidence: list[str]
    reasonable_paths: list[dict]
    expected_termination: list[Literal["SUSPECTED", "INCONCLUSIVE", "ESCALATED", "WAITING_HUMAN"]]
    knowledge_sources: list[str]
    operator_policy: Literal["available_only", "unavailable"]


def validate_partition(samples):
    """Any shared family, document or normalized query stays in one split."""
    assignments = {}
    ids = set()
    for s in samples:
        if s["id"] in ids:
            raise ValueError("Duplicate evaluation ID")
        ids.add(s["id"])
        keys = ["group:" + s["group_id"]]
        if "relevant_sources" in s:
            keys += ["doc:" + r["source_path"] for r in s["relevant_sources"]]
            keys += ["family:" + Path(r["source_path"]).stem.upper() for r in s["relevant_sources"]]
            keys += ["query:" + "".join(s["query"].lower().split())]
        for key in keys:
            if key in assignments and assignments[key] != s["split"]:
                raise ValueError("Partition leakage: " + key)
            assignments[key] = s["split"]


def retrieval_metrics(results):
    answerable = [r for r in results if r.get("gold")]
    out = {"queries": len(results), "answerable_queries": len(answerable)}
    for k in (5, 20):
        hit = []
        recall = []
        ndcg = []
        for r in answerable:
            relevant = r["gold"]
            grade = r.get("grades") or {p: 1 for p in relevant}
            found = list(dict.fromkeys(r["sources"]))[:k]
            hit.append(float(bool(set(found) & set(relevant))))
            recall.append(len(set(found) & set(relevant)) / len(set(relevant)))
            dcg = sum((2 ** grade.get(p, 0) - 1) / math.log2(i + 2) for i, p in enumerate(found))
            ideal = sum(
                (2**g - 1) / math.log2(i + 2) for i, g in enumerate(sorted(grade.values(), reverse=True)[:k])
            )
            ndcg.append(dcg / ideal if ideal else 0)
        out[f"hit_at_{k}"] = statistics.mean(hit) if hit else None
        out[f"parent_recall_at_{k}"] = statistics.mean(recall) if recall else None
        out[f"ndcg_at_{k}"] = statistics.mean(ndcg) if ndcg else None
    reciprocal = []
    for r in answerable:
        ranks = [i for i, p in enumerate(list(dict.fromkeys(r["sources"]))[:20], 1) if p in r["gold"]]
        reciprocal.append(1 / min(ranks) if ranks else 0)
    out["mrr_at_20"] = statistics.mean(reciprocal) if reciprocal else None
    count = sum(len(r["sources"]) for r in results)
    out["wrong_model_library_rate"] = sum(r.get("wrong_library", 0) for r in results) / max(1, count)
    out["wrong_library_rate"] = out["wrong_model_library_rate"]
    required = sum(r.get("required_section_count", 0) for r in results)
    out["required_section_coverage"] = (
        sum(r.get("covered_section_count", 0) for r in results) / required if required else None
    )
    negatives = [r for r in results if r.get("answerable") is False]
    out["no_answer_queries"] = len(negatives)
    out["no_answer_accuracy"] = (
        sum(not r["sources"] and r["status"] == "NO_MATCH" for r in negatives) / len(negatives)
        if negatives
        else None
    )
    expected = sum(r.get("expected_status") == r.get("status") for r in results)
    out["route_status_accuracy"] = (
        expected / len(results) if results and "expected_status" in results[0] else None
    )
    latencies = sorted(r["latency_ms"] for r in results)
    out["latency_p50_ms"] = statistics.median(latencies) if latencies else None
    out["latency_p95_ms"] = (
        latencies[min(len(latencies) - 1, math.ceil(len(latencies) * 0.95) - 1)] if latencies else None
    )
    out["returned_parent_exact_integrity"] = all(r.get("integrity", False) for r in results)
    return out


def numeric_grounding_proxy(text, evidence, comparisons=()):
    """Offline audit only: typed evidence/arithmetic, never hidden scenario answers.

    A match is not proof of correct scope, negation, causality or attribution.
    """
    known = {"dBm": set(), "dB": set(), "km": set(), "nm": set()}

    def collect(value):
        if isinstance(value, dict):
            unit = value.get("unit")
            if unit in known and type(value.get("value")) in {int, float}:
                known[unit].add(float(value["value"]))
            for key, item in value.items():
                if type(item) in {int, float}:
                    dest = (
                        "dBm"
                        if key.endswith("_dbm")
                        else "km"
                        if key.endswith("_km")
                        else "nm"
                        if key.endswith("_nm")
                        else "dB"
                        if key.endswith("_db")
                        else None
                    )
                    if key in {"left_value", "right_value"} and unit in known:
                        dest = unit
                    if dest:
                        known[dest].add(float(item))
                elif key not in {"raw_text", "source_quote", "source_message_id"}:
                    collect(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                collect(item)

    for e in evidence:
        if e.get("freshness") == "FRESH":
            collect(e.get("value", {}))
    collect(comparisons)
    optical = list(known["dBm"])
    known["dB"].update(abs(a - b) for a in optical for b in optical)
    unsupported = []
    for number, unit in re.findall(r"([+-]?\d+(?:\.\d+)?)\s*(dBm|dB|公里|km|nm)\b", text):
        unit = "km" if unit == "公里" else unit
        if not any(math.isclose(float(number), n, abs_tol=1e-6) for n in known[unit]):
            unsupported.append({"value": float(number), "unit": unit})
    return {"unsupported_numeric_claims": unsupported, "review": "PROXY_ONLY_NOT_SEMANTIC_PROOF"}


def assess_diagnosis(task, view, events):
    """Conservative string/trace checks; never equate rule hints with model accuracy."""
    report = (view.get("report") or {}).get("content") or {}
    final = [
        e["payload"]["action"]
        for e in events
        if e["kind"] == "decision" and e["payload"]["action"]["kind"] == "FINALIZE"
    ]
    text = final[-1]["conclusion_draft"] if final else ""
    numbers = numeric_grounding_proxy(text, view.get("evidence", []), report.get("numeric_comparisons", []))
    # Only accepted model FINALIZE is judged as a final answer, not old hypotheses
    # or program indications. Lexical matches remain unreviewed proxies.
    matches = [any(term in text for term in root["acceptable_terms"]) for root in task["hidden_root_causes"]]
    evidence = view.get("evidence", [])
    observed = {e["observation_type"] for e in evidence if e.get("freshness") == "FRESH"}
    required = set(task["necessary_evidence"])
    termination = (
        "WAITING_HUMAN"
        if view["status"] == "WAITING_HUMAN"
        else (view.get("report") or {}).get("outcome", "INCONCLUSIVE")
    )
    provider_error = any(e["kind"] == "model_unavailable" for e in events)
    invalid = sum(e["kind"] == "decision_rejected" for e in events)
    coverage = len(required & observed) / len(required) if required else 1.0
    matched = all(matches) if matches else not bool(text)
    return {
        "termination": termination,
        "numeric_grounding_proxy": numbers,
        "expected_termination": task["expected_termination"],
        "termination_matches": termination in task["expected_termination"],
        "provider_failed": provider_error,
        "model_finalized": bool(final),
        "model_root_match_proxy": matched if final else None,
        "model_root_matches": matches,
        "necessary_evidence_coverage": coverage,
        "engineering": {
            "invalid_decisions": invalid,
            "runtime_status": view["status"],
            "provider_failed": provider_error,
        },
        "program_indications": report.get("program_indications", []),
        "system_outcome": (view.get("report") or {}).get("outcome"),
        "quality_gate_passed": not provider_error
        and invalid == 0
        and termination in task["expected_termination"]
        and (not final or matched and coverage == 1.0 and not numbers["unsupported_numeric_claims"]),
        "review": "UNREVIEWED_PROXY_REQUIRES_DOMAIN_REVIEW",
        "limitations": [
            "Lexical root matching cannot judge negation, attribution or unsupported extra causes.",
            "Waiting/abstention is assessed separately from finalized root correctness.",
        ],
    }
