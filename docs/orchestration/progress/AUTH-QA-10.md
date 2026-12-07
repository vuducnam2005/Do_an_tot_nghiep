# Tiến Độ Thực Hiện Task AUTH-QA-10 — Chốt PostgreSQL Thật, Tài Khoản Admin & Kiểm Thử An Toàn

> **Kết quả tiếp tục ngày 2026-11-22 — READY_FOR_REVIEW / LIVE_PG_VERIFIED:** Hai DB PostgreSQL `:5433` đã kết nối thật. App migration `20261122_0001` đã chạy và admin đã tạo, mật khẩu giữ nguyên, `must_change_password=true`. Đã sửa test launcher kế thừa DSN, pending state được cache và form submit trước hydration. Full gate **134 pytest (4 PG, 0 skip) +22 Web unit +lint/typecheck/build** đạt; **96 browser checks thật** đạt, gồm outage/recovery và login/logout nhiều lần. Account tạm và schema test đã dọn; data/model **26/26** khớp baseline. [Báo cáo live](../evidence/AUTH_QA_10_LIVE_ACCEPTANCE.md). Những mốc pending credential phía dưới là lịch sử trước lần tiếp tục này.

- **Task ID:** `AUTH-QA-10`
- **Ưu tiên:** `P0`
- **Timezone:** `Asia/Saigon` (`+07:00`)
- **Workspace:** `D:\luufilecode\DoAnTotNghiep`
- **Branch / HEAD:** `main`, `UNBORN`
- **Trạng thái hiện tại:** `READY_FOR_REVIEW / LIVE_PG_VERIFIED`; chưa USER_APPROVED/commit/push. Các mốc M0–M6 dưới đây ghi lại lần xử lý trước khi người dùng cung cấp credential.

---

## M0 — Baseline, Tái Hiện Runtime & Kiểm Toán Fixture Phá Hủy

- **Thời điểm cập nhật:** `2026-11-22T19:31:00+07:00`
- **Đã làm:**
  1. Đọc theo đúng thứ tự: `AGENTS.md`, `apps/web/AGENTS.md`, `docs/orchestration/{PROJECT_CONTEXT,CURRENT_STATE,TASK_BOARD,HANDOFF_PROTOCOL}.md`, `handovers/AUTH-09.md`, `progress/AUTH-09.md`, `evidence/{AUTH_09_RESULTS.json,AUTH_QA_10_REVIEW.md,POST_AUTH_09_LIVE_REVIEW.json,AUTH_QA_10_BASELINE.json}`, backend DB/auth/migrations/tests (`session.py`, `env.py`, `alembic.ini`, `service.py`, `cli.py`, `test_postgres_auth_integration.py`, `conftest.py`, `pytest.ini`), Web BFF/auth guards/E2E (`bff.ts`, `redirect.ts`, `server.ts`, `route.ts`, `client.ts`, `auth-09*.playwright.txt`), CI/Compose/docs (`ci.yml`, `compose.postgres.yml`, `.env.example`, `.gitignore`, `docs/AUTHENTICATION.md`, `README.md`, `docs/PROJECT_STATUS.md`).
  2. Kiểm tra môi trường PostgreSQL & env:
     - Dịch vụ native `postgresql-x64-18` đang `Running` (`Automatic`) trên cổng `5433`.
     - Docker engine không chạy (`docker info` exit `1`).
     - Không có `DATABASE_URL`, `TEST_DATABASE_URL`, `PGPASSWORD`, `PGPASSFILE`, `%APPDATA%\postgresql\pgpass.conf`, `.env` hay `.env.auth.local`.
  3. Đối chiếu SHA-256 `26/26` tệp `protected_analytical_data` với `AUTH_QA_10_BASELINE.json` (`0` mismatches) và lưu `docs/orchestration/evidence/AUTH_QA_10_START_SNAPSHOT.json`.
  4. Tái hiện trạng thái live: `GET /health` trên `:8000` và `:3000` trả `200` (`auth_status="IMPLEMENTED"`), `POST http://127.0.0.1:8000/api/v1/auth/login` trả **`503 AUTH_NOT_CONFIGURED`**.
  5. Kiểm toán các điểm phá hủy / che gate trong `services/api/tests/auth/test_postgres_auth_integration.py`:
     - Dòng `26`: `pytest.mark.skipif(not RAW_TEST_DATABASE_URL, ...)` khiến gate có thể báo pass khi 3 PG tests bị skip.
     - Dòng `40`: `cfg.set_main_option("sqlalchemy.url", dsn)` qua `ConfigParser` có thể lỗi nếu password chứa `%`.
     - Dòng `48`, `67`: `command.upgrade(cfg, "head")` và `command.downgrade(cfg, "base")` chạy thẳng lên namespace mặc định của `TEST_DATABASE_URL` mà không xác minh test DB riêng hay schema tạm sở hữu.
     - Dòng `52`: `TRUNCATE TABLE auth_sessions, auth_users RESTART IDENTITY CASCADE` chạy trực tiếp mà không khóa DB/schema test.
  6. Chốt allowlist tài nguyên test cho `M1`: chỉ tạo/xóa schema tạm dạng `^auth_test_[0-9a-f]{16}$` trong cơ sở dữ liệu kiểm thử tách biệt (`*_test` / `test_*`, khác `DATABASE_URL` và không thuộc DB hệ thống/`retail_decision_ai`), lưu quyền sở hữu theo `run_id` qua `OwnedSchemaRegistry`.
- **File đã tạo/sửa:**
  - Tạo mới: `docs/orchestration/evidence/AUTH_QA_10_START_SNAPSHOT.json`, `docs/orchestration/progress/AUTH-QA-10.md`
- **Lệnh đã chạy:**
  - Kiểm tra env PG & `Get-Service -Name "postgresql*"` (`Running`, `Automatic`, env/file credential đều `False`, exit `0`)
  - `docker info --format '{{.ServerVersion}}'` (`DOCKER_EXIT=1`)
  - Script Python đối soát 26 file `protected_analytical_data` (`M0_PROTECTED: count=26 mismatches=0`, exit `0`)
  - `Invoke-RestMethod http://127.0.0.1:8000/health`, `http://127.0.0.1:3000/health` & `httpx.post('http://127.0.0.1:8000/api/v1/auth/login', ...)` (`503 AUTH_NOT_CONFIGURED`, exit `0`)
  - `git check-ignore -v .env.auth.local` (`.gitignore:32:.env.*.local`, exit `0`)
- **Blocker / `PENDING_USER_ACTION`:**
  - Chưa có credential PostgreSQL (`DATABASE_URL` / `TEST_DATABASE_URL`) cho `postgresql-x64-18` (`:5433`), nên chưa chạy `test_postgres_auth_integration.py` và chưa thể tạo tài khoản `admin`.
- **Bước tiếp theo:**
  - Thực hiện **M1**: bổ sung `redact_postgres_dsn` và giữ `options` trong `app/db/session.py`, cập nhật `migrations/env.py` nhận `connection`/`target_schema`/`database_url` qua `config.attributes`, tạo `tests/auth/pg_test_guard.py`, viết lại `tests/auth/test_postgres_auth_integration.py` với schema tạm cô lập `auth_test_<hex>` + bỏ `skipif` + thêm sentinel test, đăng ký marker trong `pytest.ini`, thêm bootstrap local-dev guard (`service.py` / `cli.py`), và tạo `tests/auth/test_pg_guard_and_bootstrap_policy.py`.

---

## M1 — Cô Lập Test PostgreSQL & Bỏ Gate Xanh Giả (R2 & R3)

- **Thời điểm cập nhật:** `2026-11-22T19:35:00+07:00`
- **Đã làm:**
  1. Cập nhật `services/api/app/db/session.py`: thêm `redact_postgres_dsn(raw_url)` (dùng `make_url().render_as_string(hide_password=True)`, không bao giờ in password) và bảo toàn `options` qua `normalize_postgres_dsn`.
  2. Cập nhật `services/api/migrations/env.py`: hỗ trợ `config.attributes` (`connection`, `target_schema`, `database_url`, `skip_logging_config`), validate `_SCHEMA_NAME_RE`, gắn `version_table_schema=target_schema`, tránh đưa DSN có `%` qua `ConfigParser.set_main_option`.
  3. Tạo `services/api/tests/auth/pg_test_guard.py`: `UnsafeTestDatabaseError`, `validate_test_database_url` (chặn DB rỗng, non-PG, `postgres`/`template*`/`retail_decision_ai`, DB không mang hậu tố `_test`/`test_`, DB trùng `DATABASE_URL` kể cả `localhost` vs `127.0.0.1`, và `options` đặt `search_path`/`public`; không có cờ bypass), `build_schema_scoped_dsn` (`-csearch_path=<schema>`, không fallback `public`), `OwnedSchemaRegistry`, `create_owned_test_schema` và `drop_owned_test_schema` (khóa regex `^(auth_test|auth_sentinel)_[0-9a-f]{16}$`, kiểm tra chủ sở hữu `run_id` và `SELECT current_database()` trước `DROP SCHEMA CASCADE`).
  4. Đăng ký marker `postgres_integration` trong `services/api/pytest.ini`.
  5. Viết lại `services/api/tests/auth/test_postgres_auth_integration.py`: gỡ hoàn toàn `pytest.mark.skipif(...)` và `TRUNCATE TABLE ...`, gắn `pytestmark = pytest.mark.postgres_integration`, fail rõ với `PENDING_USER_ACTION / CONFIG_MISSING` nếu thiếu `TEST_DATABASE_URL`, chạy toàn bộ migration/lifecycle bên trong schema tạm `auth_test_<16hex>` sở hữu, và bổ sung test `test_postgres_isolation_sentinel_leaves_public_and_other_schemas_intact`.
  6. Bổ sung bootstrap local-dev password policy guard trong `services/api/app/modules/auth/service.py` (`is_local_dev_target`, `validate_bootstrap_password` không hardcode mật khẩu khởi tạo và không có flag bypass) và gọi trước kết nối DB trong `services/api/app/modules/auth/cli.py`.
  7. Tạo bộ test đơn vị không cần DB `services/api/tests/auth/test_pg_guard_and_bootstrap_policy.py` kiểm tra guard từ chối URL/schema không an toàn trước khi gọi `create_engine`/`DROP`, xử lý password `%`/`@`/`:`/Unicode không rò secret, guard bootstrap production/remote và subprocess `test_postgres_auth_integration.py` exit nonzero (`0` skipped) khi thiếu `TEST_DATABASE_URL`.
- **File đã tạo/sửa:**
  - Sửa: `services/api/app/db/session.py`, `services/api/migrations/env.py`, `services/api/pytest.ini`, `services/api/app/modules/auth/service.py`, `services/api/app/modules/auth/cli.py`, `services/api/tests/auth/test_postgres_auth_integration.py`
  - Tạo mới: `services/api/tests/auth/pg_test_guard.py`, `services/api/tests/auth/test_pg_guard_and_bootstrap_policy.py`
- **Lệnh đã chạy:**
  - `.\.venv\Scripts\python.exe -m pytest -v --strict-markers -m "not postgres_integration" tests/auth` (`cwd = services/api`, exit `0`, **`23 passed, 4 deselected`**)
  - `.\.venv\Scripts\python.exe -m pytest -v --strict-markers tests/auth/test_postgres_auth_integration.py` (`cwd = services/api`, exit `1`, **`1 failed, 3 errors, 0 skipped`** — fail rõ `PENDING_USER_ACTION / CONFIG_MISSING`)
- **Blocker / `PENDING_USER_ACTION`:**
  - `4` test `postgres_integration` fail đúng thiết kế vì chưa có `TEST_DATABASE_URL` thực.
- **Bước tiếp theo:**
  - Hoàn thiện **M2** (`scripts/configure-auth-db.py`, `.gitignore`, `.env.example`, kiểm tra `--check-only`).

---

## M2 — Helper Thiết Lập Kết Nối Cục Bộ An Toàn (`scripts/configure-auth-db.py`)

- **Thời điểm cập nhật:** `2026-11-22T19:41:30+07:00`
- **Đã làm:**
  1. Tạo `scripts/configure-auth-db.py`: `argparse(allow_abbrev=False)` từ chối `--password` trên dòng lệnh, nhận mật khẩu PostgreSQL qua `--password-env` / `PGPASSWORD` / `PGPASSFILE` / `getpass` tại terminal cục bộ, build URL an toàn qua `sqlalchemy.engine.URL.create`, tách biệt `retail_decision_ai` và `retail_decision_ai_test`, tùy chọn `--create-dbs` chỉ tạo hai DB mới nếu thiếu (không `ALTER ROLE`), từ chối ghi đè file `.env.auth.local` đã tồn tại, không in DSN/password, và exit `2` kèm hướng dẫn một lần `PENDING_USER_ACTION` khi thiếu credential trong non-TTY.
  2. Cập nhật `.gitignore` (thêm tường minh `.env.auth.local`) và `.env.example`.
  3. Bổ sung unit tests cho `scripts/configure-auth-db.py` trong `services/api/tests/auth/test_pg_guard_and_bootstrap_policy.py`.
- **File đã tạo/sửa:**
  - Tạo mới: `scripts/configure-auth-db.py`
  - Sửa: `.gitignore`, `.env.example`, `services/api/tests/auth/test_pg_guard_and_bootstrap_policy.py`
- **Lệnh đã chạy:**
  - `.\services\api\.venv\Scripts\python.exe scripts\configure-auth-db.py --check-only` (`cwd = D:\luufilecode\DoAnTotNghiep`, exit `2`, in đúng hướng dẫn `PENDING_USER_ACTION`, `0` secret rò rỉ)
- **Blocker / `PENDING_USER_ACTION`:**
  - Môi trường tự động không có mật khẩu PostgreSQL `:5433` để chạy tạo DB và ghi `.env.auth.local`; người dùng cần chạy lệnh helper một lần tại PowerShell cục bộ.

---

## M3 & M4 — Migration/Bootstrap Gate, Explicit `-EnvFile` Trong `scripts/check.ps1` & CI

- **Thời điểm cập nhật:** `2026-11-22T19:43:00+07:00`
- **Đã làm:**
  1. Cập nhật `scripts/check.ps1`: hỗ trợ `-EnvFile <path>` (nạp qua Python `dotenv_values`, ưu tiên process env, không parse/eval dotenv trong PowerShell) và `-UnitOnly`; chế độ mặc định bắt buộc có `TEST_DATABASE_URL` và chạy toàn bộ `pytest -v --strict-markers` (`0` skip), trả exit `1` nếu thiếu `TEST_DATABASE_URL` hoặc thiếu file `-EnvFile`.
  2. Cập nhật `.github/workflows/ci.yml`: kiểm tra `alembic heads` (không ghi vào `public` của DB test) rồi chạy `pytest -v --strict-markers` với PostgreSQL service & `TEST_DATABASE_URL`.
  3. Bổ sung regression test cho gate `scripts/check.ps1` trong `services/api/tests/auth/test_pg_guard_and_bootstrap_policy.py`.
  4. **Về M3 (chạy migration & bootstrap `admin` thật):** Chưa thể chạy trên PostgreSQL 18 `:5433` do chưa có credential `DATABASE_URL` trong môi trường (`PENDING_USER_ACTION`); tuyệt đối không đoán mật khẩu hoặc giả mạo kết nối.
- **File đã tạo/sửa:**
  - Sửa: `scripts/check.ps1`, `.github/workflows/ci.yml`, `services/api/tests/auth/test_pg_guard_and_bootstrap_policy.py`
- **Lệnh đã chạy & kết quả:**
  - `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check.ps1` (không `TEST_DATABASE_URL`: exit `1`, in `PENDING_USER_ACTION` rõ ràng — xác nhận không còn pass giả)
  - `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check.ps1 -UnitOnly` (exit `0`: `[1/5]` pytest **`129 passed, 4 deselected, 0 failed, 0 skipped`**; `[2/5]` Web unit **`22 passed, 0 failed`**; `[3/5]` lint `0` errors; `[4/5]` typecheck `0` errors; `[5/5]` build `16/16` routes; có cảnh báo rõ đây là `UNIT-ONLY MODE`, **KHÔNG hợp lệ để nghiệm thu Auth/PG thật**)
- **Blocker / `PENDING_USER_ACTION`:**
  - `4` test PostgreSQL integration (`test_postgres_auth_integration.py`) + `alembic upgrade head` app DB + bootstrap `admin` (`admin123`) trên `:5433` đang chờ `.env.auth.local`.

---

## M5 — Runtime Canonical `:8000` / `:3000` & Kiểm Thử Trình Duyệt Hiện Hành

- **Thời điểm cập nhật:** `2026-11-22T19:46:30+07:00`
- **Đã làm:**
  1. Dừng sạch hai daemon dự án cũ trên `:8000` (`task-375`, PID `16644`) và `:3000` (`task-376`, PID `11296`), giữ nguyên PostgreSQL native `postgresql-x64-18` (`:5433`, PID `5848`).
  2. Khởi chạy lại FastAPI (`127.0.0.1:8000`, `task-557`, PID `26736`) và Next.js production build mới (`127.0.0.1:3000`, `task-558`).
  3. Xác minh `GET http://127.0.0.1:8000/health` và `GET http://127.0.0.1:3000/health` (`200`, `auth_status="IMPLEMENTED"`), chạy `playwright-cli` kiểm tra toàn bộ luồng sống trên `:3000` / `:8000` (`apps/web/tests/e2e/auth-09.playwright.txt`): **`97/97` checks pass, `0` `pageErrors`** (gồm `401` cho 15 route ở cả `:8000` và `:3000`, `403 REQUEST_ORIGIN_REJECTED`, redirect 10 route về `/login`, `/login` UI/focus/responsive, `503` thực khi DB chưa cấu hình, fail-closed `AuthServiceUnavailable` khi cookie giả, và `2` `MOCK_FOR_TEST_ONLY` fault checks cho alert `401`/`429`), và dọn sạch `.playwright-cli/`.
  4. **Luồng authenticated PostgreSQL thật (`login -> change-password -> dashboard -> reload -> logout` và `admin` first-login probe):** Chưa thể chạy trên DB thật (`PENDING_USER_ACTION / LIVE_PG_NOT_VERIFIED`) do chưa có credential cho `:5433`; tuyệt đối không thay thế bằng harness in-memory hay mock login để đánh dấu đạt gate này.
- **File đã tạo/sửa:** Không sửa thêm file UI trong `M5`.
- **Lệnh đã chạy:**
  - `manage_task` `kill` (`task-375`, `task-376`) + `Get-NetTCPConnection -LocalPort 3000,8000,5433`
  - `Invoke-RestMethod http://127.0.0.1:8000/health`, `http://127.0.0.1:3000/health` (`200`)
  - `playwright-cli -s=authqa10live run-code --filename=apps/web/tests/e2e/auth-09.playwright.txt` (exit `0`, `97/97` pass, `0` pageErrors)
- **Blocker / `PENDING_USER_ACTION`:**
  - Chưa chạy được real PostgreSQL authenticated browser E2E & admin login probe do thiếu `.env.auth.local`.

---

## M6 — Tài Liệu, Đối Soát Baseline & Bàn Giao Cuối Đợt

- **Thời điểm cập nhật:** `2026-11-22T19:48:00+07:00`
- **Đã làm:**
  1. Cập nhật [docs/AUTHENTICATION.md](../../AUTHENTICATION.md), [README.md](../../../README.md) và [docs/PROJECT_STATUS.md](../../PROJECT_STATUS.md) phản ánh chính xác `scripts/configure-auth-db.py`, `.env.auth.local`, schema tạm `auth_test_<16hex>`, `scripts/check.ps1 -EnvFile` vs `-UnitOnly`, và trạng thái `PENDING_USER_ACTION / LIVE_PG_NOT_VERIFIED` (giữ nguyên toàn bộ bằng chứng lịch sử `AUTH-09`).
  2. Đối chiếu `26/26` tệp `data/` và `data/models/` với `AUTH_QA_10_BASELINE.json` (`0` mismatches), tạo `AUTH_QA_10_SOURCE_SNAPSHOT.json` và `AUTH_QA_10_RESULTS.json`.
  3. Hoàn thiện [docs/orchestration/handovers/AUTH-QA-10.md](../handovers/AUTH-QA-10.md) theo đúng cấu trúc Section M. Không tự đánh dấu `READY_FOR_REVIEW` và không đề xuất mở `SALES` khi gate PostgreSQL thật chưa đạt.
