# Tiến Độ Triển Khai — `CONNECT-71` (Connector CSDL, POS/ERP và CDC)

- **Bước kế hoạch:** `42/45` (`Wave I` — thứ 6 trong Đợt I)
- **Phạm vi backlog:** `F5-09`, `F8-07`, `F25-07`
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (`M0–M6 DONE`, `2026-11-27`)

---

## M0 — Khảo sát Baseline & Xác minh Phụ thuộc (`DONE`)

- Xác minh 5 phụ thuộc đã triển khai & `READY_FOR_REVIEW`: `SOURCE-44`, `JOBS-58`, `LAKE-59`, `AUDIT-67`, `TENANT-69` (và `SAAS-70` ở `20261127_0041`, `195` bảng `public`).
- Xác minh trình điều khiển runtime trong `.venv`: `psycopg` (`True`), `sqlalchemy` (`True`), `httpx` (`True`), `duckdb` (`True`), `pymysql` (`False`), `pyodbc` (`False`), `pytds` (`False`).
- Đọc ảnh tham chiếu `dashboard_reference_20261124/user-dashboard-reference.png`, `DASHBOARD_OVERVIEW_SPEC_V4.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`.

## M1 — Thiết kế Kiến trúc, Lược đồ 3NF & Hợp đồng API (`DONE`)

- Ghi nhận giả định tạm thời §3.24 trong [UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md).
- Triển khai Alembic migration [20261127_0042_create_connect_71_database_cdc_tables.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261127_0042_create_connect_71_database_cdc_tables.py): mở rộng `data_sources`, `source_sync_runs` và bổ sung `5` bảng chuẩn hóa 3NF (`source_watermarks`, `source_schema_snapshots`, `source_cdc_events`, `source_dead_letter_events`, `source_reconciliation_runs`; `195 -> 200` bảng `public`, xác minh downgrade/upgrade roundtrip sạch).
- Nâng `EXPECTED_ALEMBIC_HEAD = "20261127_0042"` trong [telemetry.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/ops/telemetry.py).

## M2 — Triển khai Backend, Connector SDK, CDC Governance & Kiểm thử (`DONE`)

- Xây dựng [sdk.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/sdk.py): `BaseIncrementalConnector`, `ConnectorRegistry`, `RestReadConnector`, `PostgresIncrementalConnector` (chỉ đọc qua `psycopg`), `MysqlIncrementalConnector` & `SqlServerIncrementalConnector` (SQL chỉ đọc + báo trung thực `503 CONNECTOR_DRIVER_NOT_INSTALLED` khi thiếu driver tùy chọn), `PosHttpIncrementalConnector` & `ErpHttpIncrementalConnector`.
- Bổ sung chính sách an toàn SQL/TLS/proxy và khử bí mật DLQ trong [security.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/security.py).
- Triển khai [governance_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/governance_service.py) và mở `8` endpoint mới trong [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/router.py) (`overview-summary`, `discover`, `governance`, `backfill`, `cdc-events`, `schema-snapshots/{snapshot_id}/acknowledge`, `dead-letters/{dlq_id}/replay`, `reconcile`; nâng OpenAPI lên `403` paths / `445` operations).
- Mở rộng `PlatformJobWorker` cho toàn bộ `PULL_CONNECTOR_TYPES` trong [jobs/service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/jobs/service.py) và bảo vệ sao lưu (loại `integration_api_keys`, tẩy `data_sources.secret_ciphertext`, lọc cột theo lược đồ thực tế) trong [audit/backup.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/audit/backup.py).
- Viết mới bộ kiểm thử tích hợp [test_connect_71_database_cdc_integrations.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/sources/test_connect_71_database_cdc_integrations.py) (`4/4` PASS) và cập nhật [test_source_security_unit.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/sources/test_source_security_unit.py).

## M3–M4 — Triển khai Next.js BFF, UI `/sources` và nối Tổng quan `/dashboard` (`DONE`)

- Allowlist BFF cho các route quản trị nguồn trong [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts) (giữ chặn `404` đối với `cdc-events` & `webhook` từ trình duyệt).
- Mở rộng [sources.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/sources.ts), [client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts), [connect-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sources/connect-helpers.ts), [source-governance-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sources/source-governance-panel.tsx), [sources-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sources/sources-view.tsx) lên 4 phân mục tiếng Việt nghiệp vụ thuần.
- Kết nối `GET /api/v1/sources/overview-summary` vào [source-sync-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/source-sync-card.tsx) và [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx) hiển thị trung thực độ trễ thực đo & phân biệt lô với sự kiện.
- Bổ sung kiểm thử đơn vị [connect-helpers.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/connect-helpers.test.mjs) và kiểm tra từ cấm tiếng Việt trong [plain-language.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/plain-language.test.mjs).

## M5 — Kiểm định Toàn kho & Trình duyệt Cô lập (`DONE`)

- `.\scripts\check.ps1 -EnvFile .env.auth.local`: **363 pytest passed (`0` failed, `0` skipped, `806,62s`), 133 Web unit passed, ESLint `0`, TypeScript `0`, `next build` `36/36` routes**.
- `scripts/ops_security_scan.py`: **`PASSED`** (`756` tệp, `278` AST Python, `0` phát hiện, `dependency_pins_ok=true`, `staging_isolation_ok=true`, `2126ms`).
- Playwright Chrome cô lập (`:18082/:13082`): **`19/19 checks PASSED`**, `0` admin console/4xx errors, `0` page/5xx errors, `0px` tràn ngang qua 6 độ phân giải & zoom `200%`, `7` ảnh đã kiểm duyệt trực quan tại `docs/orchestration/evidence/connect_71/`.

## M6 — Đối soát Live & Bàn giao (`DONE`)

- Nâng cấp CSDL chính `retail_decision_ai` lên `20261127_0042` (`200` bảng `public`, `0` dòng giả tại 5 bảng `source_*` mới, `0` schema tạm còn sót, `1` admin hoạt động giữ nguyên mật khẩu, bảo toàn 100% `student_retail_v2_1`, `default_retail`, `suite_20261125_015345_081834_325dda` và `4/4` SHA-256 baseline).
- Khởi chạy lại dịch vụ chính `:8000/:3000` (`403` paths / `445` ops, `/health/ready` `4/4 HEALTHY`, `/login`, `/sources`, `/dashboard`, `/jobs` `200`) và xác nhận `9router` tại `http://localhost:20128/` (`200`) nguyên vẹn.
- Hoàn tất hồ sơ bàn giao `docs/orchestration/handovers/CONNECT-71.md`, `docs/orchestration/evidence/CONNECT-71_RESULTS.json`, `docs/DECISIONS.md` (`ADR-052`), `docs/ARCHITECTURE.md` (`§33`), `docs/PROJECT_STATUS.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROMPT_CATALOG_V4.md` và `docs/orchestration/PROMPT_BACKLOG_V4.json`.
