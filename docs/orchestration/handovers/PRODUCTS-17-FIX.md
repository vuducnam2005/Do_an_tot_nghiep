# Handover PRODUCTS-17-FIX — Tương Thích CSV Giá Bán & Nhập Tồn Kho 2 Bước

- **Trạng thái:** `READY_FOR_REVIEW` (Mở khóa điều kiện tiên quyết cho `DECISIONS-18`)
- **Ngày hoàn thành:** 2026-11-23
- **Đặc tả nguồn:** [PRODUCTS-17-FIX-import-compatibility-and-inventory-csv.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/prompts/PRODUCTS-17-FIX-import-compatibility-and-inventory-csv.md)
- **Tiến độ chi tiết:** [PRODUCTS-17-FIX.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/progress/PRODUCTS-17-FIX.md)

---

## 1. Tóm tắt triển khai

1. **Chuẩn hóa parser CSV sản phẩm & Sửa có kiểm soát (`REPAIR_UPDATE`):**
   - [parser.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/products/parser.py): hỗ trợ các alias `list_price`, `unit_price`, `gia_ban`, `gia_niem_yet` quy chuẩn về `selling_price` (`Decimal`/`VND`), đồng thời đọc `unit`/`don_vi`, `is_active` (`true`/`false` -> `ACTIVE`/`INACTIVE`) và `reorder_level`; từ chối tệp có hai cột cùng trỏ về một trường chuẩn hóa (`DUPLICATE_NORMALIZED_HEADER`).
   - Bổ sung cơ chế sửa có kiểm soát (`REPAIR_UPDATE`): chỉ cho phép bổ sung các trường đang thiếu (`selling_price`, `cost_price`, `reorder_point`, `unit`, trạng thái khởi tạo trước khi có giá) khi sản phẩm hiện có và lô nhập cùng là `DEMO_SYNTHETIC_DATA`, trùng định danh gốc và không mâu thuẫn giá trị đã xác nhận; dữ liệu không phải `DEMO_SYNTHETIC_DATA` hoặc sai lệch giá trị đã có vẫn báo `CONFLICT` như cũ. Không xóa sản phẩm và không đụng `sales_order_items`.
2. **Migration `20261123_0005` & Hạ tầng nhập tồn kho theo điểm bán:**
   - [20261123_0005_inventory_snapshots_and_product_unit.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261123_0005_inventory_snapshots_and_product_unit.py): thêm `products.unit`, `product_import_batches.repaired_products_count`, loại nhật ký `'SNAPSHOT_IMPORT'` và 4 bảng mới (`inventory_location_stocks`, `inventory_snapshot_records`, `inventory_import_batches`, `inventory_import_errors`).
   - Kiểm chứng `downgrade 20261123_0004 -> upgrade head` trên schema PostgreSQL cô lập trước khi nâng cấp DB ứng dụng `retail_decision_ai`.
3. **API Preview / Commit 2 bước cho `inventory_snapshot.csv`:**
   - [inventory_parser.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/products/inventory_parser.py), [service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/products/service.py), [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/products/router.py):
     - `POST /api/v1/inventory/imports/preview` (`admin`/`manager` — `inventory:adjust`)
     - `POST /api/v1/inventory/imports/{import_id}/commit` (`admin`/`manager` — `inventory:adjust`, hỗ trợ replay idempotent)
     - `GET /api/v1/inventory/imports/{import_id}/errors` (`inventory:view`)
   - Kiểm tra chặt chẽ `product_id` phải có trong danh mục, ngày chốt chuẩn `YYYY-MM-DD`, `quantity_on_hand >= 0`, tiền tệ `VND`, chống trùng dòng trong tệp hoặc xung đột cùng mốc ngày/kho (all-or-nothing khi có lỗi). Khi xác nhận: cập nhật `inventory_location_stocks`, cộng dồn tổng vào `inventory_items.on_hand_quantity` dưới khóa `FOR UPDATE` và ghi nhật ký `SNAPSHOT_IMPORT` bất biến trong `inventory_adjustments`.
4. **Same-Origin BFF & Giao diện `/products` chuẩn tiếng Việt đời thường:**
   - Mở allowlist BFF tại [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts) và tạo 2 tệp mẫu chuẩn (`apps/web/public/templates/{products-import-template,inventory-snapshot-template}.csv`).
   - Bổ sung [inventory-import-wizard.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/products/inventory-import-wizard.tsx), gắn nút `"Nhập tồn kho từ tệp"` tại tab `Tồn kho hiện tại` trong [products-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/products/products-view.tsx), và hiển thị `Tồn kho theo từng địa điểm` trong [product-detail-drawer.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/products/product-detail-drawer.tsx) (100% tiếng Việt đời thường).

---

## 2. Xác minh dữ liệu thực tế trên `retail_decision_ai`

- **Migration:** `20261123_0005 (head)`.
- **Lệnh nhập đã áp dụng sạch qua tầng service chính thức (user `admin` hiện có, giữ nguyên mật khẩu):**
  - `products_master.csv` (`pip_2bb2ab85eb3b60949255`): sửa có kiểm soát `120` sản phẩm (`repaired=120`, `inserted=0`, `errors=0`).
  - `inventory_snapshot.csv` (`iib_6c22a2b43d4cd38b0fb0`): nhập `360` dòng (`3` địa điểm kho, tổng `8.537` sản phẩm, `updated_products=120`, `adjustments=120`, `errors=0`).
- **Số liệu kiểm tra trực tiếp trong PostgreSQL (`retail_decision_ai`) sau xử lý:**
  - `products`: **120** bản ghi (`120` có `selling_price`, `120` có `cost_price`, `120` có `unit`, **115** `ACTIVE`, **5** `INACTIVE`, **120** giữ nguyên `data_classification='DEMO_SYNTHETIC_DATA'`).
  - `inventory_items`: **120** bản ghi, tổng `on_hand_quantity` = **8.537** (1 sản phẩm tổng bằng 0).
  - `inventory_location_stocks`: **360** bản ghi trên **3** địa điểm (`Kho trung tâm`, `Cửa hàng trung tâm`, `Cửa hàng khu dân cư`), **69** dòng có số lượng `0`, tổng = **8.537** (khớp 100% `tmp/dataset-pack-repro/expected_results.json`).
  - `inventory_adjustments`: **120** bản ghi `SNAPSHOT_IMPORT` (tổng delta `+8.537`).
  - `sales_orders` / `sales_order_items`: giữ nguyên tuyệt đối **1.800** đơn / **6.486** dòng / tổng doanh thu **667.340.000 đ**.
  - `auth_users`: giữ nguyên duy nhất **1** tài khoản `admin` (không thêm user test, không đổi mật khẩu).

---

## 3. File đã tạo / cập nhật

- **Backend, Migration & Tests:**
  - `services/api/migrations/versions/20261123_0005_inventory_snapshots_and_product_unit.py`
  - `services/api/app/modules/products/{models.py,schemas.py,parser.py,inventory_parser.py,repository.py,service.py,router.py}`
  - `services/api/tests/products/{test_products_parser_and_schemas.py,test_products_postgres_integration.py}`
  - Cô lập 3 test cũ phụ thuộc `data/` tĩnh (`services/api/tests/{test_dashboard_api.py,ml/test_ml_methodology.py,sales/test_sales_gold_versioned_publication.py}`) sang tạo fixture từ `data/demo_sales.csv` trong `tmp_path` để giữ nguyên toàn bộ assertions mà không chạm `data/` thực tế đang dùng.
- **Web App, Templates & Tests:**
  - `apps/web/public/templates/{products-import-template.csv,inventory-snapshot-template.csv}`
  - `apps/web/src/types/products.ts`, `apps/web/src/lib/auth/bff.ts`, `apps/web/src/lib/api/client.ts`, `apps/web/src/lib/plain-language.ts`
  - `apps/web/src/components/products/{product-helpers.ts,products-view.tsx,product-import-wizard.tsx,inventory-import-wizard.tsx,product-detail-drawer.tsx}`
  - `apps/web/tests/unit/{product-helpers.test.mjs,auth-bff.test.mjs,plain-language.test.mjs}`
  - `apps/web/tests/e2e/products-17-fix-e2e.playwright.txt`
- **Tài liệu & Chứng cứ:**
  - `docs/{DECISIONS.md,DATA_DICTIONARY.md,PROJECT_STATUS.md}`
  - `docs/orchestration/{CURRENT_STATE.md,TASK_BOARD.md,PROGRESS_SUMMARY.md}`
  - `docs/orchestration/progress/PRODUCTS-17-FIX.md`, `docs/orchestration/handovers/PRODUCTS-17-FIX.md`
  - `docs/orchestration/evidence/PRODUCTS_17_FIX_RESULTS.json`, `docs/orchestration/evidence/products_17_fix/*.png` (9 ảnh)

---

## 4. Kết quả kiểm thử & Provenance

- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`):**
  - `[1/5]` Backend pytest: **172/172 PASSED** (`0` failed, `0` skipped — gồm PostgreSQL migration/RBAC/repair/snapshot integration tests).
  - `[2/5]` Web unit tests: **42/42 PASSED**.
  - `[3/5]` `eslint`: **0 errors**.
  - `[4/5]` `tsc --noEmit`: **0 errors**.
  - `[5/5]` `next build`: **17/17 routes built**.
- **Playwright Real-Browser E2E (`1440×900`, `768×1024`, `375×812`):**
  - **34/34 checks PASSED** trên schema cô lập `auth_test_4fb1af55c0572261` (đã dọn sạch sau chạy) + xác minh `http://127.0.0.1:3000`:
    - Sửa 120 sản phẩm thiếu giá qua tệp `products_master.csv` (`list_price`, `unit`, `is_active` -> `115` đang bán / `5` ngừng bán).
    - Chặn `inventory_invalid.csv` với đủ 4 dòng lỗi và khóa nút xác nhận.
    - Nhập `inventory_snapshot.csv` (`360` dòng / `8.537` tổng tồn), kiểm tra reload bền vững, drawer chi tiết hiển thị 3 điểm kho và nhật ký `"Cập nhật từ tệp tồn kho"`.
    - Kiểm tra `viewer` ở `375×812` & `1440×900`: ẩn nút ghi và form điều chỉnh kho.
    - `0` lỗi console, `0` page error, `0` phản hồi `5xx`, `0` tràn ngang (`scrollWidth <= innerWidth`), `0` từ ngữ kỹ thuật bị cấm.
- **Provenance & Phạm vi giữ nguyên:** Toàn bộ `120` sản phẩm và `1.800` đơn Sales giữ nguyên nhãn nội bộ `DEMO_SYNTHETIC_DATA` (không đổi thành `REAL_DATA`); các định nghĩa giả định cho trường tùy chọn vẫn ghi nhận ở `docs/UNCONFIRMED_REQUIREMENTS.md`; chưa tự `commit`, `push`, `deploy` hoặc gán `USER_APPROVED`.
