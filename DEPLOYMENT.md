# Deployment — Part 3 / Part 6

## Trạng thái

Đã hoàn thiện agent Part 6 và chạy bản đầy đủ `check_production_ready.py`: **PASS 12/12, 43/43 checks**. Output nguyên bản: [`evidence/part6/production-ready.txt`](evidence/part6/production-ready.txt).

**URL public: chưa có.** Chưa tạo service trên Render hoặc kiểm chứng bốn mã HTTP trên cloud. Mục “Public URL ready” của script kiểm tra cấu hình deploy, không chứng minh đã deploy thành công.

Các thay đổi hiện ở máy local, chưa commit/push theo yêu cầu người học review trước. Render cần truy cập commit chứa code mới trên GitHub. Việc deploy còn cần người học đăng nhập tài khoản Render và cho phép repo nếu chưa liên kết.

## Cấu hình đã chuẩn bị

- `render.yaml` ở gốc repo: Blueprint dùng Docker, root directory `06-lab-complete`, HTTP health check `/health`.
- `06-lab-complete/render.yaml`: cùng nội dung, đáp ứng vị trí cấu hình trong Part 6 và có thể được chọn làm Blueprint Path thay thế.
- Cả hai file đã validate thành công bằng schema JSON chính thức của Render; xem `evidence/part6/render-schema-validation.json`.
- Blueprint khai báo web service `day14-production-agent` và Redis-compatible Key Value `day14-redis`, cùng gói free. Nếu workspace đã có một Free Key Value thì cần tái sử dụng instance đó hoặc giải quyết giới hạn trước khi tạo mới.
- `AGENT_API_KEY` được Render sinh bằng `generateValue: true`, không ghi trong Git. `REDIS_URL` lấy từ `fromService.connectionString`.
- `ENVIRONMENT=production`, `RATE_LIMIT_PER_MINUTE=10`, `DAILY_BUDGET_USD=1`. Port do Render cấp qua `PORT`, Docker CMD đọc giá trị này.

Tham chiếu đã kiểm tra: [Blueprint reference](https://render.com/docs/blueprint-spec), [free tier](https://render.com/docs/free). Free Key Value không giữ dữ liệu qua restart của chính Redis; state vẫn dùng chung giữa agent workers và còn khi chỉ restart agent. Đây là giới hạn gói lab, không phải lưu trữ bền vững cho production thật.

## Các bước còn lại trên Render

1. Review thay đổi và AI log; commit/push code theo quyết định của người học.
2. Đăng nhập Render → New → Blueprint → chọn repo bài làm → branch chứa commit mới. Chọn file `render.yaml` ở gốc.
3. Kiểm tra cả web và Key Value đều là free; tạo Blueprint. Nếu giao diện yêu cầu thẻ hoặc chuyển gói trả phí, dừng và trao đổi với Lab Coach.
4. Đợi hai service hoạt động. Mở Environment của web service để lấy API key đã sinh, chỉ giữ trong terminal local/secret manager; không chụp hoặc commit giá trị.
5. Lấy URL `.onrender.com` thực tế, chạy bốn lệnh dưới đây rồi cập nhật trạng thái và URL trong tài liệu.

## Kiểm tra URL public

Trong Ubuntu, nhập URL và key bằng prompt để tránh ghi key trong lịch sử lệnh:

```bash
read -r -p 'Public URL: ' BASE
read -r -s -p 'Agent API key: ' AGENT_API_KEY; echo
export AGENT_API_KEY
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -d '{"question":"Hello"}'
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" -d '{"question":"Hello"}'
```

Kỳ vọng lần lượt **200, 200, 401, 200**; đây chưa phải kết quả đã chạy trên cloud. Gói free có thể cold start nên chờ service hoạt động trước khi chụp bằng chứng.

Sau đó chạy trong `06-lab-complete/`:

```bash
python check_production_ready.py --public-url "$BASE"
```

## Ảnh còn thiếu của deployment

- `screenshots/dashboard.png`: Render dashboard, che thông tin nhạy cảm.
- `screenshots/running.png`: service đã deploy và đang chạy.
- `screenshots/test.png`: bốn mã HTTP thực tế, không có key.

Không dùng ảnh stack local hoặc Grafana để thay cho bằng chứng cloud.

## Giới hạn của implementation lab

Rate limiter dùng Lua atomic và Redis TIME; key được hash, không lưu API key nguyên văn trong Redis. Budget được kiểm tra trước LLM và cộng bằng INCRBYFLOAT sau LLM. Vì chưa dự trữ chi phí trước request, nhiều request đồng thời có thể vượt nhẹ ngân sách; deployment production thật cần cơ chế reservation và đối soát, cùng Redis HA/persistence và quản lý secret phù hợp.
