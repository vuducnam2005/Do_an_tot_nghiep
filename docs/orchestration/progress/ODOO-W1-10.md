# ODOO-W1-10: một cách tính "bán được" cho mọi nơi

- **Ngày:** 2026-12-23 (Asia/Ho_Chi_Minh)
- **Phạm vi:** INV-04 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W1-10 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** `DEPLOYED_AND_PUBLIC_VERIFIED`, chưa commit, chưa `git push`
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Không tạo giao dịch nào trên máy chủ thật.

## 1. Quy tắc

**Bán được = tồn − đã giữ − hết hạn − cách ly.** Hàng còn bán được tới hết ngày ghi trên hạn dùng, tính theo ngày Việt Nam. Hàng không có lô hoặc lô không có hạn thì bán được bình thường.

Cho bán trong ngày hết hạn đã được người dùng xác nhận ngày 2026-12-23 (mục 42 của [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md)). Muốn bán online khắt khe hơn thì đặt "HSD tối thiểu (ngày)" cho sản phẩm ở Quản trị website; đặt 1 là ngừng bán online trong ngày cuối. Mức này không ảnh hưởng bán tại quầy.

## 2. Lỗi đã sửa

| Nơi | Trước đây |
| --- | --- |
| Quầy (danh sách, báo giá, lúc xác nhận), giỏ hàng, cửa hàng trực tuyến, quản trị website | Lô hết hạn hôm nay bị tính là 0, trong khi màn kho và phiếu chuyển vẫn cho bán, cho chuyển |
| Lúc giữ hàng cho đơn online | Lấy ngày theo UTC: từ 0 đến 7 giờ sáng Việt Nam vẫn là hôm qua |
| Gợi ý bán kèm, mô phỏng và tối ưu nhập hàng, trang Đề xuất | Tính cả hàng hết hạn và hàng cách ly là bán được |
| Gợi ý chi nhánh dư hàng để chuyển (trang Đề xuất) | Có thể chỉ tới chi nhánh chỉ còn hàng hết hạn |
| "Tồn khả dụng", "Hết hàng", "Sắp hết" ở Tổng quan; hàng sắp thiếu ở trang quản lý chi nhánh | Không trừ hàng hết hạn và cách ly, nên khác số ở màn kho |

## 3. Cách sửa

- Một công thức: `LotStock.sellable` trong `inventory/lot_flow.py`. Một nơi đọc lô: `lot_stock_map`, dùng ngày Việt Nam.
- Đã gỡ ba cách tính riêng: `compute_sellable_qty_from_balance_and_lots`, `_load_non_sellable_lot_qty_map` và `_sellable` của bổ sung hàng.
- Thẻ kho ở Tổng quan hiện số bán được so với ngưỡng, và ghi thêm "Trong kho X, bán được Y" khi hai số khác nhau.

Không có migration. API thêm một trường `sellable_quantity` cho mặt hàng tồn thấp ở Tổng quan. Trả nhà cung cấp vẫn cho xuất hàng hết hạn, vì đó là cách xử lý hàng này.

## 4. File

- API: `inventory/lot_flow.py`, `inventory/service.py`, `inventory/schemas.py`, `commerce/reservation_service.py`, `sales/operational_service.py`, `products/repository.py`, `replenishment/service.py`, `recommendations/repository.py`, `product_recommender/service.py`, `simulation/engine.py`, `advisor/service.py`, `organization/branch_ops_service.py`
- Web: `components/dashboard/inventory-operations-card.tsx`, `types/inventory.ts`
- Test: `tests/commerce/test_sellable_everywhere.py` (mới, 29 ca), `tests/commerce/test_lot_traceability.py`

## 5. Kiểm thử

**API:** 780/795 test đạt; 15 test trượt đều đã có từ trước gói này. Các bước đã chạy:

1. Lượt đầy đủ (794 test) có 30 test trượt: 15 lỗi cũ, 13 do gói này, 2 do máy quá tải.
2. 13 lỗi mới cùng một nguyên nhân: một biến ngày bị bỏ nhầm khiến quản lý **không xác nhận được đơn ghi lùi ngày** (`sales/operational_service.py`). Đã sửa trước khi triển khai.
3. Sau lần sửa cuối, chạy lại khoảng 500 test của bán hàng, kho, thương mại, sản phẩm, phân tích, tài chính, khách hàng và các phần liên quan: chỉ còn các lỗi cũ. Không chạy lại lượt đầy đủ lần hai.
4. Test bộ dữ liệu mẫu chạy riêng: đạt.

**Test nghiệm thu** `test_sellable_everywhere.py` so các màn hình trên cùng dữ liệu, ở ba mốc: hiện tại, 00:30 và 23:30 giờ Việt Nam. Mã cũ trượt 17/29 ca; mã mới đạt 29/29.

**Web:** kiểm tra kiểu và lint của file đã sửa đạt, dựng bản chạy được. Unit test 168/169; test trượt `validateProductFormValues` đã có từ trước.

**Trình duyệt, dữ liệu cô lập** (13 trong kho, bán được 5): màn kho, Tổng quan và quầy đều hiện 5. Thẻ kho ở Tổng quan không tràn ngang ở 1366 px và 390 px.

**Trên bản sao dữ liệu máy chủ** (28.998 lô thử: hết hạn hôm qua, hết hạn hôm nay, còn 30 ngày, cách ly). Số đúng là 3.217.017, tính riêng bằng SQL:

| Nơi | Bản cũ | Bản mới |
| --- | --- | --- |
| Màn kho | 3.217.017 | 3.217.017 |
| Quầy | 2.913.668, lệch 9.666 dòng | 3.217.017 |
| Online | 2.913.668, lệch 9.666 dòng | 3.217.017 |
| Gợi ý bán kèm | 3.671.875, lệch 4.621 sản phẩm | 3.217.017 |
| Trang Đề xuất | 3.671.875, lệch 4.621 sản phẩm | 3.217.017 |
| "Tồn khả dụng" ở Tổng quan | 3.671.875 | 3.217.017 |
| "Sắp hết" ở Tổng quan | 0, màn kho 1 | 1 |

Bán thử trên bản sao: sản phẩm có 264 đơn vị bán được thì bán hết 264, bị từ chối khi bán thêm 1, và ghi lùi ngày vẫn chạy.

Danh sách ở quầy tải nhanh hơn: khoảng 1,5 giây xuống 0,7 giây khi có nhiều lô.

## 6. Triển khai

- **Địa chỉ:** `https://retail.ducnamdev.site`, thay API và web, bản `20261223-odoo-w1-10`. Cửa hàng trực tuyến giữ bản cũ vì chỉ đổi phần API.
- **Sao lưu:** `D:\RetailBackups\pre_20261223-odoo-w1-10\retail_decision_ai.dump`, khớp mã băm, khôi phục thử được. Bản sao dùng để thử đã xóa.
- **Dữ liệu trước và sau không đổi:** 4.500 đơn, 20.806 dòng, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, 32.578 dòng sổ kho.
- **Trên máy chủ thật, chỉ đọc:** màn kho, Tổng quan và quầy cùng ra 3.671.875 bán được, 228 hết hàng, 0 sắp hết (quầy chỉ so số bán được). Chưa đăng nhập bị 401. Sáu trang quản trị chưa đăng nhập đều về `/login`, không lỗi trang. Danh mục của cửa hàng trả 200.
- **Chưa kiểm tra:** các màn sau đăng nhập bằng trình duyệt trên máy chủ thật.
- **Sức khỏe:** không có lỗi 5xx, nhật ký không có khóa bí mật, không dịch vụ nào khác bị khởi động lại, 9router vẫn chạy, VNPAY vẫn tắt.

### Quay lui

Không có migration, không cần khôi phục dữ liệu. Lệnh này đưa API về `20261223-odoo-w1-09b` và web về `20261223-odoo-w1-08`:

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261223-odoo-w1-09b\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261223-odoo-w1-09b\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`.

## 7. Còn lại

- Cảnh báo hết hàng ở trang Đề xuất, trong Thông báo và điểm sức khỏe chi nhánh vẫn xét theo **tồn**, vì câu chữ ở đó nói về tồn. Mặt hàng chỉ còn hàng hết hạn chưa hiện là "hết hàng" ở ba nơi này; Bổ sung hàng, Cố vấn, màn kho và Tổng quan thì có.
- Danh mục trực tuyến được nhớ tạm tối đa 60 giây, nên ngay sau nửa đêm có thể còn hiện số cũ. Lúc đặt hàng luôn kiểm tra lại số mới.
- Máy chủ hiện chưa có lô nào, nên số đang hiển thị không đổi sau khi triển khai.

**Tiếp theo: W1-11** (INV-08: đơn online dùng chung hàm tạo phiếu chuyển để có cùng kiểm tra quyền).
