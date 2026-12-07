# REPORTS-24 — Báo cáo kinh doanh, tải CSV và in/lưu PDF

Bạn là coding agent thực hiện task tại `D:\luufilecode\DoAnTotNghiep`. Đây là bước tiếp nối **sau khi DATA-23 hoàn thành**, không phải yêu cầu chạy song song hoặc làm lại DATA-23. Làm M0–M6, cập nhật tiến độ thực sau mỗi mốc; hoàn thiện Backend, Frontend, kiểm thử và bàn giao để người dùng sử dụng trực tiếp.

## A. Điều kiện bắt đầu

Đọc `AGENTS.md`, instructions trong thư mục sửa, `docs/orchestration/handovers/DATA-23.md`, `docs/orchestration/evidence/DATA_23_RESULTS.json`, PROJECT_STATUS/CURRENT_STATE và source hiện tại.

Chỉ triển khai khi DATA-23 có bàn giao `READY_FOR_REVIEW`, bộ dữ liệu đã được kiểm chứng/nhập và chuyển active đúng namespace, kết quả đối chiếu DB/Gold đạt, forecast được kiểm tra theo đúng nguồn, có bằng chứng gate/browser sau sửa cuối. Tự xác minh trạng thái đọc được, không chỉ dựa vào tên file hay lời nói rằng task đã xong.

Nếu DATA-23 chưa hoàn tất hoặc đang sửa source chung, ghi `PREREQUISITE_NOT_READY`, nêu đúng điều kiện còn thiếu và dừng thay đổi chức năng của REPORTS-24; không nhập lại dữ liệu, đổi nguồn hoặc tranh sửa với agent DATA-23. Việc soạn sẵn prompt này không chứng minh DATA-23 đã hoàn thành.

Người dùng là sinh viên và đã chọn dữ liệu tổng hợp cho đồ án. Không yêu cầu dữ liệu doanh nghiệp thật để thực hiện task này.

## B. Kết quả người dùng cần có

Thêm trang **Báo cáo** tại `/reports`, đồng bộ giao diện Retail Decision AI. Người quản lý có thể:

1. Chọn loại báo cáo và bộ lọc phù hợp, xem trước số liệu thật đang có trong hệ thống.
2. Tải bảng số liệu dạng **CSV UTF-8 mở được bằng Excel**.
3. In hoặc lưu thành PDF qua hộp thoại in của trình duyệt.
4. Chủ động yêu cầu AI diễn giải ngắn trên đúng phạm vi báo cáo; không tự gọi AI khi mở trang, đổi bộ lọc hoặc tải file.

Bốn loại báo cáo giới hạn trong task:

- **Doanh thu theo ngày:** ngày, doanh thu, số đơn distinct và số lượng bán.
- **Hiệu quả sản phẩm:** mã/tên sản phẩm, danh mục, số lượng bán, doanh thu và số đơn có sản phẩm trong kỳ. Xuất đủ tập kết quả sau lọc, không chỉ Top 5/20 hay trang đang xem.
- **Tồn kho hiện tại:** ngày chốt, mã/tên sản phẩm, địa điểm, đơn vị, số lượng tồn, ngưỡng đã khai báo và trạng thái nghiệp vụ có căn cứ. Giữ chi tiết theo địa điểm và tổng không trùng lặp; không giả tạo tồn lịch sử từ sales.
- **Dự báo doanh thu 7 ngày:** ngày dự báo, doanh thu dự kiến; chỉ có khoảng tham khảo khi artifact thực sự có hiệu chuẩn hợp lệ. Đây là dự báo tổng doanh thu, không chia thành dự báo từng sản phẩm/kho/danh mục.

Không bổ sung native `.xlsx`, trình tạo PDF phía server, gửi email, lịch gửi báo cáo, dashboard tùy biến hoặc hệ thống hàng đợi trong task này. Không ghi file CSV thành `.xlsx` hay dùng nút lưu PDF giả.

## C. Ranh giới kỹ thuật và dữ liệu

- Giữ một Backend FastAPI Modular Monolith, nghiệp vụ dưới `/api/v1`. Tái sử dụng repository/service hiện có; file báo cáo nằm trong analytics hoặc module reports thực sự cần dùng, không tạo module rỗng hay tính nghiệp vụ trong React.
- Frontend tại `apps/web`, Backend tại `services/api`, tests và tài liệu tách rõ; chỉ thêm abstraction/dependency khi source hiện tại không giải quyết được. stdlib `csv` và CSS print là đủ cho định dạng yêu cầu.
- Dữ liệu runtime lấy từ namespace active đã được DATA-23 chọn, giữ nguyên `DEMO_SYNTHETIC_DATA` và provenance trong API metadata/evidence/hồ sơ nghiên cứu. Không đổi classification, không tự nhận là dữ liệu doanh nghiệp đã xác nhận.
- Không sửa giao dịch, tồn kho, cấu hình nguồn, admin, Gold/model/artifact hoặc chạy lại import/training chỉ để có báo cáo. Báo cáo và tải file là thao tác chỉ đọc.
- Giữ Web `http://127.0.0.1:3000`, API nội bộ `127.0.0.1:8000`. Không tự đổi cổng, khởi chạy bản canonical song song hoặc kill tiến trình ngoài dự án. Test được dùng môi trường/cổng tạm cô lập.
- Dùng mật khẩu/khóa đã cấu hình theo ủy quyền hiện có; không in, đưa vào browser, command arguments, ảnh, source, CSV, PDF hoặc evidence. Không commit/push/deploy và không thay cấu hình coding agent/gateway toàn cục.

## M0 — Khảo sát và bảo vệ hiện trạng

- Kiểm điều kiện A, git status/diff, source và tests liên quan; xác định những consumer cần cập nhật, tránh ghi đè thay đổi của người dùng.
- Lưu baseline/hash/counters nguồn active và nguồn cũ cần bảo vệ, admin và artifacts; ghi rõ source namespace/snapshot/currency và kết quả DATA-23 thực tế. Không hardcode số của v2 gốc hoặc handover cũ.
- Tạo `docs/orchestration/progress/REPORTS-24.md`.
- Đọc `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md` và skill thiết kế/React phù hợp trước sửa UI. Áp dụng skills API, analytics engineering và QA cho phần tương ứng.

## M1 — Contract và định nghĩa báo cáo

- Ghi contract trong `docs/REPORTING.md`: loại báo cáo, các bộ lọc hợp lệ, phạm vi thời gian/địa điểm, công thức, thứ tự cột, định dạng tiền/ngày, giới hạn dữ liệu và quyền truy cập.
- Doanh thu dùng `quantity × unit_price` theo nghiệp vụ hiện hành, số đơn đếm distinct. Số đơn theo sản phẩm không được cộng lại rồi gọi là tổng số đơn toàn kỳ; các đơn nhiều sản phẩm có thể xuất hiện trong nhiều nhóm.
- Không thêm lợi nhuận từ giá vốn cuối kỳ, bù ngày chưa quan sát bằng 0 hoặc so tháng thiếu với tháng đủ như tăng trưởng tương đương. Trường không xác định giữ null/diễn đạt thiếu thông tin, không biến thành số 0.
- Inventory chỉ có bộ lọc được nguồn hỗ trợ (danh mục/sản phẩm/địa điểm/trạng thái); ngày chốt là ngày snapshot, không giả áp bộ lọc sales thành một tồn kho lịch sử.
- Forecast chỉ dùng khi status/nguồn/currency/scope khớp; bộ lọc danh mục/địa điểm/kỳ lịch sử không được làm người dùng hiểu đây là dự báo của subset đó.
- Mỗi báo cáo trả metadata có namespace, classification, dấu nhận diện phiên dữ liệu và thời điểm dữ liệu phù hợp. Phân biệt Gold snapshot, inventory snapshot/read timestamp và forecast run; không khẳng định ba nguồn là một transaction chung nếu chưa có cơ chế đó.
- Chốt nguyên tắc xem trước/tải/in cùng phạm vi: pin snapshot trong mỗi lần tạo báo cáo; trả dấu nhận diện và params đã áp dụng. Nếu nguồn/bộ lọc đổi sau preview thì yêu cầu tải lại preview hoặc trả lỗi nhất quán, không lặng lẽ tải số liệu khác màn hình. Tận dụng cấu trúc version hiện có, không dựng bảng lưu report job/token mới.
- Áp quyền theo dữ liệu gốc hiện có (analytics/products/inventory/forecasting). Trang và endpoint đều kiểm quyền; quyền AI vẫn là `assistant:use`. Không cấp thêm quyền rộng chỉ vì người dùng thấy menu.

## M2 — Backend xem trước và tải CSV

- Thêm endpoint JSON preview có Pydantic request/query/response schemas và endpoint download CSV dưới `/api/v1/...`; enum loại báo cáo, whitelist tham số, SQL parameterized, validation ngày/scope và error envelope hiện hành. Giữ contract cũ tương thích.
- Tính tổng và danh sách đủ từ repository, không lấy bảng Top N hoặc DOM làm nguồn xuất toàn bộ. Preview có thể phân trang nhưng file phải đầy đủ theo phạm vi đã công bố; nếu vượt giới hạn thì báo rõ, không cắt âm thầm.
- Phạm vi task là báo cáo tổng hợp số dòng vừa phải (ngày/sản phẩm/tồn kho/7 ngày dự báo), không thêm xuất toàn bộ raw transactions hàng trăm nghìn dòng hoặc một pipeline nặng trong HTTP.
- CSV dùng BOM UTF-8, header tiếng Việt rõ ràng, ngày ISO, VND nguyên và numeric cells không gắn ký hiệu tiền/dấu hàng nghìn. Quote đúng dấu phẩy, dấu nháy và xuống dòng. Header/cột đúng loại, thứ tự ổn định, không có dòng tổng giả làm bản ghi dữ liệu.
- Chặn CSV formula injection ở ô text không tin cậy bắt đầu bằng `=`, `+`, `-`, `@` hoặc whitespace/control trước các ký tự đó theo policy được ghi rõ; không biến numeric cells hợp lệ thành text để né test. Dùng serializer dùng chung có kiểm thử, không replace thủ công chuỗi CSV.
- Filename an toàn, chỉ gồm tên báo cáo/ngày/đuôi `.csv`; không nhận đường dẫn do client chỉ định. Response có Content-Type/Content-Disposition đúng, `Cache-Control: no-store`, không lộ secret/path/token. Metadata provenance giữ trong JSON preview hoặc các response header đã định nghĩa, không sửa classification để làm sạch nội dung hiển thị.
- Empty, thiếu dữ liệu, thiếu ngưỡng và forecast unavailable/source mismatch có hành vi cụ thể. Không tải một file lỗi HTML/JSON mang tên CSV hoặc báo export thành công khi upstream lỗi.

## M3 — BFF và trang Báo cáo

- **Điểm cần xử lý trong source hiện có:** Next.js BFF hiện mặc định gửi Accept JSON và gọi `upstreamResponse.json()` với mọi response. Mở rộng theo **đúng whitelist route CSV** để chuyển byte/body và các header an toàn; không mở proxy tùy ý, không tin URL/header Authorization/Cookie từ browser và không chuyển upstream Set-Cookie/Location tùy tiện. Luồng login/change-password/logout và strip token vẫn đúng.
- Chỉ truyền CSV khi upstream thành công với Content-Type hợp lệ; error response vẫn qua JSON envelope và giữ status. Có test riêng cho CSV/BOM/header, lỗi 401/403/5xx, response không hợp lệ, cache và không rò token.
- Thêm `/reports`, nav item và types/API client cần thiết. Ưu tiên Server Component cho gate/layout; Client Component cho bộ lọc, download và in. Không đọc Parquet/DB từ browser.
- Bố cục đồng bộ: chọn loại báo cáo → bộ lọc → tóm tắt kỳ/số liệu → bảng preview → hành động tải/in. Tiền VND/dates dùng formatter hiện có. Không giả định ngày mặc định theo đồng hồ nếu lịch nguồn kết thúc trước đó; chọn kỳ dựa trên available date range.
- Có loading/empty/error/retry; chặn tải/in khi chưa có preview hợp lệ. Bộ lọc thay đổi phải invalidate preview/tóm tắt cũ và xử lý response đến trễ, tránh tải report khác bộ lọc đang hiển thị.
- UI tiếng Việt đời thường, không badge/chú thích demo/giả lập/synthetic/mock, API/Backend/model/KPI/mã lỗi/hash/đường dẫn nội bộ. Giữ metadata đúng ở tầng kỹ thuật. Không thêm lời khẳng định nguồn doanh nghiệp.
- Nút có hành vi thật; trên mobile không tràn trang, bảng dài có vùng cuộn dùng được; focus-visible, label, keyboard và contrast đúng tokens.

## M4 — Bản in/PDF và diễn giải AI

- Nút **In / Lưu PDF** mở hộp thoại in thật từ dữ liệu preview hợp lệ. CSS print loại sidebar/bộ lọc/nút, giữ logo/tên báo cáo/kỳ dữ liệu/đơn vị/thời điểm chốt phù hợp và bảng đầy đủ theo contract, lặp header qua trang, không cắt mất cột/số liệu. Nếu preview phân trang, không chỉ in một trang rồi gọi là toàn bộ báo cáo.
- Không thêm service PDF hoặc tự điều khiển hộp thoại lưu của người dùng. Test có thể tạo PDF bằng Playwright Chromium để xác minh bố cục/nhiều trang; phân biệt PDF test với tính năng xuất PDF phía server.
- AI chỉ gọi khi người có `assistant:use` nhấn **Xem tóm tắt**; dùng luồng Gemini hiện có và ngữ cảnh tổng hợp do Backend xây dựng cho đúng params/snapshot báo cáo. Không upload CSV, gửi raw orders/PII, latent demand, secret hoặc để client tự gửi số liệu rồi coi là có căn cứ.
- Tái sử dụng contract context hiện có khi thật sự khớp scope; nếu cần mở rộng thì bổ sung tối thiểu request/schema/context builder phía Python với kiểm tra nguồn. Không dùng context doanh thu toàn hệ thống để giả tóm tắt báo cáo kho/danh mục đang lọc. Nếu một loại/phạm vi chưa hỗ trợ AI, ẩn/khóa hành động đó và ghi giới hạn rõ trong tài liệu, không làm nút giả.
- Kết quả AI tách khỏi bảng số liệu và không tự đổi totals. Nguồn/bộ lọc đổi thì bỏ kết quả cũ. Timeout/rate limit có lỗi thử lại; không fallback câu trả lời giả, không tự đặt hàng hay thay tồn.
- Không tự gọi Gemini khi tải/in báo cáo. Nếu cho phép đưa diễn giải vào bản in, chỉ đưa kết quả đã sinh cho đúng snapshot; không ép người dùng gọi AI để tải báo cáo.

## M5 — Kiểm thử sau lần sửa cuối

- Pytest cho công thức tổng hợp/distinct orders, mọi loại báo cáo/filter, empty/null, namespace/source mismatch, snapshot đổi giữa preview/download, RBAC và không mutation; kiểm giá trị CSV bằng parser độc lập, đủ số dòng và tổng không bị Top N/pagination làm thiếu.
- Kiểm injection text/quotes/Unicode/BOM/filename/header, phân biệt error JSON với CSV, token stripping/no-store, response đến trễ, forecast bounds và không xuất số dự báo lệch scope.
- DB test riêng có ít nhất hai namespace và đơn nhiều sản phẩm để bắt lỗi rò nguồn/đếm đơn; không dùng hoặc sửa dữ liệu canonical để dựng ca lỗi.
- Chạy `.\scripts\check.ps1 -EnvFile .env.auth.local` tại root: pytest/PG, Web unit, lint/typecheck/build; ghi exit code/counts thật, không dùng số của DATA-23/LOCAL-SETUP làm kết quả mới, không skip/hạ chuẩn.
- Browser thật 1440×900, 768×1024, 375×812: chọn báo cáo/lọc, tải file và đọc lại contents, xuất đủ dòng nhiều trang, print layout/PDF, keyboard, 4 roles, loading/empty/error/retry. Kiểm Gemini live tối đa 2 lượt cho context đã hỗ trợ sau sửa cuối; giữ bằng chứng timeout nếu gặp, không báo live PASS từ stub.
- Đối chiếu báo cáo với Analytics/Products/Inventory/Forecast của cùng nguồn, cộng CSV khớp totals trong preview. So hash/counters bảo vệ và xác nhận không thay admin/source/data/model. Dọn test schema/server/tệp credentials do task tạo; giữ canonical 3000/8000 chạy.

## M6 — Bàn giao

Cập nhật `docs/REPORTING.md`, API docs/data dictionary/decisions nếu cần, `docs/orchestration/progress/REPORTS-24.md`, `handovers/REPORTS-24.md`, `evidence/REPORTS_24_RESULTS.json`, ảnh/download sample/PDF test đã kiểm và các tài liệu trạng thái.

Báo cáo: hành vi người dùng có được, cây/file đã sửa, loại báo cáo và phạm vi AI hỗ trợ thật, lệnh/exit/counts sau sửa cuối, CSV/PDF có đủ dữ liệu không, RBAC/source/provenance được giữ thế nào, giới hạn/blocker và link `http://127.0.0.1:3000/reports`.

Chỉ ghi `READY_FOR_REVIEW` khi các điều kiện đã được kiểm chứng. Không tự gán USER_APPROVED/commit/push/deploy, không viết rằng DATA-23 đã hoàn thành nếu chưa đọc được bằng chứng. **Bắt đầu bằng M0 kiểm điều kiện, rồi thực hiện liên tục M1–M6 khi đủ điều kiện.**
