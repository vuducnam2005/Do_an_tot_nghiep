# Đặc Tả Kỹ Thuật Nhập & Quản Lý Dữ Liệu Bán Hàng (`SALES-11`)

> Tài liệu thiết kế và hợp đồng kỹ thuật cho phân hệ **Sales V1** (`services/api/app/modules/sales/`, `apps/web/src/components/sales/`, worker nền và cơ chế publish Gold bất biến).  
> Ngày chốt đặc tả M1: `2026-11-22` (Asia/Saigon).

---

## 1. Phạm Vi & Kiến Trúc Tổng Thể

1. **Nguyên tắc phân tách Operational vs. Analytical:**
   - **Operational Data Layer (PostgreSQL 18):** Lưu trạng thái nhập CSV (`sales_import_batches`, `sales_import_errors`), đơn hàng & dòng đơn chuẩn hóa (`sales_orders`, `sales_order_items`), hàng đợi job nền bền vững (`sales_import_jobs`) và trạng thái phiên bản publish (`sales_publish_state`).
   - **Analytical Data Layer (Medallion Lakehouse: DuckDB + Apache Parquet):** Sau khi giao dịch đã commit vào PostgreSQL, worker nền xuất **snapshot nhất quán toàn bộ đơn hàng thuộc scope `(source_namespace, currency, data_classification)`**, chạy qua Bronze → Silver → Gold versioned immutable (`data/lake/gold/versions/<gold_run_id>/`) và hoán đổi nguyên tử **một con trỏ manifest duy nhất** (`data/metadata/published_gold_manifest.json`).
2. **Ngoài phạm vi V1:** Không làm POS, không CRUD chỉnh sửa/xóa thủ công đơn đã nhập, không thanh toán, tồn kho, giá vốn/lợi nhuận, VAT/chiết khấu phức tạp, không XLSX, không RBAC chi tiết ngoài `is_admin`, không tách service/broker ngoài FastAPI Modular Monolith.

---

## 2. Sơ Đồ Quan Hệ Dữ Liệu PostgreSQL (ERD — Migration `20261122_0002`)

```text
auth_users (20261122_0001)
   │ 1
   │ (created_by_user_id, ON DELETE RESTRICT)
   ▼ N
sales_import_batches ──1:N──▶ sales_import_errors (ON DELETE CASCADE)
   │ 1
   ├────1:N──▶ sales_import_jobs (ON DELETE CASCADE; partial unique active job / batch)
   │
   └────1:N──▶ sales_orders (ON DELETE RESTRICT; UNIQUE(source_namespace, external_order_id))
                   │ 1
                   └────1:N──▶ sales_order_items (ON DELETE CASCADE; UNIQUE(order_id, product_id))

sales_publish_state (UNIQUE(source_namespace, currency, data_classification))
   • theo dõi data_version, published_version và publish lease
```

### Chi tiết các bảng mới (cộng thêm, không sửa bảng Auth)

1. **`sales_import_batches`**
   - Định danh & nguồn: `id` (`BIGINT` PK), `public_id` (`VARCHAR(32)` unique, `imp_<20hex>`), `source_namespace` (`VARCHAR(64)`), `source_profile` (`VARCHAR(64)`), `data_classification` (`REAL_DATA | DEMO_SYNTHETIC_DATA | EXTERNAL_RESEARCH_DATA`), `provenance_confirmed_by` (`VARCHAR(120)` nullable), `currency` (`VARCHAR(16)`, `'VND'`).
   - File & Artifact: `original_filename` (`VARCHAR(255)` — chỉ basename đã sanitize), `file_checksum_sha256` (`VARCHAR(64)`), `file_size_bytes` (`INTEGER > 0`), `raw_artifact_relpath` (`VARCHAR(512)` — tương đối theo `lakehouse_dir`).
   - Trạng thái tách biệt:
     - `import_status`: `PREVIEW_VALID` | `PREVIEW_INVALID` | `QUEUED` | `COMMITTING` | `COMMITTED` | `FAILED_COMMIT`
     - `publish_status`: `NOT_STARTED` | `PENDING` | `PUBLISHING` | `PUBLISHED` | `FAILED_PUBLISH`
   - Bộ đếm đối chiếu: `total_rows`, `valid_rows`, `error_rows`, `warning_count`, `total_orders_in_file`, `new_orders_count`, `duplicate_orders_count`, `conflict_orders_count`, `inserted_orders_count`, `inserted_items_count`, `skipped_duplicate_orders_count`.
   - Payload xem trước & lỗi an toàn: `preview_sample_json` (`TEXT`), `warnings_json` (`TEXT`), `error_code` (`VARCHAR(64)`), `error_message` (`VARCHAR(500)`).
   - Truy vết Lakehouse: `bronze_batch_id`, `silver_run_id`, `gold_run_id`, `snapshot_id`, `snapshot_watermark` (`BIGINT`).
   - Kiểm toán thời gian: `created_by_user_id` (`FK -> auth_users.id`), `created_at`, `updated_at`, `committed_at`, `published_at`.

2. **`sales_import_errors`**
   - `id` (`BIGINT` PK), `batch_id` (`FK -> sales_import_batches.id CASCADE`), `row_number` (`INTEGER >= 1`), `field_name` (`VARCHAR(64)` nullable), `error_code` (`VARCHAR(64)`), `message` (`VARCHAR(500)` tiếng Việt an toàn, không lộ raw payload hay đường dẫn hệ thống), `order_id_ref` (`VARCHAR(128)` nullable), `product_id_ref` (`VARCHAR(128)` nullable).
   - Index: `ix_sales_import_errors_batch_row (batch_id, row_number, id)`.

3. **`sales_orders`**
   - `id` (`BIGINT` PK), `public_id` (`VARCHAR(32)` unique, `ord_<20hex>`), `source_namespace` (`VARCHAR(64)`), `external_order_id` (`VARCHAR(128)`), `order_date` (`DATE`), `channel` (`VARCHAR(120)`), `currency` (`VARCHAR(16)`), `data_classification` (`VARCHAR(32)`), `item_count` (`INTEGER > 0`), `total_quantity` (`INTEGER > 0`), `total_revenue` (`NUMERIC(18,0) >= 0`), `content_hash_sha256` (`VARCHAR(64)`), `import_batch_id` (`FK -> sales_import_batches.id RESTRICT`), `created_at` (`TIMESTAMPTZ`).
   - Ràng buộc duy nhất toàn đơn: `uq_sales_orders_namespace_external_id (source_namespace, external_order_id)`.
   - Index: `(order_date DESC, id DESC)`, `(channel, order_date DESC)`, `(import_batch_id)`.

4. **`sales_order_items`**
   - `id` (`BIGINT` PK), `order_id` (`FK -> sales_orders.id CASCADE`), `product_id` (`VARCHAR(128)`), `product_name` (`VARCHAR(255)`), `category` (`VARCHAR(120)`), `quantity` (`INTEGER > 0`), `unit_price` (`NUMERIC(18,0) >= 0`), `line_revenue` (`NUMERIC(18,0) >= 0`), `source_row_number` (`INTEGER >= 2`).
   - Ràng buộc duy nhất dòng SKU trong đơn: `uq_sales_order_items_order_product (order_id, product_id)`.
   - Lưu lịch sử tên sản phẩm và đơn giá tại thời điểm giao dịch; lần nhập sau không ghi đè bản ghi cũ.

5. **`sales_import_jobs`**
   - `id` (`BIGINT` PK), `public_id` (`VARCHAR(32)` unique, `job_<20hex>`), `batch_id` (`FK -> sales_import_batches.id CASCADE`), `job_type` (`COMMIT_AND_PUBLISH | PUBLISH_ONLY`), `status` (`QUEUED | RUNNING | SUCCEEDED | FAILED`), `checkpoint` (`ENQUEUED | DB_COMMITTED | SNAPSHOT_EXPORTED | GOLD_PUBLISHED`), `attempt_count`, `max_attempts`, `worker_id`, `lease_token`, `lease_expires_at`, `heartbeat_at`, `snapshot_watermark`, `error_code`, `error_message`, `created_at`, `started_at`, `db_committed_at`, `finished_at`, `updated_at`.
   - Partial unique index: `uq_sales_import_jobs_active_batch` trên `(batch_id) WHERE status IN ('QUEUED', 'RUNNING')` — khóa cứng ở mức PostgreSQL chống tạo 2 job song song khi double-click hoặc gửi concurrent commit/retry.

6. **`sales_publish_state`**
   - `id` (`BIGINT` PK), `source_namespace`, `currency`, `data_classification` (`UNIQUE`), `data_version` (`BIGINT` default 0), `published_version` (`BIGINT` default 0), `published_gold_run_id`, `published_snapshot_id`, `published_at`, `active_publisher_lease_token`, `active_publisher_lease_expires_at`, `updated_at`.

---

## 3. Quy Tắc CSV V1, Giới Hạn, Chống Trùng & Conflict

### 3.1. Giới hạn kỹ thuật & định dạng đầu vào
- **Encoding:** UTF-8 hoặc UTF-8 BOM (`utf-8-sig`); từ chối file nhị phân, NUL byte hoặc lỗi decode UTF-8 (`INVALID_ENCODING`).
- **Delimiter:** Chỉ chấp nhận dấu phẩy `,` (chuẩn RFC 4180). Nếu header không tách được theo `,` nhưng phát hiện `;`, `\t`, `|` thì từ chối rõ (`UNSUPPORTED_DELIMITER`).
- **Giới hạn kích thước:**
  - `csv_text` UTF-8 tối đa **2 MiB (`2,097,152` bytes)** (`CSV_TOO_LARGE` / `413`).
  - Số dòng dữ liệu khác rỗng tối đa **10.000 dòng** (`TOO_MANY_ROWS` / `422`).
  - HTTP JSON body tối đa **2.5 MiB (`2,621,440` bytes)** cho `POST /sales/imports/preview` và **64 KiB (`65,536` bytes)** cho các mutation khác; đọc giới hạn theo stream ở cả BFF và FastAPI (không tin riêng header `Content-Length`).
- **Header:**
  - Bắt buộc (canonical + aliases an toàn): `order_id`, `order_date`, `product_id`, `product_name`, `quantity`, `unit_price`.
  - Tùy chọn: `category` (mặc định `"Chưa phân loại"`), `channel` (mặc định `"Không xác định"`), `currency` (mặc định `"VND"` theo `source_profile=standard_retail_vnd`; nếu có cột `currency` mà ô trống thì báo lỗi `MISSING_CURRENCY`).
  - Từ chối header trống, trùng tên cột gốc hoặc trùng sau chuẩn hóa alias (`DUPLICATE_HEADER`), hoặc dòng thừa/thiếu cột (`MALFORMED_ROW`).

### 3.2. Quy tắc chuẩn hóa & All-or-Nothing
- `order_date`: ISO date (`YYYY-MM-DD` hoặc ISO datetime hợp lệ, `>= 2000-01-01`).
- `quantity`: số nguyên dương (`> 0`). Số `<= 0` bị từ chối (`NEGATIVE_QUANTITY_UNCONFIRMED_RETURN` hoặc `INVALID_QUANTITY`).
- `unit_price`: phân tích bằng `Decimal` (không float). Chỉ chấp nhận số không âm `>= 0` biểu diễn **nguyên đồng VND** (ví dụ `50000` hoặc `50000.00` hợp lệ; `50000.5` bị từ chối với `UNSUPPORTED_CURRENCY_PRECISION`). Giá bằng `0` hợp lệ và sinh cảnh báo `ZERO_PRICE_PROMO_WARNING`.
- `currency`: chỉ hỗ trợ `VND`; mọi ngoại tệ khác bị từ chối rõ (`UNSUPPORTED_CURRENCY`), không quy đổi hay làm tròn âm thầm.
- Giao dịch có cột trạng thái hủy/hoàn (`CANCELLED_TRANSACTION`) hoặc lặp `(order_id, product_id)` trong file (`DUPLICATE_LINE_ITEM`) đều là lỗi chặn commit.
- Mọi dòng thuộc cùng một `order_id` trong file phải thống nhất `(order_date, channel, currency)` (`INCONSISTENT_ORDER_METADATA`).
- **All-or-Nothing:** Không dùng ngưỡng rejection 50% cho Sales CSV V1. **Bất kỳ 1 lỗi dòng hay 1 xung đột đơn hàng nào (`error_rows > 0` hoặc `conflict_orders_count > 0`) đều đặt `import_status = PREVIEW_INVALID` và chặn commit toàn bộ tệp (0 đơn được ghi).** Tệp thô Bronze upload và danh sách lỗi vẫn được giữ để kiểm toán.

### 3.3. Định danh đơn, chống trùng toàn đơn & chính sách Conflict
- Khóa nghiệp vụ toàn đơn: `(source_namespace, external_order_id)` (V1 lấy `source_namespace` ổn định từ cấu hình server `SALES_DEFAULT_NAMESPACE`, mặc định `"default_retail"`, không lấy tên file hay cột `channel` làm khóa).
- Tính `content_hash_sha256` chuẩn từ `(order_date.isoformat(), channel, currency, sorted_items=[(product_id, product_name, category, quantity, str(unit_price), str(line_revenue))])`.
- Khi đối chiếu với `sales_orders` hiện hữu trong PostgreSQL (tại lúc Preview và kiểm tra lại trong transaction Commit dưới `pg_advisory_xact_lock`):
  - **Không tồn tại `(source_namespace, external_order_id)`:** Phân loại `NEW` → sẽ insert đầy đủ header + items.
  - **Tồn tại và `content_hash_sha256` khớp hoàn toàn (cùng ngày, kênh, tiền tệ, đủ tập sản phẩm, số lượng, đơn giá, tên, danh mục):** Phân loại `DUPLICATE_SKIP` → **bỏ qua toàn đơn**, không ghi đè, không nhân đôi, báo rõ số lượng bỏ qua (`duplicate_orders_count` / `skipped_duplicate_orders_count`) và cảnh báo `DUPLICATE_ORDERS_SKIPPED`.
  - **Tồn tại nhưng khác bất kỳ trường header/item nào hoặc chỉ đưa lại một phần/thừa dòng của đơn cũ:** Phân loại `CONFLICT` (`ORDER_CONFLICT`) → **từ chối toàn bộ file** (`409` khi commit, `PREVIEW_INVALID` khi preview), không upsert/ghi đè đơn cũ.

---

## 4. Nguồn Gốc Dữ Liệu (Provenance) & Source Profile

- V1 cung cấp cấu hình nguồn phía server **`standard_retail_vnd`**:
  - `source_profile`: `"standard_retail_vnd"`
  - `source_namespace`: `Settings.sales_default_namespace` (mặc định `"default_retail"`)
  - `currency`: `"VND"` (cho phép mặc định `VND` khi CSV thiếu cột `currency`)
  - `data_classification`: `Settings.sales_default_classification` (mặc định `"DEMO_SYNTHETIC_DATA"`)
  - `provenance_confirmed_by`: `Settings.sales_provenance_confirmed_by` (mặc định `None`)
- **Fail-closed provenance:** Client **không được phép** truyền `data_classification` hay tự nâng cấp lên `REAL_DATA`. Nếu môi trường cố cấu hình `SALES_DEFAULT_CLASSIFICATION=REAL_DATA` mà thiếu `SALES_PROVENANCE_CONFIRMED_BY`, Backend từ chối cấu hình an toàn (`503`).
- Trong một Gold snapshot chỉ giữ một `(source_namespace, currency, data_classification)` đồng nhất. Giao diện người dùng cuối dùng copy nghiệp vụ trung tính (`"Nguồn bán hàng chuẩn (VND)"`), không hiển thị chữ demo/giả lập/synthetic/mock (`AGENTS.md` §6.2).

---

## 5. Bảng Trạng Thái & Cơ Chế Worker / Publish Bất Biến

### 5.1. Hai Checkpoint Bền Vững
| Giai đoạn | `import_status` | `publish_status` | Job `status` / `checkpoint` | Ý nghĩa & Hành động |
|---|---|---|---|---|
| Preview đạt | `PREVIEW_VALID` | `NOT_STARTED` | — | Đã lưu raw CSV upload & preview; chưa ghi `sales_orders` |
| Preview có lỗi/xung đột | `PREVIEW_INVALID` | `NOT_STARTED` | — | Đã lưu lỗi theo dòng; **bị khóa nút xác nhận** |
| Đã xác nhận (đang chờ) | `QUEUED` | `PENDING` | `QUEUED` / `ENQUEUED` | API trả `202 Accepted`; double-click trả idempotent replay |
| Đang ghi PostgreSQL | `COMMITTING` | `PENDING` | `RUNNING` / `ENQUEUED` | Worker giữ `pg_advisory_xact_lock`, chèn `sales_orders` all-or-nothing |
| Xung đột mới lúc commit | `FAILED_COMMIT` | `NOT_STARTED` | `FAILED` / `ENQUEUED` | Rollback toàn bộ đơn của batch; không chạm DB/Gold cũ |
| Đã ghi DB, chờ/đang publish | `COMMITTED` | `PENDING` / `PUBLISHING` | `RUNNING` / `DB_COMMITTED` | Đơn đã an toàn trong PostgreSQL; worker xuất full-namespace snapshot & Gold version mới |
| Hoàn tất toàn trình | `COMMITTED` | `PUBLISHED` | `SUCCEEDED` / `GOLD_PUBLISHED` | Gold version bất biến mới đã swap pointer; Dashboard cập nhật |
| Lỗi bước publish Gold | `COMMITTED` | `FAILED_PUBLISH` | `FAILED` / `DB_COMMITTED` | Đơn PostgreSQL **vẫn còn nguyên**, Gold **cũ giữ nguyên**; cho phép `POST /retry` |

### 5.2. Atomic Snapshot Publish & Consumer Consistency
1. Worker giữ publish lease (`active_publisher_lease_token`, `active_publisher_lease_expires_at`) trên `sales_publish_state` rồi đọc snapshot `REPEATABLE READ` **toàn bộ đơn hàng thuộc `(source_namespace, currency, data_classification)`** từ PostgreSQL (`sales_orders JOIN sales_order_items`), đóng DB transaction trước khi chạy DuckDB/Parquet.
2. Pipeline chạy Bronze → Silver (`max_rejection_rate=0.0`) → Gold vào `_staging/<gold_run_id>/`, kiểm tra đối chiếu chéo nội bộ lẫn đối chiếu `(total_revenue, total_orders, total_quantity)` với snapshot PostgreSQL.
3. Di chuyển thư mục staging sang thư mục phiên bất biến `data/lake/gold/versions/<gold_run_id>/` (không ghi đè file dùng chung).
4. Kiểm tra lease & `data_version >= published_version` trong DB (fencing chống job cũ ghi đè job mới), sau đó **hoán đổi nguyên tử bằng `os.replace` một file duy nhất `data/metadata/published_gold_manifest.json`** (`manifest_version=2`).
5. Mọi consumer (`GoldDuckDbAnalyticsRepository`, `read_lakehouse_status`, `ForecastingDatasetBuilder`, `ForecastRepository`, và gián tiếp `/dashboard/*`, `/analytics/overview`, `/recommendations/overview`, `/ai/insights`) đọc manifest **một lần/request** qua helper `load_active_gold_snapshot` (hỗ trợ cả manifest legacy v1 và v2, chống path traversal).
6. **Phục hồi sau restart & crash:** Khi FastAPI khởi động lại (`lifespan`), worker claim lại job có `status='QUEUED'` hoặc `status='RUNNING'` đã quá hạn `lease_expires_at`. Nếu job đã qua checkpoint `DB_COMMITTED`, worker chạy thẳng Checkpoint 2 (tạo lại snapshot toàn bộ từ PostgreSQL và publish) nên **không bao giờ chèn lặp đơn hàng**.
7. **Bảo vệ ranh giới ML Forecast:** `ForecastRepository` kiểm tra `dataset_checksum` + `data_classification` + `source_currency` của active Gold (khi là nguồn PostgreSQL operational hoặc lệch provenance) với `ModelMetadata`; nếu lệch sẽ trả trạng thái `SOURCE_MISMATCH` (`503 FORECAST_SOURCE_MISMATCH`), không hiển thị dự báo của nguồn cũ và không xóa/train lại model artifact.

---

## 6. Hợp Đồng 8 Endpoint API `/api/v1/sales/*`

Mọi endpoint đều trả JSON theo schema Pydantic và dùng `ErrorResponse` chuẩn (`error_code`, `message`, `details`); tiền tệ kiểu `Decimal` serialize dạng chuỗi nguyên chuẩn (`"50000"`) kèm `currency: "VND"`.

| Method | Path | Quyền | Tham số / Body | Response & Status |
|---|---|---|---|---|
| `GET` | `/api/v1/sales/orders` | `require_business_user` | `q` (<=100), `date_from`, `date_to`, `channel` (<=120), `page` (>=1), `page_size` (1..100, def 20), `sort` (`order_date_desc\|order_date_asc\|total_revenue_desc\|total_revenue_asc\|created_at_desc`) | `200 SalesOrderListResponse` (items, pagination, filtered summary, `available_channels`) |
| `GET` | `/api/v1/sales/orders/{id}` | `require_business_user` | `id` khớp `^ord_[0-9a-f]{16,24}$` | `200 SalesOrderDetailResponse` / `404 SALES_ORDER_NOT_FOUND` |
| `GET` | `/api/v1/sales/imports` | `require_business_user` | `page` (>=1), `page_size` (1..50, def 10) | `200 SalesImportListResponse` |
| `POST` | `/api/v1/sales/imports/preview` | `require_admin_business_user` | JSON `{filename, csv_text, source_profile?}` (<=2.5 MiB) | `200 SalesImportPreviewResponse` / `403/413/415/422` |
| `GET` | `/api/v1/sales/imports/{id}` | `require_business_user` | `id` khớp `^imp_[0-9a-f]{16,24}$` | `200 SalesImportDetailResponse` / `404` |
| `GET` | `/api/v1/sales/imports/{id}/errors` | `require_business_user` | `id` khớp regex, `page` (>=1), `page_size` (1..100, def 25) | `200 SalesImportErrorListResponse` / `404` |
| `POST` | `/api/v1/sales/imports/{id}/commit` | `require_admin_business_user` | JSON `{}` (`extra="forbid"`, không nhận rows) | `202 SalesImportCommitResponse` / `403/404/409` |
| `POST` | `/api/v1/sales/imports/{id}/retry` | `require_admin_business_user` | JSON `{}` (`extra="forbid"`) | `202 SalesImportCommitResponse` / `403/404/409` |

Mã lỗi HTTP bổ sung: `401 AUTHENTICATION_REQUIRED`, `403 PASSWORD_CHANGE_REQUIRED`, `403 ADMIN_REQUIRED`, `403 IMPORT_ACTOR_MISMATCH`, `404 SALES_ORDER_NOT_FOUND`, `404 SALES_IMPORT_NOT_FOUND`, `409 ORDER_CONFLICT`, `409 IMPORT_NOT_COMMITTABLE`, `409 IMPORT_NOT_RETRYABLE`, `413 PAYLOAD_TOO_LARGE`, `415 UNSUPPORTED_MEDIA_TYPE`, `422 VALIDATION_ERROR`, `503 DATABASE_UNAVAILABLE` / `503 FORECAST_SOURCE_MISMATCH`.

---

## 7. Hợp Đồng Onboarding & Nghiệm Thu Dữ Liệu Thật (`DATA-15`)

1. **Quy trình 7 bước trên `/sales`:**
   - **Chọn nguồn & xác nhận nguồn:** Người dùng chọn cấu hình nguồn dữ liệu hợp lệ (hiện tại là `standard_retail_vnd` — Nguồn bán hàng chuẩn VND) và đánh dấu xác nhận nguồn dữ liệu trước khi tải tệp CSV.
   - **Chọn tệp -> Kiểm tra -> Xem trước:** Backend kiểm tra UTF-8, cấu trúc cột bắt buộc (`order_id`, `order_date`, `product_id`, `product_name`, `quantity`, `unit_price`), định dạng ngày `YYYY-MM-DD`, số lượng nguyên dương, đơn giá nguyên đồng `VND`, giới hạn `<= 2 MiB` / `<= 10.000 dòng`, phân loại `NEW` / `DUPLICATE_SKIP` / `CONFLICT`, và trả danh sách lỗi theo dòng.
   - **Xác nhận lưu giao dịch:** Transaction all-or-nothing vào PostgreSQL (`Đã lưu giao dịch`).
   - **Cập nhật báo cáo:** Worker xuất toàn bộ snapshot của `source_namespace` và hoán đổi `published_gold_manifest.json` nguyên tử (`Đã cập nhật báo cáo`); hỗ trợ thử lại bước cập nhật báo cáo (`POST /retry`) mà không chèn lại đơn hàng.
2. **Bảo toàn metadata nguồn gốc:**
   - Mỗi batch trong `sales_import_batches` lưu đầy đủ: tệp thô bất biến tại `raw_artifact_relpath`, `file_checksum_sha256`, `created_at`, `source_profile`, `source_namespace`, `data_classification`, `provenance_confirmed_by`, `created_by_user_id`, cùng lịch sử job (`sales_import_jobs`).
   - API `SalesImportBatchSummary` giữ các trường provenance có cấu trúc (`source_profile`, `source_label`, `source_namespace`, `data_classification`, `provenance_confirmed_by`, `file_checksum_sha256`, `gold_run_id`, `snapshot_id`, `snapshot_watermark`), trong khi UI tuân thủ chuẩn tiếng Việt đời thường của UI-14 (không hiển thị tên bảng/layer/SDK/mã kỹ thuật).
