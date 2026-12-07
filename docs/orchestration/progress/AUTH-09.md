# Tiến Độ Thực Hiện Task AUTH-09 — PostgreSQL, Đăng Nhập Thật & Tài Khoản Quản Trị

- **Task ID:** `AUTH-09`
- **Ưu tiên:** `P0`
- **Timezone:** `Asia/Saigon` (`+07:00`)
- **Workspace:** `D:\luufilecode\DoAnTotNghiep`
- **Branch / HEAD:** `main`, `UNBORN`
- **Trạng thái hiện tại:** `CODE_AND_OFFLINE_CHECKS_PASS__LIVE_PG_PENDING_USER_ACTION` (đã hoàn tất toàn bộ `M0`–`M6`; 3 test PostgreSQL live + chạy migration/bootstrap `admin` thật giữ `PENDING_USER_ACTION` chờ cung cấp `DATABASE_URL` / `TEST_DATABASE_URL` cho PostgreSQL 18 `:5433`)

---

## M0 — Baseline, Kết Nối PostgreSQL & Kế Hoạch Migration

- **Thời điểm cập nhật:** `2026-11-22T18:35:00+07:00`
- **Đã làm:**
  1. Đọc đầy đủ quy tắc trung tâm (`AGENTS.md`, `apps/web/AGENTS.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`, `docs/REPOSITORY_STRUCTURE.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`), tài liệu điều phối (`PROJECT_CONTEXT.md`, `CURRENT_STATE.md`, `TASK_BOARD.md`, `HANDOFF_PROTOCOL.md`, `LOCAL_PORT_08_RESULTS.json`, `AUTH_09_PRECHECK.json`, `AUTH_09_BASELINE.json`, `BRAND-UI-07.md`, `DS-06.md`), Next.js 16 local docs (`authentication.md`, `authentication-with-cache-components.md`, `route.md`, `cookies.md`), và các module Backend/Frontend chịu tác động.
  2. Đối chiếu toàn bộ `26/26` tệp `protected_analytical_data` với `AUTH_09_BASELINE.json`: khớp SHA-256 `100%` (`mismatches: 0`), lưu kết quả tại `docs/orchestration/evidence/AUTH_09_START_SNAPSHOT.json`.
  3. Kiểm tra các tiến trình & cổng đang chạy:
     - `:3000`: Web Next.js `next start --hostname 127.0.0.1 --port 3000` (`PID 15056`, `node.exe`).
     - `:8000`: FastAPI `uvicorn app.main:app --host 127.0.0.1 --port 8000` (`PID 8312`, `python.exe`; parent `api_pid 3440` trong `tmp/runtime/servers.json`).
     - `:5433`: PostgreSQL 18 native service `postgresql-x64-18` đang `Running` (`Automatic`, `PID 5848`, `postgres.exe`).
  4. Kiểm tra kết nối không tương tác tới PostgreSQL native `:5433`:
     - `pg_isready.exe -h 127.0.0.1 -p 5433` -> `127.0.0.1:5433 - accepting connections` (exit `0`).
     - `psql.exe -h 127.0.0.1 -p 5433 -U postgres -d postgres -w -c "SELECT 1;"` -> `fe_sendauth: no password supplied` (exit `2`).
     - Không có biến môi trường `PG*`, `DB*`, `DATABASE_URL`, `TEST_DATABASE_URL` trong process/User/Machine env và chưa có tệp `.env` ở repo root (chỉ có `.env.example`). Không đoán hoặc reset mật khẩu PostgreSQL.
  5. Chốt kế hoạch migration an toàn: Alembic tạo mới duy nhất hai bảng `auth_users` và `auth_sessions` kèm constraints và indexes cần thiết; không `DROP`/`TRUNCATE`/reset bảng hay dữ liệu khác.
- **File đã tạo/sửa:**
  - Tạo mới: `docs/orchestration/evidence/AUTH_09_START_SNAPSHOT.json`
  - Tạo mới: `docs/orchestration/progress/AUTH-09.md`
- **Lệnh đã chạy:**
  - `git status --short` (`cwd = D:\luufilecode\DoAnTotNghiep`, exit `0`)
  - `Get-Service -Name "postgresql-x64-18"` (`Running`, `Automatic`)
  - `Get-NetTCPConnection -State Listen -LocalPort 3000,8000,5433` (`PID 15056`, `PID 8312`, `PID 5848`)
  - `"C:\Program Files\PostgreSQL\18\bin\pg_isready.exe" -h 127.0.0.1 -p 5433` (exit `0`, `accepting connections`)
  - `"C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -p 5433 -U postgres -d postgres -w -c "SELECT 1;"` (exit `2`, `fe_sendauth: no password supplied`)
  - Tạo snapshot 26 tệp dữ liệu/model qua `.venv\Scripts\python.exe` (exit `0`, `26` tệp, `0` mismatches)
- **Blocker / PENDING_USER_ACTION:**
  - `PENDING_USER_ACTION` cho kết nối live tới PostgreSQL 18 tại `127.0.0.1:5433` vì máy chưa cung cấp `DATABASE_URL` / `TEST_DATABASE_URL` (hoặc credential/database dành cho app & test). Theo chỉ dẫn nhiệm vụ, tiếp tục triển khai toàn bộ M1–M6 độc lập (ORM, Alembic migrations, Auth service/API, BFF, UI, tests cô lập & PostgreSQL integration tests sẵn sàng chạy ngay khi có `TEST_DATABASE_URL`), và ghi rõ nếu kết nối DB live vẫn thiếu ở bước nghiệm thu cuối.
- **Bước tiếp theo:**
  - Thực hiện **M1**: pin và cài đặt `sqlalchemy==2.0.36`, `alembic==1.14.0`, `psycopg[binary]==3.2.3`, `argon2-cffi==23.1.0`; tạo `app/db/` (`Base`, `session_scope`, `normalize_postgres_dsn`), `app/modules/auth/models.py`, cấu hình `Settings` & error codes, và Alembic migration `20261122_0001_create_auth_users_and_sessions.py`.

---

## M1 — Tầng PostgreSQL, Mô Hình Auth & Alembic Migrations

- **Thời điểm cập nhật:** `2026-11-22T18:37:00+07:00`
- **Đã làm:**
  1. Pin các thư viện tương thích với stack hiện hữu trong `services/api/requirements.txt` và cài đặt vào `services/api/.venv`: `sqlalchemy==2.0.36`, `alembic==1.14.0`, `psycopg[binary]==3.2.3`, `argon2-cffi==23.1.0`.
  2. Cập nhật `services/api/app/core/config.py` thêm `database_url` (`repr=False`, đọc từ `DATABASE_URL`, không tự nạp `.env` khi import).
  3. Cập nhật `services/api/app/core/errors.py` bổ sung `AuthenticationRequiredError` (`401 AUTHENTICATION_REQUIRED` kèm header `WWW-Authenticate: Bearer`), `InvalidCredentialsError` (`401 INVALID_CREDENTIALS`), `PasswordChangeRequiredError` (`403 PASSWORD_CHANGE_REQUIRED`), `AuthRateLimitedError` (`429 AUTH_RATE_LIMITED`), `AuthNotConfiguredError` (`503 AUTH_NOT_CONFIGURED`), `DatabaseUnavailableError` (`503 DATABASE_UNAVAILABLE`).
  4. Tạo tầng Operational PostgreSQL tại `services/api/app/db/{__init__.py,base.py,session.py}`: `normalize_postgres_dsn` chỉ chấp nhận PostgreSQL (fail-closed với mọi DSN rỗng hoặc `sqlite://`), `get_engine` thread-safe với `pool_pre_ping=True`, `session_scope` và `get_db_session` rollback/close và map `SQLAlchemyError` thành `503 DATABASE_UNAVAILABLE` không lộ DSN/SQL.
  5. Tạo ORM `AuthUser` (`auth_users` với `CheckConstraint` username normalized) và `AuthSession` (`auth_sessions` với `token_hash` unique và 2 indexes lookup/revocation) tại `services/api/app/modules/auth/models.py`.
  6. Tạo cấu hình Alembic `services/api/alembic.ini`, `services/api/migrations/{env.py,script.py.mako}` và migration `20261122_0001_create_auth_users_and_sessions.py`; xác minh `alembic heads` và SQL DDL offline.
- **File đã tạo/sửa:**
  - Sửa: `services/api/requirements.txt`, `services/api/app/core/config.py`, `services/api/app/core/errors.py`
  - Tạo mới: `services/api/app/db/__init__.py`, `services/api/app/db/base.py`, `services/api/app/db/session.py`, `services/api/app/modules/auth/__init__.py`, `services/api/app/modules/auth/models.py`, `services/api/alembic.ini`, `services/api/migrations/env.py`, `services/api/migrations/script.py.mako`, `services/api/migrations/versions/20261122_0001_create_auth_users_and_sessions.py`
- **Lệnh đã chạy:**
  - `services\api\.venv\Scripts\python.exe -m pip install -r services/api/requirements.txt` (`cwd = D:\luufilecode\DoAnTotNghiep`, exit `0`)
  - `.\.venv\Scripts\python.exe -m alembic heads` & `alembic upgrade head --sql` (`cwd = services/api`, exit `0`)
- **Blocker / PENDING_USER_ACTION:**
  - Chưa chạy `alembic upgrade head` online lên PostgreSQL 18 (`:5433`) vì chưa có `DATABASE_URL` live trong môi trường.
- **Bước tiếp theo:**
  - Thực hiện **M2**: schemas chuẩn hóa username/password, `LocalLoginRateLimiter`, Argon2id hashing/verify + dummy verify, opaque 32-byte session token (SHA-256 hash, TTL 8h), transaction xoay mật khẩu/thu hồi phiên, và CLI bootstrap `app.modules.auth.cli create-admin`.

---

## M2 — Auth Service, Phiên Xác Thực, Rate Limiter & Bootstrap CLI

- **Thời điểm cập nhật:** `2026-11-22T18:38:30+07:00`
- **Đã làm:**
  1. Tạo `services/api/app/modules/auth/schemas.py`: `normalize_username` (`trim`/`lower`, không bắt email, hỗ trợ `admin`), `LoginRequest`/`ChangePasswordRequest` (`extra="forbid"`, không trim mật khẩu, từ chối null byte, yêu cầu mật khẩu mới `>= 12` ký tự và khác mật khẩu cũ), `AuthUserPublic`, `LoginResponse`, `LogoutResponse`.
  2. Tạo `services/api/app/modules/auth/rate_limiter.py`: `LocalLoginRateLimiter` (`OrderedDict` bounded `2048` keys, thread-safe, tối đa `5` thất bại/`15` phút theo `(username, client_ip)`, inject được `clock` cho test).
  3. Tạo `services/api/app/modules/auth/service.py`: băm mật khẩu bằng **Argon2id** (`argon2.PasswordHasher(type=Type.ID)`), dummy Argon2id verification khi user không tồn tại/inactive, tạo opaque Bearer token `32` bytes (`secrets.token_urlsafe(32)`), chỉ lưu SHA-256 hash vào DB, TTL tuyệt đối `8` giờ, `bootstrap_admin_user` idempotent (không reset/nâng quyền nếu đã tồn tại, xử lý race `IntegrityError`), `change_user_password` xoay mật khẩu + xóa `must_change_password` + thu hồi mọi phiên cũ + cấp `1` phiên mới trong cùng transaction.
  4. Tạo `services/api/app/modules/auth/cli.py`: lệnh `python -m app.modules.auth.cli create-admin --username ...` đọc mật khẩu qua env (`AUTH_BOOTSTRAP_PASSWORD`) hoặc `getpass`, không nhận mật khẩu qua CLI argument, không tự migrate/create_all và không in secret/DSN.
- **File đã tạo/sửa:**
  - Tạo mới: `services/api/app/modules/auth/schemas.py`, `services/api/app/modules/auth/rate_limiter.py`, `services/api/app/modules/auth/service.py`, `services/api/app/modules/auth/cli.py`
- **Lệnh đã chạy:**
  - `.\.venv\Scripts\python.exe -m app.modules.auth.cli --help` (`cwd = services/api`, exit `0`)
  - `.\.venv\Scripts\python.exe -m app.modules.auth.cli create-admin --username admin` (không có `DATABASE_URL`: exit `1`, trả `ERROR [AUTH_NOT_CONFIGURED]` không lộ secret)
  - Kiểm tra Python `hash_password` / `verify_password`: prefix `argon2id`, verify `True` (exit `0`)
- **Blocker / PENDING_USER_ACTION:**
  - Chưa bootstrap `admin` vào PostgreSQL thật vì chưa có `DATABASE_URL` live cho `:5433`.
- **Bước tiếp theo:**
  - Thực hiện **M3**: `dependencies.py` (`extract_bearer_token`, `get_current_user`, `require_business_user`), `router.py` (`/api/v1/auth/{login,me,logout,change-password}`), gắn dependency bảo vệ lên toàn bộ router nghiệp vụ và cập nhật `/health` (`auth_status="IMPLEMENTED"`).

---

## M3 — Hợp Đồng Auth API & Bảo Vệ Toàn Bộ Routers Nghiệp Vụ

- **Thời điểm cập nhật:** `2026-11-22T18:40:00+07:00`
- **Đã làm:**
  1. Tạo `services/api/app/modules/auth/dependencies.py`: `HTTPBearer(auto_error=False)`, `extract_bearer_token` (chỉ đọc header `Authorization: Bearer`, từ chối query string/rỗng/whitespace với `401 AUTHENTICATION_REQUIRED`), `get_current_session_context`, `get_current_user`, `require_business_user` (trả `403 PASSWORD_CHANGE_REQUIRED` khi `must_change_password=true`).
  2. Tạo `services/api/app/modules/auth/router.py`: `POST /api/v1/auth/login` (public, gắn `LocalLoginRateLimiter`, không tin `X-Forwarded-For`), `GET /api/v1/auth/me`, `POST /api/v1/auth/logout`, `POST /api/v1/auth/change-password`.
  3. Gắn `dependencies=[Depends(require_business_user)]` lên toàn bộ `6` routers nghiệp vụ (`14` endpoints): `/api/v1/dashboard/*`, `/api/v1/analytics/*`, `/api/v1/lakehouse/*`, `/api/v1/forecast/*`, `/api/v1/ai/*` (cả `GET /status` và `POST /insights`), `/api/v1/recommendations/*`.
  4. Đăng ký `auth_router` trong `services/api/app/main.py` và cập nhật `HealthResponse.auth_status` từ `"NOT_IMPLEMENTED"` sang `"IMPLEMENTED"` trong `schemas.py` và `main.py`.
- **File đã tạo/sửa:**
  - Tạo mới: `services/api/app/modules/auth/dependencies.py`, `services/api/app/modules/auth/router.py`
  - Sửa: `services/api/app/main.py`, `services/api/app/modules/analytics/schemas.py`, `services/api/app/modules/analytics/router.py`, `services/api/app/modules/analytics/lakehouse_router.py`, `services/api/app/ml/router.py`, `services/api/app/ai/router.py`, `services/api/app/modules/recommendations/router.py`
- **Lệnh đã chạy:**
  - Script Python đối soát toàn bộ `18` routes `/api/v1/*` và `/health`: `/health` trả `200` (`auth_status="IMPLEMENTED"`), `17/17` route không phải `/login` trả `401 AUTHENTICATION_REQUIRED` khi không có Bearer token (`cwd = services/api`, exit `0`).
- **Blocker / PENDING_USER_ACTION:**
  - Kết nối PostgreSQL live `:5433` vẫn chờ `DATABASE_URL`/`TEST_DATABASE_URL`.
- **Bước tiếp theo:**
  - Thực hiện **M4**: Next.js thin BFF (`/api/v1/[...path]`, `/health`), HttpOnly cookie session, CSRF `Origin` & `Content-Type` validation, `sanitizeInternalRedirect`, server-side session guard (`getServerAuthState` chuẩn `cacheComponents`), cập nhật `client.ts`, `/login`, `/change-password`, `AppSectionLayout` và `AppShell` (hiển thị user từ `/me` & logout thật).

---

## M4 — Next.js Thin BFF, HttpOnly Cookie Session, Trang Auth & Protected AppShell

- **Thời điểm cập nhật:** `2026-11-22T18:46:00+07:00`
- **Đã làm:**
  1. Cập nhật `apps/web/src/types/dashboard.ts` (`auth_status: "IMPLEMENTED"`) và tạo `apps/web/src/types/auth.ts` (`AuthUserPublic`, `LoginRequestPayload`, `ChangePasswordRequestPayload`, `BffAuthSessionResponse`, `LogoutResponsePayload`).
  2. Tạo `apps/web/src/lib/auth/redirect.ts` (`sanitizeInternalRedirect`, allowlist các route nội bộ hợp lệ, chặn `//host`, URL tuyệt đối, encoded slash, backslash và vòng lặp `/login`/`/change-password`).
  3. Tạo `apps/web/src/lib/auth/bff.ts` và Route Handlers `apps/web/src/app/api/v1/[...path]/route.ts`, `apps/web/src/app/health/route.ts`:
     - Đọc origin Backend cố định từ env server-only `API_INTERNAL_BASE_URL` (mặc định `http://127.0.0.1:8000`), allowlist chính xác `18` route `/api/v1/*` + phương thức HTTP (`GET`/`POST`), không cho open proxy/SSRF.
     - Kiểm tra `Origin` chính xác theo `APP_ORIGIN` (`http://127.0.0.1:3000`, `http://localhost:3000`) và `Content-Type: application/json` trên mọi mutation (`403 REQUEST_ORIGIN_REJECTED` / `415 UNSUPPORTED_MEDIA_TYPE`).
     - Strip `Authorization`/`Cookie` từ trình duyệt, chỉ gắn `Authorization: Bearer <cookie>` từ cookie `retail_decision_session`; khi `/login` hoặc `/change-password` trả `200`, đặt HttpOnly host-only `SameSite=Lax` `Path=/` `Max-Age` theo `expires_at` (`Secure=true` ngoài local HTTP) và bỏ `access_token` khỏi JSON trả về browser.
     - Khi `/logout` gặp `503`/lỗi DB, giữ nguyên `503` và không xóa cookie hay giả đã thu hồi.
  4. Tạo `apps/web/src/lib/auth/server.ts` (`getServerAuthState` dùng `import "server-only"`, xác minh `/api/v1/auth/me` với `cache: "no-store"`).
  5. Cập nhật `apps/web/src/lib/api/client.ts` gọi same-origin (`/api/v1/*`, `/health`), xử lý `401 AUTHENTICATION_REQUIRED` / `403 PASSWORD_CHANGE_REQUIRED` tập trung không auto-retry `POST`, và đồng bộ thông báo lỗi tại `dashboard-view.tsx`.
  6. Cập nhật `login-view.tsx` (bỏ banner chưa khả dụng và link mở thẳng Dashboard, bật form thật tiếng Việt chuẩn thiết kế Retail Signal, không prefill/lộ credential), tạo `change-password-view.tsx` + `/change-password/page.tsx` + `auth-service-unavailable.tsx`, cập nhật `/page.tsx`, `/login/page.tsx`, `app-section-layout.tsx` (bảo vệ server-side trong `<Suspense>` chuẩn Next.js 16 `cacheComponents: true`) và `app-shell.tsx` (hiển thị tên/username/quyền từ `/me`, link `/change-password` và nút đăng xuất thật).
  7. Tạo unit tests `apps/web/tests/unit/auth-bff.test.mjs` và thêm vào `apps/web/package.json`.
- **File đã tạo/sửa:**
  - Tạo mới: `apps/web/src/types/auth.ts`, `apps/web/src/lib/auth/redirect.ts`, `apps/web/src/lib/auth/bff.ts`, `apps/web/src/lib/auth/server.ts`, `apps/web/src/app/api/v1/[...path]/route.ts`, `apps/web/src/app/health/route.ts`, `apps/web/src/components/auth/change-password-view.tsx`, `apps/web/src/components/auth/auth-service-unavailable.tsx`, `apps/web/src/app/change-password/page.tsx`, `apps/web/tests/unit/auth-bff.test.mjs`
  - Sửa: `apps/web/src/types/dashboard.ts`, `apps/web/src/lib/api/client.ts`, `apps/web/src/components/dashboard/dashboard-view.tsx`, `apps/web/src/components/auth/login-view.tsx`, `apps/web/src/components/layout/app-section-layout.tsx`, `apps/web/src/components/layout/app-shell.tsx`, `apps/web/src/app/page.tsx`, `apps/web/src/app/login/page.tsx`, `apps/web/package.json`
- **Lệnh đã chạy:**
  - `npm.cmd run test:unit` (`cwd = apps/web`, exit `0`, **`22` pass, `0` fail**)
  - `npm.cmd run lint` (`cwd = apps/web`, exit `0`, `0` errors, `0` warnings)
  - `npm.cmd run typecheck` (`cwd = apps/web`, exit `0`)
  - `$env:NEXT_DIST_DIR='.next-auth09-check'; npm.cmd run build` (`cwd = apps/web`, exit `0`, `16/16` pages built với `cacheComponents: true`, đã dọn `.next-auth09-check` & khôi phục `tsconfig.json`)
- **Blocker / PENDING_USER_ACTION:**
  - Kết nối PostgreSQL live `:5433` vẫn chờ `DATABASE_URL`/`TEST_DATABASE_URL`.
- **Bước tiếp theo:**
  - Thực hiện **M5**: cập nhật tests Backend hiện có theo scoped fixture auth (không autouse override toàn suite), thêm `tests/auth/test_auth_contract_and_guards.py` và `tests/auth/test_postgres_auth_integration.py`, cập nhật CI `.github/workflows/ci.yml` + `infra/compose.postgres.yml`, thêm Playwright E2E `auth-09.playwright.txt`, cập nhật E2E scripts, build `.next` mặc định và chạy lại toàn bộ kiểm thử + browser verification trên `3000/8000`.

---

## M5 — Kiểm Thử Tự Động, CI PostgreSQL & Xác Minh Trình Duyệt Playwright

- **Thời điểm cập nhật:** `2026-11-22T19:14:00+07:00`
- **Đã làm:**
  1. Cập nhật `services/api/tests/conftest.py` (thêm `reset_login_rate_limiter` autouse và fixture `auth_user_override` không autouse) và cập nhật `7` file test hiện hữu (`test_dashboard_api.py`, `test_data_pipeline.py`, `test_phase03_mvp.py`, `tests/ai/{test_ai_insights,test_launcher_env}.py`, `tests/ml/test_forecast_repository.py`, `tests/recommendations/test_recommendations.py`).
  2. Tạo `services/api/tests/auth/{__init__.py,test_auth_contract_and_guards.py,test_postgres_auth_integration.py}` (test khóa `401` cho 17 route, `503 AUTH_NOT_CONFIGURED`/`DATABASE_UNAVAILABLE` fail-closed không lộ DSN, `403 PASSWORD_CHANGE_REQUIRED`, `LocalLoginRateLimiter` fake-clock + bỏ qua `X-Forwarded-For`, Argon2id + opaque token + CLI từ chối `--password` trên dòng lệnh với `allow_abbrev=False` trong `app/modules/auth/cli.py`, và 3 integration tests PostgreSQL thật dùng `TEST_DATABASE_URL`).
  3. Tạo `infra/compose.postgres.yml` và cập nhật `.github/workflows/ci.yml` bổ sung service PostgreSQL + bước chạy `alembic upgrade head` & `pytest` với `TEST_DATABASE_URL`.
  4. Tạo `apps/web/tests/e2e/auth-09.playwright.txt`, `apps/web/tests/e2e/auth-09-authenticated-flow.playwright.txt` và cập nhật `apps/web/tests/e2e/brand-ui-07.playwright.txt` khớp hợp đồng `/login` bật form thật.
  5. Dừng hai tiến trình server cũ trên `:8000` và `:3000` (giữ nguyên PostgreSQL native `:5433`), dọn `.next-auth09-check`, chạy đầy đủ `.\scripts\check.ps1` (`pytest` `112 passed, 3 skipped`, Web unit `22 passed`, `lint` `0`, `typecheck` `0`, `next build` `16/16` routes).
  6. Khởi chạy FastAPI (`127.0.0.1:8000`, `task-375`) và Next.js (`127.0.0.1:3000`, `task-376`), xác minh `GET /health` trên cả hai cổng (`auth_status="IMPLEMENTED"`), chạy Playwright live `auth-09.playwright.txt` (**`97/97` checks pass, `0` pageErrors**) và chụp ảnh `auth-09-login-desktop.png` + `auth-09-login-mobile.png`.
  7. Chạy Playwright cô lập trên cổng tạm `13100`/`18100` (`MOCK_FOR_TEST_ONLY`, in-memory auth harness bọc FastAPI thật + Next `next start` thật, đã dừng tiến trình tạm ngay sau kiểm thử): `auth-09-authenticated-flow.playwright.txt` (**`29/29` checks pass, `0` pageErrors**) và `brand-ui-07.playwright.txt` (**`82/82` checks pass, `0` pageErrors**), chụp ảnh `auth-09-change-password.png` và `auth-09-authenticated-dashboard.png`, dọn `.playwright-cli/` và kiểm tra cổng chỉ còn `:3000`, `:8000`, `:5433`.
- **File đã tạo/sửa:**
  - Sửa: `services/api/app/modules/auth/cli.py`, `services/api/tests/conftest.py`, `7` file pytest hiện hữu, `.github/workflows/ci.yml`, `apps/web/tests/e2e/brand-ui-07.playwright.txt`
  - Tạo mới: `services/api/tests/auth/__init__.py`, `services/api/tests/auth/test_auth_contract_and_guards.py`, `services/api/tests/auth/test_postgres_auth_integration.py`, `infra/compose.postgres.yml`, `apps/web/tests/e2e/auth-09.playwright.txt`, `apps/web/tests/e2e/auth-09-authenticated-flow.playwright.txt`, `4` ảnh PNG tại `docs/orchestration/evidence/auth_09/`
- **Lệnh đã chạy:**
  - `.\.venv\Scripts\python.exe -m pytest -v tests/auth` (`cwd = services/api`, `8 passed, 3 skipped` — skipped do `PENDING_USER_ACTION: TEST_DATABASE_URL is not configured`)
  - `powershell -ExecutionPolicy Bypass -File .\scripts\check.ps1` (`cwd = D:\luufilecode\DoAnTotNghiep`, exit `0`: `112 passed, 3 skipped` pytest; `22 passed` web unit; `lint` `0`; `typecheck` `0`; `build` `0`)
  - `playwright-cli -s=auth09live run-code --filename=apps/web/tests/e2e/auth-09.playwright.txt` (`97/97` pass, `0` pageErrors)
  - `playwright-cli -s=auth09e2e run-code --filename=apps/web/tests/e2e/auth-09-authenticated-flow.playwright.txt` & `brand-ui-07.playwright.txt` trên harness tạm `:13100`/`:18100` (`29/29` & `82/82` pass, `0` pageErrors, đã đóng sạch cổng tạm)
- **Blocker / PENDING_USER_ACTION:**
  - `3` test tích hợp PostgreSQL thật (`tests/auth/test_postgres_auth_integration.py`) skip vì chưa có `TEST_DATABASE_URL`.
- **Bước tiếp theo:**
  - Thực hiện **M6**: hoàn thiện tài liệu (`docs/AUTHENTICATION.md`, `.env.example`, `README.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/REPOSITORY_STRUCTURE.md`, `docs/PROJECT_STATUS.md`), đối chiếu `26/26` tệp `data/` + `data/models/`, xuất `AUTH_09_SOURCE_SNAPSHOT.json`, `AUTH_09_RESULTS.json` và `docs/orchestration/handovers/AUTH-09.md`.

---

## M6 — Tài Liệu, Đối Soát Baseline & Bàn Giao Cuối Đợt

- **Thời điểm cập nhật:** `2026-11-22T19:15:00+07:00`
- **Đã làm:**
  1. Tạo mới [docs/AUTHENTICATION.md](../../AUTHENTICATION.md) và cập nhật `.env.example`, `README.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (`ADR-011`), `docs/REPOSITORY_STRUCTURE.md`, `docs/PROJECT_STATUS.md`.
  2. Đối chiếu SHA-256 `26/26` tệp dữ liệu phân tích & mô hình ML với `AUTH_09_BASELINE.json`: khớp `100%` (`protected_data_mismatches: 0`).
  3. Xuất `docs/orchestration/evidence/AUTH_09_SOURCE_SNAPSHOT.json` (`573` source files + `26` protected data files), `docs/orchestration/evidence/AUTH_09_RESULTS.json` và bàn giao [docs/orchestration/handovers/AUTH-09.md](../handovers/AUTH-09.md).
- **Lệnh đã chạy:**
  - Script Python đối soát hash và tạo `AUTH_09_SOURCE_SNAPSHOT.json` (`protected=26 mismatches=0 source_files=573`, exit `0`).
  - `Get-NetTCPConnection -State Listen -LocalPort 3000,8000,13100,18100,5433` xác nhận chỉ `:3000`, `:8000`, `:5433` đang chạy; đã xóa `.playwright-cli/`.
- **Blocker / PENDING_USER_ACTION:**
  - Chưa chạy được `alembic upgrade head`, chưa ghi được tài khoản ứng dụng `admin` (`admin123`) vào PostgreSQL 18 (`:5433`), và chưa chạy `3` test PostgreSQL integration vì môi trường chưa cấu hình `DATABASE_URL` / `TEST_DATABASE_URL`. Tuyệt đối không báo đã tạo tài khoản trước khi DB thật được kết nối và xác minh.
