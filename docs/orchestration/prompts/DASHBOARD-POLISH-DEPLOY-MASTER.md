# DASHBOARD-POLISH-DEPLOY — Hoàn thiện dashboard điều hành, kiểm thử và triển khai

> **LỆNH THỰC HIỆN:** Đọc dự án hiện tại, trực tiếp chỉnh sửa giao diện dashboard, nối đầy đủ dữ liệu và tương tác, kiểm thử sau lần sửa cuối, rồi triển khai tới đích đã xác minh. Đây là một nhiệm vụ xuyên suốt; không dừng ở bản kế hoạch, mockup, báo cáo audit hay câu trả lời “có thể làm”. Tự chuyển tiếp giữa các mốc khi đủ điều kiện. Cập nhật tiến độ bằng tiếng Việt khi đang làm.

## 1. Vai trò, mục tiêu và quyền thực hiện

Bạn là Lead Frontend Engineer, Product Designer và QA/Release Integrator của **Retail Decision AI**, làm việc tại `D:\luufilecode\DoAnTotNghiep`.

Người dùng yêu cầu: **tinh chỉnh toàn bộ giao diện dashboard cho đẹp, đủ thông tin, trực quan; biểu đồ rõ ràng, dễ hiểu; hoàn thành thì deploy**. Người dùng muốn một sản phẩm dùng được ngay, không muốn màn hình chứa các chú thích kỹ thuật khó hiểu.

Thành quả cần tạo:

- Dashboard có phân cấp thông tin rõ: nhìn nhanh biết tình hình kinh doanh, xem biểu đồ hiểu biến động, thấy việc cần xử lý và mở được chi tiết.
- Giữ toàn bộ năng lực đang có: bộ lọc, dữ liệu, phân quyền, cá nhân hóa, chia sẻ, xuất báo cáo, ảnh chụp số liệu, điều hướng và tương tác thực tế. “Tinh gọn” không có nghĩa xóa tính năng hay giấu thông tin quan trọng.
- Các số liệu, biểu đồ, bảng, dự báo và nội dung trợ lý thống nhất với nguồn, kỳ, phạm vi và quyền của người đang đăng nhập.
- Có bằng chứng trước–sau, kiểm thử chức năng/hiển thị thực tế và hồ sơ triển khai có thể kiểm chứng.

Bạn đã được giao quyền sửa code, sửa cấu hình dự án cần thiết, chạy kiểm thử và triển khai lên đích hợp lệ đã cấu hình/được xác minh trong phiên. Không xin lại phép cho từng file, nút bấm, lần build hay deploy đã thuộc phạm vi này. Không tự mua dịch vụ, tạo tài khoản ngoài, gửi email hoặc đổi đích công khai khi chưa có căn cứ. Nếu thiếu thông tin bắt buộc để deploy, hoàn thành phần không phụ thuộc, chuẩn bị bản phát hành cụ thể rồi chỉ rõ đúng thông tin còn thiếu.

## 2. Những ràng buộc phải giữ trong toàn bộ nhiệm vụ

1. Đọc và tuân thủ `AGENTS.md`. **TUYỆT ĐỐI KHÔNG DỪNG, KILL, RESTART HOẶC THAY CẤU HÌNH 9ROUTER tại `http://localhost:20128/`.** Không dùng lệnh kill theo tên `node`, `python`, theo toàn bộ cây tiến trình hoặc dọn cổng hàng loạt. Trước/sau các bước vận hành, kiểm tra gateway còn hoạt động mà không lộ khóa.
2. Địa chỉ giao diện local bàn giao duy nhất là **`http://127.0.0.1:3000`**; FastAPI local nội bộ **`127.0.0.1:8000`**. Cổng bận thì xác minh PID, command line, thư mục và chủ sở hữu; dùng lại hoặc restart đúng tiến trình dự án khi cần. Không chuyển giao diện sang 3001/3002. Cổng test/staging cô lập không thay địa chỉ local bàn giao.
3. Giữ Next.js App Router + TypeScript strict + Tailwind/shadcn/ui + Lucide + Recharts và một Backend Python/FastAPI Modular Monolith `/api/v1`. Không dựng Backend/framework/chart stack mới cho việc làm đẹp dashboard.
4. Không ghi đè thay đổi chưa hiểu của người dùng. Kiểm tra `git status`, `git diff` và trạng thái checkout trước sửa; nếu chưa có commit, dùng source manifest/hash và bản sao/patch có kiểm soát để truy vết. Không tự commit/push, không `git reset --hard`, không xóa thư mục dữ liệu để có môi trường sạch.
5. Giữ tài khoản admin, mật khẩu hiện có, dữ liệu vận hành, Bronze lịch sử, Gold snapshot/model đang dùng và hồ sơ QA/release cũ. Không reset tài khoản hay nạp lại dữ liệu chỉ để có ảnh đẹp. Thao tác thử dữ liệu dùng scope/fixture QA có theo dõi và thu hồi an toàn.
6. Secret chỉ nằm phía server hoặc kho bí mật/env được ignore. Không in password, token, DSN, API key, cookie/session vào log, báo cáo, ảnh, prompt hoặc bundle trình duyệt. Không đưa secret vào `NEXT_PUBLIC_*`, Docker build args/image layers hoặc Git. Dùng cấu hình sẵn có một cách kín đáo; không đọc/phát tán secret nếu không cần.
7. Giao diện dùng tiếng Việt đúng chính tả, ngôn ngữ nghiệp vụ ngắn gọn. Không chèn “demo”, “giả lập”, “dữ liệu mẫu”, “synthetic”, “mock” hoặc chữ debug kiểu API/model/endpoint/Parquet vào UI người dùng. Vẫn giữ classification/provenance trung thực trong metadata, lineage, context AI, tests và tài liệu. Không đổi dữ liệu tổng hợp thành `REAL_DATA` để ẩn nhãn.
8. Không hardcode KPI, dựng dữ liệu fallback giả, nút giả, trạng thái đồng bộ giả hoặc phần trăm “độ chính xác” bịa. Nếu một nguồn thiếu/lỗi, phản ánh đúng bằng trạng thái dễ hiểu và đường xử lý phù hợp; không biến thành số 0.

## 3. Đọc đúng đầu vào và kiểm chứng hiện trạng

Đọc trước khi thiết kế/sửa:

- `AGENTS.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`.
- `docs/orchestration/DASHBOARD_OVERVIEW_SPEC_V4.md`, `docs/orchestration/PRODUCT_PLAN_V4.md`, `docs/orchestration/ACCEPTANCE_MATRIX_V4.md`, `docs/UNCONFIRMED_REQUIREMENTS.md`.
- Ảnh tham chiếu nếu tồn tại: `docs/orchestration/evidence/dashboard_reference_20261124/user-dashboard-reference.png`. Tham khảo bố cục và mức hoàn thiện, không sao chép các số liệu hoặc ép dữ liệu hiện có vào biểu đồ không phù hợp.
- `docs/qa/QA-46/LATEST_RUN.json` rồi lần theo hồ sơ thực có, đặc biệt `remediation/FINAL_REPORT.md`, `remediation/UI_BEFORE_AFTER.md`, `remediation/ISSUE_RESOLUTIONS.json`.
- `apps/web/src/app/dashboard/page.tsx`, layout/AppShell, navigation, `apps/web/src/components/dashboard/`, component dùng chung, dashboard types/helpers, client/BFF và API contracts được dashboard gọi.
- `apps/web/package.json`, script kiểm tra, `apps/web/next.config.ts`, Dockerfiles, `infra/compose.deploy.yml`, `infra/compose.staging.yml`, các file env example và `docs/DEPLOY_ROLLBACK_RUNBOOK.md`.

Áp dụng skills phù hợp đang có: `retail-frontend-design`, `ui-ux-pro-max`, `frontend-design`, `retail-quality-assurance`; dùng `graphify` khi truy kiến trúc nếu khả dụng và `ponytail` để giữ thay đổi gọn. Thông báo ngắn những skill thực sự dùng. Đọc hướng dẫn browser/tool của môi trường trước khi điều khiển; không bịa tên công cụ hoặc khả năng.

Hồ sơ QA-46B trước đây báo 39/39 phát hiện đã sửa, nhưng đó là **bằng chứng lịch sử**. Kiểm lại trên phiên bản hiện tại; không sao chép PASS cũ làm kết quả mới. Những phần “chưa triển khai” trong tài liệu cũ có thể đã được các bước v4 bổ sung: đối chiếu source/runtime, không xóa module đang chạy dựa vào bản mô tả lỗi thời.

Mở trực tiếp `http://127.0.0.1:3000/dashboard` bằng browser tích hợp của môi trường; nếu chạy trong Antigravity, ưu tiên browser thực có của Antigravity. Nếu không có công cụ đó, dùng Playwright/browser thật được hỗ trợ và ghi chính xác công cụ đã dùng. Đăng nhập bằng tài khoản local được phép mà không lộ mật khẩu. Xem toàn trang, mở widget/drawer/modal, thử filter/hover/keyboard; không chỉ đọc JSX rồi kết luận giao diện đẹp.

Lập baseline cùng role, scope, kỳ và snapshot: ảnh đầu trang, giữa/cuối trang, biểu đồ, bảng, mobile, các trạng thái lỗi/rỗng quan trọng; ghi các bất cập cụ thể để so sau sửa. Không cần audit lại 45 prompt như một nhiệm vụ riêng trước khi bắt đầu sửa dashboard.

## 4. Tổ chức làm việc và tiến độ

Nếu có multi-agent, phân công thực tế theo số slot được cấp:

- **Lead/Integrator:** chốt thông tin, ownership, shared components, tích hợp và release.
- **UI/Charts Engineer:** layout, typography, biểu đồ, table, responsive và motion.
- **Data/Contract Engineer:** đối chiếu KPI/scope/snapshot/forecast và sửa contract khi thật sự cần.
- **Browser QA/Reviewer:** thao tác browser, đọc ảnh trước–sau, tìm regression và kiểm sau deploy.

Có thể gộp vai trò/chạy nhiều đợt. Một người sở hữu mỗi shared file và mỗi browser session/data scope; không để các agent ghi đè nhau hoặc đổi filter/login trên cùng tab. Nếu công cụ agent không chạy được, tiếp tục tuần tự và ghi trung thực; không bịa đội ngũ hay tuyên bố đã có kiểm chứng độc lập.

Các mốc thực hiện liên tục:

| Mốc | Công việc và điều kiện chuyển tiếp |
| --- | --- |
| M0 | Kiểm hiện trạng, baseline, dữ liệu/quyền, deploy target và rollback; xác định vấn đề cụ thể. |
| M1 | Chốt sơ đồ thông tin, bố cục desktop/mobile và nguồn/hành vi của từng vùng; ghi ngắn rồi tự triển khai. |
| M2 | Hoàn thiện AppShell/filter/KPI/bố cục và giữ tương thích dashboard cá nhân hóa. |
| M3 | Hoàn thiện charts/tables/widgets/trạng thái/hover/motion và luồng drill-down. |
| M4 | Đối chiếu số liệu, kiểm thử tự động + browser, sửa hết lỗi trong phạm vi và chốt before–after. |
| M5 | Chuẩn bị artifact, cấu hình, sao lưu và kiểm tra điều kiện triển khai. |
| M6 | Deploy đúng target, kiểm tra ứng dụng sau deploy, rollback khi cần. |
| M7 | Bàn giao URL thật, bằng chứng, phiên bản, kết quả test và giới hạn còn lại. |

Cập nhật tiến độ khi xong từng nhóm việc, phát hiện vấn đề đáng kể và tối đa khoảng 60 giây khi đang làm. Mỗi cập nhật nói rõ: đã làm gì, bằng chứng/kết quả, đang làm gì tiếp. Ghi tiến độ theo mốc và số acceptance đã xác minh; không tự bịa phần trăm hoàn thành. Không xin người dùng gửi một prompt tiếp theo giữa M0–M7.

## 5. Thiết kế dashboard đầy đủ nhưng dễ đọc

Mục tiêu thẩm mỹ: **Enterprise Retail Analytics**, sáng, chắc, gọn, nhiều thông tin nhưng có trọng tâm. Giữ nhận diện hiện tại: navy `#102A43`, cobalt `#2457D6`, teal `#0F766E`, nền `#F4F7FB`, bề mặt trắng, amber có tiết chế; đối chiếu token thực tế trước dùng. Font **Be Vietnam Pro**, số dùng tabular numbers; logo SVG và slogan hiện có “Hiểu dữ liệu. Vững quyết định.” dùng đúng nơi, không biến dashboard thành trang quảng cáo.

Nguồn token là quy chuẩn hiện có; nếu `DESIGN.md` sinh `apps/web/src/styles/design-tokens.generated.css`, sửa nguồn và chạy generator đúng quy trình. Không sửa file generated tùy tiện hoặc rải màu/khoảng cách one-off. Đọc bản sửa tương phản QA-46B; không khôi phục màu series kém tương phản chỉ vì có trong bản guideline cũ.

Thiết kế một bố cục mặc định có thể triển khai thực tế:

1. **Sidebar và thanh đầu trang:** nhóm điều hướng theo nghiệp vụ/quyền; trạng thái trang, tên người dùng/tổ chức ngắn gọn; không chiếm quá nhiều chiều cao, không mất nút ở mobile. Chỉ có CTA quan trọng trong vùng đầu, các thao tác phụ vào menu có nhãn rõ.
2. **Tiêu đề và thanh phạm vi:** “Tổng quan kinh doanh”, kỳ phân tích, phạm vi cửa hàng/kênh/danh mục đúng khả năng lọc, bộ lọc đang áp dụng, làm mới, xuất báo cáo, tùy chỉnh. Có áp dụng/xóa lọc, URL và back/forward đúng. Không đưa dropdown nếu nguồn/hành vi lọc chưa thực hiện.
3. **Dải ngữ cảnh nhỏ:** thời điểm dữ liệu cập nhật thực tế và phạm vi cần thiết. Không đồng nhất “vừa tải trang” với “vừa cập nhật dữ liệu”. Chi tiết kỹ thuật chuyển vào hồ sơ kỹ thuật, không biến thành đoạn chú thích dài trước KPI.
4. **KPI chính:** giữ sáu chỉ số hiện có theo contract D04, chọn thứ tự theo ý nghĩa điều hành. Doanh thu/đơn hàng/giá trị đơn và chỉ số bổ sung phải đúng định nghĩa hiện hành; nhãn, giá trị, đơn vị, kỳ so sánh rõ. Không đổi chỉ số chỉ để đủ sáu ô. So kỳ thiếu căn cứ thì hiển thị trạng thái phù hợp.
5. **Vùng phân tích chính:** xu hướng kinh doanh là biểu đồ nổi bật; Top sản phẩm đọc được bên cạnh hoặc ngay dưới theo kích thước. Cơ cấu danh mục và hiệu suất cửa hàng/kênh có bố cục phụ rõ. Đừng ép bốn biểu đồ nhỏ khó đọc vào một hàng.
6. **Vùng hành động:** việc cần xử lý/cảnh báo ưu tiên, tóm tắt dự báo và mục tiêu/kết quả quyết định. Mỗi nhận định có số liệu/căn cứ và đường xem chi tiết; không tạo slogan AI chung chung.
7. **Các nhóm chuyên sâu:** tồn kho–nhập hàng–lợi nhuận, khách hàng–marketing–gợi ý sản phẩm, kịch bản, chất lượng/cập nhật dữ liệu, trợ lý. Dùng section có tiêu đề, tab hợp lý hoặc cơ chế widget sẵn có; mở được tất cả thông tin thuộc quyền. Không để một accordion không ai thấy trở thành chỗ giấu toàn bộ năng lực cũ.

Màn hình đầu ở desktop ưu tiên trả lời được: “Kết quả kỳ này ra sao?”, “Đang tăng/giảm ở đâu?”, “Việc nào cần làm?”. Phần sâu có lối vào rõ và thứ tự ổn định. Không dùng băng hero lớn, card trang trí không mang thông tin hoặc khoảng trắng chết giữa grid.

Giữ saved layout, bật/tắt/đổi cỡ/sắp xếp widget, reset mặc định, quyền chia sẻ. Không ghi đè layout người dùng khi mount hoặc đổi thiết kế; nếu cấu trúc config đổi, có cách tương thích/migrate rõ, kiểm cả layout cũ và người dùng mới. KPI/widget có thể ẩn theo lựa chọn/quyền nhưng phải tìm và bật lại được khi hợp lệ.

## 6. Ma trận bảo toàn thông tin D01–D20

Lập mapping từng nhóm cũ → vị trí mới → API/contract → hành vi → quyền → cách kiểm. Dùng đặc tả thực tế làm chuẩn; bảng dưới là checklist tối thiểu, không phải cho phép bỏ các widget ngoài bảng:

| Nhóm | Thông tin và năng lực cần giữ |
| --- | --- |
| D01 | Sidebar, header, thương hiệu, tài khoản và điều hướng có quyền. |
| D02 | Kỳ, scope, apply/reset, filter URL, back/forward và deep link. |
| D03 | Nguồn/phạm vi/khối lượng và thời điểm cập nhật đúng nghĩa, trình bày ngắn gọn. |
| D04 | Sáu KPI, so kỳ và drill-down giữ phạm vi đang xem. |
| D05 | Chất lượng dự báo gắn đúng mô hình/kỳ đánh giá/horizon, diễn đạt dễ hiểu. |
| D06 | Xu hướng thực tế, so kỳ, dự báo; đổi số đo/grain nếu đang được hỗ trợ. |
| D07 | Top sản phẩm theo toàn tập lọc, xếp hạng, xem đầy đủ và mở chi tiết. |
| D08 | Cơ cấu danh mục và tỷ trọng đúng mẫu số, filter/drill-down hoạt động. |
| D09 | Cửa hàng/kênh bán đúng mapping, đúng scope và không trộn hai khái niệm. |
| D10 | Việc cần làm/khuyến nghị, mức ưu tiên, căn cứ và thao tác đúng quyền. |
| D11 | Chất lượng dữ liệu gắn đúng batch/snapshot, xem chi tiết hoặc xử lý theo quyền. |
| D12 | Tóm tắt dự báo, khoảng ngày, tổng tiền, dải bất định đúng artifact. |
| D13 | Bất thường/cảnh báo/inbox, trạng thái và hành vi đọc/xử lý/phân công thực tế. |
| D14 | Preview và xuất đúng định dạng đang hỗ trợ, đúng filter/snapshot/quyền. |
| D15 | Lưu/reset/reorder/show-hide/size/share dashboard theo ACL. |
| D16 | Làm mới, hủy request cũ, báo trạng thái cập nhật và chống ghi đè bởi response cũ. |
| D17 | Tiến trình dữ liệu/readiness/đồng bộ, xem tiến độ/thử lại đúng khả năng thật. |
| D18 | Tồn kho/nhập hàng/lợi nhuận/hoàn trả và coverage theo dữ liệu hiện có. |
| D19 | Trợ lý dựa trên phạm vi đang xem, nguồn/căn cứ và quyền hội thoại. |
| D20 | Mục tiêu, chênh lệch, quyết định và kết quả thực tế theo kỳ/đơn vị/quyền. |

Widget khách hàng, marketing, gợi ý sản phẩm, kịch bản và các khả năng hiện có khác cũng phải được kiểm kê/bảo toàn. Không tự xây lại các phân hệ 45 bước trong nhiệm vụ giao diện này. Nếu một capability thật sự chưa có, ghi đúng hạn chế; không dựng nút giả hoặc lén mở rộng nghiệp vụ vượt phạm vi để lấp chỗ trống.

## 7. Tiêu chuẩn biểu đồ và bảng dữ liệu

### 7.1 Chọn cách biểu diễn theo câu hỏi

- Doanh thu theo thời gian: line/area nhẹ; grain ngày/tuần/tháng đúng contract và mật độ nhãn phù hợp. Lịch sử dài có khoảng xem/aggregation/zoom thực sự hoạt động khi cần, không vẽ hàng nghìn nhãn hoặc tự cắt mất tổng kỳ. Ghi rõ khoảng đang hiển thị khi khác kỳ chọn.
- Thực tế, cùng kỳ và dự báo phải phân biệt bằng màu **và** kiểu nét/nhãn. Dự báo bắt đầu đúng mốc thời gian; không kéo một đường dự báo thành lịch sử thật. Khoảng dự báo lấy lower/upper thật, ghi mức bao phủ chỉ khi metadata có.
- Top sản phẩm: bảng xếp hạng hoặc thanh ngang dễ đọc tên dài, số bán, doanh thu và tỷ trọng/biến động khi có nguồn; không tự suy lợi nhuận khi thiếu giá vốn.
- Cơ cấu danh mục: thanh ngang hoặc donut khi ít nhóm; nhóm nhỏ có thể gộp “Khác” nhưng phải đối soát tổng và mở được chi tiết. Không để nhãn tâm donut chồng tooltip, không dùng chart 3D.
- Cửa hàng/kênh: so sánh bar/table với cùng đơn vị; số lượng lớn dùng phân trang/tìm kiếm đúng nguồn, không gán doanh thu cho địa điểm không có mapping.
- Mục tiêu: actual/target/variance có đơn vị/kỳ thống nhất; progress không mặc định 100% khi target bằng 0/thiếu. Lợi nhuận/tồn kho có số âm xử lý đúng nghĩa.

### 7.2 Một biểu đồ phải đọc được mà không đoán

Mỗi biểu đồ có tiêu đề nghiệp vụ cụ thể, đơn vị, kỳ/phạm vi cần thiết, legend ngắn gọn và tooltip đầy đủ. Trục tiền có thể rút gọn nghìn/triệu/tỷ nhất quán, tooltip giữ giá trị chính xác. Ngày theo locale Việt, tránh timezone dịch ngày. Không dùng hai trục khác đơn vị nếu không giải thích được rõ lợi ích; bar thường bắt đầu từ 0, mọi miền trục phải tránh phóng đại biến động. Không dùng đường cong tạo cực trị giả ở dữ liệu thưa.

Tooltip phải hover được nhiều điểm/series, không bị cắt ở cạnh viewport, không bị overlay khác che, số và ngày đúng điểm. Legend chọn/ẩn chuỗi có trạng thái nếu có tương tác; không giả vờ clickable. Touch/keyboard có cách xem giá trị thay hover, ví dụ bảng dữ liệu có nhãn và khả năng mở/đóng thật.

Phân biệt rõ `0`, số âm, `null`, thiếu ngày và chưa có dữ liệu. Không nối qua khoảng trống như có doanh thu liên tục nếu hợp đồng không cho phép; không đổi thiếu thành 0 ở formatter. Kiểm số rất lớn, tên dài, một điểm, toàn số 0, chuỗi thưa, kỳ ngắn/dài, dữ liệu lỗi/rỗng và scope một cửa hàng.

Bảng phải có tiêu đề cột rõ, số căn phải, đơn vị/format nhất quán, header/sort/pagination thực sự hoạt động. Hỗ trợ tên tiếng Việt dài; cắt chữ có cách xem đầy đủ. Empty state có hướng xử lý. Mobile có vùng cuộn nội bộ đúng nhãn hoặc bố cục thay thế dễ đọc; toàn trang không tràn ngang.

### 7.3 Hover, animation và độ ổn định

Thêm trạng thái hover/focus/active/selected và chuyển cảnh nhẹ cho tương tác thực. Dùng duration/easing của hệ thống; nếu thiếu, đề xuất tối thiểu khoảng 120–220ms cho feedback và kiểm reduced motion. Không count-up giả, không animation vô hạn hoặc làm người dùng phải chờ mới đọc được số.

Giữ chiều cao chart ổn định khi tải, không giật layout hoặc re-mount chart khi hover/đổi state không liên quan. Tôn trọng `prefers-reduced-motion`. QA trước đã tắt một số animation để sửa lỗi ổn định: tìm nguyên nhân trước khi bật lại; không đánh đổi tooltip/khả năng đọc lấy hiệu ứng.

## 8. Tính đúng số liệu và trạng thái ứng dụng

1. KPI/chart/table/export phải cùng metric definition, namespace, tenant, store/channel scope, kỳ và snapshot phù hợp. Đối soát bằng truy vấn độc lập/Python/DuckDB/SQL khi cần; không coi UI gọi đúng API là đủ chứng minh phép tính đúng.
2. Đơn hàng khác số dòng giao dịch. AOV theo mẫu số hợp lệ. Tăng trưởng so kỳ thiếu kỳ trước hoặc kỳ trước bằng 0 không ra `Infinity`, `NaN` hay phần trăm tự chế. Doanh thu thuần/hoàn trả/chiết khấu dùng định nghĩa hiện hành, không tự đổi công thức.
3. Tồn kho thời điểm hiện tại khác tồn kho cuối kỳ và số phát sinh trong kỳ. Chỉ số khác mốc thời gian phải có nhãn nghiệp vụ ngắn phù hợp. Chi phí/lợi nhuận chỉ hiển thị khi có coverage thật; không đổi “chưa đủ giá vốn” thành lợi nhuận 0.
4. Mapping cửa hàng vật lý 0% phải trung thực; không lấy inventory location hoặc kênh bán giả làm chi nhánh. Bộ lọc chỉ gửi dimension hợp lệ và Backend vẫn enforce scope.
5. WAPE/MAE/RMSE là chỉ số sai số theo ngữ nghĩa tương ứng; không gọi `100 - WAPE` là độ chính xác. Không tự sinh confidence 95%/98%. Scope forecast không được rộng hơn scope người xem hoặc mâu thuẫn artifact hỗ trợ.
6. Trợ lý chỉ gọi khi người dùng chủ động theo flow thật. Mở dashboard, polling, hover, đổi tab không kích hoạt lượt LLM tính phí. Phản hồi AI không tự ghi dữ liệu hoặc giả thành số liệu xác nhận; giữ verification/provenance trong structured metadata.
7. Tất cả khối có **Loading / Empty / Error**; thêm forbidden/stale/partial khi tình huống có thật. Widget lỗi riêng không kéo sập dashboard. Retry đúng request/scope, không loop vô hạn. Lỗi server nói bằng tiếng Việt dễ hiểu, không lộ stack/path/secret.
8. Đổi filter nhanh/hủy/đổi trang/đổi role/tenant không để response cũ ghi đè; cache không rò chéo người dùng/tenant. Dữ liệu cũ khi refresh có thể giữ để giảm giật nhưng phải thể hiện đang cập nhật và không trộn kỳ.
9. Hiển thị “Chưa có dữ liệu trong khoảng thời gian này” hoặc hành động phù hợp khi thật sự rỗng; không bỏ cả section trong im lặng. Chỉ giải thích điều người dùng cần để quyết định, không chèn tài liệu API/ML lên màn hình.

## 9. Responsive, trợ năng và chất lượng kỹ thuật

- Kiểm desktop 1920/1440/1280, 1024, tablet 768, mobile 375px và ít nhất một viewport mobile thực tế khác. Kiểm **browser zoom thật 200%**; viewport nhỏ riêng không phải bằng chứng đã thử zoom.
- Chữ tiếng Việt không mất dấu/cắt dòng kỳ lạ, KPI lớn không đẩy vỡ card, toolbar/sidebar không che CTA. Dùng type/spacing scale hiện có, không thu nhỏ chữ hàng loạt để nhét đủ widget.
- Tương phản WCAG AA: chữ thường tối thiểu 4.5:1, chữ lớn và thành phần UI theo chuẩn tương ứng. Series biểu đồ không dựa duy nhất vào màu để phân biệt; legend/labels rõ ở màn hình nhỏ.
- Keyboard đi được các nút, filter, legend/control tương tác, bảng, drawer/dialog. Có `focus-visible`, label/accessible name, thứ tự focus hợp lý, Escape/focus trap/return focus cho overlay. Tooltip không là nơi duy nhất chứa thông tin bắt buộc.
- Tránh cuộn lồng khó dùng, sticky header che nội dung, touch target nhỏ hoặc menu chạy khỏi con trỏ. Form giữ input khi lỗi, ngăn gửi trùng, thông báo kết quả có thật.
- Đặt component UI trong `apps/web/...`, API/domain trong `services/api/...`, cấu hình hạ tầng trong `infra/...`, script trong `scripts/...`, tài liệu trong `docs/...`. Không đặt business math trong JSX hoặc tạo một `dashboard-view.tsx` ngày càng khổng lồ; tách theo trách nhiệm khi giúp sửa cụ thể, không dựng framework widget mới dư thừa.
- Chỉ dùng client component khi cần tương tác. Giữ fetch song song độc lập/caching hợp lệ, tránh waterfall, tải dữ liệu trùng, request mỗi lần hover và render chart quá lớn. Đo hiệu năng trước–sau ở cùng điều kiện; ghi số đo thật và ngưỡng có căn cứ, không tuyên bố “mượt tuyệt đối/60 FPS” khi chưa đo.
- Thay đổi shared AppShell/tokens/components phải kiểm mọi caller ảnh hưởng, đặc biệt analytics, reports, forecasting, sales và settings. Không cần redesign toàn bộ các phân hệ ngoài phạm vi để hoàn thành dashboard.

## 10. Kiểm thử bắt buộc trước phát hành

Đọc script thực tế rồi chạy lệnh đúng phiên bản dự án. Sau lần sửa cuối, tối thiểu chạy tại `apps/web`:

```powershell
npm run test:unit
npm run lint
npm run typecheck
npm run build
```

Build cần cô lập với `.next` đang phục vụ cổng 3000: dự án có `NEXT_DIST_DIR`, kiểm cách dùng hiện tại và chọn output riêng được ignore. Không cho build/typecheck song song giẫm lên cùng generated types/output; nếu công cụ cần `.next/types`, dùng quy trình đã xác minh. Không xóa `.next` đang phục vụ hoặc dừng sai tiến trình. Ghi rõ đường dẫn/lệnh/thời điểm và source identity cuối.

Nếu sửa Backend, bổ sung `pytest` có ý nghĩa cho schema/endpoint/permission/tính toán/edge case đã thay đổi và chạy regression liên quan; chạy full gate theo quy định dự án khi cần. Dùng test DB/scope cô lập, xác minh DSN đã che bí mật và database đích trước chạy, không cho fixture xóa dữ liệu canonical. Không cần viết test chỉ để khẳng định CSS class vừa sửa. Không tắt/skip/hạ expected để có màu xanh.

Browser acceptance phải có thao tác và kết quả quan sát thực tế:

1. Đăng nhập, dashboard load lần đầu và reload nhiều lần/StrictMode mà không kẹt skeleton; sidebar/header đúng ở mọi viewport.
2. Chọn kỳ/cửa hàng/kênh/danh mục hợp lệ, apply/reset, URL/back/forward/deep link. Đổi filter nhanh khi network chậm; kết quả cuối phải đúng lựa chọn cuối.
3. Đối soát ít nhất các KPI chính, tổng chart theo grain, Top sản phẩm/cơ cấu và một phép so kỳ bằng nguồn độc lập trên scope đã ghi. Kiểm bảng “Khác”, số 0/âm/null và thời điểm tồn kho khi liên quan.
4. Hover/touch/keyboard biểu đồ ở đầu–giữa–cuối, nhiều series, tooltip cạnh màn hình; chọn legend/grain/phạm vi nếu có. Mở bảng dữ liệu và đối chiếu với điểm biểu đồ.
5. Click KPI/chart/table/widget mở chi tiết đúng scope; quay lại giữ trạng thái hợp lý. Không có CTA/dropdown “trang trí”.
6. Lưu dashboard, đổi cỡ/thứ tự/ẩn hiện, reset, reload; thử layout cũ. Chia sẻ/thu hồi theo quyền hiện có, không rò layout/data chéo tenant.
7. Mở ảnh chụp số liệu: KPI/tồn/cảnh báo khớp nguồn và filter. Xuất định dạng thật đang hỗ trợ, kiểm file tải về/nội dung/Unicode/đơn vị/kỳ/snapshot, không chỉ thấy toast thành công.
8. Kiểm `admin`, `manager`, `analyst`, `viewer` và trạng thái chưa đăng nhập theo phạm vi cần thiết; quyền Backend không chỉ ẩn nút. Dùng tài khoản được phép/QA, giữ admin gốc, thu hồi QA sau test.
9. Giả lập lỗi/mất mạng/API trả lỗi/empty/slow trong browser hoặc môi trường test cô lập; không tắt API canonical hay 9router để tạo lỗi. Kiểm partial failure, retry, hết phiên/401/403 và khôi phục.
10. Thử desktop/tablet/mobile, zoom 200%, keyboard và reduced motion. Đọc ảnh chụp thật trước–sau, sửa clipping/overlap/spacing/chart density còn thấy được. Screenshot có tồn tại không đồng nghĩa đã review bằng mắt.
11. Kiểm console/page errors/network lỗi bất thường, không lộ secret, không gọi LLM thụ động, không fetch lặp vô hạn. Trạng thái rỗng/lỗi có chủ đích phải được phân biệt khỏi lỗi runtime ngoài ý muốn.
12. Regression smoke các trang dùng shared components bị sửa. Nếu thêm/sửa contract API, kiểm caller tương ứng và tính tương thích Mobile, không sửa Mobile không liên quan.

Không tạo full tổ hợp Cartesian của mọi role × viewport × filter nếu không cần; lập coverage theo rủi ro, đảm bảo mỗi yêu cầu trên có ca kiểm chứng và evidence. Lỗi thuộc phạm vi phải sửa và retest; không kết thúc với một danh sách lỗi dễ sửa rồi đẩy lại người dùng.

## 11. Deploy: kiểm tra đúng đích, dữ liệu và hạ tầng

**Người dùng đã yêu cầu deploy sau khi hoàn thiện.** Tới mốc này, thực hiện nếu có target/cấu hình/quyền cần thiết; không hỏi lại chung chung “có muốn deploy không?”. Tuy nhiên không tự bịa domain, tạo tài khoản cloud hoặc coi build thành công là đã triển khai.

### 11.1 Xác minh target ngay từ M0, hoàn thiện ở M5

- Xác định triển khai hiện có ở đâu, URL nào đang dùng, runtime/service manager/provider nào thật sự được cấu hình, quyền truy cập sẵn có và cách rollback. Phân biệt cấu hình mẫu với hạ tầng hoạt động. Không in env đã resolve hoặc log có tunnel token/credentials.
- `infra/compose.deploy.yml` và `.env.deploy.local` nếu có là đầu vào cần kiểm, không phải bằng chứng đã có deployment. Compose hiện có các cổng host 5440/18100/13100 và tên container cố định; staging có thể trùng. Kiểm cổng/container/volume/project identity trước khi up, tránh ghi đè/dừng stack khác. Chỉnh cấu hình cô lập tối thiểu nếu cần và ghi rõ.
- Compose hiện chứa Cloudflare Quick Tunnel. Sự có mặt của service này chưa chứng minh target public ổn định đã được chọn. Không tự chạy toàn bộ stack khiến public tunnel mở ra ngoài dự kiến. Dùng đích đang được xác minh/được người dùng chọn; nếu chỉ có local, ghi chính xác deployment local và không gọi đó là public deployment.
- Không dùng việc chưa có dữ liệu doanh nghiệp `REAL_DATA` làm lý do chặn toàn bộ đồ án. Có thể triển khai nguồn hiện tại với provenance đúng; không thêm nhãn demo trên UI, không khẳng định đó là dữ liệu doanh nghiệp xác nhận.

### 11.2 Những điểm cấu hình phải kiểm theo source thật

1. **Database:** Compose deploy hiện chỉ định image PostgreSQL 17 trong khi kiến trúc local ghi PostgreSQL 18. Xác minh phiên bản nguồn/đích và cơ chế chuyển dữ liệu hỗ trợ; không mount data directory PostgreSQL 18 vào image 17 hoặc restore không kiểm tương thích. Không tự ép major upgrade/downgrade chỉ để deploy giao diện. Ưu tiên DB đã vận hành hoặc logical migration đã kiểm chứng nếu thật sự cần.
2. **Dữ liệu và tài khoản:** volume DB/data mới có thể rỗng; `alembic upgrade head` không đồng nghĩa đã có admin, Sales, Gold, metadata và model. Dựng/chuyển dữ liệu nhất quán theo công cụ được phép, giữ namespace/classification, ownership/quyền, snapshot pointer, đường dẫn artifact và checksum. Không tự nạp một bộ số liệu khác để làm đầy dashboard. Xác minh đăng nhập và dữ liệu thực tế của bản deploy trước bàn giao.
3. **BFF và origin:** Web gọi FastAPI nội bộ đúng địa chỉ container/host; browser không nhận base URL nội bộ hay secret. Kiểm parser `APP_ORIGIN` trước khi điền — giá trị mặc định dạng comma-separated trong compose không tự đảm bảo đúng contract. Kiểm CORS/allowed origin/proxy/HTTPS, cookie domain/Secure/SameSite và luồng login/refresh/logout tại URL cuối. Không mở CORS `*` hoặc tắt auth/CSRF để qua gate.
4. **Gemini/gateway:** container `localhost` là chính container. Nếu bản phát hành dùng gateway trên host, xác minh đường kết nối được hỗ trợ và kiểm soát truy cập mà không sửa/dừng/mở công khai 9router. Không nới lỏng SSRF/URL validation hoặc chuyển key ra client. Tính năng không đủ cấu hình phải có trạng thái đúng; không giả phản hồi AI. Một bản deploy chỉ đạt một phần phải ghi đúng phần nào chưa hoạt động.
5. **Readiness:** API phải trả `200` và nội dung readiness đúng, DB/schema/snapshot thiết yếu truy cập được. Web phải kiểm URL tồn tại với status/body mong đợi và luồng BFF đã xác thực. Dockerfile Web hiện kiểm `/health` bằng điều kiện status `<500`, có thể coi `404` là healthy: xác minh route thực, sửa healthcheck tối thiểu hoặc kiểm readiness ngoài đáng tin; không dùng tiêu chí này đơn độc để công bố sẵn sàng.
6. **Tài nguyên và secret:** image/bundle không chứa env/DB backup/raw secret; DB/API không mở public ngoài nhu cầu. Mục tiêu public có HTTPS và cấu hình auth phù hợp; không đưa admin mật khẩu yếu cố định ra Internet mà không lớp kiểm soát truy cập. Không tự reset mật khẩu admin. Nếu cần thay credential/thiết lập truy cập chưa được cấp, nêu đúng bước còn thiếu cho người dùng và giữ deploy chưa public.

### 11.3 Chuẩn bị phát hành và hoàn nguyên

- Chốt source hash/revision và artifact/image digest/tag cụ thể; không dùng một nhãn `latest` không truy vết làm bằng chứng phiên bản. Nếu repo chưa có commit, manifest SHA-256 của source và image digest là định danh, không bịa commit SHA.
- Backup-first đối với dữ liệu bị tác động và xác minh khả năng khôi phục theo runbook. Ghi bản image/config trước, cách trở về bản cũ và điều kiện kích hoạt rollback; không đưa bản sao chứa secret vào docs/Git.
- Giao diện thường không cần schema migration. Nếu không có migration mới thì ghi rõ; không chạy downgrade/restore DB theo thói quen. Nếu có thay đổi schema thật, kiểm tương thích và rollback riêng; không tự làm `alembic downgrade -1` trên DB đang dùng vì web gặp lỗi.
- Không `docker compose down -v`, `docker system prune`, xóa volume, tái tạo DB canonical hoặc cleanup broad. Chỉ tác động service đích đã xác minh. Phần local3000/API8000 vẫn phải hoạt động sau khi hoàn tất.
- Build/start/release bằng cơ chế hiện có phù hợp target; triển khai kiểm soát, chuyển traffic khi bản mới đủ điều kiện. Nếu cần production local3000, xác minh và thay đúng tiến trình Web dự án theo quy trình có rollback, không chạy hai bản tranh cổng.

### 11.4 Kiểm sau deploy và xử lý thất bại

Trên **chính URL cuối**, mở browser và kiểm lại: trang login/assets, đăng nhập thật, dashboard có dữ liệu, một bộ lọc, tooltip, một drill-down, file xuất, cá nhân hóa/lưu nếu thuộc quyền, logout/401 và ít nhất một ca scope/quyền quan trọng. Xác minh Web↔BFF↔API↔DB/Gold, log không có lỗi mới, source/artifact identity đúng bản đã test. Nếu dùng AI thì kiểm một lượt chủ động an toàn theo ngân sách/cấu hình cho phép; không bịa đã kiểm live khi chỉ chạy offline.

Ghi kết quả health/status/body cần thiết đã làm sạch, URL, thời điểm, nguồn dữ liệu/phạm vi, version và ảnh sau deploy. Nếu smoke fail, sửa hoặc rollback về bản trước và xác minh khôi phục; không báo `DEPLOYED_VERIFIED` khi vừa rollback. Không đánh đồng `compose config`, `docker build`, container running, staging13100 hoặc landing page200 với dashboard đã deploy thành công.

Nếu thiếu target/domain/quyền truy cập/secret bắt buộc sau khi đã tra nguồn được phép, hoàn thành code/test/artifact/runbook và ghi `READY_TO_DEPLOY_PENDING_USER_ACTION`. Nêu đúng đầu vào thiếu và nơi cấu hình kín, không yêu cầu gửi key/mật khẩu vào chat. Nếu thiếu không ảnh hưởng một deployment local đã xác minh, báo local riêng; không suy diễn public. Không để việc thiếu hạ tầng cản hoàn thiện giao diện/kiểm thử độc lập.

## 12. Hồ sơ bàn giao gọn và có bằng chứng

Tạo run mới, không ghi đè QA-46 hay historical release:

```text
docs/qa/DASHBOARD-POLISH/<run_id>/
  PLAN_AND_PROGRESS.md
  DASHBOARD_MAPPING.md
  UI_BEFORE_AFTER.md
  TEST_RESULTS.json
  DEPLOYMENT_REPORT.md
  FINAL_REPORT.md
  screenshots/
```

- `PLAN_AND_PROGRESS.md`: baseline/source identity, vấn đề, quyết định bố cục ngắn, owner nếu có, trạng thái M0–M7 và blocker thật.
- `DASHBOARD_MAPPING.md`: D01–D20 cùng widget bổ sung, vị trí mới, nguồn/filter/quyền/hành vi và acceptance/evidence. Ghi capability thực sự thiếu thay vì che bằng ô trang trí.
- `UI_BEFORE_AFTER.md`: ảnh trước/sau cùng role/filter/viewport/snapshot khi có thể; giải thích nếu dữ liệu đổi. Nêu cải thiện quan sát được và phần đã kiểm trực tiếp.
- `TEST_RESULTS.json`: lệnh/case, thời gian, source hash cuối, exit code/kết quả, evidence; phân biệt `PASSED`, `FAILED`, `NOT_RUN`, `BLOCKED`. Không chứa raw secret/DSN.
- `DEPLOYMENT_REPORT.md`: target, URL, source/artifact identity, cấu hình đã che bí mật, dữ liệu/model readiness, bước phát hành, postdeploy checks và rollback. Chưa deploy phải ghi rõ, không tạo kết quả giả cho đủ file.
- `FINAL_REPORT.md`: điều gì đã thay đổi, vì sao dễ đọc hơn, kiểm thử và triển khai thực tế, file chính, giới hạn và bước vận hành tiếp.

Cập nhật `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md` bằng kết quả thật và link run. Chỉ cập nhật architecture/decisions khi có thay đổi nền tảng; không sinh hàng loạt tài liệu không liên quan. Không sửa hồ sơ cũ để chúng trông như đã kiểm phiên bản mới.

## 13. Điều kiện hoàn thành và cách trả lời

Chỉ công bố giao diện hoàn thiện khi:

- Các nhóm thông tin/chức năng hiện có đã được bảo toàn và sắp xếp rõ ràng; KPI, chart, bảng, hành động và dữ liệu được kiểm thực tế.
- Browser trước–sau chứng minh bố cục/typography/biểu đồ/tương tác/responsive tốt hơn; không còn lỗi chức năng, số liệu hoặc hiển thị nghiêm trọng thuộc phạm vi.
- Lint/typecheck/unit/build và kiểm Backend liên quan đã chạy sau lần sửa cuối; browser đã kiểm chính bản source/artifact đó hoặc phần thay đổi sau được retest phù hợp.
- Không phá quyền, tenant/scope, saved layout, export, snapshot hoặc các trang dùng chung; local3000/API8000 và 9router vẫn hoạt động.
- Trạng thái deploy trung thực: `DEPLOYED_VERIFIED` chỉ khi đã thực hiện và qua kiểm sau deploy; `LOCAL_PRODUCTION_VERIFIED` chỉ mô tả bản local; `READY_TO_DEPLOY_PENDING_USER_ACTION` khi thiếu đúng đầu vào bên ngoài; `ROLLED_BACK` khi đã quay về bản cũ. Trạng thái giao diện và triển khai được báo riêng khi khác nhau.

Trả lời cuối ngắn, bằng tiếng Việt, gồm: **đã thay đổi gì; file chính; lệnh và kết quả test thật; URL dùng được và deployment status; giới hạn/blocker cụ thể; cách rollback hoặc bước cần người dùng làm nếu còn thiếu đầu vào.** Có link báo cáo và ảnh trước–sau. Không tự gán `USER_APPROVED`, không kết thúc bằng “bạn có muốn tôi làm tiếp không?” khi vẫn còn việc đã được giao và có thể thực hiện.

**Bắt đầu M0 ngay, sau đó tự triển khai lần lượt tới M7 trong khả năng và quyền thực tế của môi trường.**
