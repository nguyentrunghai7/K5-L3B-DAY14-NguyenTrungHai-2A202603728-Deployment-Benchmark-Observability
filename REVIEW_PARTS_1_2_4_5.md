# Review trước khi commit — Part 1, 2, 4, 5

Đọc `MISSION_ANSWERS.md` và mở bằng chứng trong `evidence/parts-1-2-4-5/`. Đây là bài làm các phần 1, 2, 4, 5; chưa phải toàn bộ lab. AI log đã ghi rõ việc hỗ trợ và việc review của người học còn chờ thực hiện.

## Các kết quả cần đối chiếu

- `local-http.json`: Part 1 develop /ask=200 và /health=404; production health/ready/ask=200. Part 4 API key thiếu/sai/đúng=401/403/200, JWT login=200, 20 request có 10 lần 200 rồi 10 lần 429. Part 5 request pending khi nhận SIGTERM, vẫn trả 200 và process exit 0.
- `part4-curl-401.txt`, `part4-curl-200.txt`, `part4-curl-429.txt`: output curl thật, không có token/key.
- `part2-images.json` và `part2-docker-images.txt`: image metadata, response và phần trăm giảm size. Kết quả Docker hiển thị 1.67 GB / 240 MB.
- `part2-compose.json`: 4 service, /health và /ask qua Nginx trả 200.
- `part5-test-stateless.txt`: output script gốc, 5 lượt và 10 message.
- `part5-scaling.json`: đủ 3 instance, 20 message sau 10 lượt, 3 request vẫn 200 sau khi dừng một agent và còn history của session cũ.
- `part5-shutdown.log`: request hoàn thành trước khi application shutdown complete.

## Tự giải thích trước khi push

1. Vì sao develop nhận query còn production nhận JSON?
2. Vì sao copy requirements trước source giúp dùng cache? Vì sao image multi-stage nhỏ hơn?
3. Vì sao Part 4 trả 403 khi sai key, trong khi Part 6 yêu cầu 401? Vì sao admin vẫn có rate limit?
4. Vì sao Redis giúp chia sẻ history, và vì sao read-modify-write vẫn có thể mất dữ liệu khi ghi đồng thời?
5. Vì sao /health khác /ready, SIGTERM khác SIGKILL?

## Tái chạy trong Ubuntu/WSL

Các lệnh dưới đây giả định Docker Desktop đang hoạt động và các cổng 80, 443, 8080, 18101–18106, 18120–18121 không bị ứng dụng khác chiếm.

```bash
cd /mnt/d/AITC/AFT_LAB/LAB14
source ~/.venvs/day14/bin/activate
python -m pip install -r 01-localhost-vs-production/develop/requirements.txt -r 01-localhost-vs-production/production/requirements.txt -r 04-api-gateway/production/requirements.txt
python scripts/verify_parts_1245.py

docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker build -f 02-docker/production/Dockerfile -t my-agent:advanced .
touch 02-docker/production/.env.local
touch 05-scaling-reliability/production/.env.local
docker compose -p k5-day14-docker -f 02-docker/production/docker-compose.yml up -d --build
docker compose -p k5-day14-scaling -f 05-scaling-reliability/production/docker-compose.yml up -d --build --scale agent=3
python scripts/verify_docker_parts_2_5.py
```

Script Docker sẽ dừng và khởi động lại một agent của project `k5-day14-scaling`; dùng cho stack thực hành riêng. Các file bằng chứng được cập nhật khi tái chạy. Nếu số đo thay đổi, cập nhật bảng số đo và output curl trong MISSION_ANSWERS theo file mới.

Dọn các stack sau khi kiểm tra:

```bash
docker compose -p k5-day14-docker -f 02-docker/production/docker-compose.yml down
docker compose -p k5-day14-scaling -f 05-scaling-reliability/production/docker-compose.yml down
```

## Kiểm tra Git

```bash
git status --short
git diff --check
git diff --no-index /dev/null MISSION_ANSWERS.md
```

Lệnh diff --no-index trả exit code 1 khi có nội dung khác biệt, không đồng nghĩa bài test lỗi. Các file mới chưa stage nên `git diff` thông thường chưa hiển thị chúng. `.env.local` bị ignore, không đưa vào commit. Sau khi review, tự cập nhật AI log cho đúng những bước bạn đã kiểm tra rồi stage/commit/push theo ý bạn. Chưa có thao tác commit hoặc push tự động.
