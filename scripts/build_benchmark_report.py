"""Build the hand-in report exclusively from measured JSON/CSV evidence."""

import csv
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "evidence/part7"


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def query_value(snapshot, name):
    results = snapshot[name]["data"]["result"]
    return float(results[0]["value"][1]) if results else None


def main():
    docker_info = json.loads(subprocess.check_output(["docker", "info", "--format", "{{json .}}"], text=True))
    environment = {key: docker_info[key] for key in ("NCPU", "MemTotal", "ServerVersion", "OperatingSystem", "Architecture")}
    (E / "environment.json").write_text(json.dumps(environment, indent=2), encoding="utf-8")
    lines = [
        "# Benchmark & Observability Report — Day 14",
        "",
        "**Họ tên:** Nguyen Trung Hai",
        "**Ngày chạy:** 26/11/2026 (GMT+7)",
        "**Môi trường:** Windows + Ubuntu WSL2 + Docker Desktop; Python local 3.14.4, Python container 3.11. Agent production giới hạn 0.5 CPU / 256 MB mỗi instance. Thông tin Docker VM ở `evidence/part7/environment.json`.",
        "",
        "Các số liệu dưới đây được tổng hợp từ JSON/CSV thật. Mock LLM mô phỏng latency, lỗi, token và chi phí; đây không phải số đo hoặc hóa đơn của nhà cung cấp LLM thật. Các test dùng chung laptop với stack Docker đang build/khởi động nên có nhiễu tài nguyên; không xem một lượt 300 request là kết luận capacity production.",
        "",
        "## 1. SLO của agent",
        "",
        "| SLI | SLO | Lý do |",
        "|---|---|---|",
        "| p95 latency /ask local | ≤ 500 ms | Mục tiêu thực hành trong load_test.py |",
        "| Error rate local | ≤ 2% | Tương thích ngưỡng kiểm tra của script, vẫn phản ánh mock error mặc định 1% |",
        "| Accuracy golden dataset | ≥ 85%, không regression | Quality gate CI; mục tiêu sửa KB tại lab là 100% |",
        "",
        "Các alert production dùng ngưỡng riêng của bài: error >5% trong 1 phút; p95 >1 giây trong 2 phút; instance down 30 giây; cost burn >2 USD/giờ trong 2 phút. Không đổi ngưỡng để ép kết quả PASS.",
        "",
        "## 2. Benchmark hiệu năng — develop",
        "",
        "### 2.1 Concurrency vs latency",
        "",
        "300 request cho mỗi hàng, v2 đã sửa KB, MOCK_ERROR_RATE=0.01 và MOCK_SLOW_RATE=0.03 mặc định.",
        "",
        "| Concurrency | RPS | p50 ms | p95 ms | p99 ms | Error rate | SLO |",
        "|---:|---:|---:|---:|---:|---:|---|",
    ]
    for c in (1, 10, 50, 100):
        d = read(f"reports/load_v2_c{c}.json")
        l = d["latency_ms"]
        lines.append(
            f"| {c} | {d['rps']} | {l['p50']} | {l['p95']} | {l['p99']} | {d['error_rate']:.2%} | {'PASS' if d['slo']['passed'] else 'FAIL'} |"
        )
    lines += [
        "",
        "RPS không tăng tuyến tính: concurrency là số request đồng thời, không phải CPU hoặc số instance. Đến mức cao, contention và hàng đợi làm latency tăng; các mức concurrency chạy nối tiếp trong môi trường có tác vụ Docker nền nên không thể quy mọi thay đổi cho một biến. Kết quả FAIL được giữ nguyên trong JSON.",
        "",
        "### 2.2 Tail latency",
        "",
        "Mỗi hàng 300 request, concurrency 20; restart agent với MOCK_SLOW_RATE tương ứng, giữ error rate mặc định 1%.",
        "",
        "| MOCK_SLOW_RATE | avg ms | p95 ms | p99 ms |",
        "|---:|---:|---:|---:|",
    ]
    for slow in ("0", "0.03", "0.1"):
        d = read(f"reports/load_v2_slow_{slow}.json")["latency_ms"]
        lines.append(f"| {slow} | {d['avg']} | {d['p95']} | {d['p99']} |")
    lines += [
        "",
        "Ở tỷ lệ slow nhỏ, p99 nhạy với request chậm hơn average; khi slow gần 10%, p95 cũng rơi vào nhóm chậm. Average trộn nhiều request nhanh với một ít request chậm nên che trải nghiệm nhóm đuôi. SLO nên dùng percentile kèm error rate. Percentile trong load_test.py chỉ tính request thành công; lỗi được báo riêng, không coi số latency thấp là hệ thống khỏe khi error rate cao.",
        "",
        "### 2.3 Exercise 7.1 — Metrics",
        "",
        "Counter: `http_requests_total`; Gauge: `agent_in_flight_requests`; Histogram: `http_request_duration_seconds`. Đã thêm Histogram `agent_question_length_chars` với bucket 20,50,100,200,500,1000,2000 và observe độ dài trước retrieval/LLM. Output `/metrics` thật ở `evidence/part7/develop-metrics.txt`.",
        "",
        "Dùng route template và `unmatched` giúp giới hạn số label. Nếu dùng URL tùy ý mà bot quét, hàng nghìn URL tạo hàng nghìn chuỗi thời gian; histogram nhân số bucket làm RAM/storage tăng mạnh. Không đặt question, trace_id hoặc độ dài chính xác làm label.",
        "",
        "## 3. Benchmark chất lượng",
        "",
        "Eval v1/v2 ban đầu dùng MOCK_ERROR_RATE=0 để tách chất lượng khỏi lỗi upstream ngẫu nhiên; latency/tail khác giữ mặc định. Baseline được ghi trước khi sửa KNOWLEDGE_BASE. Sau sửa, restart v2 rồi eval với min-accuracy=1.0 và baseline v2 ban đầu.",
        "",
        "| Chỉ số | v1 | v2 ban đầu | v2 sửa KB |",
        "|---|---:|---:|---:|",
    ]
    evals = [
        read("reports/" + n)
        for n in ("eval_v1.json", "eval_v2.json", "eval_v2_fixed.json")
    ]
    for name, key in (
        ("Accuracy", "accuracy"),
        ("Số câu đúng", "passed"),
        ("Avg tokens/câu", "avg_tokens"),
        ("Tổng cost USD", "total_cost_usd"),
        ("Cost/câu đúng USD", "cost_per_correct_usd"),
    ):
        vals = [f"{d[key]:.2%}" if key == "accuracy" else str(d[key]) for d in evals]
        lines.append(f"| {name} | " + " | ".join(vals) + " |")
    lines.append(
        "| Quality gate của lần chạy | "
        + " | ".join("PASS" if d["quality_gate"]["passed"] else "FAIL" for d in evals)
        + " |"
    )
    lines += [
        "",
        "Baseline v1/v2 dùng ngưỡng mặc định script là 80%; CI dùng 85%, lần sửa cuối dùng 100%. Không thay nội dung golden dataset.",
        "",
        "| ID ban đầu sai | Keywords thiếu | Cách sửa |",
        "|---|---|---|",
    ]
    for r in evals[1]["results"]:
        if not r["passed"]:
            lines.append(
                f"| {r['id']} | {', '.join(r.get('missing_keywords', []))} | Thêm tài liệu HPA hoặc JWT tương ứng vào KNOWLEDGE_BASE ở cả develop/production |"
            )
    lines += [
        "",
        "v2 dùng retrieval nên prompt dài và tốn token hơn v1, đổi lại accuracy tăng. Cost/câu đúng tính cả chi phí những câu sai nên phản ánh hiệu quả chất lượng tốt hơn cost/câu đơn thuần. Latency p95 của eval chỉ có 23 mẫu, chịu ảnh hưởng slow ngẫu nhiên, không dùng một lần eval để khẳng định sửa KB làm latency tốt hơn.",
        "",
        "CI ở `.github/workflows/eval.yml` khởi động v2, chờ ready và chạy eval min-accuracy 85%. Exit code 1 làm job fail. Muốn thực sự chặn merge cần bật branch protection/required check trên GitHub; đợt này chưa thay thiết lập repo.",
        "",
        "## 4. Observability production",
        "",
        "### 4.1 Dashboard và câu hỏi Exercise 7.4",
        "",
        "![Grafana đang có tải](screenshots/grafana-dashboard.png)",
        "",
    ]
    snapshot = read("evidence/part7/prometheus-queries.json")
    lines += [
        f"Snapshot Prometheus cuối thí nghiệm chaos: avg **{query_value(snapshot, 'avg_ms'):.1f} ms**, p95 **{query_value(snapshot, 'p95_ms'):.1f} ms**. Đây là cửa sổ 1 phút và percentile xấp xỉ từ histogram, khác percentile client-side/CSV. Snapshot này chụp sau Grafana baseline nên không yêu cầu hai hình có cùng con số.",
        "",
        "Khoảng cách avg/p95 cho thấy tail latency. Golden Signals gồm traffic, latency, errors và saturation (in-flight). Request rate theo instance ở snapshot:",
        "",
        "| Instance | Requests/s |",
        "|---|---:|",
    ]
    for row in snapshot["rps_by_instance"]["data"]["result"]:
        lines.append(f"| {row['metric']['instance']} | {float(row['value'][1]):.2f} |")
    lines += [
        "",
        "Nginx chia traffic trên các instance được DNS resolve; không bảo đảm RPS bằng nhau tuyệt đối khi request duration, keepalive và thời điểm scrape khác nhau. Có thể dùng bảng trên cùng panel Grafana để đánh giá mức phân phối.",
        "",
        f"Input tokens/s **{query_value(snapshot, 'input_tokens_s'):.2f}**, output tokens/s **{query_value(snapshot, 'output_tokens_s'):.2f}**: input gồm system prompt, tài liệu retrieve và câu hỏi, còn output là câu trả lời ngắn. Panel Tokens/s đang stack các series: đường output ở trên là độ cao tích lũy, không phải output riêng lớn hơn input. `GET http://localhost:8080/metrics` trả 404 do Nginx chặn endpoint vận hành; Prometheus scrape trực tiếp agent:8000 trong network nội bộ (output curl ở `evidence/part7/public-metrics.txt`).",
        "",
        "### 4.2 Alerts và chaos",
        "",
        "`promtool test rules` đã SUCCESS; xem `evidence/part7/promtool.txt`. Thí nghiệm A tăng error rate, B tăng slow rate trong khi giữ lỗi A để cùng quan sát hai alert. Không rút ngắn `for` hoặc đổi rule.",
        "",
        "| Thí nghiệm | Thay đổi | Alert firing | Thời gian từ áp dụng cấu hình đến firing |",
        "|---|---|---|---:|",
    ]
    ex = read("evidence/part7/chaos-experiments.json")
    lines += [
        f"| A | MOCK_ERROR_RATE=0.2, slow=0.03 | AgentHighErrorRate | {ex['A']['firing_after_s']} s |",
        f"| B | giữ error=0.2, tăng MOCK_SLOW_RATE=0.3 | AgentHighLatencyP95; error vẫn firing | {ex['B']['firing_after_s']} s |",
        "",
        "Độ phân giải quan sát 5 giây; thời gian bao gồm scrape, cửa sổ rate và thời gian `for`. Panel error rate phản ánh A, panel latency p95 phản ánh B. C/D không chạy trong đợt này. E được phân tích: chuyển v1 vẫn có thể trả 200, latency/cost thấp nên các alert vận hành hiện tại không phát hiện chất lượng giảm; dùng eval trước deploy, canary có gán nhãn/feedback và kiểm tra chất lượng định kỳ với dữ liệu chuẩn.",
        "",
        "![Ít nhất hai alert cùng firing](screenshots/prometheus-alert-firing.png)",
        "",
        "### 4.3 Debug bằng trace",
        "",
    ]
    summary = read("evidence/part7/trace-summary.json")
    log_lines = (E / "production-agent.log").read_text(encoding="utf-8").splitlines()
    for kind in ("slow", "error"):
        s = summary[kind]
        lines += [
            f"**Trace {kind}:** `{s['trace_id']}`, tổng {s['total_ms']:.3f} ms; span LLM {s['llm_ms']:.3f} ms ({s['llm_ms']/s['total_ms']*100:.1f}% tổng thời gian). Span cha bao gồm thời gian con, không cộng duration tất cả span để tránh đếm trùng.",
            "",
            f"![Trace {kind}](screenshots/jaeger-{kind}-trace.png)",
            "",
            "```json",
        ]
        matching = []
        for line in log_lines:
            if s["trace_id"] not in line:
                continue
            try:
                parsed = json.loads(line[line.index("{") :])
                matching.append(parsed)
            except (ValueError, json.JSONDecodeError):
                pass
        assert matching, "No matching log for trace " + s["trace_id"]
        chosen = next(
            (
                x
                for x in matching
                if x.get("event") == ("llm_error" if kind == "error" else "llm_call")
            ),
            matching[0],
        )
        lines += [json.dumps(chosen, ensure_ascii=False), "```", ""]
    lines += [
        "Trace chậm nhất ở đây là trace có duration lớn nhất trong tập 100 trace gần nhất được xuất từ Jaeger, không khẳng định là trace chậm nhất trong toàn bộ lịch sử. Với trace lỗi, span LLM có error tag/status và event exception; raw span/log ở `jaeger-traces.json` và `production-agent.log`.",
        "",
        "## 5. Benchmark scaling — Locust headless",
        "",
        "Mỗi lượt 100 users, spawn rate 10 users/s, 2 phút, cùng cấu hình mặc định; `/ask` có trọng số 10 và `/health` có trọng số 1, think time 0.5–2s. Dùng `--no-deps` khi run Locust để Compose không tự đưa agent về replicas mặc định. Script xác minh đúng 1/3 instance trước và sau lượt đo. Các số dưới lấy hàng `/ask` của stats.csv, không trộn health vào latency agent.",
        "",
        "| Instance | RPS /ask | p50 ms | p95 ms | p99 ms | Failures |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    rows = []
    dest = ROOT / "benchmark-results"
    dest.mkdir(exist_ok=True)
    source = (
        ROOT / "06-lab-complete/benchmark-observability/production/benchmark-results"
    )
    for n in (1, 3):
        for path in source.glob(f"scale_{n}*.csv"):
            shutil.copy2(path, dest / path.name)
        with open(dest / f"scale_{n}_stats.csv", encoding="utf-8") as f:
            row = next(r for r in csv.DictReader(f) if r["Name"] == "/ask")
        rows.append(row)
        lines.append(
            f"| {n} | {float(row['Requests/s']):.2f} | {row['50%']} | {row['95%']} | {row['99%']} | {row['Failure Count']} |"
        )
    delta = float(rows[1]["95%"]) - float(rows[0]["95%"])
    lines += [
        "",
        f"p95 thay đổi {delta:+.1f} ms khi từ 1 lên 3 instance. Không kỳ vọng throughput tăng 3 lần: load generator cố định 100 users có think time và mock dùng async sleep nên một instance đã phục vụ đồng thời nhiều request. Slow injection phía LLM vẫn tồn tại khi thêm instance. CPU quota, tracing/logging và tài nguyên Docker chung cũng có thể giới hạn; dữ liệu này không đủ tách riêng mọi nút thắt. Failures có mock 503 mặc định nên giữ số thực tế, không sửa thành 0.",
        "",
        "## 6. Kết luận",
        "",
        "1. Percentile và error rate cần đọc cùng nhau; average riêng lẻ có thể che nhóm request chậm.",
        "2. Eval bắt được regression ngữ nghĩa mà metrics vận hành không thấy; retrieval tăng chất lượng cùng chi phí prompt.",
        "3. Metrics giúp phát hiện hiện tượng, trace tìm bước chậm/lỗi, log có cùng trace_id cung cấp ngữ cảnh cụ thể.",
        "",
        "Nếu vận hành thật: thêm budget reservation, độ dài hàng đợi/Redis latency, timeout/retry có idempotency, cảnh báo chất lượng dựa trên eval/feedback và kiểm thử theo traffic thực. Các chi phí trong bài chỉ là mô phỏng.",
        "",
        "## AI log và khả năng tái chạy",
        "",
        "AI viết code metric/KB/CI, chạy các script, thu JSON/CSV/ảnh từ hệ thống thực và tổng hợp báo cáo. Người học cần tự review, giải thích số đo và cập nhật AI log sau kiểm tra; chưa khẳng định người học đã tự chạy toàn bộ các phép thử tự động. Script tái chạy: `run_part7_local.py`, `run_part7_observability.py`, `capture_part7.py`, `build_benchmark_report.py` trong `scripts/`.",
        "",
    ]
    (ROOT / "BENCHMARK_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print("Wrote BENCHMARK_REPORT.md from measured evidence")


if __name__ == "__main__":
    main()
