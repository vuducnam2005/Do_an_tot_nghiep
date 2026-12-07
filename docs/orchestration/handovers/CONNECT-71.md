# Bàn giao thực thi — Prompt 42 (`CONNECT-71`: Connector CSDL, POS/ERP và CDC)

- **Mã công việc:** `CONNECT-71` (Bước `42/45` lộ trình v4 — **Đợt I**: thứ 6 trong Đợt I)
- **Ngày hoàn tất:** `2026-11-27`
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa tự gán `USER_APPROVED`, chưa `git commit`/`git push`; giả định tạm thời về chính sách driver tùy chọn, mẫu đối soát và ngưỡng SLA ghi tại `UNCONFIRMED_REQUIREMENTS.md` §3.24)*
- **Mục ánh xạ backlog:** `F5-09`, `F8-07`, `F25-07`
- **Cổng bàn giao trực tuyến:** Giao diện Web `http://127.0.0.1:3000/sources` (4 phân mục tiếng Việt nghiệp vụ thuần) và `http://127.0.0.1:3000/dashboard` (thẻ đồng bộ dữ liệu hiển thị độ trễ thực đo & phân biệt phương thức thu thập `dashboard-connect71-latency`), FastAPI `http://127.0.0.1:8000` (`403` đường dẫn / `445` thao tác OpenAPI, `17` đường dẫn `/api/v1/sources/*`), bảo toàn nguyên vẹn tiến trình `9router` tại `http://localhost:20128/`.

---

## 1. Tóm tắt các hạng mục đã triển khai

### 1.1. Lược đồ CSDL 3NF (`20261127_0042`) & Connector SDK + CDC Governance (`services/api/app/modules/sources/`)
- Mở rộng `data_sources` (9 loại đầu nối, hồ sơ nhà cung cấp, chế độ đồng bộ, chính sách biến động lược đồ, ngưỡng SLA, độ trễ thực đo `observed_latency_ms` / `observed_lag_seconds`, dấu vân tay lược đồ & cờ chặn drift) và `source_sync_runs` (`duration_ms`, `source_lag_seconds`, `late_events_count`, `schema_drift_detected`, `is_backfill`, loại kích hoạt `BACKFILL`/`CDC`/`REPLAY`/`DISCOVERY`).
- Tạo mới `5` bảng chuẩn hóa 3NF (`195 -> 200` bảng `public`, bảo toàn 100% kiểm thử hạ cấp Alembic `0006`..`0041`, nâng `EXPECTED_ALEMBIC_HEAD = "20261127_0042"`):
  - `source_watermarks`: con trỏ mốc đơn điệu không bị kéo lùi bởi sự kiện đến muộn.
  - `source_schema_snapshots`: lưu dấu vân tay cấu trúc cột & phân loại `INITIAL` / `UNCHANGED` / `ADDITIVE` / `BREAKING` kèm bước xác nhận quản trị.
  - `source_cdc_events`: lưu sự kiện biến động có khóa duy nhất `(source_id, event_id)` bảo đảm lũy đẳng.
  - `source_dead_letter_events`: hàng đợi bản ghi lỗi / `DELETE` tombstone bền vững (tự tẩy trường bí mật qua `sanitize_dlq_payload`), hỗ trợ chạy lại (`REPLAY`) hoặc đánh dấu bỏ qua (`DISMISS`).
  - `source_reconciliation_runs`: lưu kết quả đối soát chéo số đơn hàng và tổng doanh thu nguồn–đích.
- Triển khai Connector SDK ([sdk.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/sdk.py)):
  - `PostgresIncrementalConnector`: truy vấn tăng dần thật qua `psycopg` ở chế độ chỉ đọc (`SET TRANSACTION READ ONLY`, `statement_timeout`, định danh SQL an toàn qua `psycopg.sql.Identifier`, chỉ phạm vi `schema.table` được cấp).
  - `MysqlIncrementalConnector` & `SqlServerIncrementalConnector`: SQL chỉ đọc phân trang đầy đủ theo con trỏ; báo trung thực `503 CONNECTOR_DRIVER_NOT_INSTALLED` khi trình điều khiển tùy chọn (`pymysql`, `pyodbc`/`pytds`) chưa cài đặt (hỗ trợ `db_connection_factory` cho kiểm thử đơn vị/tích hợp, không stub giả).
  - `PosHttpIncrementalConnector` (`KIOTVIET_V1`, `SAPO_POS_V1`, `HARAVAN_POS_V1`, `GENERIC_POS_V1`) & `ErpHttpIncrementalConnector` (`MISA_AMIS_V1`, `ODOO_REST_V1`, `SAP_ODATA_READ_V1`, `GENERIC_ERP_V1`): trải phẳng chi tiết dòng hóa đơn lồng nhau, tự loại hóa đơn đã hủy, đối chiếu trường không phân biệt chữ hoa/thường trong `records_to_canonical_csv`.
- Triển khai quản trị CDC & bảo mật ([governance_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/governance_service.py), [security.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/security.py), [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/router.py)):
  - Mở `8` endpoint mới: `GET /api/v1/sources/overview-summary`, `POST /{source_id}/discover`, `GET /{source_id}/governance`, `POST /{source_id}/backfill`, `POST /{source_id}/cdc-events`, `POST /{source_id}/schema-snapshots/{snapshot_id}/acknowledge`, `POST /{source_id}/dead-letters/{dlq_id}/replay`, `POST /{source_id}/reconcile` (nâng OpenAPI `395 -> 403` paths / `437 -> 445` operations).
  - Ràng buộc khóa phạm vi (`sources:cdc_ingest`, `sources:webhook_ingest`, `sources:read`), chữ ký `HMAC-SHA256` chống phát lại theo dấu thời gian, cô lập tổ chức & hạn mức (`TENANT-69`), chính sách TLS/proxy/định danh SQL chặt chẽ (cấm quét mạng/CSDL ngoài phạm vi), và ghi nhận đầy đủ `central_audit_events` (`DATA_PIPELINE`).
  - Mở rộng `PlatformJobWorker` trong [jobs/service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/jobs/service.py) cho toàn bộ `PULL_CONNECTOR_TYPES` và gia cố [audit/backup.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/audit/backup.py) (loại `integration_api_keys`, tẩy `data_sources.secret_ciphertext`, lọc cột theo lược đồ thực tế cho sao lưu tương thích ngược).

### 1.2. Next.js BFF, Giao diện `/sources` & Tổng quan `/dashboard` (`apps/web/`)
- Allowlist BFF trong [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts) cho `sources/overview-summary` và các endpoint quản trị nguồn, đồng thời **chặn `404` trên trình duyệt đối với `webhook` và `cdc-events`**.
- Nâng cấp `/sources` lên 4 phân mục tiếng Việt nghiệp vụ thuần ([sources-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sources/sources-view.tsx), [source-governance-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sources/source-governance-panel.tsx), [connect-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sources/connect-helpers.ts)): cấu hình toàn bộ 9 loại nguồn, hiển thị trạng thái sẵn sàng trung thực từng đầu nối, rà soát lược đồ, xác nhận biến động, chạy backfill, đối soát chéo và xử lý DLQ.
- Nối `GET /api/v1/sources/overview-summary` vào [source-sync-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/source-sync-card.tsx) trên `/dashboard`: hiển thị trung thực phương thức thu thập (`Tệp bảng tính` / `Đồng bộ theo lô` / `Tiếp nhận sự kiện`), độ trễ thực đo (`ms`), độ trễ nguồn (`giây`), đếm sự kiện biến động, hàng đợi lỗi chờ xử lý và kết quả đối soát mới nhất.

---

## 2. Kết quả kiểm thử & Đối soát bất biến

1. **Cổng kiểm tra toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local`):**
   - Backend `pytest`: **`363 passed` (`0` failed, `0` skipped, `24` warnings, `806,62s`)** — bao gồm 4 bài kiểm thử tích hợp PostgreSQL mới trong [test_connect_71_database_cdc_integrations.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/sources/test_connect_71_database_cdc_integrations.py).
   - Frontend unit tests (`npm run test:unit`): **`133/133 passed`** (gồm `connect-helpers.test.mjs` và `plain-language.test.mjs`).
   - ESLint (`npm run lint`): **`0` lỗi**. TypeScript (`npm run typecheck`): **`0` lỗi**. Production build (`npm run build`): **`36` routes thành công**.
   - `scripts/ops_security_scan.py` (chạy lại sau lần sửa cuối cùng): **`PASSED`** (`756` tệp, `278` AST Python, `0` phát hiện bí mật/AST, `dependency_pins_ok=true`, `staging_isolation_ok=true`, `duration_ms=2126`).
2. **Kiểm thử trình duyệt cô lập Playwright Chrome (`scratch/run_connect71_qa.py`, ports `:18082/:13082`):**
   - **`19/19 checks PASSED`**, `7` ảnh đã kiểm duyệt trực quan tại `docs/orchestration/evidence/connect_71/` (`0` admin console/`4xx` errors, `0` page/`5xx` errors, `0px` tràn ngang qua `1920x1080`, `1440x900`, `1280x800`, `1024x768`, `768x1024`, `375x812` & zoom `200%` tại `720x450`; kiểm chứng PG live incremental sync & đối soát khớp `2/2` đơn / `0 ₫` lệch, tiếp nhận CDC ký số + cách ly `DELETE` tombstone & xóa hàng đợi trên UI, cấp khóa phạm vi một lần, hiển thị độ trễ thực đo trên `/dashboard`, và chặn `viewer` `403` không lộ bảng quản trị).
3. **Đối soát CSDL chính & tài sản nền (`verify_connect71_live.py`):**
   - `retail_decision_ai`: `alembic_version = 20261127_0042`, `200` bảng `public`, `1` `admin` hoạt động (mật khẩu giữ nguyên), `0` bản ghi giả trong cả `5` bảng mới (`source_watermarks`, `source_schema_snapshots`, `source_cdc_events`, `source_dead_letter_events`, `source_reconciliation_runs`), `0` schema tạm còn sót trên cả DB chính và DB test.
   - `student_retail_v2_1`: `41.136` đơn hàng, `360` dòng `stock_balances` tổng `4.039 == 4.039`. `default_retail`: `360` dòng `stock_balances` tổng `8.537 == 8.537`.
   - Bảo toàn `4/4` SHA-256 của Gold manifests & active models và `active_scoped_suite_run_id = suite_20261125_015345_081834_325dda`.
   - Runtime chuẩn `:8000/:3000` (`/health` `200 READY`, `/health/ready` `200 READY` 4/4 `HEALTHY`, `/openapi.json` `403` paths / `445` operations / `17` `/api/v1/sources/*` paths, `/login`, `/sources`, `/dashboard`, `/jobs` đều `200`) và `9router` tại `http://localhost:20128/` (`200`) nguyên vẹn.

---

## 3. Giới hạn trung thực còn mở & Bước tiếp theo

- **Các hạng mục chưa kiểm thử trực tiếp với hệ thống bên ngoài (`UNCONFIRMED_REQUIREMENTS.md` §3.24):**
  - Trình điều khiển tùy chọn `pymysql` (MySQL) và `pyodbc`/`pytds` (SQL Server) chưa được cài mặc định trong `.venv`; hệ thống báo trung thực `503 CONNECTOR_DRIVER_NOT_INSTALLED` tại runtime và được kiểm chứng hợp đồng SQL chỉ đọc qua `db_connection_factory` trong kiểm thử tích hợp.
  - Chưa kết nối trực tiếp tới tài khoản/API doanh nghiệp live của KiotViet, Sapo POS, Haravan, MISA AMIS, Odoo hoặc SAP OData; kiểm thử sử dụng bộ chuyển vận HTTP có kiểm soát theo đúng cấu trúc phản hồi chuẩn của từng hồ sơ.
- **Bước tiếp theo:** Sẵn sàng triển khai tiếp **Prompt 43 — `LAKE-72`: Lakehouse nâng cao và quản trị vòng đời** (`docs/orchestration/prompts/v4/43-LAKE-72-distributed-lakehouse.md`).
