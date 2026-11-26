"""Run real Locust benchmarks and staged fault experiments on the lab stack."""

import json
import os
from pathlib import Path
import subprocess
import time
import urllib.parse
import urllib.request
from collect_part7_evidence import collect

ROOT = Path(__file__).resolve().parents[1]
PROD = ROOT / "06-lab-complete/benchmark-observability/production"
OUT = ROOT / "evidence/part7"
OUT.mkdir(parents=True, exist_ok=True)
PREFIX = ["docker", "compose", "-p", "k5-day14-observability"]


def compose(*args, env=None):
    result = subprocess.run(
        [*PREFIX, *args],
        cwd=PROD,
        env={**os.environ, **(env or {})},
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if result.returncode:
        raise RuntimeError(result.stdout)
    return result.stdout


def get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.load(r)


def save(name, data):
    (OUT / name).write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def phase(name):
    save(
        "phase.json",
        {"phase": name, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
    )
    print(name, flush=True)


def load(name, users=100, duration="2m"):
    log = open(OUT / f"locust-{name}.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            *PREFIX,
            "run",
            "--rm",
            "--no-deps",
            "locust",
            "-f",
            "/mnt/locust/locustfile.py",
            "--host",
            "http://nginx",
            "--headless",
            "-u",
            str(users),
            "-r",
            "10" if users == 100 else "5",
            "-t",
            duration,
            "--csv",
            f"/mnt/results/{name}",
        ],
        cwd=PROD,
        stdout=log,
        stderr=log,
    )
    return proc, log


def wait_load(name):
    phase(name)
    expected = 1 if name == "scale_1" else 3
    assert len(compose("ps", "-q", "agent").split()) == expected
    proc, log = load(name)
    while proc.poll() is None:
        time.sleep(5)
    log.close()
    assert proc.returncode in (0, 1), proc.returncode
    assert len(compose("ps", "-q", "agent").split()) == expected
    print(
        f"{name} completed: exit={proc.returncode} (mock errors may fail requests)",
        flush=True,
    )


def main():
    phase("build")
    (OUT / "compose-start.log").write_text(
        compose("up", "-d", "--build", "--scale", "agent=1"), encoding="utf-8"
    )
    for _ in range(60):
        try:
            if get("http://localhost:8080/health")["status"] == "ok":
                break
        except Exception:
            pass
        time.sleep(1)
    test = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{PROD}/prometheus:/p",
            "--entrypoint",
            "promtool",
            "prom/prometheus:v3.16.0",
            "test",
            "rules",
            "/p/alert_rules_test.yml",
        ],
        text=True,
        capture_output=True,
    )
    (OUT / "promtool.txt").write_text(test.stdout + test.stderr, encoding="utf-8")
    assert test.returncode == 0
    wait_load("scale_1")
    compose("up", "-d", "--scale", "agent=3")
    time.sleep(
        15
    )  # DNS discovery and initial metrics scrape, outside measured interval.
    wait_load("scale_3")
    baseline_queries = {
        "avg_ms": 'sum(rate(http_request_duration_seconds_sum{route="/ask"}[1m])) / sum(rate(http_request_duration_seconds_count{route="/ask"}[1m])) * 1000',
        "p95_ms": 'histogram_quantile(0.95,sum by(le)(rate(http_request_duration_seconds_bucket{route="/ask"}[1m]))) * 1000',
        "rps_by_instance": 'sum by(instance)(rate(http_requests_total{route="/ask"}[1m]))',
        "input_tokens_s": 'sum(rate(llm_tokens_total{type="input"}[1m]))',
        "output_tokens_s": 'sum(rate(llm_tokens_total{type="output"}[1m]))',
    }
    save(
        "prometheus-baseline.json",
        {
            name: get(
                "http://localhost:9090/api/v1/query?query=" + urllib.parse.quote(q)
            )
            for name, q in baseline_queries.items()
        },
    )
    # Exercise A: errors only. Exercise B adds slow requests while A remains active,
    # allowing the required screenshot to show both alerts firing together.
    faults = {"MOCK_ERROR_RATE": "0.2", "MOCK_SLOW_RATE": "0.03"}
    compose("up", "-d", "--scale", "agent=3", env=faults)
    start_a = time.time()
    phase("chaos_errors")
    proc, log = load("chaos", 30, "8m")
    records = []
    experiment = {"A": {"changes": faults.copy(), "started_unix": start_a}}
    start_b = None
    try:
        deadline = time.time() + 480
        while time.time() < deadline:
            alerts = get("http://localhost:9090/api/v1/alerts")
            records.append({"unix": time.time(), "alerts": alerts["data"]["alerts"]})
            firing = {
                a["labels"]["alertname"]
                for a in alerts["data"]["alerts"]
                if a["state"] == "firing"
            }
            if "AgentHighErrorRate" in firing and start_b is None:
                experiment["A"]["firing_after_s"] = round(time.time() - start_a, 1)
                faults["MOCK_SLOW_RATE"] = "0.3"
                compose("up", "-d", "--scale", "agent=3", env=faults)
                start_b = time.time()
                experiment["B"] = {"changes": faults.copy(), "started_unix": start_b}
                phase("chaos_errors_and_slow")
            if {
                "AgentHighErrorRate",
                "AgentHighLatencyP95",
            } <= firing and start_b is not None:
                experiment["B"]["firing_after_s"] = round(time.time() - start_b, 1)
                save("alerts-firing.json", alerts)
                save("chaos-experiments.json", experiment)
                save("alerts-timeline.json", records)
                phase("alerts_firing")
                break
            save("alerts-timeline.json", records)
            time.sleep(5)
        else:
            save("chaos-experiments.json", experiment)
            raise RuntimeError("Required alerts did not both fire before deadline")
        collect()
        phase("capturing")
        # Keep traffic during screenshot capture; the caller will stop the stack.
        proc.wait(timeout=510)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=20)
        log.close()
    phase("complete")


if __name__ == "__main__":
    main()
