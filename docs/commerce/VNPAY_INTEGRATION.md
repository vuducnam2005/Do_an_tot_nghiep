# Tích Hợp Thanh Toán: Chuyển Khoản QR Thủ Công & VNPAY v2.1.0 (Bảo Toàn)

> Cập nhật `2026-12-15`.

## 1. Cấu Hình Bật/Tắt Bằng Biến Môi Trường (Không Cần Viết Lại Luồng Đặt Hàng)

```env
COMMERCE_PAYMENT_METHODS=BANK_TRANSFER_MANUAL
BANK_TRANSFER_MANUAL_ENABLED=true
BANK_TRANSFER_BANK_BIN=970422
BANK_TRANSFER_BANK_SHORT_NAME=MB
BANK_TRANSFER_BANK_NAME=Ngân hàng TMCP Quân Đội (MB)
BANK_TRANSFER_ACCOUNT_NUMBER=023620059999
BANK_TRANSFER_ACCOUNT_NAME=VU DUC NAM
SEPAY_ENABLED=false
```

Khi đã có thông tin merchant chính thức từ VNPAY, chỉ cần bổ sung `VNPAY_*` vào tệp môi trường bí mật phía Backend (tuyệt đối không đặt vào biến `NEXT_PUBLIC_*`) và thêm `VNPAY` vào `COMMERCE_PAYMENT_METHODS` (ví dụ `BANK_TRANSFER_MANUAL,VNPAY` hoặc `VNPAY`).

## 2. Phương Thức Đang Bật: `BANK_TRANSFER_MANUAL` (Ảnh QR MB Tĩnh)

- **Nguồn ảnh:** Cắt gọn không nén (pixel-exact crop `(156, 388, 1028, 1524)`) từ ảnh gốc do chủ dự án cung cấp, lưu trong repo tại `services/api/app/modules/commerce/assets/mb-bank-transfer-qr.png` (`872×1136` RGB PNG, `860,856` bytes, SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`).
- **Kết quả giải mã QR thực tế (Version 5, 49/49 cả 3 finder, `CRC-16/CCITT-FALSE = B6C5`):**
  - Payload: `00020101021138560010A0000007270126000697042201120236200599990208QRIBFTTA53037045802VN6304b6c5`
  - `Tag 01 = 11` (QR tĩnh), BIN `970422` (**Ngân hàng TMCP Quân Đội (MB)**), STK `023620059999`, dịch vụ `QRIBFTTA`, tiền tệ `704` (VND), quốc gia `VN`.
  - **Không chứa** `Tag 54` (số tiền cố định) và `Tag 62` (nội dung cố định) → an toàn dùng cho mọi đơn hàng VND; giao diện ghi rõ đây là QR cố định và không quảng cáo tự điền số tiền/mã đơn.
- **Kiểm soát fail-closed:** `resolve_bank_transfer_qr_asset()` từ chối phục vụ (`503`) nếu thiếu file, sai định dạng PNG, SHA-256 không khớp bản đã đối chiếu, hoặc `BANK_TRANSFER_BANK_BIN` / `BANK_TRANSFER_ACCOUNT_NUMBER` không khớp với mã QR.

## 3. Tích Hợp VNPAY v2.1.0 Được Bảo Toàn

- **Tách riêng Sandbox / Production:** `VNPAY_ENABLED` / `VNPAY_SANDBOX_*` tách biệt hoàn toàn với `VNPAY_LIVE_ENABLED` / `VNPAY_PROD_*`. Khi chưa cấu hình, endpoint tạo phiên trả `503 PAYMENT_PROVIDER_UNCONFIGURED` / `PAYMENT_METHOD_DISABLED`.
- **Chữ ký HMAC-SHA512:** Chuẩn `quote_plus` sắp xếp key tăng dần, không lưu khóa bí mật vào log/frontend/Git.
- **Return URL chỉ đọc:** `/api/v1/storefront/payments/vnpay/return-status` **tuyệt đối không** đánh dấu đơn đã thanh toán từ chuyển hướng trình duyệt.
- **IPN máy chủ (`/api/v1/commerce/payments/vnpay/{env}/ipn`):** Kiểm chữ ký (`97`), đối chiếu số tiền ×100 (`04`), chống replay (`02`), kiểm tra nghi ngờ gian lận (`07`), tách `DUPLICATE_PAID_EXCEPTION` / `LATE_PAID_CANCELLED_ORDER` / `LATE_PAYMENT_OUT_OF_STOCK`.
- **QueryDr & Refund:** `execute_querydr_for_attempt` kiểm tra riêng cả `vnp_ResponseCode` và `vnp_TransactionStatus`. `execute_commerce_refund` yêu cầu xác thực step-up, giới hạn trần số tiền còn lại, và **tuyệt đối không gọi API hoàn tiền VNPAY** cho đơn thanh toán qua `BANK_TRANSFER_MANUAL`.

## 4. Điểm Đợi Cấu Hình Ngoài (`PENDING_USER_ACTION`)

- Thông tin merchant `VNPAY_SANDBOX_*` / `VNPAY_PROD_*` (khi bật thanh toán tự động VNPAY).
- Thông tin tài khoản & webhook **SePay** (khi triển khai đối soát chuyển khoản tự động).
- Giao dịch sao kê ngân hàng thật đầu tiên chưa được đối soát trong môi trường production.
