"""Capture live cloud API docs and an explicitly labelled measured HTTP report."""
import html
import json
from pathlib import Path
import time
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://day14-production-agent-imou.onrender.com"


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            headless=True,
        )
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        page.goto(BASE + "/docs", wait_until="networkidle", timeout=120000)
        page.get_by_text("Production AI Agent", exact=False).first.wait_for(timeout=30000)
        page.screenshot(path=str(ROOT / "screenshots/running.png"), full_page=True)
        print("Captured live cloud /docs as running.png", flush=True)
        deadline = time.time() + 900
        while time.time() < deadline:
            report = json.loads((ROOT / "evidence/part3/public-http.json").read_text(encoding="utf-8"))
            if not report["authenticated_check_pending"]:
                break
            time.sleep(3)
        else:
            raise TimeoutError("Authenticated evidence is still pending")
        rows = "".join(
            "<tr><td>" + html.escape(item["name"]) + "</td><td>" + html.escape(item["method"] + " " + item["path"]) +
            "</td><td>" + str(item["status"]) + "</td><td>" + ("PASS" if item["passed"] else "FAIL") + "</td></tr>"
            for item in report["checks"]
        )
        document = '''<!doctype html><meta charset="utf-8"><title>Public API verification</title>
<style>body{font:20px system-ui;max-width:1200px;margin:70px auto;color:#182536;background:#f5f7fb}
table{border-collapse:collapse;background:white;width:100%;margin:32px 0}td,th{padding:18px;border:1px solid #ccd5df;text-align:left}
pre{background:white;padding:24px;font-size:15px;white-space:pre-wrap;border:1px solid #ccd5df}h1{font-size:36px}</style>
<h1>Day 14 — Public API verification</h1><p>Measured HTTP results from evidence/part3/public-http.json</p>'''
        document += "<p>Target: " + html.escape(report["url"]) + "</p><p>Checked (UTC): " + html.escape(report["checked_at_utc"]) + "</p>"
        document += "<table><tr><th>Check</th><th>Request</th><th>Actual HTTP</th><th>Result</th></tr>" + rows + "</table>"
        document += "<p>Credentials are not included in this report. This is a verification report, not a Render dashboard or terminal screenshot.</p>"
        document += "<pre>" + html.escape(json.dumps(report, ensure_ascii=False, indent=2)) + "</pre>"
        path = ROOT / "evidence/part3/public-test-report.html"
        path.write_text(document, encoding="utf-8")
        page.goto(path.as_uri())
        page.screenshot(path=str(ROOT / "screenshots/test.png"), full_page=True)
        browser.close()
        print("Captured measured HTTP verification report as test.png", flush=True)


if __name__ == "__main__":
    main()
