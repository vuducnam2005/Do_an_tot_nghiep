# Kiến Trúc Nền Tảng Bán Hàng Trực Tuyến & CSKH (Retail Decision AI)

> Tài liệu cập nhật ngày `2026-12-15`. Phản ánh đúng hiện trạng mã nguồn đã triển khai (`Modular Monolith` + 3 ứng dụng tách biệt dùng chung API `/api/v1`).

## 1. Phân Tách 3 Ứng Dụng

Hệ thống tách biệt rõ 3 bề mặt ứng dụng, cùng giao tiếp với một Backend FastAPI duy nhất (`/api/v1`) và một cơ sở dữ liệu PostgreSQL:

| Ứng dụng | Đường dẫn | Cổng local chuẩn | Đích máy chủ (`server-pc`) | Đối tượng & Phiên xác thực |
| --- | --- | --- | --- | --- |
| **Retail Ops & Analytics Web** | `apps/web` | `127.0.0.1:3000` | `https://retail.ducnamdev.site` (`127.0.0.1:13100`) | Nhân viên nội bộ (`auth_users` / `retail_decision_session`, `__Host-` trên HTTPS). Bao gồm `/website-admin` mở ở tab mới (`target="_blank" rel="noopener noreferrer"`). |
| **Storefront Thương Mại Điện Tử** | `apps/storefront` | `127.0.0.1:3100` | Nội bộ `127.0.0.1:13200` (DNS công khai `PENDING_USER_ACTION`) | Khách hàng công khai (`storefront_customer_accounts` / `storefront_customer_session`, `__Host-` trên HTTPS). |
| **Mobile App (Expo / React Native)** | `apps/mobile` | Preview web `127.0.0.1:19081` | Không chạy container trên server | Nhân viên nội bộ qua Bearer token trong `Expo SecureStore` (`AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY`), kiểm tra thu hồi phiên trực tiếp với server. |

## 2. Ranh Giới Cô Lập Cookie, Origin & BFF

- **Retail BFF (`apps/web/src/lib/auth/bff.ts`):** Chỉ đọc `retail_decision_session` / `__Host-retail_decision_session`. Chặn cookie khách hàng; kiểm tra `Origin` chặt theo `APP_ORIGIN` cho các phương thức thay đổi trạng thái; từ chối proxy mở SSRF qua allowlist cố định (`commerce/admin/*`, `cskh/staff/*`).
- **Storefront BFF (`apps/storefront/src/lib/bff.ts`):** Chỉ đọc `storefront_customer_session` / `__Host-storefront_customer_session`. Tuyệt đối không đọc cookie nhân viên; chỉ cho phép tiền tố `/api/v1/storefront/*`; kiểm tra `Origin` chặt theo `STOREFRONT_APP_ORIGIN`.
- **Route ảnh nhị phân chuyên biệt:**
  - `/api/storefront/payments/bank-transfer-qr` và `/api/v1/storefront/payments/bank-transfer-qr` trả PNG tĩnh kèm `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'none'`, `ETag` SHA-256.
  - `/api/storefront/media/{mediaId}/{variant}` phục vụ ảnh sản phẩm WebP nằm ngoài thư mục public.
- **Mobile Offline Cache (`apps/mobile/src/offline/cacheStore.ts`):** Phân vùng theo `branchScopeKey` để tránh rò rỉ dữ liệu giữa các chi nhánh khi đổi phạm vi truy cập; chặn lưu token/secret; yêu cầu kiểm tra online trước khi mở khóa sinh trắc học.

## 3. Quyền Sở Hữu Dữ Liệu & Phân Loại Nguồn

- **Operational DB (PostgreSQL):** Nguồn dữ liệu duy nhất cho tài khoản nhân viên (`auth_users`), tài khoản khách hàng (`storefront_customer_accounts`), sản phẩm gốc (`products`), tồn kho (`stock_balances`, `stock_ledger_entries`, `inventory_lots`), đơn online (`commerce_orders`, `commerce_stock_reservations`), chuyển khoản thủ công (`commerce_bank_transfer_requests`), cổng thanh toán (`commerce_payment_attempts`), hoàn trả/hoàn tiền (`commerce_return_requests`, `commerce_refunds`), kiểm toán bất biến (`central_audit_events`) và CSKH (`cskh_*`).
- **Không lộ dữ liệu nội bộ ra Storefront:** Mọi schema công khai (`/api/v1/storefront/catalog*`) tuyệt đối không trả `cost_price`, `avg_unit_cost`, `gross_profit`, `gross_margin`, hay thông tin nhà cung cấp.
- **Phân loại nguồn dữ liệu:** Toàn bộ dữ liệu vận hành hiện hành mang nhãn `DEMO_SYNTHETIC_DATA` (môi trường thanh toán cổng kiểm thử là `SANDBOX_TEST`). Không tự gán thành `REAL_DATA`. Giao diện người dùng cuối không hiển thị các từ khóa nội bộ như `demo`, `giả lập`, `synthetic`, `mock`, `tạm thời`, `đang phát triển`.

## 4. Kiến Trúc Thanh Toán Kép Theo Cấu Hình

`COMMERCE_PAYMENT_METHODS` (mặc định `BANK_TRANSFER_MANUAL`) cho phép bật/tắt phương thức thanh toán từ Backend mà không phải sửa quy trình đặt hàng:
- **`BANK_TRANSFER_MANUAL` (đang bật):** Sử dụng ảnh QR tĩnh VietQR MB Bank đã cắt gọn không nén (`services/api/app/modules/commerce/assets/mb-bank-transfer-qr.png`, SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`, BIN `970422`, STK `023620059999`, chủ tài khoản `VU DUC NAM`). File QR được đối chiếu SHA-256 fail-closed trước khi phục vụ.
- **`VNPAY` (bảo toàn đầy đủ):** PAY/IPN/QueryDr/Refund v2.1.0, tách riêng `sandbox` và `live`; chỉ mở khi có đủ biến môi trường và nằm trong `COMMERCE_PAYMENT_METHODS`.
- **`SEPAY` (khóa an toàn `SEPAY_ENABLED=false`):** Để dành ranh giới riêng khi có cấu hình chính thức.
