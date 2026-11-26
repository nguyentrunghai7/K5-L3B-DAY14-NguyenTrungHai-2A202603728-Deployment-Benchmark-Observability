"""Export Jaeger v3 search results and original individual trace JSON."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence/part7"


def get(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.load(response)


def save(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def collect():
    now = datetime.now(timezone.utc)
    query = urllib.parse.urlencode({
        "query.service_name": "observable-agent", "query.search_depth": 100,
        "query.start_time_min": (now - timedelta(hours=1)).isoformat(),
        "query.start_time_max": now.isoformat(),
    })
    raw = get("http://localhost:16686/api/v3/traces?" + query)
    save("jaeger-v3-traces.json", raw)
    ids = {span["traceId"] for resource in raw["result"]["resourceSpans"]
           for scope in resource.get("scopeSpans", []) for span in scope.get("spans", [])}
    traces = []
    for trace_id in sorted(ids):
        traces.extend(get("http://localhost:16686/api/traces/" + trace_id)["data"])
    save("jaeger-traces.json", {"data": traces})
    logs = subprocess.check_output(["docker", "compose", "-p", "k5-day14-observability", "logs", "--no-color", "agent"],
        cwd=ROOT / "06-lab-complete/benchmark-observability/production", text=True)
    (OUT / "production-agent.log").write_text(logs, encoding="utf-8")
    queries = {
        "avg_ms": 'sum(rate(http_request_duration_seconds_sum{route="/ask"}[1m])) / sum(rate(http_request_duration_seconds_count{route="/ask"}[1m])) * 1000',
        "p95_ms": 'histogram_quantile(0.95,sum by(le)(rate(http_request_duration_seconds_bucket{route="/ask"}[1m]))) * 1000',
        "rps_by_instance": 'sum by(instance)(rate(http_requests_total{route="/ask"}[1m]))',
        "input_tokens_s": 'sum(rate(llm_tokens_total{type="input"}[1m]))',
        "output_tokens_s": 'sum(rate(llm_tokens_total{type="output"}[1m]))',
    }
    save("prometheus-queries.json", {name: get("http://localhost:9090/api/v1/query?query=" + urllib.parse.quote(q)) for name, q in queries.items()})
    print(f"Collected {len(traces)} original Jaeger traces")


if __name__ == "__main__":
    collect()
