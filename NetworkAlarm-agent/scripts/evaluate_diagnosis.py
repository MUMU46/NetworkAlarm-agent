"""Bounded real-provider evaluation through the existing Runtime and singleton Worker.

Stop project services first. No Fake fallback, no hidden labels passed to Agent.
Incomplete Runs and all attempts persist. No automatic repeated sampling.
"""

import argparse
import asyncio
import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select

from netops.api.app import NewIncident, UserMessage
from netops.bootstrap import application
from netops.config import ROOT, Settings
from netops.evaluation import DiagnosisTask, assess_diagnosis, validate_partition
from netops.runtime.worker import Worker, guard_connection
from netops.storage.models import Job
from simulator.operator import load_profile, respond

DEV_IDS = ["diag-config", "diag-module", "diag-environment"]


async def events(app, run_id):
    result = []
    seq = 0
    while True:
        batch = await app.runtime.events(run_id, seq)
        if not batch:
            return result
        result += batch
        seq = batch[-1]["seq"]


def fixture_fingerprints():
    files = [
        "evals/diagnosis-candidates.json",
        "evals/operator-observations.json",
        "simulator/data/scenarios.json",
        "simulator/data/topologies.json",
    ]
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in files}


async def resume_saved(args, cfg, tasks, dataset_hash):
    """Continue saved interrupts under their original limits; no new incidents or resets."""
    previous = json.loads(Path(args.resume_report).read_text())
    fingerprints = fixture_fingerprints()
    baseline = previous.get("fixture_fingerprints")
    if baseline is None:
        if not args.fixture_manifest:
            raise SystemExit("Legacy dev report requires its frozen fixture manifest")
        manifest = json.loads(Path(args.fixture_manifest).read_text())["sha256"]
        baseline = {key: manifest[key] for key in fingerprints}
    if previous["dataset_sha256"] != dataset_hash or baseline != fingerprints:
        raise SystemExit("Evaluation fixtures changed; do not resume with different observations")
    if previous["phase"] != "dev" or args.phase != "dev":
        raise SystemExit("Only original dev interrupts may be continued")
    output = ROOT / "artifacts" / ("diagnosis-resume-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"))
    output.mkdir(parents=True)
    records = json.loads(json.dumps(previous["records"]))
    before = {r["run_id"]: r["final_view"]["model_usage"] for r in records}
    report = {
        **previous,
        "continuation_of": args.resume_report,
        "fixture_fingerprints": fingerprints,
        "operator_protocol": "operator-v2",
        "records": records,
    }
    eval_cfg = cfg.model_copy(
        update={"max_model_calls": 12, "max_decisions": 12, "max_actions": 12, "model_request_attempts": 1}
    )
    used = sum(u["calls"] for u in before.values())
    connection = await guard_connection(cfg.dsn)
    try:
        async with application(eval_cfg) as app:
            if previous["versions"] != app.runtime.versions:
                raise RuntimeError("Original Run code/model/knowledge/limits changed")
            async with app.sessions() as s:
                if await s.scalar(
                    select(func.count()).select_from(Job).where(Job.status.in_(["READY", "RUNNING"]))
                ):
                    raise RuntimeError("Other active jobs exist")
            worker = Worker(app)
            for record in records:
                view = await app.runtime.run_view(record["run_id"])
                if view["model_usage"]["calls"] != before[view["id"]]["calls"]:
                    raise RuntimeError("Run advanced since original report")
                if view["status"] != "WAITING_HUMAN":
                    continue
                reserve = 12 - view["model_usage"]["calls"]
                if reserve > previous["call_budget"] - used:
                    record["continuation_status"] = "NOT_RUN_TOTAL_BUDGET"
                    continue
                task = next(t for t in tasks if t["id"] == record["task_id"])
                for _ in range(max(0, 3 - len(record["operator_replies"]))):
                    if view["status"] != "WAITING_HUMAN":
                        break
                    profile = [
                        m
                        for m in load_profile(task["operator_profile"])
                        if m["id"] in task["available_field_observations"]
                    ]
                    reply = respond(
                        view["pending_observation"],
                        profile,
                        unavailable=task["operator_policy"] == "unavailable",
                    )
                    record["operator_replies"].append(reply)
                    await app.runtime.submit(
                        record["session_id"],
                        UserMessage(
                            content=reply["content"],
                            request_id=view["pending_observation"]["request_id"],
                            client_message_id=str(uuid.uuid4()),
                        ),
                    )
                    reply["submitted"] = True
                    job = await worker.claim()
                    if not job or job["run_id"] != record["run_id"]:
                        raise RuntimeError("Unexpected job ownership")
                    try:
                        await worker.execute(job)
                    except Exception as exc:
                        await worker.fail(job, exc)
                        record["continuation_error"] = type(exc).__name__ + ": " + str(exc)[:400]
                    newer = await app.runtime.run_view(record["run_id"])
                    used += newer["model_usage"]["calls"] - view["model_usage"]["calls"]
                    view = newer
                ev = await events(app, record["run_id"])
                record.update(
                    final_view=view,
                    events=ev,
                    messages=await app.runtime.messages(record["session_id"]),
                    assessment=assess_diagnosis(task, view, ev),
                    continuation_status="ASSESSED",
                )
                (output / (task["id"] + ".json")).write_text(
                    json.dumps(record, ensure_ascii=False, indent=2, default=str)
                )
                print(
                    json.dumps(
                        {
                            "task": task["id"],
                            "run_id": record["run_id"],
                            "status": view["status"],
                            "calls_total": used,
                            "assessment": record["assessment"],
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
    finally:
        await connection.close()
        report["total_calls"] = used
        report["additional_calls"] = used - previous["total_calls"]
        report["usage"] = {
            key: sum(r["final_view"]["model_usage"][key] for r in records)
            for key in [
                "prompt_tokens",
                "completion_tokens",
                "total_tokens",
                "latency_ms",
                "usage_missing_calls",
            ]
        }
        report["additional_usage"] = {
            key: report["usage"][key] - previous["usage"][key] for key in report["usage"]
        }
        report["protocol_stable"] = (
            all(r.get("assessment", {}).get("quality_gate_passed", False) for r in records)
            and sum(r.get("assessment", {}).get("model_finalized", False) for r in records) >= 2
        )
        report["fixed_test_status"] = (
            "ELIGIBLE_NOT_RUN" if report["protocol_stable"] else "NOT_RUN_DEV_GATE_FAILED"
        )
        (output / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        print("Report:", output / "summary.json", flush=True)


async def main(args):
    cfg = Settings()
    if cfg.model_mode != "openai":
        raise SystemExit("Requires real model mode; Fake cannot prove diagnosis ability")
    dataset = ROOT / "evals/diagnosis-candidates.json"
    data = json.loads(dataset.read_text())
    dataset_hash = hashlib.sha256(dataset.read_bytes()).hexdigest()
    tasks = data["tasks"]
    for task in tasks:
        DiagnosisTask.model_validate(task)
    validate_partition(tasks)
    if args.resume_report:
        return await resume_saved(args, cfg, tasks, dataset_hash)
    selected = (
        [next(t for t in tasks if t["id"] == key) for key in DEV_IDS]
        if args.phase == "dev"
        else [t for t in tasks if t["split"] == "test"]
    )
    if args.phase == "test":
        if not args.dev_report:
            raise SystemExit("Fixed test requires a stable dev report")
        previous = json.loads(Path(args.dev_report).read_text())
        if (
            previous["dataset_sha256"] != dataset_hash
            or previous.get("fixture_fingerprints") != fixture_fingerprints()
            or not previous["protocol_stable"]
        ):
            raise SystemExit("Dev protocol/quality gate not passed for this frozen dataset")
    output = ROOT / "artifacts" / ("diagnosis-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"))
    output.mkdir(parents=True)
    report = {
        "experiment": "REAL_PROVIDER",
        "phase": args.phase,
        "dataset_sha256": dataset_hash,
        "fixture_fingerprints": fixture_fingerprints(),
        "operator_protocol": "operator-v2",
        "selected_task_ids": [t["id"] for t in selected],
        "call_budget": args.call_budget,
        "max_calls_per_run": 12,
        "max_operator_replies": 3,
        "records": [],
        "not_run": [],
        "review": "UNREVIEWED_PROXY_NOT_EXPERT_ACCURACY",
    }
    total_calls = 0
    connection = await guard_connection(cfg.dsn)
    try:
        async with application(
            cfg.model_copy(
                update={
                    "max_model_calls": 12,
                    "max_decisions": 12,
                    "max_actions": 12,
                    "model_request_attempts": 1,
                }
            )
        ) as initial:
            report["versions"] = initial.runtime.versions
            if args.phase == "test" and previous.get("versions") != report["versions"]:
                raise RuntimeError("Dev report uses different code/model/knowledge/limits")
            async with initial.sessions() as s:
                pending = await s.scalar(
                    select(func.count()).select_from(Job).where(Job.status.in_(["READY", "RUNNING"]))
                )
                if pending:
                    raise RuntimeError("Existing active jobs must finish before offline evaluation")
        for index, task in enumerate(selected):
            remaining = args.call_budget - total_calls
            if remaining < 12:
                report["not_run"] += [
                    {"id": t["id"], "reason": "TOTAL_HTTP_BUDGET"} for t in selected[index:]
                ]
                break
            eval_cfg = cfg.model_copy(
                update={
                    "max_model_calls": 12,
                    "max_decisions": 12,
                    "max_actions": 12,
                    "model_request_attempts": 1,
                }
            )
            record = {
                "task_id": task["id"],
                "scenario_id": task["scenario_id"],
                "operator_replies": [],
                "status": "STARTED",
            }
            # Runtime receives only report, target, and simulator selector. The gold
            # roots/evidence expectations stay solely in this offline evaluator.
            async with application(eval_cfg) as app:
                worker = Worker(app)
                ids = await app.runtime.create(
                    NewIncident(
                        content=task["initial_report"],
                        scenario=task["scenario_id"],
                        **task["target"],
                        client_request_id=str(uuid.uuid4()),
                    )
                )
                record.update(ids)
                try:
                    for turn in range(4):
                        job = await worker.claim()
                        if not job or job["run_id"] != ids["run_id"]:
                            raise RuntimeError("Unexpected job ownership")
                        await worker.execute(job)
                        view = await app.runtime.run_view(ids["run_id"])
                        if view["status"] != "WAITING_HUMAN" or turn == 3:
                            break
                        # No task root/expected evidence/path is passed to Operator.
                        profile = [
                            m
                            for m in load_profile(task["operator_profile"])
                            if m["id"] in task["available_field_observations"]
                        ]
                        reply = respond(
                            view["pending_observation"],
                            profile,
                            unavailable=task["operator_policy"] == "unavailable",
                        )
                        record["operator_replies"].append(reply)
                        await app.runtime.submit(
                            ids["session_id"],
                            UserMessage(
                                content=reply["content"],
                                request_id=view["pending_observation"]["request_id"],
                                client_message_id=str(uuid.uuid4()),
                            ),
                        )
                    ev = await events(app, ids["run_id"])
                    record["assessment"] = assess_diagnosis(task, view, ev)
                    record["status"] = "ASSESSED"
                except Exception as exc:
                    record["status"] = "FAILED"
                    record["error"] = type(exc).__name__ + ": " + str(exc)[:400]
                    if job:
                        await worker.fail(job, exc)
                    view = await app.runtime.run_view(ids["run_id"])
                    ev = await events(app, ids["run_id"])
                record["final_view"] = view
                record["events"] = ev
                record["messages"] = await app.runtime.messages(ids["session_id"])
                total_calls += view["model_usage"]["calls"]
                report["records"].append(record)
                (output / (task["id"] + ".json")).write_text(
                    json.dumps(record, ensure_ascii=False, indent=2, default=str)
                )
                print(
                    json.dumps(
                        {
                            "task": task["id"],
                            "run_id": ids["run_id"],
                            "status": record["status"],
                            "assessment": record.get("assessment"),
                            "usage": view["model_usage"],
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
                if any(e["kind"] == "model_unavailable" for e in ev):
                    report["not_run"] += [
                        {"id": t["id"], "reason": "PROVIDER_UNAVAILABLE"} for t in selected[index + 1 :]
                    ]
                    break
    finally:
        await connection.close()
        report["total_calls"] = total_calls
        usage = [r["final_view"]["model_usage"] for r in report["records"]]
        report["usage"] = {
            k: sum(u[k] for u in usage)
            for k in [
                "prompt_tokens",
                "completion_tokens",
                "total_tokens",
                "latency_ms",
                "usage_missing_calls",
            ]
        }
        report["protocol_stable"] = (
            len(report["records"]) == len(selected)
            and all(r.get("assessment", {}).get("quality_gate_passed", False) for r in report["records"])
            and sum(r.get("assessment", {}).get("model_finalized", False) for r in report["records"]) >= 2
        )
        report["fixed_test_status"] = (
            "ELIGIBLE_NOT_RUN" if report["protocol_stable"] else "NOT_RUN_DEV_GATE_FAILED"
        )
        if args.phase == "test":
            report["fixed_test_status"] = (
                "COMPLETED"
                if not report["not_run"] and len(report["records"]) == len(selected)
                else "INCOMPLETE_BUDGET_OR_PROVIDER"
            )
        (output / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        print("Report:", output / "summary.json", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--phase", choices=["dev", "test"], default="dev")
    p.add_argument("--dev-report")
    p.add_argument("--resume-report")
    p.add_argument("--fixture-manifest")
    p.add_argument("--call-budget", type=int, default=36)
    args = p.parse_args()
    if not 12 <= args.call_budget <= 240:
        raise SystemExit("Call budget must be between 12 and 240")
    asyncio.run(main(args))
