# Sổ Tay Phát Hành, Đóng Gói, Vận Hành & Hoàn Nguyên (`OPS-39`)

> Tài liệu hướng dẫn quy trình kiểm chứng trước phát hành, đóng gói sạch, khởi chạy môi trường thử nghiệm tách biệt (`Staging`) bằng container và hoàn nguyên an toàn khi có sự cố cho **Retail Decision AI**.

---

## 1. Quy tắc an toàn bất biến

1. **Tách biệt tuyệt đối khỏi cổng & dữ liệu chuẩn (`Canonical`):**
   - Cổng chuẩn phục vụ người dùng cố định tại `http://127.0.0.1:3000` (Web) và `http://127.0.0.1:8000` (API nội bộ), cùng CSDL `retail_decision_ai`.
   - Môi trường staging trong [infra/compose.staging.yml](../infra/compose.staging.yml) sử dụng cổng tách biệt hoàn toàn: PostgreSQL `127.0.0.1:5440`, FastAPI `127.0.0.1:18100`, Web `127.0.0.1:13100`, volume riêng và không gian dữ liệu `staging_retail`.
   - Không bao giờ tắt hoặc chỉnh sửa tiến trình `9router` tại `http://localhost:20128/`.
2. **Không lộ bí mật & không tự đẩy mã / triển khai đám mây:**
   - Tuyệt đối không đưa `.env`, `.env.auth.local`, khóa API, mật khẩu DSN, private key hoặc phiên trình duyệt vào Docker image, gói ZIP hay nhật ký cấu trúc JSON.
   - Không tự chạy `git push`, `git push --force` hoặc đẩy lên dịch vụ đám mây ngoài khi chưa có cấu hình hạ tầng đích và ủy quyền trực tiếp từ người quản trị.

---

## 2. Quy trình kiểm chứng trước phát hành (Local Gate)

1. **Cổng kiểm thử đầy đủ (Backend pytest + PostgreSQL + Web unit/lint/typecheck/build):**
   ```powershell
   .\scripts\check.ps1 -EnvFile .env.auth.local
   ```
2. **Quét vệ sinh mã nguồn, bí mật & danh sách phụ thuộc:**
   ```powershell
   .\services\api\.venv\Scripts\python.exe scripts\ops_security_scan.py
   ```
3. **Đo độ trễ & tải cơ sở cục bộ (ASGI không chạm dữ liệu chính):**
   ```powershell
   .\services\api\.venv\Scripts\python.exe scripts\ops_load_baseline.py --rounds 40
   ```
4. **Kiểm thử đóng gói sạch & tái lập gói phát hành trong thư mục tạm:**
   ```powershell
   .\services\api\.venv\Scripts\python.exe scripts\ops_verify_release.py
   ```

---

## 3. Khởi chạy & Kiểm tra Môi trường Thử Nghiệm (`Staging`)

1. Sao chép [infra/.env.staging.example](../infra/.env.staging.example) thành `.env.staging.local` (ignored bởi Git) và điền mật khẩu/khóa mạnh cho staging (khác mật khẩu local canonical).
2. Khởi chạy stack staging tách biệt:
   ```powershell
   docker compose -f infra/compose.staging.yml --env-file .env.staging.local up -d --build
   ```
3. Chạy migration Alembic vào CSDL staging trước khi mở lưu lượng:
   ```powershell
   docker compose -f infra/compose.staging.yml --env-file .env.staging.local exec api python -m alembic upgrade head
   ```
4. Kiểm tra sức khỏe phụ thuộc thật:
   - `GET http://127.0.0.1:18100/health/ready` -> kỳ vọng HTTP `200`, `readiness_status = "READY"`.
   - `GET http://127.0.0.1:13100/health` -> kỳ vọng HTTP `200`.

---

## 4. Quy trình Hoàn Nguyên (`Rollback Runbook`)

1. **Sao lưu trước khi nâng cấp (`BACKUP-FIRST`):** Luôn tạo gói sao lưu đồng bộ qua `/audit?tab=backups` và chạy **Kiểm thử khôi phục cô lập** đạt chuẩn trước khi nâng cấp schema hoặc phát hành phiên bản mới (xem [RESTORE_RUNBOOK.md](RESTORE_RUNBOOK.md)).
2. **Tiêu chí kích hoạt hoàn nguyên:**
   - `/health/ready` trả `503 NOT_READY` kéo dài hoặc lỗi schema/database.
   - Tỷ lệ lỗi HTTP `5xx > 1%` hoặc độ trễ `p95` vượt ngưỡng vận hành sau phát hành.
   - Phát hiện sai lệch chuỗi kiểm toán hoặc thất bại khôi phục dữ liệu.
3. **Thao tác hoàn nguyên an toàn:**
   - Ghi nhận sự kiện `ROLLBACK_EXECUTED` qua trang `/ops` (`POST /api/v1/ops/deployments`).
   - Dừng container ứng dụng đang lỗi (`docker compose -f infra/compose.staging.yml stop api web`), giữ nguyên dữ liệu PostgreSQL để không mất giao dịch phát sinh.
   - Nếu có migration mới gây lỗi và **không có mất mát dữ liệu không tương thích**, hoàn nguyên đúng 1 bậc revision trước khi đổi image về tag ổn định gần nhất:
     ```powershell
     python -m alembic downgrade -1
     ```
   - Nếu có thay đổi dữ liệu hoặc cần dựng lại từ mốc trước nâng cấp, dùng gói sao lưu từ `AUDIT-67` và kiểm định trên lược đồ tạm cô lập trước khi khôi phục chính thức.
   - Khởi động lại image ổn định trước đó và xác minh `/health/ready` trả `200 READY`.
