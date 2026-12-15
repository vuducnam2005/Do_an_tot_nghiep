# Mô Hình Đe Dọa (Threat Model) — Hệ Sinh Thái Retail, Storefront, Mobile & VNPAY

> Cập nhật M0 (2026-12-15) dựa trên khảo sát mã nguồn thực tế (`services/api`, `apps/web`, `apps/mobile`, `infra`, `scripts`) và con trỏ triển khai thực tế trên `server-pc` (`20261215-fa88f6a4` Web / `20261215-525af821` API, Alembic `20261217_0049`). Tài liệu phân biệt rõ hiện trạng mã nguồn, cấu hình cục bộ và môi trường triển khai; không tuyên bố "bảo mật tuyệt đối".

---

## 1. Kiểm Kê Kiến Trúc & Ranh Giới Tin Cậy (Inventory)

### 1.1. Ứng dụng & Điểm Vào Công Khai / Nội Bộ

| Thành phần | Công nghệ & Phiên bản | Local Dev | Docker trên `server-pc` | Truy cập Công khai | Miền Danh Tính / Cookie |
| --- | --- | --- | --- | --- | --- |
| **Retail Web + `/website-admin`** (`apps/web`) | Next.js `16.4.6` (`cacheComponents: true`), React `19.3.0`, Tailwind `4.3.3` | `127.0.0.1:3000` | `127.0.0.1:13100:3000` (`retail_ai_web`) | `https://retail.ducnamdev.site` qua Cloudflare named tunnel `retail` | Phiên nhân viên nội bộ (`__Host-retail_decision_session` HTTPS / `retail_decision_session` HTTP loopback) |
| **Storefront Công khai** (`apps/storefront`, xây mới M1–M2) | Next.js `16.4.6`, React `19.3.0`, Tailwind `4.3.3` | `127.0.0.1:3100` | `127.0.0.1:13200:3000` (`retail_ai_storefront`) | Nội bộ/staging; chờ người dùng chốt tên miền (ví dụ `shop.reatail.vn`) | Phiên khách hàng riêng (`__Host-storefront_customer_session` HTTPS / `storefront_customer_session` HTTP loopback) |
| **Mobile App** (`apps/mobile`) | Expo `54.0.38`, React Native `0.81.5`, TypeScript `strict` | Preview `127.0.0.1:19081` | Artifact export riêng | Không expose web công khai | `Authorization: Bearer` lưu `expo-secure-store` (native) / RAM bay hơi (web preview) |
| **Backend API** (`services/api`) | Python `3.12`, FastAPI `0.115.6`, SQLAlchemy `2.0.36`, Alembic | `127.0.0.1:8000` | `127.0.0.1:18100:8000` (`retail_ai_api`) | **Nội bộ** (trừ callback webhook hẹp `/api/v1/payments/vnpay/{env}/ipn` khi được expose) | `/api/v1/*` tách hẳn `AuthUser` vs `StorefrontCustomerAccount` |
| **PostgreSQL** | PostgreSQL `17-alpine` (Docker) / `18` (native dev) | `127.0.0.1:5433` | `127.0.0.1:5440:5432` (`retail_ai_postgres`) | **Không mở Internet** | Chỉ nội bộ `infra_retail_net` / loopback |
| **9router AI Gateway** | External host process / `tp-9router` | `127.0.0.1:20128` | `tp-9router` (bảo toàn tuyệt đối) | Nội bộ | Backend-only secret key |

### 1.2. Dữ Liệu, Worker & Lưu Trữ Bền Vững

- **Cơ sở dữ liệu hiện hành (`20261217_0049`):** `163` bảng ORM thuộc `31` module FastAPI + AI/ML (`auth_users`, `auth_sessions`, `tenants`, `tenant_workspaces`, `org_locations`, `user_location_memberships`, `products`, `product_categories`, `product_variants`, `product_price_lists`, `stock_balances`, `stock_ledger_entries`, `inventory_lots`, `sales_orders`, `operational_sale_orders`, `customer_profiles`, `customer_pii_identities`, `sales_customer_returns`, `marketing_campaigns`, `marketing_coupons`, `msg_*`, `mobile_*`, `branch_*`).
- **Mở rộng Commerce & CSKH (`20261218_0050`, additive):** 29 bảng mới gồm `storefront_customer_*`, `commerce_*`, `cskh_*` có `tenant_id` + `source_namespace` + ràng buộc `CheckConstraint` nghiêm ngặt.
- **Workers nền:** `SalesImportWorker`, `PlatformJobWorker`, và mới `CommerceOutboxWorker` (xử lý hết hạn reservation, đối soát/chậm IPN, quá hạn nhận hàng, đồng bộ `SalesOrder`/`SaleLineCostSnapshot`/`CustomerOrderLink`/`MarketingOrderAttribution` bền vững qua bảng outbox PostgreSQL có `FOR UPDATE SKIP LOCKED` + lease token).
- **Lưu trữ tệp ngoài thư mục public:** `/app/data/messaging` (chat nội bộ), `/app/data/commerce` (ảnh sản phẩm & nội dung đã tái mã hóa Pillow), `/app/data/cskh` (tệp đính kèm CSKH kiểm quyền động ở từng yêu cầu tải).
- **Phân biệt mã nguồn vs môi trường thực tế (`server-pc`):** DB production `student_retail_v2_1` hiện có `41.136` đơn hàng, `126.465` dòng chi tiết, `120` sản phẩm, `1` tài khoản `admin` hoạt động, `0` `stock_balances`, `0` `inventory_lots`, và chưa có credentials VNPAY merchant/DNS storefront công khai (`PENDING_USER_ACTION`).

---

## 2. Chủ Thể (Principals) & Tài Sản Cần Bảo Vệ (Assets)

### 2.1. Chủ Thể

1. **Khách vô danh (Anonymous Visitor):** Chỉ được đọc catalog/cửa hàng/chính sách đã xuất bản công khai (`is_published_online = true`, `Product.status = 'ACTIVE'`). Không có quyền đọc giá vốn, margin, nhà cung cấp, tồn nội bộ chi tiết ngoài trạng thái phục vụ, đơn hàng, PII hay chat.
2. **Khách hàng đã đăng nhập A / B (`StorefrontCustomerAccount`):** Miền danh tính riêng biệt, tuyệt đối không cấp `viewer`/`branch_staff` hay dòng trong `auth_users`. Chỉ đọc/ghi giỏ, địa chỉ, đơn, yêu cầu hủy/trả, đánh giá đủ điều kiện và hội thoại CSKH của chính mình.
3. **Nhân viên cửa hàng A (`branch_staff`):** Chỉ thuộc `UserLocationMembership` chi nhánh A; không có `finance:view_cost`, không có quyền phê duyệt hoàn tiền hay sửa catalog toàn chuỗi, không thấy đơn/CSKH chi nhánh B.
4. **Quản lý cửa hàng A / B (`branch_manager`, `SCOPED manager`) & Quản lý 0 chi nhánh:** Chỉ thao tác listing/đơn/CSKH/đề xuất trong phạm vi chi nhánh được giao. Khi 0 chi nhánh được gán: **từ chối mặc định**, tuyệt đối không fallback toàn chuỗi.
5. **Chủ doanh nghiệp / Điều phối toàn chuỗi (`admin`, `ALL_LOCATIONS manager`):** Quản trị toàn chuỗi catalog, xuất bản nội dung, đối soát thanh toán, hoàn tiền có step-up, và xem toàn bộ kênh CSKH (gồm hàng đợi chung `location_id IS NULL`). **Không** tự mở quyền đọc hội thoại `DIRECT` nội bộ mà mình không phải thành viên.
6. **Cổng thanh toán (VNPAY Server-to-Server IPN / QueryDr / Refund):** Xác thực bằng chữ ký `HMAC-SHA512` với `vnp_HashSecret`, kiểm tra `vnp_TmnCode`, `vnp_TxnRef`, `vnp_Amount` (`× 100`), `vnp_ResponseCode` + `vnp_TransactionStatus`, không dùng cookie khách.
7. **Background Workers:** Thực thi idempotent bằng `SELECT ... FOR UPDATE SKIP LOCKED`, fencing lease token, không tự đặt trạng thái `PAID` khi thiếu xác nhận provider.

### 2.2. Tài Sản Quan Trọng

| Tài sản | Yêu cầu bảo mật cốt lõi | Rủi ro chính |
| --- | --- | --- |
| **Đơn hàng, Giá, Khuyến mãi, Phí giao** | Tính toán 100% tại server, lưu snapshot bất biến | Sửa giá/chi nhánh/giảm giá/số lượng âm từ trình duyệt, double-click checkout, mass assignment |
| **Tồn kho & Reservation** | Khóa hàng xác định `(location_id, product_id)` chống deadlock & oversell | Hai khách + POS tranh món cuối; race giữa worker hết hạn và IPN thanh toán muộn; trừ/cộng kép |
| **Thanh toán & Hoàn tiền (VNPAY)** | Chỉ webhook/QueryDr chữ ký hợp lệ mới đặt `PAID`; không lưu PAN/CVV; tách `REFUND_APPROVED` vs provider `REFUNDED` | Giả Return URL, sai chữ ký, replay IPN, amount mismatch, nhiều attempt cùng `PAID`, hoàn quá số tiền đã trả |
| **Dữ liệu tài chính (`cost_price`, `gross_profit`, `margin`)** | Khóa bởi `finance:view_cost` ở Backend (REST, AI tools, Excel chia sẻ, thẻ CSKH) | Rò rỉ qua `/metrics/query`, `/dashboard/summary`, AI tool, tệp Excel chia sẻ qua chat |
| **PII Khách hàng (SĐT, email, địa chỉ, mã nhận)** | Mã hóa trường PII, tách quyền xem, che log/push preview | IDOR đơn/địa chỉ, brute-force mã nhận hàng 1 lần, lộ PII trong push preview hoặc URL |
| **Hội thoại nội bộ `DIRECT` vs CSKH** | ACL tách biệt hoàn toàn, `STAFF_INTERNAL_NOTE` cấm lộ sang khách | Rò rỉ ghi chú nội bộ, nhân viên đổi chi nhánh còn giữ quyền SSE/download nhóm cũ |
| **Tệp đính kèm & Ảnh sản phẩm** | Magic bytes, Pillow `<= 25MP`, xóa EXIF, lưu ngoài public, kiểm quyền tải từng lần | SVG/HTML XSS, chunked upload OOM, path traversal, PDF inline trên origin chính |
| **Khóa bí mật & Phiên đăng nhập** | `__Host-` cookie (HTTPS), tách cookie Retail vs Storefront, không baked vào Docker image/bundle | Subdomain cookie tossing, `.env` lọt qua `COPY infra`, khóa bị in ra log |

---

## 3. Sơ Đồ Ranh Giới Tin Cậy (Trust Boundaries)

```mermaid
flowchart LR
    Anon["Khách vô danh / Khách A, B"] -->|HTTPS + Storefront Cookie| SF["apps/storefront\nBFF Allowlist hẹp\n:3100 / :13200"]
    Staff["Admin / BM A,B / Staff A"] -->|HTTPS + Retail Cookie| WEB["apps/web\nRetail + /website-admin\n:3000 / :13100"]
    Mob["apps/mobile\nBearer + SecureStore"] -->|TLS + Device Revocation| API["services/api (FastAPI)\nModular Monolith /api/v1\n:8000 / :18100"]
    VNP["VNPAY Gateway\n(IPN HMAC-SHA512)"] -->|Public hẹp /ipn| API
    SF -->|Internal HTTP| API
    WEB -->|Internal HTTP + SSE| API
    API --> PG[("PostgreSQL\nOLTP + Outbox + ACL")]
    API --> FS[("Private Volumes\nmessaging / commerce / cskh")]
    API -->|QueryDr / Refund HTTPS| VNP
    API --> WK["Workers\nSalesImport / PlatformJob / CommerceOutbox"]
    WK --> PG
    WK --> LH["DuckDB + Parquet\nBronze -> Silver -> Gold"]
```

---

## 4. Quy Trình Cập Nhật & Giới Hạn

- Mọi phát hiện thực tế từ M0 được theo dõi chi tiết tại [COMMERCE_FINDINGS.md](COMMERCE_FINDINGS.md).
- Các yêu cầu ngoài phạm vi mã nguồn (tên miền Storefront chính thức, credentials VNPAY sandbox/production, SMTP/SMS OTP, antivirus ngoài, thiết bị iOS/Android vật lý) được theo dõi minh bạch ở trạng thái `PENDING_USER_ACTION` / `NOT_RUN`.
