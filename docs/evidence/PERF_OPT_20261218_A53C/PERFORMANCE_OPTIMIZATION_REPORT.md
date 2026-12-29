# BÁO CÁO ĐO ĐẠC, TỐI ƯU HIỆU NĂNG & BẰNG CHỨNG TRIỂN KHAI TOÀN HỆ THỐNG

- **Mã phiên công việc:** `PERF_OPT_20261218_A53C`
- **Ngày thực hiện & triển khai:** `2026-12-18`
- **Release trước tối ưu:** `20261218-ui-polish` (Alembic head `20261226_0059`)
- **Release đã triển khai:** **`20261218-perf-opt`** (Alembic head **`20261227_0060`**)
- **Phạm vi hệ thống:**
  - Storefront công khai: `https://shop.ducnamdev.site` (nội bộ `server-pc`: `127.0.0.1:13200`)
  - Retail & Quản trị Website: `https://retail.ducnamdev.site` (nội bộ `server-pc`: `127.0.0.1:13100`)
  - Backend FastAPI: `127.0.0.1:18100` (`retail_ai_api`, giới hạn `1.25 vCPU`, `init: true`, single-thread numeric pools)
  - PostgreSQL 17: `127.0.0.1:5440` (`retail_ai_postgres`) + tầng phân tích DuckDB / Apache Parquet Gold
- **Chính sách bảo mật bằng chứng:** Toàn bộ tệp JSON/log trong `docs/evidence/PERF_OPT_20261218_A53C/` đã được loại bỏ hoàn toàn cookie, Bearer token, DSN, khóa bí mật và thông tin định danh cá nhân (PII), đồng thời được quét tự động qua `scripts/ops_security_scan.py` (`0` phát hiện rò rỉ trên `1,872` tệp).

---

## 1. NGUYÊN NHÂN GÂY CHẬM ĐÃ XÁC MINH (XẾP THEO MỨC ẢNH HƯỞNG)

| Hạng | Mã | Tầng | Nguyên nhân gốc rễ đã xác minh bằng số đo | Tác động trước tối ưu |
|---:|---|---|---|---|
| **1** | `RC-01` | FastAPI + ORM (`catalog_service.py`, `admin_router.py`) | Các API `catalog`, `homepage-feed`, `sale` không có cache read-model và nạp toàn bộ `~7,500+` đối tượng ORM (`601` sản phẩm xuất bản + `3,005` dòng `CommerceBranchListing` + tồn kho + ảnh + khuyến mãi) mỗi request; `/commerce/admin/products` nạp toàn bộ `4,833` bộ ba ORM vào Python để lọc/phân trang; `/commerce/admin/media-audit` gọi `9,666` syscall `Path.is_file()` tuần tự. | Đỉnh trễ GC tại `catalog` lên tới **`p95 = 3,294.8 ms`** (`homepage-feed` `p95 = 585.1 ms`); tìm kiếm Admin mất `1,205 ms`; `media-audit` API mất `1,774 ms`. |
| **2** | `RC-02` | Next.js Storefront (`instant-search-bar.tsx`, `storefront-provider.tsx`, `page.tsx`, `products/page.tsx`) | Debounce tìm kiếm `200 ms`, không có LRU cache phía client, không hiển thị giá Sale trong gợi ý; khi mở `/` hoặc `/products`, `StorefrontProvider` bắn thêm `catalog?page=1&page_size=1` và trang bắn `homepage-feed`/`catalog` `2–3` lần trước khi `selectedLocationId` từ `localStorage` ổn định; `<Link>` kích hoạt hàng chục request prefetch `?_rsc=`. | Gõ `"nước"` → thấy gợi ý mất **`1,361 ms` median (`1,408 ms` p95)**, `"500ml"` mất **`2,569 ms`**; chuyển `/` → `/products` mất **`4,134 ms`**; `/products?q=nước` gọi `catalog` `3` lần. |
| **3** | `RC-03` | Media / Video / DOM (`noel-animated-tree-stage.tsx`, `media-audit-panel.tsx`, `layout.tsx`) | Trang chủ Storefront tải ngay video `.mp4` nặng **`2.27 MB`** (`preload="auto"` làm mobile không kết thúc sự kiện `window.onload` > `6s`); tab `Ảnh & Kiểm tra dữ liệu` mount đồng thời `~500` thẻ `<img>` không phân trang; font phụ `JetBrains_Mono` bật preload mặc định; Docker `HEALTHCHECK` khởi chạy tiến trình Node V8 mỗi `20s`. | Dung lượng tải cold Storefront **`3.29 MB` desktop / `3.07 MB` mobile**; tab `Ảnh & Kiểm tra dữ liệu` treo **`11.6–16.1 giây`**; CPU rỗi của `storefront` `26.55%` và `web` `19.94%`. |
| **4** | `RC-04` | PostgreSQL Schema & Planner (`commerce_branch_listings`, `products`, `pg_stat_user_tables`) | Bảng `commerce_branch_listings` (`24,325` dòng) thiếu chỉ mục `(source_namespace, product_id)` gây `Seq Scan` toàn bảng `25.0 ms`/truy vấn; `products.search_text_normalized` và `commerce_product_profiles.search_keywords_normalized` thiếu chỉ mục GIN `pg_trgm`; `n_live_tup = 0` sau đợt reset dữ liệu khiến bộ lập kế hoạch ước lượng sai. | Truy vấn `commerce_branch_listings` quét toàn bộ `24,325` dòng (`25.0 ms`); tìm kiếm từ khóa giữa chuỗi `%500ml%`, `%loc 6%` phải quét tuần tự. |
| **5** | `RC-05` | FastAPI Global Guard & Auth (`tenant/context.py`, `auth/dependencies.py`, `ops/telemetry.py`) | `enforce_request_tenant_headers` đẩy mọi request ẩn danh vào `run_in_threadpool`, thử xác thực staff token trên cả route khách hàng (`/api/v1/storefront/*`), chạy `7` truy vấn phản chiếu `pg_catalog` mỗi request, và mở phiên DB riêng biệt với `get_current_session_context` (nhân đôi xác thực Bearer token); `/health/ready` tạo `NullPool` engine mới mỗi lần gọi. | Dashboard (`20+` API song song) phát sinh hàng trăm truy vấn kiểm tra bảng/phiên dư thừa; `/health/ready` tốn chi phí khởi tạo kết nối mới liên tục. |
| **6** | `RC-06` | Next.js Retail Layout & Views (`apps/web/src/app/*/layout.tsx`, `inventory-view.tsx`, `client.ts`) | `28` thư mục route bảo vệ khai báo `28` file `layout.tsx` riêng khiến `AppShell` và kết nối SSE `/api/v1/messages/stream` bị unmount/kết nối lại mỗi lần bấm menu trái; `/inventory` gọi đồng loạt cả `8` API (gồm cả đối soát toàn sổ cái) mỗi khi gõ lọc tồn kho; các panel nặng chưa tách bundle `next/dynamic`. | Chuyển menu trái mất median **`3,242 ms`** (`/decisions` `8,244 ms`, `/reports` `6,096 ms`), sinh lỗi hủy stream status `0`; chuyển tab `/inventory` `transfers`/`operations` mất **`3.5–3.8 giây`**. |
| **7** | `RC-07` | Retail Products, DuckDB Analytics & Cache Invalidation (`products/repository.py`, `products/service.py`, `analytics/repository.py`, `organization/service.py`) | Danh sách sản phẩm Retail chưa khớp không dấu qua `search_text_normalized` và tính lại biên lợi nhuận `Decimal` trên toàn bộ `4,833` dòng mỗi lần tìm kiếm; các hàm sửa sản phẩm/giá/tồn bên Retail chưa gọi `invalidate_catalog_cache`; DuckDB đọc lại Parquet từ đĩa trên từng widget Dashboard. | Tìm `"nước"` tại Retail `/products` mất **`1,652 ms`** (và `"nuoc"` không khớp đồng nhất); `analytics/overview` mất `1,030–1,054 ms`, `org/branch-performance` mất `1,489–1,563 ms`. |
| **8** | `RC-08` | Bản đồ & Tác vụ nền (`map_service.py`, `address-picker.tsx`, `stores/page.tsx`, workers) | `AddressPicker` gọi trùng `/maps/config`, chưa có client cache `60s` cho autocomplete/place/route; trên mobile `< 1024px` trang `/stores` khởi tạo ngay WebGL MapLibre dù đang ở chế độ Danh sách; `map_service.py` cho phép kết quả Photon chỉ khớp số nhà (`13 Phố ...`) đẩy lùi kết quả khớp đúng tiền tố tên đường Hà Nội (`"13 phố Xo"` → `"Số 13 Phố Xốm"`); 3 worker nền giữ chu kỳ ngủ cố định khi rỗi. | Trang `/stores` mất `8,017 ms` mới sẵn sàng bản đồ ở lần tải đầu; gõ `"13 phố Xo"` bị nhiễu kết quả ngoài đường Xốm; worker thức dậy kiểm tra DB dày khi hàng đợi trống. |

---

## 2. DANH SÁCH FILE VÀ CẤU HÌNH ĐÃ TẠO / SỬA

### 2.1. Database & Backend FastAPI (`services/api`)
- `services/api/migrations/versions/20261227_0060_performance_search_and_catalog_indexes.py` *(mới)*: Kích hoạt `pg_trgm` an toàn trong schema `public` và tạo 3 chỉ mục `ix_products_search_norm_trgm`, `ix_com_profile_keywords_trgm`, `ix_com_branch_listing_ns_prod` kèm `downgrade()` đầy đủ.
- `services/api/app/modules/ops/telemetry.py`: Cập nhật `EXPECTED_ALEMBIC_HEAD = "20261227_0060"`, chuyển probe `/health/ready` sang dùng engine pool hiện có + `to_regclass('alembic_version')`.
- `services/api/app/modules/commerce/search_utils.py`: Mở rộng `SUGGEST_SEARCH_CACHE` (`60s` TTL, `512` mục), bổ sung `PUBLIC_CATALOG_CACHE` (`45s` TTL, `256` mục) và `ADMIN_CATALOG_SUMMARY_CACHE` (`20s` TTL), hợp nhất vào `invalidate_catalog_cache(ns)`.
- `services/api/app/modules/commerce/schemas.py`: Bổ sung trường tùy chọn tương thích ngược `original_price_vnd`, `promo_discount_pct`, `active_promo_label` cho `SearchSuggestionItem`.
- `services/api/app/modules/commerce/catalog_service.py`: Đẩy xếp hạng độ liên quan (`ORDER BY` điểm khớp SKU/tiền tố/từ khóa) xuống SQL trước `LIMIT 80`, giới hạn truy vấn `CommerceBranchListing` theo `stock_loc_ids`, chiếu tuple vô hướng thay vì nạp hàng nghìn ORM object, áp dụng giá khuyến mãi Sale trực tiếp cho gợi ý tìm kiếm, cache read-model theo `(namespace, endpoint, location, filter, page)` và gom truy vấn chi tiết sản phẩm.
- `services/api/app/modules/commerce/admin_router.py`: Chuyển `/commerce/admin/products` sang lọc/sắp xếp/đếm/phân trang trực tiếp bằng SQL PostgreSQL (`page_size=20` thay vì `4,833` ORM rows); chuyển `/commerce/admin/media-audit` sang quét thư mục một lần bằng `os.walk`.
- `services/api/app/modules/commerce/map_service.py`: Ưu tiên kết quả Photon khớp thực sự tiền tố tên đường + số nhà, đưa danh bạ đường Hà Nội chuẩn xác (`hnst:pho-xom:13`) lên trước các kết quả nhiễu chỉ khớp số nhà.
- `services/api/app/modules/products/repository.py` & `services/api/app/modules/products/service.py`: Hỗ trợ tìm kiếm không dấu qua `search_text_normalized` cho Retail `/products`; cache bảng tóm tắt danh mục khóa theo fingerprint thực tế của DB `(COUNT, MAX(updated_at), SUM(on_hand))`; tự động cập nhật `search_text_normalized` và gọi `invalidate_catalog_cache(ns)` tại toàn bộ `11` điểm commit biến động sản phẩm/giá/biến thể/bảng giá/tồn kho.
- `services/api/app/modules/tenant/context.py`, `services/api/app/modules/auth/dependencies.py`, `services/api/app/db/session.py`: Fast-path `0` threadpool cho request ẩn danh và customer route không gửi header tenant override; cache kết quả dương `to_regclass` theo `(id(bind), url)`; gộp xác thực staff Bearer token + IP-lock + tenant context vào **1 phiên DB duy nhất** tái sử dụng qua `request.state._verified_bearer_pair`.
- `services/api/app/modules/analytics/repository.py` & `services/api/app/modules/organization/service.py`: Cache in-memory có giới hạn khóa theo fingerprint bất biến của Gold Parquet snapshot (`version + sha256 + mtime_ns`).
- `services/api/app/modules/sales/worker.py`, `services/api/app/modules/jobs/worker.py`, `services/api/app/modules/commerce/fulfillment_service.py`: Backoff lũy tiến khi hàng đợi rỗi (`0.5s → 5.0s`, `2.0s → 6.0s`) kèm đánh thức tức thì `0 ms` qua `threading.Event.set()`.
- `services/api/tests/commerce/test_performance_search_cache_and_isolation.py` *(mới)* & `services/api/tests/ops/test_ui_audit_phase_c_backend_fixes.py`: Kiểm thử tích hợp PostgreSQL cho migration `0060` (upgrade/downgrade), tìm kiếm tiếng Việt có dấu/không dấu, giá Sale trong gợi ý, xóa cache xuyên Retail → Storefront, cô lập chi nhánh và escaping ký tự `LIKE`.

### 2.2. Storefront (`apps/storefront`)
- `apps/storefront/src/components/instant-search-bar.tsx`: `React.memo`, debounce `150 ms`, LRU cache phía client (`80` mục, TTL `30s`, khóa theo `location_id + normalized_query`), hủy ngay timer + `AbortController` khi Enter/chọn kết quả/xóa, giữ mượt danh sách trước khi gõ tiếp, hiển thị giá Sale + gạch giá gốc + nhãn `-X%`, `prefetch={false}`, khai báo kích thước thumbnail `40x40`.
- `apps/storefront/src/components/storefront-provider.tsx`, `src/app/page.tsx`, `src/app/products/page.tsx`, `src/app/sale/page.tsx`: Đọc đồng bộ `sf.selected_location_id.v1` khi mount, đồng bộ danh mục qua `ingestCategories` để loại bỏ request `catalog?page=1&page_size=1` và loại bỏ gọi lặp `homepage-feed`/`catalog`/`sale` lúc khởi tạo, bổ sung skeleton danh mục cố định kích thước giảm `CLS`.
- `apps/storefront/src/components/noel-animated-tree-stage.tsx`: Hiển thị ngay ảnh tĩnh `noel-hero-video-poster.webp` ở lần vẽ đầu và trì hoãn mount `<video preload="metadata">` sang thời điểm trình duyệt rỗi sau `onload` (`requestIdleCallback`, bỏ qua nếu `saveData` / `prefers-reduced-motion`).
- `apps/storefront/src/components/product-card.tsx`, `home-promo-band.tsx`, `site-shell.tsx`: `React.memo` trên `ProductCard`, tắt prefetch tự động hàng loạt trên lưới thẻ sản phẩm.
- `apps/storefront/src/components/address-picker.tsx` & `src/app/stores/page.tsx`: Dùng chung promise `/maps/config`, cache `60s` cho autocomplete/place/route với tọa độ chính xác tuyệt đối `7` chữ số thập phân (bảo toàn tuyệt đối ranh giới miễn phí giao hàng `5,000 m`), hủy request lộ trình cũ bằng `AbortController`, trì hoãn khởi tạo WebGL MapLibre trên mobile cho tới khi người dùng chuyển sang chế độ Bản đồ.
- `apps/storefront/src/app/api/storefront/[...path]/route.ts`, `src/app/layout.tsx`, `Dockerfile`: Truyền thẳng raw `ArrayBuffer` qua BFF (bỏ `JSON.parse` + `JSON.stringify` trên các route không cấp phiên), gắn `X-Upstream-Response-Time-Ms`, tắt preload font phụ `JetBrains_Mono`, chuyển `HEALTHCHECK` sang `wget` nhẹ.

### 2.3. Retail & Website Admin (`apps/web`)
- `apps/web/src/app/(protected)/layout.tsx` *(mới)* + gom `28` route bảo vệ vào route group `(protected)` và xóa `28` file `layout.tsx` trùng lặp: Giữ nguyên `100%` URL nhưng duy trì `AppShell` và luồng SSE `/api/v1/messages/stream` xuyên suốt mọi thao tác chuyển trang trên thanh bên.
- `apps/web/src/lib/api/client.ts` & `src/app/api/v1/[...path]/route.ts`: Gộp các request `GET` đồng thời cùng URL đang bay (in-flight GET coalescing có đếm tham chiếu và hỗ trợ `AbortSignal` riêng từng caller, xóa ngay khi có mutation), truyền thẳng raw JSON `ArrayBuffer` tại BFF.
- `apps/web/src/components/website-admin/website-admin-workspace.tsx`, `media-audit-panel.tsx`, `products-panel.tsx`: Tách code `10` panel quản trị bằng `next/dynamic`; phân trang nhóm ảnh trùng (`8` nhóm/trang, thu gọn `4` sản phẩm đầu/nhóm, tối đa `≤ 32` ảnh DOM thay vì `~500`), thêm ô lọc nhanh mã SKU/SHA, giảm debounce tìm kiếm xuống `160 ms` kèm `AbortController`.
- `apps/web/src/components/inventory/inventory-view.tsx`, `products/products-view.tsx`, `decisions/decisions-view.tsx`, `reports/reports-view.tsx`, `analytics/analytics-view.tsx`: Tách tải dữ liệu theo tab đang mở tại `/inventory` + debounce `180 ms` + tách bundle các tab/drawer/biểu đồ phụ bằng `next/dynamic`.
- `apps/web/src/app/layout.tsx`, `Dockerfile`, `tests/unit/{nav-items,plain-language,scenario-helpers}.test.mjs`: Tắt preload font phụ `JetBrains_Mono`, chuyển `HEALTHCHECK` sang `wget`, cập nhật đường dẫn kiểm tra tĩnh khớp với `(protected)`.

---

## 3. TỐI ƯU TRUY VẤN & CHỈ MỤC POSTGRESQL (`EXPLAIN (ANALYZE, BUFFERS)`)

1. **Chỉ mục đã bổ sung trong migration `20261227_0060`** *(không tạo trùng với `ix_com_prod_profile_ns_pub_feat` và `ix_com_media_product_sort` đã có sẵn)*:
   - `ix_products_search_norm_trgm`: `USING gin (search_text_normalized public.gin_trgm_ops)` trên `products`.
   - `ix_com_profile_keywords_trgm`: `USING gin (search_keywords_normalized public.gin_trgm_ops)` trên `commerce_product_profiles`.
   - `ix_com_branch_listing_ns_prod`: `BTREE (source_namespace, product_id)` trên `commerce_branch_listings`.
2. **Cập nhật thống kê bộ lập kế hoạch (`ANALYZE`)**: Đưa `n_live_tup` từ `0` về đúng thực tế (`products = 4,833`, `commerce_product_profiles = 4,833`, `commerce_product_media = 4,833`, `commerce_branch_listings = 24,325`, `stock_balances = 29,226`).
3. **Kết quả `EXPLAIN (ANALYZE, BUFFERS)` thực tế trên `server-pc`**:
   - **Truy vấn `commerce_branch_listings` theo tập `product_id`**:
     - *Trước:* `Seq Scan on commerce_branch_listings` (`24,325` dòng quét toàn bảng) — **`Execution Time: 25.00 ms`**.
     - *Sau:* `Index Scan using ix_com_branch_listing_ns_prod on commerce_branch_listings` (`125` dòng, `shared hit=109`) — **`Execution Time: 1.079 ms`** (**nhanh hơn `23.2 lần`**).
   - **Truy vấn gợi ý tìm kiếm `"nuoc"` có xếp hạng SQL + `LIMIT 80`**:
     - *Trước:* `Execution Time: 6.90 ms` (chưa xếp hạng ở SQL, phải kéo dữ liệu thô lên Python).
     - *Sau:* `Index Scan using ix_com_prod_profile_ns_pub_feat` (`601` dòng) → `Hash Join` → `Sort (quicksort 46kB)` → `Limit 80` (`shared hit=573`) — **`Execution Time: 2.597 ms`**; với từ khóa giữa chuỗi `"500ml"` đạt **`Execution Time: 2.105 ms`**.

---

## 4. MA TRẬN CƠ CHẾ CACHE & INVALIDATION

| Dữ liệu được cache | Vị trí cache | Khóa cache (Cache Key) | TTL | Sự kiện làm mất hiệu lực (Invalidation) | Xử lý khi cache miss / lỗi |
|---|---|---|---|---|---|
| Gợi ý tìm kiếm sản phẩm (`suggest`) | Client trình duyệt (`InstantSearchBar` LRU, tối đa `80` mục) | `location_id + "|" + normalizeQueryKey(q) + "|" + limit` | `30 giây` | Đổi cơ sở (`location_id`), hết TTL `30s`, hoặc tải lại trang | Tự động gọi `/api/storefront/catalog/suggest` |
| Gợi ý tìm kiếm sản phẩm (`suggest`) | FastAPI in-process (`SUGGEST_SEARCH_CACHE`, tối đa `512` mục) | `(source_namespace, location_id, normalized_query, limit, today_vn)` | `60 giây` | Mọi thao tác sửa sản phẩm, giá, biến thể, bảng giá, tồn kho, trạng thái xuất bản, ảnh, CMS, hoặc chương trình khuyến mãi/Sale (`invalidate_catalog_cache(ns)`) + tự xoay theo ngày `today_vn` | Truy vấn trực tiếp PostgreSQL; checkout luôn xác minh lại giá & tồn kho sống từ DB |
| Danh sách sản phẩm, Trang chủ, Trang Sale (`catalog`, `homepage-feed`, `sale`) | FastAPI in-process (`PUBLIC_CATALOG_CACHE`, tối đa `256` mục) | `(endpoint, source_namespace, location_id, category, q_norm, skus, sort_by, in_stock_only, min_price, max_price, promo_id, page, page_size, today_vn)` | `45 giây` | Gọi `invalidate_catalog_cache(ns)` tại toàn bộ `11` điểm commit trong Retail `products/service.py` và tất cả API quản trị Website/Sale/Media | Truy vấn trực tiếp PostgreSQL; không bao giờ phục vụ cho checkout |
| Đếm tổng hợp quản trị sản phẩm (`admin/products` `summary_counts`) | FastAPI in-process (`ADMIN_CATALOG_SUMMARY_CACHE`) | `source_namespace` | `20 giây` | `invalidate_catalog_cache(ns)` khi thêm/sửa/xóa/xuất bản sản phẩm hoặc tải ảnh | Tính lại bằng truy vấn gộp `COUNT / FILTER` SQL |
| Tóm tắt biên lợi nhuận & tồn danh mục Retail (`_NAMESPACE_SUMMARY_CACHE`) | FastAPI in-process (`products/repository.py`, tối đa `16` namespace) | `(source_namespace, db_fingerprint)` với `db_fingerprint = (COUNT(products), MAX(products.updated_at), COUNT(inv), SUM(on_hand), MAX(inv.updated_at), COUNT(sb), SUM(sb.on_hand))` | Theo fingerprint thực tế từ DB | **Tức thì (`0 ms` stale)** ngay khi bất kỳ giao dịch SQL nào (kể cả SQL trực tiếp ngoài ORM) làm đổi số dòng, `updated_at` hoặc tổng tồn kho | Tính lại từ bảng `products` + `stock_balances` |
| Read-model phân tích Gold (`summary`, `trend`, `business_analytics`, `branch_performance`) | FastAPI in-process (`_GOLD_ANALYTICS_CACHE`, `_ORG_SALES_AGG_CACHE`) | `(method, snapshot_version, manifest_sha256, parquet_mtime_ns, filter_tuple)` | Gắn với phiên bản snapshot bất biến | Tự động đổi khóa ngay khi publish Gold snapshot mới hoặc reset doanh thu (trạng thái rỗng trả đúng `0 ₫`, không đọc snapshot cũ) | Đọc trực tiếp Parquet qua DuckDB `:memory:` |
| Gợi ý địa chỉ, tọa độ & lộ trình bản đồ (`autocomplete`, `place`, `route`) | Client (`60s`) + FastAPI (`_AUTOCOMPLETE_CACHE`, `_PLACE_CACHE`, `_ROUTE_CACHE`) | Chuỗi địa chỉ chuẩn hóa + tâm vùng; lộ trình khóa bằng **tọa độ đầy đủ `7` chữ số thập phân** `(lat.toFixed(7), lng.toFixed(7))` | Client `60s`; Server `600s` (`place` `3600s`) | Đổi địa chỉ/ghim bản đồ hoặc hết TTL; không làm tròn thô tọa độ nên bảo toàn tuyệt đối ranh giới miễn phí `5 km` | Gọi Photon / Nominatim / OSRM; nếu lỗi mạng thì fail-closed (không bao giờ tự gán phí giao = `0 ₫`) |
| Ảnh sản phẩm & banner công khai (`media`, `cms-media`) | FastAPI metadata cache + Browser HTTP Cache (`ETag` SHA-256) | `(source_namespace, media_id)` + `ETag` theo `sha256_hex` & `variant` | `Cache-Control` kèm kiểm tra `If-None-Match` (`304`) | `invalidate_media_cache` + đổi `sha256_hex` khi thay/xóa/đổi trạng thái xuất bản ảnh (ảnh chưa xuất bản bị chặn `404` trên Storefront) | Đọc tệp từ đĩa ngoài thư mục public, kiểm tra quyền RBAC/xuất bản trước khi trả |

> **Dữ liệu tuyệt đối KHÔNG cache công khai (đã kiểm chứng):** Đơn hàng cá nhân, giỏ hàng, báo giá phí giao hàng checkout, địa chỉ khách hàng, hội thoại CSKH/nội bộ, thông báo riêng từng người dùng, dữ liệu quản trị có phân quyền chi nhánh (`UserLocationScope`) và mọi phản hồi chứa cookie/token.

---

## 5. BẢNG SO SÁNH HIỆU NĂNG TRƯỚC & SAU TỐI ƯU (TÁCH RIÊNG 8 PHÂN HỆ)

### 5.1. Storefront (`https://shop.ducnamdev.site`)

| Chỉ số / Luồng đo | Điều kiện & Số mẫu | Trước tối ưu (`20261218-ui-polish`) | Sau tối ưu (`20261218-perf-opt`) | Mức cải thiện |
|---|---|---|---|---|
| Gõ `"nước"` → hiển thị gợi ý (Public HTTPS, chưa có client cache) | Chrome Desktop `1440x900`, Cloudflare HTTPS | **`1,361 ms` median / `1,408 ms` p95** (`N=5`) | **`264.8 ms`** (API network `81.8 ms`, `1,757 B`) | **Nhanh hơn `5.14 lần`** (đạt ngân sách `≤ 700 ms`) |
| Gõ `"nước"` lặp lại / gõ không dấu `"nuoc"` (Client LRU cache) | Chrome Desktop `1440x900` (`N=4`) | `1,266 – 1,408 ms` (luôn gọi lại mạng) | **`11.4 ms` median / `22.0 ms` p95** (`0` request mạng; `157.5 ms` sau debounce trong sandbox) | **`0` request mạng, phản hồi tức thì** |
| Tập `12` từ khóa đại diện (`"nước"`, `"nuoc"`, `"sữa"`, `"sua"`, `"gạo"`, `"gao"`, `"Vinamilk"`, `"DA22-P-0001"`, `"500ml"`, `"lốc 6"`, `"bộ 4"`, không kết quả) | Chrome Desktop `1440x900`, Public HTTPS (`N=12`) | Median **`1,259.5 ms`**, p95 **`2,569 ms`** (`"500ml"` `2,569 ms`, `"lốc 6"` `1,690 ms`, `"DA22-P-0001"` `1,655 ms`) | Chưa cache mạng: **`264.8 – 463.7 ms`** (**median `378.8 ms`, p95 `463.7 ms`**; `"500ml"` `447.1 ms`, `"lốc 6"` `363.5 ms`, `"DA22-P-0001"` `378.8 ms`) | **Đạt ngân sách p95 `≤ 700 ms`** (`"500ml"` nhanh hơn `5.75 lần`) |
| Core Web Vitals Trang chủ `/` — Desktop Cold / Warm | Chrome `1440x900` (`1` cold + `3` warm) | Cold `LCP = 744 ms`, `CLS = 0.0449`, `27` fetch (`catalog?page_size=1` + `homepage-feed` gọi lặp, có đợt warm treo `3,558 ms`) | Cold `TTFB = 179.7 ms`, `LCP = 972 ms`, **`CLS = 0.0055`**; Warm **`LCP = 184 ms` median** (`101 ms` `homepage-feed`, `0` gọi lặp `catalog?page_size=1`) | **CLS giảm `87.8%`**, Warm LCP `184 ms`, hết nghẽn `3.5s` |
| Core Web Vitals Trang chủ `/` — Mobile Cold / Warm | Chrome Mobile `390x844` (`1` cold + `3` warm) | Cold **`3,066,576 B` (`3.07 MB`)**, sự kiện `onload` treo `> 6,000 ms` do video `preload="auto"` | Cold **`625,818 B` (`625.8 KB`)**, `LCP = 1,488 ms`, `CLS = 0.0367`; Warm **`LCP = 160 ms` median**, `CLS = 0`, `onload = 124–160 ms` | **Giảm `79.6%` dung lượng tải cold mobile**, hết treo `onload` |
| Trang kết quả đầy đủ `/products?q=nước` | Chrome Desktop `1440x900` (`N=3`) | `93` resources, `35` fetch (`catalog` bị gọi `3` lần), `744 KB` | **`79` resources, `21` fetch (`catalog` gọi đúng `1` lần `142.7 ms`), `663.5 KB`, `LCP = 1,028 ms`, `CLS = 0.0995` (warm `CLS = 0`)** | **Loại bỏ `2/3` request `catalog` thừa** |
| Chuyển trang `/` → `/products` & mở bản đồ `/stores` | Antigravity Browser `1440x900` | `/` → `/products`: **`4,134 ms`**; `/stores` map ready: **`8,017 ms`** | `/` → `/products`: **`1,372 ms`**; `/stores` map ready: **`550 ms`** (Mobile `/stores`: `834 ms`, `0` WebGL canvas khi xem danh sách) | **Nhanh hơn `3.0 lần` (`/products`) và `14.6 lần` (`/stores`)** |
| INP tương đương khi gõ tìm kiếm | PerformanceObserver `event` (`durationThreshold: 16`) | Không ổn định khi rerender nặng | **`16 – 32 ms`** | **Đạt ngân sách `INP ≤ 200 ms`** |

### 5.2. Admin cửa hàng (`/website-admin` trên `https://retail.ducnamdev.site`)

| Thao tác / Tab | Điều kiện đo | Trước tối ưu | Sau tối ưu | Mức cải thiện |
|---|---|---|---|---|
| Tìm kiếm `"nước"` trong `Sản phẩm & Danh mục` (Origin FastAPI) | `GET /api/v1/commerce/admin/products?q=nước&page=1&page_size=20` | **`1,205 ms`** (nạp toàn bộ `4,833` sản phẩm vào Python) | **`139.84 ms` cold / `45.26 ms` warm** (`615` kết quả lọc trực tiếp bằng SQL) | **Nhanh hơn `8.6 – 26.6 lần`** |
| Tìm kiếm `"nước"` trong `Sản phẩm & Danh mục` (Trình duyệt public) | Antigravity Browser `1440x900` | `1,205 ms` API / **`2,014 ms`** DOM settled | `1,034 ms` qua proxy / **`1,563 ms`** DOM settled (`20` dòng, `0` lỗi) | **Giảm `22.4%` thời gian hiển thị qua proxy** |
| Mở tab `Ảnh & Kiểm tra dữ liệu` (`media-audit`) | Origin API & Antigravity Browser `1440x900` | API **`1,774 ms`** (`9,666` lệnh `is_file()`); Giao diện **`11,606 – 16,120 ms`**, mount `~500` thẻ `<img>` cùng lúc | Origin API **`172.56 ms`** (`os.walk` 1 lần); Giao diện **`2,471 ms` settled**, chỉ mount **`32` thẻ `<img>`** (`Trang 1 / 7`, `50` nhóm ảnh trùng) | **API nhanh hơn `10.3 lần`; UI nhanh hơn `6.5 lần`; giảm `93.6%` số ảnh DOM đồng thời** |

### 5.3. Retail Dashboard & Các phân hệ vận hành (`https://retail.ducnamdev.site`)

| Route / Thao tác | Điều kiện đo | Trước tối ưu | Sau tối ưu | Mức cải thiện |
|---|---|---|---|---|
| Trang `/login` & Guard chuyển hướng `/dashboard` → `/login` | Chrome `1440x900` (`1` cold + `2` warm) | Cold `LCP = 404 ms`, `400.2 KB`; Guard `634 ms` | Cold `LCP = 408 ms`, **`364.8 KB`**; Warm **`LCP = 162 ms` median** (`CLS = 0.0172`); Guard `456 ms` | **Warm LCP `162 ms`, giảm `35 KB` font/bundle** |
| Mở `/dashboard` đã đăng nhập (`3` lần tải) | Antigravity Browser `1440x900` (`N=3`) | Heading `1,480–1,545 ms` (Run 1 `6,331 ms`), `20–30` API calls (`2–3x` trùng lặp) | Heading **`627 – 784 ms` (`664 ms` median)**, `20–22` API calls, hiển thị chuẩn `0 ₫` / `"Chưa có giao dịch trong kỳ"` | **Heading hiển thị nhanh hơn `2.3 lần`** |
| Chuyển trang qua thanh bên (`/products`, `/decisions`, `/reports`, `/analytics`, `/sales`, `/forecasting`, `/assistant`) | Antigravity Browser `1440x900` (`7` route liên tiếp) | Median `3,242 ms` (`/decisions` `8,244 ms`), mỗi lần bấm đều unmount `AppShell` và ngắt SSE | **`AppShell` giữ nguyên `100%` (`asideMounted = true`)**, `/decisions` **`3,804 ms`** (giảm `53.9%`), `/sales` `2,493 ms`, `/forecasting` `2,113 ms`, `/assistant` `2,206 ms`, `/products` `1,047 ms` | **Triệt tiêu unmount layout, `/decisions` nhanh hơn `2.17 lần`** |
| Tìm kiếm tại Retail `/products` (`"nước"` và `"nuoc"`) | Origin FastAPI (`page_size=20`) | **`1,652 ms`** (chưa khớp đồng nhất không dấu `"nuoc"`) | **`592.7 ms` cold → `51.76 ms` warm**, cả `"nước"` và `"nuoc"` đều khớp chính xác **`615` sản phẩm** | **Nhanh hơn `31.9 lần` khi ấm + hỗ trợ tiếng Việt không dấu** |
| Chuyển tab trong `/inventory` (`transfers`, `operations`, `balances`) | Antigravity Browser `1440x900` | `transfers`: **`3,823 ms`**, `operations`: **`3,518 ms`**, `balances`: `729 ms` (gõ lọc gọi lại cả `8` API) | `transfers`: **`275 ms`**, `operations`: **`295 ms`**, `balances`: **`407 ms`** (gõ lọc chỉ gọi duy nhất `inventory/balances`) | **Chuyển tab kho nhanh hơn `11.9 – 13.9 lần`** |

### 5.4. Backend FastAPI (`/api/v1` Origin & Kiểm thử tải bậc thang)

| Endpoint / Kịch bản tải | Điều kiện & Số mẫu | Trước tối ưu | Sau tối ưu | Kết quả |
|---|---|---|---|---|
| `GET /api/v1/storefront/catalog/suggest` (12 từ khóa theo cơ sở) | Origin `:18100`, `loc_a6b22ac68a443ebf` (`N=12` cold; `N=7` warm) | Cold `~150 ms` (từ khóa dài quét ORM); Warm `2.0 ms` | Cold **`p50 = 30.35 ms`, `p95 = 74.93 ms`**; Warm **`p50 = 2.10 ms`, `p95 = 2.87 ms`** (qua BFF `api_p95 = 2.22 ms`) | **Vượt xa ngân sách Origin `p95 ≤ 300 ms`** |
| `GET /api/v1/storefront/catalog?page=1&page_size=24` | Origin `:18100` (`N=7`) | Median `163.8 ms`, **`p95 = 3,294.8 ms`** | Cold đầu `154 ms`; **`p50 = 2.54 ms`, `p95 = 111.17 ms`** | **Giảm `96.6%` độ trễ p95 (`29.6x`)** |
| `GET /api/v1/storefront/homepage-feed` | Origin `:18100` (`N=7`) | Median `151.7 ms`, **`p95 = 585.1 ms`** | Cold đầu `141 ms`; **`p50 = 2.71 ms`, `p95 = 96.76 ms`** | **Nhanh hơn `55 lần` median, `6.0 lần` p95** |
| `GET /api/v1/storefront/sale` | Origin `:18100` (`N=7`) | Median `146.0 ms`, **`p95 = 548.7 ms`** | Cold đầu `121 ms`; **`p50 = 2.71 ms`, `p95 = 81.06 ms`** | **Nhanh hơn `53 lần` median, `6.8 lần` p95** |
| `GET /api/v1/analytics/overview` & `/api/v1/org/branch-performance` | Origin `:18100` (cold & warm) | `analytics/overview`: `~1,030 ms`; `branch-performance`: `~1,520 ms` | `analytics/overview`: **`47.22 ms` cold / `15.01 ms` warm**; `branch-performance`: **`81.95 ms` cold / `33.93 ms` warm** | **Nhanh hơn `45 – 69 lần`** |
| `GET /health/ready` | Origin `:18100` (`N=7`) | Tạo `NullPool` engine mới mỗi lần gọi | **`3.54 – 4.53 ms` median, `p95 = 5.00 ms`** (`READY`) | **Giảm tải kết nối probe định kỳ** |
| **Kiểm thử tải bậc thang có kiểm soát (`BFF :13200 → FastAPI → PostgreSQL`)** | Bước 1 (`C=2, N=24`, cold fill) → Bước 2 (`C=5, N=40`) → Bước 3 (`C=10, N=50`) | Chưa có cache catalog & BFF parse/stringify JSON | `C=5`: **`190.48 RPS`**, `0%` lỗi, `bff_p95 = 38.52 ms`, `api_p95 = 14.31 ms`; `C=10`: **`234.97 RPS`**, `0%` lỗi, **`bff_p50 = 35.86 ms`, `bff_p95 = 67.28 ms`**, **`api_p50 = 14.32 ms`, `api_p95 = 24.49 ms`** | **`114/114` HTTP `200`, `0%` lỗi 4xx/5xx, không ảnh hưởng TPONE/9router** |

### 5.5. Database PostgreSQL & Tầng phân tích DuckDB/Parquet

| Hạng mục | Trước tối ưu | Sau tối ưu |
|---|---|---|
| Kế hoạch truy vấn `commerce_branch_listings` theo sản phẩm | `Seq Scan` toàn bộ `24,325` dòng (`25.0 ms`) | `Index Scan` trên `ix_com_branch_listing_ns_prod` (`1.079 ms`) |
| Tìm kiếm văn bản chuẩn hóa tiếng Việt (`products`, `commerce_product_profiles`) | Quét tuần tự không có chỉ mục trigram; chưa xếp hạng ở SQL | Chỉ mục GIN `pg_trgm` (`public.gin_trgm_ops`) + xếp hạng điểm khớp ngay trong SQL trước `LIMIT 80` (`2.10 – 2.60 ms`) |
| Thống kê planner `pg_stat_user_tables` | `n_live_tup = 0` trên các bảng chính sau reset | Đã chạy `ANALYZE` trên `15` bảng vận hành & thương mại (`4,833` SKUs, `24,325` listings, `29,226` stock balances) |
| Phản chiếu bảng hệ thống trên mỗi request xác thực | `7` truy vấn `pg_catalog` + `2` phiên xác thực Bearer/request | `0` truy vấn phản chiếu lặp lại sau lần đầu + gộp vào `1` phiên DB duy nhất |
| Tầng phân tích DuckDB / Parquet Gold | Khởi tạo DuckDB và đọc lại Parquet trên từng request widget | Cache theo fingerprint bất biến của snapshot (`15.01 ms` warm), giữ nguyên `0 ₫` sau reset doanh thu |

### 5.6. Realtime (SSE Chat/CSKH, Thông báo) & Bản đồ (OpenFreeMap/OSM/OSRM)

| Thành phần | Trước tối ưu | Sau tối ưu |
|---|---|---|
| Luồng SSE `/api/v1/messages/stream` khi chuyển menu Retail | Bị ngắt (status `0`) và mở kết nối mới ở **mỗi lần** bấm sang một trong `28` route bảo vệ | **`0` kết nối SSE mở lại** khi đi qua chuỗi `8` route liên tiếp nhờ gom chung `apps/web/src/app/(protected)/layout.tsx` |
| Gợi ý địa chỉ giao hàng `"13 phố Xo"` | Gọi lại `/maps/config` trùng; Photon trả nhà số `13` trên phố khác đè lên Phố Xốm | Dùng chung `/maps/config` + cache `60s`; trả đúng #1 **`"Số 13 Phố Xốm, Phường Phú Lương, Quận Hà Đông, Thành phố Hà Nội"`** (`0.4 km · Miễn phí`, `8.47 ms` warm) |
| Bản đồ `/stores` trên Mobile (`390x844`) | Tải và khởi tạo ngay canvas WebGL MapLibre dù đang ở danh sách | **`0` MapLibre canvas** lúc mở trang (`834 ms`), chỉ mount WebGL khi người dùng bấm sang chế độ Bản đồ |
| Ranh giới miễn phí giao hàng `5 km` | Chính xác theo tọa độ đầy đủ | Bảo toàn `100%` (`4,999 m` & `5,000 m` → `0 ₫`; `5,001 m` → `5,000 ₫`; khóa cache giữ đủ `7` chữ số thập phân; lỗi bản đồ fail-closed `502/503`) |

### 5.7. Media, Ảnh, Video & Font

| Hạng mục | Trước tối ưu | Sau tối ưu |
|---|---|---|
| Video trang chủ Storefront (`noel-hero-tree.mp4` `2.27 MB`) | Tải ngay lúc mở trang (`preload="auto"` làm treo `onload` trên mobile `> 6s`) | Render ngay ảnh tĩnh `noel-hero-video-poster.webp` cho `LCP`, chỉ mount `<video preload="metadata">` khi trình duyệt rỗi sau `onload` (giảm `79.6%` tải cold trên mobile xuống `625.8 KB`) |
| Lưới kiểm tra ảnh trùng Website Admin (`media-audit`) | Render đồng thời `~500` thẻ `<img>` (`11.6 – 16.1s`) | Phân trang `8` nhóm/trang × `4` ảnh đầu/nhóm = tối đa **`32` thẻ `<img>`** (`2,471 ms`, `0` ảnh lỗi) |
| Ảnh gợi ý tìm kiếm & Font chữ | Chưa gắn đủ `width/height/decoding="async"` trên thumbnail dropdown; preload cả font phụ `JetBrains_Mono` | Thumbnail `40x40` (`36x36` ở Admin) chống nhảy bố cục (`CLS = 0.0055`); tắt preload `JetBrains_Mono` (chỉ preload font chính `Be_Vietnam_Pro`) |
| Bảo toàn chất lượng ảnh & mã QR | `4,833/4,833` SKU có ảnh xác minh, QR tĩnh MB Bank | Bảo toàn `100%` ảnh SKU/lốc/bộ/quy cách và SHA-256 ảnh QR tĩnh MB Bank (`aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`) |

### 5.8. Tác vụ nền & Tài nguyên máy chủ (`server-pc`)

| Container / Thành phần | Trước tối ưu (rỗi) | Sau tối ưu (rỗi) | Khi chạy tải bậc thang `C=10` (`235 RPS`) | Ghi chú kỹ thuật |
|---|---|---|---|---|
| `retail_ai_storefront` | **CPU `26.55%`**, RAM `103.1 MiB` | **CPU `0.02%`**, RAM **`50.45 MiB`** | CPU `0.21%`, RAM `70.28 MiB` | Đổi `HEALTHCHECK` từ Node V8 sang `wget` nhẹ + raw BFF pass-through |
| `retail_ai_web` | **CPU `19.94%`**, RAM `81.93 MiB` | **CPU `0.13%`**, RAM **`51.16 MiB`** | CPU `0.09%`, RAM `53.50 MiB` | Đổi `HEALTHCHECK` sang `wget` + gom `(protected)/layout.tsx` |
| `retail_ai_api` (`1.25 vCPU` cap) | **CPU `4.72%`**, RAM `605.1 MiB` | **CPU `0.88%`**, RAM `917.6 MiB` | CPU `2.11 – 22.49%`, RAM `944.8 MiB` | Worker nền backoff lũy tiến khi rỗi + đánh thức sự kiện `0 ms`; không tự tăng giới hạn CPU/RAM |
| `retail_ai_postgres` | **CPU `1.58%`**, RAM `91.41 MiB` | **CPU `0.01%`**, RAM `127.1 MiB` | CPU `0.16 – 1.46%`, RAM `147.6 MiB` | Chỉ mục `0060` + `ANALYZE` + giảm truy vấn thừa |
| `tp-9router` & `tp-prod-odoo` (dịch vụ cùng máy chủ) | Đang hoạt động bình thường | `tp-9router` CPU `0.00%` (`healthy`), `tp-prod-odoo` CPU `0.01%` (`healthy`) | Không bị tranh chấp tài nguyên | Laptop `http://localhost:20128/` (`9router`) trả `HTTP 200`, tuyệt đối không bị dừng/sửa |

---

## 6. KẾT QUẢ KIỂM THỬ TÍNH ĐÚNG, NGHIỆP VỤ & BẢO MẬT

1. **Storefront (`apps/storefront`)**:
   - `npm run test:unit`: **PASS** (`exit code 0`)
   - `npm run lint` & `npx tsc --noEmit`: **PASS** (`0` lỗi)
   - `npm run build` (Next.js 16.4.6 production): **PASS** (`exit code 0`)
2. **Retail & Website Admin (`apps/web`)**:
   - `node --test tests/unit/*.test.mjs`: **PASS** (`151/151` test đạt trong `1.16s`)
   - `eslint` & `tsc --noEmit`: **PASS** (`0` lỗi)
   - `next build` (Next.js 16.4.6 production): **PASS** (`47/47` route biên dịch thành công)
3. **Backend FastAPI & PostgreSQL (`services/api`)**:
   - `pytest` tích hợp trên PostgreSQL thật (`70/70` test đã chạy sau lần sửa cuối đều **PASS**, gồm: `test_performance_search_cache_and_isolation.py`, `test_ui_audit_phase_c_backend_fixes.py`, `test_storefront_catalog_search_and_admin.py`, `test_pricing_sale_customers_and_buy_now.py`, `test_enterprise_concurrency_and_reconciliation.py`, `test_m1_security_remediations.py`, `test_cskh_isolation_and_attachments.py`, `test_hanoi_maps_shipping_and_inventory.py`, `test_notification_badges_and_alerts.py`, `test_revenue_reset_preserve_catalog_stock.py`, `test_branch_rbac_isolation_v5.py`, `test_tenant_69_isolation_quotas_portability.py`, `test_dash_47_unit.py`, `test_deep_analytics_unit.py`).
   - Kiểm chứng `alembic downgrade 20261226_0059` → `alembic upgrade head` (`20261227_0060`): **PASS**.
4. **Kiểm chứng bất biến nghiệp vụ & bảo mật sau deploy trên `server-pc`**:
   - `/health/ready`: **`READY`** (`3.54 ms`, cả 4 thành phần `operational_db`, `schema_alignment`, `analytics_store`, `background_workers` đều `HEALTHY`).
   - Đối soát kho `reconcile_inventory.py`: **`ok = true`**, `4,833` SKUs, `601` SKUs xuất bản online, tổng tồn **`3,671,875` đơn vị**, **`0` sai lệch** phương trình sổ cái / giữ hàng / điều chuyển.
   - Bảo toàn trạng thái sau reset doanh thu: `commerce_orders = 0`, `sales_orders = 0`, Dashboard và Admin hiển thị đúng `0 ₫` (không đọc lại snapshot cũ để lấp màn hình).
   - Ảnh QR tĩnh MB Bank: SHA-256 **`aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`** khớp tuyệt đối.
   - Bảo vệ CSRF tại BFF khi gọi `POST` thiếu `Origin`: cả Retail BFF (`:13100`) và Storefront BFF (`:13200`) đều chặn đúng **`HTTP 403`**.
   - Guard xác thực `/dashboard` khi chưa đăng nhập: chuyển hướng an toàn về `/login` (`HTTP 200`).
   - Quét bảo mật mã nguồn & bằng chứng (`scripts/ops_security_scan.py`): **`PASSED`** (`0` secret findings, `0` AST findings trên `1,872` tệp).

---

## 7. CÁC GIỚI HẠN CÒN LẠI & HƯỚNG MỞ RỘNG TIẾP THEO

1. **Độ trễ mạng qua Cloudflare Tunnel & Dịch vụ bản đồ ngoài**:
   - Đường truyền HTTPS công khai qua Cloudflare Tunnel cộng thêm khoảng `75–180 ms` RTT mỗi vòng mạng so với Origin nội bộ (`2–30 ms`); khi tái tạo container `storefront`/`web`, kết nối keep-alive cũ của `cloudflared` có thể gặp `1` nhịp `502` ngắn trước khi tự nối lại sang container mới.
   - Lần gõ đầu tiên của một chuỗi địa chỉ hoàn toàn mới chưa có trong cache vẫn phụ thuộc tốc độ phản hồi của máy chủ Photon công cộng (`photon.komoot.io`, `~1.0s` cold; giảm còn `8.47 ms` ngay từ lần tra tiếp theo trong TTL).
2. **Hai endpoint tổng hợp sâu phía quản trị nội bộ**:
   - `GET /api/v1/advisor/overview` (`~2.1–3.5s`) và `GET /api/v1/inventory/balances?q=...` (`~1.9s` trên `29,226` dòng `stock_balances` kèm đối chiếu lô hạn dùng) vẫn tính toán trực tiếp trên toàn tập dòng vận hành; có thể giảm tiếp xuống `< 150 ms` ở giai đoạn sau bằng bảng tổng hợp đọc sẵn (materialized read-model) cập nhật theo sự kiện nhập/xuất kho.
3. **Request tuần tự giữa `AppShell` và `DashboardView`**:
   - Cơ chế in-flight GET coalescing đã gộp các request bắn đồng thời, nhưng trên `/dashboard` một số API nhẹ (`ai/status`, `tenant/context`) được `AppShell` gọi xong trước khi `DashboardView` mount `~120 ms` sau nên vẫn xuất hiện lần gọi thứ hai tuần tự; có thể bổ sung micro-cache `1–2 giây` phía client cho các endpoint trạng thái hệ thống chỉ đọc nếu muốn gộp cả hai pha mount.

---

## 8. THÔNG TIN RELEASE & QUY TRÌNH ROLLBACK AN TOÀN

- **Release đang chạy:** `20261218-perf-opt` (`C:\Deploy\retail-decision-ai\current-release.json`)
- ** Thư mục mã nguồn release trên `server-pc`:** `D:\RetailReleases\20261218-perf-opt\retail-decision-ai-source`
- **Bản sao lưu trước triển khai trên `server-pc`:**
  - Dump PostgreSQL (`pg_dump -Fc`, `3,121` mục TOC): `D:\RetailBackups\pre_20261218-perf-opt\retail_decision_ai.dump`
  - Cấu hình release & env trước triển khai: `D:\RetailBackups\pre_20261218-perf-opt\current-release.json`, `.env.deploy.local`, `compose.performance.override.yml`

### Các bước Rollback về `20261218-ui-polish` (nếu cần hoàn tác)
1. **Hạ bậc chỉ mục migration `0060` về `20261226_0059`** *(chỉ xóa 3 chỉ mục tìm kiếm/branch-listing mới, không ảnh hưởng bất kỳ bảng hay dữ liệu nào)*:
   ```powershell
   docker exec retail_ai_api python -m alembic downgrade 20261226_0059
   ```
2. **Chuyển lại 3 container ứng dụng về image `20261218-ui-polish`** *(giữ nguyên `retail_ai_postgres`, volumes, `tp-9router`, `TPONE`)*:
   ```powershell
   $env:DOCKER_CONFIG = "C:\Deploy\retail-decision-ai\.docker-deploy-cfg"
   docker compose -p infra --env-file "C:\Deploy\retail-decision-ai\.env.deploy.local" `
     -f "D:\RetailReleases\20261218-ui-polish\retail-decision-ai-source\infra\compose.deploy.yml" `
     -f "D:\RetailReleases\20261218-ui-polish\retail-decision-ai-source\infra\compose.release.override.yml" `
     -f "C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml" `
     up -d --no-deps --no-build api web storefront
   ```
3. **Khôi phục `current-release.json` và kiểm tra `/health/ready`**:
   ```powershell
   Copy-Item "D:\RetailBackups\pre_20261218-perf-opt\current-release.json" "C:\Deploy\retail-decision-ai\current-release.json" -Force
   curl.exe -s http://127.0.0.1:18100/health/ready
   ```

---

## 9. DANH MỤC TỆP BẰNG CHỨNG ĐÃ LƯU TRONG PHIÊN `PERF_OPT_20261218_A53C`

- Báo cáo tổng hợp: `docs/evidence/PERF_OPT_20261218_A53C/PERFORMANCE_OPTIMIZATION_REPORT.md`
- Baseline Core Web Vitals & Public URLs trước tối ưu: `docs/evidence/PERF_OPT_20261218_A53C/baseline/cwv_public_baseline.json`
- Core Web Vitals & Public URLs sau tối ưu: `docs/evidence/PERF_OPT_20261218_A53C/post_deploy/cwv_public_post.json`
- Đo đạc Origin, PostgreSQL `EXPLAIN (ANALYZE, BUFFERS)`, `docker stats` & Kiểm thử tải bậc thang sau tối ưu: `docs/evidence/PERF_OPT_20261218_A53C/post_deploy/server_origin_db_and_load_post.json`
- Đo đạc Origin cho các API xác thực Retail/Admin/Analytics/Maps & CSRF 403: `docs/evidence/PERF_OPT_20261218_A53C/post_deploy/origin_authenticated_endpoints_post.json`
- Đo đạc tương tác trực tiếp trên trình duyệt Antigravity (Storefront, Retail, Website Admin): `docs/evidence/PERF_OPT_20261218_A53C/post_deploy/browser_interactive_post.json`
