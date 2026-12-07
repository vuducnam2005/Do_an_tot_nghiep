# Tiến độ BASE-40 — Sửa lệch hiện trạng và chốt hợp đồng phát triển

- **Task:** `BASE-40` (Prompt 01/45, Wave A)
- **Ngày thực hiện:** `2026-11-24` (Asia/Saigon)
- **Trạng thái hiện tại:** **`READY_FOR_REVIEW`** (hoàn tất `M0–M6`, chưa `USER_APPROVED`)

---

## M0 — Baseline thực tế, A01–A06 và tài nguyên bảo vệ (`DONE`)

- **Kiểm tra Git & cấu trúc:** `git status` trên nhánh `main` (`HEAD UNBORN`), không ghi đè thay đổi ngoài phạm vi BASE-40.
- **Probe HTTP chỉ đọc trước khi sửa:**
  - `http://127.0.0.1:8000/health` -> `200 OK` (`auth_status: IMPLEMENTED`, `data_mode: DEMO_SYNTHETIC_DATA`)
  - `http://127.0.0.1:8000/openapi.json` -> `200 OK` (`46` paths / `49` operations)
  - `http://127.0.0.1:3000/login` -> `200 OK`
- **Thống kê namespace/snapshot read-only (không chứa secret):**
  - Alembic version: `20261123_0006`; `auth_users`: `1` (`admin`).
  - Active env namespace: `student_retail_v2_1` (`DEMO_SYNTHETIC_DATA`, `ANALYTICS_SOURCE_MODE=gold`, `GEMINI_GENERATION_ENABLED=true`):
    - Sales: `41.136` đơn (`2024-11-24`..`2026-11-23`), `4.618.756.400 VND`.
    - Products/Inventory: `120` sản phẩm (`114 ACTIVE`), `3` địa điểm (`360` dòng, `4.039` tồn, snapshot `2026-11-23`).
    - Gold manifest: `gold_20261123T203819603477Z_43ea0e64` (`snap_ace19adddebb442dca41`, v27, SHA-256 `5065d5d68732695ff38ae885aeed8d42853247598413bb2367bd26a2a59b632e`).
    - Active model: `model_ridge_20261123_203921_168508_afaa92` (SHA-256 `6ccea152fd17233c029a784b55aca2ddbdbed9a2f7bba40a02bc55fb12a284af`).
  - Legacy namespace: `default_retail` (`DEMO_SYNTHETIC_DATA`):
    - Sales: `1.800` đơn (`2025-01-01`..`2026-11-22`), `667.340.000 VND`.
    - Products/Inventory: `120` sản phẩm (`115 ACTIVE`), `3` địa điểm (`360` dòng, `8.537` tồn, snapshot `2026-11-22`).
    - Gold manifest: `gold_20261123T071524846185Z_e6b47519` (`snap_22a77a49e9631574ab88`, v2, SHA-256 `671f2687d8f0df2937aba413c609af96d673132cff598913a05050a78a8a49e0`).
    - Active model: `model_moving_average_20261123_144931_910677_b2fe70` (SHA-256 `bc315e740ecf3594d8a8eb4f630b084f11820c979d41f3111fe8782bcf68b0af`).
  - Release ZIPs: `retail-decision-ai-source.zip` (`5d212257...`) và `retail-student-data-v2_1.zip` (`01122ef8...`) giữ nguyên.
- **Đối chiếu A01–A06:**
  - **A01:** `LakehouseStatusResponse.operational_db_status` còn `Literal["NOT_IMPLEMENTED"]`; callers gồm `repository.py`, `lakehouse_router.py`, `apps/web/src/types/dashboard.ts`, `apps/web/src/components/quality/data-quality-view.tsx`, `client.ts`, `bff.ts`, cùng `AGENTS.md` / `ARCHITECTURE.md` / `DATA_ARCHITECTURE.md` / `REPOSITORY_STRUCTURE.md`.
  - **A02:** `validate_provider_answer()` chỉ kiểm non-empty và `len <= 6_000`; `AiInsightResponse.answer_verification_status` giữ `UNVERIFIED_LLM_OUTPUT`. Cần chốt giới hạn và hợp đồng `metric_references` cho AI task sau.
  - **A03:** `training.py` hiệu chuẩn trên `X_cal/Y_cal` (`14` origins) và `evaluate_interval_coverage` đo coverage trên `X_test/Y_test` (`14` origins, `98` ô gối đầu -> `0,8571` = `85,71%`). Phát hiện `docs/acceptance/RESEARCH_LIMITATIONS.md` dòng 41 ghi nhầm là đo trên `14` origin Calibration.
  - **A04/A05:** Giữ nguyên phạm vi tách bạch (`STOCK-28` xử lý đối soát kho, `ORG-45` chuẩn hóa `store_id` trước khi mở widget chi nhánh).
  - **A06:** `.github/workflows/ci.yml` chỉ chứa static/unit/PG checks (chưa có Playwright job) và chưa có bằng chứng chạy remote CI live.

## M1 — Thiết kế hợp đồng & kế hoạch sửa (`DONE`)

- Chốt enum `OperationalDbStatus = Literal["READY", "NOT_CONFIGURED", "SCHEMA_NOT_READY", "UNAVAILABLE"]` và cơ chế probe chỉ đọc theo `search_path`.
- Chốt hợp đồng Dashboard API/Filter/Widget & ma trận sẵn sàng `D01–D20` cho `OVERVIEW-55` (Prompt 02) trong `docs/orchestration/API_CONTRACTS.md` và `handovers/BASE-40.md`.
- Xác định danh sách tài liệu diễn giải cần chỉnh factual context tối thiểu (không sửa evidence gốc / audit v3).

## M2 — Backend `probe_operational_db_status` & Tests (`DONE` - đang chờ kết quả gate)

- Cập nhật `services/api/app/modules/analytics/schemas.py`: thay `operational_db_status: Literal["NOT_IMPLEMENTED"]` bằng `OperationalDbStatus = Literal["READY", "NOT_CONFIGURED", "SCHEMA_NOT_READY", "UNAVAILABLE"]` (mặc định `"NOT_CONFIGURED"`, không hardcode `"READY"`).
- Cập nhật `services/api/app/modules/analytics/repository.py`: thêm `probe_operational_db_status(settings)` đọc `normalize_postgres_dsn`, truy vấn chỉ đọc `to_regclass('auth_users'|'sales_orders'|'products')`, fail-closed không lộ DSN/stack trace.
- Bổ sung `services/api/tests/test_lakehouse_operational_status.py` (3 unit tests + 1 test `postgres_integration` cô lập từ `SCHEMA_NOT_READY` -> `READY`) và kiểm `READY` trong `services/api/tests/sales/test_sales_postgres_integration.py`.

## M3 — Frontend caller & tài liệu factual (`DONE` - đang chờ kết quả gate)

- Cập nhật `apps/web/src/types/dashboard.ts` (`OperationalDbStatus`) và `apps/web/src/components/quality/data-quality-view.tsx` (nhãn tiếng Việt đời thường cho cả 4 trạng thái + badge semantic).
- Chỉnh factual context & tài liệu diễn giải (không sửa evidence gốc):
  - `AGENTS.md` §1 (giữ nguyên toàn bộ quy tắc §§2–10).
  - `docs/ARCHITECTURE.md` §4, `docs/DATA_ARCHITECTURE.md`, `docs/REPOSITORY_STRUCTURE.md`.
  - `docs/acceptance/RESEARCH_LIMITATIONS.md` (chỉnh A03 Calibration `X_cal/Y_cal` vs Holdout Test `X_test/Y_test` `85,71%` trên `98` ô test và ghi giới hạn A02 `validate_provider_answer`).
  - `docs/acceptance/DEFENSE_WALKTHROUGH.md` (làm rõ `85,71%` đo trên Holdout Test và bỏ cam kết tuyệt đối ở Q7 AI).
  - `docs/AI_ASSISTANT.md` (thêm §6 giới hạn `validate_provider_answer` và hợp đồng `metric_references` cho đợt AI sau).
  - `docs/orchestration/CURRENT_STATE.md` và `docs/orchestration/API_CONTRACTS.md` (chốt hợp đồng status, Dashboard `D01–D20`, `metric_references`).

## M4–M5 — Kiểm thử toàn repo & bảo toàn baseline (`DONE`)

- `.\scripts\check.ps1 -EnvFile .env.auth.local`: exit `0`
  - **Backend `pytest -v --strict-markers`:** **`211 passed`** (`106,66s`, `0` failed, `0` skipped), gồm `4` test mới trong `tests/test_lakehouse_operational_status.py` (kể cả isolated PostgreSQL `SCHEMA_NOT_READY -> READY`) và kiểm `READY` trong `tests/sales/test_sales_postgres_integration.py`.
  - **Frontend unit (`npm.cmd run test:unit`):** **`44 passed`** (`0` failed, `0` skipped, gồm `plain-language.test.mjs`).
  - **Frontend `lint` / `typecheck` / `build`:** `ESLint` 0 lỗi, `tsc --noEmit` 0 lỗi, `next build` **`18/18 routes`** thành công.
- **Kiểm tra runtime read-only sau sửa:**
  - `http://127.0.0.1:8000/health` -> `200 OK` (`auth_status: IMPLEMENTED`, `data_mode: DEMO_SYNTHETIC_DATA`).
  - `http://127.0.0.1:8000/openapi.json` -> `200 OK`, `LakehouseStatusResponse.operational_db_status` cập nhật enum `["READY", "NOT_CONFIGURED", "SCHEMA_NOT_READY", "UNAVAILABLE"]`.
  - `http://127.0.0.1:3000/login` -> `200 OK`; `playwright-cli` smoke trên `/login` (`0` console errors, `0` warnings).
- **Bảo toàn M0 vs M5:** Toàn bộ DB counters (`student_retail_v2_1`: `41.136` đơn / `4.618.756.400 VND` / `120` SP `114` active / `4.039` tồn; `default_retail`: `1.800` đơn / `667.340.000 VND` / `120` SP `115` active / `8.537` tồn; `1` `admin`; Alembic `20261123_0006`), SHA-256 manifest Gold, active models và 2 ZIP `dist/retail-decision-ai-submission/` giữ nguyên 100%.
- **Chưa chạy (`NOT_RUN` / `NOT_LIVE_VERIFIED`):** Remote GitHub Actions CI (`HEAD UNBORN`), live browser E2E có đăng nhập cho `/data-quality` (giữ nguyên mật khẩu `admin` hiện hành, không tạo/reset user trên DB chính), và live Gemini generation call (ngoài phạm vi BASE-40).

## M6 — Bàn giao & đồng bộ trạng thái (`DONE`)

- Tạo `docs/orchestration/handovers/BASE-40.md` và `docs/orchestration/evidence/BASE-40_RESULTS.json` (không chứa secret).
- Cập nhật `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, và `docs/orchestration/PROMPT_BACKLOG_V4.json` (`BASE-40`: `READY_FOR_REVIEW`).
