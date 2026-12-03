"""Read-only browser/API regression: no diagnosis creation or model requests."""

import argparse
import asyncio
import json
import os
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

from netops.config import ROOT


async def main(args):
    output = Path("artifacts/rag")
    output.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", trust_env=False) as client:
        health = (await client.get("/api/health")).json()
        views = []
        for run_id in [args.run_id, args.historical_run_id]:
            response = await client.get("/api/runs/" + run_id)
            response.raise_for_status()
            views.append(response.json())
        async with async_playwright() as p:
            browser_env = os.environ.copy()
            libraries = ROOT / ".runtime/browser-libs/usr/lib/x86_64-linux-gnu"
            if libraries.exists():
                browser_env["LD_LIBRARY_PATH"] = str(libraries) + ":" + browser_env.get("LD_LIBRARY_PATH", "")
            browser = await p.chromium.launch(headless=True, args=["--no-sandbox"], env=browser_env)
            page = await browser.new_page(viewport={"width": 1440, "height": 1050})
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            await page.goto("http://127.0.0.1:5173", wait_until="networkidle")
            await page.evaluate('(id)=>localStorage.setItem("netops-session",id)', views[0]["session_id"])
            await page.reload(wait_until="networkidle")
            await page.get_by_text("检索知识来源", exact=False).wait_for()
            await page.get_by_text("检索知识来源", exact=False).click()
            await page.screenshot(path=str(output / "history-knowledge.png"), full_page=True)
            assert not errors
            await browser.close()
        report = {
            "status": "PASSED_READ_ONLY_UI",
            "health": health,
            "run_ids": [v["id"] for v in views],
            "statuses": [v["status"] for v in views],
            "parent_refs": len(views[0]["text_knowledge_refs"]),
            "old_report_preserved": views[1]["report"] is not None,
            "javascript_errors": errors,
        }
        (output / "history-verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--historical-run-id", required=True)
    asyncio.run(main(parser.parse_args()))
