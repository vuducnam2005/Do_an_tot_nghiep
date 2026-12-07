# Đặc tả Tổng quan điều hành — tham chiếu ảnh người dùng

> 2026-11-24. **TARGET_SPEC / NOT_IMPLEMENTED.** Người dùng muốn toàn bộ hệ thống trong bản đồ chức năng và một dashboard siêu tổng quan theo ảnh. Đây là đặc tả để thực hiện bằng các prompt trong [kế hoạch v4](PRODUCT_PLAN_V4.md), chưa phải giao diện đã được thay đổi.

![Ảnh tham chiếu người dùng](evidence/dashboard_reference_20261124/user-dashboard-reference.png)

## 1. Hướng thiết kế đã xác định

Dashboard là màn hình điều hành trung tâm tại `/dashboard`: giúp quản lý trả lời ngay tình hình kinh doanh, phần đang biến động, mức tin cậy của dữ liệu/dự báo, việc cần xử lý và nơi mở xem chi tiết. Dùng cấu trúc và phong cách ảnh tham chiếu: sidebar Navy, nội dung sáng, nhấn Cobalt/Teal, thẻ doanh thu chủ đạo, biểu đồ lớn và các vùng thông tin có phân cấp.

Giữ hệ thống Retail Signal trong `DESIGN.md`, font Be Vietnam Pro, logo hiện có, tokens sinh cho Tailwind và Lucide thống nhất. Không lấy ảnh làm lý do tạo palette/font thứ hai. Skill UI đã được tra: tìm design-system tổng quát trả mẫu landing page không phù hợp nên không áp dụng; tìm hẹp trả `data-dense-dashboard` và chart `Time-Series Forecast` phù hợp. Chọn grid số liệu rõ, đường thực tế liền/dự báo đứt và uncertainty band; màu/font cụ thể vẫn lấy từ tokens dự án. Chưa thay `DESIGN.md` hoặc CSS trong lượt lập kế hoạch.

Ảnh là tài liệu định hướng thị giác, không là nguồn số liệu hoặc bằng chứng hệ thống đã có chức năng đó. Ví dụ 1.240 sản phẩm, 97,4%, 98% confidence, 508.420.000đ dự báo, 542 bản ghi lỗi và cập nhật 15 phút trong ảnh đều phải thay bằng kết quả có nguồn. Trục doanh thu ngày phải khớp độ lớn dữ liệu thật; không chép trục “tỷ” của ảnh khi daily revenue đang ở đơn vị triệu.

## 2. Bố cục mục tiêu

1. **Sidebar có nhóm tác vụ:** Phân tích & vận hành; AI & quyết định; Dữ liệu; Hệ thống. Active state dễ nhận, thu gọn được trên desktop và drawer truy cập bàn phím trên mobile.
2. **Header gọn:** tiêu đề “Tổng quan kinh doanh”, mô tả ngắn, trạng thái trợ lý đúng khả năng thật, thông báo và tài khoản thật. Không hardcode số notification hoặc tự hiện “AI đang hoạt động” từ một flag không phản ánh readiness.
3. **Bộ lọc chung:** kỳ, cửa hàng, danh mục, sản phẩm, kênh, so kỳ, đơn vị tiền tệ nếu có nhiều đồng tiền hợp lệ, làm mới, xuất. Chỉ mở control có API và hành vi hoàn chỉnh; VND duy nhất hiển thị thành nhãn đơn vị, không làm dropdown lựa chọn giả.
4. **Dải ngữ cảnh dữ liệu:** kỳ và số ngày; nguồn/trạng thái xử lý; số giao dịch và số sản phẩm/danh mục; dữ liệu cập nhật lúc nào; mức đủ điều kiện dự báo.
5. **Sáu thẻ chỉ số mục tiêu:** doanh thu, đơn hàng, sản lượng, giá trị đơn trung bình, tăng trưởng so kỳ, sai số dự báo hoặc số dự báo có phạm vi đúng. Doanh thu là thẻ lớn Navy, còn lại là card sáng/icon nền màu có tiết chế.
6. **Hàng phân tích chính:** biểu đồ xu hướng chiếm khoảng 2/3; Top sản phẩm chiếm khoảng 1/3. Chuyển số đo doanh thu/đơn/sản lượng và grain ngày/tuần/tháng khi API hỗ trợ; không gắn forecast doanh thu vào trục số đơn/sản lượng.
7. **Hàng phân tích bổ sung:** donut/cơ cấu theo danh mục; hiệu suất cửa hàng; việc/đề xuất ưu tiên; quality summary và forecast summary. Card không cần ép cùng chiều cao nếu gây khoảng trống lớn.
8. **Vùng mở rộng/chi tiết bên dưới:** cảnh báo/bất thường, mục tiêu, hàng cần bổ sung, tiến trình xử lý, hoạt động người dùng theo quyền; mở module chuyên sâu khi cần, tránh nhồi toàn bộ tính năng vào một màn hình không đọc được.

Không hứa mọi widget đều nằm trên một màn hình ở mọi cỡ thiết bị. Tối ưu vùng nhìn đầu cho 1440/1920px, vẫn cuộn tự nhiên; tablet/mobile tái bố cục và ưu tiên KPI→trend→việc cần xử lý.

## 3. Hợp đồng từng khối với nguồn và hành vi

| ID | Khối mục tiêu | Nguồn/cách tính và điều kiện | Tương tác | Prompt chính |
|---|---|---|---|---|
| D01 | Sidebar/Header/brand | Nav có quyền và capability đã triển khai; session thật | Điều hướng, tài khoản, thu gọn/drawer | 02/05/45 |
| D02 | Kỳ phân tích và scope | Date range/calendar, dimension hợp lệ từ Backend, quyền được kiểm lại | Apply/reset, URL lưu filter, back/forward đúng | 03/04/05 |
| D03 | Nguồn, khối lượng, cập nhật | Snapshot/job/source metadata thật; transaction lines khác số đơn | Mở nguồn/job/quality được phép | 02/09/10/11 |
| D04 | Sáu thẻ chỉ số | Revenue=sum line đúng contract, orders=count distinct theo source, units=sum quantity, AOV=rev/orders; compare denominator hợp lệ | Drill-down giữ filter/snapshot | 02/03/04/12 |
| D05 | Sai số/chất lượng dự báo | Metric/evaluation artifact đúng target/horizon/period; không gọi `100-WAPE` là accuracy | Mở đánh giá dự báo bằng nhãn dễ hiểu | 02/15/16/17 |
| D06 | Xu hướng thực tế/so kỳ/dự báo | Sales snapshot và forecast cùng source/scope; comparison aligned date keys | Tooltip, legend, đổi số đo/grain, zoom nếu thực hiện đầy đủ | 02/04/15/16 |
| D07 | Top sản phẩm | Xếp hạng toàn tập lọc phía Backend, số lượng/doanh thu cùng kỳ | Click mở sản phẩm/báo cáo, sort thật, xem đủ danh sách | 02/04/12 |
| D08 | Cơ cấu danh mục | Revenue share trên cùng tập; denominator zero có empty state | Click category cập nhật filter/drilldown | 02/04/12 |
| D09 | Hiệu suất cửa hàng/kênh | Sales có định danh cửa hàng/channel mapping hợp lệ; không lấy inventory location làm doanh thu chi nhánh | So/store drill-down cùng scope và quyền | 05/12/45 |
| D10 | Khuyến nghị/việc cần làm | Decision rules/proposals có evidence; mức ưu tiên khác xác suất đúng | Xem căn cứ, giao việc/duyệt đúng quyền khi flow có | 02/19/25/30 |
| D11 | Chất lượng dữ liệu | Counts từ report cùng batch/snapshot hoặc nêu phạm vi khác; công thức tỷ lệ công khai | Mở lỗi/report, xem freshness | 02/11 |
| D12 | Dự báo tóm tắt | Horizon/ngày bắt đầu-kết thúc thật, tổng tiền và interval metadata từ artifact | Mở forecast với scope hợp lệ | 02/15/16/17 |
| D13 | Bất thường/cảnh báo/inbox | Anomaly/alert event có rule/model version, severity và status | Read/resolve/assign không nhầm nhau | 18/19 |
| D14 | Xuất báo cáo | Bộ lọc và expected snapshot token; format đang hỗ trợ thật | Preview/download CSV/XLSX/PDF theo quyền | 04/13 |
| D15 | Cá nhân hóa dashboard | Owner/layout/widget config, quyền và source version | Save/reset/reorder/share có ACL | 14 |
| D16 | Refresh và thời gian | User refresh/request cancellation; schedule/poll được cấu hình riêng và đo được | Làm mới thật, ngăn stale response đè filter mới | 02/04/09 |
| D17 | Pipeline/data readiness | Job states/readiness phản ánh quá trình thật | Xem tiến độ/thử lại đúng quyền | 09/10/11/17 |
| D18 | Tồn kho/nhập hàng/lợi nhuận | Ledger/cost snapshots và data coverage đầy đủ | Đi đến movement/PO/profit/return scoped | 26/27/28/29/30 |
| D19 | Trợ lý và nguồn trả lời | Metric refs/tool results, conversation ACL | Hỏi từ widget, mở căn cứ đã dùng | 20/21/22/23 |
| D20 | Mục tiêu và kết quả quyết định | Target/kỳ/đơn vị; proposal/outcome linkage có timestamp | Tạo/chỉnh theo quyền, xem tiến độ/kết quả | 12/25/45 |

## 4. Quy tắc số liệu quan trọng

- “So kỳ trước” phải nêu loại so sánh: kỳ liền trước cùng độ dài hay cùng kỳ năm trước. Không đổi chú giải qua lại mà giữ nguyên số. Ngày/tháng thiếu, năm nhuận, timezone và kỳ trước revenue=0 có contract; phần trăm có thể chưa xác định thay vì Infinity/100% bịa.
- Card growth không thay đổi ý nghĩa vì chuyển bộ lọc. Filter chọn ở UI phải được Backend áp vào mọi khối có liên quan; widget không hỗ trợ scope đó thể hiện không áp dụng hoặc ẩn, không tiếp tục bày số toàn hệ thống như số của cửa hàng.
- `WAPE=12,04%` từ một phiên bản thực nghiệm không là “độ chính xác 87,96%”. Nhãn UI đề xuất “Sai số dự báo”; chú giải tiếng Việt giải thích đây là sai số kỳ đánh giá. Không lộ tên model/mã giao thức thô trên sản phẩm.
- Giữ nominal confidence level từ artifact đang dùng, ví dụ 80% nếu đó là mức đã hiệu chuẩn, không tự đổi legend thành 95% để giống ảnh. Không biến empirical coverage thành xác suất đạt doanh thu. Calibration và Holdout Test phải mô tả đúng source/artifact.
- Không hiển thị 30 ngày dự báo từ H=7. V4 có prompt để xây H14/H30 sau; trước đó card/biểu đồ dùng ngày và horizon thực tế. Ngày forecast được neo cutoff source, không chạy theo đồng hồ bằng cách đổi nhãn cũ.
- Khuyến nghị không có cơ sở xác suất thì dùng “Cần ưu tiên/Cần xem xét” hoặc score có công thức đã đặc tả, không 98%/95%/92% ngẫu nhiên. Mọi lượng điều chuyển/đặt mua cần dữ liệu tồn/lead time/safety stock/MOQ và xác nhận đúng quyền.
- Tỷ lệ chất lượng phải tính với mẫu số đúng cùng report. Không trộn Silver của batch cũ, Gold toàn kỳ và lỗi mới để tạo 99,6%. Last refreshed của trình duyệt khác last published của dữ liệu.
- Provider configured/generation enabled chưa chứng minh một lần Gemini live vừa thành công; trạng thái hiển thị cần nhãn phù hợp và thời hạn quan sát. Không gọi Gemini trả phí chỉ để làm badge xanh hoặc mỗi lần mở dashboard.
- Có thể polling để kiểm cập nhật UI, nhưng chỉ ghi “nguồn tự cập nhật 15 phút” khi scheduler/source sync đã thực hiện. Không giữ spinner/ticker để tạo cảm giác real-time giả.

## 5. Kiến trúc đọc dashboard

Ưu tiên tái sử dụng repository/service/DTO hiện có. Có thể thêm endpoint tổng hợp đọc như `GET /api/v1/dashboard/overview` khi cần; đây là đề xuất, không có sẵn do đặc tả này. Mọi phép tính nằm ở Python/SQL, UI chỉ format và hiển thị.

Response cần period/filters/applied scope/permissions, source identities/watermarks, currency, metadata từng khối và trạng thái độc lập. Pin một Sales snapshot cho các khối doanh thu/Top/category; dữ liệu tồn và model có watermark riêng, không giả mọi nguồn là một transaction snapshot. Kiểm source forecast trước ghép; lỗi AI/forecast không làm mất KPI số học đã tải được.

Kiểm quyền Backend theo từng nguồn/widget; không prefetch Sales details/AI/quality cho vai trò không có quyền. Không trả cache dùng chung khi thiếu user/role/scope/tenant/version trong key; dữ liệu nhạy cảm giữ no-store khi chưa có cache policy đúng.

Filters có query contract typed, bounds và cancellation/debounce hợp lý, tránh stale request overwrite. Save layout là trạng thái UI, không sửa dữ liệu kinh doanh. Export phải dùng cùng filter/snapshot hoặc trả conflict để tải lại.

## 6. Điều hướng mục tiêu và cách xuất hiện theo đợt

| Nhóm | Các màn hình cần có khi hoàn thành |
|---|---|
| Phân tích & vận hành | Tổng quan; Phân tích; Báo cáo; Chất lượng dữ liệu; Dữ liệu bán hàng; Sản phẩm; Kho; Nhập hàng; Khách hàng; Chi nhánh & cửa hàng; Cảnh báo |
| AI & quyết định | Dự báo; Phát hiện bất thường; Trợ lý phân tích; Hỗ trợ quyết định; Mô phỏng phương án; Đề xuất bổ sung hàng; Gợi ý sản phẩm; Quản lý dự báo |
| Dữ liệu | Kho dữ liệu; Tiến trình xử lý; Định nghĩa chỉ số; Từ điển dữ liệu; Kết nối dữ liệu |
| Hệ thống | Người dùng & phân quyền; Cài đặt; Nhật ký hoạt động; Quản trị tổ chức/thuê bao nếu đã triển khai |

Các nhãn “Bronze/Silver/Gold”, “Semantic KPI”, “Pipeline”, “Model” trong ảnh được đổi sang tiếng Việt dễ hiểu trên UI. Thuật ngữ kỹ thuật vẫn dùng đúng trong docs/API/context; không đưa raw path/checksum/stack trace lên sản phẩm.

Không thêm một lúc 25 menu trỏ vào placeholder. Khi một module hoàn tất end-to-end mới đưa entry theo quyền. “Chưa có dữ liệu” chỉ dùng cho tính năng đã thực hiện nhưng nguồn trống, không dùng để che route chưa code. Người dùng vẫn có bản đồ đầy đủ trong kế hoạch để theo dõi phần chưa xây.

## 7. Bốn mốc hoàn thiện dashboard

- **Wave A — Prompt 02:** Shell/sidebar/header và overview đẹp theo ảnh với nguồn hiện có: revenue/orders/units/AOV khi có contract, trend/Top/category, quality/forecast/decision summary đủ quyền và scope. Không chờ hoàn tất toàn hệ thống mới nâng UI.
- **Wave B — Prompt 03–05:** metric dùng chung, kỳ/so kỳ/product/category/channel filters, chi nhánh khi mapping+quyền sẵn sàng; sáu cards chuẩn và đồng bộ drill-down/export.
- **Wave C — Prompt 11–30:** cắm dần quality/BI/model monitoring/anomaly/notification/conversation/scenario/decision/inventory theo capability đã hoàn tất.
- **Wave D — Prompt 45:** tích hợp toàn bộ widget phù hợp vai trò, hoàn thiện báo cáo/tác vụ/linkage và nghiệm thu source/snapshot/accessibility/performance; các nền tenant/mobile có quy trình kiểm riêng.

## 8. Nghiệm thu thị giác và sử dụng

Kiểm thật ở 1920×1080, 1440×900, 1280×800, 768×1024, 375×812; zoom 200%, reduced motion, keyboard/focus/drawer. Dùng font/tabular numbers, card/chart/table hierarchy đúng tokens; không ép chữ nhỏ để chụp vừa ảnh.

Kiểm mọi filter/reset/refresh/export/click drill-down/legend/compare, back/forward và request race. Có loading/empty/error riêng từng widget, số 0 thật khác missing/null; một nguồn lỗi có retry và không để số cũ trông như vừa cập nhật.

UI quan trọng phải có lint/typecheck/build và browser QA sau sửa cuối; Backend thay đổi phải có pytest. Screenshot từng viewport và kết quả kiểm lại sau sửa mới là evidence; một ảnh mockup không tính đã nối dữ liệu hay nghiệm thu. Lượt viết đặc tả này chưa chạy các kiểm thử ứng dụng đó.
