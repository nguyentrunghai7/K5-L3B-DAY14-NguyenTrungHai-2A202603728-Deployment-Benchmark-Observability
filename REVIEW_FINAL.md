# Review bài làm Day 14

## Trạng thái thực tế

| Phần | Trạng thái | Tài liệu/bằng chứng |
|---|---|---|
| 1, 2, 4, 5 | Đã chạy và trả lời | MISSION_ANSWERS.md, evidence/parts-1-2-4-5/ |
| 6 | Code và kiểm tra đầy đủ PASS 12/12, 43/43 checks | evidence/part6/production-ready.txt |
| 7 | Load test/eval/Locust/metrics/traces/alerts và 4 ảnh đã thu thật | BENCHMARK_REPORT.md, reports/, benchmark-results/, screenshots/ |
| 3 | Đã chuẩn bị config Render + Redis, so sánh nền tảng và Cloud Run; chưa deploy URL public | DEPLOYMENT.md, render.yaml |

Chưa commit hoặc push. Do người học yêu cầu kiểm tra trước khi push main, bước đưa code lên GitHub để Render deploy vẫn chờ người học quyết định. Chưa có phiên Render/API key được cung cấp cho agent; không gửi secret qua chat.

## Các thay đổi chính để đọc

- `06-lab-complete/app/`: settings/env, auth 401, Redis lazy connection, Lua sliding window, cost guard, health/readiness, JSON logs, lifespan cleanup.
- `06-lab-complete/Dockerfile`, Compose và ignore/env example: multi-stage slim, non-root, PORT, 2 worker, Redis.
- `render.yaml` và bản trong Part 6: schema chính thức đã validate, web service + Key Value free.
- `benchmark-observability/develop/app.py`: Histogram độ dài câu hỏi.
- Hai mock_llm.py của Part 7: thêm KB HPA/JWT; không thay golden dataset.
- Production observability Dockerfile: thêm PYTHONUSERBASE để non-root tìm đúng dependencies.
- `.github/workflows/eval.yml`: accuracy gate 85%; cần branch protection để required check thực sự chặn merge.
- `05-scaling-reliability/production/nginx.conf`: connect timeout 2s đã kiểm tra failover.

## Đọc số đo

Giữ cả FAIL SLO trong báo cáo. Eval v2 ban đầu 21/23, sau sửa 23/23; không regression. Locust 1/3 instance: p95 830/280 ms, theo hàng /ask. Hai alert lỗi/chậm firing sau 95.3/140.3s. Ảnh và raw log/trace kèm theo có thể đối chiếu.

Load test local chịu nhiễu tài nguyên khi Docker build/khởi động; đây là số thực đo của môi trường thực hành, không phải benchmark capacity có kiểm soát. Báo cáo đã ghi giới hạn đó. Cost guard Part 6 dùng check trước/cộng sau, chưa có reservation chống vượt ngân sách do request đồng thời; Redis free trên Render không bền vững qua restart chính Redis.

## Kiểm tra trước khi commit

Trong Ubuntu:

```bash
cd /mnt/d/AITC/AFT_LAB/LAB14
source ~/.venvs/day14/bin/activate
python scripts/check_submission.py
git diff --check
git status --short
```

Đọc code và AI log rồi tự ghi những bước bạn thực sự đã review/chạy. File mới chưa stage nên `git diff` thông thường chưa hiển thị chúng; mở file trực tiếp hoặc dùng `git diff --no-index /dev/null TEN_FILE` để xem. Hướng dẫn chạy lại từng bài nằm trong các script và REVIEW_PARTS_1_2_4_5.md. `capture_part7.py` chạy bằng Windows Python + Playwright + Chrome, dùng phiên headless riêng, không truy cập profile đăng nhập.

Script observability tạo tải và áp dụng fault cho project `k5-day14-observability`; chỉ dùng với stack lab riêng. Sau khi tái chạy cần cập nhật các bảng từ evidence mới bằng build_benchmark_report.py; các bảng/ảnh không phải số liệu cố định cho mọi máy.

## Bước cloud còn lại

Baseline eval trước sửa KB đã được giữ lại; script từ chối ghi đè các baseline đó. Chạy lại baseline với KB hiện tại sẽ cho một thí nghiệm khác. Repo đã đặt `core.autocrlf=true` ở cấu hình Git local để Windows và WSL cùng xử lý checkout CRLF, tránh hiển thị nhầm toàn bộ file gốc là thay đổi.

Review → commit/push theo quyết định người học → đăng nhập Render → tạo Blueprint từ render.yaml → đợi web/Redis ready → kiểm bốn mã HTTP → thêm URL thật và 3 ảnh cloud. Làm theo DEPLOYMENT.md. Chỉ sau đó mới có đủ bằng chứng Part 3 và phần deployment công khai của Part 6 để nộp toàn bộ lab.
