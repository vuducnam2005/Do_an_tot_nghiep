# Bàn giao thực thi — Prompt 43 (`LAKE-72`: Lakehouse nâng cao và quản trị vòng đời)

- **Mã công việc:** `LAKE-72` (Bước `43/45` lộ trình v4 — **khép lại trọn vẹn Đợt I**)
- **Ngày hoàn tất:** `2026-11-28`
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa tự gán `USER_APPROVED`, chưa `git commit`/`git push`; giả định tạm thời về chuẩn nén, chính sách nâng cấp đích tách biệt và ngưỡng bảo lưu ghi tại `UNCONFIRMED_REQUIREMENTS.md` §3.25)*
- **Mục ánh xạ backlog:** `F9-04`, `F9-05`, `F9-06`, `F9-07`, `F10-06`
- **Cổng bàn giao trực tuyến:** Giao diện Web `http://127.0.0.1:3000/lakehouse?tab=lifecycle` (phân mục thứ 5 `Vòng đời & nâng cấp` bằng tiếng Việt nghiệp vụ thuần) và `http://127.0.0.1:3000/dashboard` (dải tóm tắt vòng đời kho dữ liệu `dashboard-lake72-lifecycle` tích hợp trong thẻ `Chất lượng dữ liệu`), FastAPI `http://127.0.0.1:8000` (`412` đường dẫn / `454` thao tác OpenAPI, `22` đường dẫn `/api/v1/lakehouse/*`), bảo toàn nguyên vẹn tiến trình `9router` tại `http://localhost:20128/`.

---

## 1. Tóm tắt các hạng mục đã triển khai

### 1.1. Lược đồ CSDL 3NF (`20261128_0043`), Hạ tầng Tách biệt & Quản trị Vòng đời (`services/api/app/modules/lakehouse/`, `infra/`)
- Tạo Alembic migration [20261128_0043_create_lake_72_advanced_lifecycle_tables.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261128_0043_create_lake_72_advanced_lifecycle_tables.py) (`200 -> 205` bảng `public`, bảo toàn 100% kiểm thử hạ cấp lịch sử `0006`..`0042`, nâng `EXPECTED_ALEMBIC_HEAD = "20261128_0043"`): mở rộng `ck_lakehouse_gov_events_type` (có hoàn nguyên sạch khi hạ cấp) và bổ sung `5` bảng chuẩn hóa 3NF:
  - `lakehouse_storage_targets`: cấu hình đích lưu trữ cục bộ và đích phân tán tách biệt, khóa `CheckConstraint` ngay tầng PostgreSQL ngăn đích `ISOLATED_ICEBERG_REST_S3` chưa cấp phát trở thành `ACTIVE`.
  - `lakehouse_source_semantics`: hợp đồng ngữ nghĩa đa nguồn có phiên bản (`v1 -> v2 -> ...`) thống nhất khử trùng lặp, đơn hủy, tiền tệ VND, dữ liệu đến muộn và phiên bản `METRIC-41`.
  - `lakehouse_schema_evolutions`: đề xuất & phê duyệt tiến hóa cấu trúc bảng phân tích có phân loại tương thích tự động (`ADDITIVE_BACKWARD_COMPATIBLE`, `WIDENING_COMPATIBLE`, `BREAKING_CHANGE`) kèm cổng chặn thay đổi phá vỡ thiếu kế hoạch chuyển đổi.
  - `lakehouse_compaction_runs`: nhật ký nén gộp phân vùng không phá hủy (`YEAR_MONTH`/`DATE`, `ZSTD`/`SNAPPY`), lưu đường dẫn nhánh độc lập `silver/compacted/<id>/...`, SHA-256 và đối chiếu doanh thu/số dòng/đơn hàng qua DuckDB.
  - `lakehouse_migration_runs`: nhật ký đối chiếu song song (`DUAL_WRITE_SHADOW_VERIFY`), tái dựng thử nghiệm (`BACKFILL_REBUILD_STAGING`), kiểm tra đích phân tán (`ICEBERG_TARGET_PREFLIGHT`) và hoàn nguyên cục bộ an toàn (`ROLLBACK_TO_LOCAL`).
- Triển khai [lifecycle_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/lakehouse/lifecycle_service.py), lỗi chuyên biệt `LakehouseUpgradeNotProvisionedError` (`503 LAKEHOUSE_UPGRADE_INFRA_NOT_PROVISIONED` trong [errors.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/errors.py)) và mở `9` endpoint mới trong [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/lakehouse/router.py):
  - `GET /api/v1/lakehouse/overview-summary`
  - `GET /api/v1/lakehouse/lifecycle/workspace`
  - `PUT /api/v1/lakehouse/lifecycle/storage-targets`
  - `POST /api/v1/lakehouse/lifecycle/source-semantics`
  - `POST /api/v1/lakehouse/lifecycle/schema-evolutions`
  - `POST /api/v1/lakehouse/lifecycle/schema-evolutions/{evolution_id}/decide`
  - `POST /api/v1/lakehouse/lifecycle/compaction-runs`
  - `POST /api/v1/lakehouse/lifecycle/migrations`
  - `POST /api/v1/lakehouse/lifecycle/migrations/{migration_id}/rollback`
- Tăng cường `_collect_db_references` trong [lakehouse/service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/lakehouse/service.py) bảo vệ các phiên chụp được tham chiếu bởi `BackupRecoveryManifest`, `LakehouseCompactionRun`, `LakehouseMigrationRun`, và đọc trực tiếp kết quả kiểm thử khôi phục gần nhất từ `AUDIT-67` (`BackupRecoveryManifest.restore_verification_status`).
- Tạo bản thiết kế môi trường nâng cấp tách biệt có ghim phiên bản [infra/compose.lakehouse-iceberg.yml](file:///d:/luufilecode/DoAnTotNghiep/infra/compose.lakehouse-iceberg.yml) (`postgres:17.2-alpine :5441`, `minio/minio:RELEASE.2025-02-28T09-55-16Z :19000/:19001`, `tabulario/iceberg-rest:1.6.0 :18181`) được giám sát tách cổng tự động trong [scripts/ops_security_scan.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/ops_security_scan.py), kèm quy trình [LAKEHOUSE_UPGRADE_MIGRATION_RUNBOOK.md](file:///d:/luufilecode/DoAnTotNghiep/docs/LAKEHOUSE_UPGRADE_MIGRATION_RUNBOOK.md).

### 1.2. Next.js BFF, Giao diện `/lakehouse?tab=lifecycle` & Tổng quan `/dashboard` (`apps/web/`)
- Allowlist BFF toàn bộ `7` đường dẫn tĩnh và `2` đường dẫn động mới trong [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts), bổ sung kiểu TypeScript strict ([lakehouse.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/lakehouse.ts)) và `9` hàm client ([client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts)).
- Xây dựng phân mục thứ 5 `Vòng đời & nâng cấp` tại `/lakehouse` ([lakehouse-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/lakehouse/lakehouse-view.tsx), [lakehouse-lifecycle-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/lakehouse/lakehouse-lifecycle-panel.tsx), [lakehouse-lifecycle-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/lakehouse/lakehouse-lifecycle-helpers.ts)) bằng 100% tiếng Việt nghiệp vụ thuần, không xuất hiện thuật ngữ kỹ thuật hay nhãn giả lập bị cấm.
- Tích hợp `GET /api/v1/lakehouse/overview-summary` vào `DataQualitySummaryCard` trên `/dashboard` ([dashboard-side-widgets.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-side-widgets.tsx), [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx), `data-testid="dashboard-lake72-lifecycle"`), giữ đúng quyền `lakehouse:view` (ẩn với `viewer`, `0` lượt LLM thụ động).

---

## 2. Kết quả kiểm thử & Đối soát bất biến

1. **Cổng kiểm tra toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local`):**
   - Backend `pytest`: **`367 passed` (`0` failed, `0` skipped, `24` warnings, `845,33s`)** — bao gồm 4 bài kiểm thử tích hợp PostgreSQL mới trong [test_lake_72_advanced_lifecycle.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/lakehouse/test_lake_72_advanced_lifecycle.py).
   - Frontend unit tests (`npm run test:unit`): **`135/135 passed`** (gồm `lakehouse-lifecycle-helpers.test.mjs` và `plain-language.test.mjs`).
   - ESLint (`npm run lint`): **`0` lỗi**. TypeScript (`npm run typecheck`): **`0` lỗi**. Production build (`npm run build`): **`36/36` routes thành công**.
   - `scripts/ops_security_scan.py`: **`PASSED`** (`764` tệp, `279` AST Python, `0` phát hiện bí mật/AST, `dependency_pins_ok=true`, `staging_isolation_ok=true`).
2. **Kiểm thử trình duyệt cô lập Playwright Chrome (`scratch/run_lake72_qa.py`, ports `:18083/:13083`):**
   - **`17/17 checks PASSED`**, `7` ảnh đã kiểm duyệt trực quan tại `docs/orchestration/evidence/lake_72/` (`0` admin console/`4xx` errors, `0` page/`5xx` errors, `0px` tràn ngang qua `1920x1080`, `1440x900`, `1280x800`, `1024x768`, `768x1024`, `375x812` & zoom `200%` tại `720x450`; kiểm chứng lưu cấu hình đích tách biệt báo trung thực 5 tiền điều kiện thiếu, nén gộp không phá hủy 25 phân vùng / 126.465 dòng khớp `4.618.756.400 ₫`, ban hành ngữ nghĩa đa nguồn `v1 -> v2`, đề xuất & phê duyệt tiến hóa lược đồ tương thích ngược `v1`, đối chiếu song song & hoàn nguyên an toàn, cập nhật trực tiếp lên `/dashboard`, và chặn `viewer` `403` không lộ bảng điều khiển).
3. **Đối soát CSDL chính & tài sản nền (`verify_lake72_live.py`):**
   - `retail_decision_ai`: `alembic_version = 20261128_0043`, `205` bảng `public`, `1` `admin` hoạt động (mật khẩu giữ nguyên), `0` bản ghi giả trong cả `5` bảng mới (`lakehouse_storage_targets`, `lakehouse_source_semantics`, `lakehouse_schema_evolutions`, `lakehouse_compaction_runs`, `lakehouse_migration_runs`), `0` schema tạm còn sót trên cả DB chính và DB test.
   - `student_retail_v2_1`: `41.136` đơn hàng, `360` dòng `stock_balances` tổng `4.039 == 4.039`. `default_retail`: `360` dòng `stock_balances` tổng `8.537 == 8.537`.
   - Bảo toàn `4/4` SHA-256 của Gold manifests & active models và `active_scoped_suite_run_id = suite_20261125_015345_081834_325dda`.
   - Runtime chuẩn `:8000/:3000` (`/health` `200 READY`, `/health/ready` `200 READY` 4/4 `HEALTHY`, `/openapi.json` `412` paths / `454` operations / `22` `/api/v1/lakehouse/*` paths, `/login`, `/lakehouse`, `/dashboard`, `/data-quality` đều `200`) và `9router` tại `http://localhost:20128/` (`200`) nguyên vẹn.

---

## 3. Giới hạn trung thực còn mở & Bước tiếp theo

- **Các thành phần hạ tầng phân tán CHƯA cấp phát tại môi trường cục bộ (`UNCONFIRMED_REQUIREMENTS.md` §3.25):**
  - Các gói tùy chọn phân tán (`pyiceberg`, `s3fs`, `boto3`, DuckDB `iceberg`/`httpfs`) chưa được cài mặc định trong `.venv`, và stack Docker tách biệt [infra/compose.lakehouse-iceberg.yml](file:///d:/luufilecode/DoAnTotNghiep/infra/compose.lakehouse-iceberg.yml) chưa khởi chạy trên máy cục bộ. Hệ thống luôn báo trung thực `iceberg_enabled = False`, `spark_streaming_deployed = False` và chặn kích hoạt bằng `503 LAKEHOUSE_UPGRADE_INFRA_NOT_PROVISIONED` cho tới khi hạ tầng tách biệt được cấp phát thực tế.
  - Apache Spark và Kafka streaming chưa nằm trong phạm vi triển khai cục bộ.
- **Bước tiếp theo:** **Đợt I (37–43) đã khép lại trọn vẹn.** Sẵn sàng mở **Đợt J** với **Prompt 44 — `MOBILE-54`: Ứng dụng Mobile dùng chung Backend** (`docs/orchestration/prompts/v4/44-MOBILE-54-mobile-shared-api.md`).
