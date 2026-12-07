# Bàn Giao Task AUTH-QA-10 — Chốt PostgreSQL Thật, Tài Khoản Admin & Kiểm Thử An Toàn

- **Task ID:** `AUTH-QA-10` (**Priority:** `P0`)
- **Ngày cập nhật:** `2026-11-22` (`Asia/Saigon`)
- **Workspace:** `D:\luufilecode\DoAnTotNghiep`
- **Branch / HEAD:** `main`, HEAD `UNBORN`
- **Trạng thái hiện tại:** **`READY_FOR_REVIEW / LIVE_PG_VERIFIED`** (chưa USER_APPROVED, chưa `git commit`/`push`)
- **Baseline & Bằng chứng:**
  - [AUTH_QA_10_BASELINE.json](../evidence/AUTH_QA_10_BASELINE.json) → [AUTH_QA_10_START_SNAPSHOT.json](../evidence/AUTH_QA_10_START_SNAPSHOT.json) → [AUTH_QA_10_SOURCE_SNAPSHOT.json](../evidence/AUTH_QA_10_SOURCE_SNAPSHOT.json)
  - Review & kết quả: [AUTH_QA_10_REVIEW.md](../evidence/AUTH_QA_10_REVIEW.md), [AUTH_QA_10_RESULTS.json](../evidence/AUTH_QA_10_RESULTS.json)
  - Nhật ký tiến độ M0–M6: [progress/AUTH-QA-10.md](../progress/AUTH-QA-10.md)

---

## Kết quả tiếp tục sau khi có cấu hình PostgreSQL local

Người dùng đã cung cấp cấu hình qua helper. App DB `retail_decision_ai` migrate đến `20261122_0001`, admin đã tạo và đăng nhập thật; mật khẩu khởi tạo được giữ để người dùng tự đổi lần đầu. Full gate đạt **134 pytest (4 PG integration, không skip) + 22 Web unit + lint/typecheck/build**. **96 browser checks** trên stack thật đạt, gồm outage/recovery, session rotation và regression form hydration/logout. Account kiểm thử đã dọn, **26/26 file data/model giữ nguyên**, test DB không còn schema tạm.

Đã sửa thêm môi trường test launcher kế thừa DSN thật, trạng thái pending của trang auth được Next.js giữ lại và nguy cơ form submit trước hydration. Chi tiết file/lệnh/bằng chứng/giới hạn tại [AUTH_QA_10_LIVE_ACCEPTANCE.md](../evidence/AUTH_QA_10_LIVE_ACCEPTANCE.md) và [JSON](../evidence/AUTH_QA_10_LIVE_ACCEPTANCE.json). Web **http://127.0.0.1:3000/login**, API nội bộ8000, PG5433. Bước tiếp theo đề xuất là nghiệp vụ Sales; chưa tự triển khai trong lượt này.

**Các mục bên dưới là hồ sơ bàn giao trước khi có credential, được giữ làm lịch sử. Các trạng thái pending/NOT_CREATED và hướng dẫn mở khóa bên dưới không còn là hiện trạng local.**

## 1. Tóm Tắt Xử Lý R1–R3 & Hiện Trạng Trước / Sau

- **Trước `AUTH-QA-10` (`AUTH-09` review):**
  - Live `POST http://127.0.0.1:8000/api/v1/auth/login` trả **`503 AUTH_NOT_CONFIGURED`** (`admin` chưa được tạo).
  - `services/api/tests/auth/test_postgres_auth_integration.py` có `pytest.mark.skipif` che gate (`3 skipped` khi thiếu `TEST_DATABASE_URL`), chạy `TRUNCATE TABLE auth_sessions, auth_users RESTART IDENTITY CASCADE` và `downgrade base` không cô lập schema/database, và truyền DSN qua `ConfigParser` có thể gãy với ký tự `%`.
- **Đã hoàn tất trong `AUTH-QA-10`:**
  1. **Sửa R2 (Cô lập triệt để test PostgreSQL):** Tạo [services/api/tests/auth/pg_test_guard.py](../../../services/api/tests/auth/pg_test_guard.py) bắt buộc `TEST_DATABASE_URL` phải trỏ tới database tách biệt (`*_test` hoặc `test_*`, khác `DATABASE_URL` kể cả `localhost` vs `127.0.0.1`, cấm `postgres`/`template*`/`retail_decision_ai` và cấm pre-set `search_path`/`public`). Mọi test trong `test_postgres_auth_integration.py` tự tạo schema tạm sở hữu `auth_test_<16hex>`, xác minh `current_database()`/`current_schema()`, truyền connection + `target_schema` qua Alembic `config.attributes` ([migrations/env.py](../../../services/api/migrations/env.py), tránh lỗi `%` trong `ConfigParser` và thêm `redact_postgres_dsn` ở [app/db/session.py](../../../services/api/app/db/session.py)), gỡ bỏ hoàn toàn `TRUNCATE TABLE`, và chỉ dọn schema sở hữu qua `OwnedSchemaRegistry`. Bổ sung test `test_postgres_isolation_sentinel_leaves_public_and_other_schemas_intact`.
  2. **Sửa R3 (Bỏ gate xanh giả):** Gỡ `pytest.mark.skipif` khỏi `test_postgres_auth_integration.py`, đăng ký marker `postgres_integration` trong [services/api/pytest.ini](../../../services/api/pytest.ini), cập nhật [scripts/check.ps1](../../../scripts/check.ps1) bắt buộc `TEST_DATABASE_URL` khi chạy full gate (thất bại exit `1` rõ ràng với `PENDING_USER_ACTION` nếu thiếu, hỗ trợ `-EnvFile .env.auth.local` nạp an toàn qua Python `dotenv_values`, và tách rõ `-UnitOnly` không dùng để nghiệm thu Auth thật), đồng bộ [.github/workflows/ci.yml](../../../.github/workflows/ci.yml).
  3. **Sửa R1 & Bootstrap Guard:** Tạo [scripts/configure-auth-db.py](../../../scripts/configure-auth-db.py) hỗ trợ người dùng nhập mật khẩu PostgreSQL cục bộ qua `getpass` (cấm `--password` trên dòng lệnh, không ghi đè file có sẵn, encode `%`/`@`/`:`/Unicode qua `URL.create`, ghi riêng `DATABASE_URL` & `TEST_DATABASE_URL` vào `.env.auth.local`), và bổ sung `validate_bootstrap_password` trong [service.py](../../../services/api/app/modules/auth/service.py) / [cli.py](../../../services/api/app/modules/auth/cli.py) chặn mật khẩu bootstrap ngắn/yếu ngoài môi trường local loopback development.
- **Phần còn lại phụ thuộc thao tác người dùng (`PENDING_USER_ACTION`):**
  - Do môi trường tự động chưa có credential kết nối PostgreSQL 18 (`127.0.0.1:5433`, service `postgresql-x64-18`) và tuân thủ tuyệt đối quy tắc **không đoán/reset mật khẩu PostgreSQL hay sửa `pg_hba.conf`**, bước chạy `alembic upgrade head`, khởi tạo `admin` thật (`admin123`), 4 test PostgreSQL integration và E2E trình duyệt với DB thật **chưa thể chạy** nên `login` live hiện vẫn giữ **`503 AUTH_NOT_CONFIGURED`**.

---

## 2. Danh Sách Tệp Tạo Mới / Chỉnh Sửa

- **Scripts & Config:**
  - Tạo mới: `scripts/configure-auth-db.py`
  - Sửa: `scripts/check.ps1`, `.github/workflows/ci.yml`, `.gitignore`, `.env.example`
- **Backend PostgreSQL, Migrations & Auth CLI (`services/api/`):**
  - Sửa: `app/db/session.py`, `migrations/env.py`, `app/modules/auth/service.py`, `app/modules/auth/cli.py`, `pytest.ini`
- **Backend Tests (`services/api/tests/auth/`):**
  - Tạo mới: `pg_test_guard.py`, `test_pg_guard_and_bootstrap_policy.py`
  - Sửa: `test_postgres_auth_integration.py`
- **Web App:** Không sửa source Web; chỉ build lại `.next` và khởi động lại trên `:3000`.
- **Tài liệu, Tiến độ & Bằng chứng (`docs/`):**
  - Tạo mới: `docs/orchestration/progress/AUTH-QA-10.md`, `docs/orchestration/handovers/AUTH-QA-10.md`, `docs/orchestration/evidence/AUTH_QA_10_START_SNAPSHOT.json`, `docs/orchestration/evidence/AUTH_QA_10_SOURCE_SNAPSHOT.json`, `docs/orchestration/evidence/AUTH_QA_10_RESULTS.json`
  - Sửa: `docs/AUTHENTICATION.md`, `README.md`, `docs/PROJECT_STATUS.md`

---

## 3. Trạng Thái Cơ Sở Dữ Liệu, Schema Isolation & Tài Khoản

- **PostgreSQL native (`127.0.0.1:5433`, service `postgresql-x64-18`):** `Running` (`Automatic`), chưa có `DATABASE_URL` / `TEST_DATABASE_URL` hoặc `.env.auth.local`.
- **App DB mục tiêu:** `retail_decision_ai` — **CHƯA kết nối / CHƯA migrate** (`migration_revision: null`).
- **Test DB mục tiêu:** `retail_decision_ai_test` — schema tạm sở hữu `^auth_test_[0-9a-f]{16}$` đã kiểm chứng logic guard/cleanup/non-`public` ở tầng unit (`0` calls SQL nếu vi phạm); **chưa chạy trên PostgreSQL live** nên `sentinel_verified_on_live_pg: false`.
- **Tài khoản `admin` (`admin123`):** **`NOT_CREATED`** (tuyệt đối không giả tạo user qua harness in-memory hoặc sửa password DB).

---

## 4. Lệnh Đã Chạy & Kết Quả Kiểm Thử Thực Tế

| Hạng mục | Lệnh (`cwd`) | Exit | Kết quả thực tế |
|---|---|---|---|
| Helper DB check | `.\services\api\.venv\Scripts\python.exe scripts\configure-auth-db.py --check-only` (`root`) | `2` | **`PENDING_USER_ACTION`** — in hướng dẫn chạy tại terminal cục bộ, không rò secret |
| Full Gate không `TEST_DATABASE_URL` | `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check.ps1` (`root`) | `1` | **FAIL CLOSED đúng thiết kế** — chặn gate xanh giả với `PENDING_USER_ACTION` |
| PG Integration không `TEST_DATABASE_URL` | `.\.venv\Scripts\python.exe -m pytest -v --strict-markers tests/auth/test_postgres_auth_integration.py` (`services/api`) | `1` | **`1 failed, 3 errors, 0 skipped`** — không còn silent skip |
| Unit-only Check (`-UnitOnly`) | `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check.ps1 -UnitOnly` (`root`) | `0` | **`129 passed, 4 deselected`** pytest (`postgres_integration` deselected — **KHÔNG hợp lệ để nghiệm thu Auth thật**); **`22 passed`** Web unit; `lint` `0`; `typecheck` `0`; `next build` `16/16` routes |
| Live Canonical Probe | `GET :8000/health`, `GET :3000/health`, `POST :8000/api/v1/auth/login` | `0` | `/health` `200` (`IMPLEMENTED`), `login` trả **`503 AUTH_NOT_CONFIGURED`** |
| Playwright Live Browser | `playwright-cli -s=authqa10live run-code --filename=apps/web/tests/e2e/auth-09.playwright.txt` (`root`) | `0` | **`97/97` checks PASS, `0` `pageErrors`** (live `401`/`403`/redirects/`503` UI/forged-cookie fail-closed + `2` `MOCK_FOR_TEST_ONLY` `page.route` alerts `401`/`429`) |
| Real PG Authenticated Browser E2E | — | — | **`NOT_RUN / PENDING_USER_ACTION`** |
| Data/Model Integrity | SHA-256 `26/26` tệp vs `AUTH_QA_10_BASELINE.json` | `0` | **`26/26` khớp, `0` sai khác** |

---

## 5. Điểm Truy Cập Local & Tình Trạng Bảo Toàn Dữ Liệu

- **Web App đang chạy:** [http://127.0.0.1:3000/login](http://127.0.0.1:3000/login) (`task-558`).
- **FastAPI Backend đang chạy:** `http://127.0.0.1:8000` (`task-557`).
- **Tài khoản khởi tạo & first-change:** Chưa kích hoạt được trên PG thật (`login` trả `503 AUTH_NOT_CONFIGURED`). Không có thay đổi nào tới `data/` hay `data/models/` (`26/26` hash giữ nguyên), không dùng cổng preview 3001/8001, và `.playwright-cli/` đã dọn sạch.

---

## 6. Việc Người Dùng Cần Làm Ngay Để Mở Khóa Gate PostgreSQL Thật

> **Lưu ý:** Không đề xuất hoặc triển khai `SALES` khi gate Auth + PostgreSQL thật chưa pass. Chỉ thực hiện trong PowerShell cục bộ (không dán mật khẩu lên chat):

1. Tạo `.env.auth.local` và hai database `retail_decision_ai` / `retail_decision_ai_test` trên PostgreSQL 18 `:5433`:
   ```powershell
   .\services\api\.venv\Scripts\python.exe scripts\configure-auth-db.py --host 127.0.0.1 --port 5433 --user postgres --create-dbs
   ```
   *(Nếu bạn đã có 2 DB sẵn với một user riêng, bỏ `--create-dbs` và truyền `--user <ten_user_cua_ban>`.)*
2. Chạy **full gate (bắt buộc 4 test PG integration chạy thật, `0` skipped)**:
   ```powershell
   .\scripts\check.ps1 -EnvFile .env.auth.local
   ```
3. Nạp `DATABASE_URL` từ `.env.auth.local`, chạy Alembic migration lên DB app `retail_decision_ai` và khởi tạo tài khoản ứng dụng `admin` (`admin123`):
   ```powershell
   Push-Location services/api
   .\.venv\Scripts\python.exe -c "import os, subprocess, sys; from dotenv import dotenv_values; env = {**os.environ, **{k: v for k, v in dotenv_values('../../.env.auth.local').items() if v}}; raise SystemExit(subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], env=env).returncode)"
   .\.venv\Scripts\python.exe -c "import os, subprocess, sys; from dotenv import dotenv_values; env = {**os.environ, **{k: v for k, v in dotenv_values('../../.env.auth.local').items() if v}}; raise SystemExit(subprocess.run([sys.executable, '-m', 'app.modules.auth.cli', 'create-admin', '--username', 'admin'], env=env).returncode)"
   # Khi CLI nhắc nhập mật khẩu khởi tạo local, gõ: admin123
   Pop-Location
   ```
4. Dừng hai tiến trình hiện tại trên `:8000` và `:3000` rồi chạy lại với `.env.auth.local`:
   ```powershell
   .\scripts\dev.ps1 -ApiEnvFile .env.auth.local
   ```
5. Mở [http://127.0.0.1:3000/login](http://127.0.0.1:3000/login), đăng nhập `admin` / `admin123` (hệ thống sẽ chuyển sang `/change-password` để bạn đổi mật khẩu mới >= 12 ký tự và mở toàn bộ 14 API nghiệp vụ).
