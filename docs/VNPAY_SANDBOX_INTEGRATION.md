# Chuẩn bị tích hợp VNPAY theo video

Trạng thái mới nhất (2026-12-15): `SANDBOX_CONFIGURED / PROVIDER_CHECKOUT_NOT_VERIFIED / PUBLIC_CALLBACK_NOT_DEPLOYED`. Đã nhận thông tin merchant sandbox từ người dùng, lưu trong `.env.auth.local` được Git ignore và kiểm tra định dạng cấu hình. Chưa có giao dịch thử hoàn tất, chưa bật thanh toán thật hoặc triển khai callback public trong tác vụ này.

## Phạm vi

Backend FastAPI có adapter PAY 2.1.0 sandbox, attempt lưu PostgreSQL, tạo URL từ số tiền đơn đã lưu, Return URL chỉ đọc và IPN xác thực chữ ký cập nhật attempt. Next.js có hai callback proxy GET riêng, không chuyển cookie/Bearer/tenant của browser sang IPN. API quản lý attempt tiếp tục dùng BFF và quyền `sales:operate`.

Adapter `payments` chỉ hỗ trợ hai endpoint sandbox chính thức trong allowlist: `https://sandbox.vnpayment.vn/paymentv2/vpcpay.html` và `https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html`. Không cho phép dùng URL live, host khác hoặc thêm query vào địa chỉ cấu hình. Khóa chỉ đọc từ môi trường Backend, không có giá trị mặc định dùng chung. Thông tin cấu hình, `repr(Settings)` và CLI không in khóa. URL callback không được ghi nguyên query vào log Uvicorn.

Vì chưa có storefront/checkout khách hàng, điểm tích hợp hiện tại dùng **đơn nháp bán hàng vận hành** (`OperationalSaleOrder`) như nguồn số tiền được server kiểm soát. Chỉ đơn `DRAFT`, `UNPAID_MANUAL`, VND mới tạo attempt. API không nhận amount/currency/tenant/role do client chỉ định. Đây là bước chuẩn bị tích hợp, không phải luồng checkout thương mại hoàn chỉnh.

Kết quả sandbox chỉ lưu trong `vnpay_sandbox_attempts`; không đổi trạng thái thanh toán POS, không xác nhận đơn bán, không giữ/xuất kho, không publish Gold hoặc cộng doanh thu. Muốn thanh toán live phải hoàn thiện miền đơn hàng/giữ chỗ/fulfillment và cách ghi nhận tài chính, merchant production và review riêng; không chỉ đổi một URL.

## Nguồn

- Video: https://www.youtube.com/watch?v=7aKf4XpQfIg — đọc bản chép lời tự động; hướng dẫn đăng ký test và callback, không chứng minh đã thu tiền thật.
- PAY/IPN/Return: https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html
- Đăng ký test: https://pay.vnpaytest.vn/dev-registration
- Tài liệu theo email cấp merchant mới: https://sandbox.vnpaytest.vn/apis/docs/gioi-thieu/
- QueryDr/Refund, tham khảo cho giai đoạn sau: https://sandbox.vnpayment.vn/apis/docs/truy-van-hoan-tien/querydr&refund.html

## Cấu hình riêng sau khi được cấp merchant

Điền vào tệp ignored dùng cho API (ví dụ `.env.auth.local`), không gửi khóa qua chat hoặc commit:

```dotenv
VNPAY_ENABLED=true
VNPAY_ENV=sandbox
VNPAY_TMN_CODE=<mã sandbox 8 ký tự được VNPAY cấp>
VNPAY_HASH_SECRET=<khóa sandbox riêng được cấp>
VNPAY_RETURN_URL=http://127.0.0.1:3000/api/v1/payments/vnpay/return
VNPAY_SANDBOX_PAY_URL=https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html
VNPAY_SANDBOX_API_URL=https://sandbox.vnpaytest.vn/merchant_webapi/api/transaction
VNPAY_LIVE_ENABLED=false
```

Origin Return URL phải có trong `CORS_ORIGINS`, path phải đúng, không userinfo/query/fragment. HTTP chỉ cho localhost/127.0.0.1. Giữ nguyên DB và các cấu hình hiện có. Nếu đồng thời đặt các biến `VNPAY_SANDBOX_TMN_CODE`, `VNPAY_SANDBOX_HASH_SECRET`, `VNPAY_SANDBOX_RETURN_URL`, các biến này được ưu tiên hơn tên legacy tương ứng; không để hai nhóm chứa cấu hình mâu thuẫn.

Sau khi code callback thực sự được triển khai lên tên miền chính thức, dùng:

- Return URL: `https://retail.ducnamdev.site/api/v1/payments/vnpay/return`.
- IPN URL đăng ký với VNPAY: `https://retail.ducnamdev.site/api/v1/payments/vnpay/ipn`.

IPN cần truy cập public Internet; localhost không nhận được server callback từ VNPAY. Không có bước tạo tunnel mới trong lượt chuẩn bị này. Compose deploy có biến `DEPLOY_VNPAY_ENABLED`, `DEPLOY_VNPAY_TMN_CODE`, `DEPLOY_VNPAY_HASH_SECRET`, `DEPLOY_VNPAY_RETURN_URL`, mặc định tắt.

Kiểm tra cấu hình không gọi mạng, không sửa DB:

```powershell
.\services\api\.venv\Scripts\python.exe scripts\check-vnpay-config.py --env-file .env.auth.local
```

Exit 2 + `PENDING_USER_ACTION` là còn thiếu/tắt/sai cấu hình. Exit 0 chỉ xác nhận định dạng cấu hình sandbox, không chứng minh VNPAY đã chấp nhận merchant hay phát sinh giao dịch. Không có câu lệnh nào tự yêu cầu người dùng công khai secret.

## Migration và API

Migration additive: `20261218_0050`, nối sau `20261217_0049`. Được kiểm thử ở schema PostgreSQL test cô lập, chưa chạy trên DB vận hành. Áp dụng bằng quy trình Alembic/backup bình thường khi triển khai sau này. Không tạo bảng trong HTTP request.

| API | Quyền / tác dụng |
|---|---|
| `GET /api/v1/payments/vnpay/status` | `sales:operate`; readiness không chứa giá trị cấu hình bí mật |
| `POST /api/v1/payments/vnpay/attempts` | `sales:operate` + tenant/chi nhánh + đơn hợp lệ; tạo attempt và URL |
| `GET /api/v1/payments/vnpay/attempts/{id}` | Cùng ranh giới quyền; xem trạng thái, URL chỉ khi còn hợp lệ |
| `GET /api/v1/payments/vnpay/ipn` | Public, kiểm chữ ký/merchant/query/amount; ghi attempt sandbox |
| `GET /api/v1/payments/vnpay/return` | Public, chỉ xác minh redirect; `payment_confirmed=false`, không ghi DB |

Body tạo attempt:

```json
{
  "sale_id": "opso_<id của đơn nháp hợp lệ>",
  "idempotency_key": "unique-request-key",
  "bank_code": "VNPAYQR"
}
```

`bank_code` có thể bỏ qua để chọn trên VNPAY hoặc chọn `VNPAYQR`, `VNBANK`, `INTCARD` theo merchant. Không nhập tay số tiền. Đơn 200.000 VND tạo `vnp_Amount=20000000` theo quy tắc nhân 100 của PAY.

Attempt hết hiệu lực sau 15 phút là quy ước sandbox ban đầu. Idempotency key lặp với cùng thông tin trả attempt cũ; cùng đơn không tạo nhiều attempt đang hiệu lực. `EXPIRED` là trạng thái đọc suy từ thời hạn. IPN sai hash/malformed/duplicate query không đọc DB; sai tiền không đổi trạng thái; callback trùng không xử lý lại; provider transaction ID không dùng cho hai attempt. IPN success tới muộn hoặc đơn đã đổi số tiền/trạng thái vào `REQUIRES_REVIEW`, không tự hoàn tiền.

Không coi Return URL là bằng chứng duy nhất; không coi `RspCode=00` acknowledgement là trạng thái thành công của đơn (mã này có nghĩa notification đã được tiếp nhận). Chỉ đọc trạng thái attempt qua API được cấp quyền.

## Kiểm tra và giới hạn

- `tests/test_vnpay_protocol.py`: canonical HMAC, tiền VND, thời gian GMT+7, cấu hình fail-closed, merchant/amount/query giả mạo, return không cập nhật tiền, auth/role và che log callback.
- `tests/test_vnpay_postgres.py`: migration/schema test thật, lưu attempt, idempotency, A/B chi nhánh, IPN lặp/sai tiền/muộn/đơn thay đổi/kết quả mâu thuẫn, đồng thời hai callback, không tạo SalesOrder/StockLedgerEntry hoặc sửa POS payment.
- Web: BFF allowlist có test; callbacks là hai route cố định để không che `/status` và `/attempts` bởi dynamic route.

Trong phạm vi adapter `payments`, chưa có QueryDr tự động/Refund API, checkout khách, reservation, settlement, phát hành trên Mobile hoặc UI thanh toán. Những phần được phát triển riêng trong module `commerce` không nằm trong kết quả kiểm chứng của tài liệu này.

### Kiểm tra cấu hình và mạng ngày 2026-12-15

- Đã lưu cấu hình sandbox vào `.env.auth.local` ignored; không lưu credential trong source hoặc tài liệu. Một ký tự mã website bị OCR nhầm đã được đối chiếu trực tiếp với ảnh và sửa trong tệp riêng. `VNPAY_LIVE_ENABLED=false`; không cấu hình credential production.
- `scripts/check-vnpay-config.py --env-file .env.auth.local` xác nhận đủ định dạng cấu hình (`SANDBOX_CONFIGURED_NOT_NETWORK_VERIFIED`). CLI này không gọi mạng và không chứng minh nhà cung cấp đã chấp nhận giao dịch.
- Đã gửi yêu cầu GET tới sandbox với mã tham chiếu tạm và số tiền 200.000 VND bằng chữ ký tính trong bộ nhớ. Không tạo đơn ERP, không nhập thẻ/OTP, không gửi lệnh trả tiền. Không lưu/in signed URL, secret hoặc payload callback.
- Trước khi sửa ký tự OCR, provider trả lỗi `72` (`The terminal (website) not found`). Sau khi sửa, cả endpoint mới và endpoint sandbox cũ vẫn trả trang `/paymentv2/Payment/Error.html` với thông báo chung `An error occurred. Please try again later.`; chưa xác định nguyên nhân còn lại. HTTP 200 của trang lỗi không được coi là checkout thành công. Chưa kiểm chứng hiển thị số tiền/QR, chữ ký được provider chấp nhận hoặc callback có chữ ký thực.
- Kiểm tra public: `/login` trả HTTP 200; `/api/v1/payments/vnpay/ipn` trả HTTP 404. Callback mới chưa sẵn sàng trên tên miền. Không khởi động lại ứng dụng local, sửa DB vận hành, deploy hoặc push Git trong lượt cấu hình này.
- Sau thay đổi allowlist URL cuối cùng: `pytest tests/test_vnpay_protocol.py tests/test_vnpay_postgres.py -q --tb=short` đạt **29 passed**, 1 cảnh báo deprecation Starlette/AnyIO. Test dùng fixture và schema PostgreSQL cô lập, không gọi provider. Các kết quả Web ở trên thuộc lượt triển khai adapter trước; không chạy lại Web vì lượt này không sửa frontend.

Bước tiếp theo: xử lý lỗi checkout sandbox bằng cấu hình merchant được đối chiếu với email/trang quản trị VNPAY; triển khai callback từ release đã kiểm chứng lên `https://retail.ducnamdev.site`, đăng ký IPN, rồi tạo đơn test riêng và đối chiếu callback/trạng thái trong môi trường cô lập. Chưa thể coi thanh toán hoàn tất hoặc bật live bằng kết quả fixture/configuration check.
