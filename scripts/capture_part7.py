"""Capture real local dashboards with an isolated headless Chrome session.

Run using Windows Python with playwright installed; Chrome must already exist.
No browser profile, saved login or credentials are accessed.
"""

import json
from pathlib import Path
import time
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "screenshots"
OUT.mkdir(exist_ok=True)
EVIDENCE = ROOT / "evidence/part7"


def screenshot(page, url, name, delay=8):
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    if "localhost:3000" in url:
        page.get_by_text("mock-llm-small", exact=True).first.wait_for(state="visible", timeout=60000)
    page.wait_for_timeout(delay * 1000)
    page.screenshot(path=str(OUT / name), full_page=True)
    print(name, flush=True)


def main():
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            headless=True,
            args=["--disable-gpu"],
        )
        page = browser.new_page(
            viewport={"width": 1600, "height": 1200}, device_scale_factor=1
        )
        deadline = time.time() + 1200
        captured_dashboard = False
        while time.time() < deadline:
            try:
                phase = json.loads((EVIDENCE / "phase.json").read_text())["phase"]
            except (FileNotFoundError, json.JSONDecodeError):
                phase = ""
            if phase == "scale_3" and not captured_dashboard:
                time.sleep(35)
                screenshot(
                    page,
                    "http://localhost:3000/d/day14-agent-overview?from=now-10m&to=now&refresh=5s&kiosk",
                    "grafana-dashboard.png",
                    15,
                )
                captured_dashboard = True
            if (EVIDENCE / "jaeger-traces.json").exists() and (
                EVIDENCE / "alerts-firing.json"
            ).exists():
                break
            time.sleep(5)
        else:
            raise RuntimeError("No completed trace/alert evidence before timeout")
        if not captured_dashboard:
            screenshot(
                page,
                "http://localhost:3000/d/day14-agent-overview?from=now-15m&to=now&kiosk",
                "grafana-dashboard.png",
                15,
            )
        screenshot(
            page, "http://localhost:9090/alerts", "prometheus-alert-firing.png", 5
        )
        traces = json.loads((EVIDENCE / "jaeger-traces.json").read_text())["data"]
        slow = max(traces, key=lambda t: max(s["duration"] for s in t["spans"]))
        error = next(
            t
            for t in traces
            if any(
                any(tag["key"] == "error" and tag["value"] for tag in s.get("tags", []))
                for s in t["spans"]
            )
        )
        summaries = {}
        for name, trace in (("slow", slow), ("error", error)):
            trace_id = trace["traceID"]
            page.goto(
                f"http://localhost:16686/trace/{trace_id}",
                wait_until="domcontentloaded",
            )
            page.wait_for_timeout(5000)
            # Expand the LLM span so the error screenshot includes the exception event.
            if name == "error":
                llm = page.get_by_text("chat mock-llm-small", exact=True)
                if llm.count():
                    llm.first.click()
                    page.wait_for_timeout(1000)
                details = page.get_by_text("Details", exact=True)
                if details.count():
                    details.first.click()
                    page.wait_for_timeout(1000)
                logs = page.get_by_text("Logs", exact=False)
                if logs.count():
                    try:
                        logs.first.click(timeout=2000)
                    except Exception:
                        pass
            page.screenshot(path=str(OUT / f"jaeger-{name}-trace.png"), full_page=True)
            longest = max(trace["spans"], key=lambda s: s["duration"])
            llm_spans = [
                s for s in trace["spans"] if s["operationName"].startswith("chat ")
            ]
            summaries[name] = {
                "trace_id": trace_id,
                "total_ms": longest["duration"] / 1000,
                "llm_ms": max((s["duration"] for s in llm_spans), default=0) / 1000,
                "spans": [
                    {"name": s["operationName"], "duration_ms": s["duration"] / 1000}
                    for s in trace["spans"]
                ],
            }
            print(f"jaeger-{name}-trace.png", flush=True)
        (EVIDENCE / "trace-summary.json").write_text(
            json.dumps(summaries, indent=2), encoding="utf-8"
        )
        browser.close()


if __name__ == "__main__":
    main()
