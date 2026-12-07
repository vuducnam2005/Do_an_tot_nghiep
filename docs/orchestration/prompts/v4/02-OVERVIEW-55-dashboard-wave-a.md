# Prompt 02 — OVERVIEW-55: Nâng AppShell và Tổng quan theo ảnh — bản đầu

> Khi soạn: **PROMPT_READY_NOT_RUN**. Chưa có tính năng mới được thực thi bởi việc viết prompt.

Bạn là coding agent tại `D:\luufilecode\DoAnTotNghiep`. Thực hiện **OVERVIEW-55** đến đầu ra kiểm chứng được, không chỉ đưa kế hoạch. Đây là bước 2/45 của v4. Không tự chạy các prompt tiếp theo hoặc kết luận toàn hệ thống đã hoàn tất.

## Đọc trước

- AGENTS.md và instructions trong thư mục sửa; kiểm git status/git diff.
- `docs/orchestration/prompts/v4/PROMPT_RULES.md`: đọc đầy đủ cùng prompt này, ưu tiên yêu cầu người dùng mới nhất/quy tắc cấp cao hơn nếu có xung đột.
- `docs/orchestration/PRODUCT_PLAN_V4.md`, `DASHBOARD_OVERVIEW_SPEC_V4.md`, `PROMPT_CATALOG_V4.md` và source/callers/tests hiện tại.
- §12, §13, §14, §16, §17, §21 trong `docs/orchestration/FEATURE_BACKLOG_V3.md` và handover/results mới nhất. Audit v3 là baseline lịch sử, không thay source.

## Phụ thuộc

- Prompt 01 — `BASE-40`: Sửa lệch hiện trạng và chốt hợp đồng phát triển.

Xác minh bằng code/contracts/tests/evidence, không chỉ tên file READY. Nếu prerequisite bắt buộc thiếu, làm khảo sát/phần độc lập được phép và báo `PREREQUISITE_NOT_READY`; không mock dependency hoặc làm trang placeholder. Provider/dữ liệu ngoài thiếu được ghi riêng phần live chưa kiểm; không bịa kết quả.

## Công việc cụ thể

1. Thiết kế lại Shell/sidebar/header và /dashboard theo đặc tả D01–D12: Navy/Cobalt/Teal, doanh thu chủ đạo, grid compact dễ đọc; giữ logo/font/tokens.
2. Nối nguồn đã có cho revenue/orders/units/AOV khi contract đủ, trend/Top/category; summary quality/forecast/decision chỉ khi quyền và scope cho phép.
3. Nếu cần endpoint overview đọc, tái dùng repository và pin nguồn; widget xử lý độc lập; giữ các route và UI nghiệp vụ hiện có.

## Nối vào Tổng quan

Wave A phải cho người dùng thấy giao diện nâng cấp ngay tại cổng 3000; filter/kết quả nâng cao nối tiếp prompt sau.

Đọc ảnh tham chiếu trong `docs/orchestration/evidence/dashboard_reference_20261124/` và ma trận D01–D20. Tích hợp với quyền/scope/snapshot đúng sau khi đủ điều kiện. Không chép số ảnh, accuracy97,4%, confidence ngẫu nhiên, interval95%, horizon30 hoặc tự cập nhật15phút khi chưa có implementation/evidence. Không thêm menu rỗng cho giống ảnh.

## Nghiệm thu riêng

- Ảnh thật desktop/tablet/mobile/zoom200, không tràn; không menu placeholder, không control giả.
- Nút refresh/export/drilldown thực sự hoạt động với những gì đang có; chưa có comparison API thì không dựng growth giả.
- Không copy accuracy/confidence/số chi nhánh/tổng sản phẩm từ ảnh; lỗi 1 widget không xóa các KPI còn dùng được.

## Thực hiện và kiểm tra

- Giữ Python/FastAPI /api/v1, PostgreSQL/DuckDB/Parquet, Next.js strict. Không tính KPI trong UI hoặc tạo abstraction/module/dependency chưa cần.
- Trước sửa UI đọc DESIGN.md, docs/DESIGN_SYSTEM.md, docs/BRAND_GUIDELINES.md và skill phù hợp. Tiếng Việt đúng, logo/tokens nhất quán, tác vụ thật, loading/empty/error, keyboard/responsive. Không chú thích demo/giả lập hoặc từ API/model/Parquet trên sản phẩm.
- Bảo vệ DB/admin/namespace/Gold/model/ZIP đã chốt; test có schema/path guard. Không reset password hoặc lộ key/DSN/session; không tự đổi cổng/push/deploy. Web bàn giao http://127.0.0.1:3000, API nội bộ127.0.0.1:8000.
- Dữ liệu tổng hợp hợp lệ để phát triển, provenance giữ chính xác. Không lấy thiếu REAL_DATA chặn phần độc lập; không bịa số liệu để lấp feature thiếu.
- Làm M0–M6 theo PROMPT_RULES, cập nhật tiến độ từng mốc. Backend thay đổi phải pytest; UI quan trọng lint/typecheck/build và browser thật sau sửa cuối. Test tiền/tồn có concurrency/rollback/replay; ML/LLM/RAG có evaluation theo scope.
- Không skip/hạ chuẩn test, báo PASS từ output cũ hoặc chỉ HTTP200. Không tự gửi thông điệp ra ngoài/charge dịch vụ vì task nhắc tích hợp.

## Bàn giao

- `docs/orchestration/progress/OVERVIEW-55.md`.
- `docs/orchestration/handovers/OVERVIEW-55.md`.
- `docs/orchestration/evidence/OVERVIEW-55_RESULTS.json` không secrets.
- Cập nhật PROJECT_STATUS/TASK_BOARD/PROGRESS_SUMMARY và catalog v4 bằng kết quả thật.
- Trả lời tiếng Việt: kết quả, files, lệnh, tests/NOT_RUN, ảnh/link cổng3000 khi có UI, blocker và bước tiếp đủ điều kiện. Chỉ READY_FOR_REVIEW khi scope hoàn thành; chưa tự USER_APPROVED.

## Bố cục bắt buộc ở bản giao diện đầu

- Sidebar Navy/logo hiện có; header Tổng quan kinh doanh gọn; dải ngữ cảnh và controls có API.
- Doanh thu chủ đạo, đơn/sản lượng/AOV theo contract; trend lớn, Top bảng cạnh phải; cơ cấu danh mục và DQ/forecast/decision summary đúng quyền.
- Dùng repository hiện có để nâng UI sớm. Chưa tạo metric engine cạnh tranh; adapter sẽ nối registry ở prompt03.
- Thiếu branch/compare/H30/notification API thì không dựng control giả hoặc số mẫu. Thiết kế sẵn chỗ mở rộng, chỉ trình bày năng lực thực có.
- Screenshot1920/1440/1280/768/375 và zoom200 sau sửa cuối; kiểm trực quan, không chỉ đo overflow.

