# Tiến độ thiết kế lại & chuẩn hóa: Đơn bán & Nhập liệu, Chất lượng dữ liệu, Sản phẩm & Tồn kho

**Ngày bắt đầu:** 2026-12-19  
**Phạm vi:** `/sales`, `/data-quality`, `/products`, `/inventory` (Frontend Next.js + Backend FastAPI Modular Monolith)  
**Bằng chứng ảnh trước khi sửa:** `docs/orchestration/evidence/sales_quality_products_redesign/before/`

---

## Chặng 1 — Khảo sát hiện trạng & chốt nguồn dữ liệu (Hoàn thành)

### 1.1. Route thực tế & thành phần đang hoạt động
- **Đơn bán & Nhập liệu:** `apps/web/src/app/(protected)/sales/page.tsx` → `apps/web/src/components/sales/*`, Backend `services/api/app/modules/sales/*`.
  - Đã hoạt động: Tạo/sửa/hủy đơn nháp POS, xác nhận xuất kho nguyên tử với `SELECT ... FOR UPDATE`, tính giá/chiết khấu/VAT số nguyên VND tại server, idempotency tạo & xác nhận đơn, nhập CSV/XLSX 2 bước với parser chống macro/XXE, AI gợi ý ghép cột chỉ đọc header, lưu hồ sơ ghép cột, tải `errors.csv`, worker `SalesImportWorker` xuất Gold hai checkpoint (`DB_COMMITTED` → `GOLD_PUBLISHED`) và thử lại bước cập nhật phân tích (`PUBLISH_ONLY`).
- **Chất lượng dữ liệu:** `apps/web/src/app/(protected)/data-quality/page.tsx` → `apps/web/src/components/quality/data-quality-view.tsx`, Backend `services/api/app/modules/quality/*`.
  - Đã hoạt động: Đánh giá snapshot Gold/Silver hiện hành, phát hiện phiên Silver dừng giữa chừng (`halted_batch_alert`), thống kê cột & ngoại lai bảo toàn dữ liệu gốc (`outliers_preserved=True`), chính sách độ mới SLA lưu PostgreSQL, hợp đồng dữ liệu có phiên bản & phê duyệt, gợi ý kiểm duyệt bắt buộc xác nhận thủ công, kiểm tra ảnh hưởng xuống `/dashboard`, `/reports`, `/forecasting`, `/decisions`.
- **Sản phẩm & Tồn kho:** `apps/web/src/app/(protected)/products/page.tsx`, `apps/web/src/app/(protected)/inventory/page.tsx` → `apps/web/src/components/products/*`, `apps/web/src/components/inventory/*`, Backend `services/api/app/modules/products/*`, `services/api/app/modules/inventory/*`.
  - Đã hoạt động: Danh mục 4.833 SKU kèm bộ cấp mã `SP0001..` nguyên tử (`code_allocator.py` + migration `0061`), cây danh mục, bảng giá, xuất Excel `.xlsx` kèm ảnh & mã `SP`, sổ kho đa chi nhánh (`StockBalance` + `StockLedgerEntry`), chuyển kho 2 bước có chênh lệch, kiểm kê có phát hiện biến động sổ sách (`STOCKTAKE_BOOK_CHANGED`), chứng từ điều chỉnh/hủy hỏng/đảo bút toán, theo dõi lô & hạn dùng FEFO (`InventoryLot`).

### 1.2. Các vấn đề thực tế đã xác minh (Backend, Logic, Phân quyền & UX)

#### A. Đơn bán & Nhập liệu (`/sales`)
1. **Lỗi HTTP 500 cho tài khoản phân quyền chi nhánh (`branch_manager`/`branch_staff`) tại `GET /api/v1/sales/imports`** (`router.py:320-336`): gán nhầm `res.total_items = len(filtered)` thay vì `res.total` và lọc sau phân trang SQL.
2. **Đơn shop trực tuyến (`CommerceOrder`) bị phân loại sai thành `HISTORICAL_IMPORT` ("Tệp nhập lịch sử")** và rò rỉ batch `commerce_sync/*` vào `Lịch sử nhập dữ liệu` ở trạng thái `NOT_STARTED` (`commerce/fulfillment_service.py:174-219`, `sales/repository.py:291-301, 525-534`).
3. **Lỗ hổng phân quyền:**
   - `POST /api/v1/sales/imports/{id}/retry` bỏ qua kiểm tra chủ sở hữu/phạm vi chi nhánh (`del current_user`).
   - Ghi đè đơn giá & chiết khấu tới 100% ở POS không kiểm tra quyền vai trò tại Backend (`branch_staff` có thể hạ giá về 0đ).
4. **Lỗi nghiệp vụ nhập tệp:**
   - `enqueue_import_commit` và `worker._parse_batch_artifact_bytes` bỏ quên `formula_policy=batch.formula_policy` khi kiểm tra lại lúc commit.
   - Không kiểm tra lại quyền `branch_code` của người dùng tại thời điểm commit.
   - Đếm dòng preview bị chồng chéo trên `ORDER_CONFLICT` (`valid_rows + error_rows > total_rows`) và chưa trả `invalid_orders_count`.
5. **Lỗi UX & thao tác:**
   - 3 tab chồng chéo với 2 nút hành động lớn ở đầu trang; KPI của danh sách đơn vẫn hiện ở tab Lịch sử; chuyển tab/lọc không lưu vào URL; thiếu bộ lọc chi nhánh và trạng thái ở `Danh sách đơn hàng` (`branch_code`/`location_name` không được điền).
   - Màn tạo đơn POS dùng `<select>` thô cho toàn bộ sản phẩm, không có tìm kiếm gợi ý, thiếu ảnh, thiếu mã `SP0001` và quy cách; nếu bấm "Xác nhận & xuất kho ngay" thất bại thì lần bấm lại dễ tạo thêm đơn nháp trùng.
   - Ngôn ngữ kỹ thuật trên UI: `"xuất kho nguyên tử"`, `"Chứng từ bất biến"`, `"VND đồng nguyên"`, placeholder `"P001"`.

#### B. Chất lượng dữ liệu (`/data-quality`)
1. **Thanh tab bị cắt mất tab thứ 5** (`"Gợi ý kiểm duyệt"`) trên màn hình `1440×900` do nhồi quá nhiều badge bên phải (xác minh bằng ảnh BEFORE `04-quality-default-desktop-top.png`).
2. **Điểm chất lượng giả `100,00%` trên `0` bản ghi:** khi `same_batch_input_rows = 0` hoặc thiếu `matched_qr`, Backend trả `100,00% — Đạt cổng kiểm định` gây hiểu lầm nghiêm trọng.
3. **Chiều Không trùng lặp (Uniqueness) luôn bị cố định 100% (`quality/service.py:798-801`):** tra cứu sai mã lỗi `DUPLICATE_ORDER_PRODUCT`/`DUPLICATE_LINE` trong khi validator phát sinh `DUPLICATE_LINE_ITEM`.
4. **Thiếu dữ liệu vấn đề thực tế:** không hiển thị các lần nhập tệp lỗi/bị chặn (`sales_import_batches` ở `PREVIEW_INVALID`/`FAILED_COMMIT`/`FAILED_PUBLISH`), không hiển thị sản phẩm thiếu giá vốn/ảnh hay đơn thiếu ánh xạ chi nhánh; gộp đơn hủy (`CANCELLED_TRANSACTION`) vào bản ghi lỗi; `worker.py:852-862` không ghi `quality_gate_passed=False` khi vi phạm hợp đồng dữ liệu.
5. **Lỗ hổng phân quyền & phạm vi:** `GET /api/v1/quality/overview` và `/profiling` chưa kiểm tra `UserLocationScope` (tài khoản `SCOPED` đọc được dữ liệu lỗi/doanh thu toàn chuỗi), và `SCOPED_MANAGER_REVOKED_PERMISSIONS` thiếu `"data_quality:manage"`.
6. **Hiệu năng & thuật ngữ:** `profile_dataset_columns` quét ~82 lần `read_parquet` cho 1 bảng và gọi sẵn ngay khi mở trang; UI lộ công thức nặng ngay đầu trang, nhiều thuật ngữ kỹ thuật (`Hợp đồng cấu trúc`, `Chẩn đoán số học tất định`), không có liên kết đi thẳng tới lần nhập lỗi hoặc sản phẩm cần sửa.

#### C. Sản phẩm & Tồn kho (`/products` & `/inventory`)
1. **Lệch nguồn tồn kho (split-brain):**
   - `/products` (khi không lọc chi nhánh) và tab `/products?tab=inventory` vẫn đọc `InventoryItem` / `InventoryLocationStock` cũ (trả `3.671.875` gồm cả hàng đặt giữ, và báo `0 hết hàng`), trong khi `/inventory` đọc `StockBalance` (`3.671.874` khả dụng, `780` cặp hết hàng).
   - `ProductDetailDrawer` đọc tồn chi nhánh từ `InventoryLocationStock` cũ và cho phép điều chỉnh tồn trực tiếp không chọn kho.
   - `dashboard_service.py:1927` gán nhầm `total_on_hand_units` cho nhãn `total_sellable_units`.
   - `inventory/lot_service.py:184,188` dùng sai tên cột `InventoryLocationStock.location_name`/`on_hand_quantity` (gây lỗi nếu fallback).
2. **Lỗ hổng bảo mật giá vốn & hiển thị quyền:**
   - `inventory/service.py` trả `reference_catalog_cost`, `latest_verified_unit_cost`, `unit_cost` trên `/inventory/balances` và `/movements` mà không kiểm tra `user_can_view_cost`.
   - `branch_manager` (SCOPED) bị hiển thị nút thêm/sửa sản phẩm trên `/products` nhưng Backend trả `403`.
3. **Thiếu nhất quán `SP0001`, tồn không bán được & giá:**
   - POS, `InventoryBalanceDrawer`, `InventoryProductCombobox`, chuyển kho, kiểm kê, bảng giá và `export_catalog_csv` vẫn hiện mã cũ `external_product_id` thay vì `product_code` (`SP0001`).
   - `PATCH /api/v1/products/{id}` chuyển sang `INACTIVE` không tắt `CommerceProductProfile.is_published_online`.
   - `/inventory` KPI 3 `Tổng hàng thuộc sở hữu` ghi chú sai thành `"Tồn khả dụng cộng hàng đang chuyển"` (thực chất là `on_hand + outbound_in_transit`), chưa tách cột `Đã đặt giữ` & `Không bán được (hết hạn/cách ly)`; `dispatch_transfer` chưa chặn xuất lô hết hạn/cách ly; `lot_service.py:241` dùng sai tên movement enum.
   - Bảng `/products` mặc định nhồi 4 cột tài chính (`Giá gốc`, `Lãi gộp`, `Biên lãi %`, `Doanh thu & Lãi gộp`), thiếu `Mã SP` riêng, `Đơn vị/Quy cách`, `Hiển thị shop` và menu thao tác; thiếu tìm kiếm có gợi ý; thiếu tab `Lô & hạn dùng` trực tiếp trong `/inventory`.

---

## Chặng 2 — Quy hoạch kiến trúc & giao diện thống nhất (Hoàn thành)

### Nguồn dữ liệu chuẩn đã chốt
- **Tồn kho chuẩn:** `StockBalance` + `InventoryLot` (trừ `reserved_quantity` và lô hết hạn/cách ly theo ngày giờ Việt Nam UTC+7), chỉ fallback `InventoryItem`/`InventoryLocationStock` khi namespace chưa khởi tạo sổ kho.
- **Mã sản phẩm chuẩn:** `Product.product_code` (`SP0001...`) hiển thị xuyên suốt Danh mục, Tồn kho, POS, Chứng từ kho, Bảng giá và Xuất tệp (giữ `external_product_id` làm mã tham chiếu/tương thích).
- **Tách rạch ròi khái niệm:** `"Nhập tệp dữ liệu"` (nhập giao dịch lịch sử, không tự trừ kho) vs `"Nhập hàng"` (nhận hàng thực tế qua mua hàng/kho).

### Kiến trúc điều hướng mới (URL-synced, 1 CTA chính theo ngữ cảnh)
1. **`/sales` (Đơn bán & Nhập liệu):** 3 khu vực `Đơn hàng` (`tab=orders`), `Tạo đơn bán` (`tab=create`, tương thích `operational`), `Nhập tệp & Lịch sử` (`tab=import`, tương thích `history`, hỗ trợ `import_id`).
2. **`/data-quality` (Chất lượng dữ liệu):** 3 khu vực `Tổng quan` (`tab=overview`), `Vấn đề cần xử lý` (`tab=issues`, tương thích `suggestions`), `Kiểm tra chuyên sâu` (`tab=deep-check`, tương thích `profiling|contracts|freshness`).
3. **`/products` & `/inventory` (Sản phẩm & Tồn kho):**
   - `/products`: `Danh mục sản phẩm`, `Tồn kho` (cầu nối đồng nhất đọc `StockBalance` kèm lối tắt sang từng nghiệp vụ `/inventory`), `Nhóm hàng`, `Giá bán`.
   - `/inventory`: 5 phân mục đồng nhất trên 1 trung tâm kho: `Tồn theo địa điểm`, `Sổ cái nhập xuất`, `Điều chuyển`, `Kiểm kê & điều chỉnh`, `Lô & hạn dùng`.

---

## Chặng 3 — Hoàn thiện Đơn bán & Nhập liệu (`/sales`) (Hoàn thành)

### Backend (`services/api/app/modules/sales/`)
- Sửa lỗi HTTP 500 trên `GET /api/v1/sales/imports` cho tài khoản `SCOPED` (lọc phạm vi chi nhánh trong SQL trước khi phân trang, sửa `res.total` và ẩn batch nội bộ `commerce_sync/*`).
- Phân biệt chuẩn 3 nguồn đơn: `POS_OPERATIONAL` (Bán tại quầy), `ONLINE_STOREFRONT` (Shop trực tuyến từ `CommerceOrder`), `HISTORICAL_IMPORT` (Tệp dữ liệu lịch sử); bổ sung lọc theo `branch_code`/`location_id`, `order_source`, `status` và trả đầy đủ `branch_code`, `location_name`, `payment_status`, `stock_issue_status`, `analytics_publish_status`.
- Siết chặt RBAC trên Backend:
  - `POST /api/v1/sales/imports/{id}/retry` kiểm tra quyền chủ sở hữu và phạm vi chi nhánh.
  - Kiểm tra quyền ghi đè đơn giá / chiết khấu ở POS tại Backend (`sales:price_override` / cấp quản lý), không cho `branch_staff` tự hạ giá về 0đ.
  - Kiểm tra lại `formula_policy` và quyền `branch_code` khi commit import; đếm riêng `valid_rows`, `error_rows`, `invalid_orders_count`, `conflicted_orders_count` không cộng chồng chéo.
- Bổ sung `product_code` (`SP0001…`), đơn vị bán, quy cách và ảnh đại diện cho sản phẩm trong màn POS & chi tiết đơn hàng.

### Frontend (`apps/web/src/components/sales/`, `apps/web/src/app/(protected)/sales/page.tsx`)
- Tái cấu trúc 3 tab URL-synced (`Đơn hàng`, `Tạo đơn bán`, `Nhập tệp & Lịch sử`) với 1 CTA chính theo ngữ cảnh; phân biệt rõ `"Nhập tệp dữ liệu"` (lịch sử, không trừ tồn kho) và `"Nhập hàng"`.
- Bảng `Đơn hàng` bổ sung 4 KPI đúng định nghĩa, bộ lọc chi nhánh/nguồn/trạng thái/khoảng ngày, phân tách rõ trạng thái đơn / thanh toán / xuất kho / cập nhật phân tích; `OrderDetailDrawer` không bịa trường vận hành cho đơn lịch sử.
- Tối ưu màn `Tạo đơn bán`: thanh tìm kiếm gợi ý trực tiếp theo tên/mã `SP0001` kèm ảnh, quy cách, giá và tồn khả dụng; chống tạo đơn nháp trùng khi xác nhận lỗi; hiển thị rõ phân biệt thu tiền mặt / chuyển khoản thủ công / xác nhận nhà cung cấp thanh toán.
- Tối ưu `Nhập tệp & Lịch sử`: wizard 3 bước nhúng gọn trong tab (ẩn nút đóng thừa khi mở inline), tách đếm đơn vs dòng hàng, tải mẫu chuẩn & `errors.csv`, cho phép chạy lại riêng bước cập nhật phân tích (`PUBLISH_ONLY`) mà không nhập trùng giao dịch.

---

## Chặng 4 — Hoàn thiện Chất lượng dữ liệu (`/data-quality`) (Hoàn thành)

### Backend (`services/api/app/modules/quality/`, `auth/schemas.py`, `analytics/reports_service.py`)
- Thu hồi `data_quality:manage` với `SCOPED` branch manager trong `auth/schemas.py`; chặn HTTP 403 trên `/api/v1/quality/overview` và `/profiling` đối với tài khoản chỉ có phạm vi chi nhánh (không hiển thị chất lượng toàn chuỗi như thể thuộc 1 chi nhánh).
- Sửa 3 lỗi logic cốt lõi trong `quality/service.py`:
  1. Không bao giờ trả `100,00%` khi `val_den == 0 and uniq_den == 0` (0 dòng giao dịch bán hàng → trả `None` / `"Chưa đủ dữ liệu"`, impact cards trả `"Chưa có giao dịch bán hàng"` thay vì `"Sẵn sàng khai thác"`).
  2. Sửa chiều Uniqueness dùng đúng mã lỗi `DUPLICATE_LINE_ITEM`.
  3. Gộp danh sách vấn đề xử lý thực tế (`_collect_actionable_issues()`) từ batch nhập lỗi/bị chặn, bản ghi từ chối, sản phẩm thiếu thông tin và hợp đồng dữ liệu; tối ưu profiling xuống 1 lần quét DuckDB/bảng.

### Frontend (`apps/web/src/components/quality/data-quality-view.tsx`, `apps/web/src/types/quality.ts`)
- Chuyển từ 5 tab bị cắt xén sang 3 khu vực rõ ràng: **`Tổng quan`**, **`Vấn đề cần xử lý`**, **`Kiểm tra chuyên sâu`** (chứa sub-tab `Phân tích cột & ngoại lai`, `Quy chuẩn bảng dữ liệu`, `Độ mới & lịch đồng bộ`, `Gợi ý kiểm duyệt`).
- Tách riêng 4 mốc thời gian (Giao dịch mới nhất · Đồng bộ nguồn gần nhất · Kiểm tra chất lượng gần nhất · Cập nhật dữ liệu phân tích), hiển thị bản đồ ảnh hưởng tới Báo cáo/Dự báo/Quyết định và liên kết trực tiếp tới đúng lần nhập lỗi hoặc trang sản phẩm để xử lý.

---

## Chặng 5 — Hoàn thiện Sản phẩm & Tồn kho (`/products` & `/inventory`) (Hoàn thành)

### Backend (`services/api/app/modules/products/`, `inventory/`, `analytics/`, `ops/telemetry.py`)
- **Đồng nhất 1 nguồn tồn kho duy nhất (`StockBalance` + `InventoryLot`):**
  - `_load_authoritative_stock_map` áp dụng xuyên suốt `/products` summary, list, detail, CSV export, `product_catalog_xlsx.py` và đối chiếu khớp tuyệt đối với `/inventory/workspace` và `/inventory/balances`.
  - Sửa lỗi import `InventoryLot` trong `inventory/service.py::_load_non_sellable_lot_qty_map` và tách rõ `on_hand_quantity`, `reserved_quantity`, `non_sellable_quantity`, `available_quantity`, `total_non_sellable_units`.
  - Sửa `dashboard_service.py` dùng đúng `total_sellable_units` (không gán nhầm `total_on_hand_units`).
- **Siết chặt bảo mật & toàn vẹn vận hành:**
  - Strip hoàn toàn giá vốn (`reference_catalog_cost`, `latest_verified_unit_cost`, `unit_cost`) trên `/inventory/balances`, detail và `/movements` khi tài khoản không có quyền `finance:view_cost`.
  - Chặn xuất điều chuyển lô đã hết hạn hoặc cách ly (HTTP `409 Conflict`).
  - Tự động gỡ xuất bản Shop (`CommerceProductProfile.is_published_online = False`) khi chuyển sản phẩm sang `INACTIVE`.
  - Chống side-channel khi lọc `incomplete`/`margin_band` cho tài khoản không có quyền xem giá vốn; bổ sung lọc `stock_level`, `published_filter`, `incomplete` và tìm kiếm tiếng Việt không dấu/có dấu trên sổ kho.
  - Chuẩn hóa hiển thị `product_code` (`SP0001…`) trên toàn bộ bảng chuyển kho, kiểm kê, chứng từ, lô hàng và `export.csv` (giữ round-trip sạch).
- Cập nhật `EXPECTED_ALEMBIC_HEAD = "20261228_0061"` trong `ops/telemetry.py` (trả `/health/ready` về `READY` 4/4 `HEALTHY` trên cả local và production).

### Frontend (`apps/web/src/components/products/`, `apps/web/src/components/inventory/`)
- **`/products`:** Header 1 dòng gọn gàng (`Xuất Excel`, `Nhập tệp danh mục`, `+ Thêm sản phẩm`; tiện ích phụ `Quy tắc nghiệp vụ`, `Xuất CSV`, `Làm mới` trên thanh tab); 4 tab (`Danh mục sản phẩm`, `Tồn kho` đọc live `StockBalance` kèm 4 lối tắt `/inventory`, `Nhóm hàng`, `Giá bán`); 5 thẻ KPI vận hành bấm để lọc (`Tổng sản phẩm`, `Đang kinh doanh`, `Hiển thị trên Shop`, `Chưa hoàn thiện hồ sơ`, `Sản phẩm cần chú ý`); dải chỉ số giá vốn/biên lãi thu gọn theo quyền; ẩn cột giá vốn/biên lãi mặc định với toggle; form 5 nhóm trường (thông tin cơ bản, ảnh, phân loại/quy cách, giá bán, cấu hình kho); `ProductDetailDrawer` hiển thị tồn đa chi nhánh chuẩn `StockBalance` kèm link `Sổ kho ↗`.
- **`/inventory`:** Bổ sung tab thứ 5 nguyên bản **`Lô & hạn dùng`** (`inventory-lots-tab.tsx`) nối trực tiếp `/api/v1/inventory/lots`; sửa giải thích KPI `Tổng hàng thuộc sở hữu` đúng công thức (`on_hand + outbound_in_transit`); tách rõ `Đặt giữ` và `Không bán được`; hỗ trợ deep-link `?tab=movements&location_id=...&product_id=...`; kiểm soát quyền `canViewCost` trong `InventoryBalanceDrawer`; hiển thị mã `SP0001…` nhất quán trên combobox, chuyển kho, kiểm kê và chứng từ.

---

## Chặng 6 — Kiểm thử tự động, Build & Đối chiếu trình duyệt (Hoàn thành)

### 6.1. Kiểm thử Backend (`pytest` trên PostgreSQL cô lập `retail_decision_ai_test`)
- `tests/sales/test_sales_parser_and_contract.py` — **12/12 PASS**
- `tests/sales/test_sales_postgres_integration.py` — **2/2 PASS**
- `tests/sales/test_sales_30_operational_sales_and_stock_issue.py` — **3/3 PASS**
- `tests/sales/test_sales_worker_resilience.py` — **4/4 PASS**
- `tests/sales/test_sales_redesign_hardening.py` (mới) — **1/1 PASS**
- `tests/quality/` (toàn bộ thư mục) — **3/3 PASS**
- `tests/inventory/test_products_inventory_redesign_hardening.py` (mới) — **1/1 PASS** (kiểm chứng đồng nhất `StockBalance + InventoryLot`, RBAC giá vốn, chặn điều chuyển lô hết hạn 409, tìm kiếm tiếng Việt, CSV `SP0001` round-trip, 403 `branch_manager`, auto-unpublish `INACTIVE`)
- `tests/ops/test_ui_audit_phase_c_backend_fixes.py` — **6/6 PASS** (`13.15s`, kiểm tra `EXPECTED_ALEMBIC_HEAD == "20261228_0061"`)

### 6.2. Kiểm thử tĩnh & Build Frontend (`apps/web`)
- `npx eslint` trên toàn bộ các tệp đã chỉnh sửa — **0 errors, 0 warnings**
- `npx tsc --noEmit` trên toàn bộ `apps/web` — **0 errors**
- `node --test tests/unit/{plain-language,sales-helpers,inventory-helpers,auth-bff,nav-items}.test.mjs` — **54/54 PASS** (0 chuỗi kỹ thuật/demo bị cấm trên UI)
- Production build `next build` (trong Docker local và `server-pc`) — **47/47 routes PASS**

### 6.3. Kiểm thử trình duyệt Playwright (Desktop `1440×900` & Mobile `375×812`) & Đối chiếu tồn kho
- **Kết quả QA live trên `http://127.0.0.1:3000`:** `28/28` + `5/5` kiểm định tinh chỉnh cuối **PASS**, **0 console errors**, **0 page errors**, **0 HTTP 5xx**, **7/7 màn Mobile `375×812` có `scrollWidth === 375` (0px tràn ngang)**.
- **Đối chiếu tồn kho tuyệt đối trên `4.833` SKU thực tế (`student_retail_v2_1`):**
  - Tổng tồn tại chỗ (`on_hand`): `/products` = **`3.671.875`** == `/inventory` = **`3.671.875`**
  - Tổng đặt giữ (`reserved`): **`1`**
  - Tổng tồn khả dụng bán (`sellable`): `/products` = **`3.671.874`** == `/inventory` = **`3.671.874`**
  - Sản phẩm mở bán trên Shop: **`601`** (khớp `CommerceProductProfile.is_published_online`)
- **Bằng chứng ảnh trước/sau:**
  - BEFORE (18 ảnh): `docs/orchestration/evidence/sales_quality_products_redesign/before/`
  - AFTER (22 ảnh): `docs/orchestration/evidence/sales_quality_products_redesign/after/`

---

## Chặng 7 — Triển khai Docker lên `server-pc` & Nghiệm thu HTTPS (Hoàn thành)

- **Ngày triển khai:** `2026-12-19`
- **Bản sao lưu CSDL trước nâng cấp migration `20261228_0061`:** `C:\ProgramData\RetailDecisionAI\backups\retail_decision_ai_pre_0061_20261219.dump` (`6,91 MB`)
- **Thư mục release trên `server-pc`:** `D:\RetailReleases\20261219-sqp-ux-v1\retail-decision-ai-source`
- **Image triển khai mới:** `retail-api:20261219-sqp-ux-v1` (healthy, `alembic current = 20261228_0061 (head)`) và `retail-web:20261219-sqp-ux-v1` (healthy)
- **Dịch vụ bảo toàn nguyên vẹn (không khởi động lại):** `retail_ai_postgres`, `retail_ai_storefront` (`retail-storefront:20261219-checkout-media-specs`), `retail_ai_named_cloudflared`, `retail_ai_storefront_cloudflared`, `retail_ai_cloudflared`, `tp-9router` (`localhost:20128`), và toàn bộ container `tp-*`.
- **Kết quả kiểm tra thực tế trên môi trường công khai (`https://retail.ducnamdev.site`):**
  - `GET /health/ready` nội bộ `127.0.0.1:18100`: **`READY`** (4/4 thành phần `HEALTHY`, `7.43 ms`)
  - `GET https://retail.ducnamdev.site/health` → `200`, `GET https://retail.ducnamdev.site/login` → `200` (hiển thị trang đăng nhập)
  - Chuyển hướng bảo vệ chưa đăng nhập: `/dashboard`, `/sales`, `/data-quality`, `/products`, `/inventory` → tất cả đều chuyển hướng về `https://retail.ducnamdev.site/login`
  - Bảo vệ API BFF chưa đăng nhập: `/api/v1/auth/me`, `/api/v1/sales/orders`, `/api/v1/quality/overview`, `/api/v1/products`, `/api/v1/inventory/workspace` → tất cả trả `HTTP 401`
  - Kiểm tra tương thích Shop (`https://shop.ducnamdev.site/`): `HTTP 200`, nội dung danh mục hiển thị bình thường
  - **Lưu ý trung thực:** Các luồng **sau đăng nhập** đã được kiểm chứng đầy đủ bằng Playwright trên môi trường Docker cục bộ (`http://127.0.0.1:3000`); trên tên miền công khai `https://retail.ducnamdev.site` mới xác minh trước đăng nhập (health, login, route guard, API 401, storefront compatibility) vì chưa đăng nhập bằng thông tin tài khoản production thực tế.
- **Trạng thái local:** `http://127.0.0.1:3000` (Web), `http://127.0.0.1:8000` (API `READY`), `http://127.0.0.1:20128/` (`9router` đang hoạt động bình thường); chưa thực hiện `git push`.
