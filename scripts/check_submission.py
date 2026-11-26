"""Audit actual hand-in artifacts; keep cloud deployment explicitly pending."""
import csv
import json
from pathlib import Path
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def main():
    checks = []
    for concurrency in (1, 10, 50, 100):
        report = read(f"reports/load_v2_c{concurrency}.json")
        assert report["total_requests"] == 300 and report["concurrency"] == concurrency
        assert sum(report["status_codes"].values()) == 300
    for slow in ("0", "0.03", "0.1"):
        report = read(f"reports/load_v2_slow_{slow}.json")
        assert report["total_requests"] == 300 and report["concurrency"] == 20
    checks.append("7 load JSON reports with 300 measured requests each")
    initial = read("reports/eval_v2.json")
    fixed = read("reports/eval_v2_fixed.json")
    assert initial["total"] == fixed["total"] == 23
    assert fixed["passed"] == 23 and fixed["quality_gate"]["passed"]
    assert not fixed["quality_gate"]["regressions"]
    checks.append("23/23 eval after KB fix; no regressions")
    assert "agent_question_length_chars_bucket" in (ROOT / "evidence/part7/develop-metrics.txt").read_text()
    for count in (1, 3):
        with open(ROOT / f"benchmark-results/scale_{count}_stats.csv", encoding="utf-8") as f:
            row = next(r for r in csv.DictReader(f) if r["Name"] == "/ask")
        assert int(row["Request Count"]) > 0 and float(row["95%"]) > 0
    checks.append("Locust CSV for 1 and 3 instances")
    alerts = read("evidence/part7/alerts-firing.json")["data"]["alerts"]
    firing = {a["labels"]["alertname"] for a in alerts if a["state"] == "firing"}
    assert {"AgentHighErrorRate", "AgentHighLatencyP95"} <= firing
    checks.append("Error and latency alerts firing together; promtool SUCCESS")
    assert "SUCCESS" in (ROOT / "evidence/part7/promtool.txt").read_text()
    for name in ("grafana-dashboard", "jaeger-slow-trace", "jaeger-error-trace", "prometheus-alert-firing"):
        data = (ROOT / f"screenshots/{name}.png").read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", data[16:24])
        assert width >= 1000 and height >= 600
    checks.append("4 PNG screenshots; visually reviewed separately")
    summary = read("evidence/part7/trace-summary.json")
    logs = (ROOT / "evidence/part7/production-agent.log").read_text(encoding="utf-8")
    for name in ("slow", "error"):
        assert summary[name]["trace_id"] in logs
    checks.append("Both selected trace IDs have matching real logs")
    assert "PASS 12/12" in (ROOT / "evidence/part6/production-ready.txt").read_text(encoding="utf-8")
    assert read("evidence/part6/render-schema-validation.json")["valid"]
    checks.append("Part 6 full checker PASS 12/12; Render schema valid")
    subprocess.run(["git", "diff", "--exit-code", "--", "06-lab-complete/check_production_ready.py",
        "06-lab-complete/benchmark-observability/develop/eval/golden_dataset.jsonl"], cwd=ROOT, check=True)
    checks.append("Protected grader and golden dataset unchanged")
    public_path = ROOT / "evidence/part3/public-http.json"
    public = json.loads(public_path.read_text(encoding="utf-8")) if public_path.exists() else {}
    observed = {c["name"]: c["status"] for c in public.get("checks", [])}
    required = {"health": 200, "ready": 200, "ask_without_key": 401, "ask_with_key": 200}
    cloud_ok = all(observed.get(name) == status for name, status in required.items())
    result = {"local_checks_passed": checks,
        "public_url": public.get("url"),
        "part3_public_deployment": "PASS: all four public HTTP checks matched" if cloud_ok else "PENDING: authenticated HTTP 200 has not been verified",
        "public_http_checks": observed,
        "cloud_screenshots_missing": [f"screenshots/{name}.png" for name in ("dashboard", "running", "test") if not (ROOT / f"screenshots/{name}.png").exists()]}
    (ROOT / "evidence/submission-audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
