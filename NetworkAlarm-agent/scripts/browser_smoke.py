"""Actual browser acceptance: UI -> API -> Worker -> interrupt -> process restart -> same Run."""

import asyncio
import json
import os
import subprocess

import httpx
from playwright.async_api import async_playwright

from netops.config import ROOT


async def wait_for_status(client, run_id, expected):
    for _ in range(100):
        response = await client.get(f"/api/runs/{run_id}")
        response.raise_for_status()
        value = response.json()
        if value["status"] == expected:
            return value
        if value["status"] in {"FAILED", "RECOVERY_REQUIRED"}:
            raise AssertionError(value["error_code"])
        await asyncio.sleep(0.3)
    raise AssertionError(f"Run did not reach {expected}")


async def main():
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    errors = []
    async with (
        async_playwright() as playwright,
        httpx.AsyncClient(base_url="http://127.0.0.1:8000", trust_env=False) as client,
    ):
        browser_env = os.environ.copy()
        local_libraries = ROOT / ".runtime/browser-libs/usr/lib/x86_64-linux-gnu"
        if local_libraries.exists():
            browser_env["LD_LIBRARY_PATH"] = (
                str(local_libraries) + ":" + browser_env.get("LD_LIBRARY_PATH", "")
            )
        browser = await playwright.chromium.launch(args=["--no-sandbox"], env=browser_env)
        page = await browser.new_page(viewport={"width": 1536, "height": 1000}, locale="zh-CN")
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto("http://127.0.0.1:5173", wait_until="networkidle")
        await page.get_by_role("button", name="新建诊断").click()
        await page.locator("#scenario").select_option("fiber")
        await page.locator("#message").fill(
            "浏览器验收：RO002/P1 出现 RLOS 告警，部分业务中断，请查询并排查。"
        )
        await page.get_by_role("button", name="开始诊断").click()
        await page.wait_for_function("localStorage.getItem('netops-session') !== null")
        session_id = await page.evaluate("localStorage.getItem('netops-session')")
        sessions = (await client.get("/api/sessions")).json()
        selected = next(s for s in sessions if s["id"] == session_id)
        run_id = selected["run_id"]
        waiting = await wait_for_status(client, run_id, "WAITING_HUMAN")
        assert waiting["model_mode"] == "fake" and len(waiting["evidence"]) == 8
        messages_before = (await client.get(f"/api/sessions/{session_id}/messages")).json()
        await page.wait_for_selector(".waiting-note")
        await page.screenshot(path=str(artifacts / "waiting.png"), full_page=True)
        await page.reload(wait_until="networkidle")
        await page.wait_for_selector(".waiting-note")
        assert await page.locator(".tool_result").count() == 8

        def service_command(command):
            result = subprocess.run(["bash", command], cwd=ROOT, capture_output=True, text=True)
            with (ROOT / ".runtime/logs/browser-restart.log").open("a") as log:
                log.write(result.stdout + result.stderr)
            if result.returncode:
                raise RuntimeError(result.stdout + result.stderr)

        # Actual API and worker processes stop, not a mocked graph or saver.
        await asyncio.to_thread(service_command, "scripts/stop.sh")
        await asyncio.to_thread(service_command, "scripts/start.sh")
        await page.goto("http://127.0.0.1:5173", wait_until="networkidle")
        await page.wait_for_selector(".waiting-note")
        resumed_view = (await client.get(f"/api/runs/{run_id}")).json()
        assert (
            resumed_view["pending_observation"]["request_id"] == waiting["pending_observation"]["request_id"]
        )
        assert len((await client.get(f"/api/sessions/{session_id}/messages")).json()) == len(messages_before)
        await page.locator("#message").fill(
            "本端ODF接收 -48 dBm，对端ODF发送 1 dBm，连接器检查正常，OTDR 63.5 km处异常终止。"
        )
        await page.get_by_role("button", name="提交现场反馈").click()
        completed = await wait_for_status(client, run_id, "SUCCEEDED")
        await page.wait_for_selector(".report-card")
        await page.reload(wait_until="networkidle")
        await page.wait_for_selector(".report-card")
        assert "线路光纤" in await page.locator(".report-card").inner_text()
        assert completed["id"] == run_id and completed["incident_status"] == "AWAITING_REPAIR"
        await page.screenshot(path=str(artifacts / "report.png"), full_page=True)
        assert not errors, errors
        result = {
            "session_id": session_id,
            "run_id": run_id,
            "waiting_request_id": waiting["pending_observation"]["request_id"],
            "model_mode": completed["model_mode"],
            "outcome": completed["report"]["outcome"],
            "tool_calls": 8,
            "evidence_count": len(completed["evidence"]),
            "api_worker_restart": True,
            "browser_reload": True,
            "javascript_errors": errors,
        }
        (artifacts / "browser-acceptance.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        await browser.close()


asyncio.run(main())
