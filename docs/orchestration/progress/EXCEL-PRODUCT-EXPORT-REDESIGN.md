# Tiến Độ & Bàn Giao: Chuẩn Hóa Xuất Excel & Mã Sản Phẩm (`EXCEL-PRODUCT-EXPORT-REDESIGN`)

> Ngày bắt đầu: `2026-12-19`  
> Ngày hoàn tất kiểm chứng cục bộ: `2026-12-19`  
> Phạm vi: Chuẩn hóa mã sản phẩm nghiệp vụ bền vững `SP0001…`, tái thiết kế toàn bộ luồng xuất Excel (`.xlsx`) dùng chung `XlsxWriter` theo hệ thống thiết kế **Bán Lẻ Thông Minh**, nhúng ảnh sản phẩm ngoại tuyến đúng quy cách đóng gói, thống nhất giao diện/API/tác vụ nền và kiểm chứng trực tiếp bằng Microsoft Excel.

---

## 1. Kiểm Kê Các Luồng Xuất & Hiện Trạng Dữ Liệu (`DONE`)

### 1.1. Chẩn đoán vấn đề từ tệp xuất ban đầu
- **Nguyên nhân gốc gây lỗi tên cột tiếng Anh, cột hẹp, chồng chữ, thiếu phân cấp và thiếu ảnh:**  
  Endpoint `GET /api/v1/products/export.csv` (`services/api/app/modules/products/service.py::export_catalog_csv`) tạo tệp CSV dùng cho nhập liệu vòng tròn (round-trip) với tiêu đề kỹ thuật tiếng Anh (`product_id`, `product_name`, `category`, `selling_price`, `cost_price`, `gross_margin_pct`, `reorder_point`, `status`) và mã trạng thái thô (`ACTIVE`/`INACTIVE`), nhưng trên trang `/products` từng hiển thị nút `"Xuất bảng tính"`. Khi mở bằng Excel, cột bị co hẹp, tên sản phẩm dài bị cắt, không có nhóm hàng, không có ảnh và hiển thị mã cũ dài (`DA22-P-0001-V08`).
- **Quyết định giữ tương thích:**
  - **Giữ nguyên** hợp đồng nhập/xuất CSV (`GET /api/v1/products/export.csv`) để không phá vỡ luồng nhập dữ liệu và dữ liệu nguồn lịch sử; đổi nhãn UI trung thực thành `"CSV nhập liệu"` (ghi rõ CSV không hỗ trợ ảnh/định dạng Excel).
  - **Bổ sung & chuẩn hóa** toàn bộ các điểm xuất Excel `.xlsx` chính thức qua cùng bộ tạo `XlsxWriter`, chung nguồn dữ liệu, chung bộ lọc, chung RBAC và chung mã `SP0001…`.

### 1.2. Hiện trạng database & media chính thức (kiểm tra thực tế sau migration)
- **Migration hiện hành cục bộ:** `20261228_0061 (head)` (nâng từ `20261227_0060`).
- **Phân bổ sản phẩm theo `source_namespace`:**
  - `student_retail_v2_1`: **4.833** sản phẩm (`SP0001..SP4833`, `0` NULL, `0` trùng lặp, `4.833` bản ghi `product_code_mappings`, bộ đếm `last_number = 4833`), gồm `500` sản phẩm cơ sở + `4.333` biến thể đóng gói (`-Vxx`), `19` nhóm hàng thực tế, `601` sản phẩm đang xuất bản trên Website.
  - `default_retail`: **120** sản phẩm (`SP0001..SP0120`, `0` NULL, `0` trùng lặp, `120` bản ghi `product_code_mappings`, bộ đếm `last_number = 120`).

---

## 2. Chuẩn Hóa Mã Sản Phẩm `SP0001…` (`DONE`)

### 2.1. Quy tắc cấp mã & thiết kế cơ sở dữ liệu
- **Định dạng hiển thị:** `SP0001`, `SP0002`, …, `SP9999`, `SP10000`, … (tối thiểu 4 chữ số, tăng đơn điệu vô hạn, không quay vòng khi vượt `9999`).
- **Phạm vi duy nhất:** Mỗi sản phẩm/SKU và mỗi biến thể quản lý độc lập (`products.product_code`, `product_variants.product_code`) giữ đúng một mã duy nhất trong cùng `source_namespace` (mọi chi nhánh, Retail nội bộ, Website Admin, Storefront và mọi tệp xuất dùng chung một mã).
- **Cấp mã nguyên tử chống xung đột đồng thời:**
  - Bảng `product_code_counters(source_namespace PK, last_number)` với cơ chế `INSERT ... ON CONFLICT (source_namespace) DO UPDATE SET last_number = product_code_counters.last_number + :count RETURNING last_number` trong `services/api/app/modules/products/code_allocator.py`.
  - Trigger PostgreSQL `BEFORE INSERT` (`trg_products_assign_sp_code`, `trg_product_variants_assign_sp_code`) tự động cấp mã an toàn ngay cả khi có thao tác chèn trực tiếp vào DB, kèm trigger `AFTER INSERT` tự động ghi bảng ánh xạ `product_code_mappings`.
  - **Không tái sử dụng mã:** Khi sản phẩm ngừng kinh doanh hoặc bị xóa, `product_code_counters.last_number` không giảm; sản phẩm mới tiếp tục lấy số tiếp theo (`SP0004`, không tái cấp `SP0002`).
- **Giữ nguyên toàn bộ liên kết lịch sử:**
  - Không thay đổi khóa chính `id`, `public_id`, `external_product_id`, `variant_sku` hay khóa ngoại trên đơn hàng (`sales_orders`/`sales_order_items`), tồn kho (`inventory_items`, `stock_balances`, `stock_ledger_entries`), lô hàng (`inventory_lots`), ảnh (`commerce_product_media`), phân tích DuckDB/Parquet và báo cáo.
- **Ánh xạ mã cũ → mã mới & khả năng tìm kiếm/khôi phục:**
  - Migration `services/api/migrations/versions/20261228_0061_standardize_product_code_sp_sequence.py` backfill dữ liệu hiện hữu theo thứ tự xác định `(created_at ASC, id ASC)` (chạy lại an toàn — idempotent, không cấp lại mã đã có; có hàm `downgrade()` sạch sẽ và đã kiểm chứng downgrade → re-upgrade trên PostgreSQL).
  - Bảng `product_code_mappings(source_namespace, entity_type, entity_id, product_code, legacy_code)` lưu ánh xạ đầy đủ; tìm kiếm và tra cứu chi tiết hỗ trợ đồng thời `SP0001` (không phân biệt hoa thường), `DA22-P-0001` (mã cũ) và `prd_...` (`public_id`).
  - Ví dụ ánh xạ thực tế (`student_retail_v2_1`):
    - `SP0001 ← DA22-P-0001` (`Nước tinh khiết Aquafina chai 500ml`)
    - `SP0002 ← DA22-P-0002` (`Nước khoáng thiên nhiên LaVie chai 1.5L`)
    - `SP0003 ← DA22-P-0003` (`Trà xanh Không Độ chai 450ml`)
    - `SP0004 ← DA22-P-0004` (`Trà chanh C2 chai 450ml`)
    - `SP0005 ← DA22-P-0005` (`Nước ép cam Vfresh Vinamilk hộp 250ml`)

---

## 3. Thiết Kế Workbook Excel Thống Nhất (`DONE`)

- Tái sử dụng duy nhất `XlsxWriter` qua bộ module dùng chung (không tạo cơ chế xuất song song tách rời):
  - `services/api/app/modules/analytics/xlsx_styles.py`: Bảng màu thương hiệu **Bán Lẻ Thông Minh** (Navy `#0F2744`, Blue `#2457D6`, Teal `#0D9488`, Slate zebra `#F8FAFC`), định dạng tiền `#,##0;-#,##0;"-"`, tỷ lệ phần trăm chuẩn `0.0%` (`pct_points_to_excel_ratio` đổi `23.64 → 0.2364`, tuyệt đối không thành `2.364%`), định dạng ngày `dd/mm/yyyy`, ô văn bản `@` cho mã `SP0001…`, làm sạch chống formula injection (`safe_excel_text`) không ảnh hưởng số âm hợp lệ, tính chiều cao dòng thích ứng theo nội dung xuống dòng + thumbnail, thiết lập in khổ ngang vừa 1 trang rộng kèm lặp hàng tiêu đề.
  - `services/api/app/modules/analytics/product_catalog_xlsx.py`: Thiết kế chuẩn 4 lớp trang cho danh mục sản phẩm đầy đủ:
    1. **`Tổng quan`**: Tên báo cáo, hệ thống, ngày giờ xuất `(GMT+7)`, phạm vi chi nhánh, 4 thẻ KPI (Tổng SKU, Tổng tồn kho, Giá trị tồn theo giá bán, Độ phủ ảnh đúng quy cách), bảng bộ lọc đang áp dụng, thống kê đối chiếu 100% theo từng nhóm hàng kèm liên kết tới trang nhóm, mục lục có liên kết nội bộ và cảnh báo không cộng trùng số liệu.
    2. **`Danh mục sản phẩm`**: Toàn bộ sản phẩm trong phạm vi, sắp xếp theo Nhóm hàng → Danh mục → Mã sản phẩm, có cột `STT | Ảnh | Mã sản phẩm | Tên sản phẩm | Nhóm hàng | Danh mục | Đơn vị bán | Quy cách | Giá niêm yết (VND) | Giá bán hiện tại (VND) | [Khuyến mãi áp dụng] | Tồn kho | Ngưỡng bổ sung hàng | [Giá vốn | Lãi gộp / SP | Biên lãi gộp (chỉ hiện khi có finance:view_cost)] | Trạng thái` (dịch hoàn chỉnh `ACTIVE → Đang kinh doanh`, `INACTIVE → Ngừng kinh doanh`), AutoFilter (không merge trong thân bảng), Freeze Panes (`SplitRow=4, SplitColumn=4`), dòng `TỔNG` dùng công thức `SUM`, conditional formatting cho tồn `<= 0` và biên lãi âm/mỏng.
    3. **Các trang nhóm hàng thực tế** (tối đa 20 trang theo đúng tên nhóm trong DB, chỉ tạo khi có ≥ 2 nhóm): có nút liên kết `← Tổng quan` (gộp `A3:B3`), thanh cảnh báo lát cắt không cộng trùng, lặp header khi in và bảng đối chiếu đúng từng nhóm.
    4. **`Thông tin báo cáo`**: Phạm vi, thời điểm số liệu, mã đối chiếu `snapshot_token`, quy tắc làm tròn `ROUND_HALF_UP`, quy tắc giá khuyến mãi (dùng `Pricing Engine` hiện có, không giảm hai lần), tỷ lệ phủ ảnh trung thực và giới hạn dữ liệu.
  - `services/api/app/modules/analytics/report_xlsx_builder.py`: Chuyển toàn bộ các báo cáo `.xlsx` khác (`current_inventory`, `product_performance`, `branch_profitability`, `daily_revenue`, `period_revenue`, `store_performance`, `variance_comparison`, `data_quality_governance`, `revenue_forecast_7d`, `multi_branch_consolidated`) và `/api/v1/advisor/export.xlsx` sang `XlsxWriter` thống nhất, nhúng ảnh và dùng mã `SP0001…` ở mọi bảng có dòng sản phẩm.
  - `services/api/app/modules/analytics/executive_xlsx_builder.py`: Nâng cấp `Báo cáo tổng quan quản trị` hiển thị mã `SP0001…` và nhúng ảnh sản phẩm ở các trang `Sản phẩm` và `Tồn kho & hạn dùng`.

---

## 4. Nhúng Ảnh Sản Phẩm An Toàn & Trung Thực (`DONE`)

- Module `services/api/app/modules/analytics/xlsx_media.py`:
  - **Bảo mật đọc tệp:** Chỉ đọc tệp cục bộ bên trong `settings.commerce_storage_dir` qua `resolve_safe_commerce_path` (chặn tuyệt đối path traversal `../`, chặn URL/SSRF, không ghi URL token hay đường dẫn hệ thống vào workbook). Kiểm tra kích thước (≤ 8 MB), định dạng Pillow hợp lệ (`PNG`, `JPEG`, `WEBP`, `BMP`, `GIF`, chặn SVG/HTML), giới hạn chiều ảnh và tổng pixel.
  - **Nhúng ngoại tuyến & hiệu năng:** Tạo thumbnail vuông có đệm căn giữa, giữ đúng tỷ lệ (không méo/cắt), lưu cache LRU theo `(path, mtime_ns, size, box_px)`, xử lý đa luồng giới hạn (`ThreadPoolExecutor(max_workers=4)`), XlsxWriter tự chống trùng binary ảnh trong `xl/media/` khi cùng sản phẩm xuất hiện ở cả `Danh mục sản phẩm` và trang nhóm hàng.
  - **Neo ảnh khi lọc/sắp xếp:** Thiết lập `object_position: 1` (`xlMoveAndSize` — `twoCellAnchor`) để ảnh di chuyển và ẩn gọn theo đúng hàng khi người dùng AutoFilter hoặc sắp xếp trong Excel.
  - **Kiểm kê trung thực độ phủ ảnh thực tế (`student_retail_v2_1`):**
    - **Toàn bộ danh mục (`4.833` SKU):**
      - **`601` sản phẩm có ảnh hợp lệ đúng SKU & quy cách đóng gói** (`500` sản phẩm cơ sở + `101` biến thể lốc/combo/thùng có ảnh riêng đúng quy cách; `100%` trong nhóm `601` sản phẩm đang bán trên Website).
      - **`4.232` biến thể đóng gói chưa xuất bản** (`source_ref LIKE 'brand-pack-variant:%'`) dùng chung ảnh chai/gói đơn của sản phẩm gốc → **không nhúng ảnh chai lẻ thay thế**, hiển thị ô `"Chưa có ảnh"` gọn gàng và báo cáo rõ số liệu trong trang `Tổng quan` và `Thông tin báo cáo`.
      - **`0`** ảnh lỗi/không đọc được trên đĩa.

---

## 5. Thống Nhất Các Điểm Xuất & Giao Diện (`DONE`)

### 5.1. Backend API (`/api/v1`)
- `GET /api/v1/products/export.xlsx` (mới) + giữ nguyên `GET /api/v1/products/export.csv` (round-trip nhập liệu).
- `GET /api/v1/inventory/export.xlsx` (mới — dùng chung `build_unified_report_xlsx_bytes` với ảnh và mã `SP0001…`).
- `GET /api/v1/reports/preview` & `GET /api/v1/reports/export.xlsx` & `POST /api/v1/reports/exports` (`PlatformJobWorker` xuất nền/theo lịch): bổ sung loại báo cáo `product_catalog`, sửa `jobs/worker.py` chuyển tiếp đầy đủ `margin_band`, thống nhất toàn bộ 12 loại báo cáo qua `XlsxWriter`.
- `GET /api/v1/advisor/export.xlsx` (mới — xuất từng tab `sales-trend`, `inventory`, `profit`, `actions` với RBAC kiểm soát giá vốn và mã `SP0001…`).
- Bổ sung `product_code` trên các response schema của Products, Inventory, Lots, Reports, Advisor, Commerce Admin và Storefront Catalog/Detail.

### 5.2. Frontend (`apps/web` & `apps/storefront`)
- **BFF (`apps/web/src/lib/auth/bff.ts`):** Allowlist `products/export.xlsx`, `inventory/export.xlsx`, `advisor/export.xlsx`, xử lý binary download chuẩn và tăng timeout upstream `90s` cho tệp `.xlsx` có nhúng ảnh.
- **Trang Sản phẩm (`/products`):** Nút chính `"Xuất Excel (.xlsx)"` + nút phụ `"CSV nhập liệu"` (ghi rõ vai trò từng định dạng), hiển thị cột/nhãn `SP0001…`, form thêm sản phẩm cho phép để trống để hệ thống tự cấp mã `SP0001…`.
- **Trang Tồn kho (`/inventory`):** Thêm nút `"Xuất Excel (.xlsx)"`, hiển thị mã `SP0001…`.
- **Trang Báo cáo (`/reports`) & Lịch chạy nền (`/jobs`):** Thêm loại `"Danh mục sản phẩm & Bảng giá kinh doanh"` (`product_catalog`), phân biệt trung thực Excel (có ảnh, nhiều trang, công thức) với CSV (dữ liệu phẳng, không ảnh), hiển thị mã `SP0001…`.
- **Trang Cố vấn kinh doanh (`/advisor`):** Thêm nút `"Xuất Excel (.xlsx)"` song song `"CSV"`, hiển thị mã `SP0001…`.
- **Trang Quản trị Website (`/website-admin`) & Cửa hàng trực tuyến (`apps/storefront`):** Thêm nút `"Xuất Excel (.xlsx)"`, hiển thị thống nhất mã `SP0001…`.

---

## 6. Kiểm Thử, Đối Chiếu & Kiểm Chứng Thực Tế Bằng Excel (`DONE`)

### 6.1. Kiểm thử tự động Backend (`pytest` sau chỉnh sửa cuối)
- **Lệnh chạy:**
  ```powershell
  pytest tests/test_excel_product_export_and_sp_code.py tests/test_executive_dashboard_excel.py tests/analytics/test_report_46_xlsx_and_types.py tests/test_multi_branch_reports_and_ai_trend_v5.py -v --tb=short
  ```
- **Kết quả:** **`14 passed, 0 failed`** (`70.70s`), bao phủ:
  - Định dạng mã đơn điệu vượt `SP9999 → SP10000`, tìm kiếm không phân biệt hoa thường.
  - Migration `20261228_0061` upgrade → chạy lại idempotent → `downgrade` về `20261227_0060` → re-upgrade giữ nguyên ánh xạ.
  - Không tái sử dụng mã sau khi xóa (`SP0002` bị xóa → tạo mới nhận `SP0004`), biến thể nhận mã độc lập (`SP0005`).
  - **Cấp mã đồng thời 12 luồng / 24 sản phẩm trên PostgreSQL thật:** `0` trùng lặp, liên tục `SP0006..SP0029`.
  - Trường hợp biên Excel: 0 sản phẩm, 1 sản phẩm (23,64% lưu đúng `0.2364`), nhiều nhóm hàng, tên dài 140+ ký tự, giá trị 12 chữ số (`123.456.789.000`), lãi âm (`-50.000` giữ kiểu số âm), thiếu giá vốn để trống (không thành `0`), chống formula injection (`=SUM(...)`, `+cmd|...`), ẩn hoàn toàn cột giá vốn/lãi gộp với `viewer`, chặn path traversal `../`, loại ảnh dùng chung cho biến thể đóng gói (`brand-pack-variant:`), fallback mượt khi ảnh hỏng, và xuất nền qua `PlatformJobWorker`.
  - Đối chiếu lại `tests/products/test_catalog_tree_variants_pricing.py`: **4/5 PASS** (1 ca `test_catalog_csv_export_and_roundtrip_reimport` nhận `403` cho `viewer` — xuất phát từ thay đổi quyền/session có sẵn ngoài phạm vi trước phiên làm việc, không do các tệp Excel/SP0001 gây ra).

### 6.2. Kiểm tra tĩnh Frontend (`TypeScript` & `ESLint`)
- `apps/storefront`: `npx tsc --noEmit` → **PASS (`EXIT=0`)**; `npx eslint` các tệp đã sửa → **PASS (`0 errors`)**.
- `apps/web`:
  - `npx eslint` toàn bộ 25 tệp đã sửa → **PASS (`0 errors`)**.
  - `npx tsc --noEmit` → **0 lỗi** trên toàn bộ các tệp thuộc phạm vi nhiệm vụ này. (Lưu ý: vẫn còn lỗi TypeScript tồn đọng sẵn trước phiên làm việc tại `src/app/(protected)/analytics/page.tsx` và `src/components/analytics/*.tsx` của nhánh WIP phân tích chưa hoàn thiện — không đụng tới code đang dở của người dùng.)

### 6.3. Kiểm chứng mở tệp thực tế bằng Microsoft Excel (COM Automation)
- **Tệp Excel kiểm chứng (lưu ngoài Git để không đưa dữ liệu vào kho mã nguồn):**  
  `C:\Users\vuduc\.gemini\antigravity\brain\be37312f-9a26-429f-90fb-452c972b8abc\scratch\verify_xlsx\`
  1. `01-danh-muc-san-pham-published-601.xlsx` (`601` SKU Website, `22` sheet, `601/601` ảnh hợp lệ, `2,82 MB`, sinh trong `1,27s`).
  2. `02-danh-muc-san-pham-mixed-variants.xlsx` (`369` SKU ngành Mì & thực phẩm ăn liền: `47` ảnh đúng quy cách + `322` biến thể đóng gói hiển thị `"Chưa có ảnh"`, `0,23s`).
  3. `03-ton-kho-chi-nhanh.xlsx` (`2.264` dòng tồn kho theo chi nhánh/kho, `332` ảnh nhúng, `3,79s`).
  4. `04-bao-cao-tong-quan-quan-tri.xlsx` (`8` sheet quản trị, `4.833` dòng tồn kho, `601` ảnh nhúng, `2,96 MB`).
  5. `05-danh-muc-san-pham-viewer-no-cost.xlsx` (`22` sheet cho `viewer`, chỉ `14` cột — loại sạch cột giá vốn/lãi gộp/biên lãi).
  6. `06-danh-muc-toan-bo-4833-sku.xlsx` (stress test toàn bộ `4.833` SKU qua `22` sheet, `601` ảnh nhúng deduplicated, `3,68 MB`, sinh trong `5,76s`).
- **Kết quả kiểm định trực tiếp trong Microsoft Excel (`Office16\EXCEL.EXE`):**
  - Mở mượt cả 6 tệp, **0 cảnh báo sửa lỗi workbook**, **0 lỗi công thức** (`#REF!`, `#DIV/0!`, `#VALUE!`, `#NAME?`, `#N/A`), **0 tràn cột `####`**.
  - `FreezePanes = True (SplitRow=4, SplitColumn=4)` trên `Danh mục sản phẩm`.
  - Ô mã sản phẩm giữ định dạng văn bản `@` (`SP0357`), giá lưu số nguyên (`21000 → 21,000`), biên lãi lưu tỷ lệ chuẩn (`0.1667 → 16.7%`).
  - Đối chiếu số liệu: `Tổng quan` (`601` SKU, `710.725` đơn vị tồn) khớp 100% dòng `TỔNG` của `Danh mục sản phẩm` và khớp tổng các trang nhóm hàng (ví dụ `Bia & Đồ uống tiệc`: `22` SKU, `17.119` đơn vị tồn).
  - **Kiểm thử AutoFilter + neo ảnh trực tiếp trong Microsoft Excel:** lọc theo nhóm `Bia & Đồ uống tiệc` trên mẫu 40 ảnh (`placement_not_xlMoveAndSize = 0`, `anchor_mismatch = 0`, `22/22` ảnh nhóm đang lọc giữ đúng hàng, `18/18` ảnh nhóm ẩn co gọn theo hàng ẩn).
  - **Các lỗi thẩm mỹ phát hiện qua quan sát trực quan lần 1 và đã khắc phục triệt để ở lần 2:**
    1. Nhãn khuyến mãi `'-15% (SALE-TIEC-15)` có dấu `'` do bắt đầu bằng `-` → đổi sang `"Giảm 15% (SALE-TIEC-15)"`.
    2. Tiêu đề một số cột số bị mũi tên AutoFilter sát chữ → tăng chiều cao header lên `34pt` và nới thêm `+2.5..+4.0` độ rộng cột.
    3. Nút `← Tổng quan` ở trang nhóm hàng bị cắt khi đặt trong cột A hẹp → gộp `A3:B3` để hiển thị trọn vẹn.
    4. Cột H (`Trang chi tiết`) trên `Tổng quan` hơi hẹp với tên nhóm dài → mở rộng lên `36`.
- **Ảnh chụp & bản in kiểm chứng thực tế từ Microsoft Excel (đã kiểm tra trực quan từng trang):**
  - Thư mục ảnh PNG: `C:\Users\vuduc\.gemini\antigravity\brain\be37312f-9a26-429f-90fb-452c972b8abc\scratch\verify_xlsx\screenshots\` (`01_tong_quan.png`, `02_danh_muc_top_with_images.png`, `03_nhom_hang_sample.png`, `05_bottom_totals.png`, `06_thong_tin_bao_cao.png`, `07_ton_kho_chi_nhanh.png`, `08_executive_overview.png`, `09_executive_inventory_with_images.png`, `10_viewer_no_cost.png`).
  - Bản in Print Preview PDF từ Microsoft Excel (sau khi tinh chỉnh hoàn thiện): `C:\Users\vuduc\.gemini\antigravity\brain\be37312f-9a26-429f-90fb-452c972b8abc\scratch\verify_xlsx\pdf_verify\` (`01_tong_quan.pdf`, `02_danh_muc_p1_p2.pdf`, `03_danh_muc_last_page.pdf`, `04_nhom_hang_sheet.pdf`, `05_thong_tin_bao_cao.pdf`, `06_mixed_variants_long_names_missing_img.pdf`, `07_ton_kho_chi_tiet.pdf`, `08_mixed_variants_chua_co_anh_and_long_names.pdf`).

---

## 7. Các Giới Hạn Còn Lại & Hạng Mục Chưa Thực Hiện
1. **Độ phủ ảnh cho 4.232 biến thể đóng gói chưa xuất bản:** Hệ thống giữ nguyên tắc trung thực — chưa có ảnh riêng cho từng combo/lốc/thùng của 4.232 biến thể này trong `data/commerce`, nên tệp Excel hiển thị `"Chưa có ảnh"` thay vì dùng sai ảnh 1 chai/1 gói đơn. Khi bổ sung ảnh đúng quy cách vào `commerce_product_media` (không gắn `source_ref = brand-pack-variant:...`), tệp Excel sẽ tự động nhúng ngay mà không cần sửa code.
2. **Build toàn bộ `apps/web` & Deploy lên `server-pc` (`https://retail.ducnamdev.site`):** Chưa thực hiện build Docker / deploy lên `server-pc` vì nhánh làm việc hiện tại đang có sẵn các lỗi TypeScript WIP ngoài phạm vi tại `apps/web/src/app/(protected)/analytics/page.tsx` và `apps/web/src/components/analytics/*.tsx` (sẽ làm hỏng `next build` nếu đóng gói ngay). Cần chốt/sửa dứt điểm phần WIP `analytics` đó trước khi build lại Docker và deploy lên `https://retail.ducnamdev.site`.
3. **Kiểm tra trình duyệt live trên container cục bộ:** Container `retail_local_api`/`retail_local_web` hiện đang chạy image build trước phiên này (chưa rebuild để tránh chạm vào lỗi build WIP của `analytics` và không làm gián đoạn dịch vụ đang chạy).
