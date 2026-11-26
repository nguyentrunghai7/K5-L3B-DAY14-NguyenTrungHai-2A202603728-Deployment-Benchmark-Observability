"""Run local lab examples in WSL; save real HTTP evidence without credentials."""

import concurrent.futures
import contextlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence" / "parts-1-2-4-5"
OUT.mkdir(parents=True, exist_ok=True)


def request(port, path, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=data,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        response = urllib.request.urlopen(req, timeout=30)
    except urllib.error.HTTPError as error:
        response = error
    raw = response.read().decode()
    try:
        body = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        body = raw
    return {"status": response.code, "headers": dict(response.headers), "body": body}


@contextlib.contextmanager
def server(folder, port, extra=None):
    # A separate port avoids interrupting the student's existing terminal server.
    log = tempfile.TemporaryFile(mode="w+")
    env = {**os.environ, "PORT": str(port), **(extra or {})}
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "app:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    if folder in (
        "01-localhost-vs-production/production",
        "05-scaling-reliability/develop",
    ):
        command = [sys.executable, "app.py"]
    process = subprocess.Popen(
        command, cwd=ROOT / folder, env=env, stdout=log, stderr=log
    )
    try:
        for _ in range(100):
            if process.poll() is not None:
                log.seek(0)
                raise RuntimeError(log.read())
            try:
                request(port, "/")
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Server startup timed out")
        yield process, log
    finally:
        if process.poll() is None:
            process.send_signal(signal.SIGTERM)
            process.wait(timeout=35)
        log.close()


def save(name, data):
    (OUT / name).write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def curl_capture(port, headers=None):
    command = [
        "curl",
        "-sS",
        "-i",
        "-X",
        "POST",
        f"http://127.0.0.1:{port}/ask",
        "-H",
        "Content-Type: application/json",
        "-d",
        '{"question":"Hello"}',
    ]
    for key, value in (headers or {}).items():
        command.extend(["-H", f"{key}: {value}"])
    return subprocess.check_output(command, text=True)


def main():
    results = {
        "python": sys.version,
        "os_name": os.name,
        "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    with server("01-localhost-vs-production/develop", 18101) as (_, log):
        results["part1_develop"] = request(18101, "/ask?question=Hello", {})
        results["part1_develop_health"] = request(18101, "/health")
    with server(
        "01-localhost-vs-production/production",
        18102,
        {"ENVIRONMENT": "development", "DEBUG": "false"},
    ):
        results["part1_production"] = {
            p: request(18102, p) for p in ("/health", "/ready")
        }
        results["part1_production"]["/ask"] = request(
            18102, "/ask", {"question": "Hello"}
        )
    key = os.urandom(24).hex()
    with server("04-api-gateway/develop", 18104, {"AGENT_API_KEY": key}):
        results["part4_api_key"] = {
            "missing": request(18104, "/ask", {"question": "Hello"}),
            "wrong": request(
                18104, "/ask", {"question": "Hello"}, {"X-API-Key": "invalid"}
            ),
            "valid": request(18104, "/ask", {"question": "Hello"}, {"X-API-Key": key}),
        }
        (OUT / "part4-curl-401.txt").write_text(curl_capture(18104), encoding="utf-8")
        (OUT / "part4-curl-200.txt").write_text(
            curl_capture(18104, {"X-API-Key": key}), encoding="utf-8"
        )
    with server(
        "04-api-gateway/production", 18105, {"JWT_SECRET": os.urandom(32).hex()}
    ):
        token = request(
            18105, "/auth/token", {"username": "student", "password": "demo123"}
        )
        results["part4_login"] = {
            "status": token["status"],
            "token_type": token["body"]["token_type"],
            "access_token": "[REDACTED]",
        }
        headers = {"Authorization": "Bearer " + token["body"]["access_token"]}
        results["part4_jwt_missing"] = request(18105, "/ask", {"question": "Hello"})
        results["part4_rate_limit"] = [
            request(18105, "/ask", {"question": f"Test {i}"}, headers)
            for i in range(1, 21)
        ]
        assert [r["status"] for r in results["part4_rate_limit"]] == [200] * 10 + [
            429
        ] * 10
        (OUT / "part4-curl-429.txt").write_text(
            curl_capture(18105, headers), encoding="utf-8"
        )
    cost_check = """
import json
from cost_guard import CostGuard
from fastapi import HTTPException
g = CostGuard()
r = g.record_usage("verification", 1000, 1000)
assert abs(r.total_cost_usd - 0.00075) < 1e-9
statuses = {}
for name, guard in (("user_budget", CostGuard(daily_budget_usd=0)), ("global_budget", CostGuard(global_daily_budget_usd=0))):
    try:
        guard.check_budget("verification")
    except HTTPException as error:
        statuses[name] = error.status_code
assert statuses == {"user_budget": 402, "global_budget": 503}
print(json.dumps({"cost_for_1000_input_1000_output_usd": r.total_cost_usd, **statuses}))
"""
    results["part4_cost_guard"] = json.loads(
        subprocess.check_output(
            [sys.executable, "-c", cost_check],
            cwd=ROOT / "04-api-gateway/production",
            text=True,
        )
    )
    with server("05-scaling-reliability/develop", 18106) as (process, log):
        results["part5_health"] = request(18106, "/health")
        results["part5_ready"] = request(18106, "/ready")
        with concurrent.futures.ThreadPoolExecutor() as pool:
            pending = pool.submit(request, 18106, "/ask?question=Long%20task", {})
            time.sleep(0.05)
            was_in_flight = not pending.done()
            process.send_signal(signal.SIGTERM)
            results["part5_shutdown_request"] = pending.result()
            process.wait(timeout=35)
        results["part5_shutdown"] = {
            "request_pending_at_sigterm": was_in_flight,
            "exit_code": process.returncode,
        }
        log.seek(0)
        (OUT / "part5-shutdown.log").write_text(log.read(), encoding="utf-8")
    save("local-http.json", results)
    assert results["part1_develop"]["status"] == 200
    assert all(r["status"] == 200 for r in results["part1_production"].values())
    assert results["part4_api_key"]["missing"]["status"] == 401
    assert results["part4_api_key"]["valid"]["status"] == 200
    assert results["part5_shutdown_request"]["status"] == 200
    print("Local HTTP checks passed; evidence saved to", OUT)


if __name__ == "__main__":
    main()
