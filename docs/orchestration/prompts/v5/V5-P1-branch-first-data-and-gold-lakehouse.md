# V5-P1 — Nền Tảng Dữ Liệu Đa Chi Nhánh (Branch-First Sales & Gold Lakehouse)

> **LỆNH THỰC THI CHO ANTIGRAVITY:** Trực tiếp triển khai trọn gói **Giai đoạn 1** của [MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md](../../MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md): đưa **Chi nhánh (`location_id`)** và **Giá vốn/Lợi nhuận dòng hàng** xuyên suốt PostgreSQL → Import CSV/XLSX → Bronze → Silver → Gold Parquet → DuckDB API → `GET /api/v1/dashboard/branch-overview`. Tự động thực hiện liên tục từ migration → backfill → pipeline → API → BFF → kiểm thử đối soát `0 ₫` và sửa sạch mọi lỗi trước khi báo cáo.

---

## 1. Mục tiêu & Ngữ cảnh

- **Workspace:** `D:\luufilecode\DoAnTotNghiep`.
- **Đầu vào bắt buộc:** Đọc `docs/orchestration/handovers/V5-P0.md` để lấy mốc đối chiếu số liệu gốc và xác nhận đã có bản sao lưu `pre_v5`.
- **Vấn đề gốc cần giải quyết triệt để:**
  - `sales_orders` hiện chưa có `location_id`, `sales_order_items` chưa lưu snapshot giá vốn/lợi nhuận, và `SILVER_VALID_SCHEMA` / Gold Parquet chỉ có `channel` khiến hiệu suất chi nhánh đang ở trạng thái `0,0% — Chưa áp dụng`.
- **Thành quả cuối GĐ 1:**
  1. Migration PostgreSQL `20261214_0045` (hỗ trợ cả `upgrade` và `downgrade`) gắn `location_id` & `branch_attribution_basis` lên `sales_orders`, gắn `unit_cost_snapshot`, `line_cogs`, `line_gross_profit`, `cost_basis_source` lên `sales_order_items`, và `default_location_id` lên `sales_import_batches`.
  2. Backfill tất định, idempotent cho dữ liệu hiện hành (`student_retail_v2_1` & `default_retail`) đạt đối soát tổng doanh thu & số đơn lệch **`0 ₫`**, đồng thời tái xuất bản Gold snapshot phiên bản mới bất biến kèm 3 tệp Gold đa chi nhánh (`branch_summary.parquet`, `branch_daily_revenue.parquet`, `branch_product_performance.parquet`).
  3. Mở API `GET /api/v1/dashboard/branch-overview` và nâng cấp lọc `location_id` + chỉ số lợi nhuận trên `metrics`, `analytics`, `organization/branch-performance`.

---

## 2. Ràng buộc bất biến (Tuyệt đối tuân thủ)

1. Đọc `AGENTS.md`. **TUYỆT ĐỐI KHÔNG DỪNG, KILL, RESTART HOẶC SỬA CẤU HÌNH `9router` tại `http://localhost:20128/`.**
2. Giữ nguyên kiến trúc Python/FastAPI Modular Monolith `/api/v1`, cổng `127.0.0.1:8000` / `127.0.0.1:3000`.
3. **Không sửa tệp Bronze lịch sử**; không thay đổi giá trị doanh thu/số lượng của bất kỳ đơn hàng lịch sử nào; giữ nguyên `data_classification` trung thực (`DEMO_SYNTHETIC_DATA`, tuyệt đối không đổi thành `REAL_DATA`).
4. **Không gán giá vốn thiếu (`NULL`) thành `0 ₫`**; dòng thiếu giá vốn giữ `NULL` và `cost_basis_source = 'UNVERIFIED_MISSING_COST'`.
5. Mọi cột/bảng mới phải tương thích ngược với bộ `390` pytest hiện hữu và hợp đồng `apps/mobile/`. Không chạy `git clean`, `git reset --hard`, `git push`.

---

## 3. Tài liệu & Mã nguồn cần đọc trước khi sửa

- `AGENTS.md`, `docs/orchestration/MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md` (GĐ 1), `docs/orchestration/handovers/V5-P0.md`.
- `services/api/app/modules/sales/{models.py, parser.py, service.py, operational_service.py, worker.py}`
- `services/api/app/modules/organization/{models.py, access.py, service.py, schemas.py}`
- `services/api/app/data_pipeline/{config.py, gold_manifest.py, pipeline.py, schemas.py}`, `validation/rules.py`, `transformation/silver.py`, `aggregation/gold.py`
- `services/api/app/modules/analytics/{repository.py, dashboard_router.py, dashboard_service.py, dashboard_schemas.py}`
- `services/api/app/modules/metrics/{registry.py, schemas.py, service.py}`
- `apps/web/src/lib/auth/bff.ts` và file kiểm tra `EXPECTED_ALEMBIC_HEAD` trong `services/api/`.

Áp dụng skills: `retail-data-engineering`, `retail-lakehouse-architecture`, `retail-analytics-engineering`, `retail-api-development`, `ponytail`.

---

## 4. Đặc tả Triển khai Chi tiết

### Bước 4.1 — Migration PostgreSQL `20261214_0045` & ORM Models
1. Tạo `services/api/migrations/versions/20261214_0045_branch_sales_and_profit_columns.py` (kế thừa từ `20261128_0044`):
   - `sales_orders`: thêm `location_id BIGINT NULL REFERENCES org_locations(id) ON DELETE RESTRICT`, `branch_attribution_basis VARCHAR(32) NOT NULL DEFAULT 'UNMAPPED'` kèm `CheckConstraint` (`EXPLICIT_ORDER`, `OPERATIONAL_POS`, `CHANNEL_MAPPING`, `HISTORICAL_SYNTHETIC_SPLIT`, `UNMAPPED`), index `ix_sales_orders_ns_loc_date (source_namespace, location_id, order_date)`.
   - `sales_order_items`: thêm `unit_cost_snapshot NUMERIC(18,2) NULL`, `line_cogs NUMERIC(18,0) NULL`, `line_gross_profit NUMERIC(18,0) NULL`, `cost_basis_source VARCHAR(32) NOT NULL DEFAULT 'UNVERIFIED_MISSING_COST'` kèm `CheckConstraint` (`VERIFIED_LEDGER_WAC`, `CATALOG_REFERENCE_COST`, `UNVERIFIED_MISSING_COST`) và ràng buộc `unit_cost_snapshot IS NULL OR unit_cost_snapshot >= 0`.
   - `sales_import_batches`: thêm `default_location_id BIGINT NULL REFERENCES org_locations(id) ON DELETE SET NULL`.
   - Viết `downgrade()` sạch sẽ xóa đúng constraint, index, column vừa thêm.
2. Cập nhật `SalesOrder`, `SalesOrderItem`, `SalesImportBatch` trong `services/api/app/modules/sales/models.py` và cập nhật `EXPECTED_ALEMBIC_HEAD = "20261214_0045"`.

### Bước 4.2 — CLI Backfill Tất định & Idempotent
1. Tạo `services/api/app/modules/organization/backfill_branch_profit.py` (có thể chạy qua `python -m app.modules.organization.backfill_branch_profit`, hỗ trợ `--dry-run` và `--apply`):
   - Đảm bảo mỗi `source_namespace` có đủ `org_locations` cho các điểm bán (trong `student_retail_v2_1`: giữ `Cửa hàng An Bình` (`STORE`), `Cửa hàng Bình Minh` (`STORE`), `Kho trung tâm` (`WAREHOUSE`), và bổ sung `Kênh Trực tuyến & Giao hàng` (`ONLINE`) nếu chưa có; tuyệt đối không xóa location sẵn có).
   - Gắn `location_id` cho các `sales_orders` đang `NULL`:
     - Nếu đơn liên kết với `operational_sale_orders` → lấy `op.location_id`, `branch_attribution_basis = 'OPERATIONAL_POS'`.
     - Nếu `channel` khớp mapping `VERIFIED` → lấy `mapping.location_id`, `branch_attribution_basis = 'CHANNEL_MAPPING'`.
     - Với dữ liệu lịch sử tổng hợp còn lại (`student_retail_v2_1`): phân bổ tất định dựa theo `sha256(source_namespace + ":" + external_order_id)` (`Tại cửa hàng` phân bổ đều có trọng số ổn định vào `Cửa hàng An Bình` và `Cửa hàng Bình Minh`; `Trực tuyến`/`Giao hàng` gán về `Kênh Trực tuyến & Giao hàng`), gắn `branch_attribution_basis = 'HISTORICAL_SYNTHETIC_SPLIT'`.
   - Điền `unit_cost_snapshot`, `line_cogs = round_half_up(unit_cost * quantity)`, `line_gross_profit = line_revenue - line_cogs` cho `sales_order_items`:
     - Ưu tiên `sale_line_cost_snapshots` (`VERIFIED_LEDGER_WAC`) nếu đơn phát sinh từ `operational_sale_orders`.
     - Nếu chưa có → lấy `products.cost_price` theo `(source_namespace, external_product_id)` (`CATALOG_REFERENCE_COST`).
     - Nếu `products.cost_price IS NULL` → giữ `NULL` (`UNVERIFIED_MISSING_COST`).
   - Tự động kiểm chứng bất biến trước khi commit: tổng `total_revenue`, `COUNT(orders)`, `SUM(quantity)` **lệch `0 ₫`**.

### Bước 4.3 — Nâng cấp Import CSV/XLSX, Đơn Vận Hành & `SalesImportWorker`
1. `sales/parser.py` & `sales/service.py`:
   - Chấp nhận cột tùy chọn `branch_code` / `location_code` / `chi_nhanh` trong tệp CSV/XLSX; ánh xạ sang `org_locations.id`.
   - Với người dùng `SCOPED`: nếu không truyền cột chi nhánh → tự động áp `default_location_id` = chi nhánh được phép; nếu tệp chứa mã chi nhánh khác phạm vi → từ chối ngay bước preview với mã lỗi `CROSS_BRANCH_IMPORT_FORBIDDEN`.
   - Khi commit `SalesOrderItem`, tự động snapshot giá vốn tham chiếu từ `products.cost_price` (nếu có) để mọi đơn mới đều có lợi nhuận gộp ngay lập tức.
2. `sales/operational_service.py`: khi xác nhận đơn POS (`CONFIRMED`), ghi đầy đủ `location_id`, `branch_attribution_basis = 'OPERATIONAL_POS'`, và giá vốn/lợi nhuận sang `linked_sales_order` + `sales_order_items`.
3. `sales/worker.py`: khi xuất snapshot PostgreSQL ra Bronze CSV cho Medallion pipeline, xuất thêm các cột `location_id`, `location_code`, `location_name`, `location_type`, `unit_cost`, `line_cogs`, `line_gross_profit`, `cost_basis_source`.

### Bước 4.4 — Nâng cấp Medallion Pipeline (Silver & Gold Parquet)
1. `validation/rules.py` & `transformation/silver.py`:
   - Mở rộng `SILVER_VALID_SCHEMA` backward-compatible thêm 7 cột nullable (`location_id`, `location_code`, `location_name`, `unit_cost`, `line_cogs`, `line_gross_profit`, `cost_basis_source`). File CSV cũ không có các cột này vẫn chạy qua Silver 100% không lỗi!
2. `aggregation/gold.py` & `gold_manifest.py`:
   - Bổ sung vào các tệp Gold hiện có (`daily_revenue`, `product_performance`, `category_performance`, `sales_summary`) các cột: `total_cogs`, `total_gross_profit`, `cost_covered_revenue`, `cost_coverage_pct`.
   - Tạo thêm **3 tệp Gold mới** trong mỗi phiên bản `data/lake/gold/versions/<gold_run_id>/`:
     - `branch_summary.parquet`
     - `branch_daily_revenue.parquet`
     - `branch_product_performance.parquet`
   - Nâng cấp `_verify_staged_gold_invariants`: xác minh `SUM(branch_summary.revenue) == sales_summary.total_revenue`, `SUM(branch_summary.gross_profit) == sales_summary.total_gross_profit`, `SUM(branch_daily_revenue.revenue) == sales_summary.total_revenue` trước khi đổi con trỏ `published_gold_manifest.json` nguyên tử.

### Bước 4.5 — Nâng cấp Repository, Semantic Metrics, Organization & Endpoint `branch-overview`
1. `analytics/repository.py`:
   - Hỗ trợ lọc trực tiếp theo `location_id` (và `allowed_location_public_ids` khi `SCOPED`) trên Silver/Gold Parquet có cột `location_id`, giữ fallback `allowed_channels` cho snapshot v1 cũ.
   - Bổ sung trường lợi nhuận (`total_cogs`, `total_gross_profit`, `gross_margin_pct`, `cost_coverage_pct`) vào `BusinessAnalyticsResponse`, `RevenueTrendPoint`, `TopProductItem`, `CategoryBreakdownItem` (tương thích ngược với default `None` nếu snapshot cũ không có cột).
2. `metrics/registry.py`, `metrics/schemas.py`, `metrics/service.py`:
   - Thêm 4 chỉ số chuẩn: `total_cogs`, `gross_profit`, `gross_margin_pct`, `cost_coverage_pct` (tính bằng `Decimal` VND, trả `None` khi thiếu dữ liệu giá vốn).
3. `organization/service.py`:
   - Nâng cấp `compute_branch_performance` ưu tiên đọc trực tiếp cột `location_id` từ Gold `branch_summary.parquet` / Silver (fallback sang `org_channel_location_mappings` khi snapshot cũ chưa có `location_id`), trả thêm `cogs`, `gross_profit`, `gross_margin_pct`, `cost_coverage_pct`, `aov`, `profit_share_pct`, `growth_pct`.
4. `analytics/dashboard_router.py` & `dashboard_service.py`:
   - Thêm endpoint **`GET /api/v1/dashboard/branch-overview`** (query: `start_date`, `end_date`, `location_id`, `category`, `channel`, `compare_mode`, `grain`): trả tổng hợp chuỗi + danh sách chi nhánh + so kỳ + tỷ trọng doanh thu/lợi nhuận + trạng thái `scope_mode` (`ALL_BRANCHES` vs `SINGLE_BRANCH`).
   - Áp dụng nghiêm `resolve_user_location_scope` + `assert_location_id_permitted` (`403 LOCATION_ACCESS_DENIED`).
5. Mở allowlist `GET /api/v1/dashboard/branch-overview` trong `apps/web/src/lib/auth/bff.ts` và thêm client helper trong `apps/web/src/lib/api/client.ts` + types trong `apps/web/src/types/`.

### Bước 4.6 — Áp dụng lên CSDL Canonical & Xuất bản Gold Mới
1. Chạy `alembic upgrade head` trên `retail_decision_ai` (sau khi đã kiểm thử `upgrade -> downgrade -> upgrade` thành công trên schema test cô lập!).
2. Chạy `backfill_branch_profit.py --apply` trên `retail_decision_ai` và kích hoạt xuất bản Gold snapshot phiên bản mới cho namespace đang hoạt động (`student_retail_v2_1`).
3. Đối soát độc lập bằng script SQL + DuckDB: xác minh tổng doanh thu, số đơn, sản lượng giữa PostgreSQL ↔ Gold Parquet ↔ `GET /api/v1/dashboard/branch-overview` lệch đúng **`0 ₫`**.

---

## 5. Cổng Kiểm Chứng Bắt Buộc (Gate 1)

Chạy đầy đủ sau lần sửa cuối cùng và quan sát kết quả thực tế:
1. Viết và chạy `services/api/tests/test_branch_sales_and_gold_v5.py`:
   - Migration `upgrade -> downgrade -> upgrade`.
   - Backfill idempotency (chạy 2 lần cho kết quả giống hệt nhau, sai lệch `0 ₫`).
   - Gold invariants (`branch_summary`, `branch_daily_revenue`, `branch_product_performance`).
   - `GET /api/v1/dashboard/branch-overview` cho `admin` (toàn chuỗi + lọc 1 chi nhánh) và user `SCOPED` (tự động clamp + chặn `403` chi nhánh khác).
   - Import CSV có cột `branch_code` + chặn `CROSS_BRANCH_IMPORT_FORBIDDEN`.
2. Chạy toàn bộ regression `pytest` của Backend (`390+` tests -> `0` fail, `0` skip).
3. Chạy `apps/web`: `npm.cmd run test:unit`, `npm.cmd run lint`, `npm.cmd run typecheck`.
4. Kiểm tra `9router :20128` còn sống nguyên trạng.
5. Ghi handover tại `docs/orchestration/handovers/V5-P1.md` (kèm số liệu đối soát `0 ₫` theo từng chi nhánh và `gold_run_id` mới).

---

## 6. Định dạng Báo cáo Kết thúc

Báo cáo đủ 6 mục chuẩn `AGENTS.md` §10 + bảng đối soát Doanh thu / Giá vốn / Lợi nhuận gộp / Độ phủ giá gốc theo từng chi nhánh.
