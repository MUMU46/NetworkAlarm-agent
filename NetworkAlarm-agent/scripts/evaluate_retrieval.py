"""Versioned candidate evaluation; route decisions never read relevance labels."""

import argparse
import asyncio
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

from netops.config import Settings
from netops.evaluation import RetrievalSample, retrieval_metrics, validate_partition
from netops.knowledge.ingestion import clean, sections
from netops.knowledge.service import KnowledgeRequest, KnowledgeService
from netops.storage.database import database

metrics = retrieval_metrics  # compatibility for the controlled structure script


def load_samples(path, split):
    raw = json.loads(Path(path).read_text())
    samples = raw["queries"]
    if raw.get("schema_version") == 2:
        for s in samples:
            RetrievalSample.model_validate(s)
        validate_partition(samples)
    else:
        samples = [
            {
                **s,
                "route": "known",
                "expected_libraries": [s["library"]],
                "device_hint": None,
                "answerable": True,
                "expected_status": "OK",
                "relevant_sources": [
                    {"source_path": p, "grade": 1, "required_sections": []} for p in s["gold_sources"]
                ],
            }
            for s in samples
        ]
    selected = [s for s in samples if split == "all" or s["split"] == split]
    if not selected:
        raise ValueError("No samples in selected split")
    return raw, selected


def scope(sample, kb):
    if sample["route"] == "unknown":
        return None
    if sample["route"] == "predicted":
        return kb.registry.resolve_lib(sample["device_hint"])
    return sample["library"]


def trace(sample, parents, status, latency_ms, kb):
    labels = sample["relevant_sources"]
    sources = [p["ref"]["source_path"] for p in parents]
    required = {(r["source_path"], sid) for r in labels for sid in r["required_sections"]}
    available = {
        (p["ref"]["source_path"], sid)
        for p in parents
        for sid in p.get("section_ids", [s for s, _ in sections(p.get("text", ""))])
    }
    integrity = all(
        p.get(
            "integrity",
            p.get("text") == clean((kb.root / p["ref"]["source_path"]).read_text(encoding="utf-8-sig")),
        )
        for p in parents
    )
    return {
        "id": sample["id"],
        "route": sample["route"],
        "query_type": sample.get("query_type"),
        "gold": [r["source_path"] for r in labels],
        "grades": {r["source_path"]: r["grade"] for r in labels},
        "sources": sources,
        "status": status,
        "expected_status": sample["expected_status"],
        "answerable": sample["answerable"],
        "latency_ms": latency_ms,
        "integrity": integrity,
        "wrong_library": sum(p["ref"]["library"] not in sample["expected_libraries"] for p in parents)
        if sample["expected_libraries"]
        else 0,
        "required_section_count": len(required),
        "covered_section_count": len(required & available),
        "hits": [{"ref": p["ref"], "hits": p.get("hits", [])} for p in parents],
    }


async def search_sample(sample, kb, mode):
    library = scope(sample, kb)
    if not library:
        return [], "SCOPE_REQUIRED", 0, []
    if sample["route"] == "exact":
        # Actual production exact SOP path, never semantically retrieve the answer.
        started = time.monotonic()
        result = kb.search(KnowledgeRequest(query=sample["query"], device_model=sample.get("device_hint")))
        parents = []
        for ref in result.get("refs", []):
            p = kb.files[(ref["library"], ref["sop_id"])][0]
            graph = kb.get_sop(ref)
            parents.append(
                {
                    "ref": {"source_path": p.relative_to(kb.root).as_posix(), "library": ref["library"]},
                    "section_ids": [n["id"] for n in graph.get("steps", [])],
                    "integrity": hashlib.sha256(p.read_bytes()).hexdigest() == ref["content_hash"],
                }
            )
        return parents, "OK" if parents else "NO_MATCH", (time.monotonic() - started) * 1000, []
    result = await kb.retrieval.search(sample["query"], library, mode=mode, top_k=20)
    return result["parents"], result["status"], result["latency_ms"], result["gpu_metrics"]


def save_report(path, report):
    output = (
        Path(path)
        if path
        else Path("artifacts/rag/retrieval-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + ".json")
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("Report:", output)


async def main(args):
    cfg = Settings()
    engine, sessions = database(cfg.dsn)
    kb = KnowledgeService(cfg.kb_root, cfg, sessions)
    if not kb.retrieval:
        raise SystemExit("Configure READY index and non-exact RAG_MODE")
    raw, samples = load_samples(args.dataset, args.split)
    report = {
        "dataset": args.dataset,
        "dataset_sha256": hashlib.sha256(Path(args.dataset).read_bytes()).hexdigest(),
        "dataset_status": raw.get("status"),
        "split": args.split,
        "index_version": cfg.rag_index_version,
        "budgets": {
            "raw_candidates_per_channel": 60,
            "fused_child_candidates": 20,
            "max_child_per_parent": 2,
            "returned_parent_k": 20,
        },
        "ablations": {},
        "by_route": {},
        "traces": {},
        "gpu_inference": [],
        "limitations": [
            "Unreviewed source-linked candidates, not a gold standard.",
            "Model mismatch uses library applicability proxy; within-library device tags are incomplete.",
            "No-answer uses native NO_MATCH without label-tuned score thresholds. Dense nearest neighbors may fail all negatives.",
            "Unknown scope abstains; exact SOP route is a separate GPU-free cohort, excluded from semantic-method aggregates.",
            "All full Parents expose required sections when retrieved; this is availability, not model reading/comprehension.",
        ],
    }
    try:
        await kb.retrieval.validate()
        for mode in args.modes.split(","):
            if mode not in {"bm25", "dense", "hybrid", "hybrid_rerank"}:
                raise ValueError("Unknown evaluation mode")
            rows = []
            for sample in samples:
                parents, status, latency, gpu = await search_sample(sample, kb, mode)
                row = trace(sample, parents, status, latency, kb)
                rows.append(row)
                report["gpu_inference"] += gpu
            comparable = [r for r in rows if r["route"] in {"known", "predicted"}]
            report["ablations"][mode] = metrics(comparable)
            report["by_route"][mode] = {
                route: metrics([r for r in rows if r["route"] == route])
                for route in ["known", "predicted", "unknown", "exact"]
            }
            report["traces"][mode] = rows
            print(json.dumps({"mode": mode, **report["ablations"][mode]}, ensure_ascii=False), flush=True)
        save_report(args.report, report)
    finally:
        kb.retrieval.models.close()
        await engine.dispose()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", default="evals/retrieval-candidates-v2.json")
    p.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    p.add_argument("--modes", default="bm25,dense,hybrid,hybrid_rerank")
    p.add_argument("--report")
    asyncio.run(main(p.parse_args()))
