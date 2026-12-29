# Báo Cáo Xóa Vĩnh Viễn Dữ Liệu Kiểm Thử & Đối Soát Bảo Toàn (`cleanup-report.md`)

- **Mã phiên kiểm thử cô lập:** `ANTIGRAVITY_AUDIT_20261218_F9A4C2` (`AG-AUDIT-F9A4C2`, `ag_audit_f9a4c2_*@example.test`)
- **Thời điểm hoàn tất dọn dẹp & đối soát:** `2026-12-18T08:16:25Z` (`15:16:25` giờ Việt Nam)
- **Môi trường thực thi:** `server-pc` (`https://shop.ducnamdev.site` & `https://retail.ducnamdev.site`, namespace `student_retail_v2_1`)

---

## 1. Tổng Hợp Dữ Liệu Kiểm Thử Đã Tạo & Đã Xóa Vĩnh Viễn (`100%`)

Toàn bộ dữ liệu nghiệp vụ, thương mại điện tử, tồn kho cô lập, tệp ảnh tải lên và phiên trình duyệt mang mã `ANTIGRAVITY_AUDIT_20261218_F9A4C2` đã được xóa vĩnh viễn theo đúng thứ tự khóa ngoại trong giao dịch nguyên tử PostgreSQL:

| Nhóm dữ liệu kiểm thử | Mã định danh đã tạo | Bảng / Lưu trữ đã xóa vĩnh viễn | Số bản ghi / tệp đã xóa | Còn lại |
|---|---|---|---:|---:|
| Danh mục kiểm thử | `ANTIGRAVITY_AUDIT_20261218_F9A4C2` (`id=22`) | `product_categories` | `1` | **`0`** |
| Sản phẩm kiểm thử | `AG-AUDIT-F9A4C2-SKU01` (`prd_204e5409e3072c73a246`, `id=5026`) | `products`, `commerce_product_profiles`, `product_price_audits` (`2`), `commerce_funnel_events` (`3`) | `7` | **`0`** |
| Ảnh/Media kiểm thử | `cmed_97d0dfae2c4d296070b5` | `commerce_product_media` (`1` dòng DB) + `2` tệp WebP vật lý (`bc46f99d1e876028cbddd070.webp`, `bc46f99d1e876028cbddd070_thumb.webp`) | `1` dòng + `2` tệp | **`0`** |
| Tồn kho cô lập trên riêng SKU test | `stk_a8f67414bcea6ddbbbbd` (`KK-20261218-65FEB4`, `10` đơn vị) | `stocktake_sessions` (`1`), `stocktake_lines` (`1`), `stock_ledger_entries` (`1`), `stock_balances` (`1`), `inventory_items` (`1`), `inventory_location_stocks` (`1`) | `6` | **`0`** |
| Chương trình Sale kiểm thử | `AG-AUDIT-F9A4C2-SALE` (`camp_5a662dc1a57b35b9`, `-20%`) | `marketing_campaigns` (`1`), `marketing_campaign_targets` (`1`), `marketing_campaign_events` (`5`) | `7` | **`0`** |
| Khách hàng Storefront A & B | `ag_audit_f9a4c2_custa@example.test` (`scus_2033a9a0063c2a7b5088`), `ag_audit_f9a4c2_custb@example.test` (`scus_06ba6e9aa2185f0c1de8`) | `storefront_customer_accounts` (`2`), `storefront_customer_sessions` (`8`), `customer_profiles` (`2`), `customer_pii_identities` (`2`) | `14` | **`0`** |
| Địa chỉ & Báo giá phí giao kiểm thử | `2` địa chỉ Hà Nội của Customer A + `25` quote | `storefront_customer_addresses` (`2`), `commerce_shipping_quotes` (`25`) | `27` | **`0`** |
| Giỏ hàng kiểm thử | Giỏ hàng của Customer A | `commerce_carts` (`1`) + các dòng giỏ hàng liên kết | `1` | **`0`** |
| Đơn hàng chưa thanh toán & Yêu cầu báo chuyển khoản | `cord_e0a38d53dd0efe401d99` (`ONL-261218-FB0315`, `paid_amount_vnd = 0`), `btr_2d97362acc01fb0c25e3` | `commerce_orders` (`1`), `commerce_order_items` (`1`), `commerce_order_events` (`4`), `commerce_stock_reservations` (`1`), `commerce_bank_transfer_requests` (`1`), `commerce_outbox_events` (`1`) | `9` | **`0`** |
| Hội thoại & Tin nhắn CSKH kiểm thử | `cskh_6f9422d4605655f64f48` (`[ANTIGRAVITY_AUDIT_20261218_F9A4C2]`) | `cskh_conversations` (`1`), `cskh_messages` (`2`), `cskh_realtime_events` (`4`) | `7` | **`0`** |
| Phiên, phân công chi nhánh & cache tài khoản RBAC kiểm thử | `ag_audit_f9a4c2_bm_hn01`, `ag_audit_f9a4c2_viewer`, `ag_audit_f9a4c2_staff_hn01` | `auth_sessions` (`8`), `identity_session_metadata` (`8`), `identity_user_profiles` (`2`), `msg_user_presence` (`3`), `tenant_memberships` (`3`), `tenant_user_active_contexts` (`3`), `user_location_memberships` (`2`) | `29` | **`0`** |
| Cache tìm kiếm, cookie & storage trình duyệt | `SUGGEST_SEARCH_CACHE`, `invalidate_catalog_cache()`, `cookies`, `localStorage`, `sessionStorage` | Đã xóa sạch toàn bộ cache Backend và storage/cookie trình duyệt kiểm thử | Đã xóa | **`0`** |

---

## 2. Ghi Nhận Phần Nhật Ký Kiểm Toán Append-Only Bất Biến Còn Lưu (Theo Đúng Mục 13 Yêu Cầu)

Theo kiến trúc bảo mật `AUDIT-67`, bảng `central_audit_events` được bảo vệ bởi trigger PostgreSQL `trg_central_audit_events_immutable` (`prevent_central_audit_mutation()`), nghiêm cấm tuyệt đối mọi thao tác `UPDATE` hoặc `DELETE` để bảo toàn chuỗi băm SHA-256 kiểm toán:

1. **`central_audit_events` (`22` dòng sự kiện kiểm toán):** Ghi nhận lịch sử đăng nhập/đổi mật khẩu/tạo tài khoản RBAC trong phiên kiểm thử, đã gắn rõ định danh `ag_audit_f9a4c2_*` / `ANTIGRAVITY_AUDIT_20261218_F9A4C2`.
2. **Stub khóa ngoại bất biến trong `auth_users` (`3` dòng `id = 3, 4, 5`):** Do `central_audit_events.actor_user_id` tham chiếu khóa ngoại tới `auth_users.id` (đã ghi nhận tại `BUG-UI-026` trong `bug-register.md`), 3 dòng stub này được giữ ở trạng thái **vô hiệu hóa hoàn toàn** (`is_active = FALSE`, `0` phiên đăng nhập, `0` chi nhánh gán, `0` tenant membership, gắn nhãn rõ `[ARCHIVED_AUDIT_FK_STUB] ANTIGRAVITY_AUDIT_20261218_F9A4C2`).
3. **Xác nhận không ảnh hưởng Dashboard kinh doanh:** Các dòng nhật ký kiểm toán hệ thống này nằm riêng ở phân hệ bảo mật `/audit`, **hoàn toàn không xuất hiện** trên Dashboard doanh thu, Phân tích doanh thu, Báo cáo bán hàng, Top sản phẩm, Top khách hàng, Storefront hay ngữ cảnh doanh thu của Trợ lý AI.

---

## 3. Kết Quả Kiểm Chứng Sau Khi Xóa (Database, Storage, API, Media, Storefront & Admin)

1. **Quét toàn bộ bảng PostgreSQL theo mã phiên (`--verify`):**
   - `ok: true`
   - `remaining_non_audit_tables: {}` (`0` bản ghi kiểm thử còn sót ở toàn bộ bảng sản phẩm, danh mục, giá, khuyến mãi, đơn hàng, thanh toán, giỏ hàng, khách hàng, địa chỉ, CSKH, sổ kho).
   - `remaining_disk_files: []` (`0` tệp kiểm thử còn sót trong `/app/data/commerce`).
2. **Gọi API tìm kiếm & Media endpoint trực tiếp trên môi trường thật:**
   - `GET https://shop.ducnamdev.site/api/storefront/catalog?q=AG-AUDIT-F9A4C2` -> `total = 0`
   - `GET https://shop.ducnamdev.site/api/storefront/catalog?q=ANTIGRAVITY_AUDIT_20261218_F9A4C2` -> `total = 0`
   - `GET https://shop.ducnamdev.site/api/storefront/media/cmed_97d0dfae2c4d296070b5/thumb` -> **`HTTP 404 Not Found`**
   - `GET https://retail.ducnamdev.site/api/v1/commerce/admin/media/cmed_97d0dfae2c4d296070b5/thumb` -> **`HTTP 404 Not Found`**
   - `GET https://retail.ducnamdev.site/api/v1/commerce/admin/products?q=AG-AUDIT-F9A4C2` -> `total = 0` (`summary_counts.total = 4833`, `published = 601`, `missing_image_published = 0`, `inactive = 0`)
   - `GET https://retail.ducnamdev.site/api/v1/commerce/admin/promotions?q=AG-AUDIT-F9A4C2` -> `0` kết quả (giữ nguyên đúng `3` chương trình gốc)
   - `GET https://retail.ducnamdev.site/api/v1/commerce/admin/overview` -> `categories_count = 19`, `pending_orders_count = 0`, `pending_bank_transfers_count = 0`, `cskh_unread_tickets_count = 0`
3. **Ảnh chụp trình duyệt xác nhận sau khi dọn sạch:**
   - Storefront: `screenshots/before-after/sf_post_cleanup_search_zero_test_products__1440x900__post_cleanup_clean__20261218T081358Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`
   - Website Admin: `screenshots/before-after/wa_post_cleanup_website_admin_overview__1440x900__post_cleanup_601_of_4833_zero_revenue__20261218T081402Z__ANTIGRAVITY_AUDIT_20261218_F9A4C2.png`

---

## 4. Đối Soát SHA-256 Bảo Toàn Dữ Liệu Thật `100%` (Trước Reset ↔ Sau Reset ↔ Sau Audit & Cleanup)

Kết quả chạy `reset_revenue_preserve_catalog_stock.py --reconcile` và `reconcile_inventory.py` trên `server-pc` lúc `2026-12-18T08:16:25Z` khớp **tuyệt đối từng byte SHA-256** với snapshot gốc trước khi xóa doanh thu (`revreset_20261218T065627Z_e638019b`):

| Nhóm bảo toàn | Chỉ số đối chiếu | Trước Reset & Trước Audit | Sau Cleanup Cuối Cùng | Mã băm SHA-256 đối chứng | Kết quả |
|---|---|---:|---:|---|---|
| **Sản phẩm** | Tổng sản phẩm / Đang bán / Online | `4.833` / `4.833` / `601` | `4.833` / `4.833` / `601` | `562129bcda6e92353fbfc49ff71b35a10c0b3bb9fc5f4c4d6b7ef3cffa6ed3d1` | **KHỚP 100%** |
| **Danh mục** | Số danh mục gốc | `19` | `19` | `0ff0f8e55a9c47b5a90e11b78d3020da96a918e3e3e76c766bccd6967c7a59d9` | **KHỚP 100%** |
| **Ảnh sản phẩm** | Số media đã xác minh | `4.833` | `4.833` | `2fb46e6a92c319ad2cb2e663a0aea3be7ca59627ab31cd248ce14040a2551258` | **KHỚP 100%** |
| **Niêm yết chi nhánh** | `commerce_branch_listings` | `24.325` | `24.325` | `437d6afdf4be34aa64b194c83a7ffa826267e246bc65d319bd5053f0f9e4c0aa` | **KHỚP 100%** |
| **Giá bán & Giá vốn** | Tổng giá bán / Tổng giá vốn `4.833` SKU | `1.757.723.500 ₫` / `1.419.244.500 ₫` | `1.757.723.500 ₫` / `1.419.244.500 ₫` | `f7fd6c5defae310b94b6278cdf12fc9d2c2d983a5ea8c6d2dffd8ed1bc324d79` | **KHỚP 100%** |
| **Khuyến mãi & Lịch sử giá** | Chiến dịch Sale / Lịch sử giá | `3` (`5` targets) / `9.871` | `3` (`5` targets) / `9.871` | `61b621dc6b930d14ab7849e0da0d74e81a8d069b19113e57f66097395fdd6971` | **KHỚP 100%** |
| **Tồn kho hiện có** | `on_hand` (`opening` + `movements_net`) | `3.671.875` (`4.039` + `3.667.836`) | `3.671.875` (`4.039` + `3.667.836`) | `1c2ae6a6af81c6a0943c1d78fd67c478b79efb95d1366ddaa69b88dfbc828536` | **KHỚP 100%** |
| **Sổ cái kho** | `stock_ledger_entries` / `reserved` | `32.578` / `0` | `32.578` / `0` | `fed694f597631423d9f37e1dfbff35fa0e168c386f2f38b35789a58cdc191b6a` | **KHỚP 100%** |
| **Khách hàng & Chi nhánh** | Khách Storefront / Địa chỉ / Hồ sơ CRM / Đơn vị | `1` / `1` / `8` / `9` | `1` / `1` / `8` / `9` | Bảo toàn nguyên trạng | **KHỚP 100%** |
| **Doanh thu toàn hệ thống** | Doanh thu / Đơn bán / Sản lượng bán / Lãi gộp | Đã clear từ `5.415.147.000 ₫` | **`0 ₫` / `0` / `0` / `0 ₫`** | `revenue_is_clean_zero: true` (`affected_table_counts: {}`) | **SẠCH 100%** |
