# Kiến trúc dữ liệu dùng chung (ERD), Báo cáo đối chiếu 80 SKU & Hướng dẫn vận hành

> **Ngày cập nhật:** `2026-12-15` · **Release triển khai:** `20261215-catalog-light` · **Alembic Head:** `20261221_0054`
> **Phân loại dữ liệu kỹ thuật:** `DEMO_SYNTHETIC_DATA` (giá bán và tồn kho đầu kỳ phục vụ đồ án từ bộ dữ liệu hiện hữu `student_retail_v2_1`, chưa xác nhận là dữ liệu doanh nghiệp thật `REAL_DATA`; nhãn này không hiển thị trên giao diện người dùng cuối theo quy tắc dự án).

---

## 1. Sơ đồ quan hệ thực thể (ERD) dùng chung giữa Retail và Storefront

Storefront (`apps/storefront`) và Retail / Quản trị website (`apps/web`) dùng chung **duy nhất một Backend FastAPI (`services/api`) và cơ sở dữ liệu vận hành PostgreSQL** — không có database danh mục thứ hai, không nhân bản cột tồn kho trên website.

```mermaid
erDiagram
    PRODUCT_CATEGORIES ||--o{ PRODUCTS : categorizes
    PRODUCTS ||--o| COMMERCE_PRODUCT_PROFILES : "extends online profile"
    PRODUCTS ||--o{ PRODUCT_VARIANTS : "optional variants"
    PRODUCTS ||--o{ COMMERCE_PRODUCT_MEDIA : "gallery & primary image"
    PRODUCT_VARIANTS ||--o{ COMMERCE_PRODUCT_MEDIA : "variant image (optional)"
    PRODUCTS ||--o{ COMMERCE_BRANCH_LISTINGS : "listed per branch"
    ORG_LOCATIONS ||--o| COMMERCE_STORE_CONFIGS : "online store settings"
    ORG_LOCATIONS ||--o{ COMMERCE_BRANCH_LISTINGS : "branch availability"
    ORG_LOCATIONS ||--o{ STOCK_BALANCES : "canonical stock"
    PRODUCTS ||--o{ STOCK_BALANCES : "canonical stock"
    STOCK_BALANCES ||--o{ STOCK_LEDGER_ENTRIES : "audited movements"
    COMMERCE_ORDERS ||--o{ COMMERCE_ORDER_ITEMS : contains
    COMMERCE_ORDERS ||--o{ COMMERCE_STOCK_RESERVATIONS : holds
    COMMERCE_ORDERS ||--o{ COMMERCE_BANK_TRANSFER_REQUESTS : "manual transfer proof"
    COMMERCE_ORDERS ||--o{ COMMERCE_PAYMENT_ATTEMPTS : "VNPAY / gateway"
    PRODUCTS ||--o{ COMMERCE_ORDER_ITEMS : "snapshot price & name"

    PRODUCTS {
        int id PK
        string public_id UK
        string source_namespace
        string external_product_id "SKU ổn định (vd: DA22-P-0050)"
        string product_name
        string brand_name "nullable (0054)"
        string barcode "nullable (0054)"
        string pack_spec "nullable (0054)"
        text search_text_normalized "accent-folded search (0054)"
        string unit
        numeric selling_price_vnd
        string status "ACTIVE | INACTIVE"
    }
    COMMERCE_PRODUCT_PROFILES {
        int id PK
        int product_id FK
        string slug UK
        bool is_published_online
        bool is_featured
        bool allow_preorder
        int min_order_qty "1..1000 (0054)"
        int max_order_qty ">= min_order_qty (0054)"
        int qty_step "1..1000 (0054)"
        int display_order "(0054)"
        string search_keywords_normalized "(0054)"
        text short_description
        text description_text
        text specifications_json
    }
    COMMERCE_PRODUCT_MEDIA {
        int id PK
        string public_id UK
        int product_id FK
        int variant_id FK
        string storage_relpath
        string thumbnail_relpath
        string mime_type
        string sha256_hex
        int width
        int height
        bool is_primary
        int sort_order
        string source_type "(0054)"
        string source_ref "(0054)"
        string license_note "(0054)"
        string match_level "(0054)"
    }
    COMMERCE_BRANCH_LISTINGS {
        int id PK
        int location_id FK
        int product_id FK
        bool is_listed
        bool allow_preorder_local
        int max_qty_per_order
    }
    STOCK_BALANCES {
        int id PK
        int location_id FK
        int product_id FK
        int opening_quantity
        int posted_movements_net
        int on_hand_quantity
        int reserved_quantity
    }
```

### Nguồn dữ liệu chuẩn (Source of Truth) theo nhóm trường

| Nhóm dữ liệu | Bảng chuẩn | Ghi chú bảo mật & nhất quán |
|---|---|---|
| Định danh SKU, tên, danh mục, đơn vị, quy cách, giá bán | `products`, `product_categories`, `product_variants` | Giá dùng `Numeric/Decimal`. API công khai `/api/v1/storefront/*` **không** trả giá vốn, lợi nhuận, nhà cung cấp. |
| Nội dung bán online, SEO slug, nổi bật, giới hạn SL | `commerce_product_profiles` | Tách biệt trạng thái Retail (`ACTIVE/INACTIVE`) với `is_published_online`. |
| Ảnh đại diện, thư viện, nguồn gốc & mức đối chiếu | `commerce_product_media` | Liên kết qua `product_id`/`variant_id`, kiểm tra MIME/magic bytes, từ chối SVG, lưu đĩa tại volume `/app/data/commerce`. Endpoint công khai chỉ phục vụ ảnh sản phẩm `ACTIVE` + `is_published_online = true`. |
| Chi nhánh mở bán & niêm yết từng cửa hàng | `org_locations`, `commerce_store_configs`, `commerce_branch_listings` | `Cửa hàng An Bình` & `Cửa hàng Bình Minh` mở bán online; `Kho trung tâm` chỉ phục vụ điều chuyển nội bộ (`is_online_enabled = false`). |
| Tồn khả dụng & giữ hàng | `stock_balances`, `stock_ledger_entries`, `commerce_stock_reservations` | Không tạo cột tồn kho riêng trên website. Đầu kỳ production áp dụng qua `stage_opening_cutover` / `apply_opening_cutover` từ 360 dòng `inventory_location_stocks`. |
| Tìm kiếm tức thì tiếng Việt | `products.search_text_normalized` + index `ix_products_ns_search_norm_prefix` | Không cần extension `unaccent`/`pg_trgm`; `escape_like()` tham số hóa chống SQLi; cache TTL theo `(source_namespace, location_id, query)`. |
| Đơn hàng & thanh toán | `commerce_orders`, `commerce_order_items`, `commerce_bank_transfer_requests`, `commerce_payment_attempts` | Đơn hàng snapshot tên, đơn vị và giá. `BANK_TRANSFER_MANUAL` giữ đúng QR MB tĩnh (`SHA-256: aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`, STK `023620059999`, `VU DUC NAM`); khách bấm *Tôi đã chuyển khoản* chỉ chuyển `CUSTOMER_REPORTED` / `PENDING`. |

---

## 2. Migration `20261221_0054` (additive, idempotent)

- **Revision:** `20261221_0054` · **Down revision:** `20261220_0053`
- **File:** `services/api/migrations/versions/20261221_0054_commerce_catalog_search_and_media_metadata.py`
- Bổ sung cột tìm kiếm không dấu (`brand_name`, `barcode`, `pack_spec`, `search_text_normalized`) và 2 index trên `products`; quy tắc SL (`min_order_qty`, `max_order_qty`, `qty_step`, `display_order`, `search_keywords_normalized`) + CHECK constraints trên `commerce_product_profiles`; metadata nguồn gốc ảnh (`source_type`, `source_ref`, `license_note`, `match_level`, `verified_at`, `verified_by_user_id`) trên `commerce_product_media`; và snapshot giá giỏ hàng (`price_snapshot_vnd`) để cảnh báo `price_changed` khi giá thay đổi.
- Kiểm tra tồn tại theo `current_schema()` trước khi `ALTER/CREATE INDEX/CREATE CONSTRAINT`, an toàn trên cả DB nâng cấp từ `0053` lẫn schema test mới (nơi `0051` chạy `Base.metadata.create_all`).
- `EXPECTED_ALEMBIC_HEAD` trong `services/api/app/modules/ops/telemetry.py` đã cập nhật sang `20261221_0054`.

---

## 3. Phạm vi danh mục & giả định dữ liệu đồ án

- **Tổng sản phẩm trong `student_retail_v2_1`:** `120` SKU (`114 ACTIVE`, `6 INACTIVE`: `DA22-P-0007, 0022, 0044, 0062, 0085, 0101`).
- **Đã xuất bản trực tuyến:** **`80` SKU** thuộc **`10` nhóm hàng** (mỗi nhóm đúng `8` SKU), **`12` SKU nổi bật**, **`160` niêm yết chi nhánh** (`80 × 2` cửa hàng bán lẻ).
- **34 SKU `ACTIVE` còn lại:** chưa tạo hồ sơ bán online / chưa có ảnh (hiển thị trong mục *Ảnh & Kiểm tra dữ liệu* ở `/website-admin` để quản trị viên bổ sung sau).
- **Chi nhánh mở bán:** `Cửa hàng An Bình`, `Cửa hàng Bình Minh`. `Kho trung tâm` tắt đặt hàng online.
- **Giả định giá & nguồn gốc:** Giá bán lấy nguyên từ bảng `products` hiện có (chưa được doanh nghiệp phê duyệt thành giá thương mại thật). Không bịa barcode, xuất xứ, thành phần, chứng nhận, lượt mua hay đánh giá giả. Ảnh studio được tạo theo đúng loại bao bì/dung tích/số lượng từng SKU tối giản **không logo thương hiệu** để không gây hiểu nhầm hàng có thương hiệu cụ thể (`source_type: AI_GENERATED_STUDIO`, `match_level: GENERIC_UNBRANDED_SKU_EXACT_PACK`).

---

## 4. Báo cáo đối chiếu ảnh 80/80 SKU

- **Tổng ảnh SKU:** `80` tệp WebP `800×800` nền trắng + thumbnail tạo tự động khi import (`commerce_storage_dir`).
- **Số SHA-256 duy nhất:** **`80 / 80`** (`0` ảnh trùng, `0` ảnh thiếu, `0` lỗi tải sau restart container).
- **Ảnh banner trang chủ:** `apps/storefront/public/images/storefront-hero.webp` (`1344×756`, `99.148` bytes, nguồn studio minh họa không thương hiệu).
- **Ảnh QR thanh toán:** **KHÔNG** đi qua pipeline ảnh sản phẩm; giữ nguyên `mb-bank-transfer-qr.png` (`SHA-256: aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`).

| STT | SKU | Tên sản phẩm | Danh mục | Quy cách | Nguồn ảnh | Mức đối chiếu | SHA-256 |
|---:|---|---|---|---|---|---|---|
| 1 | `DA22-P-0001` | Nước tinh khiết 500ml | Đồ uống | Chai 500 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `0eb2f57c2899…` |
| 2 | `DA22-P-0002` | Nước tinh khiết 1.5l | Đồ uống | Chai 1.5 lít | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `2cfee5b1cca0…` |
| 3 | `DA22-P-0003` | Trà xanh đóng chai 450ml | Đồ uống | Chai 450 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `a4c1298fdd10…` |
| 4 | `DA22-P-0004` | Trà chanh đóng chai 450ml | Đồ uống | Chai 450 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `e4413fe8e3fd…` |
| 5 | `DA22-P-0005` | Nước cam đóng hộp 250ml | Đồ uống | Hộp 250 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `ec8d50e8aef7…` |
| 6 | `DA22-P-0006` | Nước táo đóng hộp 250ml | Đồ uống | Hộp 250 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `2691898dae17…` |
| 7 | `DA22-P-0010` | Cà phê lon 240ml | Đồ uống | Lon 240 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `95f523660164…` |
| 8 | `DA22-P-0011` | Nước điện giải 500ml | Đồ uống | Chai 500 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `b88aadc82110…` |
| 9 | `DA22-P-0013` | Sữa tươi hộp 180ml | Sữa và sản phẩm sữa | Hộp 180 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `d27680e55871…` |
| 10 | `DA22-P-0014` | Sữa tươi hộp 1l | Sữa và sản phẩm sữa | Hộp 1 lít | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `735fae5abed8…` |
| 11 | `DA22-P-0015` | Sữa ít đường 180ml | Sữa và sản phẩm sữa | Hộp 180 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `47f140801f74…` |
| 12 | `DA22-P-0016` | Sữa không đường 1l | Sữa và sản phẩm sữa | Hộp 1 lít | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `1c33a63e825c…` |
| 13 | `DA22-P-0017` | Sữa chua uống 180ml | Sữa và sản phẩm sữa | Hộp 180 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `54d81af40a29…` |
| 14 | `DA22-P-0018` | Sữa chua lốc 4 hộp | Sữa và sản phẩm sữa | Lốc 4 hộp | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `c27bb348482c…` |
| 15 | `DA22-P-0019` | Sữa đặc hộp 380g | Sữa và sản phẩm sữa | Hộp 380 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `015feaf56266…` |
| 16 | `DA22-P-0021` | Sữa hạt hộp 1l | Sữa và sản phẩm sữa | Hộp 1 lít | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `c20a3afa2bdc…` |
| 17 | `DA22-P-0025` | Bánh quy bơ 120g | Bánh kẹo | Bánh | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `b579696a0c0c…` |
| 18 | `DA22-P-0026` | Bánh quy yến mạch 160g | Bánh kẹo | Bánh | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `614429a98534…` |
| 19 | `DA22-P-0027` | Bánh gạo 150g | Bánh kẹo | Bánh | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `8fbe06f4205c…` |
| 20 | `DA22-P-0028` | Kẹo mềm vị trái cây 100g | Bánh kẹo | Gói 100 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `7be93443cf58…` |
| 21 | `DA22-P-0030` | Sô cô la thanh 45g | Bánh kẹo | Thanh 45 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `32e8924c0b3f…` |
| 22 | `DA22-P-0031` | Bánh xốp 150g | Bánh kẹo | Bánh | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `ee8b92bd30b1…` |
| 23 | `DA22-P-0033` | Snack khoai tây 60g | Bánh kẹo | Gói 60 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `7f27390d6951…` |
| 24 | `DA22-P-0036` | Bánh quy hộp 350g | Bánh kẹo | Bánh | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `b3ba15243123…` |
| 25 | `DA22-P-0037` | Mì ăn liền gói 75g | Mì và thực phẩm ăn liền | Gói 75 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `298e0ab4447e…` |
| 26 | `DA22-P-0038` | Mì vị bò gói 80g | Mì và thực phẩm ăn liền | Gói 80 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `394e36b207f3…` |
| 27 | `DA22-P-0039` | Mì vị gà gói 75g | Mì và thực phẩm ăn liền | Gói 75 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `24e381b2199e…` |
| 28 | `DA22-P-0040` | Mì ly 65g | Mì và thực phẩm ăn liền | Gói 65 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `14b1f704effb…` |
| 29 | `DA22-P-0041` | Phở ăn liền gói 70g | Mì và thực phẩm ăn liền | Gói 70 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `a4622d6b3dab…` |
| 30 | `DA22-P-0042` | Bún ăn liền gói 70g | Mì và thực phẩm ăn liền | Gói 70 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `6b6f38cc7a20…` |
| 31 | `DA22-P-0045` | Mì xào khô gói 85g | Mì và thực phẩm ăn liền | Gói 85 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `826b678c7326…` |
| 32 | `DA22-P-0047` | Mì lốc 5 gói | Mì và thực phẩm ăn liền | Lốc 5 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `f3dd32278157…` |
| 33 | `DA22-P-0049` | Gạo trắng túi 1kg | Gạo và ngũ cốc đóng gói | Túi 1 kg | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `78f112c0ee99…` |
| 34 | `DA22-P-0050` | Gạo trắng túi 5kg | Gạo và ngũ cốc đóng gói | Túi 5 kg | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `5f1f280779b2…` |
| 35 | `DA22-P-0051` | Gạo thơm túi 1kg | Gạo và ngũ cốc đóng gói | Túi 1 kg | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `e48a8ea8259c…` |
| 36 | `DA22-P-0052` | Gạo thơm túi 5kg | Gạo và ngũ cốc đóng gói | Túi 5 kg | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `b57df9f2f069…` |
| 37 | `DA22-P-0053` | Gạo lứt túi 1kg | Gạo và ngũ cốc đóng gói | Túi 1 kg | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `b868dc438d95…` |
| 38 | `DA22-P-0054` | Yến mạch gói 500g | Gạo và ngũ cốc đóng gói | Gói 500 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `2786e723566b…` |
| 39 | `DA22-P-0057` | Gạo nếp túi 1kg | Gạo và ngũ cốc đóng gói | Túi 1 kg | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `b563caa4fba5…` |
| 40 | `DA22-P-0060` | Hạt dinh dưỡng gói 250g | Gạo và ngũ cốc đóng gói | Gói 250 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `4b612f2a8d4d…` |
| 41 | `DA22-P-0061` | Nước mắm chai 500ml | Gia vị | Chai 500 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `e4b32b337a88…` |
| 42 | `DA22-P-0063` | Dầu ăn chai 1l | Gia vị | Chai 1 lít | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `92623c4eb898…` |
| 43 | `DA22-P-0064` | Muối iốt gói 500g | Gia vị | Gói 500 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `52dfadd8593c…` |
| 44 | `DA22-P-0065` | Đường trắng túi 1kg | Gia vị | Túi 1 kg | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `54b537772ea0…` |
| 45 | `DA22-P-0066` | Hạt nêm gói 400g | Gia vị | Gói 400 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `9e061409500d…` |
| 46 | `DA22-P-0068` | Tương ớt chai 250g | Gia vị | Chai 250 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `005a08591ccc…` |
| 47 | `DA22-P-0069` | Tương cà chai 250g | Gia vị | Chai 250 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `422cbb6650cb…` |
| 48 | `DA22-P-0071` | Tiêu xay lọ 50g | Gia vị | Lọ 50 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `a09e961e9630…` |
| 49 | `DA22-P-0073` | Cá hộp 155g | Đồ hộp | Hộp 155 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `a07778d06d4a…` |
| 50 | `DA22-P-0074` | Thịt hộp 150g | Đồ hộp | Hộp 150 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `ce3116e7526f…` |
| 51 | `DA22-P-0075` | Đậu hộp 400g | Đồ hộp | Hộp 400 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `1199d73bf707…` |
| 52 | `DA22-P-0076` | Ngô ngọt hộp 400g | Đồ hộp | Hộp 400 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `67bbc147b898…` |
| 53 | `DA22-P-0077` | Nấm hộp 200g | Đồ hộp | Hộp 200 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `7093103c7def…` |
| 54 | `DA22-P-0078` | Pate hộp 170g | Đồ hộp | Hộp 170 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `a66fc98f58ba…` |
| 55 | `DA22-P-0079` | Cá ngừ hộp 185g | Đồ hộp | Hộp 185 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `509e1b5f53a4…` |
| 56 | `DA22-P-0082` | Trái cây hộp 425g | Đồ hộp | Hộp 425 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `05d2afbea498…` |
| 57 | `DA22-P-0086` | Dầu xả chai 180ml | Chăm sóc cá nhân | Chai 180 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `808a05d656db…` |
| 58 | `DA22-P-0087` | Sữa tắm chai 250ml | Chăm sóc cá nhân | Chai 250 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `8093c17fe386…` |
| 59 | `DA22-P-0088` | Xà phòng bánh 90g | Chăm sóc cá nhân | Bánh 90 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `e456dc00e939…` |
| 60 | `DA22-P-0089` | Kem đánh răng tuýp 100g | Chăm sóc cá nhân | Tuýp 100 g | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `fc07e375703c…` |
| 61 | `DA22-P-0090` | Bàn chải đánh răng chiếc | Chăm sóc cá nhân | Chiếc | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `31ca85860301…` |
| 62 | `DA22-P-0091` | Khăn giấy ướt gói 20 tờ | Chăm sóc cá nhân | Gói 20 tờ | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `45cb3adb2957…` |
| 63 | `DA22-P-0093` | Bông tẩy trang gói 100 miếng | Chăm sóc cá nhân | Gói 100 miếng | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `a3f0fcf22a81…` |
| 64 | `DA22-P-0094` | Nước súc miệng chai 250ml | Chăm sóc cá nhân | Chai 250 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `fb0eaa2f3b17…` |
| 65 | `DA22-P-0097` | Nước rửa bát chai 750ml | Vệ sinh gia đình | Chai 750 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `85ba6bffe00f…` |
| 66 | `DA22-P-0098` | Bột giặt túi 800g | Vệ sinh gia đình | Bộ | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `9b253e4fd6d8…` |
| 67 | `DA22-P-0099` | Nước giặt túi 1l | Vệ sinh gia đình | Túi 1 lít | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `2b15086fde89…` |
| 68 | `DA22-P-0100` | Nước lau sàn chai 1l | Vệ sinh gia đình | Chai 1 lít | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `f8f55e7c0982…` |
| 69 | `DA22-P-0102` | Nước xả vải túi 800ml | Vệ sinh gia đình | Túi 800 ml | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `e60cc0111fd8…` |
| 70 | `DA22-P-0103` | Khăn lau đa năng gói 3 chiếc | Vệ sinh gia đình | Gói 3 chiếc | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `819fe394768e…` |
| 71 | `DA22-P-0106` | Giấy vệ sinh lốc 6 cuộn | Vệ sinh gia đình | Lốc 6 cuộn | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `e4b617ce20d7…` |
| 72 | `DA22-P-0107` | Giấy ăn hộp 180 tờ | Vệ sinh gia đình | Hộp 180 tờ | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `20926c6ea67f…` |
| 73 | `DA22-P-0109` | Pin tiểu AA vỉ 2 viên | Đồ gia dụng nhỏ | Vỉ 2 viên | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `915a2aa7c80f…` |
| 74 | `DA22-P-0110` | Pin tiểu AAA vỉ 2 viên | Đồ gia dụng nhỏ | Vỉ 2 viên | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `20e74e9bda67…` |
| 75 | `DA22-P-0111` | Bóng đèn LED chiếc | Đồ gia dụng nhỏ | Chiếc | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `55cc98d52714…` |
| 76 | `DA22-P-0112` | Băng keo cuộn 20m | Đồ gia dụng nhỏ | Cuộn 20 m | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `ddb6a308f292…` |
| 77 | `DA22-P-0113` | Kẹp quần áo gói 10 chiếc | Đồ gia dụng nhỏ | Gói 10 chiếc | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `693455230922…` |
| 78 | `DA22-P-0114` | Móc áo gói 5 chiếc | Đồ gia dụng nhỏ | Gói 5 chiếc | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `ce686ad5a5b2…` |
| 79 | `DA22-P-0117` | Bút bi gói 3 chiếc | Đồ gia dụng nhỏ | Gói 3 chiếc | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `fe43407d5e70…` |
| 80 | `DA22-P-0119` | Hộp đựng đồ nhỏ chiếc | Đồ gia dụng nhỏ | Hộp | `AI_GENERATED_STUDIO` | `GENERIC_UNBRANDED_SKU_EXACT_PACK` | `3217baa382d4…` |

---

## 5. Hướng dẫn ngắn cho quản trị viên (tự thêm/sửa sản phẩm & thay ảnh)

1. Đăng nhập tại `https://retail.ducnamdev.site/login` bằng tài khoản có quyền quản trị website (`admin` hoặc `manager` được cấp quyền).
2. Mở mục **Quản lý website** ở thanh điều hướng (`/website-admin`).
3. **Thêm sản phẩm mới hoặc chọn sản phẩm từ Retail:**
   - Vào **Sản phẩm & Danh mục** → bấm **+ Thêm sản phẩm mới** để tạo SKU gốc dùng chung với Retail (hoặc tìm SKU Retail có sẵn trong bảng rồi bấm **Chỉnh sửa**).
   - Điền đủ tên, nhóm hàng, quy cách (`pack_spec`), đơn vị bán, giá bán, mô tả ngắn/chi tiết, thông số kỹ thuật, giới hạn số lượng tối thiểu/tối đa và bước tăng.
4. **Tải và sắp xếp ảnh sản phẩm:**
   - Trong ngăn **Chỉnh sửa**, kéo xuống nhóm **Hình ảnh sản phẩm** → tải tệp JPG/PNG/WebP (hệ thống tự kiểm tra magic bytes, từ chối SVG/HTML, tự tạo bản gốc & thumbnail WebP).
   - Bấm biểu tượng **Ngôi sao** để chọn ảnh đại diện chính, dùng nút **← / →** để đổi thứ tự hiển thị trong thư viện, nhập `alt text` rõ ràng rồi lưu.
5. **Xuất bản / Ngừng bán / Bật theo chi nhánh:**
   - Gạt trạng thái **Xuất bản online** (hoặc **Nổi bật**) rồi bấm **Lưu thay đổi** — thay đổi cập nhật ngay trên Storefront và kết quả tìm kiếm tức thì.
   - Bật/tắt bán riêng từng cửa hàng tại mục **Chi nhánh & Niêm yết**.
6. **Rà soát ảnh thiếu hoặc trùng:**
   - Mở mục **Ảnh & Kiểm tra dữ liệu** để xem tổng tệp ảnh, ảnh thiếu trên đĩa, sản phẩm đang bán thiếu ảnh, nhóm trùng SHA-256 và danh sách 34 SKU `ACTIVE` còn lại chưa xuất bản online.
