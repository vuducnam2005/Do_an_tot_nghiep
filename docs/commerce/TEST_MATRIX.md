# Ma Trận Kiểm Thử Nền Tảng Bán Hàng Trực Tuyến, QR MB & CSKH

> Cập nhật `2026-12-15`. Chỉ ghi `PASS` cho những lệnh và kịch bản đã thực sự chạy và quan sát output.

## 1. Backend Pytest (PostgreSQL cô lập thật, migration `20261219_0052`)

| Nhóm kiểm thử | Lệnh / Tập tin | Kết quả | Trọng tâm đã kiểm chứng |
| --- | --- | :---: | --- |
| Chuyển khoản thủ công QR MB (`BANK_TRANSFER_MANUAL`) | `tests/commerce/test_bank_transfer_manual_qr.py` | **4/4 PASS** (`task-1431`) | Mặc định chỉ bật `BANK_TRANSFER_MANUAL`; SHA-256 ảnh QR tĩnh đúng `aff33a7e...`; fail-closed `503` khi sai file/sai STK; chặn khách B xem/báo chuyển đơn khách A (`404`); `"Tôi đã chuyển khoản"` giữ `PENDING`, không trừ kho, không kéo dài `reservation_expires_at`; chặn khách/`branch_staff`/QL chi nhánh khác (`401`/`403`); xác minh lặp `409`; trùng `bank_transaction_ref` `409`; thiếu tiền → `RECONCILIATION_REQUIRED`; hết hạn & tiền đến muộn → ngoại lệ đối soát, không mở đơn/trừ kho; chặn chuyển âm thầm từ VNPAY `PENDING` sang chuyển khoản thủ công (`409`); hoàn tiền thủ công không gọi VNPAY Refund API và cần `payout_reference` + step-up; `central_audit_events.event_domain == 'APPROVAL'`. |
| Giao thức VNPAY v2.1.0, IPN, QueryDr & hoàn tiền | `tests/commerce/test_vnpay_protocol_and_refunds.py`, `tests/test_vnpay_protocol.py`, `tests/test_vnpay_postgres.py` | **PASS** (`task-1419` — gộp 40/41; 1 lỗi mock `TestClient` ở `test_bank_transfer_manual_qr.py` đã sửa & pass `4/4` ở `task-1431` ⇒ **41/41 PASS**) | Return URL chỉ đọc; IPN sai chữ ký `97`, sai tiền `04`, replay `02`, hợp lệ `00`; QueryDr tách `ResponseCode` / `TransactionStatus`; hoàn tiền step-up + trần số tiền còn lại. |
| Giữ hàng, cạnh tranh tồn kho cuối & đồng bộ doanh thu | `tests/commerce/test_commerce_reservations_concurrency.py`, `tests/commerce/test_fulfillment_and_retail_sync.py` | **PASS** (trong bộ 41/41) | Tranh chấp sản phẩm cuối cùng (`409`); quá hạn giải phóng đúng 1 lần; điều chuyển `TRANSFER_PICKUP` giữ `NOT_PAYABLE_YET` tới khi khách chấp nhận lịch; mã nhận 8 ký tự dùng 1 lần, nhân viên không đọc được dạng rõ; `DELIVERY_FAILED` không tự hoàn kho; đồng bộ `sales_orders` đúng 1 lần. |
| Bảo mật M1 & Cô lập CSKH | `tests/commerce/test_m1_security_remediations.py`, `tests/commerce/test_cskh_isolation_and_attachments.py` | **PASS** (trong bộ 41/41) | Danh mục công khai không lộ `cost_price`/`gross_profit`/`supplier`; chặn mass assignment đăng ký (`422`); chặn QL chi nhánh sửa cấu hình toàn chuỗi/chi nhánh khác (`403`); ghi chú nội bộ CSKH không lộ cho khách; chặn SVG giả PNG (`415`). |
| Hồi quy cốt lõi (`auth`, `branch_rbac`, `tenant_69`, `mobile_54`, `audit_67`, `ops_39`) | `task-741`, `task-873`, `task-1005` | **PASS** (`53/53`, `15/15`, `5/5`) | Không hồi quy các phân hệ lõi. |
| Quét bảo mật tĩnh (`scripts/ops_security_scan.py`) | `python scripts/ops_security_scan.py` | **PASS** (`0` issues) | `1,447` tệp quét, `349` tệp Python AST, `0` secret, `dependency_pins_ok: true`, `staging_isolation_ok: true`. |

## 2. Frontend Unit, Typecheck, Lint & Build (chạy tuần tự `npm.cmd`)

| Ứng dụng | Unit | Typecheck | Lint | Build | Ghi chú |
| --- | :---: | :---: | :---: | :---: | --- |
| `apps/storefront` | **3/3 PASS** | **PASS** | **0 errors** (6 warnings `<img>`) | **PASS** | Tailwind CSS biên dịch `29,816` bytes (`task-1431`). |
| `apps/web` | **147/147 PASS** | **PASS** | **0 errors** (1 warning `<img>`) | **PASS** | Bao gồm `/website-admin` & proxy ảnh QR. |
| `apps/mobile` | **9/9 PASS** | **PASS** | — | Export web **PASS** (`task-1123`, `591 kB`) | Chưa kiểm thử thiết bị vật lý Android/iOS (`PENDING_USER_ACTION`). |

## 3. Diễn Tập Sao Lưu & Khôi Phục Cô Lập

- Lệnh scratch `drill_backup_restore.py` (`task-1086`, bundle `bk_20261215T092524Z_4e64bc`): **PASS** — `238` bảng xác minh, `12/12` hàng khôi phục khớp, phân vùng nhạy cảm mã hóa ngoài plaintext, `gold_duckdb_verified: true`, `model_checksums_verified: true`, `canonical_db_untouched: true`.

## 4. Kiểm Thử Trình Duyệt Thật Đa Ngữ Cảnh (Playwright Chromium — `task-1454`)

- Trạng thái: **PASS**, `pageErrors: []`.
- Đã kiểm tra SHA-256 ảnh QR MB (`aff33a7e...`, `860,856` bytes) giống hệt qua cả 3 tầng: FastAPI (`:8000`), Storefront BFF (`:3100`), Retail BFF (`:3000`).
- Ảnh QR render đúng tỷ lệ (`natW: 872, natH: 1136`, `renW: 266, renH: 346.53`), không méo, không cắt, hiển thị đúng `MB`, `VU DUC NAM`, `023620059999`, mã đơn và hướng dẫn chuẩn.
- Không tràn ngang tại `1440×900`, `768×900`, `375×812` (bao gồm trang QR điện thoại `storefront-qr-mobile.png`).
- Kiểm tra không còn từ cấm (`demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, `tạm thời`, `đang phát triển`) — đã phát hiện và sửa cụm `"tạm thời"` trong `cart_checkout_service.py:812`.
- Đã kiểm chứng nút `"Tôi đã chuyển khoản"` giữ `payment_status == PENDING`, `paid_amount_vnd == 0`; hàng đợi **Thanh toán & Hoàn tiền** hiển thị đơn `CUSTOMER_REPORTED`; QL chi nhánh khác bị chặn `403`; xác minh thành công hiện `"Đã xác nhận nhận tiền"` và mã nhận hàng; đánh giá 5 sao; CSKH ẩn ghi chú nội bộ; CSRF sai `Origin` → `403`; cô lập cookie giữa `:3000`/`:3100` → `401`; IDOR chuyển khoản → `404`.
- Đã kiểm tra trực quan toàn bộ 10 ảnh chụp màn hình bằng `read_file`.

## 5. Các Hạng Mục Chưa Kiểm Chứng (Trung Thực)

- Chưa có giao dịch sao kê ngân hàng MB thật được đối soát trong môi trường production.
- Chưa kết nối `VNPAY_*` / **SePay** production để chạy thử trực tiếp với cổng thật.
- Chưa kiểm thử `apps/mobile` trên thiết bị Android/iOS vật lý.
- Chưa mở DNS công khai cho `apps/storefront` (đang chạy nội bộ `127.0.0.1:13200` trên `server-pc`).
