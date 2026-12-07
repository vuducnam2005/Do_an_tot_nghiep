# Tiến Độ Triển Khai — `LAKE-72` (Lakehouse nâng cao và quản trị vòng đời)

- **Bước kế hoạch:** `43/45` (`Wave I` — bước cuối cùng khép lại Đợt I)
- **Phạm vi backlog:** `F9-04`, `F9-05`, `F9-06`, `F9-07`, `F10-06`
- **Trạng thái hiện tại:** **`READY_FOR_REVIEW`** (`M0–M6 DONE`, 2026-11-28)

---

## M0 — Khảo sát Baseline, Phụ thuộc & Runtime (`DONE`)

- Xác minh 5 phụ thuộc `READY_FOR_REVIEW`: `LAKE-59`, `QUALITY-42`, `AUDIT-67`, `OPS-39`, `CONNECT-71` (`20261127_0042`, `200` bảng `public`).
- Xác minh phiên bản runtime thực tế trong `services/api/.venv`: `duckdb==1.1.3` (`parquet`/`json` đã cài; `iceberg`/`httpfs` chưa cài), `pyarrow==18.1.0`, `pandas==2.2.3`, `sqlalchemy==2.0.36`, `psycopg==3.2.3`; các gói tùy chọn `pyiceberg`, `deltalake`, `boto3`, `minio`, `s3fs`, `fsspec` đều `False`.
- Đọc đầy đủ quy chuẩn giao diện (`DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`), lộ trình (`docs/LAKEHOUSE_ROADMAP.md`), đặc tả tổng quan (`DASHBOARD_OVERVIEW_SPEC_V4.md`) và các skill liên quan.

## M1 — Thiết kế Lược đồ 3NF, Hạ tầng Tách biệt & Runbook (`DONE`)

- Ghi nhận giả định tạm thời §3.25 trong [UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md).
- Tạo cấu hình môi trường nâng cấp tách biệt có ghim phiên bản [infra/compose.lakehouse-iceberg.yml](file:///d:/luufilecode/DoAnTotNghiep/infra/compose.lakehouse-iceberg.yml) (`127.0.0.1:5441/19000/19001/18181`, tách tuyệt đối khỏi cổng canonical `3000/8000/5433/20128`) và mở rộng giám sát chống trùng cổng trong [scripts/ops_security_scan.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/ops_security_scan.py).
- Viết quy trình nâng cấp/tái dựng/hoàn nguyên [docs/LAKEHOUSE_UPGRADE_MIGRATION_RUNBOOK.md](file:///d:/luufilecode/DoAnTotNghiep/docs/LAKEHOUSE_UPGRADE_MIGRATION_RUNBOOK.md).
- Tạo Alembic migration [20261128_0043_create_lake_72_advanced_lifecycle_tables.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261128_0043_create_lake_72_advanced_lifecycle_tables.py) (`200 -> 205` bảng `public`, có DB `CheckConstraint` chống kích hoạt đích Iceberg chưa cấp phát) và cập nhật `EXPECTED_ALEMBIC_HEAD = "20261128_0043"`.

## M2 — Triển khai Backend & Kiểm thử Tích hợp PostgreSQL (`DONE`)

- Bổ sung lỗi `LakehouseUpgradeNotProvisionedError` (`503 LAKEHOUSE_UPGRADE_INFRA_NOT_PROVISIONED`) trong [errors.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/errors.py).
- Tạo 5 mô hình ORM 3NF ([models.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/lakehouse/models.py)), các schema Pydantic ([schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/lakehouse/schemas.py)), dịch vụ vòng đời ([lifecycle_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/lakehouse/lifecycle_service.py)), tăng cường `_collect_db_references` ([service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/lakehouse/service.py)) và mở `9` endpoint mới dưới `/api/v1/lakehouse/*` ([router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/lakehouse/router.py)).
- Viết bộ kiểm thử tích hợp PostgreSQL [test_lake_72_advanced_lifecycle.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/lakehouse/test_lake_72_advanced_lifecycle.py) (`4/4 PASSED`): roundtrip hạ cấp/nâng cấp `0043`, trung thực phiên bản & chặn `503`, nén gộp không phá hủy giữ nguyên 100% SHA-256 Bronze/Gold, tiến hóa lược đồ có cổng chặn phá vỡ, ngữ nghĩa đa nguồn `v1 -> v2`, hoàn nguyên an toàn, khóa đồng thời kích hoạt phiên chụp, bảo vệ tham chiếu lưu giữ, và nối bằng chứng kiểm thử khôi phục thật từ `AUDIT-67`.

## M3–M4 — Next.js BFF, Phân mục `/lakehouse?tab=lifecycle` & Tổng quan `/dashboard` (`DONE`)

- Mở allowlist BFF cho 7 đường dẫn tĩnh + 2 đường dẫn động `/api/v1/lakehouse/*` ([bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts)), bổ sung đầy đủ kiểu TypeScript strict ([lakehouse.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/lakehouse.ts)) và 9 hàm client ([client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts)).
- Xây dựng phân mục thứ 5 `Vòng đời & nâng cấp` tại `/lakehouse` ([lakehouse-lifecycle-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/lakehouse/lakehouse-lifecycle-panel.tsx), [lakehouse-lifecycle-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/lakehouse/lakehouse-lifecycle-helpers.ts), [lakehouse-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/lakehouse/lakehouse-view.tsx)) và nối dải tóm tắt `GET /api/v1/lakehouse/overview-summary` vào thẻ `Chất lượng dữ liệu` trên `/dashboard` ([dashboard-side-widgets.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-side-widgets.tsx), [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx)).
- Bổ sung unit tests [lakehouse-lifecycle-helpers.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/lakehouse-lifecycle-helpers.test.mjs) và quét ngôn ngữ thuần Việt trong [plain-language.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/plain-language.test.mjs).

## M5 — Kiểm định Toàn kho, Security Scan & Playwright Chrome Cô lập (`DONE`)

- Playwright Chrome cô lập (`:18083/:13083`): **`17/17 checks PASSED`**, `0` admin console/4xx/page/5xx errors, `0px` tràn ngang trên cả `7` khung hình (`1920x1080`, `1440x900`, `1280x800`, `1024x768`, `768x1024`, `375x812`, zoom `200%` `720x450`), kiểm duyệt trực quan đủ `7` ảnh tại `docs/orchestration/evidence/lake_72/`.
- `scripts/ops_security_scan.py`: **`PASSED`** (`764` tệp, `279` AST Python, `0` phát hiện bí mật/AST, `dependency_pins_ok=true`, `staging_isolation_ok=true`).
- `.\scripts\check.ps1 -EnvFile .env.auth.local`: **`367 passed` (`0` fail/skip, `24` warnings, `845,33s`), `135/135` Web unit, ESLint `0`, TypeScript `0`, `next build` `36/36` routes**.

## M6 — Nâng cấp CSDL Chính `0043`, Đối soát Live & Bàn giao (`DONE`)

- Nâng cấp `retail_decision_ai` lên `20261128_0043` (`205` bảng `public`), dọn sạch schema tạm kiểm thử (`0` sót trên cả DB chính và DB test), khởi động lại chuẩn `:8000/:3000`.
- Đối soát `verify_lake72_live.py`: `student_retail_v2_1` (`41.136` đơn, `360` balances `4.039 == 4.039`), `default_retail` (`360` balances `8.537 == 8.537`), `0` bản ghi giả ở 5 bảng `lakehouse_*` mới, nguyên vẹn `4/4` SHA-256 baseline và `suite_20261125_015345_081834_325dda`, OpenAPI `412` paths / `454` operations (`22` paths lakehouse), Web `/login`, `/lakehouse`, `/dashboard`, `/data-quality` `200`, `9router :20128` `200`.
- Hoàn tất hồ sơ `ADR-053`, `ARCHITECTURE.md §34`, `LAKEHOUSE_ROADMAP.md`, `PROJECT_STATUS.md`, `PROGRESS_SUMMARY.md`, `TASK_BOARD.md`, `PROMPT_CATALOG_V4.md`, `PROMPT_BACKLOG_V4.json`, [Handover LAKE-72](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/handovers/LAKE-72.md) và [LAKE-72_RESULTS.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/LAKE-72_RESULTS.json).
