# Hiện Trạng Baseline & Bảo Toàn Môi Trường (`BASELINE_AND_SAFETY.md`)

- **Run ID:** `V45_20261128_1320`
- **Thời điểm chụp baseline:** `2026-11-28T13:18:35+07:00` (`2026-11-28T06:18:35Z`)

## 1. Phiên bản nguồn & Dấu vân tay (Source Fingerprint)

- **Trạng thái Git:** Nhánh `main` chưa có commit lịch sử (`UNBORN_MAIN_NO_COMMITS`); không tự thực hiện `git commit` hay `git push`.
- **`app_code_sha256` (763 tệp mã nguồn, cấu hình, tests, scripts, infra — không tính `docs/`):**
  `a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a`
- **`packaged_tree_sha256` ban đầu (805 tệp theo `package_release.collect_source_files` trước khi thêm `docs/qa/VERIFY-45/`):**
  `03be34e914037cf504afe0348a9939ea3c3da757703c4c3c41f2d61be1bd6f99`
- **Cam kết kiểm chứng:** `app_code_sha256` phải giữ nguyên tuyệt đối ở cuối đợt `VERIFY-45` để chứng minh không chỉnh sửa lén mã ứng dụng/UI/schema/test hiện có.

## 2. Tiến trình & Cổng dịch vụ đang hoạt động

| Dịch vụ | Địa chỉ / Cổng | PID | Tiến trình | Trạng thái probe ban đầu | Quy tắc bảo vệ |
|---|---|---:|---|---|---|
| **9router AI Gateway** | `http://localhost:20128/` (`0.0.0.0:20128`) | `11268` | `node.exe` | `HTTP 307` -> `/dashboard` (sống) | **BẤT KHẢ XÂM PHẠM** — cấm dừng/kill/restart/đổi cấu hình |
| **Web App chuẩn** | `http://127.0.0.1:3000` | `30700` | `node.exe` (`next start-server.js`) | `GET /login` = `200`, `GET /dashboard` = `200` | Giữ nguyên cổng bàn giao & thư mục `.next` đang phục vụ |
| **FastAPI chuẩn** | `http://127.0.0.1:8000` | `35972` | `python.exe` (`uvicorn app.main:app`) | `GET /health` = `200 READY`, `GET /health/ready` = `200 READY` (4/4 `HEALTHY`), OpenAPI `420` paths / `462` ops | Giữ nguyên cổng nội bộ |
| **PostgreSQL 18** | `127.0.0.1:5433` | `8360` | `postgres.exe` | Kết nối ổn định (`~37–47ms`) | Tách biệt `retail_decision_ai` và `retail_decision_ai_test` |

## 3. Baseline CSDL chính (`retail_decision_ai`) & CSDL kiểm thử (`retail_decision_ai_test`)

- **CSDL vận hành chính (`retail_decision_ai`):**
  - Schemas: `["public"]` (`0` schema tạm còn sót).
  - Số bảng cơ sở trong `public`: `208` bảng (`alembic_version = 20261128_0044`).
  - Tài khoản quản trị gốc: `id=1`, `username="admin"`, `role="admin"`, `is_active=True`, `must_change_password=False` (không đổi mật khẩu, không khóa/xóa).
  - Đơn hàng lịch sử (`sales_orders`): `student_retail_v2_1 = 41.136` đơn; `default_retail = 1.800` đơn.
  - Tồn kho sổ cái (`stock_balances`): `student_retail_v2_1 = 360` dòng, `sum(on_hand_quantity) = 4.039`; `default_retail = 360` dòng, `sum(on_hand_quantity) = 8.537`.
- **CSDL kiểm thử (`retail_decision_ai_test`):**
  - Schemas: `["public"]`, `0` bảng trong `public`, được bảo vệ bởi `tests/auth/pg_test_guard.py` (chặn chạy trên `retail_decision_ai`, `postgres`, `template*`; ép gắn `search_path` vào schema tạm sở hữu theo `run_id`).

## 4. Baseline Tài sản Dữ liệu, Mô hình & Gói Phát Hành (`SHA-256`)

- `data/metadata/published_gold_manifest.json`: `671f2687d8f0df2937aba413c609af96d673132cff598913a05050a78a8a49e0`
- `data/metadata/student_retail_v2_1/published_gold_manifest.json`: `5065d5d68732695ff38ae885aeed8d42853247598413bb2367bd26a2a59b632e`
- `data/models/student_retail_v2_1/scoped/runs/suite_20261125_015345_081834_325dda/suite_manifest.json`: `5b6240525457137a02d2a5a085b74a21d7782ae0ef5e257634822f3e143cb587`
- `dist/retail-decision-ai-submission/retail-decision-ai-source.zip`: `5d21225794ab1f0f28a473f4e02b0c42ae50fee5c1173573761ecb342f30d938` (`987.799` bytes)
- `dist/retail-decision-ai-submission/retail-student-data-v2_1.zip`: `01122ef89ca0839b21c9c1e3564dcd94e4a1c675cb9bc819d700ed3a8ebceb6c` (`2.452.878` bytes)

## 5. Chính sách che bí mật & Tác động bên ngoài

- Không ghi bất kỳ khóa API, mật khẩu, chuỗi DSN có mật khẩu, cookie phiên (`retail_decision_session`), bearer token, mã khôi phục hay TOTP secret vào báo cáo, JSON, CSV hay ảnh chụp.
- Không kích hoạt thanh toán thật, gửi email/SMS/push ra ngoài hay kết nối hạ tầng đám mây chưa cấu hình; mọi phép thử biên nhận/webhook/adapter chỉ chạy cục bộ với dữ liệu kiểm thử được đánh dấu rõ `SIMULATED_LOCAL` / `CODE_TESTED_EXTERNAL_UNCONFIGURED`.
