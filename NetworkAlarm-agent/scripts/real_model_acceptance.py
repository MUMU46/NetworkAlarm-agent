"""Opt-in real-provider experiment via the existing UI. No stub or Fake fallback.

Requires an actual key, explicitly enabled real mode and running services.
Exports failures as well as successes. Test feedback is simulator-only input.
"""

import argparse
import asyncio
import json
import os
import subprocess
import time
from datetime import UTC, datetime

import httpx
from playwright.async_api import async_playwright

from netops.agent.model import OpenAIModel
from netops.config import ROOT, settings
from simulator.environment import catalog
from simulator.operator import load_profile, respond

FEEDBACK = {
    "fiber": "本侧ODF收光实测 -48 dBm，对站ODF发光实测 1 dBm，连接器检查正常；OTDR从RO001向RO002方向在63.5公里处异常终止，链路总长64公里。",
    "module": "本侧ODF收光实测 -48 dBm，对站ODF发光实测 -42 dBm，连接器检查正常。",
    "config": "本侧ODF收光实测 -18 dBm，对站ODF发光实测 1 dBm，连接器检查正常。",
}


async def wait_for_boundary(client, run_id, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = await client.get(f"/api/runs/{run_id}")
        response.raise_for_status()
        view = response.json()
        if view["status"] in {"WAITING_HUMAN", "SUCCEEDED", "FAILED", "RECOVERY_REQUIRED", "CANCELLED"}:
            return view
        await asyncio.sleep(1)
    raise TimeoutError("Run did not reach an interrupt or terminal state within experiment deadline")


async def all_events(client, run_id):
    events, seq = [], 0
    while True:
        response = await client.get(f"/api/runs/{run_id}/events", params={"after_seq": seq})
        response.raise_for_status()
        batch = response.json()
        if not batch:
            return events
        events.extend(batch)
        seq = batch[-1]["seq"]


def restart_services():
    for command in ("scripts/stop.sh", "scripts/start.sh"):
        result = subprocess.run(["bash", command], cwd=ROOT, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError("Project restart failed; inspect .runtime/logs")


async def main(args):
    cfg = settings()
    if cfg.model_mode != "openai":
        raise SystemExit("Requires MODEL_MODE=openai; Fake results cannot count as real-model acceptance")
    if cfg.model_base_url not in {"https://api.deepseek.com", "https://api.deepseek.com/v1"}:
        raise SystemExit("This real-provider experiment requires the official DeepSeek endpoint")
    OpenAIModel(cfg)  # Validate missing key before launching a browser or creating a session.
    async with httpx.AsyncClient(base_url=args.api_url, trust_env=False, timeout=15) as client:
        health_response = await client.get("/api/health")
        health_response.raise_for_status()
        health = health_response.json()
        if health["model_mode"] != "openai" or health["model_name"] != cfg.model_name:
            raise SystemExit("Running API mode/model differs from .env; stop/start services first")
        output = ROOT / "artifacts" / ("real-model-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"))
        output.mkdir(parents=True)
        results = []
        async with async_playwright() as playwright:
            browser_env = os.environ.copy()
            libraries = ROOT / ".runtime/browser-libs/usr/lib/x86_64-linux-gnu"
            if libraries.exists():
                browser_env["LD_LIBRARY_PATH"] = str(libraries) + ":" + browser_env.get("LD_LIBRARY_PATH", "")
            browser = await playwright.chromium.launch(args=["--no-sandbox"], env=browser_env)
            for index, scenario in enumerate(FEEDBACK if args.scenario == "all" else [args.scenario]):
                page = await browser.new_page(viewport={"width": 1536, "height": 1000}, locale="zh-CN")
                js_errors = []
                page.on("pageerror", lambda error: js_errors.append(str(error)))
                trace = {
                    "scenario": scenario,
                    "provider": cfg.model_base_url,
                    "model": cfg.model_name,
                    "experiment_type": "REAL_PROVIDER",
                    "status": "FAILED",
                    "run_id": None,
                    "operator_feedback": [],
                    "restart_verified": False,
                    "javascript_errors": js_errors,
                    "effectiveness_review": "PENDING_MANUAL_REVIEW",
                }
                try:
                    await page.goto(args.web_url, wait_until="networkidle")
                    await page.get_by_role("button", name="新建诊断").click()
                    await page.locator("#scenario").select_option(scenario)
                    await page.locator("#message").fill(
                        "RO002/P1 出现 RLOS 告警，部分业务中断，请查询关联设备并协助排查。"
                        + (
                            "请另外查阅线路故障排查中整站业务中断与多波通道误码的区分，以及光功率正常仍不能成帧时的检查原则。"
                            if args.knowledge_gap
                            else ""
                        )
                    )
                    await page.get_by_role("button", name="开始诊断").click()
                    # New browser page has no prior session pointer.
                    await page.wait_for_function("localStorage.getItem('netops-session') !== null")
                    session_id = await page.evaluate("localStorage.getItem('netops-session')")
                    sessions_response = await client.get("/api/sessions")
                    sessions_response.raise_for_status()
                    selected = next(s for s in sessions_response.json() if s["id"] == session_id)
                    run_id = selected["run_id"]
                    trace.update(session_id=session_id, run_id=run_id)
                    view = await wait_for_boundary(client, run_id, args.timeout)
                    if view["model_mode"] != "openai":
                        raise AssertionError("Unexpected model mode")
                    trace["interrupt_reached"] = view["status"] == "WAITING_HUMAN"
                    if index == 0 and (args.partial_feedback or not args.no_restart):
                        assert trace["interrupt_reached"], (
                            "First case must exercise requested human/restart acceptance"
                        )
                    if trace["interrupt_reached"]:
                        pending_id = view["pending_observation"]["request_id"]
                        await page.wait_for_selector(".waiting-note")
                        await page.screenshot(path=str(output / f"{scenario}-waiting.png"), full_page=True)
                        await page.reload(wait_until="networkidle")
                        await page.wait_for_selector(".waiting-note")
                        if index == 0 and not args.no_restart:
                            await asyncio.to_thread(restart_services)
                            await page.goto(args.web_url, wait_until="networkidle")
                            await page.wait_for_selector(".waiting-note")
                            check = (await client.get(f"/api/runs/{run_id}")).json()
                            assert check["pending_observation"]["request_id"] == pending_id
                            trace["restart_verified"] = True
                    # At most three natural-language replies. Do not fabricate requested
                    # measurements beyond this fixture; further needs are a failed case.
                    for reply_index in range(3):
                        if view["status"] != "WAITING_HUMAN":
                            break
                        partial = args.partial_feedback and index == 0 and reply_index == 0
                        feedback_text = (
                            "我只看了网管功率，还未到现场测量ODF，目前无法确认现场读数。"
                            if partial
                            else FEEDBACK[scenario]
                            if args.legacy_feedback
                            else respond(view["pending_observation"], load_profile(scenario))["content"]
                        )
                        if not partial and args.legacy_feedback:
                            feedback_text += "；模拟现场测量时间 " + datetime.now(UTC).isoformat(
                                timespec="seconds"
                            )
                        trace["operator_feedback"].append(
                            {
                                "request_id": view["pending_observation"]["request_id"],
                                "content": feedback_text,
                            }
                        )
                        await page.locator("#message").fill(feedback_text)
                        await page.get_by_role("button", name="提交现场反馈").click()
                        # Wait for the accepted message transaction to leave this interrupt.
                        for _ in range(100):
                            check = (await client.get(f"/api/runs/{run_id}")).json()
                            current = check.get("pending_observation")
                            if (
                                not current
                                or current["request_id"] != view["pending_observation"]["request_id"]
                            ):
                                break
                            await asyncio.sleep(0.2)
                        view = await wait_for_boundary(client, run_id, args.timeout)
                        if partial:
                            assert view["status"] == "WAITING_HUMAN", (
                                "Incomplete field feedback must be clarified, not finalized"
                            )
                            trace["partial_feedback_clarified"] = True
                        if view["status"] == "WAITING_HUMAN":
                            await page.wait_for_selector(".waiting-note")
                    assert view["status"] == "SUCCEEDED", "No completed report within feedback limit"
                    assert view["report"]["outcome"] == "SUSPECTED", (
                        "Evidence-insufficient outcome retained as failure"
                    )
                    completed_events = await all_events(client, run_id)
                    assert not any(e["kind"] == "model_unavailable" for e in completed_events), (
                        "Provider failure is not a passed real-model experiment"
                    )
                    assert any(
                        e["kind"] == "decision" and e["payload"].get("action", {}).get("kind") == "FINALIZE"
                        for e in completed_events
                    ), "A domain-rule report without model FINALIZE is not a passed experiment"
                    await page.reload(wait_until="networkidle")
                    await page.wait_for_selector(".report-card")
                    await page.screenshot(path=str(output / f"{scenario}-report.png"), full_page=True)
                    assert not js_errors, "Browser JavaScript errors"
                    trace["status"] = "ENGINEERING_FLOW_PASSED"
                except Exception as exc:
                    trace["failure"] = type(exc).__name__ + ": " + str(exc)[:500]
                finally:
                    if trace["run_id"]:
                        trace["final_view"] = (await client.get(f"/api/runs/{trace['run_id']}")).json()
                        trace["messages"] = (
                            await client.get(f"/api/sessions/{trace['session_id']}/messages")
                        ).json()
                        trace["events"] = await all_events(client, trace["run_id"])
                    (output / f"{scenario}.json").write_text(json.dumps(trace, ensure_ascii=False, indent=2))
                    results.append(
                        {"scenario": scenario, "status": trace["status"], "run_id": trace["run_id"]}
                    )
                    print(json.dumps(results[-1], ensure_ascii=False), flush=True)
                    await page.close()
                    if any(e["kind"] == "model_unavailable" for e in trace.get("events", [])):
                        print("Provider unavailable; remaining scenarios NOT RUN.", flush=True)
                        break
            await browser.close()
        (output / "summary.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))
        print(f"Traces: {output}")
        if any(r["status"] != "ENGINEERING_FLOW_PASSED" for r in results):
            raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=["all", *catalog()], default="all")
    parser.add_argument(
        "--legacy-feedback",
        action="store_true",
        help="仅复现旧固定反馈协议；默认使用按请求返回的 Operator Simulator",
    )
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--no-restart", action="store_true")
    parser.add_argument(
        "--knowledge-gap",
        action="store_true",
        help="增加自然语言知识问题，验证 Agent 主动检索的集成；不代表未提示检索意图的效果",
    )
    parser.add_argument(
        "--partial-feedback", action="store_true", help="首场景先提交不完整反馈，验证继续澄清"
    )
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--web-url", default="http://127.0.0.1:5173")
    asyncio.run(main(parser.parse_args()))
