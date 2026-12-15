# Đề xuất kênh bán hàng online tích hợp Retail

Trạng thái: `PROPOSAL_ONLY`. Tài liệu phân tích ý tưởng của người dùng; không xác nhận đã triển khai storefront, cổng thanh toán hoặc đặt hàng online. Không thay đổi DNS hay đích bàn giao hiện tại `https://retail.ducnamdev.site`.

## Yêu cầu đã xác nhận: bảo mật ưu tiên cao nhất

Người dùng yêu cầu bảo mật được đặt lên hàng đầu. Mọi chặng storefront, quản trị, thanh toán và CSKH phải có thiết kế quyền và kiểm chứng ranh giới truy cập trước khi phát hành. Đây là yêu cầu đã chốt, không phải giả định hoặc kết quả kiểm định hiện trạng.

- Tách khách hàng công khai khỏi tài khoản nội bộ; quyền tối thiểu, từ chối mặc định và kiểm quyền ở Backend theo tài nguyên/chi nhánh/doanh nghiệp.
- Bảo vệ phiên đăng nhập và thao tác thay đổi dữ liệu; chống truy cập đơn hàng, địa chỉ, hội thoại và tệp của người khác. Luồng SSE phải xử lý thu hồi phiên và thay đổi quyền.
- Giá và tổng tiền tính tại server; payment/hoàn tiền cần xác thực provider, đúng số tiền/tiền tệ, trạng thái hợp lệ và chống trùng. Không lưu số thẻ/CVV hoặc dùng biên lai/redirect để tự đánh dấu đã trả tiền.
- Secret chỉ ở môi trường máy chủ được cấp quyền; hạn chế dữ liệu cá nhân trong log, export, cache, thông báo và ngữ cảnh AI. Không tự chia sẻ session cho toàn bộ subdomain.
- Upload có giới hạn, kiểm định dạng, lưu riêng và kiểm quyền tải; bảo vệ API công khai khỏi dò tài khoản/đơn, spam, upload hoặc giữ hàng gây cạn tài nguyên.
- Thay quyền, đổi tài khoản nhận tiền, hoàn tiền và hành động quản trị nhạy cảm có audit/kiểm soát phù hợp; không tắt bảo vệ để làm một luồng trông hoàn tất.
- Có kiểm thử quyền chéo, phiên bị thu hồi, thanh toán giả/lặp/sai tiền và tệp trái quyền ở phần liên quan. Không bật chức năng có lỗi truy cập/ghi nhận tiền trái phép; có backup/khôi phục và quản lý cập nhật dependency.
- Quyền chủ doanh nghiệp xem toàn bộ CSKH không áp dụng tự động cho tin nhắn riêng nội bộ. Không cam kết “an toàn tuyệt đối” khi chưa có căn cứ.

## Phạm vi được yêu cầu

- Website công khai trưng bày sản phẩm, ảnh, giá, lượt mua, đánh giá, giỏ hàng và checkout.
- Đặt mua để nhận tại chi nhánh, bao gồm yêu cầu đặt trước khi chi nhánh chưa có hàng.
- Đặt giao hàng tới địa chỉ khách hàng.
- Chỉ thanh toán trước qua chuyển khoản/QR hoặc thẻ Visa; không COD.
- Tự động đưa giao dịch online hợp lệ vào Retail để quản trị và phân tích.
- Menu quản lý website trong Retail mở khu vực quản trị ở tab/cửa sổ mới; admin toàn phạm vi, quản lý theo cửa hàng được giao.
- Chat chăm sóc khách hàng: chủ doanh nghiệp xem toàn bộ kênh hỗ trợ, quản lý chỉ phạm vi được giao. Chính sách này áp dụng cho kênh CSKH, không thay quyền riêng tư hội thoại nội bộ.
- Tên miền tương lai người dùng nêu là `reatail.vn`; storefront chạy subdomain. Chưa kiểm tra tính khả dụng hoặc sở hữu tên miền.

## Hiện trạng đối chiếu source

- Có Next.js Web, Expo Mobile và FastAPI Modular Monolith.
- Có sản phẩm, tồn kho/sổ kho, điều chuyển, bán hàng vận hành, khách hàng và phạm vi chi nhánh.
- `StockBalance` có số lượng giữ chỗ; điều này chưa chứng minh đã có reservation checkout kèm expiry và xử lý cạnh tranh.
- `OperationalSaleOrder` hiện ràng buộc thanh toán ở chế độ `MANUAL_RECORD_ONLY_NO_LIVE_BANK`, phương thức/trạng thái thủ công. Không thể gọi luồng này là thanh toán Visa/ngân hàng live.
- Có messaging nội bộ; `MsgConversation` hiện hỗ trợ DIRECT/STORE_GROUP/EXEC_GROUP/WORK_THREAD/ANNOUNCEMENT và thành viên là người dùng nội bộ. Chưa phải mô hình khách hàng–CSKH có customer principal và phân quyền công khai.
- Chưa tìm thấy ứng dụng `apps/storefront` hoặc module checkout/payment thương mại hoàn chỉnh trong phạm vi khảo sát này. Đây là kết luận đọc source, không phải kiểm thử toàn bộ runtime.

## Kiến trúc đề xuất

Một repository, hai giao diện chính và một Backend chung:

```text
apps/
  web/          Retail + khu vực website-admin có layout riêng
  storefront/   Website bán hàng công khai
  mobile/       Ứng dụng Mobile hiện có
services/
  api/          FastAPI duy nhất; tái sử dụng các module nghiệp vụ
```

Ban đầu menu "Quản lý website" mở `/website-admin` trong tab mới của Web hiện hành. Không cần thêm app admin và cơ chế SSO xuyên subdomain ngay. Chỉ tách thành `apps/commerce-admin` khi có nhu cầu triển khai/phát triển riêng đã được chứng minh.

Backend bổ sung miền commerce theo tiến độ thực tế: catalog công khai, giỏ hàng, checkout/đơn online, payment, fulfillment/pickup và hỗ trợ khách hàng. Không nhân đôi danh mục, kho hay tính toán tài chính vốn có.

```mermaid
flowchart TB
    C["Khách hàng"] --> S["Storefront công khai"]
    Staff["Chủ DN / Quản lý"] --> R["Retail / Website Admin"]
    S --> API["FastAPI chung — API công khai và API nội bộ tách quyền"]
    R --> API
    API --> PG[("PostgreSQL: Sản phẩm · Kho · Đơn · Payment · CSKH")]
    API --> PSP["Cổng thanh toán / Ngân hàng"]
    PSP -->|"Webhook đã xác thực + chống trùng"| API
    API --> Fulfill["Chuẩn bị nhận tại cửa hàng / Giao hàng"]
    Fulfill --> Ledger["Nghiệp vụ bán hàng và sổ kho"]
    Ledger --> Worker["Sự kiện bền vững + Worker đồng bộ"]
    Worker --> BI["Retail Analytics / Lakehouse / Dashboard / AI"]
```

Một nguồn dữ liệu nghiệp vụ; không để storefront tạo số liệu rồi yêu cầu người dùng nhập CSV trở lại Retail.

## Danh mục công khai và quyền quản trị

- Danh mục/SKU/thuộc tính chuẩn do cấp có quyền quản lý toàn chuỗi duy trì.
- Mỗi chi nhánh có listing: bật/tắt bán online, khả năng nhận đơn, giờ nhận hàng, tồn có thể bán, mức giá theo chính sách, thời gian chuẩn bị và phạm vi giao hàng.
- Quản lý chỉ chỉnh listing và vận hành cửa hàng được giao; quyền đổi giá phải theo chính sách/phê duyệt hiện hành.
- Không cho xóa SKU đã có lịch sử giao dịch. Ngừng hiển thị/ngừng bán thay cho xóa lịch sử.
- Giá checkout tính ở server và lưu snapshot theo dòng đơn. Thay đổi giá sau đó không sửa đơn đã chốt.
- Lượt mua/đánh giá lấy từ giao dịch hợp lệ; không tự tăng số, tạo review giả hoặc tính giỏ hàng là đã mua.
- Tùy chỉnh website gồm banner, menu, khối trang chủ, nội dung, theme và chính sách trong schema được kiểm soát; không phải cho nhập script/HTML tùy ý.

## Đặt hàng và giữ chỗ

Tách ba hình thức:

1. Có hàng: giữ chỗ để khách thanh toán, chuẩn bị và nhận ở cửa hàng.
2. Chi nhánh thiếu nhưng nơi khác có: xác nhận điều chuyển/nguồn cung, báo thời gian nhận; chỉ hẹn sẵn sàng khi hàng đã về đúng địa điểm.
3. Toàn chuỗi thiếu: yêu cầu đặt trước, xác nhận khả năng cung ứng và thời gian trước khi thu tiền theo chính sách được chốt.

Đề xuất bản đầu một đơn thuộc một cửa hàng xử lý. Khi giỏ không được một cửa hàng phục vụ trọn vẹn, đề xuất đổi nơi nhận/bỏ mặt hàng hoặc tách đơn có xác nhận rõ; không tự tách tiền/đơn ngầm.

Tồn có thể bán phải loại trừ số giữ chỗ, phần không đủ điều kiện bán, hàng cách ly/quá hạn theo mô hình hiện hành. Hàng đang điều chuyển không được coi là sẵn có tại đích.

Reservation checkout cần transaction/khóa hoặc cập nhật có điều kiện chống bán vượt tồn, chủ sở hữu, hạn giữ, release khi hết hạn/hủy và cơ chế kiểm tra lại khi nhận webhook thanh toán muộn. Chỉ có cột `reserved_quantity` là chưa đủ.

## Thanh toán và ghi nhận

Giữ riêng trạng thái đơn, trạng thái thanh toán và trạng thái giao/nhận hàng. Đề xuất các trục:

- Payment: UNPAID/PENDING/PAID/FAILED/EXPIRED/REFUND_PENDING/PARTIALLY_REFUNDED/REFUNDED; giải quyết giao dịch trùng hoặc tranh chấp theo năng lực provider.
- Fulfillment: WAITING_STOCK/PREPARING/READY_FOR_PICKUP/PICKED_UP hoặc READY_TO_SHIP/SHIPPED/DELIVERED; có hủy/trả phù hợp.
- Một đơn có thể có nhiều lần thử thanh toán nhưng không được ghi nhận bán/thu tiền trùng.

QR phải gắn mã tham chiếu/đúng số tiền và được đối chiếu qua tích hợp có xác thực. Hình QR hoặc ảnh biên lai không tự chứng minh tiền đã vào. Visa dùng trang/SDK của provider, ứng dụng không lưu số thẻ/CVV.

Chỉ webhook/đối soát server hợp lệ được cập nhật PAID. Không tin trang redirect "thành công" của trình duyệt. Kiểm chữ ký, merchant, tiền tệ, số tiền, mã đơn, event/giao dịch trùng. Có công việc đối soát khi webhook mất/chậm.

Thẻ/ngân hàng có thể phát sinh phí tùy nhà cung cấp; cần merchant onboarding, hợp đồng/tài khoản và cấu hình môi trường thật trước khi bật thu tiền live. Chưa chọn nhà cung cấp trong đề xuất này.

Đề xuất tách chỉ số:

- Giá trị đơn đã thanh toán/tiền đã thu: tăng sau khi payment được xác nhận.
- Doanh thu bán hàng hoàn tất: ghi nhận tại mốc hoàn thành đã được chốt (đề xuất khách nhận hàng/giao thành công).
- Đơn đặt trước chưa giao, nghĩa vụ hoàn tiền, phí cổng thanh toán, phí vận chuyển và thuế theo dõi riêng, không tự coi tất cả tiền nhận là lợi nhuận.
- Hoàn/trả cập nhật điều chỉnh có chứng từ, không xóa giao dịch gốc hoặc trừ kép.

Mốc doanh thu cuối cùng cần đối chiếu chính sách KPI của Retail, không thay lịch sử tự động.

## Tích hợp số liệu Retail

Đơn online có định danh ổn định, kênh ONLINE, cửa hàng xử lý và địa điểm xuất kho/nhận hàng riêng nếu khác nhau. Quy tắc quy doanh thu không đếm hai lần cho chi nhánh nguồn hàng và chi nhánh giao khách.

Trong transaction lưu sự kiện/record đồng bộ bền vững; worker chuyển tới nghiệp vụ bán hàng/kho và dữ liệu phân tích theo idempotency. Không chỉ phát sự kiện RAM rồi coi đã đồng bộ.

Dashboard vận hành có thể thấy trạng thái payment/đơn ngay sau commit; phân tích Gold cập nhật sau worker với thời điểm publish rõ. Không hứa toàn bộ Lakehouse tức thời. Có retry, đối soát và trạng thái lỗi.

Không phân loại mọi đơn ONLINE thành REAL_DATA: giao dịch kiểm thử và giao dịch live phải giữ provenance, không làm nhiễm KPI kinh doanh live.

## CSKH

Kênh hỗ trợ bên ngoài tách khỏi chat nội bộ, có customer identity/session và quyền riêng:

- Khách chỉ xem hội thoại/đơn của mình.
- Cấp có quyền hỗ trợ toàn chuỗi được xem toàn bộ kênh CSKH theo yêu cầu người dùng.
- Quản lý chỉ xử lý hội thoại thuộc cửa hàng được giao.
- Hỏi chung chưa chọn cửa hàng vào hàng đợi chung do cấp có quyền tiếp nhận, không phát cho mọi quản lý.
- Chuyển chi nhánh/đổi người phụ trách có audit và kiểm lại quyền lịch sử/tệp.
- Nội dung nội bộ của nhân viên không được đưa sang phần khách nhìn thấy.
- Thẻ đơn hàng phải render theo quyền người đọc, không lộ giá vốn/lãi gộp/ghi chú nội bộ.
- Tái sử dụng SSE, upload và UI primitives hiện có; không thêm khách thành `branch_staff` để dùng chat.

Quyền đọc toàn bộ CSKH không thay chính sách DIRECT nội bộ chỉ đúng thành viên mới được đọc.

## Tên miền đề xuất

Giữ nguyên tên miền người dùng nêu là `reatail.vn` trong ví dụ, chưa xác minh sở hữu:

- Retail và khu quản trị: `reatail.vn` và `reatail.vn/website-admin`.
- Storefront: `shop.reatail.vn`.
- Nếu sau này tách admin thành app độc lập: có thể `admin.shop.reatail.vn`.

Hiện chưa mua/cấu hình DNS. `https://retail.ducnamdev.site` vẫn là đích triển khai đã chốt cho tới khi có yêu cầu chuyển chính thức. Domain mới là cấu hình định tuyến, không phải lý do tách database hay Backend. Cấu hình session, Origin/CORS, callback thanh toán và SEO cần thay đúng lúc chuyển.

## Lộ trình đề xuất

1. Chốt nguồn dữ liệu, quyền, listing, mô hình đơn/giữ chỗ và chính sách thu tiền/hoàn tiền.
2. Catalog công khai, trang sản phẩm/chi nhánh, giỏ hàng và admin website theo quyền.
3. Checkout một cửa hàng, pickup hàng có sẵn, QR xác nhận qua provider, đồng bộ và hủy/hoàn cơ bản.
4. Giao tận nơi trả trước, phí/phạm vi giao hàng, tracking, Visa và xử lý ngoại lệ.
5. Đặt trước/điều chuyển liên chi nhánh và mốc hẹn nhận.
6. CSKH ngoài hệ thống, thông báo, review sau mua, chỉ số chuyển đổi và AI hỗ trợ theo dữ liệu được phép.

Không triển khai thành sàn nhiều nhà bán ở giai đoạn này. Kênh bán trực tiếp của một chuỗi là phạm vi phù hợp hơn với đồ án hỗ trợ phân tích và quyết định bán lẻ; storefront cung cấp thêm dữ liệu phát sinh có nguồn gốc.

## Các lựa chọn cần chốt trước code phần tương ứng

- Tên miền chính xác: `reatail.vn` hay một cách viết khác, sau đó kiểm tra khả dụng/sở hữu.
- Nhà cung cấp QR/thẻ, tài khoản merchant và chi phí.
- Thời điểm thu tiền với đơn chờ bổ sung hàng, thời hạn hủy/giữ hàng/khách không đến nhận.
- Mốc ghi nhận doanh thu và quy doanh thu cho cửa hàng xử lý.
- Phí, địa bàn, đơn vị vận chuyển và cách xử lý giao thất bại.
- Giá toàn chuỗi hay theo chi nhánh; quyền điều chỉnh của quản lý.
- Một đơn một chi nhánh trong bản đầu hay phải có chia đơn ngay.
- Đăng nhập khách/đặt hàng không tài khoản, xác minh điện thoại và chính sách dữ liệu cá nhân.

Chỉ phân tích và ghi tài liệu trong tác vụ này; chưa code, chạy thanh toán hoặc triển khai storefront.

## Bổ sung nghiệp vụ đề xuất — Chưa chốt triển khai

Các mục sau bổ sung cho ý tưởng storefront theo câu hỏi tiếp theo của người dùng. Đây là đề xuất để ưu tiên, không tự mở rộng toàn bộ thành phạm vi đã được duyệt.

### Nhóm P0 — Cần có để một luồng bán trả trước vận hành đầy đủ

1. **Cam kết phục vụ của chi nhánh:** Cấu hình giờ hoạt động, ngày nghỉ, thời gian chuẩn bị, giờ chốt nhận đơn và phạm vi giao. Chỉ hiện lịch nhận/giao có khả năng thực hiện. Có trạng thái tạm ngừng nhận đơn kèm cách xử lý đơn đã nhận; không tự hủy đơn đã thanh toán khi quản lý tắt bán online.
2. **Giữ hàng và chờ thanh toán:** Giỏ hàng không mặc nhiên giữ kho. Khi bắt đầu checkout mới tạo reservation có hạn; hiển thị thời hạn. Đơn hết hạn được giải phóng đúng một lần. Tiền đến muộn chuyển sang đối soát để tái xác nhận khả năng giao hoặc hoàn tiền, không tự giao một đơn đã hủy.
3. **Ngoại lệ đặt trước:** Phân biệt hàng có tại chi nhánh khác với chưa có toàn chuỗi. Hẹn nhận phải dựa trên nguồn/điều chuyển đã xác nhận. Khi trễ hẹn, cho khách đồng ý ngày mới hoặc hủy/hoàn theo chính sách. Không thay sản phẩm, đổi chi nhánh nhận hoặc tăng giá sau khi khách trả tiền nếu chưa được khách chấp nhận.
4. **Nhận hàng và khách không đến:** Mã nhận dùng một lần, kiểm tra quyền người nhận/ủy quyền nếu có. Có thông báo sẵn sàng, nhắc nhận, yêu cầu đổi lịch và quá hạn nhận. Không tự coi khách không đến là đã giao xong hoặc mất quyền hoàn tiền; quy tắc xử lý phụ thuộc loại hàng và chính sách đã công bố.
5. **Hủy/đổi trả/hoàn tiền một phần:** Luồng yêu cầu → xét điều kiện → nhận/kiểm hàng nếu cần → quyết định → hoàn tiền → xác nhận provider. Hỗ trợ theo dòng hàng/số lượng; phân bổ giảm giá, phí giao và thuế theo chính sách rõ. Tiền hoàn không vượt phần thực nhận chưa hoàn; chống hoàn trùng. Hàng trả chỉ nhập lại số lượng đủ điều kiện bán, phần hỏng vào cách ly. Chấp nhận trả hàng và hoàn tiền là hai trạng thái khác nhau.
6. **Đối soát tiền và phí:** Theo dõi số khách trả, giao dịch provider, phí, hoàn tiền, số dự kiến và thực tế về tài khoản; phân biệt PAID với SETTLED. Có hàng đợi xử lý thiếu/thừa tiền, giao dịch trùng, giao dịch không khớp và tranh chấp theo khả năng provider. Không ghi nhận phí hai lần hoặc coi mọi tiền thu là lãi.
7. **Giao hàng không thành công:** Ghi lý do, số lần liên hệ/giao lại theo chính sách và trạng thái hàng trả về. Không nhập kho ngay khi shipper báo thất bại nếu hàng chưa về. Quyền hoàn phí/giao lại và người chịu phí phải được chốt; không tự chuyển sang COD.
8. **Truy xuất đơn và hỗ trợ:** Trang tra cứu khách chỉ xem đơn của mình; mã đơn cộng thông tin dễ đoán không đủ để mở dữ liệu nhạy cảm. Trạng thái và lịch sử rõ ràng, thông báo không gửi trùng. Chat có thể chuyển thành phiếu hỗ trợ: phân loại, người phụ trách, trạng thái, hạn phản hồi cấu hình và chuyển cấp; ghi chú nội bộ tách khỏi nội dung khách nhìn thấy.

### Nhóm P1 — Hoàn thiện bán lẻ đa chi nhánh sau luồng P0

9. **Phương án thay thế khi thiếu hàng:** Đề xuất sản phẩm/biến thể tương đương, nơi nhận khác hoặc tách đơn. Khách chủ động đồng ý; lưu bằng chứng và giá mới. Nếu rẻ hơn thì hoàn chênh; đắt hơn cần thanh toán bổ sung hợp lệ. Không đổi lén sản phẩm đã đặt.
10. **Quản lý lô và hạn dùng khi bán online:** Với ngành hàng có hạn dùng, loại hàng hết hạn/cách ly khỏi số có thể bán, chọn lô phù hợp quy tắc xuất kho và thời gian giao. Chính sách số ngày hạn còn lại tối thiểu phải cấu hình theo nhóm hàng; không tự bịa con số hoặc cam kết khi thiếu dữ liệu lô. Hàng cận hạn bán riêng cần công bố đúng thông tin, không đánh tráo lô.
11. **Giá và khuyến mãi theo phạm vi:** Giá toàn chuỗi/chi nhánh có quyền chỉnh rõ; coupon/giảm theo đơn hoặc sản phẩm có điều kiện, hiệu lực, giới hạn sử dụng và quy tắc cộng dồn. Tính ở server, lưu snapshot giá/giảm theo dòng, chống vượt quota đồng thời. Hoàn trả phân bổ đúng phần giảm, không tạo lợi dụng hoàn tiền nhiều hơn số đã trả.
12. **Đánh giá sau mua:** Chỉ khách có giao dịch đủ điều kiện mới đánh giá, gắn với sản phẩm và giao dịch của mình. Có phản hồi của cửa hàng, báo cáo nội dung và lịch sử kiểm duyệt. Không cho quản lý sửa lời đánh giá của khách hoặc xóa nhận xét hợp lệ chỉ vì tiêu cực. Thông tin đã mua và lượt mua phải tính theo quy tắc rõ, xử lý hoàn/trả nhất quán.
13. **Xuất bản nội dung có kiểm soát:** Banner, trang sản phẩm/chính sách có nháp, xem trước, xuất bản và phục hồi phiên bản. Quản lý chỉ chỉnh nội dung địa phương trong quyền; nội dung chung do cấp toàn chuỗi quản lý. Ngừng bán không làm mất quyền tra cứu đơn cũ.
14. **Chứng từ và yêu cầu hóa đơn:** Lưu thông tin xuất hóa đơn cần thiết theo mục đích và quyền; phân biệt biên nhận đơn/thanh toán với hóa đơn điện tử đã phát hành. Chỉ gọi là phát hành hóa đơn điện tử khi có tích hợp nhà cung cấp hợp lệ thực sự; không tự tạo PDF rồi khẳng định đó là hóa đơn đã phát hành.

### Nhóm P2 — Tăng giá trị phân tích sau khi có dữ liệu đủ tin cậy

15. **Phễu mua hàng và mất doanh số:** Theo dõi xem sản phẩm → thêm giỏ → bắt đầu checkout → thanh toán → nhận hàng. Tỷ lệ có định nghĩa mẫu số/cửa sổ/khử trùng bot rõ. Theo dõi khách bỏ giỏ, hủy và giao thất bại theo lý do; nhu cầu đặt trước và hỏi hàng hết được ghi như tín hiệu nhu cầu, không coi mọi lượt xem là doanh số chắc chắn bị mất.
16. **Hiệu quả chi nhánh và lợi nhuận đóng góp kênh online:** Phân tích thời gian xác nhận/chuẩn bị, tỷ lệ hủy do thiếu hàng, giao/nhận đúng hẹn, hoàn tiền và xử lý hỗ trợ. Tách lãi gộp với phần đóng góp sau phí cổng thanh toán/đóng gói/hỗ trợ giao hàng khi có đủ chi phí. Không gọi đó là lợi nhuận ròng nếu thiếu chi phí chung và vận hành khác.
17. **AI giải thích nguyên nhân và hỗ trợ:** Gợi ý nhập hàng từ nhu cầu có bằng chứng, cảnh báo chi nhánh nhận đơn vượt khả năng, tóm tắt lý do hủy/hoàn. AI chỉ khuyến nghị, không tự đổi giá, hủy đơn, hoàn tiền hoặc gửi nội dung thay người phụ trách nếu chưa có thao tác xác nhận hợp lệ.
18. **Khách hàng thân thiết và mua lại:** Điểm/ưu đãi và quyền liên hệ marketing chỉ triển khai sau khi xác định công thức tích/hoàn điểm, xử lý hoàn trả, quyền xem dữ liệu và lựa chọn nhận tin. Không tự gửi tiếp thị từ lịch sử chat/địa chỉ giao hàng.

### Đợt đầu khuyến nghị

Chỉ ưu tiên một luồng hoàn chỉnh: chọn cửa hàng có hàng → giữ chỗ → QR xác nhận → chuẩn bị → mã nhận → bàn giao → số liệu Retail, kèm nhánh hết hạn/hủy/hoàn và CSKH. Sau đó bổ sung giao hàng/thẻ, đặt trước/điều chuyển và các nhóm P1/P2 phù hợp. Thời hạn giữ hàng/nhận hàng, phí, chỉ tiêu phản hồi và chính sách hoàn chưa được chốt trong phân tích này.
