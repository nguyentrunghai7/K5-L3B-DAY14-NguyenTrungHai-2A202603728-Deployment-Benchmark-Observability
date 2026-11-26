# Benchmark & Observability Report — Day 14

**Họ tên:** Nguyen Trung Hai
**Ngày chạy:** 26/11/2026 (GMT+7)
**Môi trường:** Windows + Ubuntu WSL2 + Docker Desktop; Python local 3.14.4, Python container 3.11. Agent production giới hạn 0.5 CPU / 256 MB mỗi instance. Thông tin Docker VM ở `evidence/part7/environment.json`.

Các số liệu dưới đây được tổng hợp từ JSON/CSV thật. Mock LLM mô phỏng latency, lỗi, token và chi phí; đây không phải số đo hoặc hóa đơn của nhà cung cấp LLM thật. Các test dùng chung laptop với stack Docker đang build/khởi động nên có nhiễu tài nguyên; không xem một lượt 300 request là kết luận capacity production.

## 1. SLO của agent

| SLI | SLO | Lý do |
|---|---|---|
| p95 latency /ask local | ≤ 500 ms | Mục tiêu thực hành trong load_test.py |
| Error rate local | ≤ 2% | Tương thích ngưỡng kiểm tra của script, vẫn phản ánh mock error mặc định 1% |
| Accuracy golden dataset | ≥ 85%, không regression | Quality gate CI; mục tiêu sửa KB tại lab là 100% |

Các alert production dùng ngưỡng riêng của bài: error >5% trong 1 phút; p95 >1 giây trong 2 phút; instance down 30 giây; cost burn >2 USD/giờ trong 2 phút. Không đổi ngưỡng để ép kết quả PASS.

## 2. Benchmark hiệu năng — develop

### 2.1 Concurrency vs latency

300 request cho mỗi hàng, v2 đã sửa KB, MOCK_ERROR_RATE=0.01 và MOCK_SLOW_RATE=0.03 mặc định.

| Concurrency | RPS | p50 ms | p95 ms | p99 ms | Error rate | SLO |
|---:|---:|---:|---:|---:|---:|---|
| 1 | 4.38 | 193.7 | 228.2 | 1704.6 | 0.33% | PASS |
| 10 | 34.79 | 197.7 | 322.9 | 1716.5 | 0.67% | PASS |
| 50 | 91.11 | 288.2 | 377.6 | 1764.3 | 0.67% | PASS |
| 100 | 50.81 | 619.5 | 3887.9 | 4346.3 | 1.00% | FAIL |

RPS không tăng tuyến tính: concurrency là số request đồng thời, không phải CPU hoặc số instance. Đến mức cao, contention và hàng đợi làm latency tăng; các mức concurrency chạy nối tiếp trong môi trường có tác vụ Docker nền nên không thể quy mọi thay đổi cho một biến. Kết quả FAIL được giữ nguyên trong JSON.

### 2.2 Tail latency

Mỗi hàng 300 request, concurrency 20; restart agent với MOCK_SLOW_RATE tương ứng, giữ error rate mặc định 1%.

| MOCK_SLOW_RATE | avg ms | p95 ms | p99 ms |
|---:|---:|---:|---:|
| 0 | 244.9 | 432.4 | 566.3 |
| 0.03 | 244.8 | 289.5 | 1701.4 |
| 0.1 | 319.2 | 1698.3 | 1733.9 |

Ở tỷ lệ slow nhỏ, p99 nhạy với request chậm hơn average; khi slow gần 10%, p95 cũng rơi vào nhóm chậm. Average trộn nhiều request nhanh với một ít request chậm nên che trải nghiệm nhóm đuôi. SLO nên dùng percentile kèm error rate. Percentile trong load_test.py chỉ tính request thành công; lỗi được báo riêng, không coi số latency thấp là hệ thống khỏe khi error rate cao.

### 2.3 Exercise 7.1 — Metrics

Counter: `http_requests_total`; Gauge: `agent_in_flight_requests`; Histogram: `http_request_duration_seconds`. Đã thêm Histogram `agent_question_length_chars` với bucket 20,50,100,200,500,1000,2000 và observe độ dài trước retrieval/LLM. Output `/metrics` thật ở `evidence/part7/develop-metrics.txt`.

Dùng route template và `unmatched` giúp giới hạn số label. Nếu dùng URL tùy ý mà bot quét, hàng nghìn URL tạo hàng nghìn chuỗi thời gian; histogram nhân số bucket làm RAM/storage tăng mạnh. Không đặt question, trace_id hoặc độ dài chính xác làm label.

## 3. Benchmark chất lượng

Eval v1/v2 ban đầu dùng MOCK_ERROR_RATE=0 để tách chất lượng khỏi lỗi upstream ngẫu nhiên; latency/tail khác giữ mặc định. Baseline được ghi trước khi sửa KNOWLEDGE_BASE. Sau sửa, restart v2 rồi eval với min-accuracy=1.0 và baseline v2 ban đầu.

| Chỉ số | v1 | v2 ban đầu | v2 sửa KB |
|---|---:|---:|---:|
| Accuracy | 4.35% | 91.30% | 100.00% |
| Số câu đúng | 1 | 21 | 23 |
| Avg tokens/câu | 56.8 | 108.8 | 113.7 |
| Tổng cost USD | 0.0004 | 0.000758 | 0.00079 |
| Cost/câu đúng USD | 0.00039975 | 3.607e-05 | 3.436e-05 |
| Quality gate của lần chạy | FAIL | PASS | PASS |

Baseline v1/v2 dùng ngưỡng mặc định script là 80%; CI dùng 85%, lần sửa cuối dùng 100%. Không thay nội dung golden dataset.

| ID ban đầu sai | Keywords thiếu | Cách sửa |
|---|---|---|
| security-02 | token, hết hạn, chữ ký | Thêm tài liệu HPA hoặc JWT tương ứng vào KNOWLEDGE_BASE ở cả develop/production |
| scaling-03 | cpu, memory, custom metrics | Thêm tài liệu HPA hoặc JWT tương ứng vào KNOWLEDGE_BASE ở cả develop/production |

v2 dùng retrieval nên prompt dài và tốn token hơn v1, đổi lại accuracy tăng. Cost/câu đúng tính cả chi phí những câu sai nên phản ánh hiệu quả chất lượng tốt hơn cost/câu đơn thuần. Latency p95 của eval chỉ có 23 mẫu, chịu ảnh hưởng slow ngẫu nhiên, không dùng một lần eval để khẳng định sửa KB làm latency tốt hơn.

CI ở `.github/workflows/eval.yml` khởi động v2, chờ ready và chạy eval min-accuracy 85%. Exit code 1 làm job fail. Muốn thực sự chặn merge cần bật branch protection/required check trên GitHub; đợt này chưa thay thiết lập repo.

## 4. Observability production

### 4.1 Dashboard và câu hỏi Exercise 7.4

![Grafana đang có tải](screenshots/grafana-dashboard.png)

Snapshot Prometheus cuối thí nghiệm chaos: avg **590.6 ms**, p95 **1898.0 ms**. Đây là cửa sổ 1 phút và percentile xấp xỉ từ histogram, khác percentile client-side/CSV. Snapshot này chụp sau Grafana baseline nên không yêu cầu hai hình có cùng con số.

Khoảng cách avg/p95 cho thấy tail latency. Golden Signals gồm traffic, latency, errors và saturation (in-flight). Request rate theo instance ở snapshot:

| Instance | Requests/s |
|---|---:|
| 172.18.0.3:8000 | 5.07 |
| 172.18.0.8:8000 | 4.84 |
| 172.18.0.9:8000 | 4.93 |

Nginx chia traffic trên các instance được DNS resolve; không bảo đảm RPS bằng nhau tuyệt đối khi request duration, keepalive và thời điểm scrape khác nhau. Có thể dùng bảng trên cùng panel Grafana để đánh giá mức phân phối.

Input tokens/s **891.29**, output tokens/s **462.31**: input gồm system prompt, tài liệu retrieve và câu hỏi, còn output là câu trả lời ngắn. Panel Tokens/s đang stack các series: đường output ở trên là độ cao tích lũy, không phải output riêng lớn hơn input. `GET http://localhost:8080/metrics` trả 404 do Nginx chặn endpoint vận hành; Prometheus scrape trực tiếp agent:8000 trong network nội bộ (output curl ở `evidence/part7/public-metrics.txt`).

### 4.2 Alerts và chaos

`promtool test rules` đã SUCCESS; xem `evidence/part7/promtool.txt`. Thí nghiệm A tăng error rate, B tăng slow rate trong khi giữ lỗi A để cùng quan sát hai alert. Không rút ngắn `for` hoặc đổi rule.

| Thí nghiệm | Thay đổi | Alert firing | Thời gian từ áp dụng cấu hình đến firing |
|---|---|---|---:|
| A | MOCK_ERROR_RATE=0.2, slow=0.03 | AgentHighErrorRate | 95.3 s |
| B | giữ error=0.2, tăng MOCK_SLOW_RATE=0.3 | AgentHighLatencyP95; error vẫn firing | 140.3 s |

Độ phân giải quan sát 5 giây; thời gian bao gồm scrape, cửa sổ rate và thời gian `for`. Panel error rate phản ánh A, panel latency p95 phản ánh B. C/D không chạy trong đợt này. E được phân tích: chuyển v1 vẫn có thể trả 200, latency/cost thấp nên các alert vận hành hiện tại không phát hiện chất lượng giảm; dùng eval trước deploy, canary có gán nhãn/feedback và kiểm tra chất lượng định kỳ với dữ liệu chuẩn.

![Ít nhất hai alert cùng firing](screenshots/prometheus-alert-firing.png)

### 4.3 Debug bằng trace

**Trace slow:** `bfe11dcf6a0fd638f371a615f44865cb`, tổng 1762.156 ms; span LLM 1682.300 ms (95.5% tổng thời gian). Span cha bao gồm thời gian con, không cộng duration tất cả span để tránh đếm trùng.

![Trace slow](screenshots/jaeger-slow-trace.png)

```json
{"ts": "2026-11-26T10:14:07.207791+00:00", "level": "INFO", "service": "observable-agent", "instance": "5a5b1c6c2575", "event": "llm_call", "trace_id": "bfe11dcf6a0fd638f371a615f44865cb", "span_id": "28d20300723c1293", "request_id": "ca9c00e23466", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 83, "output_tokens": 44, "cost_usd": 3.9e-05, "llm_ms": 1682.3}
```

**Trace error:** `150d2803b7cdb61b1a9e926f399ba0da`, tổng 104.262 ms; span LLM 80.507 ms (77.2% tổng thời gian). Span cha bao gồm thời gian con, không cộng duration tất cả span để tránh đếm trùng.

![Trace error](screenshots/jaeger-error-trace.png)

```json
{"ts": "2026-11-26T10:14:02.676767+00:00", "level": "INFO", "service": "observable-agent", "instance": "5a5b1c6c2575", "event": "llm_error", "trace_id": "150d2803b7cdb61b1a9e926f399ba0da", "span_id": "deaa53bafeb5897b", "request_id": "1784798b3f1c", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

Trace chậm nhất ở đây là trace có duration lớn nhất trong tập 100 trace gần nhất được xuất từ Jaeger, không khẳng định là trace chậm nhất trong toàn bộ lịch sử. Với trace lỗi, span LLM có error tag/status và event exception; raw span/log ở `jaeger-traces.json` và `production-agent.log`.

## 5. Benchmark scaling — Locust headless

Mỗi lượt 100 users, spawn rate 10 users/s, 2 phút, cùng cấu hình mặc định; `/ask` có trọng số 10 và `/health` có trọng số 1, think time 0.5–2s. Dùng `--no-deps` khi run Locust để Compose không tự đưa agent về replicas mặc định. Script xác minh đúng 1/3 instance trước và sau lượt đo. Các số dưới lấy hàng `/ask` của stats.csv, không trộn health vào latency agent.

| Instance | RPS /ask | p50 ms | p95 ms | p99 ms | Failures |
|---:|---:|---:|---:|---:|---:|
| 1 | 56.79 | 210 | 830 | 1700 | 61 |
| 3 | 60.05 | 200 | 280 | 1700 | 78 |

p95 thay đổi -550.0 ms khi từ 1 lên 3 instance. Không kỳ vọng throughput tăng 3 lần: load generator cố định 100 users có think time và mock dùng async sleep nên một instance đã phục vụ đồng thời nhiều request. Slow injection phía LLM vẫn tồn tại khi thêm instance. CPU quota, tracing/logging và tài nguyên Docker chung cũng có thể giới hạn; dữ liệu này không đủ tách riêng mọi nút thắt. Failures có mock 503 mặc định nên giữ số thực tế, không sửa thành 0.

## 6. Kết luận

1. Percentile và error rate cần đọc cùng nhau; average riêng lẻ có thể che nhóm request chậm.
2. Eval bắt được regression ngữ nghĩa mà metrics vận hành không thấy; retrieval tăng chất lượng cùng chi phí prompt.
3. Metrics giúp phát hiện hiện tượng, trace tìm bước chậm/lỗi, log có cùng trace_id cung cấp ngữ cảnh cụ thể.

Nếu vận hành thật: thêm budget reservation, độ dài hàng đợi/Redis latency, timeout/retry có idempotency, cảnh báo chất lượng dựa trên eval/feedback và kiểm thử theo traffic thực. Các chi phí trong bài chỉ là mô phỏng.

## AI log và khả năng tái chạy

AI viết code metric/KB/CI, chạy các script, thu JSON/CSV/ảnh từ hệ thống thực và tổng hợp báo cáo. Người học cần tự review, giải thích số đo và cập nhật AI log sau kiểm tra; chưa khẳng định người học đã tự chạy toàn bộ các phép thử tự động. Script tái chạy: `run_part7_local.py`, `run_part7_observability.py`, `capture_part7.py`, `build_benchmark_report.py` trong `scripts/`.
