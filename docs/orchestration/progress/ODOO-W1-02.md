# ODOO-W1-02: định giá đúng theo sản phẩm, biến thể, đơn vị bán và quy cách

- **Ngày:** 2026-12-22 (Asia/Saigon)
- **Phạm vi:** PR-01 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md) và phần hệ số nguyên của RISK-04. Mục W1-02 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Nguồn quy tắc:** Odoo Community 20.0, đối chiếu trong [ODOO_REFERENCE_MAP.md](../../audits/ODOO_REFERENCE_MAP.md). Không cài Odoo, không chép mã, không dùng giao diện Odoo.
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`.

## 1. Lỗi đã sửa

Ví dụ dùng khi kiểm tra: cà phê 120.000 ₫/gói, thùng 24 gói 2.700.000 ₫, có bảng giá toàn chuỗi 110.000 ₫/gói.

| Trước | Sau |
| --- | --- |
| Bán một thùng 24 gói tại quầy ra **110.000 ₫**, kho trừ 24 gói | **2.700.000 ₫**, kho trừ 24 gói |
| Quầy đọc bảng giá, cửa hàng trực tuyến không đọc, nên hai kênh có thể khác giá | Một hàm tính giá duy nhất cho mọi kênh |
| Quy cách chưa có giá vẫn bán được bằng giá đơn vị gốc | Báo "chưa có giá bán", không thêm được vào giỏ và không lưu được đơn |
| Hệ số lẻ (ví dụ 2,5) bị làm tròn ở đơn online | Bị từ chối, không làm tròn |
| Khai "1 gói = 24 gói" vẫn lưu được | Bị từ chối, lỗi hiện cạnh ô nhập |
| Giá đổi sau khi báo giá thì đơn lặng lẽ lưu tổng mới | Đơn bị giữ lại, hiện giá cũ và mới, người dùng phải xác nhận lại |
| Dòng đơn online không ghi quy cách và nguồn giá | Ghi lại lúc đặt; đổi giá hoặc đổi tên sau này không làm đơn cũ thay đổi |
| Thẻ sản phẩm ghi giá đơn vị gốc dù chỉ bán theo quy cách | "Từ 690.000 ₫ / lốc" |
| Lốc và thùng hiện ảnh một chai | "Chưa có ảnh đúng quy cách" nếu ảnh trùng hoàn toàn với ảnh đơn vị lẻ |
| Giỏ hàng, đơn và hóa đơn ghi mã SP của đơn vị gốc cho mọi quy cách | Ghi mã SP riêng của quy cách |
| Danh sách sản phẩm hiện giá khai báo, khác giá sẽ thu khi có bảng giá | Hiện giá đang áp dụng |

## 2. Quy tắc tính giá

Hàm duy nhất: `PriceBook.resolve` trong `services/api/app/modules/products/pricing.py`. Quầy, giỏ hàng, báo giá, đặt hàng, danh mục, khuyến mãi và phí giao đều gọi hàm này.

Thứ tự ưu tiên **giữ nguyên như trước**, dòng đầu tiên có giá sẽ được dùng:

1. Bảng giá của chi nhánh.
2. Bảng giá của kênh.
3. Bảng giá toàn chuỗi.
4. Giá riêng của quy cách.
5. Giá của sản phẩm.

Dòng giá không ghi quy cách là giá của **một đơn vị gốc**. Nó chỉ áp cho biến thể khi biến thể đó cũng là một đơn vị gốc, ví dụ "Rang đậm, 1 gói". Lốc hoặc thùng thiếu giá thì trả trạng thái thiếu giá. Hệ thống không nhân hệ số để đoán giá.

### Đối chiếu với Odoo

| Quy tắc Odoo | Cách áp dụng |
| --- | --- |
| [`_is_applicable_for`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_pricelist_item.py#L509-L511): quy tắc giá có thể giới hạn theo đơn vị | Áp dụng: giá đơn vị gốc không áp cho lốc, thùng |
| [`_compute_price`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_pricelist_item.py#L569): đổi giá cố định sang đơn vị đang bán | **Không áp dụng.** Lốc và thùng ở đây có giá riêng, nên nhân hệ số là đoán giá |
| [`_order`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_pricelist_item.py#L12): phạm vi hẹp trước | Thứ tự hiện có đã theo hướng này, giữ nguyên |
| [`_compute_quantity`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/uom/models/uom_uom.py#L142-L172): đổi số lượng, mặc định làm tròn lên | **Không áp dụng phần làm tròn.** Hệ số phải là số nguyên |

## 3. Thay đổi API

Đường dẫn giữ nguyên, trường mới đều là bổ sung.

| Mã lỗi 409 | Ý nghĩa |
| --- | --- |
| `PRICE_NOT_SET` | Quy cách chưa có giá bán |
| `INVALID_PACK_CONFIG` | Hệ số quy đổi đã lưu không phải số nguyên |
| `PRICE_CHANGED` | Tổng tiền khác số người dùng đã xem |

- Tổng đã xem được gửi qua `expected_total_vnd` (online) và `expected_grand_total_amount` (quầy). Hai trường này không bắt buộc ở API; giao diện web luôn gửi.
- Số lượng quy đổi của một quy cách không sửa được sau khi quy cách đã có bảng giá hoặc đã phát sinh đơn. Khi đó cần tạo quy cách mới.
- Giá theo số lượng tối thiểu chưa được hỗ trợ; API từ chối trường này, như trước.

## 4. Migration

`20261230_0063_order_item_pack_and_price_snapshot.py`, nối sau `20261229_0062`, thêm sáu cột tùy chọn vào `commerce_order_items`: mã, tên quy cách, mô tả đóng gói, đơn vị gốc, nguồn giá và tên bảng giá.

Đơn cũ để trống các cột này. Không điền lại vì không có căn cứ về thời điểm bán.

## 5. File đã tạo hoặc sửa

- **Backend** (`services/api/app/modules/`)
  - Mới: `products/pricing.py`, `commerce/pack_photos.py`.
  - Sửa: `products/` (`repository`, `schemas`, `router`, `service`), `sales/` (`operational_service`, `operational_schemas`, `repository`), `commerce/` (`cart_checkout_service`, `catalog_service`, `pricing_engine`, `promotion_service`, `shipping_service`, `public_router`, `schemas`, `models`), `purchasing/service.py`, `marketing/service.py`, `ops/telemetry.py`.
- **Quản trị** (`apps/web/src/`): `components/products/` (danh sách, chi tiết, biểu mẫu, hàm phụ), `components/sales/` (bán tại quầy, chi tiết đơn, hóa đơn, danh sách, hàm phụ), `types/products.ts`, `types/sales.ts`.
- **Cửa hàng** (`apps/storefront/src/`): trang sản phẩm, giỏ hàng, thanh toán, hai trang đơn hàng, thẻ sản phẩm, ô tìm nhanh, dòng sản phẩm trong đơn, `lib/api.ts`, `lib/pack-spec.ts`.
- **Test:** `services/api/tests/commerce/test_pack_pricing.py` (mới), thêm một test unit ở mỗi trang web.

Hai test cũ được sửa:

| Test | Lý do |
| --- | --- |
| `test_storefront_homepage_feed_promotions_skus_and_cms_banners` | Sản phẩm này chỉ mua được theo "Lốc 6 chai". Test cũ chờ giá một chai (5.000 ₫); nay thẻ ghi giá lốc: 28.000 ₫, giảm 10% còn 25.200 ₫ |
| `test_ui_audit_phase_c_backend_fixes.py` | Chỉ cập nhật mã phiên bản cơ sở dữ liệu |

## 6. Kết quả kiểm thử

Backend chạy trên PostgreSQL 18 cô lập, mỗi test một schema riêng, sau lần sửa mã cuối cùng.

| Kiểm tra | Kết quả |
| --- | --- |
| Test mới trên mã cũ (trước khi sửa) | 24 trượt, 7 đạt |
| `test_pack_pricing.py` sau khi sửa (thêm 3 test) | 34/34 đạt |
| **Toàn bộ backend** | 594 test: 579 đạt, 15 trượt |
| `apps/web`: lint, typecheck, build | Đạt (0 lỗi, 7 cảnh báo có sẵn) |
| `apps/web`: test unit | 161 đạt, 1 trượt |
| `apps/storefront`: lint, typecheck, build, test unit | Đạt (0 lỗi, 16 cảnh báo có sẵn), 28/28 |
| Trình duyệt, dữ liệu cô lập, máy tính và điện thoại | Đạt, không có lỗi JavaScript, không tràn ngang |
| Migration trên bản sao dữ liệu máy chủ: lên, xuống, lên | Đạt; 20.806 dòng đơn cũ không đổi (so bằng mã băm) |

**15 test backend trượt đã có từ trước.** Chúng trượt với cùng lý do trên mã trước W1-02. Phần lớn là lỗi phân quyền chi nhánh, API bất thường trả 503 thay vì 401/403, và hai test hạ migration rất cũ.

Hai test khác trượt khi chạy cả bộ song song nhưng đạt khi chạy riêng, nên được tính là đạt: `test_ops_39_alembic_0038…` và `test_postgres_integration_suite_fails_loudly…` (hết 30 giây chờ). `test_synthetic_commerce_dataset.py` không thu thập được chung với cả bộ nên chạy riêng, đạt.

Test unit web trượt là `validateProductFormValues rejects invalid product IDs…`, đã trượt từ W1-01.

Các bước đã chạy trên trình duyệt: chọn quy cách, thêm giỏ, thanh toán, đổi giá giữa chừng rồi xác nhận lại, đặt đơn; bán tại quầy, quy cách thiếu giá, đổi giá, chốt đơn, in hóa đơn; biểu mẫu sản phẩm và quy cách; trang báo cáo.

### Ảnh trước và sau

Dữ liệu cô lập, cùng một sản phẩm.

- [Bán một thùng tại quầy](../evidence/odoo_w1_02/quay-ban.jpg)
- [Chọn sản phẩm tại quầy](../evidence/odoo_w1_02/chon-san-pham.jpg)
- [Danh sách sản phẩm quản trị](../evidence/odoo_w1_02/danh-sach-san-pham.jpg)
- [Danh sách trên cửa hàng](../evidence/odoo_w1_02/danh-sach-cua-hang.jpg)
- [Chi tiết sản phẩm trên cửa hàng](../evidence/odoo_w1_02/chi-tiet-san-pham.jpg)
- [Giỏ hàng](../evidence/odoo_w1_02/gio-hang.jpg)

## 7. Triển khai

**Đã triển khai ngày 2026-12-22** lên `https://retail.ducnamdev.site` và `https://shop.ducnamdev.site`, bản phát hành `20261222-odoo-w1-02`, cơ sở dữ liệu ở `20261230_0063`.

- **Đối chiếu trước khi đưa lên:** bản đang chạy khác cây làm việc đúng 42 file, tất cả thuộc gói này.
- **Sao lưu:** `D:\RetailBackups\pre_20261222-odoo-w1-02\retail_decision_ai.dump` trên máy chủ (7,68 MB). Đã khớp mã băm và khôi phục thử thành công vào cơ sở dữ liệu tạm.
- **Dữ liệu trước và sau:** 4.500 đơn, 20.806 dòng, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, tổng giá khai báo không đổi.
- **Giá công khai trước và sau:** 608/608 sản phẩm giữ nguyên giá, khuyến mãi, tồn và ảnh. Trong API đang chạy, 4.833/4.833 sản phẩm ra đúng giá khai báo, không sản phẩm nào thiếu giá.
- **Sau phát hành:** ba dịch vụ khỏe; `/login` 200; `/dashboard`, `/products`, `/sales`, `/reports` chưa đăng nhập đều về `/login`; API quản trị và giỏ hàng chưa đăng nhập trả 401; 11 lượt mở trang không có lỗi; nhật ký ba dịch vụ không có lỗi.
- **Dịch vụ khác:** không dịch vụ nào bị khởi động lại, gồm cơ sở dữ liệu, tunnel và 9router.
- **Chưa kiểm tra trên máy chủ:** các màn sau đăng nhập (quyền từng vai trò, bán tại quầy, giỏ hàng, thanh toán). Chúng đã được kiểm tra trên dữ liệu cô lập; trên máy chủ cần tài khoản thật và sẽ tạo đơn thật.

Máy chủ hiện chưa có biến thể và bảng giá nào; lốc và thùng là các sản phẩm riêng có giá riêng. Vì vậy lỗi bán thùng theo giá gói **chưa từng gây sai đơn trên máy chủ**. Bản này chặn lỗi trước khi hai tính năng đó được dùng.

### Quay lui

Hạ migration **trước**, vì bản cũ không biết phiên bản `0063`. Bước này xóa sáu cột mới, nên thông tin quy cách và nguồn giá của các đơn online đặt sau khi triển khai sẽ mất. Giá, số lượng và tiền của đơn không bị ảnh hưởng.

```powershell
docker exec retail_ai_api python -m alembic downgrade 20261229_0062
```

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261222-odoo-w1-01\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261222-odoo-w1-01\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web storefront
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`.

## 8. Giới hạn và việc còn lại

- **Ảnh:** 4.225 sản phẩm lốc hoặc thùng chưa mở bán đang dùng chung ảnh với đơn vị lẻ, nên trang quản trị sẽ hiện "Chưa có ảnh đúng quy cách". Không ảnh nào bị xóa; cần bổ sung ảnh đúng. 608 sản phẩm đang bán online có ảnh riêng.
- **Tổng số lượng:** Tổng quan, Cố vấn, Hỗ trợ quyết định, Báo cáo và trang kho vẫn cộng số lượng của các đơn vị khác nhau. Lần này chỉ sửa ở `/products` và `/sales`.
- **Quầy:** mỗi đơn chỉ có một quy cách cho một sản phẩm, do ràng buộc sẵn có trong cơ sở dữ liệu. Muốn bán cả thùng và gói lẻ thì lập hai đơn.
- **Giá riêng theo chi nhánh từ đề xuất đã duyệt** (`branch_price_overrides`) được lưu nhưng chưa kênh nào đọc. Chưa có tài liệu quy định thứ tự ưu tiên nên chưa nối vào; hiện bảng này trống.
- **Kết thúc hoặc thay giá đang mở** (W2-05) và **đổi đơn vị gốc khi còn tồn** (W2-06) chưa làm.
- Tệp Excel và CSV danh mục xuất giá khai báo của sản phẩm để nhập lại được, không phải giá theo bảng giá.
