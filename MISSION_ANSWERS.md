# Mission Answers — Day 14

Đã thực hiện Part 1–7: Part 6 PASS 12/12; Part 3 deploy Render với bốn phép thử public 200/200/401/200; Part 7 có đủ báo cáo, JSON, CSV và ảnh observability. Bài làm chờ người học nộp link repo trên LMS.

Môi trường: Ubuntu trong WSL2 trên Windows, Python 3.14.4 trong `~/.venvs/day14`, `os.name=posix`. Image Docker của các ví dụ dùng Python 3.11. Ngày chạy: 26/11/2026 (GMT+7). Bằng chứng chạy thực tế nằm trong [`evidence/parts-1-2-4-5/`](evidence/parts-1-2-4-5/).

## Part 1 — Localhost vs Production

### Exercise 1.1 — Anti-patterns

Các vị trí dưới đây thuộc `01-localhost-vs-production/develop/app.py`:

| Dòng | Vấn đề | Tác động và hướng sửa |
|---|---|---|
| 17 | API key ghi trực tiếp trong code | Secret có thể lọt vào Git; chuyển sang biến môi trường/secret manager. Key trong mẫu là giả. |
| 18 | Database URL chứa user/password hardcode | Lộ thông tin kết nối và phụ thuộc localhost; truyền cấu hình theo môi trường. |
| 21–22 | Các giá trị cấu hình cố định | Khó đổi giữa dev/staging/production; gom vào settings và đọc env. Riêng `DEBUG` được khai báo nhưng chưa được dùng để điều khiển `reload`. |
| 33–38 | Dùng `print`, đặc biệt in key ở dòng 34 | Khó lọc log và làm lộ secret; dùng logging có cấu trúc, không ghi key. |
| Sau endpoint `/ask` | Không có `/health` hoặc `/ready` | Thiếu endpoint dành cho platform kiểm tra sống/sẵn sàng; thực nghiệm `/health` trả 404. |
| 51 | Bind `localhost` | Chỉ nhận kết nối loopback trong môi trường chạy; container cần bind `0.0.0.0`. |
| 52 | Port cố định 8000 | Không dùng được port nền tảng inject; đọc `PORT` từ env. |
| 53 | `reload=True` cố định | Theo dõi file và tạo reloader không cần thiết ở production; chỉ bật khi phát triển. |

### Exercise 1.2 — Chạy develop

Lệnh tương tác:

```bash
cd 01-localhost-vs-production/develop
python app.py
# Terminal Ubuntu khác:
curl -i -X POST 'http://localhost:8000/ask?question=Hello'
```

Kết quả: HTTP 200, JSON có `answer`. Bản develop nhận query parameter, không phải JSON body. `/health` trả 404. Test tự động chạy riêng cổng 18101 bằng uvicorn CLI để tránh ngắt server đang mở của người học; response thực tế nằm ở `local-http.json`.

### Exercise 1.3 — So sánh

| Feature | Develop | Production | Vì sao quan trọng? |
|---|---|---|---|
| Config | Các giá trị hardcode | `config.py` dùng `os.getenv` | Thay cấu hình theo môi trường mà không sửa code |
| Bind/port | localhost:8000 | HOST mặc định 0.0.0.0, PORT từ env | Nhận kết nối ngoài container và tương thích cloud |
| Health check | Không có, test được 404 | `/health` trả 200 | Cung cấp liveness probe |
| Readiness | Không có | `/ready` dựa vào cờ lifecycle, test được 200 | Phân biệt process sống và sẵn sàng phục vụ |
| Logging | print, có in secret | Dùng logging và không in API key trong request | Dễ thu thập log và giảm lộ thông tin |
| Lifecycle | Không có lifespan cleanup riêng | Có lifespan startup/shutdown | Có nơi khởi tạo, giải phóng kết nối |
| Reload | Luôn bật | Phụ thuộc DEBUG, thử với false | Tránh reloader ở production |
| Input `/ask` | Query `question` | JSON body `question`, thiếu trả 422 | Cần gọi đúng hợp đồng của mỗi bản |

Production được chạy bằng `ENVIRONMENT=development DEBUG=false PORT=18102 python app.py`. Các endpoint `/health`, `/ready`, `POST /ask` đều trả 200, xem `local-http.json`. Tên thư mục production không đồng nghĩa biến `ENVIRONMENT` bắt buộc phải đặt production trong bài thử này.

Lưu ý khi đọc code mẫu: formatter ghép chuỗi và `json.dumps` lồng trong message chưa bảo đảm mọi dòng là JSON hợp lệ khi có dấu nháy. Readiness chỉ dùng cờ startup, chưa ping Redis. Không dùng riêng tên/comment “production” làm bằng chứng mọi yêu cầu production đã đạt. Uvicorn có xử lý shutdown mặc định; lifespan cung cấp phần cleanup của ứng dụng.

## Part 2 — Docker

### Exercise 2.1 — Đọc Dockerfile

1. Base image là `python:3.11`: môi trường nền gồm Python và các thư viện hệ thống.
2. `WORKDIR /app` đặt thư mục làm việc trong image/container. Các lệnh sau như `RUN`, đích tương đối của `COPY`, và `CMD` dùng thư mục này.
3. Copy `requirements.txt` và cài dependencies trước khi copy source giúp dùng lại cache khi chỉ source thay đổi. Đổi requirements sẽ làm bước cài dependencies chạy lại.
4. `CMD` cung cấp lệnh/đối số mặc định, có thể thay khi `docker run IMAGE ...`. `ENTRYPOINT` đặt executable chính; với exec form, đối số sau image thường được nối vào ENTRYPOINT. Có thể thay ENTRYPOINT bằng `--entrypoint`. Ví dụ này dùng `CMD ["python", "app.py"]`.

### Exercise 2.2–2.3 — Build, chạy và so sánh

Build từ gốc repo vì đường dẫn COPY tính từ build context:

```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker build -f 02-docker/production/Dockerfile -t my-agent:advanced .
docker images my-agent
```

Số đo và response thực tế: `part2-images.json`, `part2-docker-images.txt`. 

### Số đo image thực tế

| Image | docker images | Size từ docker image inspect (byte) |
|---|---:|---:|
| my-agent:develop | 1.67 GB | 1667783930 |
| my-agent:advanced | 240 MB | 239815596 |

Giảm **85.62%**, tính bằng (1 - Size_advanced / Size_develop) × 100 trên số byte từ cùng một lệnh inspect để tránh sai số làm tròn. Số hiển thị của Docker có thể khác dung lượng vật lý tăng trên ổ đĩa do layer dùng chung và cache build.

Develop được kiểm tra ở cổng 18120; advanced ở 18121. `/health` và `POST /ask` phải trả 200. Develop nhận query, advanced nhận JSON. Script dừng và xóa hai container thử sau khi chạy.

Builder của bản advanced cài gcc, libpq-dev và dependencies Python trên base slim. Runtime cũng dùng slim nhưng chỉ copy packages và source cần chạy, không mang theo compiler của builder. Vì vậy image cuối nhỏ hơn; không phải mọi multi-stage build đều tự động nhỏ nếu vẫn copy build tools vào runtime. Runtime chạy user `appuser`, có HEALTHCHECK và hai worker uvicorn.

`EXPOSE` là mô tả cổng; `-p HOST:CONTAINER` mới publish cổng. HEALTHCHECK đánh dấu healthy/unhealthy; Docker Engine không tự restart chỉ vì unhealthy.

### Exercise 2.4 — Compose stack

```text
Client → localhost:80 → Nginx → agent:8000
                                  │
                  cấu hình kết nối tới Redis:6379 / Qdrant:6333
```

Compose khai báo 4 service: nginx, agent, redis, qdrant trên bridge network `internal`. Redis và Qdrant có named volumes. Agent chờ hai dependency healthy. Nginx publish cổng 80 và 443, nhưng cấu hình hiện tại chỉ listen HTTP 80, chưa cấu hình TLS. Agent mẫu chưa thực sự dùng Redis/Qdrant để xử lý `/ask`; sơ đồ biểu diễn wiring của stack, không khẳng định có truy vấn database trong request.

```bash
cd 02-docker/production
touch .env.local
docker compose -p k5-day14-docker up -d --build
curl -i http://localhost/health
curl -i -X POST http://localhost/ask -H 'Content-Type: application/json' -d '{"question":"Explain microservices"}'
docker compose -p k5-day14-docker down
```

`.env.local` để trống vì dùng mock LLM và được Git ignore. Không ghi secret vào Compose. Kết quả qua Nginx và danh sách service nằm trong `part2-compose.json`.

## Part 3 — Cloud Deployment

### Exercise 3.1/3.2 — Render và so sánh nền tảng

Chọn Render làm nền tảng chính. Cấu hình sẵn ở `render.yaml` gốc repo và `06-lab-complete/render.yaml`: Docker web service lấy code trong `06-lab-complete`, healthCheckPath /health, AGENT_API_KEY được generateValue, REDIS_URL lấy connectionString từ service Key Value cùng Blueprint. Trạng thái và checklist triển khai ở [DEPLOYMENT.md](DEPLOYMENT.md).

**URL public:** https://day14-production-agent-imou.onrender.com — deploy từ commit `929176d`, kiểm tra tại 26/11/2026 23:19:49 GMT+7: `/health` 200, `/ready` 200, `/ask` thiếu key 401, `/ask` key đúng 200. Bằng chứng: `evidence/part3/public-http.json` và `screenshots/dashboard.png`, `running.png`, `test.png`. Key được người học nhập riêng trong Ubuntu và unset sau phép thử.

| Nội dung | railway.toml | render.yaml |
|---|---|---|
| Định dạng | TOML, chia section build/deploy | YAML, danh sách service và envVars |
| Build | builder DOCKERFILE, Dockerfile tương đối với root service | runtime docker, rootDir, dockerfilePath, dockerContext |
| Health | healthcheckPath /health | healthCheckPath /health |
| Secret | Đặt qua dashboard/CLI environment, không ghi trong TOML | generateValue hoặc sync:false, envVars kết nối fromService |
| Redis | Tạo service Redis và nối REDIS_URL qua biến môi trường | Blueprint khai báo web + keyvalue, fromService connectionString |

Hai file đều mô tả cách build/chạy cùng image và cấu hình health; Render Blueprint thể hiện rõ quan hệ nhiều service, còn file Railway hiện tại tập trung deployment của một service. Không cần deploy thêm Railway để làm mục so sánh.

### Exercise 3.3 — Cloud Run CI/CD (đọc cấu hình)

1. Cloud Build cài requirements và pytest rồi chạy tests trước bước build.
2. Khi test thành công, Docker build image với hai tag COMMIT_SHA và latest, tận dụng cache image trước.
3. Pipeline push các tag lên registry rồi gcloud deploy image theo COMMIT_SHA lên Cloud Run vùng asia-southeast1; secret lấy từ Secret Manager.
4. service.yaml mô tả giới hạn min/max instance, concurrency 80, CPU/RAM, timeout 60s cùng startup/readiness và liveness probes.
5. Đây là phân tích file mẫu; chưa tạo tài khoản GCP hoặc chạy pipeline. Trigger push main cần cấu hình ở Cloud Build, không tự tồn tại chỉ nhờ comment trong YAML.

## Part 4 — API Security

### Exercise 4.1 — API key

`verify_api_key` trong `develop/app.py` lấy `X-API-Key` bằng `APIKeyHeader(auto_error=False)` và được gọi qua `Depends`. Test thực tế:

| Trường hợp | HTTP |
|---|---:|
| Thiếu key | 401 |
| Key sai | 403 |
| Key đúng | 200 |

403 khi key sai là hành vi code Part 4 hiện tại; không nhầm với hợp đồng Part 6 yêu cầu thiếu/sai key đều 401. Đổi key bằng cách cập nhật biến `AGENT_API_KEY` và restart/redeploy để tiến trình đọc giá trị mới. Nếu có nhiều instance cần cập nhật đồng bộ; hệ thống thực có thể hỗ trợ thời gian chuyển tiếp giữa hai key.

### Exercise 4.2 — JWT

Đăng nhập `POST /auth/token` bằng tài khoản demo `student` / `demo123`, nhận JWT rồi gửi `Authorization: Bearer <token>` khi gọi `/ask`. Không dùng endpoint `/token` của hướng dẫn cũ. Server ký HS256; token chứa `sub`, `role`, `iat`, `exp` và hết hạn sau 60 phút. Chữ ký giúp xác minh tính toàn vẹn, payload JWT không được mã hóa mặc định. Thiếu token trả 401; code hiện tại trả 403 cho token không hợp lệ.

Test dùng JWT_SECRET ngẫu nhiên trong env; token không lưu vào repo. `local-http.json` chỉ giữ trạng thái đăng nhập và token đã che.

### Exercise 4.3 — Rate limit

Code giữ deque timestamp cho mỗi user, xóa timestamp cũ ngoài cửa sổ 60 giây rồi đếm: đây là sliding window log, dù docstring gọi là sliding window counter. User được 10 request/60 giây; admin được 100, không miễn giới hạn hoàn toàn. Giới hạn admin do lựa chọn limiter theo role phía server, client không tự đổi role được.

Chạy 20 request liên tiếp với JWT student mới: 10 request đầu 200, 10 request sau 429. Response 429 có `Retry-After` và các header X-RateLimit. Limiter mẫu lưu RAM nên restart mất bộ đếm, nhiều worker/instance không dùng chung; production cần Redis.

Output thực từ `curl -i` (đối số credential không được ghi vào file):

```text
HTTP/1.1 401 Unauthorized
date: Thu, 26 Nov 2026 09:49:38 GMT
server: uvicorn
content-length: 67
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
```

```text
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 09:49:38 GMT
server: uvicorn
content-length: 122
content-type: application/json

{"question":"Hello","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

```text
HTTP/1.1 429 Too Many Requests
date: Thu, 26 Nov 2026 09:49:41 GMT
server: uvicorn
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795686641
retry-after: 59
content-length: 98
content-type: application/json
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

### Exercise 4.4 — Cost guard

Rate limit bảo vệ tốc độ gọi; cost guard bảo vệ tổng tiền. Một request dài có thể tốn nhiều tiền dù tần suất thấp nên cần cả hai.

Code mẫu `CostGuard` hiện tại giới hạn $1/ngày/user và $10/ngày toàn cục, cảnh báo tại 80%, tính phí theo số token input/output, ghi usage sau khi gọi mock LLM. Vượt budget user trả 402; vượt tổng trả 503. Đây là tiền mô phỏng theo hệ số trong code, không phải giá API đã xác minh hoặc hóa đơn thực tế.

Đã kiểm tra trực tiếp class: 1000 input token + 1000 output token có chi phí mô phỏng 0.00075 USD; instance budget user bằng 0 chặn bằng 402, instance global budget bằng 0 chặn bằng 503. Kết quả ở `part4_cost_guard` trong `local-http.json`; đây là kiểm tra logic class, không phải phép đo hóa đơn API.

Thiết kế cho biến thể đề $10/tháng/user: dùng Redis key `budget:{user_id}:{YYYY-MM}` theo thời gian UTC. Kiểm tra `current + estimated_cost <= 10`; nếu đủ thì dự trữ chi phí bằng INCRBYFLOAT và đặt expiry, nếu không trả false/chặn request. Dùng Lua hoặc transaction có retry để bước kiểm tra và cộng là atomic, tránh nhiều worker cùng vượt ngân sách. Đổi tháng tạo key mới; TTL dọn key cũ. Sau phản hồi đối soát estimated cost với chi phí thực, hoàn khoản dự trữ khi gọi lỗi. Không reset bộ đếm trong RAM của từng instance. Theo CP3 K5, phần này nộp giải thích; không thay toàn bộ code mẫu sang monthly Redis trong phạm vi đợt này.

Giới hạn code mẫu: state nằm RAM, kiểm tra trước nhưng ghi chi phí sau nên có thể vượt ngưỡng bởi request hiện tại; global counter chưa reset ngày dù có biến `_global_today`; field response `budget_remaining_usd` ở `/ask` đang gán tổng tiền đã dùng. Không dùng field này để kết luận ngân sách còn lại. Part 6 cần triển khai state Redis theo hợp đồng riêng.

## Part 5 — Scaling & Reliability

### Exercise 5.1 — Health / readiness

Liveness trả lời process còn phản hồi không; readiness quyết định có nên nhận traffic. Mất Redis nên làm `/ready` trả 503 mà không nhất thiết làm liveness thất bại, tránh restart loop khi dependency đang hỏng.

Bản develop đã có hai endpoint, không cần viết lại theo CP4 K5. Test thực tế `/health` và `/ready` trả 200. Readiness develop kiểm tra cờ lifecycle; readiness bản Redis ping Redis khi USE_REDIS=true. Nếu Redis không có lúc import, production mẫu có fallback RAM; fallback đó không phù hợp khi cần stateless nhiều instance.

### Exercise 5.2 — Graceful shutdown

Chạy develop bằng `PORT=18106 python app.py`, gửi `/ask?question=Long%20task`, rồi gửi SIGTERM trong lúc request còn pending. Request vẫn trả 200; lifespan ghi shutdown complete. Exit code và trạng thái pending tại thời điểm signal nằm ở `local-http.json`; log ở `part5-shutdown.log`.

Uvicorn quản lý việc dừng nhận và chờ request. SIGKILL không cho cleanup, vì vậy không dùng SIGKILL để chứng minh graceful shutdown. Với app mẫu có custom signal handler, ưu tiên entrypoint `python app.py` như hướng dẫn; thứ tự import/đăng ký handler khi dùng CLI khác có thể thay đổi hành vi.

### Exercise 5.3 — Stateless

RAM của mỗi worker/instance độc lập. Lưu history trong dict khiến request đến instance khác không có lịch sử. Bản production dùng Redis `session:{session_id}` với TTL 3600 giây, mọi instance đọc/ghi cùng state. Lịch sử giới hạn 20 message. Read-modify-write hiện chưa atomic nên test tuần tự không chứng minh an toàn khi nhiều request đồng thời sửa cùng session.

### Exercise 5.4–5.5 — Load balancing và history

```bash
cd 05-scaling-reliability/production
touch .env.local
docker compose -p k5-day14-scaling up -d --build --scale agent=3
python test_stateless.py
docker compose -p k5-day14-scaling down
```

Luồng: client → localhost:8080 → Nginx → 3 agent:8000 → Redis. API là `POST /chat`, không phải `/ask`. Nginx dùng upstream được Docker DNS phân giải; header `X-Served-By` và body `served_by` giúp quan sát instance xử lý.

Script gốc gửi 5 câu trong cùng session, đọc lại 10 message; script không tự kill instance. Output nguyên bản nằm ở `part5-test-stateless.txt`.

Kiểm tra bổ sung trong `scripts/verify_docker_parts_2_5.py`: gửi 10 lượt liên tiếp, xác minh storage=redis và thấy đủ 3 instance; history có 20 message. Dừng một container agent, gửi tiếp 3 request cùng session qua Nginx; kiểm tra đều 200 và còn câu `Request 10` trong history. Vì giới hạn 20 message, các message cũ nhất được bỏ theo thiết kế, không kết luận history tăng vô hạn. Khởi động lại container đã dừng sau thử nghiệm; dữ liệu chi tiết ở `part5-scaling.json`.

Lần thử failover đầu bị client timeout do Nginx chờ kết nối tới IP container đã dừng. Đã sửa `05-scaling-reliability/production/nginx.conf`: thêm `proxy_connect_timeout 2s` để chuyển sang upstream khác sớm hơn. `nginx -t` hợp lệ; sau reload, chạy lại toàn bộ script Docker đã PASS, gồm 3 request sau khi dừng agent. Không bật retry POST sau khi request đã được gửi; thao tác có side effect trong production vẫn cần idempotency và thiết kế retry phù hợp. Cấu hình Compose còn cảnh báo thuộc tính `version` đã obsolete, không ảnh hưởng bài thử.

## Part 6 — Production-ready agent

Đã hoàn thiện các TODO trong app/, Dockerfile, Compose, .dockerignore, .env.example và cấu hình cloud. Không sửa check_production_ready.py. Script đầy đủ chạy trong WSL2, có Docker build/run, hai worker, Redis, auth, rate limit qua restart, budget, Redis down và graceful shutdown: **PASS 12/12, 43/43 checks**. Output nguyên bản: [production-ready.txt](evidence/part6/production-ready.txt).

- Auth thiếu/sai key đều 401; so sánh constant-time, cấu hình key rỗng không mở truy cập.
- Sliding window Redis bằng Lua atomic và Redis TIME, state không ở RAM của từng worker.
- Budget theo ngày UTC, INCRBYFLOAT trong Redis; có giới hạn reservation đã nêu trong DEPLOYMENT.md.
- /health độc lập Redis; /ready trả 503 nếu Redis không ping được. Lỗi Redis khi ask trả 503, không lộ stack trace.
- Log là JSON hợp lệ; Uvicorn quản lý SIGTERM, lifespan đóng pool Redis khi shutdown.
- Docker multi-stage/slim/non-root/HEALTHCHECK, CMD exec uvicorn đọc PORT, hai worker. Image được script đo dưới 500 MB.
- Tiêu chí Public URL ready xác minh config, không chứng minh đã có URL public. Phần deploy thật đã kiểm chứng riêng bằng bốn phép thử public trong Part 3.

### Output script chấm Part 6

```text
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
```

## Part 7 — Benchmark & Observability

Xem [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md), reports/, benchmark-results/, screenshots/ và evidence/part7/. Đã thêm Histogram độ dài câu hỏi, bổ sung KB HPA/JWT, tạo CI quality gate. Eval baseline v2 21/23; sau sửa đạt 23/23 và không regression. Mọi số đo lấy từ lần chạy thật, giữ cả kết quả vi phạm SLO.

## AI log

- Yêu cầu: giải thích lab, hỗ trợ cài WSL2/Docker, hướng dẫn chạy Part 1 và tự động thực hiện Part 1, 2, 4, 5 để người học review trước khi push main.
- AI đã đọc code/tài liệu K5, soạn câu trả lời, tạo hai script tái chạy, thực hiện HTTP/Docker/Compose và lưu bằng chứng thật. Token và key thử được sinh ngẫu nhiên, không lưu giá trị thật vào repo. Không sửa script chấm Part 6 hay golden dataset.
- Người học đã tự cài WSL/Ubuntu, Docker, sửa quyền nhóm Docker, chạy hello-world; tự chạy develop và production Part 1, kiểm tra `/ask`, `/health`, `/ready` trả 200.
- Phần tự động do AI thực hiện cần người học đọc diff và bằng chứng, giải thích lại các kết quả trước khi commit/push. Chưa ghi nhận người học đã tự review hay sửa các thay đổi tự động này.

### AI log bổ sung — Part 3, 6, 7

- Yêu cầu: hoàn thành các phần còn lại, chọn Render cho deployment; vẫn giữ yêu cầu người học review trước khi push main.
- AI triển khai app Part 6, tạo Blueprint Docker + Redis, chạy script chấm gốc; thêm metric, sửa KB từ kết quả missing_keywords mà không đổi golden dataset; viết quality gate CI và script benchmark/chaos/chụp ảnh/tổng hợp báo cáo.
- Các JSON, CSV, log và ảnh observability được thu từ hệ thống thật. AI không tự tạo URL public hay ảnh cloud để thay phần chưa deploy.
- Môi trường điều khiển UI tích hợp bị lỗi khởi tạo; ảnh dashboard local được chụp bằng Chrome headless riêng qua Playwright, không dùng profile đăng nhập người học.
- Người học cần review code, số đo, ảnh và giải thích lại; chưa ghi nhận đã tự sửa/tự kiểm tra phần tự động mới. Không commit/push hoặc tạo tài nguyên cloud từ tài khoản khi chưa có quyền truy cập phù hợp.

### AI log cuối — hoàn thiện deployment và bài nộp

- Người học đã trực tiếp đăng nhập Render, tạo Blueprint thành công, lấy AGENT_API_KEY và chạy script kiểm tra cloud trong Ubuntu; output 200/200/401/200 đều PASS, sau đó unset key. AI không nhận hoặc lưu key.
- Người học yêu cầu hoàn thiện báo cáo và push main. AI đối chiếu JSON thực, lưu ảnh Blueprint người học cung cấp, chụp trang API Docs cloud và ảnh report HTTP được tạo từ JSON. Ảnh report được ghi rõ nguồn, không trình bày như ảnh terminal.
- AI cập nhật báo cáo, audit đủ artifacts và thực hiện commit/push theo ủy quyền. Người học vẫn cần hiểu và giải thích được code/số đo khi được hỏi; việc nộp LMS do người học thực hiện.
