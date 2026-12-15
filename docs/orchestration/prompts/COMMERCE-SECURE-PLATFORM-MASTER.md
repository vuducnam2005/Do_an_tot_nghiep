# COMMERCE-SECURE-PLATFORM — Retail, Storefront, Mobile và VNPAY

Bạn là người phụ trách kỹ thuật và bàn giao cho hệ sinh thái Bán Lẻ Thông Minh. Hãy khảo sát, rà soát bảo mật hiện trạng, thiết kế, trực tiếp code, kiểm thử và triển khai theo các chặng dưới đây. Đây là yêu cầu làm sản phẩm hoạt động thật; không chỉ viết kế hoạch, dựng màn hình hoặc tạo module rỗng.

## 0. Bối cảnh và nguyên tắc điều hành

Workspace: `D:\luufilecode\DoAnTotNghiep`.

Retail hiện được bàn giao tại `https://retail.ducnamdev.site`, Docker trên PC Server qua SSH alias `server-pc`; laptop dùng phát triển/điều khiển. Tái sử dụng hạ tầng, dữ liệu và dịch vụ hiện hành.

Người dùng yêu cầu bảo mật được đặt lên hàng đầu. Mọi phát hiện phải được ghi nhận, phân loại, xử lý hoặc nêu rõ trạng thái chưa xử lý; không bỏ qua sai sót để báo xong. Không tuyên bố “bảo mật tuyệt đối” hoặc “không còn bất kỳ lỗi nào” chỉ vì scanner/test xanh. Cần có ma trận bao phủ và bằng chứng cho những gì thực sự đã kiểm tra.

Đọc trước khi làm:

- `AGENTS.md`, các AGENTS ở thư mục liên quan.
- `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`.
- `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/PROJECT_STATUS.md`.
- `docs/STOREFRONT_COMMERCE_PROPOSAL.md`, `docs/UNCONFIRMED_REQUIREMENTS.md`.
- `docs/SYSTEM_OVERVIEW.md`, `docs/REPORTING.md` và tài liệu triển khai mới nhất.
- Tài liệu Next.js đúng phiên bản trong `node_modules/next/dist/docs` và tài liệu chính thức Expo/VNPAY phù hợp.

Chạy `git status` và đọc `git diff` trước khi sửa. Workspace có thể đã có thay đổi của các tác vụ khác: không reset, ghi đè, stage hoặc commit nhầm. Nếu cần nhiều agent, chia quyền sở hữu file và đầu việc rõ; một người tích hợp migration/API, một người đánh giá bảo mật độc lập. Không chạy đồng thời các migration/deploy xung đột.

Ràng buộc:

- Backend duy nhất là Python/FastAPI Modular Monolith; không tạo Backend Express/NestJS khác.
- API nghiệp vụ dùng `/api/v1`, schema Pydantic và hợp đồng dùng chung cho Web/Mobile.
- Tuyệt đối không dừng/restart/sửa 9router tại `localhost:20128` hoặc `tp-9router` trên server.
- Không xóa DB/volume, reset dữ liệu, ghi đè lịch sử, tự thay tài khoản, giảm quyền bảo vệ hoặc tắt test để vượt gate.
- Không lộ secret vào chat/log/source/ảnh/báo cáo. Không lưu PAN/CVV. Không tự push Git hoặc force push.
- Retail local giữ `127.0.0.1:3000`, FastAPI nội bộ `127.0.0.1:8000`. Cấu hình dev/test cho các app bổ sung phải tách rõ, không thay link Retail thành 3001/3002 hoặc kill ứng dụng khác khi cổng bận. Test có thể dùng cổng tạm cô lập, không coi đó là link bàn giao.
- Tiếng Việt đúng chính tả, UI rõ ràng, không có nút/dropdown giả hoặc mock fallback. Không hiển thị badge/demo/mock/synthetic, tên phase hoặc chú thích triển khai trên UI sản phẩm; giữ classification/provenance chính xác trong metadata, context AI và hồ sơ kỹ thuật. Trạng thái “chưa cấu hình/chưa đủ dữ liệu” phải trung thực.
- Không coi dữ liệu kiểm thử là giao dịch live hoặc nhập lẫn vào KPI kinh doanh live.
- Khi cần merchant, tên miền, tài khoản nhà cung cấp hoặc phê duyệt ngoài phạm vi hiện có, ghi `PENDING_USER_ACTION` chính xác cho phần phụ thuộc. Chuẩn bị đầy đủ phần review được, tiếp tục việc độc lập; không giả thành công hoặc dừng toàn dự án vô ích. Không hỏi lại quyền đã được cấp.
- Gửi tiến độ đều đặn, tập trung vào phát hiện, thay đổi, bằng chứng và bước tiếp theo. Không im lặng lâu hoặc chỉ báo phần trăm không có căn cứ.

## 1. Rà soát bảo mật hệ thống hiện có trước khi mở kênh công khai

Lập inventory ứng dụng, endpoint, vai trò, session/token, route BFF, DB, worker, storage, môi trường và public ingress. Phân biệt mã nguồn, cấu hình và thực tế triển khai; không suy từ tài liệu cũ rằng một tính năng đã an toàn.

Lập threat model cho khách vô danh/khách đăng nhập/nhân viên/quản lý chi nhánh A/B/cấp toàn chuỗi; các tài sản là đơn, địa chỉ, tồn, giá vốn, báo cáo, hội thoại, ảnh/tệp, thông tin thanh toán và khóa.

Kiểm tra tối thiểu:

1. Auth: mật khẩu yếu/mặc định ở môi trường thật, hash, chống dò đăng nhập/OTP/recovery, account enumeration, session fixation, expiry, logout, revoke, đổi mật khẩu/đổi vai trò/đổi chi nhánh, MFA hiện có. Đề xuất và triển khai xác thực tăng cường phù hợp cho tài khoản đặc quyền và thao tác tài chính nhạy cảm; không dùng MFA giả hoặc tự reset tài khoản thật.
2. Authorization: BOLA/IDOR, truy cập chéo tài khoản/tenant/chi nhánh; mọi endpoint chi tiết/list/search/export/download/job/artifact/AI tool/SSE. Backend lấy quyền từ session/dữ liệu tin cậy, không từ role/store_id do browser tự khai. `source_namespace` là provenance, không thay quyền tenant.
3. Web/BFF: cookie HttpOnly/Secure/SameSite theo luồng, CSRF, CORS allowlist, Origin/Host/proxy headers, open redirect, XSS, SQL injection, template/script injection, body limits, phân biệt route công khai và nội bộ. Xem cấu hình CSP/frame protection/referrer/HSTS phù hợp; triển khai policy thực sự hoạt động, không chép mẫu làm hỏng auth/payment.
4. Dữ liệu: thông tin cá nhân trong log/cache/export/ảnh/telemetry; quyền đọc DB/storage, secret trong Git/build/history/artifact, quyền cookie/subdomain, backup và khả năng khôi phục. Quét không in giá trị bí mật; nếu nghi lộ khóa thì có kế hoạch thu hồi/thay thế, không thay âm thầm làm hỏng dịch vụ.
5. Upload/download: spoof MIME, path traversal, file chủ động, oversized/decompression/image bomb, attachment ID đoán được, thumbnail trái quyền, link preview SSRF, tệp mồ côi. File ở ngoài public và có giới hạn hợp lý.
6. Chat: quyền DIRECT nội bộ, membership, lịch sử khi thêm/rời nhóm, presence, stream sau thu hồi phiên, chat tệp và dữ liệu AI. Quyền xem CSKH toàn chuỗi không mở quyền đọc chat riêng nội bộ.
7. API/worker: mass assignment, chuyển trạng thái trái phép, concurrency, idempotency, retry, lease/recovery, cache chéo người dùng, rate/resource limit và queue starvation.
8. Infrastructure/dependency: cổng DB/API không bị mở Internet ngoài ý muốn, bind mạng, Docker user/mount, debug/stacktrace, dependency runtime/build và ảnh nền. Không thay cấu hình global hoặc dịch vụ ngoài phạm vi.

Chủ yếu kiểm thử cục bộ/staging cô lập với dữ liệu/tài khoản riêng. Không fuzz, scan nặng, làm cạn kho, gửi spam, giao dịch tiền thật, thử mật khẩu hàng loạt hoặc kiểm thử phá hoại production.

Mỗi finding có ID, mức độ, tài sản, vị trí, tiền điều kiện, bước tái hiện an toàn, bằng chứng đã che dữ liệu, nguyên nhân, phương án, test hồi quy và kết quả retest. Scanner chỉ là một nguồn bằng chứng.

Sửa lỗi xác thực, truy cập dữ liệu và tính toàn vẹn giao dịch ảnh hưởng phạm vi trước khi mở chức năng mới. Không phát hành đường truy cập có Critical/High còn mở liên quan hệ thống mới. Các lỗi khác không biến mất khỏi báo cáo: có trạng thái, ảnh hưởng và kế hoạch rõ. Audit và phát triển phần độc lập có thể song song khi an toàn.

## 2. Tách rõ ba ứng dụng, dùng chung một nền tảng nghiệp vụ

Một monorepo với các app build/config/session riêng:

```text
apps/
  web/            Retail: vận hành, phân tích, quản lý website
  storefront/     Website bán hàng công khai, Next.js/TypeScript
  mobile/         Expo/React Native hiện có, ứng dụng độc lập
services/
  api/            FastAPI duy nhất, module nghiệp vụ dùng chung
packages/         Chỉ tạo phần chia sẻ thực sự cần, không lộ server code
infra/
docs/
```

Không đổi tên/move `apps/web` hàng loạt nếu không cần. Không sao chép sản phẩm/tồn kho/tài chính thành hai bộ dữ liệu hoặc hai cách tính khác nhau.

Storefront có layout, navigation, bundle và luồng xác thực khách riêng. Không dùng AppShell nội bộ và không đưa quyền nhân viên vào khách. Share DTO/validator/UI primitives khi có ích; không import secret, ORM hoặc code server vào bundle app.

Mobile đã có source: kiểm tra và tiếp nối mục đích hiện hành, tách build/env/storage đúng nghĩa; không biến app nội bộ thành app khách hàng một cách âm thầm. Website khách phải responsive trên mobile browser. Giữ API phù hợp để bổ sung app mua hàng riêng sau nếu được yêu cầu.

Nút “Quản lý website” trong Retail mở tab/cửa sổ mới tới khu `/website-admin` có layout riêng, dùng phiên nội bộ hợp lệ và kiểm quyền route/API. Admin toàn phạm vi; quản lý chỉ cửa hàng được giao. Chưa cần dựng app admin thứ tư hoặc SSO mới nếu không có nhu cầu thực.

Trên Backend, đề xuất ranh giới commerce phù hợp (catalog công khai, cart/checkout, orders, payment, fulfillment, customer support); tạo theo nhu cầu thật, tái sử dụng products/inventory/sales/customers/organization/messaging thay vì sinh module rỗng.

## 3. Quyền và danh tính

Lập ma trận endpoint × principal × hành động × tài nguyên × chi nhánh/tenant.

- Khách vô danh chỉ đọc dữ liệu đã xuất bản công khai, không thấy giá vốn, margin, thông tin nhà cung cấp hoặc dữ liệu nội bộ.
- Khách đăng nhập chỉ xem/sửa địa chỉ, đơn, yêu cầu hoàn và hội thoại của mình.
- Giữ khách hàng ở miền danh tính riêng, không cấp `viewer`, `branch_staff` hoặc role nội bộ để tái sử dụng auth.
- Quản lý thao tác các listing, đơn, CSKH và nội dung địa phương trong phạm vi được gán. Không có chi nhánh thì từ chối, không fallback toàn chuỗi.
- Chủ doanh nghiệp/người có quyền toàn chuỗi quản trị theo capability hiện có, tránh tạo role dư thừa.
- Kiểm lại quyền ở download, stream, background job, export và cache; mất quyền phải có hiệu lực với kết nối đang mở.
- Cache key gồm principal/quyền/phạm vi liên quan, phân biệt nội dung công khai và riêng. Không dùng cache chung cho giỏ/đơn/địa chỉ/chat.
- Registration không nhận các trường role/is_admin/tenant/location/credit/verified từ client. Liên kết customer profile và internal account chỉ qua quy tắc rõ, không nối chỉ vì email/số điện thoại trùng chưa xác thực.
- Khách không tài khoản/tra cứu qua OTP chỉ bật nếu có cơ chế xác minh thật; không dùng mã đơn + số điện thoại dễ đoán làm bằng chứng duy nhất. Nếu dịch vụ OTP chưa có, dùng tài khoản khách an toàn trước và ghi trạng thái phụ thuộc.

## 4. Storefront có trải nghiệm mua hàng hoàn chỉnh

Thiết kế storefront đẹp, nhanh, phù hợp một chuỗi bán lẻ; không xây sàn nhiều nhà bán.

Phần khách hàng:

- Trang chủ, banner, danh mục, tìm kiếm và lọc/phân trang.
- Trang sản phẩm: ảnh tối ưu, thông tin/biến thể khi có, giá, khả năng phục vụ tại chi nhánh, chính sách và đánh giá thật.
- Chọn cửa hàng, xem giờ phục vụ, địa chỉ, phương thức nhận/giao, tình trạng có thể đặt và ngày hẹn.
- Giỏ hàng, checkout, tài khoản/địa chỉ, đơn của tôi, lịch sử trạng thái, hỗ trợ và yêu cầu hủy/đổi trả.
- Giá, phí, ưu đãi, thuế nếu áp dụng và tổng phải trả rõ trước khi chốt.
- Chỉ trả trước qua VNPAY/QR/ngân hàng hoặc thẻ quốc tế theo merchant; không COD.
- Không tự tăng lượt mua/review/online count, không tạo review giả. Định nghĩa lượt đã bán và xử lý hoàn/trả nhất quán.
- Giao diện tiếng Việt, Loading/Empty/Error, keyboard, focus, reduced motion, responsive; không có thao tác giả hoặc ô sản phẩm số liệu hardcode.

Catalog chung và listing chi nhánh riêng: sản phẩm chuẩn do cấp có quyền duy trì; chi nhánh có bật/tắt bán, tồn có thể bán, thời gian chuẩn bị, chính sách giá/phạm vi được cấp. Sản phẩm đã bán dùng archive/ngừng bán, không xóa lịch sử. Giá/nội dung đơn lưu snapshot, không đổi theo chỉnh sửa catalog sau đó.

Admin website:

- Quản lý xuất bản sản phẩm, ảnh/mô tả/danh mục, banner/menu và các khối trang chủ theo schema.
- Có nháp, xem trước, xuất bản, audit và phục hồi phù hợp; không cho chèn script/HTML tùy ý.
- Listing theo chi nhánh; quản lý không đổi giá/nội dung toàn chuỗi ngoài quyền.
- Đơn mới, chờ thanh toán/chờ hàng, chuẩn bị, chờ nhận/chờ giao, hoàn/trả và đối soát.
- CSKH, đánh giá, thông báo và cấu hình nhận đơn theo quyền.
- Giờ phục vụ/ngày nghỉ/cutoff/công suất nhận đơn và phạm vi giao được cấu hình, không tự bịa SLA.
- Tắt bán mới không làm hủy đơn đã thanh toán hoặc mất khả năng tra cứu.

## 5. Đơn hàng, giữ chỗ và các hình thức fulfillment

Đề xuất bản đầu một đơn thuộc một cửa hàng xử lý; ghi đây là quyết định triển khai có lý do. Nếu giỏ không thể được một cửa hàng phục vụ, khách chọn đổi nơi nhận/bỏ mặt hàng/tách đơn rõ ràng; không tự tách tiền/đơn ngầm.

Tách trạng thái Order, Payment và Fulfillment. Không dùng một cột status để suy mọi nghiệp vụ.

### A. Nhận tại cửa hàng có hàng

Chọn nơi nhận → kiểm tra và giữ hàng → thanh toán → cửa hàng xác nhận/chuẩn bị → sẵn sàng nhận → mã nhận dùng một lần → bàn giao hợp lệ → hoàn tất.

Mã nhận không cho đọc thêm PII hoặc thao tác quản trị. Có chống thử mã hàng loạt, hạn dùng, nhắc nhận, đổi lịch và xử lý khách không đến theo chính sách. Không tự coi quá hạn nhận là đã giao/đã mất quyền hoàn tiền.

### B. Chi nhánh thiếu nhưng nơi khác có

Xác định nguồn → xác nhận điều chuyển/ngày hẹn → khách chấp nhận → thu tiền theo chính sách → chứng từ chuyển/nhận thực → sẵn sàng nhận.

Không coi hàng đang vận chuyển là có sẵn tại đích; phê duyệt điều chuyển không tự cộng tồn. Đơn có liên kết transfer và trách nhiệm xử lý. Không đếm doanh thu hai lần giữa nguồn hàng và nơi giao khách.

### C. Toàn chuỗi thiếu

Yêu cầu đặt trước → xác nhận khả năng cung ứng/ngày dự kiến → khách chấp nhận → thanh toán theo chính sách đã chốt.

Không thu tiền ngay nếu chưa xác định khả năng thực hiện, trừ khi có chính sách preorder/hoàn tiền được xác lập rõ. Hàng trễ cho khách chọn chờ/hủy theo chính sách; lưu lịch sử hẹn. Không tự thay sản phẩm, giá hoặc nơi nhận.

### D. Giao tận nơi

Địa chỉ hợp lệ → xác định chi nhánh/phí/phạm vi → giữ hàng → thanh toán → chuẩn bị → đóng gói → bàn giao vận chuyển → giao thành công hoặc luồng ngoại lệ.

Tracking chỉ gọi tự động nếu đã có tích hợp carrier thật. Nếu vận hành thủ công có kiểm quyền và audit, trình bày đúng thực tế. Giao thất bại không tự nhập kho khi hàng chưa về; có giao lại/hàng hoàn/hoàn phí theo chính sách.

### E. Các bất biến tồn kho

- Thêm vào giỏ không giữ hàng vô thời hạn. Reservation checkout có owner/order/line/quantity/expiry/state.
- Transaction/row lock hoặc cập nhật điều kiện bảo đảm không oversell giữa online/POS/điều chuyển.
- Chỉ một cơ chế ghi sổ tồn; reserve/issue/release không trừ/cộng hai lần.
- Loại hàng cách ly/quá hạn/không bán được khỏi lượng có thể bán theo mô hình hiện có. FEFO và hạn còn lại theo quy tắc đã chốt, không bịa ngày hết hạn.
- Hết hạn/hủy giải phóng đúng một lần. Payment đến muộn phải kiểm tra lại; không tự phục hồi đơn không còn hàng.
- Mỗi thao tác tài chính/kho có idempotency và kiểm trạng thái, xử lý cạnh tranh, sự kiện và retry.
- Đổi sản phẩm/chi nhánh hoặc giá sau chốt phải có khách chấp nhận, số tiền bổ sung/hoàn chênh lệch hợp lệ.

## 6. Tích hợp VNPAY theo tài liệu chính thức

Đọc và xác minh tài liệu đang áp dụng, không chỉ chép code mẫu:

- https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html
- https://sandbox.vnpayment.vn/apis/docs/truy-van-hoan-tien/querydr&refund.html

Kiểm tra phiên bản, thuật toán/canonicalization và thông số merchant được cấp. QR/ngân hàng/thẻ quốc tế tùy cấu hình dịch vụ merchant; không hứa Visa live chỉ vì đã có nút.

Luồng:

1. Server kiểm giá, voucher, phí, tiền tệ, tồn, đơn và tạo payment attempt riêng.
2. Ký yêu cầu và tạo URL thanh toán; secret không rời Backend.
3. Khách thanh toán trên VNPAY.
4. IPN server-to-server nhận kết quả, kiểm chữ ký, merchant, reference, amount, currency và trạng thái theo tài liệu.
5. Cập nhật atomic với chống trùng và phát sự kiện bền vững sau commit.
6. Return URL chỉ phục vụ hiển thị/truy vấn trạng thái đã xác nhận; không tin browser báo success.

Chi tiết bắt buộc:

- Tiền VND tính chính xác bằng Decimal/integer; với PAY hiện hành đối chiếu quy tắc `vnp_Amount = số tiền VND × 100`, không nhầm thang tiền hay dùng float.
- Mỗi attempt có reference riêng theo điều kiện của VNPAY; nhiều attempt không tạo nhiều đơn bán hoặc thu trùng. Khách không tự sửa được số tiền.
- Kiểm `vnp_ResponseCode` và `vnp_TransactionStatus` tương ứng giao dịch. Với QueryDr, ResponseCode thành công của truy vấn không tự chứng minh giao dịch đã trả tiền: phải đọc trạng thái giao dịch.
- Dùng compare chữ ký constant-time và canonicalization đúng đặc tả, không tự normalize query sai hoặc tin tham số thừa.
- IPN không phụ thuộc cookie đăng nhập của khách; xác thực bằng cơ chế provider. Route callback public hẹp, không mở toàn BFF hoặc bỏ auth các API khác. Hạn chế log raw query chứa thông tin giao dịch/chữ ký.
- Trả acknowledgement đúng hợp đồng sau khi xử lý an toàn; lỗi không được báo đã ghi nhận thành công nếu chưa commit.
- Callback trùng/sai thứ tự, tiền đến muộn, amount sai, đơn hủy, paid rồi lại failed và nhiều attempt cùng thành công đều có xử lý rõ.
- Có QueryDr/reconciliation cho IPN chậm/mất và hàng đợi ngoại lệ; không để đơn treo vô hạn.
- QR tài khoản tĩnh/ảnh biên lai không được dùng để tự đánh dấu PAID. PAY không mặc nhiên quan sát mọi khoản chuyển vào tài khoản ngoài luồng của nó.
- Visa dùng trang/SDK hosted của provider; không tự thu/lưu PAN/CVV. Không đưa thông tin thẻ vào chat hoặc AI.
- Sandbox và live tách cấu hình, key, đơn, callback và dữ liệu. Không dùng sandbox như chứng minh đã nhận tiền thật. Nếu thiếu merchant production, giữ live payment chưa bật và ghi đúng blocker; tiếp tục test sandbox và hoàn thiện code.
- Không phát sinh thanh toán/hoàn tiền live để test nếu chưa có chỉ dẫn cụ thể cho giao dịch đó.

Hoàn tiền:

- Theo toàn đơn hoặc một phần dòng/số lượng, chống tổng hoàn vượt phần có thể hoàn.
- Kiểm quyền, xác nhận lại theo mức nhạy cảm, tách người duyệt/thực hiện khi phù hợp chính sách, audit và idempotency.
- Trạng thái chấp thuận hoàn khác provider đã hoàn thành; timeout/retry không hoàn trùng.
- Đối soát phí, PAID và SETTLED riêng; số đã trả không đồng nghĩa tiền đã về tài khoản ngay.

## 7. Kết nối giao dịch online vào Retail và dữ liệu phân tích

Đơn online có ID ổn định, kênh ONLINE, customer reference và các định danh cửa hàng xử lý/nguồn hàng/nơi nhận cần thiết. Chọn quy tắc quy doanh thu duy nhất, không đếm trùng.

Tái sử dụng service nghiệp vụ sales/inventory thay vì gọi vòng HTTP nội bộ không cần thiết hoặc viết thẳng dữ liệu bỏ validation. Đặt rõ mốc giữ hàng, xuất kho, bán hoàn tất và ghi nhận điều chỉnh.

Trong transaction ghi outbox/event/record đồng bộ bền vững. Worker có retry, dedupe, lỗi và đối soát. Không chỉ phát event RAM rồi coi đã đồng bộ.

Tách KPI:

- Đơn được đặt.
- Tiền đã thu sau payment được xác nhận.
- Đơn chờ giao/nhận và nghĩa vụ còn lại.
- Doanh thu đơn hoàn tất theo chính sách mốc ghi nhận được chốt.
- Hoàn/trả, phí cổng thanh toán, phí giao và giá vốn theo đúng định nghĩa.

Không tự thay định nghĩa KPI/lịch sử cũ. Chỉ ghi lãi gộp khi đủ giá vốn; không gọi đó là lợi nhuận ròng.

Trạng thái vận hành có thể cập nhật ngay sau commit. BI/Lakehouse cập nhật qua worker với watermark/thời điểm publish rõ; không hứa mọi dashboard realtime. Giữ bất biến Bronze, cách ly lỗi Silver, validate/staging trước publish Gold; failure không ghi đè snapshot đang chạy. Quyền/provenance giữ đúng cho live và kiểm thử.

## 8. CSKH công khai tách quyền khỏi chat nội bộ

Tái sử dụng hạ tầng SSE, upload và thành phần chat khi phù hợp nhưng bổ sung customer principal/session và loại hội thoại hỗ trợ có ACL riêng. Không đưa khách vào auth_users với role nhân viên để “cho chạy”.

- Khách chỉ hội thoại/đơn của mình.
- Quản lý chỉ hội thoại đã gán cho cửa hàng được giao.
- Cấp có quyền hỗ trợ toàn chuỗi xem toàn bộ CSKH theo yêu cầu người dùng.
- Hỏi chung chưa chọn cửa hàng vào hàng đợi chung của người được cấp quyền; không phát cho tất cả quản lý.
- Chuyển cửa hàng/phân công có audit, cập nhật quyền lịch sử/tệp và stream.
- Ghi chú nội bộ không bao giờ xuất hiện ở payload khách hàng, search, export hoặc notification.
- Thẻ đơn/sản phẩm hiển thị theo người đọc; không lộ giá vốn, margin, thông tin nhà cung cấp hoặc ghi chú nội bộ.
- Mỗi thay đổi quyền có hiệu lực với SSE/download và reconnect, không chỉ khi tải trang lại.

Chat hỗ trợ text/ảnh/file, reply, unread, trạng thái gửi thật, reconnect, lịch sử có phân trang, phân công và phiếu hỗ trợ. Có trạng thái tiếp nhận/đang xử lý/chờ khách/đã giải quyết, người phụ trách và escalation cấu hình. Không tự gửi tin hoặc thông báo thử tới khách thật.

File giới hạn phía server, kiểm định dạng/nội dung, chống đường dẫn và resource exhaustion, storage riêng bền vững, download/thumbnail có auth; không có URL public vĩnh viễn. Nếu chưa có antivirus không báo đã quét virus. AI CSKH chỉ biết catalog công khai, chính sách đã xuất bản và dữ liệu đơn của chính khách trong quyền; không đọc chat nội bộ hoặc tự hoàn tiền/đổi đơn.

## 9. Các nghiệp vụ bổ sung trong phạm vi hoàn thiện

- Hủy/đổi trả theo dòng hàng, phí/thuế/khuyến mãi phân bổ theo chính sách có phiên bản; hàng về kiểm chất lượng trước khi nhập lại, tiền hoàn xử lý riêng.
- Khách không đến nhận, giao thất bại và đặt trước trễ hẹn có workflow, thông báo và lựa chọn rõ; không tự tịch thu tiền.
- Coupon/giá ưu đãi tính ở server, scope/expiry/quota/cộng dồn rõ, chống vượt quota đồng thời; không làm sai hoàn tiền.
- Đánh giá gắn giao dịch đủ điều kiện, có phản hồi/moderation và audit; không xóa phản hồi hợp lệ vì tiêu cực hoặc tạo review giả.
- Yêu cầu hóa đơn/biên nhận: phân biệt biên nhận với hóa đơn điện tử đã phát hành. Không tạo PDF rồi tự gọi là e-invoice hợp lệ nếu chưa có tích hợp.
- Thông báo trạng thái có outbox/dedupe, preference và quyền; email/SMS chỉ bật khi provider thật được cấu hình. Không giả OTP/email đã gửi.
- Phễu mua hàng, lý do hủy/hoàn, tỷ lệ phục vụ đúng hẹn và hiệu quả chi nhánh có định nghĩa đo rõ; bot và sự kiện trùng không làm sai chỉ số. Không coi mọi lượt xem hết hàng là doanh thu mất chắc chắn.

Ưu tiên hoàn tất P0 xuyên suốt, sau đó các phần P1 liên quan. Điểm/loyalty, marketplace nhiều người bán và mở rộng marketing/AI tự trị là lộ trình riêng, không chen vào để phình phạm vi hoặc làm trễ luồng mua hàng cốt lõi.

## 10. Mobile app độc lập và tương thích

- Giữ `apps/mobile` là app Expo riêng, không nhúng toàn website bằng WebView rồi coi là native app hoàn chỉnh.
- Kiểm tra các màn hình, vai trò và API hiện hành; cập nhật capability/DTO/navigation cho tác vụ liên quan theo quyền đang hỗ trợ.
- Quản lý thấy đơn online/việc/CSKH cửa hàng trong phạm vi; phần chưa đưa lên native phải ghi rõ, không tạo nút giả.
- Token nhạy cảm dùng SecureStore/keychain phù hợp, không AsyncStorage/log. Biometric unlock không thay xác thực server.
- Kiểm tra deep link/redirect allowlist, expiry/revoke/refresh và logout xóa dữ liệu cache riêng theo tài khoản. Không lộ PII trong push preview mặc định.
- Không cho offline tự đánh dấu payment/hoàn tiền/duyệt tài chính. Tác vụ offline cho phép phải có trạng thái chờ, conflict và idempotency, không báo thành công trước server.
- Build/typecheck/test và native/emulator smoke thật khi có môi trường. Không coi Expo web build là đã kiểm thử Android/iOS hoặc phát hành store. Thiếu SDK/chứng thư/tài khoản chỉ chặn bước phụ thuộc; nêu rõ artifact và hạn chế.

## 11. UI, hiệu năng và khả năng vận hành

Retail giữ phong cách dashboard doanh nghiệp; storefront có thiết kế bán lẻ riêng nhưng nhận diện thương hiệu nhất quán. Bố cục khách mua hàng không dùng đầy widget kỹ thuật nội bộ.

- Bộ lọc giỏ/đơn/chi nhánh dễ dùng, không đổi dữ liệu hiển thị dưới nhãn phạm vi sai.
- Không gọi lại toàn trang hoặc chuỗi request không liên quan khi đổi tab/bộ lọc.
- Tải độc lập, split bundle, debounce, pagination/cursor, ảnh responsive/thumbnail/lazy loading phù hợp; không cache private data công khai.
- Không preload mọi hội thoại/ảnh/file; SSE lifecycle/reconnect có backoff; giới hạn kết nối và upload/giữ hàng chống lạm dụng.
- Upload/export nặng không chặn API order/payment hoặc làm cạn tài nguyên 9router/dịch vụ khác.
- Đo cold/warm, số request, thời gian checkout/callback, publish BI và truy vấn chậm. Không gọi cảm giác mượt là benchmark.
- Healthcheck, log có request ID nhưng che secret/PII, cảnh báo callback lỗi, pending payment quá hạn, job publish thất bại, backup và khôi phục.

## 12. Kiểm thử nghiệp vụ và bảo mật trước phát hành

Lập ma trận yêu cầu → module/API/UI → test → bằng chứng → kết quả → finding. Có UNKNOWN/NOT_RUN/BLOCKED rõ, không bỏ trống rồi coi PASS. Rà soát lại bởi người/agent độc lập nếu có điều kiện.

Backend: pytest cho business invariants, API, schemas, authorization, payment, reservation/concurrency, refund và worker. Frontend Retail/Storefront: lint, typecheck, production build và unit/integration phù hợp. Mobile: typecheck, test, build/export và smoke đúng platform có thể chạy.

Browser E2E bằng trình duyệt thật, nhiều context tách biệt:

- Admin/người điều phối, quản lý A/B, nhân viên, khách A/B, khách vô danh, phiên đã revoke.
- Luồng mua/nhận hàng, giao hàng, đặt trước/điều chuyển, thiếu hàng, hủy, hoàn một phần, hỗ trợ và review.
- Giá/chi nhánh/địa chỉ/giảm giá bị sửa trong request; negative/zero/excess quantity, no stock, double-click checkout.
- Hai khách và POS cùng mua món cuối; hết hạn reservation cạnh tranh payment/worker.
- Chữ ký IPN sai, merchant/ref/amount sai, callback lặp/sai thứ tự, callback trước/sau return, tab bị đóng và webhook bị mất/chậm.
- QueryDr thành công nhưng giao dịch không thành công; timeout/refund retry và nhiều attempt cùng có tiền.
- IDOR cho order/customer/address/payment/refund/file/chat/report/job; mass assignment và field leak cả JSON/error/notification.
- Người A không xem dữ liệu B; quản lý A không đọc B bằng URL, filter, search, download, stream, thẻ chat hoặc AI.
- CSRF/XSS/open redirect/SQLi/upload/SSRF bằng test an toàn trong staging; rate limit có thể bị bypass qua proxy header hoặc endpoint khác không.
- Cookie/token không lộ sang storefront app khác, bundle/source map/env công khai không chứa key, logout/revoke chặn stream/download và xóa cache.
- Restore backup trong môi trường riêng; release/migration lỗi có phương án rollback không mất đơn/tiền.
- Responsive desktop/tablet/mobile, accessibility cơ bản, loading/empty/error, retry, checkout quay lại, Back/Forward và xử lý bộ gõ.

Không dùng mock transport để khẳng định VNPAY sandbox/live đã kiểm chứng. Có thể unit test bằng fixture chính xác, nhưng phải báo riêng unit/offline, provider sandbox integration và production smoke. Không chạy thử tiền thật ngầm. Nếu thiếu credentials thì trạng thái provider live là BLOCKED/NOT_RUN, không PASS.

Retest sau bản sửa cuối. Chạy hồi quy thích hợp và một lượt gate tổng cần thiết trước release, không full suite lặp vô ích. Không hạ assertion, skip/xóa test hoặc tắt scanner để làm xanh. Scan dependency có triage reachability nhưng không xóa kết quả; lỗi nghiêm trọng liên quan phải được giải quyết trước public exposure.

## 13. Chặng làm việc và tiêu chí chuyển chặng

M0 — Audit hiện trạng, threat model, source/deploy inventory, baseline, finding và kế hoạch sửa.

M1 — Sửa ranh giới bảo mật nền tảng, tách apps/cấu hình/danh tính, schema và migrations additive có kế hoạch dữ liệu/rollback.

M2 — Catalog, admin website, cửa hàng/listing, customer account/address, cart và checkout/reservation thật.

M3 — VNPAY sandbox: create/return/IPN/query/refund, pickup hàng có sẵn và đồng bộ Retail xuyên suốt kèm hủy/ngoại lệ.

M4 — Giao hàng trả trước, preorder/điều chuyển và hẹn nhận, hoàn/trả/đối soát, CSKH và các phần P1 cần để vận hành yêu cầu.

M5 — Mobile tương thích và nghiệp vụ theo quyền hiện hành, hiệu năng, UX, tài liệu vận hành.

M6 — Audit sau thay đổi, pentest an toàn staging, hồi quy, diễn tập restore/rollback và xử lý finding.

M7 — Deploy phần đủ điều kiện, kiểm chứng public/phạm vi nền tảng thật, bàn giao và danh sách phụ thuộc ngoài.

Mỗi chặng ghi kết quả và evidence vào tài liệu orchestration. Không đánh dấu M7 hoàn tất khi chỉ M2 có giao diện. Không dừng ở kế hoạch nếu còn công việc đã được phép và làm được. Nếu hết lượt làm việc, handover ghi file/branch/lệnh đang chạy, nguồn dữ liệu, kết quả thật và bước tiếp tục chính xác; không làm lại từ đầu khi tiếp nối.

## 14. Domain, hạ tầng và phát hành

Retail tiếp tục `https://retail.ducnamdev.site` đến khi người dùng chính thức yêu cầu chuyển. Tên miền tương lai người dùng nêu là `reatail.vn`, storefront dùng subdomain; chưa xác minh sở hữu hoặc cách viết cuối. Ví dụ định tuyến tương lai: Retail ở tên miền chính và storefront ở `shop.reatail.vn`. Đây chưa phải lệnh mua/đổi DNS.

Không tự mua domain, tạo public subdomain chưa được xác nhận hoặc thay bằng Quick Tunnel. Chuẩn bị origin/callback/config có thể chuyển domain. Nếu chưa có hostname storefront được phê duyệt, hoàn tất build/test và deployment nội bộ/staging cô lập; ghi rõ bước public routing còn chờ, không tuyên bố storefront đã public hoặc dùng hostname Retail như link storefront đã hoàn chỉnh.

Đọc `docs/RETAIL_DOMAIN_SETUP.md`, tài liệu deploy mới nhất và con trỏ trên server:
`C:\Deploy\retail-decision-ai\current-release.json`.

- Kiểm trạng thái hiện tại, dùng đúng Compose + override + env của release, không chạy Compose cũ làm quay image cũ.
- Retail và Storefront có image/container/healthcheck/config riêng; mobile có artifact riêng. Backend chung, không thêm PostgreSQL sao chép để né phân quyền.
- Đọc tài nguyên thực trước khi build nhiều app song song; không làm tê liệt server đang phục vụ.
- Sao lưu DB, file khách, cấu hình và thông tin release; migration backward compatible, preflight staging restore. Tránh down-migration phá dữ liệu để rollback ứng dụng.
- API/DB/storage riêng không phơi công khai ngoài yêu cầu; webhook public có xác thực provider và network policy phù hợp.
- Không restart DB/tunnel/9router/dịch vụ khác khi không cần; không xóa volume/ảnh rollback.
- Môi trường payment live chỉ bật sau cấu hình merchant, review và kiểm chứng cần thiết. Không lẫn sandbox/test orders với live metrics.

Sau deploy thực sự chạy:

- HTTPS, login và bảo vệ dashboard/admin.
- Web/API/Storefront health theo phần đã được public hoặc chạy nội bộ.
- Đăng nhập theo quyền, catalog/listing/checkout và các luồng bị ảnh hưởng.
- Callback/SSE/upload/download xuyên BFF/Cloudflare theo điều kiện sandbox/live đã khai báo.
- Kiểm tra session, quyền chéo và private cache sau deploy bằng test accounts được phép.
- Xác minh số liệu đơn/payment/kho/BI và rollback readiness.

Không tự chạy thanh toán live hoặc gửi CSKH tới khách thật. Nếu chưa có điều kiện xác minh, ghi chính xác, không dùng kết quả local thay public.

## 15. Tài liệu và bàn giao bắt buộc

Cập nhật kiến trúc, quyết định, yêu cầu/giả định, trạng thái, API, vận hành và triển khai. Tạo các hồ sơ tương đương:

- `docs/commerce/ARCHITECTURE.md`: ranh giới ba app, dữ liệu, auth và sơ đồ.
- `docs/commerce/STATE_MACHINES.md`: order/payment/fulfillment/refund/reservation và bất biến.
- `docs/commerce/PERMISSION_MATRIX.md`.
- `docs/security/COMMERCE_THREAT_MODEL.md`.
- `docs/security/COMMERCE_FINDINGS.md`: trước/sau, retest và phần còn mở.
- `docs/commerce/VNPAY_INTEGRATION.md`: nguồn chính thức, callback, bảo mật, cấu hình và reconciliation; không chứa key.
- `docs/commerce/TEST_MATRIX.md` và evidence đã che dữ liệu.
- `docs/commerce/OPERATIONS_AND_RECOVERY.md`.
- Tài liệu release có image/hash/migration/origin, thời điểm và cách rollback.

Gói bàn giao ngắn gọn nhưng đầy đủ:

1. Ba app tách ở đâu, dùng chung những gì; API nào public/nội bộ.
2. Chức năng đã có được tái sử dụng và chức năng mới thực sự hoàn thành.
3. Lỗ hổng trước đó, bản sửa, bằng chứng retest và finding còn mở.
4. VNPAY: unit/sandbox/live phân biệt rõ, IPN/query/refund đã kiểm chứng gì.
5. Luồng đơn–payment–kho–doanh thu/BI và kết quả đối chiếu.
6. Ảnh giao diện Retail, Storefront, admin và Mobile theo môi trường thực chạy.
7. File tạo/sửa, lệnh đã chạy, exit code/test count, skipped/blocked/not run.
8. URL/containers/artifacts/release bàn giao thật; không gán tên miền chưa cấu hình.
9. Các phụ thuộc ngoài cần người dùng xử lý và lý do cụ thể; các hạn chế chưa hoàn tất.

Bắt đầu bằng M0, xử lý các ranh giới bảo mật cốt lõi, rồi tiếp tục triển khai đến khi có luồng mua hàng thật và kết quả có thể kiểm chứng. Không bỏ qua phát hiện, không giả lập thanh toán thành công, không hy sinh bảo mật để đánh dấu xong.
