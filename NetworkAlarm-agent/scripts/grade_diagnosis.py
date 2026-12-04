"""Offline only: deterministic checks + bounded Judge + explicit human review slots."""

import argparse
import asyncio
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from netops.agent.model import OpenAIModel
from netops.config import ROOT, Settings
from netops.evaluation import assess_diagnosis
from netops.evaluation_judge import JUDGE_PROMPT, JudgeGrade, no_answer, objective_checks, validate_grade


class OfflineUsage:
    def __init__(self):
        self.calls = []

    async def audit(self, run_id, kind, payload):
        self.calls.append(payload)

    async def model_usage(self, run_id):
        return {"calls": len(self.calls)}


async def main(args):
    source = Path(args.input)
    data = json.loads(source.read_text())
    records = data.get("records", [data])
    tasks = {t["id"]: t for t in json.loads((ROOT / "evals/diagnosis-candidates.json").read_text())["tasks"]}
    rubrics_file = ROOT / "evals/diagnosis-rubrics-dev.json"
    rubrics = json.loads(rubrics_file.read_text())["tasks"]
    cfg = Settings().model_copy(
        update={
            "model_request_attempts": 1,
            "max_model_calls": args.call_budget,
            "model_name": args.judge_model or Settings().model_name,
        }
    )
    output = ROOT / "artifacts" / ("judge-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"))
    output.mkdir(parents=True)
    usage = OfflineUsage()
    result = {
        "input_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "rubric_sha256": hashlib.sha256(rubrics_file.read_bytes()).hexdigest(),
        "judge_model": cfg.model_name,
        "judge_relation": "SAME_MODEL_UNCALIBRATED"
        if cfg.model_name == Settings().model_name
        else "DIFFERENT_MODEL_UNCALIBRATED",
        "call_budget": args.call_budget,
        "records": [],
        "review_status": "REQUIRES_HUMAN_CALIBRATION",
    }
    try:
        for record in records:
            task_id = record["task_id"]
            rubric = rubrics.get(task_id)
            row = {
                "task_id": task_id,
                "run_id": record.get("run_id"),
                "strategy": record.get("strategy"),
                "human_verdict": None,
                "human_notes": "",
                "status": "NOT_RUN",
            }
            result["records"].append(row)
            if not rubric:
                row["reason"] = "NO_REVIEWED_RUBRIC"
                continue
            view = record["final_view"]
            ev = record["events"]
            row["deterministic"] = assess_diagnosis(tasks[task_id], view, ev)
            row["objective_checks"] = objective_checks(record)
            terminal = [
                e["payload"]["action"]
                for e in ev
                if e["kind"] == "decision" and e["payload"].get("kind") in {"FINALIZE", "ESCALATE"}
            ]
            last = terminal[-1] if terminal else {}
            text = "\n".join(
                [last.get("conclusion_draft") or last.get("reason") or "", *last.get("repair_plan", [])]
            )
            row["model_termination"] = last.get("kind")
            if not text.strip():
                row.update(status="NO_ANSWER", judge=no_answer(rubric).model_dump())
                continue
            if len(usage.calls) >= args.call_budget:
                row["reason"] = "JUDGE_REQUEST_BUDGET"
                continue
            evidence = view["evidence"]
            payload = {
                "rubric": rubric,
                "hidden_root_causes": tasks[task_id]["hidden_root_causes"],
                "final_report": text,
                "objective_checks": row["objective_checks"],
                "evidence": evidence,
            }
            before = len(usage.calls)
            try:
                grade = await OpenAIModel(cfg, usage).request_json(
                    JudgeGrade, payload, JUDGE_PROMPT, "offline_judge", run_id="offline"
                )
                validate_grade(grade, text, [e["id"] for e in evidence], rubric)
                row.update(status="GRADED_UNREVIEWED", judge=grade.model_dump())
            except Exception as exc:
                row.update(status="FAILED", error=type(exc).__name__ + ": " + str(exc)[:400])
            row["calls"] = usage.calls[before:]
            (output / ("record-" + str(len(result["records"])) + ".json")).write_text(
                json.dumps(row, ensure_ascii=False, indent=2, default=str)
            )
    finally:
        result["usage"] = {
            "requests": len(usage.calls),
            "input_tokens": sum((c.get("usage") or {}).get("prompt_tokens", 0) for c in usage.calls),
            "output_tokens": sum((c.get("usage") or {}).get("completion_tokens", 0) for c in usage.calls),
            "latency_ms": sum(c.get("latency_ms", 0) for c in usage.calls),
            "cost": None,
        }
        (output / "summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        print(output / "summary.json", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", required=True)
    p.add_argument("--judge-model", default=None)
    p.add_argument("--call-budget", type=int, choices=range(1, 31), default=3)
    asyncio.run(main(p.parse_args()))
