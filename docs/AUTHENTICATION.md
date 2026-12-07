# Xác Thực & Cơ Sở Dữ Liệu Vận Hành PostgreSQL — Retail Decision AI (`AUTH-09` & `AUTH-QA-10`)

> **Xác minh local mới nhất, 2026-11-22:** PostgreSQL native `127.0.0.1:5433`, app DB `retail_decision_ai` đã migrate `20261122_0001`; test DB `retail_decision_ai_test` riêng biệt. Admin được tạo thật, active/admin/must_change_password=true; login API và Web **http://127.0.0.1:3000/login** đã đạt. Full gate134 pytest (4 PG)/22 Web unit/lint/typecheck/build và96 browser checks đạt; không đổi mật khẩu admin để kiểm thử. [Báo cáo live](orchestration/evidence/AUTH_QA_10_LIVE_ACCEPTANCE.md).

Auth form chỉ bật sau hydration, dùng POST để ngăn native GET làm lộ credential lên URL. Login/logout/đổi mật khẩu thành công điều hướng bằng document mới, tránh Next.js giữ lại mật khẩu hoặc pending state trong các trang auth cũ. Request nghiệp vụ vẫn đi qua BFF cùng origin và FastAPI Bearer session như contract hiện có.

> Tài liệu mô tả thiết kế xác thực, phân tách dữ liệu vận hành/phân tích, công cụ thiết lập kết nối PostgreSQL cục bộ an toàn (`scripts/configure-auth-db.py`), chạy Alembic migrations, khởi tạo tài khoản quản trị ứng dụng qua CLI và cô lập schema kiểm thử (`auth_test_<uuid>`).

---

## 1. Phân Tách Kiến Trúc Dữ Liệu & Lớp Xác Thực

1. **Operational Data Layer (PostgreSQL + SQLAlchemy 2.0 sync + psycopg3 + Alembic):**
   - Lưu trữ dữ liệu vận hành cho xác thực gồm 2 bảng do Alembic quản lý tại `services/api/migrations/`:
     - `auth_users`: `id`, `username` (chuẩn hóa lowercase, unique), `display_name`, `password_hash` (`Argon2id`), `is_active`, `is_admin`, `must_change_password`, `created_at`, `updated_at` (UTC).
     - `auth_sessions`: `id`, `user_id` (`FK -> auth_users.id ON DELETE CASCADE`), `token_hash` (unique 64-char SHA-256 hex), `created_at`, `expires_at`, `revoked_at`, kèm index trên `(user_id, revoked_at)` và `(expires_at)`.
   - Tuyệt đối không lưu mật khẩu plaintext hay raw session token trong PostgreSQL, log hoặc error response.
   - Không chạy `create_all` hoặc auto-migrate bên trong HTTP request/startup của FastAPI; không mở kết nối DB hoặc mạng khi `next build`.
   - Khi `DATABASE_URL` thiếu, sai scheme (không phải `postgresql://` hoặc `postgresql+psycopg://`), hoặc PostgreSQL không kết nối được, FastAPI trả **`503 AUTH_NOT_CONFIGURED` / `503 DATABASE_UNAVAILABLE` (fail-closed)** — không bao giờ fallback sang SQLite, in-memory hay cho qua quyền truy cập.

2. **Analytical Data Layer (DuckDB + Apache Parquet):**
   - Giữ nguyên tách biệt hoàn toàn tại `data/lake/` và `services/api/app/data_pipeline/`. Không dùng DuckDB/Parquet làm Operational Auth DB.

3. **Kiến trúc Dùng Chung Web & Mobile (`Bearer Token` vs `HttpOnly Cookie BFF`):**
   - **FastAPI Backend (`127.0.0.1:8000`):** Chỉ xác thực bằng opaque Bearer token qua header `Authorization: Bearer <token>` (từ `secrets.token_urlsafe(32)`, lưu SHA-256 tại PostgreSQL, thời hạn tuyệt đối 8 giờ). Không phụ thuộc cookie hoặc HTML của Next.js để Mobile App (`React Native + Expo`) tương lai tái sử dụng trực tiếp `/api/v1/*`.
   - **Next.js Thin BFF (`apps/web/src/app/api/v1/[...path]/route.ts`, `127.0.0.1:3000`):**
     - Nằm cùng origin trình duyệt tại `http://127.0.0.1:3000`, gọi nội bộ `API_INTERNAL_BASE_URL` (`http://127.0.0.1:8000`).
     - Sau khi `/api/v1/auth/login` hoặc `/api/v1/auth/change-password` thành công, BFF **loại bỏ hoàn toàn `access_token` khỏi JSON trả về trình duyệt** và lưu token vào host-only cookie **`retail_decision_session`** (`HttpOnly`, `SameSite=Lax`, `Path=/`, `Max-Age` tính từ `expires_at`, `Secure=true` ngoài local HTTP).
     - Trên các route nghiệp vụ, BFF đọc cookie `retail_decision_session` trên server, gắn header `Authorization: Bearer ...` gửi sang FastAPI, đồng thời tước bỏ mọi header `Authorization`/`Cookie` tự gửi từ trình duyệt.
     - Mọi request mutation (`POST`) đi qua BFF đều bắt buộc `Content-Type: application/json` và kiểm tra `Origin` trùng `APP_ORIGIN` (mặc định `http://127.0.0.1:3000`, `http://localhost:3000`), trả `403 REQUEST_ORIGIN_REJECTED` nếu sai nguồn.

---

## 2. Thiết Lập Kết Nối Cục Bộ An Toàn (`.env.auth.local`)

Không commit `.env` hoặc `.env.auth.local` chứa credential thật vào Git. Tham khảo `.env.example`:

- **Cách khuyên dùng trên Windows PowerShell cục bộ (nhập mật khẩu qua `getpass`, không lộ trong lịch sử shell/CLI args):**
  ```powershell
  .\services\api\.venv\Scripts\python.exe scripts\configure-auth-db.py --host 127.0.0.1 --port 5433 --user postgres --create-dbs
  ```
  - Script xác nhận kết nối tới PostgreSQL, tạo (khi có `--create-dbs`) hai database tách biệt `retail_decision_ai` (ứng dụng) và `retail_decision_ai_test` (kiểm thử), encode an toàn mọi ký tự đặc biệt trong mật khẩu (`%`, `@`, `:`, Unicode) bằng `sqlalchemy.engine.URL.create`, không ghi đè file đã có và ghi duy nhất `DATABASE_URL` + `TEST_DATABASE_URL` vào **`.env.auth.local`** (được `.gitignore` bỏ qua).
  - Kiểm tra kết nối bất kỳ lúc nào (không ghi file, không in mật khẩu):
    ```powershell
    .\services\api\.venv\Scripts\python.exe scripts\configure-auth-db.py --check-only
    ```
- **Các biến môi trường liên quan:**
  - **Backend (`<repo>/.env.auth.local` hoặc `<repo>/.env`, nạp bằng `-ApiEnvFile` / `-EnvFile`):**
    - `DATABASE_URL`: PostgreSQL ứng dụng (`.../retail_decision_ai`).
    - `TEST_DATABASE_URL`: **Database test tách biệt** (`.../retail_decision_ai_test`, bắt buộc khác DB app và kết thúc bằng `_test` hoặc bắt đầu bằng `test_`).
    - `AUTH_BOOTSTRAP_PASSWORD` *(tùy chọn tạm thời)*: Chỉ dùng khi chạy CLI bootstrap không tương tác; không lưu vào `.env.auth.local` hay source code.
  - **Frontend Next.js (`apps/web/.env.local`, không đặt secret DB/API key):**
    - `API_INTERNAL_BASE_URL=http://127.0.0.1:8000`
    - `APP_ORIGIN=http://127.0.0.1:3000`

---

## 3. Hướng Dẫn Migrations, Khởi Tạo `admin` & Kiểm Thử PostgreSQL Thật

### Bước 1: Chạy Alembic migrations (tạo `auth_users` và `auth_sessions` lên DB app)
```powershell
# Nạp biến môi trường từ .env.auth.local cho tiến trình con và chạy Alembic:
.\services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m alembic upgrade head
```

### Bước 2: Khởi tạo tài khoản quản trị ứng dụng `admin` (tường minh qua CLI)
CLI sử dụng thuật toán băm **Argon2id**, **từ chối tham số `--password` trên dòng lệnh** (`allow_abbrev=False`), chạy **idempotent** (`EXISTS` giữ nguyên mật khẩu/trạng thái/quyền hiện có, không ghi đè) và áp dụng **bootstrap local-development guard**:
- Mật khẩu khởi tạo từ 8 ký tự trên local **chỉ được phép** khi `API_ENV=development|local` và host `DATABASE_URL` là loopback (`127.0.0.1` / `localhost` / `::1`).
- Ngoài môi trường local development, CLI bắt buộc mật khẩu bootstrap dài tối thiểu 12 ký tự, có ít nhất 3 nhóm ký tự và không chứa tên đăng nhập.

```powershell
.\services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.modules.auth.cli create-admin --username admin
# Nhập và xác nhận mật khẩu khởi tạo tương tác (getpass) khi CLI nhắc
```
```
> Tài khoản tạo mới từ CLI được đặt `is_admin=true`, `is_active=true`, `must_change_password=true`. Ở lần đăng nhập đầu tiên trên Web (`http://127.0.0.1:3000/login`), hệ thống tự chuyển sang `/change-password` và **chặn toàn bộ 14 API nghiệp vụ (`403 PASSWORD_CHANGE_REQUIRED`)** cho tới khi đổi sang mật khẩu mới dài tối thiểu 12 ký tự.

### Bước 3: Chạy Full Gate kiểm thử (bao gồm PostgreSQL integration thật)
- Các test trong `services/api/tests/auth/test_postgres_auth_integration.py` **không còn `skipif`** và **không bao giờ chạy `TRUNCATE` hay `downgrade` lên DB app/`public`**: mọi test tự tạo schema tạm sở hữu **`auth_test_<16hex>`** bên trong `TEST_DATABASE_URL`, xác minh `current_database()`/`current_schema()`, và chỉ dọn schema do chính run tạo ra.
- Chạy full gate (yêu cầu `TEST_DATABASE_URL`, không bỏ qua 4 PG tests):
  ```powershell
  .\scripts\check.ps1 -EnvFile .env.auth.local
  ```
- Chạy riêng phạm vi unit/offline (KHÔNG hợp lệ để nghiệm thu Auth/PG thật):
  ```powershell
  .\scripts\check.ps1 -UnitOnly
  ```

### Bước 4: Khởi chạy Web (`:3000`) và Backend (`:8000`) với cấu hình thật
```powershell
.\scripts\dev.ps1 -ApiEnvFile .env.auth.local
```

---

## 4. Hợp Đồng API Xác Thực & Bảo Vệ Endpoint (`/api/v1/auth/*`)

| Method | Endpoint | Yêu cầu Auth | Hành vi chính |
|---|---|---|---|
| `POST` | `/api/v1/auth/login` | Không | Kiểm tra brute-force cục bộ (`LocalLoginRateLimiter`: tối đa 5 lần sai / 15 phút theo `(username, client_ip)`, không tin `X-Forwarded-For`), xác thực Argon2id, tạo opaque Bearer token 32 bytes (TTL 8 giờ). DB lỗi trả `503` mà không trừ lượt rate-limit. |
| `GET` | `/api/v1/auth/me` | Bearer token | Trả thông tin người dùng hiện tại (`id`, `username`, `display_name`, `is_admin`, `must_change_password`). Cho phép gọi khi `must_change_password=true` để Web render `/change-password`. |
| `POST` | `/api/v1/auth/change-password` | Bearer token | Xác thực mật khẩu hiện tại, kiểm tra mật khẩu mới (12–128 ký tự, khác mật khẩu cũ, không toàn khoảng trắng), cập nhật hash Argon2id, tắt `must_change_password`, thu hồi toàn bộ session cũ trong DB và cấp 1 session mới. |
| `POST` | `/api/v1/auth/logout` | Bearer token | Đặt `revoked_at` (UTC) cho phiên hiện tại trong PostgreSQL. Next BFF chỉ xóa cookie trình duyệt khi thu hồi DB thành công (`200`) hoặc phiên đã không còn hiệu lực (`401`), giữ nguyên lỗi `503` nếu DB sập. |

### Ma trận bảo vệ tài nguyên:
- **14/14 endpoint nghiệp vụ** (`/api/v1/dashboard/*`, `/api/v1/analytics/overview`, `/api/v1/lakehouse/*`, `/api/v1/ai/*`, `/api/v1/forecast/*`, `/api/v1/recommendations/overview`) đều gắn `Depends(require_business_user)`:
  - Thiếu/sai Bearer token hoặc token qua query string (`?token=...`) hoặc phiên hết hạn/thu hồi/user bị khóa → **`401 AUTHENTICATION_REQUIRED`** (`WWW-Authenticate: Bearer`).
  - Hợp lệ nhưng `must_change_password=true` → **`403 PASSWORD_CHANGE_REQUIRED`** (áp dụng cho cả `admin`).
  - `DATABASE_URL` chưa cấu hình / sai định dạng → **`503 AUTH_NOT_CONFIGURED`**.
  - PostgreSQL mất kết nối → **`503 DATABASE_UNAVAILABLE`**.
- **Public health endpoint:** `GET /health` giữ public và báo `auth_status: "IMPLEMENTED"` (không lộ thông tin DB credentials).

---

## 5. Phân Quyền Theo Vai Trò, Quản Lý Thành Viên & Phiên (`AUTH-16`, `2026-11-23`)

- **Migration `20261123_0003`:** Mở rộng `auth_users.role` (`admin | manager | analyst | viewer`, ràng buộc DB `(role = 'admin') = is_admin`) và `auth_sessions.public_id` (`ses_<20hex>`, `UNIQUE NOT NULL`) + `client_ip` (tối đa 64 ký tự an toàn). Tài khoản `admin` hiện hữu được backfill giữ nguyên mật khẩu và trạng thái.
- **Ma trận 4 vai trò V1 (chi tiết giả định nghiệp vụ xem `docs/UNCONFIRMED_REQUIREMENTS.md` §3.2):**
  - `admin` (`is_admin=true`): toàn quyền xem báo cáo, chất lượng dữ liệu, nhập CSV, dùng Trợ lý phân tích và quản trị người dùng/phiên.
  - `manager`: xem toàn bộ phân hệ phân tích/chất lượng/dự báo/quyết định/trợ lý và tải lên/xác nhận dữ liệu bán hàng (`/api/v1/sales/imports/*`). Không truy cập `/api/v1/auth/users*` (`403 ADMIN_REQUIRED`).
  - `analyst`: xem Tổng quan, Phân tích, Chất lượng dữ liệu, Dự báo, Hỗ trợ quyết định, dùng Trợ lý phân tích và xem sổ đơn hàng (`GET /api/v1/sales/*`); bị chặn ghi CSV (`403`) và quản trị người dùng (`403`).
  - `viewer`: chỉ xem Tổng quan, Phân tích, Dự báo, Hỗ trợ quyết định và tự quản lý tài khoản/phiên cá nhân tại `/settings`; bị chặn `403` khi gọi `/api/v1/sales/*`, `/api/v1/lakehouse/*`, `/api/v1/ai/*` hoặc `/api/v1/auth/users*`.
- **5 endpoint mới trong `/api/v1/auth/*`:**
  - `GET /api/v1/auth/sessions`, `POST /api/v1/auth/sessions/{session_id}/revoke`: người dùng xem phiên active của chính mình (chỉ metadata thời gian + IP đã làm sạch, không lộ `token_hash` hay raw token) và tự thu hồi phiên.
  - `GET /api/v1/auth/users`, `POST /api/v1/auth/users`, `PATCH /api/v1/auth/users/{user_id}`, `POST /api/v1/auth/users/{user_id}/revoke-sessions` (`admin` only): liệt kê/tìm/lọc/phân trang, tạo thành viên với mật khẩu tạm (`must_change_password=true`, hiển thị một lần ở UI quản trị khi chưa có email service), cập nhật vai trò/tên/khóa tài khoản có khóa hàng PostgreSQL `FOR UPDATE` chống race condition chặn khóa/hạ quyền admin hoạt động cuối cùng (`409 LAST_ADMIN_PROTECTED`), và tự động thu hồi toàn bộ phiên đang mở ngay khi khóa tài khoản.
