"""Reproduce local benchmark/eval on real HTTP endpoints; no invented numbers."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DEVELOP = ROOT / "06-lab-complete/benchmark-observability/develop"
REPORTS = ROOT / "reports"
EVIDENCE = ROOT / "evidence/part7"
REPORTS.mkdir(exist_ok=True)
EVIDENCE.mkdir(parents=True, exist_ok=True)


@contextmanager
def agent(version, port, **env):
    log = open(EVIDENCE / f"local-{version}-{port}.log", "a", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "app.py"],
        cwd=DEVELOP,
        env={**os.environ, "AGENT_VERSION": version, "PORT": str(port), **env},
        stdout=log,
        stderr=log,
    )
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(
                    f"http://localhost:{port}/ready", timeout=1
                ).close()
                break
            except OSError:
                if proc.poll() is not None:
                    raise RuntimeError("Agent failed; see log")
                time.sleep(0.1)
        else:
            raise RuntimeError("Startup timeout")
        yield
    finally:
        proc.terminate()
        proc.wait(timeout=20)
        log.close()


def run(script, name, *args):
    command = [sys.executable, script, *args, "--out", str(REPORTS / name)]
    result = subprocess.run(
        command,
        cwd=DEVELOP,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    (EVIDENCE / (name + ".log")).write_text(result.stdout, encoding="utf-8")
    if result.returncode not in (0, 1) or not (REPORTS / name).exists():
        raise RuntimeError(result.stdout)
    print(f"{name}: exit={result.returncode}", flush=True)
    return result.returncode


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["baseline", "fixed", "load"])
    stage = parser.parse_args().stage
    if stage == "baseline":
        if any((REPORTS / name).exists() for name in ("eval_v1.json", "eval_v2.json")):
            raise FileExistsError("Original baseline reports already exist; preserve them. Current KB is fixed, so rerunning is not the original pre-fix baseline.")
        with agent("v1", 8001, MOCK_ERROR_RATE="0"), agent(
            "v2", 8002, MOCK_ERROR_RATE="0"
        ):
            run("eval/run_eval.py", "eval_v1.json", "--url", "http://localhost:8001")
            run(
                "eval/run_eval.py",
                "eval_v2.json",
                "--url",
                "http://localhost:8002",
                "--baseline",
                str(REPORTS / "eval_v1.json"),
            )
    elif stage == "fixed":
        with agent("v2", 8002, MOCK_ERROR_RATE="0"):
            code = run(
                "eval/run_eval.py",
                "eval_v2_fixed.json",
                "--url",
                "http://localhost:8002",
                "--min-accuracy",
                "1.0",
                "--baseline",
                str(REPORTS / "eval_v2.json"),
            )
            assert code == 0
    else:
        with agent("v2", 8002):
            for concurrency in (1, 10, 50, 100):
                run(
                    "load_test.py",
                    f"load_v2_c{concurrency}.json",
                    "--url",
                    "http://localhost:8002",
                    "--requests",
                    "300",
                    "--concurrency",
                    str(concurrency),
                )
            metrics = (
                urllib.request.urlopen("http://localhost:8002/metrics").read().decode()
            )
            (EVIDENCE / "develop-metrics.txt").write_text(metrics, encoding="utf-8")
        for slow in ("0", "0.03", "0.1"):
            with agent("v2", 8002, MOCK_SLOW_RATE=slow):
                run(
                    "load_test.py",
                    f"load_v2_slow_{slow}.json",
                    "--url",
                    "http://localhost:8002",
                    "--requests",
                    "300",
                    "--concurrency",
                    "20",
                )


if __name__ == "__main__":
    main()
