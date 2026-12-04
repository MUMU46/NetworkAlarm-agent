"""Fixed small dev comparison; no test-set execution and no resampling."""

import argparse
import asyncio
import json
import time
import uuid
from datetime import UTC, datetime

from evaluate_diagnosis import DEV_IDS, events, fixture_fingerprints
from sqlalchemy import func, select

from netops.api.app import NewIncident, UserMessage
from netops.bootstrap import application
from netops.config import ROOT, Settings
from netops.evaluation import assess_diagnosis
from netops.runtime.worker import Worker, guard_connection
from netops.storage.models import Job
from simulator.operator import load_profile, respond


async def main(args):
    cfg = Settings()
    if cfg.model_mode != "openai":
        raise SystemExit("Real provider required; no Fake fallback")
    tasks = {t["id"]: t for t in json.loads((ROOT / "evals/diagnosis-candidates.json").read_text())["tasks"]}
    strategies = ["current", "react", "lightweight"]
    # Rotate order across tasks. Each cell has a fresh incident/session/snapshot.
    schedule = [
        {"task_id": tid, "strategy": strategies[(i + j) % 3]}
        for i, tid in enumerate(DEV_IDS)
        for j in range(3)
    ]
    # This command intentionally exposes only the bounded prototype. Expanding
    # after failed dev requires a separately reviewed experimental schedule.
    remaining = schedule[3:]
    schedule = schedule[:3]
    output = ROOT / "artifacts" / ("planner-comparison-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"))
    output.mkdir(parents=True)
    manifest = {
        "schedule": schedule,
        "max_requests_per_run": 12,
        "max_decisions": 12,
        "max_actions": 24,
        "tool_batch_size": 3,
        "max_operator_replies": 3,
        "http_budget": 12 * len(schedule),
        "fixture_fingerprints": fixture_fingerprints(),
        "strategy_versions": {},
        "records": [],
        "not_run": [{**cell, "reason": "NOT_RUN_PROTOTYPE_GATE"} for cell in remaining],
        "phase": "DEV_PROTOTYPE",
        "review": "CANDIDATE_UNREVIEWED_NOT_FORMAL_ACCURACY",
        "fixed_test_status": "NOT_RUN",
        "records_isolation": "FRESH_INCIDENT_SESSION_SNAPSHOT",
    }
    # Write pre-registration before any provider call. Never overwrite old trials.
    (output / "preregistered.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    print("Preregistered:", output, flush=True)
    connection = await guard_connection(cfg.dsn)
    stop = None
    try:
        async with application(cfg) as app:
            async with app.sessions() as s:
                if await s.scalar(
                    select(func.count()).select_from(Job).where(Job.status.in_(["READY", "RUNNING"]))
                ):
                    raise RuntimeError("Active project jobs: refuse overlap")
        for i, cell in enumerate(schedule):
            if stop:
                manifest["not_run"].append({**cell, "reason": stop})
                continue
            task = tasks[cell["task_id"]]
            settings = cfg.model_copy(
                update={
                    "planner_strategy": cell["strategy"],
                    "max_model_calls": 12,
                    "max_decisions": 12,
                    "max_actions": 24,
                    "model_request_attempts": 1,
                    "tool_batch_size": 3,
                }
            )
            row = {**cell, "status": "STARTED", "operator_replies": []}
            manifest["records"].append(row)
            started = time.monotonic()
            job = None
            async with application(settings) as app:
                manifest["strategy_versions"][cell["strategy"]] = app.runtime.versions
                ids = await app.runtime.create(
                    NewIncident(
                        content=task["initial_report"],
                        scenario=task["scenario_id"],
                        **task["target"],
                        client_request_id=str(uuid.uuid4()),
                    )
                )
                row.update(ids)
                worker = Worker(app)
                try:
                    for turn in range(4):
                        job = await worker.claim()
                        if not job or job["run_id"] != ids["run_id"]:
                            raise RuntimeError("Unexpected job ownership")
                        await worker.execute(job)
                        view = await app.runtime.run_view(ids["run_id"])
                        if view["status"] != "WAITING_HUMAN" or turn == 3:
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
                        row["operator_replies"].append(reply)
                        await app.runtime.submit(
                            ids["session_id"],
                            UserMessage(
                                content=reply["content"],
                                request_id=view["pending_observation"]["request_id"],
                                client_message_id=str(uuid.uuid4()),
                            ),
                        )
                    row["status"] = "COMPLETED"
                except Exception as exc:
                    row.update(status="FAILED", error=type(exc).__name__ + ": " + str(exc)[:400])
                    if job:
                        await worker.fail(job, exc)
                    stop = "RUNTIME_FAILURE"
                row["elapsed_ms"] = round((time.monotonic() - started) * 1000, 2)
                row["final_view"] = await app.runtime.run_view(ids["run_id"])
                row["events"] = await events(app, ids["run_id"])
                row["messages"] = await app.runtime.messages(ids["session_id"])
                row["assessment"] = assess_diagnosis(task, row["final_view"], row["events"])
                (output / f"{i + 1:02d}-{cell['strategy']}-{cell['task_id']}.json").write_text(
                    json.dumps(row, ensure_ascii=False, indent=2, default=str)
                )
                if any(e["kind"] == "model_unavailable" for e in row["events"]):
                    stop = "PROVIDER_UNAVAILABLE"
                # First three cells validate protocol, not whether gold root was guessed.
                if i == 2 and any(
                    r["final_view"]["execution"]["rejected_decisions"] >= 2 for r in manifest["records"]
                ):
                    stop = "PROTOTYPE_PROTOCOL_UNSTABLE"
                print(
                    json.dumps(
                        {
                            **cell,
                            "status": row["final_view"]["status"],
                            "report": (row["final_view"].get("report") or {}).get("outcome"),
                            "http": row["final_view"]["model_usage"]["calls"],
                            "decisions": row["final_view"]["budget"]["decisions"],
                            "tools": row["final_view"]["execution"]["tool_calls"],
                            "rejections": row["final_view"]["execution"]["rejected_decisions"],
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
    finally:
        await connection.close()
        usage = [r["final_view"]["model_usage"] for r in manifest["records"] if "final_view" in r]
        manifest["usage"] = {
            key: sum(u[key] for u in usage)
            for key in [
                "calls",
                "prompt_tokens",
                "completion_tokens",
                "total_tokens",
                "latency_ms",
                "usage_missing_calls",
            ]
        }
        manifest["cost"] = None
        (output / "summary.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, default=str))
        print("Report:", output / "summary.json", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prototype", action="store_true", help="Only first dev case × three policies, max 36 requests"
    )
    asyncio.run(main(parser.parse_args()))
