# Tiến độ triển khai PRODUCTS-17 — Danh mục sản phẩm và tồn kho

- **Trạng thái tổng thể:** `READY_FOR_REVIEW`
- **Đặc tả:** [PRODUCTS-17-catalog-inventory.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/prompts/PRODUCTS-17-catalog-inventory.md)
- **Ngày cập nhật:** 2026-11-23

---

## Tổng quan mốc M0–M6

| Mốc | Nội dung | Trạng thái | Ghi chú |
| --- | --- | --- | --- |
| M0 | Khảo sát & baseline | `DONE` | DB `retail_decision_ai` ở `alembic_version=20261123_0003`, `1` user `admin` (`is_admin=true`, `role=admin`, `is_active=true`), `sales_orders=0`, `sales_order_items=0`, `26/26` tệp bảo vệ `data/` khớp SHA-256 baseline. |
| M1 | Domain / Schema / Contract & Tài liệu | `DONE` | Chốt ERD 6 bảng PostgreSQL, `NUMERIC(18,2)` + `VND`, provenance server-owned, liên kết chỉ đọc với `sales_order_items`, ma trận RBAC `admin`/`manager` chỉnh sửa vs `analyst`/`viewer` chỉ xem; cập nhật `ARCHITECTURE.md`, `DECISIONS.md` (`ADR-015`), `DATA_DICTIONARY.md`, `UNCONFIRMED_REQUIREMENTS.md`. |
| M2 | Alembic migration & FastAPI Backend (`products`) | `DONE` | Tạo `20261123_0004_create_products_and_inventory.py`, models/schemas/parser/repository/service/router (`/api/v1/products*`, `/api/v1/inventory*`), `FOR UPDATE` row lock, `idempotency_key` & nhật ký điều chỉnh bất biến, phân quyền RBAC trên `auth/schemas.py`. |
| M3 | Import CSV sản phẩm/tồn kho & liên kết Sales an toàn | `DONE` | Triển khai Preview/Confirm CSV sản phẩm & tồn ban đầu (`NEW`, `DUPLICATE_SKIP`, `CONFLICT`), báo rõ `404 PRODUCT_NOT_FOUND` khi `product_id` không tồn tại, phát hiện `unmatched_sales_products` từ `sales_order_items` ở chế độ chỉ đọc không sửa giao dịch cũ. |
| M4 | Web UI `/products`, Same-Origin BFF & Navigation | `DONE` | Mở allowlist BFF & API client, thêm `/products` vào `redirect.ts` & sidebar (`Sản phẩm & tồn kho`), xây giao diện [products-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/products/products-view.tsx), drawer chi tiết & lịch sử điều chỉnh, form thêm/sửa và wizard CSV tiếng Việt đời thường chuẩn UI-14. |
| M5 | Kiểm thử PostgreSQL cô lập, `check.ps1` & Browser E2E | `DONE` | `8/8` pytest `products` (migration downgrade/upgrade, RBAC, Decimal, Sales immutability, concurrency lock); upgrade `retail_decision_ai` lên `20261123_0004` (`0` seeded rows); `.\scripts\check.ps1 -EnvFile .env.auth.local` đạt **168 pytest, 42 Web unit, 0 ESLint/TS, `next build` 17/17 routes**; Playwright E2E cô lập đạt **28/28 checks** (`1440×900`, `768×1024`, `375×812`, `0` console/page/5xx, **7 ảnh**). |
| M6 | Bàn giao & xác minh trạng thái live | `DONE` | Hoàn thiện [PRODUCTS-17.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/handovers/PRODUCTS-17.md), [PRODUCTS_17_RESULTS.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/PRODUCTS_17_RESULTS.json), cập nhật `PROJECT_STATUS.md`, `CURRENT_STATE.md`, `TASK_BOARD.md`, `PROGRESS_SUMMARY.md`, và mở lại Web `:3000` + API `:8000` với DB sạch (`0` sản phẩm giả). |

---

## Chi tiết triển khai & Kiểm chứng M2–M6 (`DONE`)

- **Backend (`services/api/app/modules/products/`):**
  - `models.py`, `schemas.py`, `parser.py`, `repository.py`, `service.py`, `router.py`; đăng ký `products_router` và `inventory_router` trong [main.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/main.py); bổ sung lỗi miền trong [errors.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/errors.py); mở rộng `ROLE_PERMISSIONS` trong [auth/schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/auth/schemas.py).
  - Migration [20261123_0004_create_products_and_inventory.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261123_0004_create_products_and_inventory.py) đã kiểm thử `upgrade -> downgrade 20261123_0003 -> upgrade head` trên schema cô lập và chạy `upgrade head` trên `retail_decision_ai` (bảo toàn `admin` và `0` `sales_orders`).
- **Frontend & BFF (`apps/web/`):**
  - `src/types/products.ts`, `src/lib/auth/bff.ts`, `src/lib/auth/redirect.ts`, `src/lib/api/client.ts`, `src/components/layout/nav-items.ts`.
  - `src/app/products/{layout.tsx,page.tsx}`, `src/components/products/{product-helpers.ts,products-view.tsx,product-detail-drawer.tsx,product-form-modal.tsx,product-import-wizard.tsx}`.
  - Unit tests: `tests/unit/product-helpers.test.mjs`, `tests/unit/auth-bff.test.mjs`, `tests/unit/plain-language.test.mjs` (`42/42 PASSED`).
- **E2E cô lập (`apps/web/tests/e2e/products-17-catalog-inventory-e2e.playwright.txt`):**
  - `auth_test_3141a5f08480d2d8` (`:13017`/`:18017`): **28/28 checks PASSED**, **7 ảnh chứng cứ** tại `docs/orchestration/evidence/products_17/`.
