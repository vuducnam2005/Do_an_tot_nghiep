# Handover — LAKE-59 (Kho dữ liệu, snapshot và từ điển)

> **Task:** `LAKE-59` (Prompt 10/45, Đợt B — v4) | **Ngày:** `2026-11-25` (Asia/Saigon) | **Trạng thái:** **`READY_FOR_REVIEW`**
> **Website bàn giao:** `http://127.0.0.1:3000` (API nội bộ `http://127.0.0.1:8000`) | **Git:** `main` (`HEAD UNBORN`), chưa commit/push/deploy.

---

## 1. Tóm Tắt Những Gì Đã Thực Hiện

### 1.1. Danh Mục Kho Dữ Liệu, Từ Điển Trường, Phiên Chụp, Tra Cứu `As-Of` & Kế Hoạch Bảo Lưu (`/api/v1/lakehouse/*`)
- **Migration PostgreSQL `20261124_0012` (`services/api/migrations/versions/20261124_0012_create_lakehouse_governance_and_retention.py`):**
  - Tạo 2 bảng quản trị kho dữ liệu theo `source_namespace`:
    1. `lakehouse_retention_policies` (`lpol_...`, ràng buộc CHECK cứng `keep_bronze_immutable IS TRUE`, `min_retain_versions >= 2`, `min_retain_days >= 1`).
    2. `lakehouse_governance_events` (`lgov_...`, nhật ký kiểm toán bất biến cho `SNAPSHOT_PROMOTED`, `SNAPSHOT_ROLLED_BACK`, `RETENTION_POLICY_UPDATED`, `RETENTION_DRY_RUN`, `RETENTION_CLEANUP_EXECUTED`, lưu phiên nguồn/đích và trạng thái đồng bộ dự báo).
  - Bổ sung quyền `lakehouse:view` (`admin`, `manager`, `analyst`) và `lakehouse:manage` (`admin`, `manager`).
- **Danh mục tập dữ liệu, Từ điển trường & Dòng chảy hai chiều (`dictionary.py`, `service.py`, `router.py`):**
  - Chuẩn hóa từ điển 10 tập dữ liệu xuyên suốt từ tầng giao dịch vận hành tới các tập tổng hợp phân tích và dự báo bằng tiếng Việt rõ nghĩa, liên kết trực tiếp tới `METRIC-41` (`v1.0.0`: `gross_revenue`, `distinct_orders`, `units_sold`, `average_order_value`).
  - Đối chiếu danh sách cột thực tế trên tệp Parquet bằng DuckDB `DESCRIBE` để phát hiện lệch trường (`SCHEMA_DRIFT_DETECTED`), hỗ trợ tìm kiếm theo từ khóa/tầng (`GET /api/v1/lakehouse/catalog`) và truy vết dòng chảy hai chiều 6 nút × 5 cạnh cho phiên chụp đang hoạt động hoặc lịch sử (`GET /api/v1/lakehouse/lineage`).
  - Trình bày trung thực kiến trúc **Lightweight Local Lakehouse** (`architecture_mode = "LIGHTWEIGHT_LOCAL_LAKEHOUSE"`, `iceberg_enabled = False`, `distributed_catalog_enabled = False`, `upgrade_target_code = "LAKE-72"`), không tự dựng hoặc tuyên bố có Apache Iceberg / distributed catalog.
- **Trình duyệt phiên chụp, Đọc `As-Of` nhất quán & Kích hoạt/Khôi phục nguyên tử:**
  - `GET /api/v1/lakehouse/snapshots` & `GET /api/v1/lakehouse/snapshots/{snapshot_ref}/as-of`: chặn chặt path traversal bằng regex nghiêm ngặt và `resolve_safe_lakehouse_path` + kiểm tra `relative_to`, kiểm tra khớp `source_namespace`, đọc toàn bộ tổng hợp doanh thu, xu hướng ngày, mặt hàng dẫn đầu và cơ cấu nhóm hàng **từ cùng một phiên chụp duy nhất**, thực thi phạm vi chi nhánh `ORG-45` (`UserLocationScope`) và tính toán chênh lệch chính xác (`revenue_delta`, `orders_delta`, `quantity_delta`) khi so với phiên chụp khác.
  - `POST /api/v1/lakehouse/snapshots/{snapshot_ref}/activate`: giữ khóa `pg_advisory_xact_lock`, xác thực SHA-256 của toàn bộ tệp Parquet và kiểm tra đối chiếu tổng chéo DuckDB trước khi ghi nguyên tử `published_gold_manifest.json` + cập nhật `SalesPublishState` + ghi `LakehouseGovernanceEvent`; tự động khôi phục byte-for-byte con trỏ cũ nếu bước commit DB gặp sự cố; tự động phát hiện và báo `SOURCE_MISMATCH` khi phiên chụp đang hoạt động lệch khỏi bản dự báo đã lưu (`active_model.json`).
- **Kế hoạch bảo lưu an toàn (`GET /retention-plan`, `PUT /retention-policy`, `POST /retention-plan/apply`):**
  - Tuyệt đối không sửa hoặc xóa bất kỳ đợt dữ liệu tiếp nhận gốc (Bronze) nào (`keep_bronze_immutable = True`, `bronze_untouched = True`).
  - Tự động quét và khóa bảo vệ mọi phiên chụp đang hoạt động (`ACTIVE_SNAPSHOT`), đang được `active_model.json` tham chiếu (`REFERENCED_BY_FORECAST`), đang được `SalesPublishState` hoặc tác vụ nền tham chiếu, hoặc nằm trong cửa sổ số phiên bản / số ngày tối thiểu; hỗ trợ chạy thử (`dry_run = True`) trước khi thu hồi các phiên bản cũ không còn tham chiếu.

### 1.2. Giao Diện `/lakehouse` Tiếng Việt Đời Thường, Same-Origin BFF & Kết Nối `/dashboard` / `/data-quality`
- **Same-Origin BFF & Điều hướng (`apps/web/src/lib/auth/{bff,redirect}.ts`, `components/layout/nav-items.ts`, `lib/api/client.ts`):**
  - Mở allowlist `/lakehouse` và 9 route `/api/v1/lakehouse/*` (chặn chặt tham số `snapshot_ref` sai mẫu hoặc chứa `..`), thêm mục điều hướng **Kho dữ liệu & từ điển** (`lakehouse:view`) và định nghĩa `apps/web/src/types/lakehouse.ts` strict TypeScript không dùng `any`.
- **Màn hình `/lakehouse` (`apps/web/src/app/lakehouse/{layout,page}.tsx`, `components/lakehouse/lakehouse-view.tsx`):**
  - Giao diện 4 tab tiếng Việt đời thường (được bảo vệ tự động trong `plain-language.test.mjs`, `0` thuật ngữ kỹ thuật cấm):
    1. *Danh mục & từ điển*: tìm kiếm từ khóa, lọc tầng dữ liệu, xem bảng từ điển trường mở rộng kèm quy tắc chuẩn hóa và chỉ số chuẩn `v1.0.0`.
    2. *Dòng chảy nguồn gốc*: sơ đồ 6 bước chuyển tiếp hai chiều, bộ chọn xem dòng chảy của phiên chụp hiện tại hoặc lịch sử, huy hiệu đồng bộ dự báo.
    3. *Phiên chụp & đối chiếu*: bảng phiên chụp kèm nhãn toàn vẹn & lý do bảo vệ, khung tra cứu `as-of` đối chiếu chênh lệch doanh thu/đơn/sản lượng, và hộp xác nhận kích hoạt/khôi phục nguyên tử có bắt buộc nhập lý do kiểm toán (chỉ mở cho `lakehouse:manage`).
    4. *Bảo lưu & kiểm toán*: biểu mẫu chính sách lưu giữ, nút **Kiểm tra thử (không xóa tệp)** & **Thu hồi phiên hết hạn**, bảng chi tiết lý do khóa bảo vệ và bảng nhật ký kiểm toán bất biến.
- **Kết nối từ Tổng quan & Chất lượng dữ liệu (`dashboard-view.tsx`, `dashboard-side-widgets.tsx`, `data-quality-view.tsx`):**
  - Gắn liên kết trực tiếp từ nhãn nguồn dữ liệu `D03` (`/dashboard` -> `/lakehouse?tab=flow`), từ thẻ `Chất lượng dữ liệu` `D11` (`/dashboard` -> `/lakehouse?tab=snapshots`) và từ thanh công cụ trang `/data-quality` -> `/lakehouse` theo đúng quyền `lakehouse:view`.

---

## 2. Những File Đã Tạo / Sửa

- **Tạo mới:**
  - `services/api/app/modules/lakehouse/{__init__,models,dictionary,schemas,service,router}.py`
  - `services/api/migrations/versions/20261124_0012_create_lakehouse_governance_and_retention.py`
  - `services/api/tests/lakehouse/{test_lakehouse_unit_and_guards,test_lakehouse_postgres_integration}.py`
  - `apps/web/src/types/lakehouse.ts`
  - `apps/web/src/app/lakehouse/{layout,page}.tsx`
  - `apps/web/src/components/lakehouse/lakehouse-view.tsx`
  - `docs/orchestration/progress/LAKE-59.md`, `handovers/LAKE-59.md`, `evidence/LAKE-59_RESULTS.json`
  - `docs/orchestration/evidence/lake_59/` (`6` ảnh PNG + `browser_qa_report.json`)
- **Chỉnh sửa:**
  - `services/api/app/core/errors.py`, `services/api/app/main.py`, `services/api/migrations/env.py`, `services/api/app/modules/auth/schemas.py`
  - `apps/web/src/lib/auth/{bff,redirect}.ts`, `apps/web/src/lib/api/client.ts`, `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/app/dashboard/page.tsx`, `apps/web/src/components/dashboard/{dashboard-view,dashboard-side-widgets}.tsx`
  - `apps/web/src/app/data-quality/page.tsx`, `apps/web/src/components/quality/data-quality-view.tsx`
  - `apps/web/tests/unit/{auth-bff,plain-language}.test.mjs`
  - `docs/DATA_ARCHITECTURE.md`, `docs/PROJECT_STATUS.md`, `docs/orchestration/{TASK_BOARD,PROGRESS_SUMMARY,PROMPT_CATALOG_V4}.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kiểm Thử Đã Chạy (Sau Lần Sửa Code Cuối)

1. **`.\scripts\check.ps1 -EnvFile .env.auth.local` (`exit_code = 0`):**
   - Backend `pytest`: **`252 passed`** (`0` failed, `0` skipped — gồm `4` test suite mới trong `tests/lakehouse/`).
   - Frontend `test:unit`: **`56 passed`** (`0` failed, `0` skipped).
   - Frontend `lint`: **`0` lỗi, `0` cảnh báo**; `typecheck`: **`0` lỗi**; `next build`: **`22/22` routes** (bao gồm `/lakehouse`).
2. **Playwright Real-Browser QA cô lập (`run_lake_59_qa.py` + `run_lake_59_browser.mjs`):**
   - Đạt **`21/21` checks PASS** trên Chromium thật với PostgreSQL schema riêng và thư mục kho dữ liệu/mô hình tạm:
     - Điều hướng từ `/dashboard` (`D03`, `D11`) và `/data-quality` sang `/lakehouse`.
     - Kiểm tra dòng chảy nguồn gốc hai chiều, thông tin kiến trúc cục bộ trung thực (`LAKE-72`), bảng từ điển trường tiếng Việt gắn `METRIC-41` (`v1.0.0`) và tìm kiếm từ khóa (`"tồn kho"` -> `1` tập khớp).
     - Tra cứu `as-of` phiên bản `#2` (`11.200.000 ₫`) và đối chiếu chênh lệch chính xác với `#3` (`-1.000.000 ₫`, `-5 đơn`, `-10 sản phẩm`).
     - Khôi phục nguyên tử `#3 -> #2`: xuất hiện cảnh báo lệch dự báo doanh thu và `/dashboard` cập nhật tức thì doanh thu `#2` (`11.200.000 ₫`).
     - Rà soát bảo lưu (`min_retain_versions = 2`, `min_retain_days = 30`): khóa bảo vệ cả `#2` (`Đang hoạt động`) và `#3` (`Neo bởi dự báo`), chạy `dry-run` giữ nguyên tệp, sau đó thu hồi an toàn riêng `#1` (45 ngày, không tham chiếu) trong khi giữ nguyên `3` đợt tệp gốc bất biến và ghi đầy đủ nhật ký kiểm toán; kích hoạt lại `#3` khôi phục trạng thái khớp dự báo.
     - Kiểm tra 6 kích thước (`1920`, `1440`, `1280`, `768`, `375`, `720`) đạt **`0px` tràn ngang**, **`0` thuật ngữ cấm**, RBAC `analyst` (chỉ xem) & `viewer` (ẩn sidebar + chặn truy cập trực tiếp), **`0` console/page/HTTP 5xx errors**.
3. **Canonical DB & Runtime:**
   - `retail_decision_ai` ở `20261124_0012`, `0` schema tạm còn sót ở cả app DB và test DB, bảo toàn `1` `admin`, `42.936` `sales_orders`, `240` `products`, `0` bản ghi quản trị thử nghiệm; nguyên vẹn `4/4` SHA-256 manifest/model (`671f2687...`, `5065d5d6...`, `bc315e74...`, `6ccea152...`); `:8000/health`, `:8000/openapi.json` (`101` paths / `113` operations), `:3000/login` và `:3000/lakehouse` đều trả `HTTP 200`.

---

## 4. Giới Hạn Hiện Hành & Bước Tiếp Theo Đề Xuất

- **Giới hạn trung thực:** Kho dữ liệu phân tích tiếp tục vận hành theo mô hình **Lightweight Local Lakehouse** (DuckDB + Apache Parquet cục bộ theo `source_namespace`); chưa triển khai định dạng bảng phân tán Apache Iceberg / object storage S3-MinIO (thuộc `43 LAKE-72`), và dữ liệu hiện hành giữ phân loại `DEMO_SYNTHETIC_DATA`.
- **Bước tiếp theo đề xuất:** Khi người dùng phê duyệt `LAKE-59`, có thể chuyển sang **Prompt 11 — `QUALITY-42`: Chất lượng, profiling, freshness và hợp đồng dữ liệu** (`docs/orchestration/prompts/v4/11-QUALITY-42-profiling-contracts.md`, đã hội đủ phụ thuộc `03 METRIC-41`, `09 JOBS-58`, `10 LAKE-59`).
