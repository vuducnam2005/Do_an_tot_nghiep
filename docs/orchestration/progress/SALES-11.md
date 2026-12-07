# Tiến độ triển khai SALES-11 — Nhập và quản lý dữ liệu bán hàng

> Trạng thái hiện tại: **M6 Hoàn tất — `READY_FOR_REVIEW`**  
> Ngày: `2026-11-22` (Asia/Saigon)

---

## M0 — Khảo sát và Baseline (Hoàn tất)

### Đã hoàn thành
1. Đọc đầy đủ quy tắc gốc `AGENTS.md`, `apps/web/AGENTS.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`, `docs/AUTHENTICATION.md`, `docs/DATA_DICTIONARY.md`, `docs/DATA_PIPELINE.md`, `docs/REPOSITORY_STRUCTURE.md`, `docs/UNCONFIRMED_REQUIREMENTS.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` và các tài liệu điều phối `docs/orchestration/{PROJECT_CONTEXT,CURRENT_STATE,TASK_BOARD,HANDOFF_PROTOCOL,API_CONTRACTS,PROGRESS_SUMMARY}.md`, `docs/orchestration/evidence/AUTH_QA_10_LIVE_ACCEPTANCE.md`, `docs/orchestration/evidence/SALES_11_BASELINE.json`.
2. Đọc source hiện hành Backend (`app/{main.py,core/*,db/*,modules/auth/*,modules/analytics/*,modules/recommendations/*,data_pipeline/*,ml/*,ai/*}`, `migrations/env.py`, `migrations/versions/20261122_0001_...py`, `tests/*`) và Web (`src/app/api/v1/[...path]/route.ts`, `src/lib/auth/{bff,server}.ts`, `src/lib/api/client.ts`, `src/app/sales/page.tsx`, `src/components/layout/{app-shell,app-section-layout,nav-items}.ts`, `src/components/dashboard/dashboard-view.tsx`, `src/components/forecasting/forecasting-view.tsx`, `src/components/quality/data-quality-view.tsx`, `src/types/dashboard.ts`, `tests/unit/auth-bff.test.mjs`).
3. Đối chiếu baseline `SALES_11_BASELINE.json` bằng script Python read-only:
   - Source files khớp **174/174** (`diff=[]`).
   - Protected analytical data/model files khớp **26/26** (`diff=[]`).
   - Ghi nhận snapshot trước triển khai của `data/models/*` (7 files) và `data/metadata/published_gold_manifest.json` (`sha256: 4dc2b815...`).
4. Kiểm tra read-only PostgreSQL `:5433` và các cổng runtime:
   - `.env.auth.local` tồn tại và hợp lệ (không in/commit secret).
   - `DATABASE_URL` → database `retail_decision_ai`, Alembic revision `['20261122_0001']`, bảng hiện có `['alembic_version', 'auth_sessions', 'auth_users']`, user `admin` (`id=1`, `is_active=True`, `is_admin=True`, `must_change_password=False`), `auth_sessions` = 8 bản ghi.
   - `TEST_DATABASE_URL` → database `retail_decision_ai_test` (trống, chưa migrate, sẵn sàng tạo schema cô lập `sales_test_*`).
   - Tiến trình đang lắng nghe: PostgreSQL `5848` (`:5433`), FastAPI `uvicorn` `26612` (`:8000`), Next.js `next start` `26232` (`:3000`).

### File đã tạo / sửa
- `docs/orchestration/progress/SALES-11.md` (tạo mới, ghi nhận M0).

### Lệnh kiểm thử / khảo sát đã chạy và kết quả
- `Get-NetTCPConnection -LocalPort 3000,8000,5433 -State Listen` → Exit 0: xác nhận `:5433`, `:8000`, `:3000` đang chạy đúng tiến trình dự án.
- Python read-only check baseline + DB metadata (từ `D:\luufilecode\DoAnTotNghiep`) → Exit 0: `174/174` source match, `26/26` protected data match, `admin` metadata intact, `retail_decision_ai_test` clean.
- Chưa chạy test suite sửa đổi code vì M0 chỉ khảo sát read-only; full gate sẽ chạy tại M5 (hoặc unit gate trung gian sau M2/M3/M4).

### Vấn đề / Điểm lưu ý phát hiện ở M0
- `aggregation/gold.py` ghi đè từng file trong `data/lake/gold/*.parquet` và `modules/analytics/repository.py` / `ml/dataset.py` đọc trực tiếp đường dẫn cố định thay vì version bất biến qua một atomic pointer.
- `apps/web/node_modules/next/dist/docs/01-app/03-api-reference/02-file-conventions` không tồn tại tại đường dẫn đó (cần kiểm tra cấu trúc chính xác trong `03-api-reference` trước khi sửa Next.js ở M4).
- Chưa có nguồn dữ liệu doanh nghiệp thật được xác nhận trong workspace; toàn bộ test fixtures dùng `DEMO_SYNTHETIC_DATA` trên DB schema và thư mục cô lập.

### Mốc tiếp theo
- **M1:** Viết đặc tả kỹ thuật `docs/SALES_IMPORT.md` (ERD 6 bảng PostgreSQL, quy tắc CSV/Silver/conflict/all-or-nothing, provenance, contract 8 API `/api/v1/sales/*`, worker & atomic Gold publication state machine) và cập nhật giả định chưa xác nhận vào `docs/UNCONFIRMED_REQUIREMENTS.md`.

---

## M1 — Chốt schema, hợp đồng và quy tắc import (Hoàn tất)

### Đã hoàn thành
1. Soạn thảo đặc tả kỹ thuật đầy đủ tại `docs/SALES_IMPORT.md`:
   - Sơ đồ ERD 6 bảng PostgreSQL cộng thêm (`sales_import_batches`, `sales_import_errors`, `sales_orders`, `sales_order_items`, `sales_import_jobs`, `sales_publish_state`), ràng buộc khóa ngoại, unique toàn đơn `(source_namespace, external_order_id)`, unique dòng `(order_id, product_id)` và partial unique index khóa job hoạt động.
   - Quy tắc CSV V1: UTF-8/UTF-8 BOM, dấu phẩy `,`, giới hạn 2 MiB / 10.000 dòng / HTTP JSON 2.5 MiB đọc stream, chuẩn hóa ngày ISO / số lượng nguyên dương / đơn giá `Decimal` nguyên đồng VND (`0` cảnh báo, số lẻ đồng hoặc ngoại tệ từ chối), kiểm tra metadata đồng nhất theo đơn và nguyên tắc **All-or-Nothing** (bất kỳ 1 lỗi hoặc xung đột là chặn toàn bộ file).
   - Chính sách chống trùng toàn đơn (`content_hash_sha256` + đối chiếu từng item) phân biệt rõ `NEW` / `DUPLICATE_SKIP` / `CONFLICT` (`409 ORDER_CONFLICT`).
   - Chính sách provenance fail-closed (`standard_retail_vnd`, mặc định `DEMO_SYNTHETIC_DATA`, không cho client nâng cấp `REAL_DATA`, UI copy trung tính).
   - Bảng trạng thái 2 checkpoint bền vững (`import_status` tách khỏi `publish_status`), thiết kế Gold snapshot bất biến theo thư mục version + atomic swap `published_gold_manifest.json` và boundary `SOURCE_MISMATCH` cho ML Forecast.
   - Hợp đồng chi tiết 8 endpoint `/api/v1/sales/*`, phân quyền (`require_business_user` vs `require_admin_business_user`) và bảng mã lỗi chuẩn.
2. Cập nhật giả định nghiệp vụ tạm thời Sales V1 (một namespace nguồn mặc định, nguyên đồng VND, không lặp SKU/đơn, bất biến lịch sử item, chưa nhập hoàn/hủy, phân loại upload) vào `docs/UNCONFIRMED_REQUIREMENTS.md`.

### File đã tạo / sửa
- `docs/SALES_IMPORT.md` (tạo mới).
- `docs/UNCONFIRMED_REQUIREMENTS.md` (bổ sung mục 3.1).
- `docs/orchestration/progress/SALES-11.md` (cập nhật M1).

### Lệnh kiểm thử đã chạy và kết quả
- M1 là mốc thiết kế đặc tả & hợp đồng trước khi viết code phụ thuộc; chưa chạy kiểm thử ứng dụng mới (sẽ kiểm chứng từ M2 trở đi).

### Vấn đề / Điểm cần lưu ý
- Giả định nghiệp vụ V1 đã được ghi nhận rõ là `UNCONFIRMED_ASSUMPTION` trong `docs/UNCONFIRMED_REQUIREMENTS.md`.

### Mốc tiếp theo
- **M2:** Thêm cấu hình/lỗi dùng chung, `require_admin_business_user`, Alembic migration `20261122_0002`, module `services/api/app/modules/sales/` (models, profiles, schemas, parser, repository, service, router), kiểm thử migration upgrade/downgrade/upgrade trên schema cô lập và unit tests parser/contract.

---

## M2 — PostgreSQL Schema, Migration & Sales API (Hoàn tất)

### Đã hoàn thành
1. Mở rộng `app/core/config.py` (`sales_default_namespace`, `sales_default_classification`, `sales_provenance_confirmed_by`, `sales_worker_*`) và `app/core/errors.py` (`AdminRequiredError`, `PayloadTooLargeError`, `UnsupportedMediaTypeError`, `SalesOrderNotFoundError`, `SalesImportNotFoundError`, `SalesImportConflictError`, `SalesImportForbiddenError`, `SalesConfigurationError`, `ForecastSourceMismatchError`).
2. Thêm `require_admin_business_user` tại `app/modules/auth/dependencies.py`.
3. Tạo module `services/api/app/modules/sales/`:
   - `profiles.py`: cấu hình nguồn `standard_retail_vnd` phía server, khóa fail-closed nếu `REAL_DATA` thiếu `SALES_PROVENANCE_CONFIRMED_BY`.
   - `models.py` + migration `20261122_0002_create_sales_import_and_orders.py` (`migrations/env.py` đăng ký models): 6 bảng cộng thêm, khóa ngoại, unique `(source_namespace, external_order_id)`, unique `(order_id, product_id)`, partial unique index `uq_sales_import_jobs_active_batch`.
   - `schemas.py`: Pydantic v2 strict models + serialize tiền tệ `Decimal` dạng chuỗi nguyên chuẩn (`format_decimal_vnd`).
   - `parser.py`: Parser CSV chuẩn hóa dùng chung cho preview & worker (`2 MiB`, `10.000` dòng, kiểm tra UTF-8/BOM/dấu phẩy/duplicate header/precision nguyên đồng VND/metadata đơn nhất quán/all-or-nothing/`content_hash_sha256`/chống trùng toàn đơn & conflict).
   - `repository.py`: truy vấn PostgreSQL parameterized search (`ILIKE` + escape), lọc ngày/kênh, sort whitelist có tie-breaker ổn định `id`, tổng hợp số liệu từ SQL và phân trang lỗi/lịch sử.
   - `service.py` & `router.py`: 8 endpoint `/api/v1/sales/*` với stream size limit `2.5 MiB` (preview) / `64 KiB` (commit/retry), strict regex path IDs (`^ord_[0-9a-f]{16,24}$`, `^imp_[0-9a-f]{16,24}$`), re-check conflict trực tiếp với DB khi commit, idempotency và phân quyền `require_business_user` / `require_admin_business_user`.

---

## M3 — Persistent Worker & Immutable Gold Publication (Hoàn tất)

### Đã hoàn thành
1. Cập nhật `app/data_pipeline/config.py`, `schemas.py`, `ingestion/bronze.py`, `transformation/silver.py`, `aggregation/gold.py` và tạo mới `app/data_pipeline/gold_manifest.py`:
   - `build_and_publish_gold` ghi vào thư mục version bất biến `gold/versions/<gold_run_id>/`, kiểm tra đối chiếu chéo nội bộ lẫn đối chiếu tổng với snapshot PostgreSQL (`expected_totals`), tính SHA-256 từng file và hoán đổi nguyên tử **một manifest pointer duy nhất** `published_gold_manifest.json` (`manifest_version=2`).
   - `load_active_gold_snapshot` đọc manifest một lần/request, kiểm tra path traversal (`resolve_safe_lakehouse_path`), tương thích ngược hoàn toàn với manifest `v1` hiện hành mà không ghi đè file cũ.
2. Cập nhật đồng bộ tất cả consumer Gold: `modules/analytics/repository.py` (ghim 1 snapshot/request, không fallback CSV khi manifest hiện hữu), `ml/dataset.py` (đọc versioned `daily_revenue.parquet`), `ml/repository.py` (phát hiện `SOURCE_MISMATCH` trả `503 FORECAST_SOURCE_MISMATCH` và `status="SOURCE_MISMATCH"`/`model_status="NOT_TRAINED"` mà không đụng chạm model artifacts gốc).
3. Triển khai `modules/sales/worker.py` (`SalesImportWorker`) và tích hợp FastAPI `lifespan` tại `app/main.py`:
   - Claim job bằng `SELECT ... FOR UPDATE SKIP LOCKED`, lease recovery khi quá hạn.
   - Checkpoint 1 (`ENQUEUED` → `DB_COMMITTED`) chạy trong 1 transaction khóa `pg_advisory_xact_lock`, chèn all-or-nothing và tăng `sales_publish_state.data_version`.
   - Checkpoint 2 (`DB_COMMITTED` → `GOLD_PUBLISHED`) đọc `REPEATABLE READ` rồi đóng DB trước khi chạy DuckDB/Parquet, khóa `active_publisher_lease_token` và fence theo `published_version` trước khi swap manifest. Lỗi bước publish giữ nguyên đơn PostgreSQL + Gold cũ, đánh dấu `FAILED_PUBLISH` để retry an toàn.

### File đã tạo / sửa ở M2–M3
- `services/api/app/core/{config.py,errors.py}`
- `services/api/app/modules/auth/dependencies.py`
- `services/api/app/modules/sales/{__init__.py,profiles.py,models.py,schemas.py,parser.py,repository.py,service.py,router.py,worker.py}`
- `services/api/migrations/{env.py,versions/20261122_0002_create_sales_import_and_orders.py}`
- `services/api/app/data_pipeline/{config.py,schemas.py,gold_manifest.py,ingestion/bronze.py,transformation/silver.py,aggregation/gold.py}`
- `services/api/app/modules/analytics/repository.py`
- `services/api/app/ml/{dataset.py,repository.py}`
- `services/api/app/main.py`
- `services/api/tests/auth/pg_test_guard.py`, `services/api/tests/{test_data_pipeline.py,test_phase03_mvp.py}`
- `docs/orchestration/progress/SALES-11.md`

### Lệnh kiểm thử đã chạy ở M2–M3 và kết quả
- Kiểm tra migration `20261122_0002` trên schema cô lập `sales_test_*` trong `TEST_DATABASE_URL` (`upgrade head` → `downgrade 20261122_0001` → `upgrade head`, đã dọn schema): **Exit 0**, đủ 6 bảng mới.
- `python -m pytest -v --strict-markers` (tại `services/api` với `.env.auth.local`): **130 passed**, 4 tests cũ fail do còn kiểm tra đường dẫn Gold cố định `gold/*.parquet` cũ; đã cập nhật 4 tests này sang `load_active_gold_snapshot` (sẽ chạy lại cùng suite Sales mới ở M5).

### Vấn đề / Điểm cần lưu ý
- Bộ tests chuyên sâu cho Sales (`tests/sales/*`), BFF và browser E2E đang được triển khai ở M4–M5.

### Mốc tiếp theo
- **M4:** Cập nhật Next.js BFF (`bff.ts`, `route.ts`), tạo `src/types/sales.ts`, cập nhật `src/lib/api/client.ts` & `nav-items.ts`, cung cấp CSV mẫu header-only và xây dựng hoàn chỉnh màn hình `/sales` đồng bộ Retail Signal.

---

## M4 — Giao diện `/sales`, BFF & Web Unit Tests (Hoàn tất)

### Đã hoàn thành
1. Cập nhật Next.js Same-Origin BFF (`apps/web/src/lib/auth/bff.ts`, `apps/web/src/app/api/v1/[...path]/route.ts`):
   - Mở allowlist chính xác 8 endpoint Sales mới (`sales/orders`, `sales/orders/ord_[0-9a-f]{16,24}`, `sales/imports`, `sales/imports/preview`, `sales/imports/imp_[0-9a-f]{16,24}`, `.../errors`, `.../commit`, `.../retry`), giữ chặn traversal/method sai/Origin/Content-Type.
   - Đọc request body bằng stream có chặn kích thước cứng (`readBoundedRequestBody`: 2,5 MiB cho `preview`, 64 KiB cho các mutation khác) và `AbortSignal.timeout(30_000)` (`504 GATEWAY_TIMEOUT`).
2. Thêm mẫu CSV header-only tại `apps/web/public/templates/sales-import-template.csv`, hợp đồng TypeScript `apps/web/src/types/sales.ts`, 8 hàm client tại `apps/web/src/lib/api/client.ts` và bật điều hướng `/sales` (`implemented: true`) trong `nav-items.ts`.
3. Xây dựng màn hình `/sales` (`apps/web/src/app/sales/page.tsx` bọc `<Suspense>` tương thích `cacheComponents` + truyền `isAdmin` từ SSR auth) và các component `apps/web/src/components/sales/`:
   - `sales-view.tsx`, `sales-orders-panel.tsx` (tìm kiếm, lọc ngày/kênh, sắp xếp, phân trang, KPI tổng từ Backend), `order-detail-drawer.tsx` (Focus trap + Escape, bảng dòng SKU, `formatDecimalVnd`), `sales-import-wizard.tsx` (chọn file CSV UTF-8 ≤ 2 MiB, hướng dẫn cột & tải CSV mẫu, bước Preview hiển thị từng lỗi & xung đột, khóa Confirm khi lỗi/xung đột hoặc non-admin, theo dõi Worker bằng polling backoff dừng ở terminal/unmount, nút mở Dashboard sau `PUBLISHED`), `sales-import-history-panel.tsx` (tách trạng thái nhập & trạng thái cập nhật báo cáo + nút `Retry`).
4. Bổ sung unit test cho BFF Sales routing/streaming bounds (`apps/web/tests/unit/auth-bff.test.mjs`) và helpers (`apps/web/tests/unit/sales-helpers.test.mjs`), rà quét toàn bộ UI `/sales` bảo đảm không chứa từ khóa cấm (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`).

### File đã tạo / sửa ở M4
- `apps/web/src/lib/auth/bff.ts`
- `apps/web/src/app/api/v1/[...path]/route.ts`
- `apps/web/public/templates/sales-import-template.csv`
- `apps/web/src/types/sales.ts`
- `apps/web/src/lib/api/client.ts`
- `apps/web/src/components/layout/nav-items.ts`
- `apps/web/src/components/sales/{sales-helpers.ts,order-detail-drawer.tsx,sales-import-wizard.tsx,sales-orders-panel.tsx,sales-import-history-panel.tsx,sales-view.tsx}`
- `apps/web/src/app/sales/page.tsx`
- `apps/web/tests/unit/{auth-bff.test.mjs,sales-helpers.test.mjs}`
- `apps/web/package.json`
- `docs/orchestration/progress/SALES-11.md`

### Lệnh kiểm thử đã chạy ở M4 và kết quả
- `npm.cmd run test:unit && npm.cmd run lint && npm.cmd run typecheck` (tại `apps/web`) → **Exit 0**:
  - `node --test`: **29/29 pass**, 0 fail, 0 skipped.
  - `eslint`: **0 errors, 0 warnings** (đã sửa 1 lỗi `react-hooks/immutability` ở `pollFnRef`).
  - `tsc --noEmit`: **0 errors** (đã sửa 1 lỗi ref prop trên `<CardTitle>`).
- Quét `Select-String` chuỗi cấm trên `src/components/sales/*`, `src/app/sales/*` → `BANNED_COPY_CLEAN=True`.

### Vấn đề / Điểm cần lưu ý
- `next build` chưa chạy ở bước M4 vì cần dừng đúng tiến trình `next start` đang phục vụ `.next` trên cổng `3000` (thực hiện đồng bộ ở M5 trước full gate `check.ps1`).

### Mốc tiếp theo
- **M5:** Viết bộ test Backend + PostgreSQL tích hợp & phục hồi worker (`tests/sales/*`, `tests/auth/test_auth_contract_and_guards.py`), dừng an toàn process cũ trên `:3000`/`:8000`, chạy full gate `.\scripts\check.ps1 -EnvFile .env.auth.local`, chạy browser E2E cô lập (`playwright-cli`), nâng cấp DB app và khởi động lại `:8000` & `:3000`.

---

## M5 — Kiểm thử toàn diện, Browser E2E cô lập & Vận hành Live (Hoàn tất)

### Đã hoàn thành
1. **Bổ sung kiểm thử Backend & PostgreSQL thật (`services/api/tests/`):**
   - Cập nhật `tests/auth/test_auth_contract_and_guards.py`: đưa toàn bộ 8 route `/api/v1/sales/*` vào `BUSINESS_ROUTES` (kiểm tra `401` unauthenticated, query token và `403 PASSWORD_CHANGE_REQUIRED`) và bổ sung `test_sales_write_endpoints_require_admin_role` (`403 ADMIN_REQUIRED`).
   - Tạo `tests/sales/test_sales_parser_and_contract.py`: kiểm tra parser CSV V1 (UTF-8 BOM, aliases, giới hạn 2 MiB & 10.000 dòng, nguyên đồng VND, ngoại tệ, zero-price warning, metadata đồng nhất, all-or-nothing), profile fail-closed `REAL_DATA`, streaming body cap (`413`), `415`, strict ID regex & extra fields (`422`).
   - Tạo `tests/sales/test_sales_gold_versioned_publication.py`: kiểm tra thư mục Gold bất biến `gold/versions/<gold_run_id>/`, checksum SHA-256, tương thích manifest `v1`, chống path traversal, lỗi cross-check không ghi đè manifest cũ, không silent CSV fallback, và `ForecastRepository` báo `SOURCE_MISMATCH` (`503`) mà không sửa artifact model.
   - Tạo `tests/sales/test_sales_postgres_integration.py` (`postgres_integration`, cô lập trên schema `sales_test_*`): migration downgrade/upgrade + sentinel schema, preview không tạo đơn, all-or-nothing khi lỗi/xung đột, phân quyền actor mismatch (`403 IMPORT_ACTOR_MISMATCH`), idempotent double-click & concurrent commit, worker `run_once`, đối chiếu chéo `/sales/orders` + `/dashboard/summary` + `/analytics/overview` + `/lakehouse/status` + `/recommendations/overview` + `/forecast/status`, tìm kiếm/lọc/phân trang/chi tiết, duplicate skip (`0` mới), conflict giá & partial items (`409`), stale preview race (`409`) và cộng dồn Batch A + Batch D + Batch B (`410.000 ₫`, 4 đơn).
   - Tạo `tests/sales/test_sales_worker_resilience.py` (`postgres_integration`): phục hồi lease hết hạn sau crash tại checkpoint `DB_COMMITTED` mà không nhân đôi đơn; lỗi Gold / crash quanh swap pointer bảo toàn Gold cũ và hỗ trợ `POST /retry` (`PUBLISH_ONLY`); khóa active publisher lease & fencing watermark cũ không ghi đè snapshot mới.
   - Phiên chạy E2E phát hiện lỗi thực tế do Next.js 16 `<Activity>` / `cacheComponents` giữ nguyên `step="TRACKING"` khi đóng wizard rồi quay lại `/sales`: đã sửa `apps/web/src/components/sales/sales-view.tsx` chỉ mount `<SalesImportWizard>` khi `wizardOpen` đang mở.
2. **Chạy Full Gate `.\scripts\check.ps1 -EnvFile .env.auth.local` (sau lần sửa cuối):**
   - Backend `pytest -v --strict-markers`: **155 passed, 0 failed, 0 skipped** (gồm toàn bộ suite cũ + mới + `postgres_integration`).
   - Frontend `test:unit`: **29/29 passed**.
   - Frontend `lint`: **0 errors, 0 warnings**; `typecheck`: **0 errors**; `next build`: **Exit 0** (16 routes gồm `/sales`).
3. **Chạy Browser E2E thật (`playwright-cli`) trên hạ tầng cô lập:**
   - Kịch bản `apps/web/tests/e2e/sales-11-e2e.playwright.txt` chạy trên schema `sales_test_*`, thư mục `tmp/sales-11-e2e/data/` và cổng cô lập (`:18011` / `:13011`), user tạm riêng `sales_e2e_admin`:
   - **25/25 browser checks ĐẠT**, `consoleErrors=[]`, `pageErrors=[]`, `serverErrors=[]`, lưu 9 ảnh chụp màn hình tại `docs/orchestration/evidence/sales_11/` (`01_preview_errors.png` .. `09_sales_mobile_375.png`), kiểm tra responsive `1440x900`, `768x1024`, `375x812` không tràn ngang và không lộ chữ cấm.
   - Đã dọn toàn bộ schema test (`ISOLATED_SCHEMAS_REMAINING=0`), đóng trình duyệt và xóa `tmp/sales-11-e2e/` cùng `.playwright-cli/`.
4. **Nâng cấp DB ứng dụng & vận hành runtime chuẩn (`:8000` / `:3000`):**
   - Chạy Alembic `upgrade head` trên `retail_decision_ai` → `alembic_version=['20261122_0002']`, 6 bảng Sales mới sạch dữ liệu mẫu (`0` bản ghi), user `admin` (`id=1`) giữ nguyên toàn bộ metadata.
   - Kiểm tra `26/26` hash `protected_analytical_data` trong `SALES_11_BASELINE.json` khớp tuyệt đối (`mismatches=[]`, `published_gold_manifest.json` giữ `4dc2b815...`).
   - Khởi động lại FastAPI (`127.0.0.1:8000`) và Next.js (`127.0.0.1:3000`) và xác minh live endpoints (`/health` → 200, `/login` → 200, unauthenticated `/api/v1/sales/orders` → 401, `/sales` → redirect `/login`).

### File đã tạo / sửa ở M5
- `apps/web/src/components/sales/sales-view.tsx` (sửa mount/unmount wizard an toàn)
- `services/api/tests/auth/test_auth_contract_and_guards.py`
- `services/api/tests/sales/{__init__.py,test_sales_parser_and_contract.py,test_sales_gold_versioned_publication.py,test_sales_postgres_integration.py,test_sales_worker_resilience.py}`
- `apps/web/tests/e2e/sales-11-e2e.playwright.txt`
- `docs/orchestration/evidence/sales_11/{e2e_browser_summary.json,01_preview_errors.png..09_sales_mobile_375.png}`
- `docs/orchestration/progress/SALES-11.md`

### Lệnh kiểm thử thực sự đã chạy sau lần sửa cuối
- `.\scripts\check.ps1 -EnvFile .env.auth.local` → Exit `0` (`155 passed` pytest, `29/29` unit tests, ESLint, `tsc --noEmit`, `next build`).
- `services/api\.venv\Scripts\python.exe tmp/sales-11-e2e/run_e2e_harness.py` → Exit `0` (`25/25` E2E browser checks, `ISOLATED_SCHEMAS_REMAINING=0`).
- Alembic `upgrade head` + hash audit trên `retail_decision_ai` → Exit `0` (`26/26` hashes khớp, `0` test rows trong DB app).
- Live HTTP smoke check `:8000` & `:3000` → Exit `0`.

### Vấn đề / Điểm cần lưu ý
- Bộ dữ liệu doanh nghiệp thật chưa được nạp vào `retail_decision_ai` (người dùng tự nhập CSV khi đăng nhập tại `http://127.0.0.1:3000/sales`).

### Mốc tiếp theo
- **M6:** Cập nhật đầy đủ tài liệu (`API_CONTRACTS.md`, `DATA_DICTIONARY.md`, `REPOSITORY_STRUCTURE.md`, `ARCHITECTURE.md`, `DECISIONS.md`, `PROJECT_STATUS.md`, `docs/orchestration/*`), lập handover `docs/orchestration/handovers/SALES-11.md` và bằng chứng `docs/orchestration/evidence/SALES_11_RESULTS.json`.

---

## M6 — Tài liệu, Bằng chứng & Bàn giao (Hoàn tất — `READY_FOR_REVIEW`)

### Đã hoàn thành
1. Cập nhật đồng bộ toàn bộ tài liệu kiến trúc và điều phối hiện hành:
   - `docs/orchestration/API_CONTRACTS.md` (8 endpoint `/api/v1/sales/*`, quy tắc `Decimal` VND, mã lỗi mới & ML `SOURCE_MISMATCH`).
   - `docs/DATA_DICTIONARY.md` (6 bảng PostgreSQL Sales & Gold manifest `v2`).
   - `docs/REPOSITORY_STRUCTURE.md`, `docs/ARCHITECTURE.md` (Mục 12), `docs/DECISIONS.md` (`ADR-012`), `docs/PROJECT_STATUS.md` và `docs/orchestration/{PROJECT_CONTEXT,CURRENT_STATE,TASK_BOARD,PROGRESS_SUMMARY}.md`.
2. Lập báo cáo bằng chứng `docs/orchestration/evidence/SALES_11_RESULTS.json` (đã loại bỏ hoàn toàn secret/DSN/token/password) và báo cáo bàn giao chi tiết `docs/orchestration/handovers/SALES-11.md`.
3. Xác nhận không tự commit/push, không sửa trạng thái thành `USER_APPROVED`/`INTEGRATED`/`CLOSED`, bảo toàn nguyên trạng `admin` (`id=1`), `26/26` protected analytical data/model và runtime `http://127.0.0.1:3000` + `127.0.0.1:8000`.

### File đã tạo / sửa ở M6
- `docs/{DATA_DICTIONARY,REPOSITORY_STRUCTURE,ARCHITECTURE,DECISIONS,PROJECT_STATUS}.md`
- `docs/orchestration/{API_CONTRACTS,PROJECT_CONTEXT,CURRENT_STATE,TASK_BOARD,PROGRESS_SUMMARY}.md`
- `docs/orchestration/handovers/SALES-11.md`
- `docs/orchestration/evidence/SALES_11_RESULTS.json`
- `docs/orchestration/progress/SALES-11.md`

### Vấn đề / Giới hạn còn lại
- Chưa nạp dữ liệu doanh nghiệp thật vào `retail_decision_ai`; chế độ mặc định vẫn là `DEMO_SYNTHETIC_DATA` (copy UI trung tính).
- `/settings`, RBAC đa vai trò, Mobile (`apps/mobile`) và gọi Gemini mạng thật vẫn ngoài phạm vi và chưa triển khai.
- Chờ người dùng nghiệm thu (`USER_APPROVED`).
