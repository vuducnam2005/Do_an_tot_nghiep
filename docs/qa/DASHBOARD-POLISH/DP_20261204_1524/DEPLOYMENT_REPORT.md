# DEPLOYMENT REPORT — Triển khai & Hoàn nguyên (`DP_20261204_1524`)

- **Ngày triển khai:** `2026-12-04`
- **Phiên bản mã nguồn (`post_change_source_manifest.json`):** `SHA256 = e5b9d167dd8957173767dbaf2dd58e78f1ccbd2fcebe1ed23762fa45df8428d4` (`518` tệp, `17` tệp thay đổi)
- **Gói release sạch (`scripts/ops_verify_release.py`):** `PASSED` — `1.036` tệp, `32.844.147` bytes, `archive_sha256 = 583d4e69a37299b646931b34adf9d680c188553ee149a27c8f00e2a57c900585` (`0` rò rỉ `.env` / bí mật)
- **Next.js Production `BUILD_ID`:** `wHjdwu9ZZN8UnU5I9-Tnh` (`36/36` route)

---

## 1. Trạng thái triển khai tách bạch (Trung thực)

| Đích triển khai | Địa chỉ | Trạng thái | Ghi chú xác minh |
| --- | --- | --- | --- |
| **Production Local (đích chuẩn đã xác minh)** | **`http://127.0.0.1:3000`** (BFF → FastAPI `127.0.0.1:8000` → PostgreSQL 18 `:5433`) | **`LOCAL_PRODUCTION_VERIFIED`** | Đã build `npm run build` (`NODE_ENV=production`) và khởi chạy `next start --hostname 127.0.0.1 --port 3000` (`Ready in 192ms`), đã kiểm thử trình duyệt trực tiếp sau triển khai. |
| **Đích công khai / Docker / Cloud ngoài** | *(Chưa cấu hình đích)* | **`READY_TO_DEPLOY_PENDING_USER_ACTION`** | Chưa đủ thông tin & hạ tầng ngoài (xem Mục 4 bên dưới). Không tự mở Quick Tunnel công khai khi chưa có yêu cầu/tên miền. |

---

## 2. Cấu hình dịch vụ đang chạy (đã lọc bỏ hoàn toàn bí mật)

- **Web Frontend (Production):** Next.js `16.4.6` (`next start --hostname 127.0.0.1 --port 3000`, `NODE_ENV=production`, `BUILD_ID = wHjdwu9ZZN8UnU5I9-Tnh`)
- **Backend API:** FastAPI `uvicorn app.main:app --host 127.0.0.1 --port 8000` (nạp cấu hình từ `.env.auth.local`, **không ghi/lộ secret**)
- **Cơ sở dữ liệu:** PostgreSQL 18 (`postgresql-x64-18`) tại `127.0.0.1:5433`, database `retail_decision_ai`, `alembic_version = 20261128_0044`, `208` bảng `public` (không chạy migration mới)
- **Kho phân tích Gold & ML:** `suite_20261125_015345_081834_325dda`, mô hình `model_ridge_20261123_203921_168508_afaa92` (nguyên vẹn 100%)
- **Gateway được bảo vệ:** `9router` tại `http://localhost:20128/` (PID `27052`) — **giữ nguyên 100%, không dừng/khởi động lại (`HTTP 200`)**
- **Lưu ý bảo mật header cục bộ:** `127.0.0.1:3000` chạy HTTP loopback cục bộ không gắn header `CSP` / `X-Frame-Options` trực tiếp trên `next start`; khi phát hành công khai qua HTTPS reverse proxy (`infra/compose.deploy.yml`), reverse proxy/TLS edge sẽ chịu trách nhiệm chèn header bảo mật và TLS. `shouldUseSecureCookie` trong `apps/web/src/lib/auth/bff.ts` đã được vá để phân tích an toàn chuỗi `APP_ORIGIN` nhiều origin phân tách bằng dấu phẩy.

---

## 3. Sao lưu trước deploy & Kiểm tra sau triển khai

### Sao lưu trước deploy
- **Bản sao lưu PostgreSQL (custom compressed format `-Fc`):** `tmp/backups/retail_decision_ai_pre_dp_20261204.dump` (thư mục `tmp/` nằm ngoài Git)
- **Kích thước:** `6.311.255 bytes` (`~6,02 MiB`)
- **SHA-256 prefix:** `b63280689f87aada...`

### Kết quả kiểm tra sau triển khai trên `http://127.0.0.1:3000`
1. `GET http://127.0.0.1:3000/health` → **`HTTP 200`** (`readiness_status: READY`, `38,08ms`, 4/4 thành phần `HEALTHY`: `operational_db`, `schema_alignment`, `analytics_store`, `background_workers`).
2. `GET http://127.0.0.1:3000/login` → **`HTTP 200`**.
3. `GET http://127.0.0.1:8000/health/ready` → **`HTTP 200`**.
4. `GET http://127.0.0.1:20128/` (`9router`, PID `27052`) → **`HTTP 200`**.
5. **Browser smoke trên production (`Antigravity browser`, xác thực `BROWSER_HOST_FACTS`):**
   - Đăng nhập `/login` → `/dashboard` (`1440×900`): `0` skeleton kẹt, `0` console error, `0` failed request, `0` passive AI call; KPI khớp `4.618.756.400 ₫` / `41.136` đơn / `181.756` SP / `112.280 ₫` / `14,31%`.
   - Desktop `1920×1080`: 6 thẻ KPI thẳng hàng `y=245,5px`, Hero `317,17px`, `0px` tràn ngang (`post_deploy_05_desktop_1920.png`).
   - Laptop `1280×800`: lưới `3×2` cân đối, Hero `307px`, `0px` tràn ngang (`post_deploy_02_laptop_1280_fixed.png`).
   - Mobile `375×812`: **`0px` tràn ngang** (xác nhận bằng cuộn ngang `mouse.wheel(300, 0)`: `body.x=0`, `header.x=0`, bảng `D07` `288px` — `post_deploy_03_mobile_375_clean.png`, `post_deploy_03b_mobile_d07_375.png`).
   - Lọc preset `30 ngày` (`206.799.600 ₫`) → `Đặt lại` (`4.618.756.400 ₫`): **PASS**.
   - Tải tệp Excel thật (`bao-cao-doanh-thu-theo-ngay-20261204.xlsx`, `22.062 bytes`): **PASS**.
   - RBAC `Viewer`: ẩn tab `Kết nối & Hệ thống` / `Trợ lý AI` / `Dữ liệu bán hàng`, hiển thị đúng `1` banner cảnh báo phạm vi (`post_deploy_04_viewer_dedup_1440.png`): **PASS**.
   - Đăng xuất & truy cập trực tiếp `/dashboard`: tự động chuyển hướng về `/login`: **PASS**.
6. **Dọn dẹp QA sau smoke:** Đã thu hồi `16` phiên, xóa `12` bản ghi `user_location_memberships` tạm, vô hiệu hóa `4` tài khoản `qa_dp_*`, xóa sạch tệp thông tin đăng nhập tạm; xác nhận `active_admins = ["admin"]` và `student_retail_v2_1` nguyên vẹn `41.136` đơn / `4.618.756.400 ₫`.

---

## 4. Đầu vào còn thiếu nếu muốn triển khai công khai / container (`READY_TO_DEPLOY_PENDING_USER_ACTION`)

Hiện tại máy cục bộ **chưa có** các điều kiện sau nên chưa thể đẩy ra internet công khai:
1. **Đích phát hành / hạ tầng:** Chưa có git remote, chưa cài `vercel`/`railway`/`flyctl`/`gh`, chưa có cấu hình VPS/SSH hoặc tunnel Cloudflare (`cloudflared` đang `Stopped/Disabled`, chưa có tunnel trong `~/.cloudflared`).
2. **Docker Desktop daemon:** Đang tắt (`//./pipe/dockerDesktopLinuxEngine` không khả dụng). *(Cú pháp `infra/compose.deploy.yml` và `infra/compose.staging.yml` đã kiểm tra đạt `exit 0`.)*
3. **Tệp biến môi trường triển khai (tự nạp trên server, KHÔNG gửi secret qua chat):** Chưa có `infra/.env.deploy.local` (hoặc `infra/.env.staging.local`) chứa `APP_ORIGIN` HTTPS, `AUTH_SECRET_KEY`, mật khẩu PostgreSQL triển khai và khóa tích hợp ngoài (nếu dùng).
4. **Cảnh báo tương thích phiên bản PostgreSQL khi đóng gói Docker:** `infra/compose.deploy.yml` đang khai báo `postgres:17-alpine`, trong khi máy chủ cục bộ chạy **PostgreSQL 18**. **Không mount trực tiếp thư mục dữ liệu PG18 vào container PG17** — khi triển khai Docker cần dùng `pg_dump` / `pg_restore` từ bản sao lưu logic hoặc nâng image compose lên `postgres:18-alpine` và kiểm thử trên staging trước.

---

## 5. Quy trình hoàn nguyên (Rollback)

*(Luôn giữ nguyên `9router` PID `27052` tại `http://localhost:20128/`; không dùng lệnh kill `node`/`python` theo tên hàng loạt.)*

1. **Hoàn nguyên giao diện Web về bản trước:**
   - Dừng duy nhất tiến trình `next start` đang nghe cổng `3000` (tra PID cụ thể bằng `Get-NetTCPConnection -LocalPort 3000 -State Listen`).
   - Khôi phục `15` tệp sửa và xóa `2` tệp mới (`dashboard-toolbar.tsx`, `dashboard-context-strip.tsx`) theo danh sách trong `post_change_source_manifest.json` (từ bản sao nguồn ứng với `pre_change_combined_sha256 = 063fbb212cbe5fe5ae76a579dd701caf1c27210d0297315dc945093ea0b807e4`).
   - Chạy lại `npm run build` và `npm run start` trong `apps/web`.
2. **Hoàn nguyên cơ sở dữ liệu (chỉ khi cần; đợt này KHÔNG đổi schema hay dữ liệu chuẩn):**
   - Dùng `pg_restore --clean --if-exists -h 127.0.0.1 -p 5433 -d retail_decision_ai tmp\backups\retail_decision_ai_pre_dp_20261204.dump`.
3. **Xác minh sau hoàn nguyên:** Kiểm tra `http://127.0.0.1:3000/health` (`200`), `http://127.0.0.1:8000/health/ready` (`200`), và `http://localhost:20128/` (`200`).
