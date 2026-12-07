# PRODUCTS-17-FIX — Sửa tương thích CSV sản phẩm và thêm nhập tồn kho hàng loạt

## Mục tiêu

Sửa lỗi phát hiện sau khi người dùng nhập bộ dữ liệu tổng hợp:

- `products_master.csv` có cột `list_price` nhưng hệ thống chỉ đọc `selling_price`, khiến 120 sản phẩm có `selling_price=NULL`.
- `inventory_snapshot.csv` chưa có luồng nhập CSV hàng loạt, khiến 120 dòng tồn kho được khởi tạo bằng 0.

Không được chuyển sang DECISIONS-18 cho tới khi task này đạt đầy đủ kiểm thử.

## Bối cảnh hiện tại

- PostgreSQL app đã có 120 sản phẩm mô phỏng, 14 danh mục, 120 dòng `inventory_items` nhưng tổng tồn kho bằng 0.
- Tất cả thuộc dữ liệu `DEMO_SYNTHETIC_DATA`; không có dữ liệu doanh nghiệp thật.
- Không được xóa database, không reset admin, không xóa lịch sử Sales.
- Web duy nhất `http://127.0.0.1:3000`.

## Yêu cầu sửa

### 1. Tương thích giá bán sản phẩm

- Parser phải chấp nhận cả `selling_price`, `list_price`, `unit_price`, `gia_ban` và chuẩn hóa về `selling_price`.
- Cập nhật file mẫu CSV và data dictionary để dùng tên canonical `selling_price`.
- Không dùng float; giữ Decimal/VND chính xác.
- Thêm test cho cả header `selling_price` và `list_price`.

### 2. Sửa an toàn dữ liệu đã nhập

- Không xóa 120 sản phẩm hiện có.
- Cho phép re-import idempotent cùng product_id trong cùng namespace nếu bản ghi hiện tại là `DEMO_SYNTHETIC_DATA` và chỉ thiếu `selling_price`/`reorder_point`; cập nhật có kiểm soát, ghi batch mới và audit.
- Nếu bản ghi đã là nguồn khác hoặc có giá trị khác đã xác nhận, trả conflict và không ghi đè.
- Không thay đổi `sales_order_items` lịch sử.
- Viết migration/service test cho repair path; không chạy sửa dữ liệu thật ngoài fixture nếu chưa có xác nhận.

### 3. Nhập tồn kho CSV hai bước

Thêm preview/confirm thật cho header:

```csv
snapshot_date,product_id,location,quantity_on_hand,reorder_level,unit,currency
```

- API `/api/v1/inventory/imports/preview`, `/api/v1/inventory/imports/{id}/commit` dưới BFF allowlist.
- UTF-8, giới hạn 2 MiB/10.000 dòng, Decimal/integer validation, VND, product_id phải tồn tại.
- All-or-nothing; conflict/duplicate không ghi một phần.
- Tạo hoặc cập nhật số tồn kho theo snapshot bằng transaction và audit `inventory_adjustments`.
- Không cho tồn kho âm.
- Có idempotency theo checksum + snapshot_date + location + product_id.
- RBAC: admin/manager được nhập; analyst/viewer chỉ xem.

### 4. Giao diện

- Trong tab `Danh mục sản phẩm`, sửa hướng dẫn/header để người dùng hiểu `Giá bán`.
- Trong tab `Tồn kho hiện tại`, thêm nút `Nhập tồn kho từ tệp` và wizard preview/confirm.
- Copy tiếng Việt đời thường, không hiển thị API/Backend/database/Parquet/migration/mã lỗi.
- Hiển thị rõ `Đã kiểm tra`, `Đã lưu`, `Đã cập nhật tồn kho`; không toast giả.
- Loading/empty/error/retry, responsive 1440/768/375.

## Kiểm thử bắt buộc

1. Unit/parser: `list_price` và `selling_price` đều cho cùng kết quả.
2. PostgreSQL schema cô lập: migration, repair missing price, conflict không overwrite, inventory import all-or-nothing, duplicate retry, negative stock, RBAC.
3. Kiểm tra app DB sau fixture: 120 sản phẩm, `selling_price` không null, tồn kho khớp `inventory_snapshot.csv`, audit adjustments đúng.
4. Browser thật tại 3000: nhập corrected product file, preview/confirm inventory CSV, xem danh sách và chi tiết tồn kho, test quyền viewer/manager, 3 viewport.
5. Chạy sau lần sửa cuối:

```powershell
.\scripts\check.ps1 -EnvFile .env.auth.local
```

Không tự import lại vào DB app ngoài luồng có kiểm soát. Không gắn `REAL_DATA`. Không commit/push/deploy.

## Definition of Done

- 120 sản phẩm có giá bán đúng từ file tổng hợp.
- `inventory_snapshot.csv` nhập được qua UI, tồn kho không còn toàn 0 và khớp expected results.
- Sales history, admin và protected data không đổi.
- Full gate và browser E2E đạt.
- Chỉ sau khi handover task này ghi `READY_FOR_REVIEW` mới được gửi DECISIONS-18.

Sau mỗi mốc cập nhật `docs/orchestration/progress/PRODUCTS-17-FIX.md`, cuối cùng bàn giao `docs/orchestration/handovers/PRODUCTS-17-FIX.md` và `docs/orchestration/evidence/PRODUCTS_17_FIX_RESULTS.json`.
