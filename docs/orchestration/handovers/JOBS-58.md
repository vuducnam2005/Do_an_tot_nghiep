# Handover — JOBS-58 (Lịch xử lý và trung tâm tác vụ)

> **Task:** `JOBS-58` (Prompt 09/45, Đợt B — v4) | **Ngày:** `2026-11-24` (Asia/Saigon) | **Trạng thái:** **`READY_FOR_REVIEW`**
> **Website bàn giao:** `http://127.0.0.1:3000` (API nội bộ `http://127.0.0.1:8000`) | **Git:** `main` (`HEAD UNBORN`), chưa commit/push/deploy.

---

## 1. Tóm Tắt Những Gì Đã Thực Hiện

### 1.1. Lịch Xử Lý Bền Vững, Leased Worker & Chính Sách Mốc Dữ Liệu (`/api/v1/jobs/*`)
- **Migration PostgreSQL `20261124_0011` (`services/api/migrations/versions/20261124_0011_create_job_schedules_and_control_center.py`):**
  - Tạo 4 bảng vận hành bền vững:
    1. `job_schedules` (`jsch_...`, chu kỳ `>= 5` phút, múi giờ `Asia/Ho_Chi_Minh`, theo dõi `next_run_at`, `last_run_at`, `last_success_at`, `last_status`, `last_duration_ms`, `consecutive_failures`).
    2. `platform_jobs` (`pjob_...`, checkpoint `QUEUED -> LEASED -> EXECUTING -> OUTPUT_READY -> COMPLETED`, `lease_token`, `lease_expires_at`, `next_retry_at`, `cancel_requested_at`, partial unique index `idempotency_key`, metadata tệp kết quả CSV).
    3. `namespace_ingestion_policies` (`ipol_...`, lưu `watermark_date`, `late_arrival_lookback_days`, `late_arrival_action` `ACCEPT_AND_REPUBLISH | REQUIRE_REOPEN | REJECT_LATE` và cửa sổ mở khóa kỳ cũ có thời hạn `reopen_expires_at`).
    4. `ingestion_reopen_events` (`revt_...`, nhật ký kiểm toán bất biến cho mọi thay đổi chính sách, mở khóa kỳ cũ và quyết định chặn/chấp nhận dữ liệu trễ).
  - Mở rộng `ck_sales_import_jobs_status` thêm `'CANCELLED'` và `ck_source_sync_runs_trigger` thêm `'SCHEDULED'`.
- **Bộ lập lịch & Worker giữ chỗ an toàn (`services/api/app/modules/jobs/worker.py`):**
  - Chạy bất đồng bộ trong vòng đời ứng dụng Python/FastAPI (`PlatformJobWorker`, hoàn toàn không dùng công cụ lập lịch hội thoại bên ngoài và không bao giờ chạy batch nặng bên trong HTTP request).
  - Phát lịch đến hạn không chồng chéo và nhận việc qua `SELECT ... FOR UPDATE SKIP LOCKED` kèm `lease_token` fencing: khi worker sự cố giữa chừng, worker kế tiếp chỉ thu hồi sau khi hết hạn `lease_expires_at`, kiểm tra `lease_token` trước khi ghi kết quả nên **tuyệt đối không ghi đè kép hoặc mất checkpoint**.
  - Chỉ cho phép 3 loại lịch chạy nền đã triển khai thực tế (`SOURCE_SYNC`, `REPORT_SNAPSHOT`, `ML_FORECAST_RETRAIN`) cùng quản trị hợp nhất hàng đợi `SALES_IMPORT_PUBLISH` (theo từng tệp và nhóm nhiều tệp `batch_group_id`); tuyệt đối không mở lịch giả cho các phân hệ chưa triển khai (`ANOMALY_SCAN`, `ERP_CDC_SYNC`, `EMAIL_DELIVERY`).
- **Chính sách dữ liệu trễ hạn & Mở khóa kỳ cũ (`policy.py`, tích hợp `sources` & `sales`):**
  - Tự động đối chiếu ngày đơn hàng nhỏ nhất với `watermark_date - late_arrival_lookback_days` trong `sources/service.py` (`_commit_canonical_csv_in_tx`), `sales/service.py` (`enqueue_import_commit`) và `sales/worker.py`; chặn bằng `409 LATE_ARRIVAL_REOPEN_REQUIRED` / `LATE_ARRIVAL_REJECTED` khi vi phạm chính sách và ghi sự kiện kiểm toán rõ ràng.
- **Sửa lỗi khóa đồng thời tồn kho phát hiện qua cổng kiểm thử (`services/api/app/modules/products/service.py`):**
  - Bổ sung `.execution_options(populate_existing=True)` vào truy vấn `SELECT ... FOR UPDATE` của `adjust_inventory` để làm mới bản ghi `InventoryItem` trong Identity Map sau bước `joinedload(Product.inventory)`, loại bỏ hoàn toàn nguy cơ đọc tồn kho cũ trước khi giữ khóa.

### 1.2. Giao Diện Trung Tâm Tác Vụ `/jobs`, Same-Origin BFF & Khối `D03`/`D16`/`D17` Trên `/dashboard`
- **Same-Origin BFF & Điều hướng (`apps/web/src/lib/auth/{bff,redirect}.ts`, `components/layout/nav-items.ts`, `lib/api/client.ts`):**
  - Bổ sung mục **Tiến trình xử lý** (`/jobs`, quyền `jobs:view`), allowlist chặt chẽ toàn bộ endpoint `/api/v1/jobs*` (bao gồm `/api/v1/jobs/schedules/{id}`, `/trigger`, `/{id}/retry`, `/{id}/cancel` và luồng tải binary CSV `/api/v1/jobs/{id}/artifact.csv`), định nghĩa `apps/web/src/types/jobs.ts` strict TypeScript không dùng `any`.
- **Màn hình `/jobs` (`apps/web/src/app/jobs/{layout,page}.tsx`, `components/jobs/jobs-view.tsx`):**
  - Giao diện 3 tab tiếng Việt đời thường (được bảo vệ tự động trong `plain-language.test.mjs`), tự động polling âm thầm khi có tác vụ `QUEUED`/`RUNNING`:
    1. *Hàng đợi & lịch sử tác vụ*: 4 thẻ năng lực thực tế, tiến độ nhóm nhập nhiều tệp (`batch_group_id`), tạo tác vụ nền mới, hủy tác vụ đang chờ, thử lại tác vụ lỗi và tải tệp báo cáo CSV đã chụp.
    2. *Lịch xử lý định kỳ*: tạo lịch chu kỳ `>= 5` phút, xem thành công gần nhất / lượt chạy kế tiếp / thời lượng / lỗi liên tiếp, kích hoạt **Chạy ngay** và **Tạm tắt / Bật lại**.
    3. *Mốc dữ liệu & mở khóa kỳ cũ*: xem `watermark_date`, chỉnh số ngày cho phép nhập bổ sung & quy tắc chặn, mở khóa có thời hạn kèm lý do bắt buộc và bảng nhật ký kiểm toán.
- **Tích hợp `/dashboard` (`apps/web/src/components/dashboard/{source-sync-card,dashboard-view}.tsx`, `app/dashboard/page.tsx`):**
  - Nối `D03`, `D16` và `D17` trung thực theo đặc tả: tách biệt rõ mốc cập nhật/đồng bộ dữ liệu nền với mốc tải lại màn hình trình duyệt (`Tải lúc:`), hiển thị hàng đợi nền và liên kết sang `/jobs`, đồng thời **chỉ hiển thị nhãn `"Mỗi 15 phút"` khi thực sự có lịch `SOURCE_SYNC` 15 phút đang bật trong PostgreSQL** (trước khi tạo lịch hiển thị rõ `"Chưa đặt lịch đồng bộ định kỳ"`).

---

## 2. Những File Đã Tạo / Sửa

- **Tạo mới:**
  - `services/api/app/modules/jobs/{__init__,models,policy,schemas,service,worker,router}.py`
  - `services/api/migrations/versions/20261124_0011_create_job_schedules_and_control_center.py`
  - `services/api/tests/jobs/{test_jobs_unit_and_capabilities,test_jobs_postgres_integration}.py`
  - `apps/web/src/types/jobs.ts`
  - `apps/web/src/app/jobs/{layout,page}.tsx`
  - `apps/web/src/components/jobs/jobs-view.tsx`
  - `docs/orchestration/progress/JOBS-58.md`, `handovers/JOBS-58.md`, `evidence/JOBS-58_RESULTS.json`
  - `docs/orchestration/evidence/jobs_58/` (`5` ảnh PNG + `browser_qa_report.json`)
- **Chỉnh sửa:**
  - `services/api/app/core/{config,errors}.py`, `services/api/app/main.py`, `services/api/migrations/env.py`
  - `services/api/app/modules/auth/schemas.py`, `services/api/app/modules/sales/{models,service,worker}.py`, `services/api/app/modules/sources/{models,schemas,service}.py`, `services/api/app/modules/products/service.py`
  - `services/api/tests/sales/test_sales_postgres_integration.py`, `services/api/tests/products/test_products_postgres_integration.py`
  - `apps/web/src/lib/auth/{bff,redirect}.ts`, `apps/web/src/lib/api/client.ts`, `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/app/dashboard/page.tsx`, `apps/web/src/components/dashboard/{dashboard-view,source-sync-card}.tsx`
  - `apps/web/tests/unit/{auth-bff,plain-language}.test.mjs`
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/{TASK_BOARD,PROGRESS_SUMMARY,PROMPT_CATALOG_V4}.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kiểm Thử Đã Chạy (Sau Lần Sửa Code Cuối)

1. **`.\scripts\check.ps1 -EnvFile .env.auth.local` (`exit_code = 0`):**
   - Backend `pytest`: **`248 passed`** (`0` failed, `0` skipped, `144,32s` — gồm `4` test mới trong `tests/jobs/` kiểm chứng capability gating không lộ module chưa code, migration `0011` downgrade/upgrade, schedule dispatch + worker crash lease reclaim + concurrent workers `SKIP LOCKED` không double-commit, multi-file queue cancel/retry, ML retrain cô lập `FORECAST_MODELS_DIR`, late-arrival watermark block & reopen window, và RBAC/location scope).
   - Frontend `test:unit`: **`55 passed`** (`0` failed, `0` skipped).
   - Frontend `lint`: **`0` lỗi, `0` cảnh báo**; `typecheck`: **`0` lỗi**; `next build`: **`21/21` routes** (bao gồm `/jobs`).
2. **Playwright Real-Browser QA cô lập (`run_jobs_58_qa.py` + `run_jobs_58_browser.mjs`):**
   - Đạt **19/19 checks PASS** trên Chromium thật với schema PostgreSQL riêng và thư mục `LAKEHOUSE_DIR`/`FORECAST_MODELS_DIR` tạm:
     - Trước khi có lịch: `/dashboard` và `/jobs` không xuất hiện chữ `"15 phút"`, không hiện capability giả, tách rõ `"Tải lúc:"`.
     - Hủy tác vụ chờ (`QUEUED -> Đã hủy`), thử lại tác vụ lỗi (`FAILED -> Hoàn thành`) qua worker nền thật và tải `bao-cao-doanh-thu-theo-ngay-20261124.csv` (`858` bytes, có UTF-8 BOM `\xef\xbb\xbf`), xếp hàng tác vụ mới từ UI.
     - Tạo lịch `SOURCE_SYNC` 15 phút (`Đồng bộ POS mỗi 15 phút`), bấm **Chạy ngay** đồng bộ thành công đơn hàng từ mock partner, bấm **Tạm tắt** rồi **Bật lại**.
     - Lưu chính sách `REQUIRE_REOPEN` và mở khóa kỳ cũ 12 giờ, xác nhận dòng nhật ký bất biến hiển thị ngay.
     - Quay lại `/dashboard` xác nhận `D03`/`D16`/`D17` hiển thị trung thực `"Mỗi 15 phút"` sau khi lịch thật đã bật.
     - Kiểm tra 6 kích thước (`1920`, `1440`, `1280`, `768`, `375`, `720`) đạt **`0` tràn ngang**, **`0` từ cấm**, RBAC `analyst` (chỉ đọc) & `viewer` (ẩn điều hướng `/jobs` và thẻ `D17`), **`0` console/page/HTTP 5xx errors**.
3. **Canonical DB & Runtime:**
   - `retail_decision_ai` ở `20261124_0011`, `0` schema tạm còn sót ở cả app DB và test DB, bảo toàn `1` `admin`, `42.936` `sales_orders`, `240` `products`, `0` `data_sources`, `0` `job_schedules`, `0` `platform_jobs`; nguyên vẹn 4/4 SHA-256 manifest/model (`671f2687...`, `5065d5d6...`, `bc315e74...`, `6ccea152...`); `:8000/health`, `:8000/openapi.json` (`92` paths / `104` operations), `:3000/login` và `:3000/jobs` đều trả `HTTP 200`.

---

## 4. Giới Hạn & Ghi Nhận Thực Tế

- Worker lập lịch chạy cùng vòng đời tiến trình FastAPI (`PlatformJobWorker` dùng bảng PostgreSQL bền vững và khóa `FOR UPDATE SKIP LOCKED`, phù hợp kiến trúc Modular Monolith hiện tại; chưa tách cụm điều phối phân tán như Airflow/Celery theo đúng quy tắc kiến trúc dự án).
- Các loại tác vụ thuộc những phân hệ chưa triển khai (quét bất thường `ANOMALY-49`, gửi thông báo ngoài `ALERTS-36`, đồng bộ CDC `CONNECT-71`) chưa được mở trên UI/API để bảo đảm trung thực tuyệt đối theo phạm vi hiện có.

---

## 5. Bước Tiếp Theo Được Đề Xuất

- Đủ điều kiện thực hiện **Prompt 10 — `LAKE-59`: Kho dữ liệu, snapshot và từ điển** (phụ thuộc `03 METRIC-41` và `09 JOBS-58`, cả hai đã đạt `READY_FOR_REVIEW`).
