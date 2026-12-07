# Handover PRODUCTS-17 — Danh Mục Sản Phẩm & Tồn Kho

- **Trạng thái:** `READY_FOR_REVIEW`
- **Ngày hoàn thành:** 2026-11-23
- **Đặc tả nguồn:** [PRODUCTS-17-catalog-inventory.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/prompts/PRODUCTS-17-catalog-inventory.md)
- **Tiến độ chi tiết:** [PRODUCTS-17.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/progress/PRODUCTS-17.md)

---

## 1. Tóm tắt triển khai

1. **Migration & Schema PostgreSQL (`20261123_0004`):**
   - [20261123_0004_create_products_and_inventory.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261123_0004_create_products_and_inventory.py): tạo 6 bảng vận hành (`product_categories`, `products`, `inventory_items`, `inventory_adjustments`, `product_import_batches`, `product_import_errors`).
   - Giá bán/giá vốn dùng `NUMERIC(18, 2)` và `Decimal` chính xác cho `VND`, không tự quy đổi ngoại tệ; tồn kho có ràng buộc `>= 0` và nhật ký điều chỉnh `inventory_adjustments` chỉ thêm mới (bất biến).
   - Kiểm thử `downgrade 20261123_0003 -> upgrade head` trên schema cô lập trước khi migrate DB chính `retail_decision_ai` (không seed bất kỳ sản phẩm mẫu nào, giữ nguyên `admin` và `0` `sales_orders`).
2. **Backend API & RBAC (`services/api/app/modules/products/`):**
   - 10 REST endpoints dưới `/api/v1/products/*` và `/api/v1/inventory/*`:
     - `GET /api/v1/products`, `GET /api/v1/products/{product_id}`, `POST /api/v1/products`, `PATCH /api/v1/products/{product_id}`
     - `POST /api/v1/products/preview`, `POST /api/v1/products/preview/{import_id}/commit`, `GET /api/v1/products/preview/{import_id}/errors`
     - `GET /api/v1/inventory`, `POST /api/v1/inventory/adjustments`, `GET /api/v1/inventory/{product_id}/history`
   - Phân quyền thực thi ở FastAPI: `admin`/`manager` (`products:write`, `inventory:adjust`) được thêm/sửa/import/điều chỉnh; `analyst`/`viewer` (`products:view`, `inventory:view`) chỉ xem (`403 ROLE_PERMISSION_DENIED` khi ghi).
   - Điều chỉnh tồn kho dùng `SELECT ... FOR UPDATE` trên `inventory_items`, hỗ trợ `idempotency_key` tùy chọn, chặn tồn âm (`409 INSUFFICIENT_STOCK`), báo rõ `404 PRODUCT_NOT_FOUND` cho mã không tồn tại.
   - Liên kết chỉ đọc với `sales_orders`/`sales_order_items`: tổng hợp số đơn/sản lượng/doanh thu và phát hiện mã sản phẩm bán hàng chưa có trong danh mục (`unmatched_sales_products`) mà **không sửa tên/giá trong đơn hàng lịch sử**.
3. **Same-Origin Next.js BFF & Giao diện `/products` (`apps/web/`):**
   - Mở allowlist BFF trong [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts) và whitelist redirect sau login trong [redirect.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/redirect.ts).
   - Xây dựng trang `/products` (`Sản phẩm & tồn kho`) 100% tiếng Việt đời thường chuẩn UI-14: tab `Danh mục sản phẩm` và `Tồn kho hiện tại`, bộ lọc/tìm kiếm/phân trang thật, drawer chi tiết + lịch sử điều chỉnh + form điều chỉnh tồn kho theo quyền, modal thêm/sửa (ngừng bán thay vì xóa), wizard nhập CSV 2 bước và trạng thái Loading/Empty (`Chưa có sản phẩm`)/Error/Retry.

---

## 2. File đã tạo / cập nhật

- **Backend & Migrations & Tests:**
  - `services/api/migrations/versions/20261123_0004_create_products_and_inventory.py`, `services/api/migrations/env.py`
  - `services/api/app/core/errors.py`, `services/api/app/main.py`, `services/api/app/modules/auth/schemas.py`
  - `services/api/app/modules/products/{__init__.py,models.py,schemas.py,parser.py,repository.py,service.py,router.py}`
  - `services/api/tests/products/{test_products_parser_and_schemas.py,test_products_postgres_integration.py}`
- **Frontend & Tests:**
  - `apps/web/src/types/products.ts`, `apps/web/src/lib/auth/{bff.ts,redirect.ts}`, `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/app/products/{layout.tsx,page.tsx}`
  - `apps/web/src/components/products/{product-helpers.ts,products-view.tsx,product-detail-drawer.tsx,product-form-modal.tsx,product-import-wizard.tsx}`
  - `apps/web/package.json`, `apps/web/tests/unit/{product-helpers.test.mjs,auth-bff.test.mjs,plain-language.test.mjs}`
  - `apps/web/tests/e2e/products-17-catalog-inventory-e2e.playwright.txt`
- **Tài liệu & Chứng cứ:**
  - `docs/{ARCHITECTURE.md,DECISIONS.md,DATA_DICTIONARY.md,UNCONFIRMED_REQUIREMENTS.md,PROJECT_STATUS.md}`
  - `docs/orchestration/{CURRENT_STATE.md,TASK_BOARD.md,PROGRESS_SUMMARY.md}`
  - `docs/orchestration/progress/PRODUCTS-17.md`, `docs/orchestration/handovers/PRODUCTS-17.md`, `docs/orchestration/evidence/PRODUCTS_17_RESULTS.json`, `docs/orchestration/evidence/products_17/*.png` (7 ảnh)

---

## 3. Giới hạn & Provenance (`UNCONFIRMED_ASSUMPTION`)

- **Không seed dữ liệu vào DB ứng dụng:** Do chưa có dữ liệu doanh nghiệp thật, `retail_decision_ai` giữ `0` sản phẩm và `0` đơn hàng (`PENDING_USER_ACTION` kế thừa từ `DATA-15`), `SALES_DEFAULT_CLASSIFICATION` giữ fail-closed `DEMO_SYNTHETIC_DATA`. Toàn bộ chứng cứ E2E chạy trên schema PostgreSQL tạm cô lập và đã tự hủy sau kiểm thử.
- **Giả định nghiệp vụ V1 đã ghi tại [UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md) (§3.3):** `cost_price`, `reorder_point`, `safety_stock`, `lead_time` chưa phải quy chuẩn chính thức của doanh nghiệp; không tự trừ tồn kho từ doanh thu bán lẻ lịch sử; tiền tệ V1 khóa tại `VND` (`NUMERIC(18, 2)`). Chưa tự ý `commit`, `push`, `deploy` hoặc gán `USER_APPROVED`.
