# Quy tắc chung cho các prompt triển khai v4

> Áp dụng cùng prompt cụ thể, không thay thế `AGENTS.md` hoặc yêu cầu mới nhất của người dùng. Bộ prompt mới soạn, chưa thực thi.

## 1. Mục tiêu và nguồn sự thật

- Workspace `D:\luufilecode\DoAnTotNghiep`; giữ Backend Python/FastAPI Modular Monolith `/api/v1`, Next.js strict TypeScript ở `apps/web`, PostgreSQL operational, DuckDB/Parquet analytical. Không thêm Backend Node/ASP.NET, microservice/agent framework hoặc dependencies không cần.
- Người dùng muốn hệ thống đầy đủ theo bản đồ chức năng, Dashboard điều hành theo ảnh và phát triển từng đợt. Đọc `docs/orchestration/PRODUCT_PLAN_V4.md`, `DASHBOARD_OVERVIEW_SPEC_V4.md`, prompt cụ thể, audit/backlog v3 và hướng dẫn trong thư mục sửa. Không lấy việc RELEASE-26 đã đóng gói làm kết luận hệ thống đã hoàn thành.
- Đọc `git status`/`git diff`, source/callers/tests và evidence liên quan trước sửa. Cây source và evidence mới nhất có thể khác audit ngày 2026-11-24; xác minh lại. Prompt là yêu cầu tương lai, không là bằng chứng tính năng đã có.
- Tài liệu/AGENTS có mô tả lịch sử Phase 01–02; không để ghi chú cũ phủ định implementation đã kiểm. Chỉnh factual context tối thiểu có căn cứ, giữ nguyên các quy tắc kỹ thuật/bảo mật. Không dùng snapshot cũ để ghi đè công việc người dùng/agent khác.

## 2. Phụ thuộc, scope và dữ liệu

- Kiểm dependency prompt theo code/contracts/tests/handover thực tế, không chỉ file mang tên READY. Nếu điều kiện bắt buộc còn thiếu, hoàn thành khảo sát/phần độc lập được phép rồi ghi `PREREQUISITE_NOT_READY` với căn cứ; không mock dependency hoặc tạo placeholder để lách. Không tự triển khai toàn bộ prompt phụ thuộc trong cùng task.
- Scope của một prompt là một đầu ra end-to-end. Với prompt rộng, triển khai theo sub-deliverables và ghi tiến độ; thiếu một tính năng cốt lõi không được tự coi toàn prompt xong. Có thể đề xuất tách thêm ticket khi phụ thuộc chưa rõ, nhưng phải làm xong phần độc lập và mô tả phần còn lại trung thực.
- Chưa có thông tin nghiệp vụ: dùng giả định nhỏ, ghi `docs/UNCONFIRMED_REQUIREMENTS.md`, không tự gán quy định doanh nghiệp. Thiếu provider account/endpoint/policy là điều kiện riêng của tích hợp đó, không chặn các phần độc lập.
- Sinh viên chưa có enterprise data; tiếp tục bằng nguồn tổng hợp được cấu trúc và có seed/provenance/expected results. Không đổi `DEMO_SYNTHETIC_DATA` thành `REAL_DATA`; không thêm nhãn giả lập lên UI.
- Không ghi đè Bronze/Gold/model/history hoặc ZIP RELEASE-26. Dữ liệu/module mới có nguồn/version/cutover riêng và migration/rollback đúng phạm vi. Mọi thử nghiệm nặng dùng schema/test namespace/path cô lập có guard, không truncate app DB hoặc reset admin.

## 3. Bảo mật và quyền

- Cấu hình local đã được người dùng cho phép dùng khi cần để thiết lập/test. Chỉ đọc secret đúng mục đích, giữ trong config/process; không in/log/đưa vào code/Frontend/URL/command arguments công khai/evidence/gói nộp. Không reset mật khẩu admin, thay key hoặc gateway chỉ để test.
- Quyền kiểm tại Backend cho query/write/export/job/AI/tool/document/cache; không chỉ ẩn nút. Source namespace là provenance, không tự là tenant. Nếu có location/tenant scope phải kiểm isolation trước khi mở bề mặt đó.
- Security/backup/retention controls cần cho tính năng phải làm cùng tính năng; số thứ tự Prompt 37/38 không cho phép bỏ qua chúng ở các prompt trước. Không đưa code unsafe lên runtime rồi chờ “giai đoạn bảo mật” sửa.
- Không tự gửi email/SMS/chat cho người khác, charge/đăng ký dịch vụ, push/deploy hoặc đổi hạ tầng bên ngoài chỉ vì kế hoạch có chức năng này. Xây cấu hình/flow/test trước; tác vụ bên ngoài cần đầu vào và ủy quyền tương ứng. Không coi mock provider là live delivery/payment verified.
- Không thay global config/PATH/hook/coding tools, không kill app không thuộc dự án. Web duy nhất `http://127.0.0.1:3000`, API nội bộ `127.0.0.1:8000`; cổng tạm chỉ cho test cô lập, không link bàn giao.

## 4. Dashboard và UI thật

- Đọc `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`; dùng skill UI phù hợp. Giữ logo Retail Signal, Navy/Cobalt/Teal và Be Vietnam Pro. Ảnh ở `docs/orchestration/evidence/dashboard_reference_20261124/user-dashboard-reference.png` là tham chiếu thị giác.
- Giao diện mọi module phải tiếng Việt đời thường, đẹp và đồng bộ dashboard. Có trạng thái loading/empty/error/success, validate form, pending/disabled có lý do phù hợp, keyboard/focus-visible/responsive. Không nút/dropdown/filter giả, route placeholder, hardcode KPI, mock fallback hoặc chú thích triển khai/API/model/Parquet.
- Không sao chép các số liệu/accuracy/confidence/interval level/horizon/auto-update từ ảnh. Chỉ số dự báo hiển thị sai số theo kỳ đánh giá phù hợp, không `100-WAPE`; recommendations chưa có xác suất không hiện phần trăm tin cậy. Currency chỉ VND thì không dropdown giả; forecast chỉ H7 thì không label H30; interval level theo artifact.
- Module đủ chức năng mới xuất hiện trong menu theo quyền; empty data khác chưa triển khai. Giữ bản đồ các module đầy đủ trong docs để theo dõi, không nhồi menu dẫn tới trang rỗng.
- Mỗi module nối lại khối dashboard tương ứng sau khi có contract/permission/scope, không chờ Prompt45 mới tích hợp. Không gọi LLM trả phí khi mỗi widget render/refresh; phân biệt source sync schedule với UI polling.

## 5. M0–M6 và evidence

Gửi cập nhật ngắn khi bắt đầu/chuyển mốc/phát hiện vấn đề; cập nhật `docs/orchestration/progress/<TASK_CODE>.md` sau mỗi mốc: việc đã làm, file, lệnh, kết quả, còn lại.

1. **M0:** Baseline thực tế, dependency, source/callers/tests/git, namespace/snapshot/model/user cần bảo vệ và test isolation.
2. **M1:** Domain assumptions, schema/migration/permission/API/edge cases, UI flow và dashboard integration. Contract đề xuất chưa là endpoint đã hoạt động.
3. **M2:** Backend/data/service/transaction idempotency khi cần, pytest meaningful, error/empty/scope validation. Chưa cần module thì không scaffold rỗng.
4. **M3:** Frontend hoàn chỉnh theo design/ref image, typed APIs và các trạng thái/tác vụ. Chỉ dùng client components khi cần.
5. **M4:** Tích hợp xuyên module/dashboard/AI có căn cứ, reconcile metric/scope/snapshot, provenance và failure recovery.
6. **M5:** Chạy test phù hợp sau sửa cuối. Backend pytest; UI quan trọng lint/typecheck/build + browser thật desktop/tablet/mobile. Tiền/tồn cần concurrency/rollback/replay tests; ML/RAG/LLM cần evaluation/baseline/permission/grounding riêng. Không skip/hạ test, không bịa PASS; phân biệt output cũ với lần chạy này.
7. **M6:** Tạo `docs/orchestration/handovers/<TASK_CODE>.md`, `docs/orchestration/evidence/<TASK_CODE>_RESULTS.json`; cập nhật PROJECT_STATUS/TASK_BOARD/PROGRESS_SUMMARY và trạng thái prompt theo bằng chứng. Docs kiến trúc/ADR/assumptions cập nhật nếu thay nền tảng. Liệt kê files/lệnh/tests/NOT_RUN/blockers/next task. Chỉ `READY_FOR_REVIEW` khi scope hoàn thành; không tự `USER_APPROVED`, “full enterprise”, “đạt chuẩn trường” hoặc “hệ thống đã hoàn tất”.

Trong ticket chỉ thay đổi tài liệu, không bắt chạy toàn bộ ứng dụng vô ích. Nếu ticket có code, chạy checks bắt buộc theo thay đổi và repo. Với thiếu provider/network/data, giữ code và test độc lập có ích, ghi `NOT_LIVE_VERIFIED`/`NOT_VALIDATED` đúng từng phần; không che phần chưa làm bằng placeholder hoặc báo tổng PASS.
