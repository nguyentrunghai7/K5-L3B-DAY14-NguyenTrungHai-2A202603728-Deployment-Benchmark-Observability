"""Probe the public service; credentials stay in environment and are never saved."""
import json
import os
from pathlib import Path
from datetime import datetime, timezone
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://day14-production-agent-imou.onrender.com"


def main():
    checks = []
    cases = [("health", "/health", None, {}, 200), ("ready", "/ready", None, {}, 200),
             ("ask_without_key", "/ask", {"question": "Hello"}, {}, 401)]
    key = os.getenv("AGENT_API_KEY")
    if key:
        cases.append(("ask_with_key", "/ask", {"question": "Hello"}, {"X-API-Key": key}, 200))
    for name, path, body, headers, expected in cases:
        req = urllib.request.Request(BASE + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json", **headers})
        try:
            response = urllib.request.urlopen(req, timeout=120)
        except urllib.error.HTTPError as error:
            response = error
        checks.append({"name": name, "method": req.get_method(), "path": path,
            "status": response.code, "expected": expected,
            "passed": response.code == expected, "body": json.loads(response.read())})
    result = {"url": BASE, "checked_at_utc": datetime.now(timezone.utc).isoformat(),
              "checks": checks, "authenticated_check_pending": not bool(key)}
    destination = ROOT / "evidence/part3/public-http.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for check in checks:
        print(f"{check['name']}: HTTP {check['status']} {'PASS' if check['passed'] else 'FAIL'}")
    if not key:
        print("Authenticated check pending: set AGENT_API_KEY in your local terminal.")
    raise SystemExit(0 if all(c["passed"] for c in checks) else 1)


if __name__ == "__main__":
    main()
