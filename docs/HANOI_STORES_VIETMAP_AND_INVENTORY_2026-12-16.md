# Quy Hoạch 5 Cơ Sở Hà Nội, Tích Hợp VietMap v4, Phí Giao Hàng & Đồng Nhất Tồn Kho – Danh Mục 300 SKU (`2026-12-16`)

> Tài liệu kỹ thuật, nghiệp vụ và đối soát triển khai bản phát hành **`20261216-hanoi-vietmap-300sku`** trên `server-pc` (`https://retail.ducnamdev.site` & `https://shop.ducnamdev.site`).

## 1. Quy Hoạch 5 Cơ Sở Hà Nội & Lưu Trữ Chi Nhánh Cũ

### 1.1. Danh sách 5 cơ sở đang hoạt động (`student_retail_v2_1`)

| Mã cơ sở | Public ID | Tên hiển thị | Địa chỉ cấu hình | Nguồn lựa chọn | Tọa độ & trạng thái xác minh VietMap |
| --- | --- | --- | --- | --- | --- |
| `HN01` | `loc_a6b22ac68a443ebf` | Cơ sở Phố Xốm | Số 1 Phố Xốm, Phường Phú Lương, Hà Nội | Người dùng yêu cầu | `lat=null, lng=null` · `PENDING_VIETMAP_VERIFICATION` |
| `HN02` | `loc_c445aa724ccd9f3d` | Cơ sở Trần Duy Hưng | Số 19 Trần Duy Hưng, Hà Nội | Người dùng yêu cầu | `lat=null, lng=null` · `PENDING_VIETMAP_VERIFICATION` |
| `HN03` | `loc_5d3a3052f52ce189` | Cơ sở Huỳnh Thúc Kháng | Số 1 Huỳnh Thúc Kháng, Hà Nội | Người dùng yêu cầu | `lat=null, lng=null` · `PENDING_VIETMAP_VERIFICATION` |
| `HN04` | `loc_fd315bae22e09ce2` | Cơ sở Cầu Giấy | Số 100 Cầu Giấy, Hà Nội | **Đề xuất cấu hình dự án** (`is_project_configured_proposal=true`) | `lat=null, lng=null` · `PENDING_VIETMAP_VERIFICATION` |
| `HN05` | `loc_9737dee39ddfc097` | Cơ sở Minh Khai | Số 458 Minh Khai, Hà Nội | **Đề xuất cấu hình dự án** (`is_project_configured_proposal=true`) | `lat=null, lng=null` · `PENDING_VIETMAP_VERIFICATION` |

- **Trung thực về tọa độ:** Hiện `server-pc` chưa có khóa `DEPLOY_VIETMAP_SERVICES_API_KEY` / `DEPLOY_VIETMAP_TILEMAP_API_KEY`, nên hệ thống **không tự bịa tọa độ**, không gán tâm quận/tâm Hà Nội và không tự ép quận/phường. Khi khóa VietMap được nạp vào `C:\Deploy\retail-decision-ai\.env.deploy.local`, có thể xác minh đồng loạt qua `setup_hanoi_stores.py --apply --verify-vietmap` hoặc từng cơ sở ngay trong `/website-admin`.
- **Không tự tạo số điện thoại/ảnh cửa hàng thật:** Giờ phục vụ (`07:30–21:30`, chốt đơn `19:30`, bán kính tối đa `25 km`) được kế thừa đồng nhất từ cấu hình cửa hàng hiện hành.

### 1.2. Xử lý an toàn 2 chi nhánh cũ (`Cửa hàng An Bình`, `Cửa hàng Bình Minh`)

- Kiểm kê trước chuyển đổi: `0` đơn hàng mở (`open_commerce_orders_count = 0`), `0` giỏ hàng mở (`commerce_carts_count = 0`), `0` phân công quản lý chi nhánh riêng (`user_memberships_count = 0`), tồn trước chuyển đổi: `Cửa hàng An Bình = 873` (`120` dòng sổ), `Cửa hàng Bình Minh = 855` (`120` dòng sổ), `Kho trung tâm = 2,311`, tổng sở hữu toàn chuỗi = **`4,039`** đơn vị.
- **Không xóa vật lý, không đổi tên/địa chỉ đè lịch sử:** Cả hai chi nhánh được chuyển sang `status = 'ARCHIVED'`, tắt bán trực tuyến (`is_online_enabled = false`, `accepting_new_orders = false`, `pickup_enabled = false`, `delivery_enabled = false`), tắt toàn bộ niêm yết chi nhánh (`is_listed = false`), hủy báo giá mở nếu có, giữ nguyên 100% lịch sử đơn hàng & `stock_ledger_entries`.
- **Bảo toàn tồn kho chính xác `4,039 → 4,039` qua 7 phiếu điều chuyển `StockTransfer` hợp lệ (`dispatch` + `receive`):**
  1. `CK-20261216-475800` (`trf_286f775223434de5c48e`): `Cửa hàng An Bình → Kho trung tâm` (`873` đơn vị)
  2. `CK-20261216-2ABD33` (`trf_ad8d2baa9d1ed8a59bc3`): `Cửa hàng Bình Minh → Kho trung tâm` (`855` đơn vị)
  3. `CK-20261216-0F0BD5` (`trf_4a83f1dcd10293183852`): `Kho trung tâm → Cơ sở Phố Xốm (HN01)` (`661` đơn vị)
  4. `CK-20261216-084753` (`trf_735011271b2fcf6400ce`): `Kho trung tâm → Cơ sở Trần Duy Hưng (HN02)` (`636` đơn vị)
  5. `CK-20261216-01B67C` (`trf_e7de13603da7261357c4`): `Kho trung tâm → Cơ sở Huỳnh Thúc Kháng (HN03)` (`616` đơn vị)
  6. `CK-20261216-BB120C` (`trf_8fc0bbca61b3c5023ac4`): `Kho trung tâm → Cơ sở Cầu Giấy (HN04)` (`594` đơn vị)
  7. `CK-20261216-B35D98` (`trf_6e1c25523ef75bc5984b`): `Kho trung tâm → Cơ sở Minh Khai (HN05)` (`568` đơn vị)
- Chạy lại `setup_hanoi_stores.py --apply` lần thứ 2 xác nhận idempotent (`transfers_executed = []`, `stock_conserved_exactly = true`).

## 2. Kiến Trúc Tích Hợp VietMap v4 & Chính Sách Phí Giao Hàng

- **Lược đồ CSDL (Alembic `20261222_0055`, `EXPECTED_ALEMBIC_HEAD = "20261222_0055"`):**
  - Mở rộng `org_locations`: `normalized_address`, `latitude`, `longitude`, `vietmap_ref_id`, `geo_verification_status`, `geo_verification_source`, `geo_verified_at`, `geo_verified_by_user_id`, `is_project_configured_proposal`, kèm ràng buộc tọa độ hợp lệ.
  - Mở rộng `commerce_store_configs`: `service_radius_km`.
  - Bổ sung bảng `commerce_shipping_policies` (chính sách có phiên bản, khởi tạo `v1`: `distance_basis = 'GEODESIC_HAVERSINE_M'`, `free_radius_m = 5000`, `step_distance_m = 1000`, `fee_per_step_vnd = 5000`, `max_delivery_distance_m = 25000`, `quote_ttl_seconds = 900`).
  - Bổ sung bảng `commerce_shipping_quotes` (báo giá giao hàng có thời hạn gắn `customer_id`, `location_id`, `address_id`, `policy_id`, `distance_m`, `chargeable_extra_km`, `shipping_fee_vnd`, `expires_at`, `status`).
  - Mở rộng `commerce_orders`: `shipping_quote_id` (`FK`), `shipping_policy_version`, `shipping_distance_m`, `shipping_distance_basis`, `shipping_chargeable_extra_km`, `shipping_destination_lat`, `shipping_destination_lng`.
- **Công thức tính phí phía Backend (`services/api/app/modules/commerce/shipping_service.py`):**
  - Nhận tại cửa hàng (`PICKUP_IN_STOCK`, `PICKUP_TRANSFER`, `PREORDER_PICKUP`): luôn **`0 ₫`**.
  - Giao hàng tận nơi (`DELIVERY`): tính khoảng cách địa lý Haversine theo mét nguyên (`distance_m`):
    - Nếu `distance_m <= 5000`: `shipping_fee_vnd = 0`.
    - Nếu `distance_m > 5000`: `extra_km = (distance_m - 5000 + 999) // 1000` (chia nguyên làm tròn lên, không sai số dấu phẩy động) → `shipping_fee_vnd = extra_km * 5000`.
    - Ví dụ kiểm chứng bắt buộc trong `pytest`: `0 m → 0đ`, `4.999 m → 0đ`, `5.000 m → 0đ`, `5.001 m → 5.000đ`, `6.000 m → 5.000đ`, `6.001 m → 10.000đ`, `7.000 m → 10.000đ`, `10.000 m → 25.000đ`, `10.200 m → 30.000đ`.
  - Quãng đường di chuyển đường bộ (`GET /api/v1/storefront/maps/route`) hiển thị tách bạch với nhãn *"Quãng đường di chuyển"*, không trộn với khoảng cách địa lý dùng tính phí.
- **Bảo vệ toàn vẹn checkout & QR thanh toán:**
  - `PlaceOrderRequest` có `extra="forbid"`, từ chối (`422`) mọi nỗ lực gửi kèm `shipping_fee_vnd`, `distance_m` hay `total_payable_vnd` từ trình duyệt.
  - Tổng tiền thanh toán (`total_payable_vnd = subtotal - discount + tax + shipping_fee_vnd`) do Backend chốt nguyên tử cùng giữ hàng, chỉ cộng phí giao đúng 1 lần; đơn đã chốt không thay đổi khi admin ban hành chính sách v2.
  - Thanh toán `BANK_TRANSFER_MANUAL` giữ nguyên ảnh QR tĩnh MB Bank (`SHA-256: aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`, STK `023620059999`, `VU DUC NAM`), hiển thị rõ tổng tiền đã gồm phí giao, nút sao chép từ Backend và cảnh báo mã QR cố định không tự điền số tiền. Luồng `VNPAY` v2.1.0 giữ nguyên nền tảng.
- **Tách khóa & fail-closed VietMap:**
  - `VIETMAP_SERVICES_API_KEY`: chỉ dùng tại Backend FastAPI (`autocomplete`, `place`, `reverse`, `route`), không bao giờ đưa vào `NEXT_PUBLIC_*`, Git hay log.
  - `VIETMAP_TILEMAP_API_KEY`: khóa trình duyệt riêng giới hạn tên miền cho `MapLibre GL` vector tiles.
  - Khi thiếu khóa hoặc VietMap trả lỗi/timeout/vượt hạn mức: không tạo marker giả, không trả phí `0 ₫` dự phòng cho giao hàng, cho phép thử lại hoặc chọn nhận tại quầy (`0 ₫`).

## 3. Sơ Đồ Nguồn Dữ Liệu Tồn Kho Dùng Chung & Quy Tắc Nghiệp Vụ

```mermaid
flowchart LR
    CAT["products + product_categories<br/>(1 danh mục gốc dùng chung)"]
    PROF["commerce_product_profiles +<br/>commerce_product_media +<br/>commerce_branch_listings<br/>(Hồ sơ mở bán, ảnh, trạng thái bán)"]
    LED["stock_ledger_entries<br/>(Sổ kho bất biến append-only)"]
    BAL["stock_balances<br/>(Nguồn tồn kho chuẩn duy nhất:<br/>on_hand, reserved, in_transit)"]
    RES["commerce_stock_reservations<br/>(Giữ hàng có thời hạn cho đơn online)"]
    RET["Retail Web / Admin<br/>(Nhập, Bán POS, Điều chuyển, Kiểm kê)"]
    SF["Storefront Khách Hàng<br/>(Tồn khả dụng = on_hand - reserved)"]

    CAT --> PROF
    CAT --> BAL
    RET -->|"Chứng từ hợp lệ trong 1 transaction"| LED
    LED -->|"on_hand = opening + SUM(delta)"| BAL
    SF -->|"Đặt đơn: SELECT ... FOR UPDATE"| RES
    RES -->|"Đồng bộ reserved_quantity"| BAL
    BAL -->|"Chỉ đọc cùng nguồn chuẩn + invalidate cache"| SF
    BAL -->|"Tổng sở hữu = on_hand + outbound_in_transit"| RET
```

- **Chặn nhập tồn trực tiếp sau cutover:** `create_product` trả `422 USE_STOCK_DOCUMENT_FOR_INITIAL_STOCK` nếu `initial_stock > 0` sau khi đã áp dụng `StockCutoverRun`; modal tạo sản phẩm khóa tồn ban đầu ở `0`.
- **Nhập hàng / Điều chỉnh:** chỉ tăng tồn khi chứng từ hợp lệ ghi sổ (`GoodsReceipt`, `StockAdjustmentDoc`) với `idempotency_key` chống ghi trùng.
- **Bán hàng & Giữ hàng:** đặt đơn online tạo `CommerceStockReservation` khóa dòng bằng `FOR UPDATE` (giảm tồn khả dụng, không trừ `on_hand`); chỉ xuất `SALE_ISSUE` đúng **1 lần** khi xác nhận thanh toán/hoàn tất (`stock_deducted = true`), hủy đơn trước xuất giải phóng giữ hàng, hoàn tiền không tự nhập kho cho đến khi kiểm hàng trả về.
- **Điều chuyển (`StockTransfer`):** xuất chuyển trừ `on_hand` kho nguồn và cộng `outbound_in_transit` / `inbound_in_transit` đích → tổng sở hữu toàn chuỗi (`on_hand + outbound_in_transit`) giữ nguyên tuyệt đối kể cả khi nhận một phần (`PARTIALLY_RECEIVED`).

## 4. Mở Rộng Danh Mục 300 SKU & Kết Quả Đối Soát Production

| Chỉ số (`student_retail_v2_1`) | Trước triển khai | Sau triển khai | Thay đổi |
| --- | ---: | ---: | ---: |
| Tổng mã sản phẩm gốc (`products`) | `120` | `306` | `+186` (tạo mới ở tồn `0`) |
| Mã sản phẩm đang hoạt động (`ACTIVE`) | `114` | `300` | `+186` |
| Mã sản phẩm ngừng hoạt động (`INACTIVE`) | `6` | `6` | `0` (bảo toàn) |
| Sản phẩm hoạt động xuất bản online | `80` | `280` | `+200` (`34` SKU cũ + `166` SKU mới) |
| Sản phẩm hoạt động nội bộ Retail | `34` | `20` | `-14` |
| Sản phẩm có ảnh WebP SHA-256 đã xác minh | `80` | `300` | `+220` (`300/300` SHA-256 duy nhất) |
| Danh mục hàng hóa | `10` | `12` | `+2` (`Trà và cà phê`, `Thực phẩm khô`) |
| Cơ sở bán lẻ đang hoạt động | `2` (cũ) | `5` (`HN01..HN05`) | `+3` (2 cơ sở cũ `ARCHIVED`) |
| Kho trung tâm đang hoạt động | `1` | `1` | `0` (`KHO_TRUNG_TÂM`) |
| Tổng tồn kho sở hữu toàn hệ thống | `4,039` | `17,572` | `+13,533` (chỉ qua `12` `StockAdjustmentDoc` định mức dự án `DEMO_SYNTHETIC_DATA` cho 186 SKU mới) |

- **Phân bổ tồn kho sau đối soát (`reconcile_inventory.py`, `"ok": true`):**
  - `HN01 Cơ sở Phố Xốm`: `2,469` | `HN02 Cơ sở Trần Duy Hưng`: `2,345` | `HN03 Cơ sở Huỳnh Thúc Kháng`: `2,416` | `HN04 Cơ sở Cầu Giấy`: `2,329` | `HN05 Cơ sở Minh Khai`: `2,299` | `KHO_TRUNG_TÂM`: `5,714` | `Cửa hàng An Bình (ARCHIVED)`: `0` | `Cửa hàng Bình Minh (ARCHIVED)`: `0`.
  - **7 bất biến đối soát:** `ledger_equation_mismatches = 0`, `transit_symmetric = true`, `negative_or_overreserved = 0`, `reservation_mismatches = 0`, `duplicate_sales_issue = 0`, `order_deduct_mismatches = 0`, `orphan_published_inactive_skus = 0`, `archived_or_nonstore_listed = 0`, `published_missing_verified_media = 0`.

## 5. Kích Hoạt Khóa VietMap Trên `server-pc` (Khi Có Khóa Chính Thức)

Không gửi khóa bí mật vào hội thoại hay Git. Thực hiện trực tiếp trên `server-pc`:

1. Mở `C:\Deploy\retail-decision-ai\.env.deploy.local` và bổ sung hai khóa riêng biệt:
   - `DEPLOY_VIETMAP_SERVICES_API_KEY=<khóa dịch vụ Backend VietMap v4>`
   - `DEPLOY_VIETMAP_TILEMAP_API_KEY=<khóa bản đồ trình duyệt có giới hạn domain https://shop.ducnamdev.site và https://retail.ducnamdev.site>`
2. Tải lại container `api` bằng chuỗi compose hiện hành (giữ nguyên `compose.performance.override.yml` cuối chuỗi):
   ```powershell
   docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
     -f D:\RetailReleases\20261216-hanoi-vietmap-300sku\retail-decision-ai-source\infra\compose.deploy.yml `
     -f D:\RetailReleases\20261216-hanoi-vietmap-300sku\retail-decision-ai-source\infra\compose.release.override.yml `
     -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
     up -d --no-deps --no-build --force-recreate api
   ```
3. Xác minh tọa độ chính xác cho 5 cơ sở `HN01..HN05` qua `/website-admin` (nút **"Xác minh qua VietMap"** trên từng cơ sở) hoặc chạy `setup_hanoi_stores.py --apply --verify-vietmap`.

---

## 6. Cập Nhật Chuyển Đổi Sang OpenFreeMap + OpenStreetMap + OSRM Miễn Phí 100% (`2026-12-16` — Release `20261216-open-maps-final`, Alembic `20261223_0056`)

Theo yêu cầu trực tiếp của người dùng, hệ thống đã **loại bỏ hoàn toàn VietMap** (xóa `vietmap_service.py`, `vietmap-canvas.tsx`, `vietmap-address-picker.tsx`, `vietmap-errors.ts`, `vietmap-preview.tsx`, các biến `VIETMAP_*` và mọi copy VietMap khỏi giao diện) và thay bằng nền tảng bản đồ mở **miễn phí 100%, không cần API key**:

- **Nền bản đồ vector:** OpenFreeMap (`https://tiles.openfreemap.org/styles/liberty`, hiển thị qua `maplibre-gl` kèm Web Worker tự lưu trữ tại `/vendor/maplibre-gl-worker.mjs`, CSP `worker-src 'self' blob:` không cần `unsafe-eval`).
- **Tìm địa chỉ & định vị ngược:** OpenStreetMap (**Photon** `https://photon.komoot.io/api/` ưu tiên + **Nominatim** `https://nominatim.openstreetmap.org` dự phòng có bộ điều tiết `1,05s` & cache LRU) kết hợp **chọn/kéo ghim trực tiếp trên bản đồ** tại `/stores`, `/checkout`, `/account` và `/website-admin`.
- **Chỉ đường đường bộ:** **OSRM** (`https://router.project-osrm.org/route/v1/driving/...`), hiển thị riêng dưới nhãn *"Quãng đường di chuyển"* và tuyệt đối không trộn với khoảng cách địa lý Haversine dùng tính phí giao hàng (`0 ₫ ≤ 5.000 m`, `+5.000 ₫/km` làm tròn lên cho phần vượt, nhận tại quầy luôn `0 ₫`).
- **Migration additive (`20261223_0056_open_maps_geo_statuses.py`):** mở rộng constraint `geo_verification_status` chấp nhận `VERIFIED`, `PENDING_VERIFICATION`, `GPS_PINNED`, `PIN_ADJUSTED` (giữ nguyên cột `vietmap_ref_id` để không phá lược đồ lịch sử, lưu định danh đối tượng OSM dạng `osm:W:<id>`).

### Bảng 5 cơ sở Hà Nội đã xác minh tọa độ OpenStreetMap trên production

| Mã | Tên hiển thị | Địa chỉ chuẩn hóa | Nguồn lựa chọn | Tọa độ OSM (`lat, lng`) | Mã đối tượng OSM | Trạng thái |
| --- | --- | --- | --- | --- | --- | --- |
| `HN01` | Cơ sở Phố Xốm | Số 1 Phố Xốm, Phường Phú Lương, Hà Nội | Người dùng yêu cầu | `20.9471435, 105.7585877` | `osm:W:973215954` | `VERIFIED` |
| `HN02` | Cơ sở Trần Duy Hưng | Số 19 Trần Duy Hưng, Phường Yên Hòa, Hà Nội | Người dùng yêu cầu | `21.0142044, 105.8041532` | `osm:W:600619943` | `VERIFIED` |
| `HN03` | Cơ sở Huỳnh Thúc Kháng | Số 1 Huỳnh Thúc Kháng, Phường Láng, Hà Nội | Người dùng yêu cầu | `21.0168007, 105.8145716` | `osm:W:601455441` | `VERIFIED` |
| `HN04` | Cơ sở Cầu Giấy | Số 100 Đường Cầu Giấy, Phường Cầu Giấy, Hà Nội | Đề xuất cấu hình dự án (`proposal=true`) | `21.0311079, 105.8001931` | `osm:W:1325575768` | `VERIFIED` |
| `HN05` | Cơ sở Minh Khai | Số 458 Phố Minh Khai, Phường Vĩnh Tuy, Hà Nội | Đề xuất cấu hình dự án (`proposal=true`) | `20.9974621, 105.8677105` | `osm:W:685980639` | `VERIFIED` |

- Đối soát tồn kho sau cập nhật (`reconcile_inventory.py`): **`ok = true`**, `0` vi phạm, bảo toàn chính xác `17,572` đơn vị tồn sở hữu (`300` SKU hoạt động, `280` xuất bản online, `5` cơ sở `ACTIVE`, `2` cơ sở cũ `ARCHIVED`).
- Kiểm chứng trực tiếp trên `https://shop.ducnamdev.site` và `https://retail.ducnamdev.site`: **`40/40 PASS`** (`0` lỗi Console trên cả 2 miền, `15` OpenFreeMap tile/style `200`, `16` gợi ý OSM cho `"Hồ Hoàn Kiếm, Hà Nội"`, lộ trình OSRM `5.9 km (~8 phút)` tách riêng với khoảng cách tính phí `3.8 km`, phí giao `HN01 Phố Xốm` `13.3 km` = `45.000 ₫` cộng vào tổng `124.500 ₫`, cơ sở gần `≤ 5 km` = `0 ₫` / `79.500 ₫`).
