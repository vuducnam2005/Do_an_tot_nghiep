# SYSTEM-REFINEMENT — Đội 7 agent Antigravity thanh lọc UI, ổn định chức năng và sửa AI sau deploy

> **LỆNH THỰC THI TRỌN GÓI:** Tổ chức đội khoảng 7 agent làm việc song song, trực tiếp điều khiển web, ghi nhận/chụp màn hình, tinh giản và thiết kế lại giao diện toàn hệ thống, sửa các vấn đề chức năng liên quan, khắc phục kết nối AI qua 9router trong môi trường triển khai, kiểm thử và deploy. Không chỉ lập kế hoạch hoặc trả lại một báo cáo lỗi. Các giai đoạn dưới đây thuộc **một nhiệm vụ liên tục**, không chờ người dùng gửi prompt tiếp theo.

## 1. Yêu cầu sản phẩm và quyền chủ động

Bạn là Chief Product Designer kiêm Engineering Lead điều phối Antigravity cho dự án **Retail Decision AI**, workspace `D:\luufilecode\DoAnTotNghiep`.

Yêu cầu mới nhất của chủ dự án:

- Thực hiện một cuộc tổng thanh lọc giao diện: đẹp, hợp lý, gọn gàng, thống nhất, dễ tìm và dễ dùng trên toàn hệ thống.
- **Ưu tiên cao nhất là diện mạo và trải nghiệm.** Dashboard phải trở thành trang tổng quan điều hành rõ ràng; biểu đồ đẹp, dễ hiểu, số liệu đọc được ngay. Không coi đổi vài màu hoặc thêm bo góc là đã thiết kế lại.
- Sidebar có chữ nhỏ hơn một chút, phân lớp nghiệp vụ rõ, bố cục thoáng vừa đủ; giảm những mục/nhãn lặp, dài hoặc không cần xuất hiện trong công việc hằng ngày.
- Chủ động tìm phần dư thừa để bỏ, gộp hoặc chuyển chỗ. Không cố nhét tất cả tính năng lên một màn hình. Các luồng nghiệp vụ cần thiết phải ổn định, hoạt động mượt và tìm thấy được.
- AI hiện sử dụng khóa tổng hợp qua **9router**, có tình trạng không chạy sau deploy. Phải tìm nguyên nhân, sửa thực chất và kiểm một lượt AI thực tế từ chính bản triển khai; có key hoặc badge “sẵn sàng” chưa đủ.
- Được phép trực tiếp thao tác web, mở từng trang/tab/menu/dialog, nhập liệu, tải tệp, thêm/sửa/xóa dữ liệu thử thuộc phạm vi kiểm thử và sửa source/config dự án cần thiết. Được triển khai bản đã hoàn thiện tới target hợp lệ đang có. Không hỏi lại từng thao tác đã nằm trong quyền này.

Prompt này mở rộng và thay thế phạm vi thực thi của `DASHBOARD-POLISH-DEPLOY-MASTER.md` cho đợt mới: **toàn bộ giao diện được phép tinh giản có căn cứ**, không bắt buộc giữ nguyên từng card, câu chú thích hoặc mục menu cũ. Không chạy hai đợt sửa chồng lên nhau; xác minh owner/lock nếu đã có agent đang sửa cùng vùng. Hồ sơ cũ vẫn được giữ làm lịch sử.

Tự quyết các lựa chọn UI thông thường theo yêu cầu và source thực tế; không hỏi người dùng chọn từng màu/font/padding. Không tự mua dịch vụ, tạo tài khoản bên ngoài, gửi email, thanh toán, thay thông tin đăng nhập hoặc công khai secret. Nếu có bước thật sự thiếu quyền/credential/hạ tầng ngoài, hoàn tất phần độc lập và chuẩn bị kết quả cụ thể trước khi nêu đúng đầu vào còn thiếu.

## 2. Hàng rào vận hành bắt buộc

1. Đọc `AGENTS.md`. **TUYỆT ĐỐI KHÔNG STOP/KILL/RESTART/THAY CẤU HÌNH 9ROUTER `http://localhost:20128/`.** Không kill theo tên `node`, `python`, theo cây tiến trình rộng hoặc dọn cổng hàng loạt. Không đổi endpoint/cấu hình mặc định của coding agent để sửa ứng dụng. Giữ gateway nguyên trạng trong suốt nhiệm vụ.
2. Web local duy nhất tại **`http://127.0.0.1:3000`**, FastAPI nội bộ local tại **`127.0.0.1:8000`**. Không bàn giao UI ở 3001/3002. Khi cổng bận, xác minh PID/command line/thư mục/owner, dùng lại hoặc restart đúng tiến trình của dự án khi cần. Cổng test/staging cô lập không thay URL local bàn giao.
3. Giữ Next.js App Router + TypeScript strict + Tailwind/shadcn/ui + Lucide + Recharts và **một Backend Python/FastAPI Modular Monolith `/api/v1`**. Không dựng Backend hoặc framework UI mới để né việc đọc code hiện tại.
4. Kiểm `git status`/`git diff`, công việc đang chạy, source identity và dữ liệu liên quan trước sửa. Không ghi đè thay đổi chưa hiểu, không auto commit/push, không `git reset --hard`. Nếu chưa có commit, dùng manifest/hash và bản sao/patch có kiểm soát để truy vết/rollback; không bịa commit SHA.
5. Không xóa dữ liệu nghiệp vụ canonical, DB, tài khoản admin, Bronze lịch sử, Gold/model đang dùng hoặc hồ sơ QA/release cũ. CRUD thử dùng bản ghi/scope QA được theo dõi, tránh thông báo/đơn mua/thanh toán thật. Kiểm target trước mọi cleanup, chỉ thu hồi tài nguyên của chính đợt thử; không reset mật khẩu admin.
6. Key gateway/nhà cung cấp, password, DSN, session/cookie chỉ dùng phía server. Không in ra terminal/report/ảnh/HAR, không đưa vào Git, bundle, Docker layer/build args hoặc `NEXT_PUBLIC_*`. Không yêu cầu người dùng dán secret vào chat khi đã có cách cấu hình kín. Không chụp màn hình trang quản trị hiển thị secret chưa che.
7. UI người dùng phải dùng tiếng Việt đúng chính tả, câu ngắn, tên nghiệp vụ dễ hiểu. Bỏ chú thích về “demo”, “giả lập”, “dữ liệu mẫu”, “synthetic”, “mock”, mã phase và debug kỹ thuật. Không nhồi API/model/Parquet/token/schema vào dashboard hoặc trợ lý người dùng. Trang cấu hình kỹ thuật dành cho quản trị chỉ giữ thông tin thật sự cần để cấu hình, trình bày ở đúng quyền/ngữ cảnh.
8. Giữ provenance/classification trung thực trong API structured metadata, lineage, context AI, tests và hồ sơ nghiên cứu. Không đổi dữ liệu tổng hợp thành `REAL_DATA` để làm giao diện sạch. Không dùng thiếu dữ liệu doanh nghiệp thật để đình chỉ việc hoàn thiện đồ án.
9. Không tạo KPI hardcode, dữ liệu fallback giả, nút/filter giả, “đồng bộ thành công” giả hoặc kết quả AI giả. Không bỏ error handling, bảo mật, trợ năng hoặc test để ứng dụng trông gọn hơn.

## 3. Đọc đầu vào, xác lập baseline và lập đội thực tế

Đọc tài liệu và source đang có, không áp dụng máy móc trạng thái lịch sử:

- `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`.
- `docs/orchestration/DASHBOARD_OVERVIEW_SPEC_V4.md`, `docs/orchestration/PRODUCT_PLAN_V4.md`, `docs/orchestration/ACCEPTANCE_MATRIX_V4.md`, `docs/UNCONFIRMED_REQUIREMENTS.md`.
- `docs/qa/QA-46/LATEST_RUN.json`, lần theo report/finding/resolution/ảnh thực có; QA-46B cũ là tham chiếu regression, **không phải kết quả kiểm hiện tại**.
- Routes thực trong `apps/web/src/app/`, `apps/web/src/components/layout/app-shell.tsx`, `nav-items.ts`, shared UI và component từng module; các types/helpers/client/BFF và API caller tương ứng.
- `services/api/app/ai/providers/gemini.py`, `app/ai/service.py`, `app/ai/conversational_service.py`, `app/ai/llmops_service.py`, AI routes/guardrails, `app/core/config.py` cùng tests liên quan.
- `scripts/dev.ps1`, `scripts/run-with-env.py`, `scripts/deploy-public.ps1`, `scripts/verify-gemini-sdk-offline.py`, Dockerfiles, `infra/compose.deploy.yml`, `infra/compose.staging.yml`, env **example**, `docs/DEPLOY_ROLLBACK_RUNBOOK.md`.

Áp dụng skills thực có phù hợp: `retail-frontend-design`, `frontend-design`, `ui-ux-pro-max`, `retail-quality-assurance`, `vercel-react-best-practices`, `web-design-guidelines`, `ponytail`; dùng `graphify` khi truy source/quan hệ nếu khả dụng. Đọc hướng dẫn của browser/tool trước sử dụng. Quy định mới nhất của người dùng và `AGENTS.md` được ưu tiên khi skill còn nhãn demo hoặc đề xuất palette/layout không phù hợp. Không tự cài hàng loạt dependencies/skills.

### Đội 7 agent chuyên trách

Điều phối viên chính chia việc cho **7 agent chuyên trách song song nếu môi trường đủ slot**. Mỗi agent cần có task thật, phạm vi file/route, kết quả và bằng chứng; không chỉ liệt kê bảy vai trò trong báo cáo.

| Agent | Trách nhiệm và đầu ra | Quyền sở hữu chính |
| --- | --- | --- |
| A1 — Design System & Navigation | Baseline toàn khung, art direction, sidebar/header, typography/spacing, token và component dùng chung; review nhất quán. | AppShell, nav, token/shared primitives đã chốt. |
| A2 — Dashboard & Charts | Tái cấu trúc dashboard, KPI, biểu đồ, Top/bảng/cơ cấu, hành động và cá nhân hóa; trước–sau rõ. | Dashboard components/helpers và chart component được giao. |
| A3 — Business Workflows | Thanh lọc giao diện bán hàng/sản phẩm/kho/mua hàng/hoàn trả/lợi nhuận/đề xuất nhập; giữ CRUD, validation và giao dịch đúng. | Nhóm page/components nghiệp vụ được phân cụ thể. |
| A4 — Analytics & Decisions | Phân tích/báo cáo/dự báo/cảnh báo/quyết định/kịch bản/khách hàng/marketing/gợi ý: nhóm thao tác, chart/table và drill-down dễ hiểu. | Chia route rõ; không sửa chồng file dashboard/shared. |
| A5 — Data & Administration UX | Nguồn dữ liệu/chất lượng/jobs/từ điển/knowledge/tổ chức/settings/audit/ops/login và các route còn lại; chuyển thông tin kỹ thuật về đúng ngữ cảnh/quyền. | Forms/pages quản trị và route còn lại được giao. |
| A6 — AI Gateway & Deployment | Tìm nguyên nhân AI lỗi sau deploy; sửa adapter/config/network phía ứng dụng; test offline + live; lập kế hoạch triển khai/rollback. | Provider/config/launcher/infra và tests AI được lead phân công. |
| A7 — Browser QA & Release Verifier | Inventory route/control, session/data locks, browser interaction, screenshot/visual critique, kiểm số liệu/quyền/regression và postdeploy. | Test/evidence; lead tổng hợp hồ sơ chung và quyết định release. |

Điều phối viên theo dõi ownership, tích hợp source và quyết định triển khai; có thể tự thực hiện công việc trong lúc các agent chạy. A7 không được là người duy nhất nhìn UI: A1–A5 phải trực tiếp kiểm màn hình của phần mình khi có công cụ.

**Nếu Antigravity không cấp 7 slot/không có subagent API:** dùng tối đa concurrency thật, chia 7 vai trò thành các đợt, giữ công việc độc lập chạy song song và báo chính xác giới hạn. Không mở 7 chat ngoài/7 process rồi gọi đó là 7 agent, không bịa model/tên agent/“independent review”. Không dừng toàn nhiệm vụ chỉ vì thiếu slot.

### Tránh xung đột browser, file và dữ liệu

- Mỗi agent thao tác web có tab/context/profile/account hoặc scope thử riêng nếu công cụ hỗ trợ; cookie, tenant, bộ lọc và bản ghi thử không dùng chung tùy tiện.
- Nếu browser tích hợp chỉ có một context điều khiển: A7 giữ lịch/lock, các agent luân phiên thực hiện hành trình có ảnh; trong lúc chờ browser vẫn đọc source, thiết kế và sửa file riêng. **Không để bảy agent cùng điều khiển một tab.** Không tạo bypass phiên/quyền để chạy song song.
- Một owner cho token/AppShell/nav/core helper/package/migration/schema. Agent khác gửi đề xuất cho owner; không cùng sửa một file. Trước shared patch thông báo caller/impact; chỉ lead cập nhật status/report tổng hợp.
- Test có ghi dữ liệu dùng namespace/bản ghi định danh theo run/agent; dữ liệu chung chỉ đọc hoặc có lock và ledger. Backup trước thay đổi có rủi ro.

## 4. Giai đoạn I — Thao tác thực tế, chụp ảnh và tìm chỗ cần bỏ

Thực hiện audit tập trung nhưng có coverage toàn hệ thống **trước khi thay khung chung**. Sau khi baseline của một vùng đã được lưu, có thể cho vùng độc lập chuyển sang sửa; không phải ngồi chờ mọi agent xong toàn bộ audit.

1. Mở web thật tại `http://127.0.0.1:3000`; dùng browser tích hợp Antigravity khi có, nếu không thì công cụ browser/Playwright thực sự được hỗ trợ và ghi rõ. Không giả đã điều khiển Antigravity khi chỉ chạy HTTP hoặc đọc source.
2. Liệt kê routes từ filesystem + navigation + link trong app và đối chiếu runtime/quyền. Khám phá cả route không nằm trên sidebar; số route dựa bản hiện tại, không mặc định 31/36 theo report cũ.
3. Đi qua từng route hợp lệ và từng tab/trạng thái chính, ghi title, mục đích, CTA, filter, bảng, chart, dialog/drawer, hành vi tải/xuất và lỗi thấy được. Với quyền không có, kiểm đúng 401/403 thay vì giả dữ liệu để mở trang.
4. Click/hover/focus/nhập liệu/thử lưu/hủy/tìm kiếm/sort/phân trang/lọc/xuất file và CRUD QA khi cần. Control điều kiện phải mở ra kiểm; nút phá hủy cần thử cả hủy và xác nhận trên dữ liệu thuộc đợt kiểm.
5. Chụp ảnh thật: tối thiểu một ảnh desktop mỗi page template/route nhìn khác nhau, ảnh trạng thái tương tác có vấn đề và ảnh mobile cho từng template. Dashboard cần đầu–giữa–cuối trang, tooltip/chart/table/drawer cùng desktop/tablet/mobile. Ảnh phải gắn route, viewport, role, scope/filter, thời điểm và source version; không chỉ có file PNG không biết đang xem gì.
6. **Đọc ảnh trực tiếp**, ghi lỗi về bố cục, typography, nhãn, mật độ, khoảng trống, thứ tự hành động, tràn/cắt/đè, chart mơ hồ, kỹ thuật thừa. Console sạch không có nghĩa UI đẹp.
7. Chọn các hành trình quan trọng để đo trước–sau cùng điều kiện: thời gian đến dữ liệu dùng được, số request lặp, thao tác tới thông tin chính và lỗi/stall quan sát được. Không bịa p95/FPS hoặc số bước nếu chưa đo.

Mỗi phát hiện có: ID, route/control, vấn đề cụ thể và tác động, evidence trước sửa, hướng xử lý, owner, priority, acceptance và bằng chứng kiểm lại. Đặt ưu tiên cao cho UI chính khó đọc/chật/rối dù không crash; không đẩy mọi lỗi diện mạo xuống “P3 có thời gian mới làm”.

### Ma trận thanh lọc bắt buộc

Mọi khối/widget/mục nav/nhãn hoặc control đáng xem xét được phân loại:

| Quyết định | Khi áp dụng | Cách thực hiện |
| --- | --- | --- |
| KEEP | Phục vụ tác vụ/ra quyết định cụ thể, đúng nguồn và có ích ở vị trí hiện tại. | Giữ và cải thiện cách đọc/tương tác. |
| COMBINE | Lặp cùng thông tin/luồng hoặc nhiều card/filter rời rạc có thể thống nhất. | Gộp thành vùng/control dùng được, tránh KPI trùng và request trùng. |
| MOVE | Có giá trị nhưng quá sâu/kỹ thuật/ít thường dùng đối với màn hình này. | Đưa vào tab, chi tiết, menu phụ, cấu hình hoặc trang quản trị theo quyền; đường vào rõ. |
| REMOVE | Trang trí thừa, chú thích vô ích, nút không có tác dụng, nội dung lặp, placeholder/code chết đã xác minh. | Gỡ UI/code liên quan khi an toàn, cập nhật caller/link/test tương ứng. |

Ghi lý do và điểm đến thay thế của mỗi thay đổi đáng kể. Được chủ động quyết định theo quyền người dùng đã cấp, không cần xin phê duyệt từng ô. Không suy “ít được dùng” từ cảm giác hoặc không có telemetry. Thiếu dữ liệu trong một scope không chứng minh tính năng vô ích; lỗi có thể sửa không phải lý do xóa tính năng cần thiết.

Được gộp/giảm menu và loại phần UI không còn giá trị. Với capability nghiệp vụ độc lập chưa có bằng chứng nên bỏ, ưu tiên chuyển sang luồng phụ/quyền phù hợp. Trước xóa module/endpoint phải đọc callers, job, API/Mobile contract, test và dữ liệu liên quan; không drop bảng/history hay bỏ kiểm soát bảo mật trong cuộc thanh lọc UI. Giữ deep link/redirect tương thích khi đổi đường đi.

## 5. Giai đoạn II — Thiết kế lại khung và sidebar

Chốt ngắn một hướng thiết kế thống nhất từ ảnh baseline và brand hiện có, rồi triển khai. Dùng `DESIGN.md` làm nguồn token, Be Vietnam Pro, navy/cobalt/teal, nền sáng và chart accent có tương phản. Không đổi sang landing page, cyberpunk/neon, gradient dày hoặc một UI kit mới chỉ vì skill search gợi ý. Có thể điều chỉnh density/type/spacing tokens có căn cứ và cập nhật quy chuẩn, không rải override tùy tiện.

### Sidebar nhỏ gọn, phân cấp dễ hiểu

- Đo computed font/row/width hiện tại. Nhãn mục chính hiện dùng `text-sm` ở AppShell: thử **13px**, line-height khoảng **20px**, thay vì hạ toàn bộ body xuống chữ bé. Đây là mức xuất phát để review; đạt đúng cảm giác nhỏ hơn một chút và đọc rõ dấu tiếng Việt ở zoom thường/200%.
- Nhãn nhóm khoảng 11–12px theo token, không ALL CAPS/tracking quá rộng hoặc chữ 9–10px khó đọc. Icon 16/20px đúng vai trò, nhãn có dấu đầy đủ, không mỗi dòng một cỡ.
- Thử chiều rộng desktop khoảng 240px thay cho 260px nếu tên mục vẫn đọc được; collapsed rail khoảng 64–76px theo layout thực tế. Chuẩn hóa qua token sau khi kiểm chứng, không giảm width khiến mọi nhãn thành dấu ba chấm.
- Tổ chức khoảng 4–5 nhóm theo cách người bán lẻ làm việc, ví dụ Kinh doanh / Dự báo & Quyết định / Dữ liệu / Quản trị. Đây là hướng tổ chức, không ép tên nếu grouping thực tế tốt hơn. Ưu tiên **nhóm → mục chức năng**, hạn chế nhiều tầng accordion lồng nhau; các subflow để tab trong trang khi hợp lý.
- Gộp các mục thực sự trùng tác vụ; chuyển chức năng cấu hình sâu về đúng vùng quản trị. Menu vẫn theo RBAC/capability; không đặt toàn bộ công cụ nền tảng cạnh công việc bán hàng của viewer.
- Active route rõ; khi mở deep link, nhóm chứa trang tự mở; trạng thái thu gọn hợp lý khi reload/đổi người dùng. Không đóng cả sidebar thành một danh sách phải mở từng nhóm mới tìm được Tổng quan.
- Dòng desktop gọn khoảng 34–38px khi phù hợp pointer; bản touch có hit target đủ lớn, không hi sinh trợ năng để có thêm dòng. Collapsed icon có accessible name/tooltip và cách mở bằng keyboard.
- Sidebar dài có vùng cuộn nội bộ đúng, logo/account không nuốt không gian, không tràn cả page. Mobile là drawer rõ nút đóng, overlay, Escape, focus trap/return focus. Không che CTA hay bộ lọc ở 375px.
- Footer sidebar bỏ slogan/copy/status/badge lặp không giúp tác vụ. Chỉ giữ danh tính/thao tác cần thiết; không đưa gateway/model/phase lên đó.

### Header, forms, bảng và các template dùng chung

- Header gọn: tên trang, ngữ cảnh cần thiết và hành động thiết yếu; bỏ đoạn mô tả lặp với tiêu đề. Tenant/store switch thật dễ nhận biết và không tràn ở tablet.
- Mỗi trang có một mục tiêu chính, CTA chính rõ, thao tác phụ trong vị trí nhất quán. Filter rút gọn cái thường dùng; filter nâng cao mở được và cho biết đang áp dụng. Không tạo “bộ lọc nâng cao” rỗng.
- Bảng dùng cột chính vừa đủ, cột phụ mở chi tiết hoặc tùy chỉnh khi có giá trị; số căn phải/tabular, pagination/sort/search thật, row action nhất quán. Không bắt người dùng đọc một bảng 30 cột để xử lý việc đơn giản.
- Forms nhóm theo thông tin, nhãn tiếng Việt, validation tại chỗ, giữ input khi lỗi, chặn double-submit. Dialog/drawer chỉ đúng một flow; thao tác hủy không ghi DB; thành công có phản hồi thực.
- Các trang login, đổi mật khẩu, settings và quản trị cũng phải cùng brand và hoàn thiện. Không đổi cơ chế auth hoặc reset admin để làm trang login đẹp.

## 6. Dashboard: thiết kế lại theo thứ tự ra quyết định

Dashboard là phần đầu tư visual nhiều nhất. Tạo **bố cục mặc định mới**, không chỉ đổi màu các card hiện có. Câu hỏi cần trả lời nhanh: “Kết quả ra sao?”, “Đang biến động ở đâu?”, “Việc nào cần làm tiếp?”.

### Bố cục mục tiêu

1. **Dải đầu gọn:** tên trang và toolbar kỳ/phạm vi, làm mới, xuất, tùy chỉnh. Một dòng ngữ cảnh cập nhật ngắn khi cần; không ba tầng badge/status/giải thích trước KPI.
2. **KPI có ưu tiên:** một nhóm chỉ số cốt lõi, thông thường 4–6 theo nguồn/thực tế, revenue/order/AOV và chỉ số có giá trị điều hành. Gộp chỉ số lặp; chỉ số chuyên sâu chuyển xuống vùng phù hợp. Nhãn, đơn vị, kỳ so sánh rõ; không thêm chỉ số vô nghĩa để lấp ô.
3. **Xu hướng chính đủ lớn:** doanh thu hoặc số đo đang chọn theo thời gian, so kỳ và dự báo nếu scope hỗ trợ. Đây là trọng tâm vùng giữa, không bị co thành một biểu đồ nhỏ bằng mọi card khác.
4. **Đóng góp kinh doanh:** Top sản phẩm, cơ cấu danh mục, cửa hàng/kênh. Chọn dạng chart/table dễ đọc nhất cho số nhóm thực, có đường xem đủ danh sách. Không bắt buộc dùng donut để trông có nhiều biểu đồ.
5. **Việc cần xử lý:** cảnh báo/khuyến nghị ưu tiên, lý do, thời điểm và hành động đúng quyền. Gom card trùng; không show hàng chục cảnh báo không có thứ tự hoặc câu AI chung chung.
6. **Phân tích sâu:** dự báo, mục tiêu/kết quả, tồn kho–mua hàng–lợi nhuận, khách hàng/marketing/gợi ý/kịch bản theo giá trị và quyền. Có thể dùng nhóm/tab/widget tùy chỉnh; không cần tất cả hiện cùng lúc trong bố cục mặc định.
7. **Dữ liệu/hệ thống:** chất lượng, tiến trình, nguồn và đồng bộ trình bày gọn ở nơi thích hợp/cho role phù hợp; chi tiết kỹ thuật không chiếm ưu tiên trước doanh thu và hành động.

Không thiết kế một trang cuộn bất tận chỉ để chứng minh đủ tính năng; cũng không làm dashboard rỗng vì bỏ hết widget. Dùng D01–D20 và inventory hiện có làm **ma trận khả năng**, cho biết mỗi khả năng được giữ/gộp/chuyển/bỏ ở đâu. Không bắt buộc giữ 20 card visible. Các quyền/xuất/cá nhân hóa/ảnh chụp/dữ liệu cập nhật cần thiết vẫn hoạt động.

Giữ saved dashboards và chia sẻ theo ACL: layout cũ không bị ghi đè khi mount, widget key cũ có mapping/compatibility khi đổi cấu trúc, reset mặc định mới hoạt động. Người dùng có thể bật lại widget hợp lệ nếu widget chỉ bị bỏ khỏi mặc định. Không bỏ chức năng cá nhân hóa chỉ để refactor grid dễ hơn.

### Biểu đồ phải đẹp vì rõ thông tin

- Trục có đơn vị và ticks hợp lý; tiền rút gọn nghìn/triệu/tỷ nhất quán, tooltip có số chính xác. Ngày/locale/timezone đúng. Series màu theo semantic tokens đã kiểm tương phản, không dùng màu nhạt không thấy được.
- Thực tế / cùng kỳ / dự báo khác nhau bằng nhãn và kiểu nét ngoài màu. Vùng dự báo bắt đầu đúng ngày; interval chỉ từ lower/upper thật, không bịa mức tin cậy. Không gọi `100 - WAPE` là độ chính xác.
- Chọn grain/window phù hợp kỳ dài, tránh hàng trăm nhãn chồng. Nếu chart chỉ xem một cửa sổ trong kỳ thì nói rõ khoảng xem và giữ tổng kỳ đúng; zoom/grain selector phải làm việc thật, không cắt dữ liệu trong im lặng.
- Bar/line/area nhẹ cho xu hướng/xếp hạng; biểu đồ tròn chỉ khi ít nhóm và so sánh có ý nghĩa. “Khác” reconcile với tổng và mở được chi tiết. Không chart 3D, đường cong tạo đỉnh giả hoặc hai trục gây hiểu sai.
- Tooltip mở ở đầu/giữa/cuối, nhiều series, sát mép viewport; không bị cắt/đè bởi card/tâm donut/sticky header. Có phương án xem giá trị bằng touch/keyboard/bảng dữ liệu; hover không chứa thông tin bắt buộc duy nhất.
- Legend, lọc, đổi số đo và drill-down có trạng thái/action thật. Click giữ scope/kỳ hợp lệ; so kỳ align theo date keys đúng contract.
- `0`, số âm, `null`, thiếu ngày và chưa có nguồn là các trạng thái khác nhau. Không đổi thiếu thành 0, không nối line qua khoảng trống trái contract, không sinh `NaN/Infinity`.
- Mỗi chart có chiều cao đủ đọc và không nhảy khi tải; trên mobile đổi layout/window/labels hợp lý, không ép chart desktop vào 300px rồi thu nhỏ font.

### Hover, chuyển động và cảm giác mượt

Dùng hover/focus/active/selected rõ, transition khoảng 120–220ms theo token và kiểm bằng mắt. Animation chỉ giúp hiểu thay đổi, không phát lại chart khi hover, remount sau mỗi filter phụ, count-up giả hay shimmer vô hạn. Tôn trọng reduced motion, giữ kết quả đọc được khi tắt animation. Bản QA cũ đã sửa một số animation/StrictMode: không bật lại lỗi để có hiệu ứng.

## 7. Thanh lọc các phân hệ còn lại và giữ logic đúng

A3–A5 review từng route thực trong phạm vi phân công; không chỉ chỉnh dashboard rồi tuyên bố toàn hệ thống hoàn thiện. Chuẩn hóa page header, filter/toolbar, table/chart, forms, detail/actions và trạng thái. Chỉ sửa nghiệp vụ khi thấy lỗi thật hoặc cần cho UI đang làm; không thêm hàng loạt phân hệ mới.

- Sales/import: luồng chọn tệp → preview/kiểm lỗi → xác nhận → kết quả rõ; phân biệt số đơn/số dòng, giữ chống trùng/idempotency và kiểm tệp.
- Products/inventory/purchasing/finance: nhóm thông tin phù hợp tác vụ; tìm/sửa/xem lịch sử thuận tiện; không lẫn tồn hiện tại/tồn cuối kỳ/phát sinh, không mất validation hoặc transaction vì gộp form.
- Analytics/reports/forecast: chart/table đọc được, scope/đơn vị thống nhất; file xuất thật khớp filter/snapshot, không chỉ toast. Forecast hiển thị đúng kỳ/horizon/interval, metric evaluation là sai số theo nghĩa thật.
- Decisions/alerts/scenarios: phân biệt ưu tiên/trạng thái/xác suất; hành động xem/đọc/duyệt/xử lý không lẫn nhau. Các proposal/outcome/target có căn cứ và đúng quyền; Cancel không thay đổi dữ liệu.
- Customer/marketing/recommender: bỏ lời quảng cáo, score/percent thiếu căn cứ và card trùng; giữ thông tin hỗ trợ quyết định có nguồn, chi tiết nhạy cảm theo quyền.
- Data/jobs/knowledge/platform: thông tin tiến trình/chất lượng dễ hành động, không ném JSON/stack/đường dẫn cho người dùng. Configuration sâu nằm đúng quyền; không bỏ khả năng vận hành hoặc log kiểm toán để màn hình trống hơn.
- Settings/organization/audit/ops: nhóm theo mục đích, tránh một form cực dài; kiểm labels, nguy cơ thay đổi, save/cancel/error. Tính năng chưa có cấu hình ngoài phải báo đúng trong ngữ cảnh phù hợp, không công bố thành công giả.

Tất cả khối dữ liệu có **Loading / Empty / Error**, thêm stale/partial/forbidden khi cần. Widget lỗi riêng không kéo sập cả trang. Có retry thật, không loop; request cũ không đè filter mới; cache không rò chéo user/tenant. UI không tính lại business math rải trong JSX.

## 8. Nhánh A6 — Sửa AI qua 9router tới mức hoạt động trên bản deploy

Đây là công việc phải giải quyết thực tế, không chỉ thêm một thông báo “chưa cấu hình”. “Làm mọi cách” được hiểu là chủ động tìm giải pháp kỹ thuật phù hợp trong quyền đã cấp, vẫn bảo vệ key, dữ liệu và 9router.

### 8.1 Lập sơ đồ đường đi và kiểm từng tầng

Xác định topology thật: **browser → Next.js/BFF → FastAPI → 9router/provider → FastAPI → UI**. FastAPI native cùng máy, container trên cùng host và server từ xa là ba trường hợp khác nhau. Đừng mặc định đang chạy Docker chỉ vì có compose.

Tạo bảng đã che bí mật cho local và deploy: cấu hình được nạp từ nguồn nào, bật/tắt generation, có key hay chưa, protocol/base URL hợp lệ, model/alias, đường mạng, timeout, HTTP/result code đã quan sát. Không dump toàn bộ env/HTTP headers/body nhạy cảm. Configured status chỉ là kiểm cờ cục bộ, không chứng minh upstream gọi được.

Các điểm đã thấy trong source và **phải kiểm lại trên phiên bản hiện tại**:

1. `infra/compose.deploy.yml` mặc định `DEPLOY_GEMINI_ENABLED=false`; staging chủ động tắt generation. Kiểm biến có đi vào đúng tiến trình API không. Sửa env ở máy host không tự cập nhật container/tiến trình đã chạy.
2. `GeminiProvider` dùng **OpenAI-compatible chat completions** khi có `GEMINI_BASE_URL`; khi base URL trống chuyển sang SDK Google trực tiếp. Khóa gộp của 9router không mặc nhiên là khóa Google hợp lệ. Không để mất base URL lúc deploy rồi gửi gateway key tới nhầm provider.
3. Gateway path hiện được ghép `base_url + /chat/completions`, auth `Authorization: Bearer ...`, `stream: false`. Xác minh base path thực, ví dụ `/v1` nếu endpoint yêu cầu; không sinh `/v1/v1` hoặc `/chat/completions/chat/completions`. Kiểm alias/model được 9router cấp thật; không đoán model từ tên mặc định trong example.
4. `_normalize_gateway_base_url` hiện chỉ cho HTTP với `localhost/127.0.0.1/::1`; **HTTP `host.docker.internal` có thể bị reject trước cả kết nối mạng**. Không chỉ thay hostname rồi kết luận đã sửa. Không bỏ validation, bật HTTP tùy ý, `verify=False`, follow redirect bừa hoặc cho request người dùng chọn upstream tùy ý.
5. `localhost` trong container/server từ xa không phải PC đang có 9router. `host.docker.internal` cũng không bảo đảm truy cập được service chỉ bind loopback trên host. Kiểm DNS/route/bind/firewall/TLS từ chính runtime API, không chỉ curl từ PowerShell host.
6. `scripts/dev.ps1`, `scripts/run-with-env.py`, `scripts/deploy-public.ps1` có cách nạp env/process inheritance cần kiểm. Script deploy native hiện truyền một `--env-file`, trong khi biến đã export ở phiên dev có thể không tồn tại khi khởi chạy ở phiên/service khác hoặc có giá trị cũ override file. Đọc loader và xác minh resolved config kín đáo; sửa quy trình load cần thiết, không hardcode secret vào script.
7. Proxy môi trường, `trust_env`, DNS, connect/read timeout, outbound policy, TLS chain và BFF timeout có thể khác local. Không tăng mọi timeout vô hạn hoặc retry liên tục để che lỗi 401/403/404/429.

### 8.2 Chọn giải pháp phù hợp và ít xáo trộn nhất

- **Nếu Web/FastAPI production vẫn trên PC có 9router:** giữ cuộc gọi AI server-to-server ở loopback và chỉ publish Web theo target đang dùng. Kiểm quy trình production thật sự nạp cùng cấu hình gateway hợp lệ. Không cần công khai cổng 20128 để người dùng ở ngoài gọi AI.
- **Nếu API chạy container trên chính host:** xác minh phương án private bridge/TLS/forwarder hiện có được hỗ trợ. Chỉ bổ sung đường kết nối hẹp, có kiểm soát theo nhu cầu thực sự nếu cần; giữ nguyên tiến trình/bind/config 9router. Không mở port 20128 ra Internet hoặc đổi cả gateway sang `0.0.0.0` cho nhanh. Mọi trusted endpoint phải là cấu hình server cố định, có allowlist/ACL phù hợp và regression tests; không nới lỏng validation cho URL bất kỳ.
- **Nếu API deploy trên máy khác:** tìm đường private/VPN/relay TLS có xác thực đã có quyền sử dụng tới gateway, hoặc cấu hình trực tiếp provider bằng credential đúng của provider nếu thực sự có sẵn. Key gộp không tự tạo ra đường mạng. Không tự mua server, cài VPN/global network config hoặc đưa gateway public không bảo vệ. Nếu thiếu hạ tầng ngoài không thể tạo hợp lệ trong phiên, chuẩn bị code/config và nêu đúng đầu vào còn thiếu, không giả đã giải quyết.
- Không đổi provider/model chỉ để có một câu trả lời bất kỳ mà bỏ grounded context/quyền/verifier. Có thể chọn alias/model được cấu hình thực và tương thích trong pool được phép; ghi lựa chọn, giữ contract/budget và không khẳng định tên underlying model nếu router không xác nhận.
- Giữ Backend làm nơi giữ key và gọi upstream. Không chuyển sang browser gọi 9router, không embed key trong HTML/JS. Lỗi upstream được sanitize nhưng vẫn có mã/correlation nội bộ an toàn giúp chẩn đoán; UI nói tiếng Việt dễ hiểu.

### 8.3 Kiểm thử AI bắt buộc

1. Bổ sung/chạy test có ý nghĩa cho URL normalization, protocol/key mode, env precedence/launcher khi sửa, path/auth không lộ key, response parsing, timeout/401/403/404/429/5xx/invalid JSON và usage metadata. Các lỗi quota/upstream dùng test transport khi thích hợp, không cố làm hết quota thật.
2. Kiểm DNS/TCP/TLS/HTTP/auth/protocol từ đúng API runtime. `GET /models` chỉ dùng nếu gateway hỗ trợ; endpoint đó thành công không thay cho generation. Không coi 404 ở một probe tùy chọn là bằng chứng toàn provider hỏng.
3. Gọi generation thực tế, số lượt giới hạn, không stress trả phí. Kiểm đúng provider result, không cache cũ, rule-based text hoặc fallback giả. Ghi timestamp/correlation và kết quả đã làm sạch; không lưu raw credentials/conversation riêng tư.
4. Tại **URL deploy cuối**, đăng nhập, mở Trợ lý, hỏi một câu bám KPI/kỳ/scope đang chọn, rồi một câu tiếp nối trong cùng hội thoại. Đối chiếu số tiền/số đơn hoặc sản phẩm được dẫn với nguồn/query độc lập; thử scope/quyền phù hợp. UI phải nhận và hiển thị câu trả lời thật từ luồng BFF→API→gateway, không chỉ test curl trực tiếp.
5. Câu trả lời ngắn, rõ, dùng tiếng Việt; không dump tool trace, prompt, tên model/API, SQL hoặc mã dữ liệu cho người dùng. Căn cứ có đường xem phù hợp và metadata vẫn giữ verification/provenance trung thực. Không tự gán VERIFIED cho mọi đầu ra LLM.
6. Refresh/reload/phiên mới không làm mất cấu hình provider; mở dashboard/hover/polling/đổi tab không tự gọi LLM trả phí. Thử retry sau lỗi có kiểm soát, ngăn double-submit và thông báo bị treo.

Chỉ ghi **`AI_LIVE_DEPLOY_VERIFIED`** khi đã chứng minh trên bản deploy. `configured=true`, offline tests pass hoặc AI local chạy được là các trạng thái riêng. Không được coi AI đã sửa xong chỉ vì ẩn badge lỗi hoặc tắt hẳn chức năng.

## 9. Giai đoạn III — Tích hợp, kiểm thử ổn định và review diện mạo

Sau mỗi nhóm sửa, agent tự kiểm rồi A7/agent khác kiểm lại khi có thể. Sau tích hợp, chốt source cuối và chạy gate một lần đầy đủ; có sửa tiếp thì retest phần ảnh hưởng trên source mới, không dùng PASS cũ cho phiên bản khác.

### Kiểm tra tự động và dữ liệu

- Đọc `apps/web/package.json` và scripts thật. Chạy `npm.cmd run test:unit`, `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build` (hoặc lệnh tương đương đúng môi trường).
- Build cô lập khỏi `.next` đang phục vụ cổng 3000; dự án có `NEXT_DIST_DIR`, xác minh cách dùng và generated types trước chạy. Không để nhiều agent build/typecheck ghi cùng output hoặc xóa `.next` đang được dùng.
- Mọi thay đổi Backend có pytest cho schema/endpoint/permissions/tính toán/edge cases tương ứng; chạy full gate phù hợp quy định dự án. Dùng test DB đã xác minh, không để fixture xóa canonical DB. Không tắt/skip/hạ test expected để xanh.
- Đối soát KPI/chart/table/export theo metric definition, source/tenant/store/kỳ/snapshot. Orders khác transaction lines, AOV có mẫu số hợp lệ; so kỳ bằng 0/thiếu không ra phần trăm giả. Inventory/cost/profit/forecast giữ ngữ nghĩa và coverage thật.
- Route/nav mapping mới không làm mất deep links, quyền Backend, Mobile contract, saved layouts và chia sẻ. Nếu thực sự bỏ capability đã xác minh, cập nhật caller/docs/tests bằng lý do rõ; không xóa test để lấp lỗi.

### Browser và visual acceptance

- Đã mở toàn bộ routes thuộc scope hiện hành, thử các control/tabs/flow quan trọng và có coverage ledger. Route bị gộp/đổi có mapping và redirect/đích hợp lý; không tính “đã xóa nên khỏi test” khi còn link gọi.
- Kiểm `admin`, `manager`, `analyst`, `viewer` và chưa đăng nhập theo rủi ro; scope/tenant Backend được enforce, không chỉ ẩn menu. Không cần toàn bộ tổ hợp mọi role×viewport×filter, nhưng mỗi yêu cầu có ca đại diện và evidence.
- Viewport 1920/1440/1280/1024/768/375px, thêm mobile khác khi cần; **browser zoom thật 200%**, không chỉ resize viewport. Sidebar nhỏ hơn một chút nhưng đọc rõ, đủ touch/keyboard; không mất dấu tiếng Việt.
- WCAG AA, focus-visible, labels/accessible name, thứ tự heading/focus, Escape/focus trap/return focus, reduced motion và cách xem giá trị chart không cần hover. Không xóa outline để đẹp.
- Loading/empty/error/partial/stale/401/403, filter nhanh, request hủy/lỗi, form retry và chống gửi trùng. Fault injection ở browser/test context; không tắt 9router hoặc API canonical để tạo lỗi.
- Lưu layout/reload/reset/share/revoke; snapshot số liệu; tải file thật và đọc nội dung xuất; drill-down giữ scope; login/đổi mật khẩu/logout vẫn đúng.
- Kiểm console/page errors/network lỗi ngoài ý muốn, request lặp, layout shift, tooltip clipping, overflow, long names/large values/null/negative, page lần tải đầu/StrictMode.
- **Đọc before–after cạnh nhau** cùng route/role/filter/viewport/snapshot khi có thể. Bố cục phải thực sự gọn và dễ nhìn hơn; ghi computed font/sidebar dimensions, vùng bị gộp/bỏ và việc người dùng tìm thông tin ra sao. Không tự nhận “đẹp hơn 80%”.

A1 và A7 phải critique vòng cuối: sidebar có còn nhiều lớp/nhãn lặp không; dashboard có còn card dàn đều thiếu trọng tâm không; chart có đọc được trên màn hình thường không; các trang phụ có bị bỏ quên không. Thấy vấn đề thuộc phạm vi thì sửa và kiểm lại, không dừng ở câu “đề xuất cải thiện sau”.

## 10. Giai đoạn IV — Deploy có AI, kiểm sau phát hành và rollback

Người dùng đã cho phép triển khai. Xác minh target/cấu hình có sẵn ngay đầu đợt để A6 xử lý phụ thuộc sớm; tới đây triển khai bản đã test, không hỏi lại chung chung có muốn deploy không.

1. **Đúng target:** xác minh URL/runtime đang dùng; phân biệt production local native, Docker staging và public/remote. `scripts/deploy-public.ps1` hiện có đường native3000/8000 + Cloudflare Quick Tunnel, compose có đường container riêng. Không tự chuyển topology hoặc mở thêm tunnel chỉ vì có file cấu hình. Tunnel tạm không được gọi là domain ổn định; nếu dùng đường này phải ghi vòng đời URL/phụ thuộc máy host đúng thực tế.
2. **Bảo toàn tiến trình:** script native hiện kiểm cổng trống và có thể build `.next`; đọc trước khi chạy. Nếu app đang chạy, xác minh từng PID để reuse/thay đúng service dự án với rollback; không kill rộng để làm cổng trống. 9router giữ nguyên tuyệt đối. Start-Process helper/service dùng cửa sổ ẩn.
3. **Cô lập Docker:** deploy/staging có thể trùng host ports 5440/18100/13100 và tên container; kiểm project/container/volume identity trước. Không `down -v`, prune hoặc xóa volume. Không bàn giao 13100 làm URL local thay 3000.
4. **DB/data/model:** migration không tự có admin/data/Gold/model. Xác minh bản deploy có tài khoản hợp lệ, namespace/classification, snapshot/artifact/checksum và dữ liệu nhất quán. Compose hiện dùng PostgreSQL17 trong khi local có thể18: không mount data dir major khác hay restore không kiểm tương thích. UI polish ưu tiên không migration; nếu có thay đổi schema thật, phải có kế hoạch riêng.
5. **Origin và session:** kiểm `APP_ORIGIN` parser, CORS, proxy headers, HTTPS, Secure/SameSite/domain, login/refresh/logout và mutation tại URL thật. Không tắt auth/CSRF, mở CORS `*` hoặc đưa key ra client để vượt kiểm. Target public có kiểm soát truy cập phù hợp; không tự reset admin hay công khai tài khoản mật khẩu yếu.
6. **Readiness thật:** API `200 READY` với dependency cần thiết; Web route tồn tại trả status/body đúng và BFF đã xác thực hoạt động. Dockerfile Web hiện dùng `/health` với điều kiện `<500` có thể coi 404 là healthy: xác minh/sửa tiêu chí cần thiết, không dùng container xanh thay cho browser acceptance.
7. **Release identity và backup:** lưu source hash/revision, artifact/image digest/tag, cấu hình đã che bí mật, phiên bản trước và cách hoàn nguyên. Backup dữ liệu bị tác động, kiểm khôi phục theo runbook; không ghi backup chứa secret vào docs/Git. Không downgrade DB hoặc restore dữ liệu theo thói quen khi chỉ gặp lỗi Web.
8. **Kiểm chính bản deploy:** browser mở login, đăng nhập, dashboard dữ liệu thật từ nguồn hiện có, filter, tooltip, một flow nghiệp vụ đã sửa, file xuất, lưu layout và một ca quyền; **AI live từ UI theo mục 8.3**. Kiểm version, log đã làm sạch, runtime/DB/Gold và local3000/API8000/9router sau triển khai.
9. **Thất bại:** sửa có kiểm soát hoặc rollback đúng service/artifact và xác minh bản trước hoạt động; giữ DB/history/gateway. Không công bố deploy thành công khi vừa rollback hoặc chỉ build được image.

Nếu target/access/hạ tầng ngoài thật sự thiếu sau khi tra nguồn được phép và thử các phương án phù hợp, bàn giao code/test/artifact/cấu hình mẫu/runbook cụ thể; chỉ rõ đúng đầu vào còn thiếu và nơi cấu hình kín. Không yêu cầu gửi secret vào chat. Báo riêng `UI_VERIFIED`, `AI_LOCAL_VERIFIED`, `AI_LIVE_DEPLOY_VERIFIED`, `DEPLOYED_VERIFIED`, `READY_TO_DEPLOY_PENDING_USER_ACTION` hoặc `ROLLED_BACK` theo thực tế; **toàn nhiệm vụ chưa hoàn tất nếu mục AI deploy vẫn chưa được giải quyết**. Không biến việc tắt AI/ẩn lỗi thành tiêu chí nghiệm thu.

## 11. Tiến độ, bằng chứng và điều kiện hoàn thành

Các mốc xuyên suốt, tự chuyển khi đủ điều kiện:

| Mốc | Kết quả phải có |
| --- | --- |
| M0 | Baseline/source/runtime/deploy topology, đội thật + ownership/locks, route inventory. |
| M1 | Screenshot audit, findings và quyết định KEEP/COMBINE/MOVE/REMOVE; hướng thiết kế thống nhất. |
| M2 | Sidebar/AppShell/shared templates và bố cục dashboard mới đã hoạt động. |
| M3 | Các trang còn lại được thanh lọc/đồng bộ, charts/interactions và AI deployment fix được tích hợp. |
| M4 | Đối soát dữ liệu, tests/browser/visual review cuối, sửa và retest findings. |
| M5 | Artifact/config/backup/readiness, deploy và browser + AI live tại URL cuối. |
| M6 | Handover, version/URL/rollback/status trung thực và thu hồi tài nguyên QA an toàn. |

Cập nhật cho người dùng khi có kết quả quan trọng/xong một nhóm việc và tối đa khoảng 60 giây khi đang làm: việc đã làm, issue đã xác minh/sửa, agent đang làm phần nào và bước tiếp. Dùng số thực/coverage, không bịa phần trăm, không chỉ “đang xử lý”. Nếu công cụ yêu cầu người dùng takeover/đăng nhập, tuân thủ và ghi đúng bước bị chặn; các việc độc lập vẫn tiếp tục khi được phép.

Lưu một run mới, giữ nguyên hồ sơ cũ:

```text
docs/qa/SYSTEM-REFINEMENT/<run_id>/
  PLAN_AND_PROGRESS.md
  ROUTE_AND_CONTROL_COVERAGE.csv
  SIMPLIFICATION_DECISIONS.csv
  FINDINGS_AND_RESOLUTIONS.md
  UI_BEFORE_AFTER.md
  TEST_RESULTS.json
  AI_AND_DEPLOYMENT.md
  FINAL_REPORT.md
  screenshots/before/
  screenshots/after/
  screenshots/deploy/
```

Hồ sơ cần gọn, có tác dụng kiểm chứng: command/case thực, source identity, exit code/count, route/control, kết quả, evidence, AI network/protocol đã che bí mật và deployment version/URL/rollback. Phân biệt `PASSED`, `FAILED`, `NOT_RUN`, `BLOCKED`; không bịa coverage100%, ảnh đã review, CI live hoặc agent độc lập. Lead cập nhật `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md`; update design docs/tokens/architecture khi thay đổi thực sự tương ứng.

Chỉ chốt hoàn thành khi:

- Toàn bộ route thuộc phạm vi đã được xem/ghi nhận; thay đổi thanh lọc có lý do, khả năng cần dùng vẫn tìm được và hoạt động.
- Sidebar nhỏ gọn hơn, phân lớp rõ; dashboard có phân cấp mới, chart đọc được và thao tác thật; các template/page khác đồng bộ. Có ảnh đã đọc trực tiếp và so trước–sau, không chỉ lint sạch.
- Các flow đã sửa, quyền/scope, số liệu, export/saved layout, error/empty/loading và responsive/keyboard được kiểm; không còn lỗi nghiêm trọng hoặc nhược điểm UI đã nhận scope mà bỏ lại không lý do.
- Tests cần thiết đã thực chạy sau lần sửa cuối; kết quả gắn đúng source/artifact. Không dùng kết quả QA cũ thay cho kiểm đợt này.
- Deployment và AI live có bằng chứng thực tại URL cuối, hoặc báo chính xác phần chưa đạt/đầu vào ngoài còn thiếu; không tự đóng nhiệm vụ đầy đủ khi AI vẫn hỏng.
- Không mất dữ liệu/admin, không lộ key, không làm gián đoạn 9router; local3000/API8000 vẫn đúng và có rollback dùng được.

Trả lời cuối bằng tiếng Việt, dễ đọc: những gì đã thiết kế lại; phần đã bỏ/gộp/chuyển và vì sao; thay đổi sidebar/dashboard/charts; AI hỏng do đâu và đã sửa/kiểm live thế nào; file chính, lệnh và kết quả test; URL và deployment status; ảnh/report; giới hạn hoặc đúng bước người dùng còn phải làm nếu có. Không tự gán `USER_APPROVED`, không kết bằng lời mời làm tiếp khi việc được giao vẫn còn khả năng thực hiện.

**Bắt đầu ngay M0, khởi tạo đội theo công cụ thật, đưa các nhánh độc lập chạy song song và làm liên tục tới M6. Trọng tâm của đợt này là diện mạo sản phẩm, trải nghiệm gọn dễ hiểu, chức năng ổn định và AI hoạt động thực trên bản triển khai.**
