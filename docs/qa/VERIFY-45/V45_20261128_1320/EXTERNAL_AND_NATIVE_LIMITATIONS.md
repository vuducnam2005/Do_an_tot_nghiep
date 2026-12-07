# Giới Hạn Dịch Vụ Ngoài, Phần Cứng Di Động & Dữ Liệu Doanh Nghiệp (`VERIFY-45`)

- **Run ID:** `V45_20261128_1320`
- **Nguyên tắc trung thực:** Mọi hạng mục dưới đây **CHƯA được xác thực kết nối trực tuyến với nhà cung cấp ngoài hoặc phần cứng vật lý** trong đợt kiểm chứng `VERIFY-45`. Mã nguồn và cơ sở dữ liệu đã được kiểm chứng ở mức **hợp đồng cục bộ / mô phỏng có ký xác thực (`SIMULATED_LOCAL`) / chặn an toàn (`fail-closed`)**, tuyệt đối không quy đổi thành `LIVE_PROVIDER_VERIFIED`.

---

## 1. Phân loại trạng thái giới hạn

| Mã phân loại | Ý nghĩa |
|---|---|
| `PENDING_ENTERPRISE_REAL_DATA` | Chưa có tập dữ liệu giao dịch thực tế do doanh nghiệp bàn giao và xác nhận quy tắc kế toán/KPI chính thức. |
| `NOT_RUN_PHYSICAL_DEVICE` | Chưa thực thi trên thiết bị điện thoại vật lý iOS / Android hoặc trình giả lập phần cứng di động. |
| `CODE_TESTED_EXTERNAL_UNCONFIGURED` | Đã kiểm chứng mã nguồn, lược đồ CSDL, `CheckConstraint` và phản hồi chặn `503`/`409`/`403` khi chưa cấu hình khóa/hạ tầng ngoài. |
| `SIMULATED_LOCAL` | Đã kiểm chứng thuật toán ký số `HMAC-SHA256`, chống phát lại (`replay`) và đối soát trạng thái bằng gói tin thử nghiệm nội bộ, không phát sinh giao dịch thật ra ngoài. |

---

## 2. Danh mục chi tiết các hạng mục ngoài phạm vi xác thực trực tuyến

### 2.1. Nguồn dữ liệu doanh nghiệp thật & Phê duyệt nghiệp vụ (`PENDING_ENTERPRISE_REAL_DATA`)
- **Hiện trạng:** Dữ liệu vận hành và phân tích hiện tại thuộc phân loại `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`: `41.136` đơn / `126.465` dòng / `4.618.756.400` VND; `default_retail`: `1.800` đơn).
- **Giới hạn:** Toàn bộ giả định về VAT, quy ước hoàn trả, kỳ đối soát công nợ, ánh xạ kênh bán sang cửa hàng vật lý (`0,0%` trên tập lịch sử) và định nghĩa lợi nhuận gộp vẫn cần doanh nghiệp xác nhận theo [UNCONFIRMED_REQUIREMENTS.md](../../../UNCONFIRMED_REQUIREMENTS.md).

### 2.2. Phần cứng di động iOS / Android & Tính năng gốc hệ điều hành (`NOT_RUN_PHYSICAL_DEVICE`)
- **Hiện trạng đã kiểm chứng:** `apps/mobile` (Expo SDK `54.0.38`, React Native `0.81.5`) đạt `8/8` unit tests, `0` lỗi TypeScript, xuất thành công gói Web (`271` modules) và gói Android Metro Hermes bytecode (`728` modules, `2,12 MB` `.hbc`).
- **Chưa kiểm chứng vật lý:** Máy trạm Windows hiện tại không cài `adb` / Android Emulator và không có macOS / Xcode Simulator, nên chưa kiểm thử trực tiếp:
  - Chuỗi khóa phần cứng `expo-secure-store` (`Keychain` iOS / `Keystore` Android).
  - Xác thực sinh trắc học phần cứng `expo-local-authentication` (`Face ID` / `Touch ID` / vân tay).
  - Điều hướng liên kết sâu hệ điều hành `retaildecision://` từ thông báo hệ thống thật.
  - Ngoài ra, kiểm chứng hợp đồng trực tiếp phát hiện `5` lỗi lệch đường dẫn/payload trong `apps/mobile/src/api/client.ts` & `App.tsx` (`V45-0003`) cần sửa ở `QA-46B` trước khi đóng gói thiết bị thật.

### 2.3. Đăng nhập một lần OIDC SSO (`Google` / `Microsoft` — `CODE_TESTED_EXTERNAL_UNCONFIGURED`)
- **Hiện trạng đã kiểm chứng:** Kiểm thử đơn vị xác nhận thuật toán kiểm chữ ký `RS256` JWKS thuần Python, `PKCE S256`, `state`/`nonce`; kiểm thử tích hợp (`CHAIN-10`) xác nhận `POST /api/v1/auth/oidc/google/start` trả `503 OIDC_PROVIDER_NOT_CONFIGURED` an toàn khi thiếu client ID/secret.
- **Chưa kiểm chứng live:** Chưa có `OIDC_GOOGLE_CLIENT_ID` / `OIDC_MICROSOFT_CLIENT_ID` và redirect URI công khai để kiểm thử luồng chuyển hướng trình duyệt tới máy chủ Google/Microsoft thật.

### 2.4. Cổng thanh toán thuê bao SaaS (`VNPay` / `Stripe` — `SIMULATED_LOCAL` & `CODE_TESTED_EXTERNAL_UNCONFIGURED`)
- **Hiện trạng đã kiểm chứng:** Ràng buộc CSDL `ck_saas_invoices_zero_paid_only` và `ck_saas_invoices_paid_requires_webhook` cấm tự gán trạng thái đã thu tiền; `CHAIN-10` đã kiểm chứng tạo bảng kê `ISSUED_AWAITING_PROVIDER` và gửi gói webhook ký `HMAC-SHA256` nội bộ (`SIMULATED_LOCAL`) kèm chống xử lý trùng lặp.
- **Chưa kiểm chứng live:** Không kết nối sandbox/production của VNPay, PayOS hay Stripe; không phát sinh giao dịch tài chính thật.

### 2.5. Gửi Email, Tin nhắn khách hàng & Thông báo đẩy (`CODE_TESTED_EXTERNAL_UNCONFIGURED`)
- **Báo cáo định kỳ qua Email (`REPORT-46`):** `report_email_delivery_enabled=False` mặc định; `POST /api/v1/reports/exports/{id}/deliver` chặn an toàn với `409 EMAIL_DELIVERY_DISABLED` (`CHAIN-09`).
- **Tin nhắn tiếp thị khách hàng (`MARKETING-62`):** Chặn cứng `dispatch_customer_notifications=True` với `409 OUTBOUND_CUSTOMER_MESSAGING_DISABLED` (`CHAIN-08`); không gửi SMS/Zalo/Email tới người thật.
- **Thông báo đẩy di động (`MOBILE-54` / `ALERTS-36`):** Nhà cung cấp `EXPO_PUSH` / `FCM` / `APNS` ở trạng thái `UNCONFIGURED`; ràng buộc `ck_mobile_push_log_no_fake_sent` bảo đảm `0` bản ghi `SENT_LIVE` giả (`CHAIN-12`).

### 2.6. Trình điều khiển CSDL ngoài tùy chọn (`MySQL` / `SQL Server` — `CODE_TESTED_EXTERNAL_UNCONFIGURED`)
- **Hiện trạng đã kiểm chứng:** Kết nối đọc tăng dần `POSTGRES_READ` và tiếp nhận sự kiện `CDC_EVENT_INTAKE` đã chạy thật trên PostgreSQL 18 cô lập (`CHAIN-03`).
- **Chưa kiểm chứng live:** Môi trường `.venv` không cài gói tùy chọn `pymysql` (`MYSQL_READ`) và `pyodbc`/`pytds` (`SQLSERVER_READ`); danh mục connector báo trung thực `OPTIONAL_DRIVER_MISSING` và trả `503 CONNECTOR_DRIVER_NOT_INSTALLED`.

### 2.7. Cụm hạ tầng Lakehouse phân tán (`Apache Iceberg REST + MinIO S3` — `CODE_TESTED_EXTERNAL_UNCONFIGURED`)
- **Hiện trạng đã kiểm chứng:** Tệp `infra/compose.lakehouse-iceberg.yml` đã vượt qua kiểm tra cú pháp `docker compose config` (cả chế độ chặn thiếu biến môi trường lẫn chế độ truyền biến cô lập); tầng ứng dụng báo trung thực `iceberg_enabled=False, spark_streaming_deployed=False` và chặn kích hoạt đích chưa cấp phát bằng `503` + `CheckConstraint`.
- **Chưa kiểm chứng live:** Không khởi chạy cụm container MinIO/Iceberg REST hay di chuyển dữ liệu lên S3 thật trong `VERIFY-45`.

### 2.8. Cổng CI từ xa trên GitHub Actions (`CODE_TESTED_EXTERNAL_UNCONFIGURED`)
- **Hiện trạng:** Kho mã cục bộ đang ở trạng thái khởi tạo Git chưa tạo commit đầu tiên (`UNBORN_MAIN_NO_COMMITS`) và chưa gắn remote GitHub. Tệp `.github/workflows/ci.yml` mới được kiểm tra cấu trúc tĩnh (ghi nhận thiếu bước kiểm thử `apps/mobile` tại `V45-0021`), chưa có lượt chạy thực tế trên máy chủ GitHub Actions.
