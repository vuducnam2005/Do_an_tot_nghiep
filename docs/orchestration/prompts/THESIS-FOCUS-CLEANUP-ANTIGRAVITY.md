# THESIS-FOCUS-CLEANUP — Thu gọn đúng đề tài, làm tới đâu dọn sạch tới đó

> **LỆNH THỰC THI CHO ANTIGRAVITY:** Trực tiếp sửa dự án hiện tại để thu gọn phạm vi, giao diện và code theo trọng tâm đồ án. Sau mỗi phần hoàn thiện phải dọn phần không dùng và kiểm thử ngay, không để một đợt “cleanup sau”. Làm liên tục từ khảo sát → quyết định phạm vi → sửa/gộp/chuyển/bỏ → dọn → kiểm thử → cập nhật bản triển khai và bàn giao. Không chỉ trả lại kế hoạch hoặc giấu menu rồi báo đã tinh gọn hệ thống.

## 1. Mục tiêu đã được người dùng chốt

Workspace: `D:\luufilecode\DoAnTotNghiep`.

- **Tên đề tài giữ nguyên:** “Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo.”
- **Tên sản phẩm hiển thị:** **Bán Lẻ Thông Minh**, thay cho Retail Decision AI ở các vị trí thương hiệu hướng người dùng phù hợp.
- **Mục tiêu trọng tâm:** Biến dữ liệu bán hàng thành thông tin dễ hiểu, có dự báo được đánh giá và đề xuất có căn cứ, hỗ trợ người kinh doanh quyết định.
- **Luồng sản phẩm xuyên suốt:** **Nhập dữ liệu → Kiểm tra/chuẩn hóa → Phân tích → Dự báo → Đề xuất quyết định → Giải thích bằng AI → Xuất báo cáo.**

Dự án đã mở rộng sang nhiều nghiệp vụ và công cụ nền tảng. Người dùng đồng ý thu gọn theo đánh giá này: giữ phần lõi, gộp phần trùng, đưa mở rộng xuống phụ, dừng phát triển tràn lan; xóa những thứ thật sự không dùng. Lần này chất lượng, khả năng hiểu và độ ổn định quan trọng hơn số màn hình/module.

Người dùng đã cho phép sửa source/config/docs, thao tác web thực tế, CRUD trên dữ liệu thử có kiểm soát, loại code/UI thừa có căn cứ và làm tới đâu dọn tới đó. Không hỏi lại từng file, màu, nhóm menu hoặc lần xóa code chết đã xác minh. Phạm vi này không phải lệnh xóa dữ liệu nghiệp vụ, bảng DB, lịch sử hoặc reset hệ thống.

Yêu cầu mới này thay ưu tiên “giữ nguyên toàn bộ chức năng/card ở mức ngang nhau” của các kế hoạch mở rộng cũ. Không để kế hoạch 45 prompt hoặc ma trận D01–D20 ép giữ mọi thứ trên dashboard/sidebar. Dùng chúng để tìm dependency và lịch sử, rồi lập mapping mới trung thực. Không thay đổi tên đề tài thành một đề tài quản lý bán hàng/ERP khác.

## 2. Các ràng buộc không được làm mất khi thu gọn

1. Đọc `AGENTS.md`. **TUYỆT ĐỐI KHÔNG STOP/KILL/RESTART/THAY CẤU HÌNH 9ROUTER tại `http://localhost:20128/`.** Không kill theo tên node/python, theo cây tiến trình rộng hoặc dọn cổng hàng loạt. Không thay cấu hình/credential/endpoint mặc định của coding agent để sửa ứng dụng.
2. Web local bàn giao duy nhất **`http://127.0.0.1:3000`**, API local nội bộ **`127.0.0.1:8000`**. Khi cần thay tiến trình dự án, xác minh PID/command line/thư mục/owner và rollback; không chuyển sang 3001/3002 hoặc dừng ứng dụng khác.
3. Giữ Next.js App Router/TypeScript strict/Tailwind/shadcn/ui/Lucide/Recharts và một Backend Python/FastAPI Modular Monolith `/api/v1`. Giữ tách frontend/backend/infra/scripts/docs rõ; không dựng framework/backend mới để thu gọn.
4. Bảo toàn DB, admin/mật khẩu hiện tại, dữ liệu gốc, Bronze/Silver history/rejected records, Gold snapshot/model đang dùng, provenance/lineage, audit/backups và hồ sơ kiểm chứng cũ. Không `DROP TABLE`, sửa/xóa migration đã áp dụng, reset DB hoặc ghi đè artifact chỉ vì module không còn nằm trong menu chính.
5. Giữ auth, RBAC/tenant/store scope, validation, error handling, bảo vệ tệp xuất, sao lưu, trợ năng và API contract còn được sử dụng. Không tắt cơ chế bảo vệ để làm ít code hơn.
6. Không công khai secret/password/DSN/key/session vào terminal, report, ảnh, HAR, Git, bundle hoặc Docker layer. Key AI vẫn chỉ nằm phía server, không đưa vào `NEXT_PUBLIC_*`.
7. Không hiển thị các nhãn/chú thích “demo”, “giả lập”, “dữ liệu mẫu”, “synthetic”, “mock”, mã phase hoặc debug lên sản phẩm. Giữ classification/provenance đúng trong structured metadata/context AI/tests/tài liệu, không đổi thành `REAL_DATA` để ẩn nhãn.
8. Không dựng KPI hardcode, mock fallback runtime, điều khiển giả, status thành công giả hoặc phản hồi AI giả. Các trạng thái Loading/Empty/Error vẫn đầy đủ; phần thiếu dữ liệu không tự biến thành 0.
9. Kiểm `git status`/`git diff` trước sửa. Repo có thể có rất nhiều tệp untracked: **untracked không có nghĩa là rác**. Không dùng `git clean`, `git reset --hard`, prune toàn bộ, xóa đệ quy theo wildcard rộng hoặc auto commit/push.

## 3. Đọc hiện trạng và tổ chức công việc

Đọc nguồn thực tế, tối thiểu:

- `AGENTS.md`, `README.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`.
- `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/PROJECT_STATUS.md`, `docs/UNCONFIRMED_REQUIREMENTS.md`.
- `apps/web/src/components/layout/nav-items.ts`, `app-shell.tsx`, routes/layouts trong `apps/web/src/app/`, dashboard và shared components.
- Module/API/model/job/dependency được các trang bị tác động gọi tới; BFF allowlists, auth/scope, shared metric/forecast/decision/AI services.
- `docs/qa/SYSTEM-REFINEMENT/` và hồ sơ mới nhất thực có. Lượt trước đã báo UI/AI/deploy hoạt động: đây là bằng chứng lịch sử cần giữ và regression cần kiểm, không phải lý do xây lại hoặc kết quả mới của lượt này.
- `apps/web/package.json`, lockfile, Python dependency manifests, scripts kiểm tra/khởi chạy/deploy và cấu hình môi trường example. Không dump secret để đọc cấu hình.

Áp dụng skills thực có phù hợp: `retail-domain-analysis`, `retail-frontend-design`, `frontend-design`, `retail-quality-assurance`, `retail-ml-evaluation`/`retail-forecast-validation` khi đụng ML, `ponytail` và `graphify` khi truy quan hệ source. Ưu tiên yêu cầu mới nhất của người dùng khi tài liệu/skill cũ mâu thuẫn về nhãn UI hoặc phạm vi.

Nếu có đội agent, tái dùng đội và chia việc song song theo slot thực tế; có thể giữ 7 vai trò của đợt trước nhưng không cần thêm hạ tầng điều phối:

- Scope/dependency và tích hợp; AppShell/brand/dashboard; dữ liệu/phân tích/báo cáo; forecast/decisions; AI/runtime; cleanup/dependencies/docs; browser QA độc lập.
- Một owner mỗi file/shared contract, một owner cho build/output và tài liệu tổng hợp. Agent sửa phần nào chịu trách nhiệm dọn phần ấy; agent cleanup điều phối/kiểm chéo, không xóa file người khác đang sửa.
- Browser context/account/test records riêng nếu hỗ trợ; nếu chỉ một browser context, dùng lock/lịch và luân phiên. Không để nhiều agent cùng đổi login/tenant/filter trên một tab.
- Không bịa đội 7 agent khi công cụ không hỗ trợ; dùng concurrency thật rồi tiếp tục công việc, không tạo chat ngoài hoặc xin người dùng quản lý từng agent.

Mở ứng dụng thật và ghi baseline source/role/kỳ/scope, menu/route hiện có, ảnh dashboard/sidebar/trang chính và đường đi đang hoạt động. Không dùng số lượng route/page trong báo cáo cũ làm mục tiêu phải giữ hay phải xóa.

## 4. Phạm vi sản phẩm sau thu gọn

### 4.1 Giữ làm năng lực lõi và đầu tư chất lượng

1. Nhập dữ liệu bán hàng, kiểm hợp lệ/chất lượng, xử lý bản ghi lỗi và chống nhập trùng theo contract hiện có.
2. Sản phẩm, danh mục và tồn kho cơ bản đủ phục vụ phân tích/khuyến nghị; giữ các dữ liệu giá vốn/hoàn trả cần thiết để KPI không sai.
3. Dashboard dễ hiểu; phân tích doanh thu/đơn hàng/sản phẩm/kỳ/kênh/cửa hàng theo dimension thật; báo cáo/xuất tệp đúng bộ lọc và quyền.
4. Dự báo một hoặc vài mục tiêu hiện có được đánh giá rõ. Không bổ sung hàng loạt model/horizon mới trong đợt thu gọn.
5. Hỗ trợ quyết định tập trung vài tình huống có dữ liệu và căn cứ: tồn thấp/cần bổ sung, bán chậm/tồn cao, doanh thu giảm hoặc biến động cần kiểm tra.
6. Trợ lý AI tiếng Việt bám dữ liệu/scope/quyền, dẫn căn cứ và không tự bịa số hay tự thực thi giao dịch.
7. Nền tảng cần thiết: đăng nhập/phân quyền, cấu hình thực sự sử dụng, tiến trình nhập/dự báo, audit/backup và vận hành an toàn.

### 4.2 Gộp hoặc giảm độ sâu trong sản phẩm chính

- Phân tích và báo cáo: chung cách chọn phạm vi/bộ lọc, tránh các thẻ/trang cùng hiển thị một phép tổng hợp nhưng tên khác nhau. Có thể giữ route riêng nếu có tác vụ khác biệt, không tạo thêm một “trang tổng hợp” dư thừa.
- Cảnh báo/bất thường/việc cần làm/đề xuất: tạo một luồng điều hành dễ hiểu trong khu vực Hỗ trợ quyết định, có tabs/details khi cần; phân biệt đọc/xử lý/duyệt, giữ rule/evidence và quyền Backend.
- Sản phẩm/tồn kho: đưa chức năng cơ bản vào cùng cách tìm và xem phù hợp; nghiệp vụ sâu chuyển xuống vùng mở rộng. Không trộn số tồn hiện tại với lịch sử/giá vốn để đơn giản hóa hiển thị.
- Chất lượng/nguồn/jobs: người dùng nhập dữ liệu nhìn được tiến độ/kết quả/lỗi cần sửa; chi tiết hạ tầng chuyển về quản trị, không cần nhiều màn hình kỹ thuật ngang hàng với dashboard.
- Mục tiêu, snapshot, saved dashboard, chia sẻ, xuất và drill-down giữ khi có giá trị và caller; gộp toolbar/entry point thừa, không mặc định xóa khả năng còn dùng.

### 4.3 Đưa ra khỏi phạm vi nghiệm thu chính và dừng mở rộng

- Mua hàng/nhà cung cấp/điều chuyển/kiểm kê/cung ứng chuyên sâu: giữ phần đang phụ thuộc để dữ liệu và giao dịch không sai; UI chuyên sâu chỉ ở vùng mở rộng/quản trị khi còn nhu cầu.
- CRM/marketing chuyên sâu, gợi ý mua kèm, đánh giá tác động/thử nghiệm đối chứng: không phải trọng tâm lần này. Đưa khỏi menu thường dùng và dòng chảy chính; giữ module thực còn dùng ở khu vực phụ phù hợp hoặc loại phần rỗng/trùng/dead đã xác minh.
- Kịch bản nâng cao và các màn hình nền tảng chuyên sâu: chỉ giữ đường xem cần thiết; ngừng thêm tính năng. Một so sánh phương án đơn giản có căn cứ vẫn có thể ở phần quyết định nếu thực sự giúp luồng lõi.
- Mobile, gói dịch vụ/SaaS nhiều doanh nghiệp, đăng nhập doanh nghiệp và nâng cấp Lakehouse phức tạp: dừng mở rộng trong đợt này. Không xóa API dùng chung, auth/scope hoặc mã nguồn Mobile đang có caller/test chỉ vì chưa nằm trong phạm vi báo cáo chính.
- Giám sát kỹ thuật/jobs/catalog/lakehouse/audit: giữ những phần phục vụ runtime/bảo trì, đưa vào Quản trị theo quyền, không coi là đóng góp nghiệp vụ chính của đồ án.

Không được “thu gọn” bằng cách biến mọi phần mở rộng thành menu “Nâng cao” chứa nguyên đống UI rối, hoặc chỉ đặt `hidden`/feature flag rồi vẫn fetch/render mọi widget. Phải giảm thật entry points trùng, request/render không cần, code/asset/dependency đã mất mục đích. Tuy nhiên việc đưa capability ra khỏi trọng tâm không tự chứng minh Backend của nó là code chết.

## 5. Giao diện mục tiêu: 6 nhóm điều hướng, dashboard rõ trọng tâm

Tổ chức menu chính thành **6 nhóm dễ hiểu**:

| Nhóm | Tác vụ chính |
| --- | --- |
| Tổng quan | Dashboard tình hình kinh doanh và việc ưu tiên. |
| Dữ liệu & Sản phẩm | Nhập/tra cứu dữ liệu bán hàng, chất lượng cần xử lý, sản phẩm/danh mục/tồn cơ bản. |
| Phân tích & Báo cáo | Khám phá số liệu và xuất báo cáo cùng phạm vi. |
| Dự báo & Quyết định | Kết quả dự báo, cảnh báo/bất thường, đề xuất và theo dõi xử lý. |
| Trợ lý AI | Hỏi đáp có căn cứ theo dữ liệu đang được phép xem. |
| Quản trị | Tài khoản/quyền, cấu hình, dữ liệu/hệ thống và phần mở rộng cần thiết theo quyền. |

Đây là phân nhóm điều hướng, **không phải yêu cầu tạo 6 trang landing hoặc 6 module wrapper mới**. Tái dùng routes hiện có, tối đa hai tầng dễ tìm; giữ active route/deep link/keyboard/mobile drawer. Menu cụ thể theo role, không đưa mọi công cụ của admin cho viewer.

Giữ diện mạo đã nâng cấp ở đợt trước, chỉnh theo mục tiêu mới: sidebar chữ khoảng 13px đọc rõ dấu, width/density theo tokens, header gọn; không có slogan/badge/debug lặp. Không thu nhỏ toàn bộ nội dung để nhét thêm trang.

Dashboard mặc định tập trung:

- Toolbar kỳ/phạm vi, làm mới/xuất/tùy chỉnh cần thiết; một dòng cập nhật đúng nghĩa khi có ích.
- Khoảng 4–6 KPI có giá trị, không lặp và không thêm số liệu chỉ để lấp ô.
- Xu hướng doanh thu/so kỳ/dự báo là biểu đồ trọng tâm; Top sản phẩm/cơ cấu hoặc cửa hàng theo nguồn thật.
- Việc cần xử lý và dự báo tóm tắt có căn cứ; chi tiết mở đúng scope/quyền.
- Widget chuyên sâu chỉ xuất hiện khi thực sự phục vụ người dùng/được bật, không fetch ngầm hàng loạt phần đã bỏ khỏi mặc định.

Giữ saved layouts/snapshots/sharing/export còn dùng: có mapping widget keys cũ, không ghi đè layout người dùng khi mount; bỏ widget khỏi mặc định khác với xóa dữ liệu cá nhân hóa. Đổi route dùng redirect/deep-link mapping hợp lý, giữ query/scope hợp lệ và không tạo vòng lặp.

Chart có trục/đơn vị/ngày rõ, tooltip đúng điểm và không cắt, series thực tế/so kỳ/dự báo phân biệt được, uncertainty lấy artifact thật. Bảng số liệu/touch/keyboard là đường thay cho hover khi cần. `0`/âm/null/thiếu dữ liệu khác nhau; WAPE là sai số, không gọi `100-WAPE` là độ chính xác. Giữ contrast, focus, reduced motion, Loading/Empty/Error và responsive; không khôi phục lỗi QA trước để lấy hiệu ứng.

## 6. Làm tới đâu dọn tới đó: vòng làm việc bắt buộc

Chia thành các lát nhỏ theo luồng/module, không sửa tất cả rồi để dọn cuối. Mỗi lát chỉ hoàn thành khi đi đủ chu trình:

1. **Xác định:** chức năng/tệp hiện tại giải quyết tác vụ gì, ai dùng, dữ liệu/caller/job/API/test nào phụ thuộc; ghi quyết định `KEEP_CORE`, `COMBINE`, `MOVE_ADMIN_OR_EXTENSION`, `REMOVE_VERIFIED_UNUSED` hoặc `DEFER_NEW_WORK`.
2. **Sửa luồng đích:** gộp/chuyển/bỏ UI và nối các tác vụ còn giữ; xử lý permission, filter, trạng thái, URL/deep links và dữ liệu cũ.
3. **Cập nhật người gọi:** imports/exports/types/helpers, navigation/BFF/router, query keys, jobs, scripts/config và test liên quan; shared logic chỉ sửa tại nguồn đúng trách nhiệm.
4. **Dọn ngay:** xóa component/hook/helper/route/asset/CSS/import/export/constants/config/script/dependency thực sự thừa sau thay đổi. Không để `OldX`, `XBackup`, `X_v2`, file `.bak`, module rỗng, CSS override tạm, commented-out blocks, debug hoặc wrapper chỉ chuyển tiếp không còn lý do.
5. **Kiểm lát vừa sửa:** lệnh/static check phù hợp, regression có ý nghĩa, browser tác vụ chính và tình huống lỗi; tìm link/import/selector cũ còn sót. Đạt mới chuyển lát tiếp; nếu lỗi thì sửa, không đóng lát vì “đã ẩn menu”.
6. **Ghi gọn:** cập nhật manifest dọn dẹp/coverage, ảnh trước–sau khi giao diện thay đổi, trạng thái thật và recovery cần thiết. Báo người dùng việc vừa gộp/bỏ và kết quả đã kiểm.

### Kiểm chứng trước khi xóa

- Dùng `rg`/`rg --files` và đọc ngữ cảnh để tìm callers. **Không có kết quả tìm tên không đủ chứng minh không dùng**: kiểm dynamic imports, filesystem routes, registry/string keys, scheduled jobs, ORM metadata, migrations, packaging, tests/fixtures và external/Mobile contract liên quan.
- Module bỏ khỏi nav nhưng còn runtime/data dependency thì ghi `RETAINED_DEPENDENCY` kèm lý do cụ thể; không cố xóa để có số lượng file giảm đẹp.
- Route/component đã xác nhận không còn tác vụ/caller có thể xóa thật cùng link/import/test đặc tả lỗi thời tương ứng. Không tạo cả một hệ thống plugin/feature flag để giữ hộ code đã chết.
- Nếu cần tương thích ngoài, giữ contract/redirect tối thiểu có lý do; không để cả hai implementation trùng chạy. API nghiệp vụ không redirect sang HTML hoặc trả số 0 giả để giấu việc bỏ implementation.
- Dependency chỉ gỡ khi mọi consumer trong đúng workspace/manifest đã được kiểm, kể cả scripts/tests/build tooling. Cập nhật manifest và lockfile bằng công cụ phù hợp, kiểm install/build; không xóa entry lockfile thủ công hoặc gỡ thư viện Backend chỉ vì Web không import.
- Tests bảo vệ quyền, tiền/tồn, schema, pipeline, forecast/AI và luồng còn giữ không bị giảm chuẩn/skip. Nếu một tính năng được chủ động loại bỏ có căn cứ, test chỉ đặc tả tính năng đó có thể cập nhật/loại đúng phạm vi với mapping/lý do; không xóa test đang phát hiện bug của luồng còn dùng để có PASS.
- Tài liệu active sửa cho khớp phạm vi mới, gỡ link hỏng/đoạn hướng dẫn không còn đúng. Kế hoạch cũ đánh dấu superseded bằng chỉ dẫn tới phạm vi mới, **không xóa bằng chứng lịch sử hoặc sửa lịch sử thành kết quả mới**.

### Dọn filesystem an toàn, không quét sạch máy

- Trước mọi recursive delete/move trên Windows, resolve đường dẫn tuyệt đối, kiểm nằm trong workspace/phạm vi được chủ định; không theo junction/symlink ra ngoài. Dùng PowerShell native với `-LiteralPath`, kiểm target rồi thao tác, không enumerate ở PowerShell rồi ghép lệnh `cmd /c` để xóa.
- Dọn scratch/test artifacts/output cũ của chính lượt này sau khi kiểm không còn phục vụ browser/server/test. Không xóa `.next`/output đang phục vụ bản production, `.venv`, `node_modules` đang cần, env/secret, dữ liệu DB/lake/model, ignored backup hoặc tài nguyên ngoài workspace.
- Không `docker compose down -v`, `docker system prune`, xóa volume/cache toàn máy hoặc dọn gateway để có nhiều dung lượng. Không coi mọi log/tệp lớn/untracked là không dùng.
- Có recovery cho tệp source bị xóa khi chưa có Git commit. Không tạo hàng loạt backup rác cạnh code: dùng vị trí recovery riêng theo run, không chứa secret, không bị đóng gói/bundle và kiểm tra có thể khôi phục. Bằng chứng/screenshots của run có giá trị không bị xóa như scratch.
- Không xóa/đổi tên migration lịch sử, bảng, index hoặc dữ liệu chỉ vì ít dùng. Dọn schema phá hủy không thuộc scope này; chỉ ghi riêng nếu phát hiện nhu cầu.

## 7. Giữ chiều sâu học thuật và AI hoạt động

Không cắt các phần làm nên giá trị đề tài để đổi lấy giao diện nhỏ:

- Dữ liệu: metric definition/namespace/snapshot/scope nhất quán; đơn hàng khác dòng bán, AOV đúng mẫu số, doanh thu/hoàn trả/giá vốn theo contract đang áp dụng. Không sửa công thức KPI chỉ vì gộp page.
- ML: giữ baseline phù hợp, split theo thời gian, chống leakage, MAE/RMSE/WAPE hoặc chỉ số phù hợp, horizon/target rõ và artifact có truy vết. Không train lại toàn bộ hoặc thêm model nếu không có lỗi/dataset thay đổi buộc làm; không gọi tổng hợp thống kê là AI.
- Quyết định: mỗi đề xuất có dữ liệu đầu vào/căn cứ, mức ưu tiên, giới hạn và hành động đúng quyền. Rule-based recommendation gọi đúng bản chất; không gán confidence giả hoặc hứa tác động kinh doanh đã chứng minh.
- Trợ lý: giữ grounding/verification/provenance/quyền hội thoại, không biến thành chatbot chung chung, không trả lời bịa khi nguồn lỗi. Giảm tool/agent UI hoặc đường gọi trùng nhưng không xóa service/tool đang cần cho câu hỏi lõi.
- 9router: giữ nguyên tiến trình; kiểm đường browser→BFF→FastAPI→gateway khi sửa caller/config/deploy. Không làm mất gateway base URL khiến key gộp bị gửi sang SDK/provider trực tiếp; không chuyển key ra client, nới URL/TLS/auth hoặc mở cổng20128 public.
- Khả năng AI/deploy đã được đợt trước sửa là regression cần bảo toàn. Nếu thấy lỗi hiện tại, chẩn đoán và sửa đúng nguyên nhân trong scope; status configured/offline test không thay bằng chứng live.

Chọn ít nhất một hành trình minh họa xuyên suốt bằng dữ liệu hiện có: nhập/kiểm → xem KPI/báo cáo → xem dự báo → hiểu đề xuất có căn cứ → hỏi AI về phạm vi đó → xuất kết quả. Không cần tạo một engine mới để trình diễn hành trình này.

## 8. Kiểm thử, browser và cập nhật bản triển khai

Mỗi lát có kiểm riêng; sau tích hợp chạy gate phù hợp trên source cuối. Đọc scripts hiện có và tối thiểu tại `apps/web`:

```powershell
npm.cmd run test:unit
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
```

Build cô lập khỏi `.next` đang phục vụ3000; kiểm `NEXT_DIST_DIR` và cách generated types hiện tại. Không để agents build/typecheck giẫm output. Mọi thay đổi Backend có pytest liên quan và full gate khi quy định dự án yêu cầu; kiểm đúng test DB/schema/scope trước chạy, tránh fixture làm mất dữ liệu canonical.

Browser thật của Antigravity hoặc công cụ được hỗ trợ, ghi chính xác công cụ đã dùng:

- Kiểm 6 nhóm mới và role thích hợp; các tính năng lõi tìm thấy được, không còn link/nút mồ côi hoặc route legacy đi vào dead end. Phần admin/mở rộng nằm đúng quyền, không fetch dữ liệu cấm khi người dùng không có quyền.
- Đi trọn hành trình dữ liệu → phân tích → dự báo → đề xuất → AI → báo cáo. Đối chiếu số liệu chính bằng nguồn/query độc lập, tải và đọc file xuất thật.
- Kiểm back/forward/deep link/filter URL, đổi scope nhanh, retry, hết phiên, saved layout/snapshot/share, redirects và dữ liệu/lựa chọn cũ sau thu gọn.
- Desktop1440/1280/1920, tablet768, mobile375 và browser zoom thật200%; keyboard/focus/overlay/reduced motion, chart tooltip cạnh viewport, tên dài/số lớn/âm/null.
- Loading/Empty/Error/Partial, Backend/upstream lỗi trong test context hoặc browser fault injection; không tắt API canonical hay 9router để tạo lỗi.
- Kiểm console/page errors, requests lặp và các request đã biến mất sau bỏ/gộp widget; đo cùng điều kiện nếu báo tốc độ cải thiện. Không hứa mọi trang nhanh hơn khi chưa đo.
- Ảnh trước–sau cần mở và đọc trực tiếp; ghi rõ cùng role/kỳ/scope/viewport hoặc giải thích khác biệt. Lint sạch không chứng minh dashboard dễ dùng.
- AI: một câu hỏi và câu tiếp nối bám số liệu/quyền thật, đối chiếu căn cứ; mở dashboard/refresh/hover không tự gọi LLM tính phí.

Sau khi gate đạt, cập nhật deployment hiện có theo quyền đã cấp trong phiên; xác minh target/URL/runtime thực tế trước thực hiện. Không hardcode URL Quick Tunnel cũ vì có thể đã hết hạn, không mở deployment/provider mới khi chưa có target/quyền phù hợp. Chốt source/artifact identity, backup phần bị tác động, phương án rollback đúng service; giữ local3000/API8000 và 9router.

Kiểm lại tại URL triển khai cuối: login, dashboard, filter/chart, một luồng dữ liệu/quyết định, file xuất, quyền và AI thật từ UI. Deploy fail thì sửa/rollback có kiểm chứng, không báo thành công từ `build`, container running hoặc homepage200. Nếu thiếu hạ tầng/access ngoài thật sự, hoàn thành code/test/artifact rồi nêu đúng đầu vào còn thiếu; không yêu cầu gửi key vào chat.

## 9. Hồ sơ gọn, trạng thái rõ và báo tiến độ liên tục

Không sinh một bộ quản trị dự án phức tạp để dọn một hệ thống phức tạp. Một run mới là đủ:

```text
docs/qa/THESIS-FOCUS-CLEANUP/<run_id>/
  SCOPE_AND_PROGRESS.md
  CLEANUP_MANIFEST.csv
  UI_BEFORE_AFTER.md
  TEST_AND_DEPLOY_RESULTS.json
  FINAL_REPORT.md
  screenshots/
```

- `SCOPE_AND_PROGRESS.md`: core/extension/admin/deferred, mapping28 mục cũ thực tế sang6 nhóm mới, route/caller dependencies, ownership và tiến độ theo lát. Số mục cũ phải đo lại nếu source đã đổi.
- `CLEANUP_MANIFEST.csv`: item/path, loại code/UI/dependency/doc/artifact, quyết định, lý do/caller evidence, xóa/gộp/chuyển/giữ phụ thuộc, replacement nếu có, verification/recovery. Không cần liệt kê từng dòng import; nhóm thay đổi hợp lý nhưng phải truy được file.
- `UI_BEFORE_AFTER.md`: ảnh đã review và khác biệt cụ thể về menu/dashboard/luồng; không bịa số phần trăm “đẹp hơn”.
- `TEST_AND_DEPLOY_RESULTS.json`: source/artifact identity, lệnh/case/time/exit code/count/evidence/status, URL cuối và AI live thật; không secret hoặc raw data nhạy cảm. Phân biệt PASS/FAIL/NOT_RUN/BLOCKED, không dùng kết quả run cũ.
- `FINAL_REPORT.md`: phần giữ/gộp/chuyển/bỏ, vì sao đúng đề tài hơn, danh sách file chính, chức năng còn lại, tests/URL/rollback, phần giữ do dependency và giới hạn thực tế.

Cập nhật tài liệu active đúng mức: README dùng tên **Bán Lẻ Thông Minh**, scope/đóng góp/luồng cốt lõi rõ; `docs/ARCHITECTURE.md`/`docs/DECISIONS.md` khi cấu trúc/quyết định thay đổi; `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md` theo kết quả thật. Không rewrite prompt/evidence lịch sử. Không đổi tên DB, namespace, package IDs, API path, thư mục repo hoặc migration chỉ để đổi tên hiển thị.

Các mốc thực hiện liên tục:

| Mốc | Kết quả |
| --- | --- |
| M0 | Baseline, dependency/protected resources, scope và mapping6 nhóm; không dừng chờ duyệt routine. |
| M1 | Shell/brand/menu/dashboard đúng trọng tâm; mỗi lát có cleanup và kiểm tương ứng. |
| M2 | Dữ liệu/phân tích/báo cáo được gộp gọn và dọn code thừa, vẫn đúng số liệu. |
| M3 | Dự báo/quyết định/cảnh báo/trợ lý nhất quán; phần mở rộng/admin sắp xếp và dọn có căn cứ. |
| M4 | Kiểm dependency/dead code/assets/config/docs cuối, gate và browser regression trên source cuối. |
| M5 | Cập nhật bản triển khai, kiểm UI/AI live, bàn giao/rollback và dọn scratch của run. |

Cập nhật cho người dùng khi xong một lát hoặc có phát hiện quan trọng và khoảng tối đa60 giây khi đang làm: đang xử lý phần nào; đã giữ/gộp/chuyển/xóa gì; đã kiểm gì/kết quả; việc tiếp. Không xin người dùng gửi prompt mới giữa các mốc hoặc dừng sau khi có bản kế hoạch. Nếu một phần blocked bởi đầu vào ngoài, tiếp tục phần độc lập có thể làm.

## 10. Điều kiện chốt nhiệm vụ

- Sản phẩm nổi bật đúng chuỗi phân tích → dự báo → hỗ trợ quyết định, có6 nhóm điều hướng dễ hiểu theo quyền và tên hiển thị Bán Lẻ Thông Minh.
- Tính năng lõi rõ và hoạt động; mở rộng có vị trí/lý do thay vì ngang hàng tất cả; phần thật sự không dùng đã xóa hoặc gộp thực sự, không chỉ hidden.
- Mỗi phần sửa đã được dọn ngay: không dead imports/exports/components/CSS/routes/assets/config/dependency/scratch của đợt này còn sót mà không có lý do. Phần còn giữ vì dependency phải ghi rõ; không dùng mục tiêu giảm số file/LOC để xóa bừa.
- Không mất dữ liệu/admin/provenance, không phá shared metrics/forecast/AI/security/Mobile API, không lộ key; các lớp bảo vệ và9router giữ nguyên.
- Tests sau lần sửa cuối, browser hành trình lõi/visual/roles/responsive và triển khai/AI live đã có kết quả đúng thực tế. Bằng chứng cũ được giữ, chưa đạt thì báo đúng phần chưa đạt.
- Bàn giao ngắn: phạm vi mới; đã gộp/chuyển/bỏ gì và dọn những file chính nào; tests/lệnh/kết quả; URL/version/AI status; giới hạn và rollback. Không tự gán USER_APPROVED hoặc nói “đã clear hết” nếu chưa chứng minh.

**Bắt đầu M0 ngay. Tự thực hiện tới M5, làm phần nào hoàn thiện và dọn phần đó, ưu tiên giải pháp ít code nhưng đầy đủ tác dụng; không tiếp tục thêm tính năng ngoài trọng tâm đề tài.**
