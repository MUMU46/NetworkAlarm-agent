"""Offline schema, provenance, partition and runtime-oracle isolation audit."""

import argparse
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from netops.config import ROOT, Settings
from netops.evaluation import DiagnosisTask, RetrievalSample, validate_partition
from simulator.environment import catalog, seed
from simulator.operator import load_profile
from simulator.schema import Scenario


def main(args):
    root = Settings().kb_root
    queries = json.loads((ROOT / "evals/retrieval-candidates-v2.json").read_text())["queries"]
    tasks = json.loads((ROOT / "evals/diagnosis-candidates.json").read_text())["tasks"]
    for q in queries:
        RetrievalSample.model_validate(q)
        for r in q["relevant_sources"]:
            path = (root / r["source_path"]).resolve()
            assert path.is_relative_to(root) and path.is_file()
            assert hashlib.sha256(path.read_bytes()).hexdigest() == r["source_sha256"]
    validate_partition(queries)
    validate_partition(tasks)
    for s in catalog().values():
        Scenario.model_validate(s)
        snapshot = seed(s["id"])
        assert not any(
            key in json.dumps(snapshot)
            for key in [
                "hidden_root",
                "acceptable_terms",
                "operator_profile",
                "review_status",
                "knowledge_sources",
            ]
        )
        for source in s["knowledge_sources"]:
            assert (root / source).is_file()
    for task in tasks:
        DiagnosisTask.model_validate(task)
        assert task["scenario_id"] in catalog()
        assert set(task["available_field_observations"]) <= {
            m["id"] for m in load_profile(task["operator_profile"])
        }
    files = [
        "evals/retrieval-candidates.json",
        "evals/retrieval-candidates-v2.json",
        "evals/diagnosis-candidates.json",
        "evals/operator-observations.json",
        "simulator/data/scenarios.json",
        "simulator/data/topologies.json",
    ]
    report = {
        "status": "SCHEMA_PROVENANCE_AND_ISOLATION_PASSED_NOT_DOMAIN_REVIEW",
        "scenarios": len(catalog()),
        "categories": dict(Counter(s["category"] for s in catalog().values())),
        "retrieval": {
            "samples": len(queries),
            "splits": dict(Counter(q["split"] for q in queries)),
            "routes": dict(Counter(q["route"] for q in queries)),
            "types": dict(Counter(q["query_type"] for q in queries)),
            "multi_source_samples": sum(len(q["relevant_sources"]) > 1 for q in queries),
        },
        "diagnosis": {
            "tasks": len(tasks),
            "splits": dict(Counter(t["split"] for t in tasks)),
            "types": dict(Counter(t["task_type"] for t in tasks)),
        },
        "sha256": {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in files},
        "domain_review": "PENDING",
    }
    output = Path(
        args.report
        or "artifacts/phase2d/data-validation-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + ".json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--report")
    main(p.parse_args())
