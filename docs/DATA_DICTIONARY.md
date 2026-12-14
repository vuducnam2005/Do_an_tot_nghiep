# Từ Điển Dữ Liệu (Data Dictionary) — Medallion Lakehouse

> Mô tả cấu trúc từng dataset trong các tầng Bronze, Silver và Gold của **Retail Decision AI** (Phase 02). Không bao gồm cột tồn kho, giá vốn, lợi nhuận hay khách hàng vì nguồn hiện tại chưa cung cấp.

---

## 1. Bronze Layer: `bronze/sales/batch=<batch_id>/raw.csv`

- **Ý nghĩa:** Bản sao nguyên trạng 1-1 từ nguồn CSV đầu vào (`data/demo_sales.csv` hoặc nguồn khác).
- **Siêu dữ liệu đi kèm (`bronze_metadata.json`):** `batch_id`, `source_name`, `source_format`, `data_classification`, `source_checksum_sha256`, `input_row_count`, `ingested_at`, `status`, `raw_file_relpath`.

---

## 2. Silver Layer

### 2.1. `silver/sales/batch=<batch_id>/valid_sales.parquet`

| Trường | Kiểu Arrow / Parquet | Ý nghĩa | Nguồn / Quy tắc biến đổi |
|---|---|---|---|
| `transaction_id` | `string` | Mã dòng giao dịch duy nhất | Đọc từ `transaction_id` nếu có, hoặc sinh ổn định `<batch_id>:R<row>` |
| `order_id` | `string` | Mã đơn hàng | Trim khoảng trắng từ cột `order_id` / `InvoiceNo`, bắt buộc khác rỗng |
| `order_date` | `date32` | Ngày phát sinh giao dịch | Parse chuẩn ISO date/datetime (`>= 2000-01-01`) |
| `product_id` | `string` | Mã SKU sản phẩm | Trim khoảng trắng từ cột `product_id` / `StockCode`, bắt buộc khác rỗng |
| `product_name` | `string` | Tên sản phẩm bán lẻ | Trim khoảng trắng từ cột `product_name` / `Description`, bắt buộc khác rỗng |
| `category` | `string` | Nhóm ngành hàng | Trim; mặc định `"Chưa phân loại"` nếu trống hoặc nguồn không có |
| `channel` | `string` | Kênh hoặc cửa hàng bán | Trim; mặc định `"Không xác định"` nếu thiếu/trống |
| `currency` | `string` | Đơn vị tiền tệ gốc | Đọc từ `currency` nếu nguồn có (không tự đổi GBP→VND); mặc định `"VND"` nếu nguồn không có cột tiền tệ |
| `quantity` | `int64` | Số lượng bán trong dòng đơn | Parse số nguyên `> 0` (giá trị âm tách sang `NEGATIVE_QUANTITY_UNCONFIRMED_RETURN`) |
| `unit_price` | `decimal128(18,2)` | Đơn giá (VND) | Parse số `>= 0`, làm tròn 2 chữ số thập phân |
| `line_revenue` | `int64` | Doanh thu dòng (VND) | `ROUND(quantity * unit_price, 0)` |
| `bronze_batch_id` | `string` | Mã batch Bronze nguồn | Gắn tự động để truy vết lineage |
| `data_classification` | `string` | Phân loại dữ liệu | `DEMO_SYNTHETIC_DATA` / `REAL_DATA` / `EXTERNAL_RESEARCH_DATA` |
| `source_row_number` | `int64` | Số thứ tự dòng trong CSV nguồn | Phục vụ đối chiếu kiểm toán |

### 2.2. `silver/sales/batch=<batch_id>/rejected_records.parquet`

| Trường | Kiểu Arrow / Parquet | Ý nghĩa |
|---|---|---|
| `row_number` | `int64` | Số dòng gốc trong CSV nguồn |
| `error_code` | `string` | Mã lỗi chuẩn hóa (`MISSING_REQUIRED_FIELD`, `INVALID_DATE`, `INVALID_QUANTITY`, `INVALID_UNIT_PRICE`, `DUPLICATE_LINE_ITEM`) |
| `error_reason` | `string` | Giải thích lý do từ chối bằng tiếng Việt |
| `raw_order_id` | `string` (nullable) | Giá trị `order_id` thô để tra cứu nhanh |
| `raw_product_id` | `string` (nullable) | Giá trị `product_id` thô để tra cứu nhanh |
| `raw_payload_json` | `string` | Toàn bộ dòng dữ liệu thô dạng JSON |

---

## 3. Gold Layer (`data/lake/gold/`)

### 3.1. `daily_revenue.parquet`
| Trường | Kiểu Parquet (DuckDB) | Ý nghĩa & Công thức |
|---|---|---|
| `date` | `DATE` | Ngày giao dịch (`order_date`), sắp xếp tăng dần |
| `revenue` | `BIGINT` | `SUM(line_revenue)` theo ngày (VND) |
| `order_count` | `BIGINT` | `COUNT(DISTINCT order_id)` trong ngày |
| `quantity_sold` | `BIGINT` | `SUM(quantity)` trong ngày |
| `data_classification` | `VARCHAR` | Phân loại nguồn dữ liệu |
| `silver_run_id` | `VARCHAR` | Mã phiên xử lý Silver tạo ra bảng này |
| `bronze_batch_id` | `VARCHAR` | Mã batch Bronze gốc |

### 3.2. `product_performance.parquet`
| Trường | Kiểu Parquet (DuckDB) | Ý nghĩa & Công thức |
|---|---|---|
| `product_id` | `VARCHAR` | Mã SKU sản phẩm (duy nhất 1 dòng/SKU) |
| `product_name` | `VARCHAR` | Tên sản phẩm (`MAX(product_name)`) |
| `category` | `VARCHAR` | Nhóm ngành hàng (`MAX(category)`) |
| `total_quantity_sold` | `BIGINT` | `SUM(quantity)` theo sản phẩm |
| `total_revenue` | `BIGINT` | `SUM(line_revenue)` theo sản phẩm (VND) |
| `order_count` | `BIGINT` | `COUNT(DISTINCT order_id)` có chứa sản phẩm này |
| `data_classification`, `silver_run_id`, `bronze_batch_id` | `VARCHAR` | Metadata phân loại và truy vết lineage |

### 3.3. `category_performance.parquet` *(Bổ sung Phase 03)*
| Trường | Kiểu Parquet (DuckDB) | Ý nghĩa & Công thức |
|---|---|---|
| `category` | `VARCHAR` | Tên nhóm ngành hàng |
| `total_revenue` | `BIGINT` | `SUM(line_revenue)` theo danh mục |
| `total_quantity_sold` | `BIGINT` | `SUM(quantity)` theo danh mục |
| `order_count` | `BIGINT` | `COUNT(DISTINCT order_id)` có chứa sản phẩm thuộc danh mục |
| `product_count` | `BIGINT` | `COUNT(DISTINCT product_id)` trong danh mục |
| `revenue_share_pct` | `DOUBLE` | Tỷ trọng doanh thu (%) của danh mục trên tổng doanh thu |
| `currency`, `data_classification`, `silver_run_id`, `bronze_batch_id` | `VARCHAR` | Tiền tệ gốc, phân loại nguồn và truy vết lineage |

### 3.4. `sales_summary.parquet`
| Trường | Kiểu Parquet (DuckDB) | Ý nghĩa & Công thức |
|---|---|---|
| `period_start` | `DATE` | `MIN(order_date)` trong tập dữ liệu hợp lệ |
| `period_end` | `DATE` | `MAX(order_date)` trong tập dữ liệu hợp lệ |
| `total_revenue` | `BIGINT` | `SUM(line_revenue)` toàn kỳ (VND hoặc tiền tệ gốc) |
| `total_orders` | `BIGINT` | `COUNT(DISTINCT order_id)` toàn kỳ |
| `total_quantity_sold` | `BIGINT` | `SUM(quantity)` toàn kỳ |
| `total_valid_records` | `BIGINT` | Số dòng hợp lệ trong Silver |
| `currency`, `data_classification`, `silver_run_id`, `bronze_batch_id`, `published_at` | `VARCHAR` | Tiền tệ gốc, phân loại, lineage và thời điểm publish ISO UTC |

### 3.5. `forecasting_dataset.parquet` *(Có điều kiện)*
- **Điều kiện tạo:** Chỉ sinh khi số ngày lịch sử khác nhau `>= min_forecasting_days` (mặc định `30` ngày). Với `data/demo_sales.csv` (14 ngày), dataset này mang trạng thái `SKIPPED_INSUFFICIENT_HISTORY`.
- **Schema khi đủ điều kiện:** `date` (`DATE`), `product_id` (`VARCHAR`), `historical_quantity` (`BIGINT`), `historical_revenue` (`BIGINT`), `data_classification`, `silver_run_id`, `bronze_batch_id`.

---

## 4. Giả Định Nghiệp Vụ Đang Áp Dụng (`ASSUMPTION`)

1. Doanh thu hiện tại là doanh thu dòng gộp (`quantity × unit_price`), chưa trừ chiết khấu, hoàn hủy hoặc thuế VAT.
2. Đơn hàng có `quantity <= 0` (đơn trả hàng/điều chỉnh âm) tạm thời bị từ chối ở tầng Silver cho tới khi nghiệp vụ hoàn trả được xác nhận.
3. Trong cùng một đơn hàng (`order_id`), mỗi `product_id` chỉ được xuất hiện 1 lần; dòng lặp bị tách vào `rejected_records.parquet`.
4. Nếu có giao dịch thật trong tương lai có nhiều dòng cùng SKU trên một hóa đơn POS, quy tắc `(order_id, product_id)` sẽ cần xác nhận lại để gộp số lượng thay vì loại bỏ.

---

## 5. Operational Data Layer (PostgreSQL — SALES-11)

Migration `20261122_0002_create_sales_import_and_orders.py` bổ sung 6 bảng nghiệp vụ bán hàng trong PostgreSQL (tồn tại song song với `auth_users` và `auth_sessions`):

### 5.1. `sales_import_batches`
Lưu thông tin kiểm toán và trạng thái tách biệt của mỗi phiên kiểm tra / nhập CSV:
- Khóa chính/định danh: `id` (`BIGINT`), `public_id` (`VARCHAR(32)`, định dạng `imp_<20hex>`).
- Provenance nguồn: `source_namespace`, `source_profile` (`standard_retail_vnd`), `data_classification` (`REAL_DATA | DEMO_SYNTHETIC_DATA | EXTERNAL_RESEARCH_DATA`), `provenance_confirmed_by`, `currency` (`VND`).
- Tệp thô & kiểm toán: `original_filename` (basename đã sanitize), `file_checksum_sha256`, `file_size_bytes` (`> 0`, ≤ 2 MiB), `raw_artifact_relpath` (trỏ tới `bronze/sales_uploads/batch=<id>/raw.csv`).
- Trạng thái kép: `import_status` (`PREVIEW_VALID | PREVIEW_INVALID | QUEUED | COMMITTING | COMMITTED | FAILED_COMMIT`) và `publish_status` (`NOT_STARTED | PENDING | PUBLISHING | PUBLISHED | FAILED_PUBLISH`).
- Thống kê kiểm đếm: `total_rows`, `valid_rows`, `error_rows`, `warning_count`, `total_orders_in_file`, `new_orders_count`, `duplicate_orders_count`, `conflict_orders_count`, `inserted_orders_count`, `inserted_items_count`, `skipped_duplicate_orders_count`.
- Liên kết lineage: `bronze_batch_id`, `silver_run_id`, `gold_run_id`, `snapshot_id`, `snapshot_watermark`, `created_by_user_id` (`FK -> auth_users.id`), `created_at`, `committed_at`, `published_at`.

### 5.2. `sales_import_errors`
Lưu lỗi từng dòng hoặc xung đột toàn đơn đã được làm sạch (không chứa đường dẫn đĩa hay raw CSV):
- `id`, `batch_id` (`FK -> sales_import_batches.id CASCADE`), `row_number` (`>= 1`), `field_name`, `error_code`, `message` (tiếng Việt), `order_id_ref`, `product_id_ref`.

### 5.3. `sales_orders`
Bảng sổ đơn hàng vận hành đã commit all-or-nothing:
- `id`, `public_id` (`ord_<20hex>`), `source_namespace`, `external_order_id`, `order_date` (`DATE`), `channel`, `currency`, `data_classification`.
- Tổng hợp bất biến: `item_count` (`> 0`), `total_quantity` (`> 0`), `total_revenue` (`NUMERIC(18,0) >= 0`), `content_hash_sha256` (SHA-256 trên header chuẩn + danh sách item sắp theo `product_id`).
- Ràng buộc duy nhất toàn đơn: `uq_sales_orders_namespace_external_id (source_namespace, external_order_id)`. Liên kết `import_batch_id`.

### 5.4. `sales_order_items`
Chi tiết dòng sản phẩm thuộc đơn hàng (giữ nguyên tên hàng và đơn giá lịch sử tại thời điểm giao dịch):
- `id`, `order_id` (`FK -> sales_orders.id CASCADE`), `product_id`, `product_name`, `category`, `quantity` (`> 0`), `unit_price` (`NUMERIC(18,0) >= 0`), `line_revenue` (`NUMERIC(18,0) >= 0`), `source_row_number` (`>= 2`).
- Ràng buộc duy nhất dòng trong đơn: `uq_sales_order_items_order_product (order_id, product_id)`.

### 5.5. `sales_import_jobs` & `sales_publish_state`
- `sales_import_jobs`: hàng đợi job bền (`job_<20hex>`), `job_type` (`COMMIT_AND_PUBLISH | PUBLISH_ONLY`), `status` (`QUEUED | RUNNING | SUCCEEDED | FAILED`), `checkpoint` (`ENQUEUED | DB_COMMITTED | SNAPSHOT_EXPORTED | GOLD_PUBLISHED`), `lease_token`, `lease_expires_at`, `heartbeat_at`, `snapshot_watermark`; partial unique index `uq_sales_import_jobs_active_batch` bảo đảm mỗi batch có tối đa 1 job đang hoạt động.
- `sales_publish_state`: khóa theo phạm vi `(source_namespace, currency, data_classification)` giữ `data_version`, `published_version`, `published_gold_run_id`, `published_snapshot_id`, `active_publisher_lease_token`, `active_publisher_lease_expires_at` để chống job cũ ghi đè snapshot mới.

### 5.6. Gold Manifest `v2` (`published_gold_manifest.json`)
- Tương thích ngược hoàn toàn với manifest `v1` hiện hành (`manifest_version=1`), đồng thời bổ sung cho snapshot mới (`manifest_version=2`): `gold_version_dir_relpath` (`gold/versions/<gold_run_id>`), `source_namespace`, `snapshot_id`, `snapshot_version`, `source_origin`, và `sha256` trên từng artifact trong `datasets[]`.

### 5.7. Quy tắc Provenance & Tiếp nhận Dữ liệu Thật (DATA-15)
- **Tệp gốc bất biến:** Mọi lần kiểm tra/nhập CSV qua `/sales` đều lưu nguyên trạng tệp thô tại `bronze/sales_uploads/batch=<import_id>/raw.csv`, kèm `file_checksum_sha256`, `file_size_bytes`, `created_at`, `source_profile`, `source_namespace`, `created_by_user_id` và `provenance_confirmed_by`. Không ghi đè batch lịch sử.
- **Fail-closed mặc định:** Khi biến môi trường `SALES_DEFAULT_CLASSIFICATION` chưa được cấu hình tường minh hoặc chưa có `SALES_PROVENANCE_CONFIRMED_BY`, mọi batch mới bắt buộc mang nhãn `DEMO_SYNTHETIC_DATA` (dù kiểm thử bằng tệp nào). Tuyệt đối không tạo dữ liệu giả để gắn `REAL_DATA`.
- **Trạng thái công khai so với nội bộ:** API và metadata lưu đầy đủ `data_classification`, `source_namespace`, `provenance_confirmed_by`, `file_checksum_sha256`, `gold_run_id`, `snapshot_id`, `snapshot_watermark`; giao diện người dùng hiển thị bằng tiếng Việt đời thường theo chuẩn UI-14 (không phơi nhãn kỹ thuật hay thuật ngữ `demo/mock/Gold/Parquet`).

---

## 6. Operational Product Catalog & Inventory Layer (`PRODUCTS-17`)

Migration `20261123_0004_create_products_and_inventory.py` bổ sung 6 bảng nghiệp vụ danh mục và tồn kho trong PostgreSQL Operational DB, độc lập với ảnh chụp đơn hàng `sales_order_items`:

### 6.1. `product_categories`
- `id` (`BIGINT`), `source_namespace` (`VARCHAR(64)`), `name` (`VARCHAR(120)`), `normalized_name` (`VARCHAR(120)`), `is_active` (`BOOLEAN`), `created_at`, `updated_at`.
- Ràng buộc duy nhất: `(source_namespace, normalized_name)`.

### 6.2. `products`
- Định danh: `id` (`BIGINT`), `public_id` (`VARCHAR(32)`, `prd_<20hex>`), `source_namespace` (`VARCHAR(64)`), `external_product_id` (`VARCHAR(128)`), `product_name` (`VARCHAR(255)`).
- Phân nhóm, đơn vị & giá: `category_id` (`FK -> product_categories.id`), `unit` (`VARCHAR(64)` nullable, ví dụ `hộp`, `chai`, `gói`), `selling_price` (`NUMERIC(18, 2)` nullable, `>= 0`; chuẩn hóa từ `selling_price` hoặc alias `list_price` / `unit_price` / `gia_ban` / `gia_niem_yet`), `cost_price` (`NUMERIC(18, 2)` nullable, `>= 0`), `currency` (`VARCHAR(16)`, mặc định `'VND'`), `reorder_point` (`INTEGER` nullable, `>= 0`).
- Trạng thái & provenance: `status` (`'ACTIVE' | 'INACTIVE'`, có thể đọc từ `status` hoặc `is_active`), `data_classification` (`REAL_DATA | DEMO_SYNTHETIC_DATA | EXTERNAL_RESEARCH_DATA`), `provenance_confirmed_by`, `last_import_batch_id` (`FK -> product_import_batches.id`), `created_by_user_id`, `updated_by_user_id`, `created_at`, `updated_at`.
- Ràng buộc duy nhất: `uq_products_namespace_external_id (source_namespace, external_product_id)`.

### 6.3. `inventory_items`
- Tồn kho hiện tại tổng hợp theo từng sản phẩm (`1-1`): `id`, `product_id` (`UNIQUE FK -> products.id CASCADE`), `source_namespace`, `on_hand_quantity` (`INTEGER NOT NULL DEFAULT 0`, `CHECK >= 0`), `last_adjusted_at`, `last_adjusted_by_user_id`, `updated_at`.

### 6.4. `inventory_adjustments`
- Nhật ký điều chỉnh tồn kho bất biến (chỉ thêm mới, không sửa/xóa): `id`, `public_id` (`adj_<20hex>`), `source_namespace`, `product_id` (`FK -> products.id RESTRICT`), `adjustment_type` (`'INITIAL_IMPORT' | 'RESTOCK' | 'CORRECTION' | 'DAMAGE_LOSS' | 'STOCKTAKE' | 'IMPORT_SYNC' | 'SNAPSHOT_IMPORT'`), `quantity_delta` (`INTEGER`), `quantity_before` (`INTEGER >= 0`), `quantity_after` (`INTEGER >= 0`), `reason` (`VARCHAR(500)`), `idempotency_key` (`VARCHAR(64)` nullable, unique per `(source_namespace, product_id, idempotency_key)` khi khác `NULL`), `adjusted_by_user_id` (`FK -> auth_users.id RESTRICT`), `import_batch_id` (`FK -> product_import_batches.id` nullable), `created_at`.

### 6.5. `product_import_batches` & `product_import_errors`
- Hai bảng kiểm toán cho luồng import CSV danh mục/tồn kho 2 bước (`PREVIEW_VALID | PREVIEW_INVALID | COMMITTED | FAILED_COMMIT`):
  - `product_import_batches`: `public_id` (`pip_<20hex>`), `source_namespace`, `source_profile`, `data_classification`, `provenance_confirmed_by`, `currency`, `original_filename`, `file_checksum_sha256`, `file_size_bytes`, thống kê `total_rows`, `valid_rows`, `error_rows`, `warning_count`, `new_products_count`, `duplicate_products_count`, `conflict_products_count`, `inserted_products_count`, `repaired_products_count`, `stock_initialized_count`, `preview_sample_json`, `warnings_json`, `created_by_user_id`, `created_at`, `committed_at`.
  - `product_import_errors`: `batch_id` (`FK CASCADE`), `row_number`, `field_name`, `error_code`, `message`, `product_id_ref`.

### 6.6. Mở rộng Tồn kho theo Điểm bán & Ảnh chụp Tồn kho (`PRODUCTS-17-FIX`, Migration `20261123_0005`)
- `inventory_location_stocks`: Tồn kho hiện tại theo cặp `(source_namespace, product_id, location)`: `location` (`VARCHAR(120)`), `on_hand_quantity` (`INTEGER >= 0`), `reorder_level` (`INTEGER >= 0` nullable), `unit` (`VARCHAR(64)` nullable), `currency` (`VARCHAR(16)`), `snapshot_date` (`DATE`), `last_import_batch_id` (`FK -> inventory_import_batches.id`), `updated_at`. Tổng `on_hand_quantity` của các địa điểm được cộng dồn nhất quán vào `inventory_items.on_hand_quantity`.
- `inventory_snapshot_records`: Lưu lịch sử ảnh chụp tồn kho theo `(source_namespace, snapshot_date, product_id, location)` (ràng buộc duy nhất phục vụ chống trùng / idempotency khi nhập lại cùng kỳ).
- `inventory_import_batches` (`iib_<20hex>`) & `inventory_import_errors`: Kiểm toán hai bước Preview/Commit cho tệp `inventory_snapshot.csv` (`snapshot_date,product_id,location,quantity_on_hand,reorder_level,unit,currency`), hỗ trợ kiểm tra mã sản phẩm tồn tại, ngày chuẩn `YYYY-MM-DD`, số lượng nguyên `>= 0`, tiền tệ `VND`, trùng dòng trong tệp/cơ sở dữ liệu và bảo toàn toàn bộ khi có lỗi.

---

## 7. Operational Decision Review Acknowledgements (`DECISIONS-18`, Migration `20261123_0006`)

### 7.1. `decision_alert_reviews`
Lưu trạng thái rà soát nội bộ thủ công do `manager` hoặc `admin` thực hiện trên `/decisions` (chỉ là ghi chú nội bộ, không tự động đặt hàng hay thay đổi tồn kho):
- `id` (`BIGINT`), `public_id` (`VARCHAR(32)`, `rev_<20hex>`), `source_namespace` (`VARCHAR(64)`).
- Khóa mục tiêu cảnh báo: `target_key` (`VARCHAR(160)` — ví dụ `PRODUCT:<external_product_id>`), `external_product_id` (`VARCHAR(128)` nullable), `alert_type` (`VARCHAR(64)`), `window_days` (`INTEGER` trong `{7, 14, 30}`), `as_of_date` (`DATE` nullable).
- Trạng thái & kiểm toán: `review_status` (`'ACKNOWLEDGED'`), `note` (`VARCHAR(500)` nullable), `reviewed_by_user_id` (`FK -> auth_users.id RESTRICT`), `reviewed_at` (`TIMESTAMPTZ`), `updated_at` (`TIMESTAMPTZ`).
- Ràng buộc duy nhất: `uq_decision_alert_reviews_ns_target_window (source_namespace, target_key)` lưu trạng thái rà soát mới nhất theo từng đối tượng cảnh báo trong namespace.


## 8. Forecast source/run contract — FORECAST-19

| Trường/tệp | Ý nghĩa |
|---|---|
| `ModelMetadata.dataset_checksum` | SHA-256 thực của tệp huấn luyện nguồn; với active Gold là daily_revenue.parquet, không phải fingerprint nghiệp vụ |
| `artifact_checksum` | SHA-256 thực của binary joblib |
| `source_identity` | gold_run_id, snapshot_id/version, source_namespace, data_fingerprint, source_checksum_sha256, daily_revenue_sha256, classification/currency và period |
| `calendar_evidence` | Chính sách explicit_zero_fill, source identity, khoảng quan sát, zero_sales_dates, checksum pack, Silver SHA-256 và số dòng đã đối chiếu |
| `training_daily.csv` | Calendar spine dẫn xuất có ngày 0 đã chứng minh; không thay Gold, không tạo orders |
| `ForecastStatus.observed_data_days` | Ngày có bản ghi Gold gốc (628 ở snapshot này) |
| `missing_days_count` | Số ngày vắng bản ghi Gold; có thể đã chứng minh zero-sales khi calendar_policy=explicit_zero_fill |
| `calendar_policy` | reject mặc định; explicit_zero_fill chỉ khi có proof cùng source |
| `BusinessAnalyticsResponse.source_fingerprint` | Fingerprint snapshot Gold đã pin trong request; dùng so với nguồn forecast, null với CSV |
| `forecast_summary.scope` | overall_revenue: chỉ tổng doanh thu, không phải nhu cầu sản phẩm/danh mục |
| `candidate_metrics` | Metrics Validation/Test cho 5 ứng viên cùng split, gồm MAPE zero-safe/số mẫu và chỉ số h=1..7 |

Snapshot hiện tại giữ `DEMO_SYNTHETIC_DATA`, `is_demo=true`. Những trường nội bộ này không dùng làm nhãn UI; không đổi classification để vượt guard.

---

## 9. Bảng Vận Hành Lô Hàng & Hạn Sử Dụng (PostgreSQL — Alembic `20261216_0048`)

### 9.1. `inventory_lots`
Lưu thông tin từng lô hàng hóa theo chi nhánh và sản phẩm, đối soát không vượt tồn kho hiện tại (`StockBalance.on_hand_quantity`).

| Cột | Kiểu dữ liệu | Bắt buộc | Mô tả |
| --- | --- | --- | --- |
| `id` | `BIGINT` (PK) | Có | Khóa nội bộ tăng tự động. |
| `public_id` | `VARCHAR(48)` (UNIQUE) | Có | Định danh công khai `ilot_<hex>`. |
| `source_namespace` | `VARCHAR(64)` | Có | Không gian dữ liệu (`student_retail_v2_1`, `default_retail`, ...). |
| `location_id` | `BIGINT` (FK `org_locations.id`) | Có | Chi nhánh/kho chứa lô hàng. |
| `product_id` | `BIGINT` (FK `products.id`) | Có | Sản phẩm thuộc danh mục. |
| `lot_code` | `VARCHAR(80)` | Có | Mã lô (duy nhất trên `(source_namespace, location_id, product_id, lot_code)`). |
| `manufactured_date` | `DATE` | Không | Ngày sản xuất (nếu có, bắt buộc `<= expiry_date`). |
| `expiry_date` | `DATE` | Không | Ngày hết hạn hoặc dùng tốt nhất trước ngày (`NULL` nếu không có hạn). |
| `expiry_date_type` | `VARCHAR(20)` | Có | `EXPIRY` \| `BEST_BEFORE` \| `NONE`. |
| `received_date` | `DATE` | Có | Ngày nhập/ghi nhận lô. |
| `initial_quantity` | `INTEGER (> 0)` | Có | Số lượng ban đầu khi ghi nhận lô. |
| `remaining_quantity` | `INTEGER (>= 0)` | Có | Số lượng còn lại hiện tại của lô (`<= initial_quantity`). |
| `quarantined_quantity` | `INTEGER (>= 0)` | Có | Số lượng đang cách ly/tạm khóa bán (`<= remaining_quantity`). |
| `status` | `VARCHAR(24)` | Có | `ACTIVE` \| `QUARANTINED` \| `EXPIRED_BLOCKED` \| `DEPLETED`. |
| `source_type` | `VARCHAR(32)` | Có | `PURCHASE_RECEIPT` \| `OPENING_ASSIGNMENT` \| `MANUAL_ENTRY` \| `CSV_IMPORT` \| `TRANSFER_RECEIPT`. |
| `idempotency_key` | `VARCHAR(80)` | Không | Khóa chống gửi trùng duy nhất theo `(source_namespace, idempotency_key)`. |
| `last_inspected_at` | `TIMESTAMPTZ` | Không | Thời điểm quản lý ghi nhận kiểm tra lô gần nhất. |

### 9.2. `inventory_lot_movements`
Nhật ký biến động bất biến của từng lô (chỉ thêm mới), liên kết tùy chọn với `stock_ledger_entries.id` khi phân bổ xuất kho FEFO.

| Cột | Kiểu dữ liệu | Bắt buộc | Mô tả |
| --- | --- | --- | --- |
| `id` | `BIGINT` (PK) | Có | Khóa nội bộ. |
| `public_id` | `VARCHAR(48)` (UNIQUE) | Có | Định danh công khai `lmv_<hex>`. |
| `lot_id` | `BIGINT` (FK `inventory_lots.id`) | Có | Lô hàng bị tác động. |
| `stock_ledger_entry_id` | `BIGINT` (FK `stock_ledger_entries.id`) | Không | Bút toán sổ kho tương ứng (FEFO xuất bán/chuyển kho/hao hụt). |
| `movement_type` | `VARCHAR(32)` | Có | `LOT_RECEIPT` \| `LOT_ASSIGN_EXISTING` \| `FEFO_SALE_ALLOCATION` \| `LOT_TRANSFER_OUT` \| `LOT_ADJUSTMENT` \| `LOT_QUARANTINE` \| `LOT_UNQUARANTINE` \| `LOT_INSPECTION`. |
| `quantity_delta` | `INTEGER` | Có | Biến động số lượng của lô (âm khi xuất FEFO, `0` khi kiểm tra/cách ly). |
| `remaining_after` | `INTEGER (>= 0)` | Có | Số dư lô ngay sau bút toán. |
| `created_at` | `TIMESTAMPTZ` | Có | Thời điểm ghi nhận (UTC). |
