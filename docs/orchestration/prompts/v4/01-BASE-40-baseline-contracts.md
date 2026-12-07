# Prompt 01 — BASE-40: Sửa lệch hiện trạng và chốt hợp đồng phát triển

> Khi soạn: **PROMPT_READY_NOT_RUN**. Chưa có tính năng mới được thực thi bởi việc viết prompt.

Bạn là coding agent tại `D:\luufilecode\DoAnTotNghiep`. Thực hiện **BASE-40** đến đầu ra kiểm chứng được, không chỉ đưa kế hoạch. Đây là bước 1/45 của v4. Không tự chạy các prompt tiếp theo hoặc kết luận toàn hệ thống đã hoàn tất.

## Đọc trước

- AGENTS.md và instructions trong thư mục sửa; kiểm git status/git diff.
- `docs/orchestration/prompts/v4/PROMPT_RULES.md`: đọc đầy đủ cùng prompt này, ưu tiên yêu cầu người dùng mới nhất/quy tắc cấp cao hơn nếu có xung đột.
- `docs/orchestration/PRODUCT_PLAN_V4.md`, `DASHBOARD_OVERVIEW_SPEC_V4.md`, `PROMPT_CATALOG_V4.md` và source/callers/tests hiện tại.
- §2, §9, §17, §26, §28, §31 trong `docs/orchestration/FEATURE_BACKLOG_V3.md` và handover/results mới nhất. Audit v3 là baseline lịch sử, không thay source.

## Phụ thuộc

- Không cần task mới trước đó; dùng source/evidence hiện hành làm baseline.

Xác minh bằng code/contracts/tests/evidence, không chỉ tên file READY. Nếu prerequisite bắt buộc thiếu, làm khảo sát/phần độc lập được phép và báo `PREREQUISITE_NOT_READY`; không mock dependency hoặc làm trang placeholder. Provider/dữ liệu ngoài thiếu được ghi riêng phần live chưa kiểm; không bịa kết quả.

## Công việc cụ thể

1. Đối chiếu A01–A06 của audit v3, source và evidence gần nhất; sửa status PostgreSQL/metadata cũ có kiểm caller, không sửa evidence gốc.
2. Chỉnh tài liệu diễn giải Calibration vs Holdout Test và trạng thái CI; giữ các quy tắc AGENTS, chỉ sửa factual context đã chứng minh.
3. Chốt dashboard API/filter/widget source contracts và mapping readiness với đặc tả ảnh; lập baseline read-only, thống kê namespace/snapshot không chứa secret.

## Nối vào Tổng quan

Chuẩn bị nguồn thật và khả năng từng khối trước khi nâng dashboard; chưa làm layout trong ticket này.

Đọc ảnh tham chiếu trong `docs/orchestration/evidence/dashboard_reference_20261124/` và ma trận D01–D20. Tích hợp với quyền/scope/snapshot đúng sau khi đủ điều kiện. Không chép số ảnh, accuracy97,4%, confidence ngẫu nhiên, interval95%, horizon30 hoặc tự cập nhật15phút khi chưa có implementation/evidence. Không thêm menu rỗng cho giống ảnh.

## Nghiệm thu riêng

- Status API tương thích và đúng nguồn; pytest cho contract thay đổi.
- Không thay DB/admin/Gold/model hoặc reset dữ liệu để làm baseline.
- Có handover BASE-40 kèm giới hạn và contract để Prompt 02 code được.

## Thực hiện và kiểm tra

- Giữ Python/FastAPI /api/v1, PostgreSQL/DuckDB/Parquet, Next.js strict. Không tính KPI trong UI hoặc tạo abstraction/module/dependency chưa cần.
- Trước sửa UI đọc DESIGN.md, docs/DESIGN_SYSTEM.md, docs/BRAND_GUIDELINES.md và skill phù hợp. Tiếng Việt đúng, logo/tokens nhất quán, tác vụ thật, loading/empty/error, keyboard/responsive. Không chú thích demo/giả lập hoặc từ API/model/Parquet trên sản phẩm.
- Bảo vệ DB/admin/namespace/Gold/model/ZIP đã chốt; test có schema/path guard. Không reset password hoặc lộ key/DSN/session; không tự đổi cổng/push/deploy. Web bàn giao http://127.0.0.1:3000, API nội bộ127.0.0.1:8000.
- Dữ liệu tổng hợp hợp lệ để phát triển, provenance giữ chính xác. Không lấy thiếu REAL_DATA chặn phần độc lập; không bịa số liệu để lấp feature thiếu.
- Làm M0–M6 theo PROMPT_RULES, cập nhật tiến độ từng mốc. Backend thay đổi phải pytest; UI quan trọng lint/typecheck/build và browser thật sau sửa cuối. Test tiền/tồn có concurrency/rollback/replay; ML/LLM/RAG có evaluation theo scope.
- Không skip/hạ chuẩn test, báo PASS từ output cũ hoặc chỉ HTTP200. Không tự gửi thông điệp ra ngoài/charge dịch vụ vì task nhắc tích hợp.

## Bàn giao

- `docs/orchestration/progress/BASE-40.md`.
- `docs/orchestration/handovers/BASE-40.md`.
- `docs/orchestration/evidence/BASE-40_RESULTS.json` không secrets.
- Cập nhật PROJECT_STATUS/TASK_BOARD/PROGRESS_SUMMARY và catalog v4 bằng kết quả thật.
- Trả lời tiếng Việt: kết quả, files, lệnh, tests/NOT_RUN, ảnh/link cổng3000 khi có UI, blocker và bước tiếp đủ điều kiện. Chỉ READY_FOR_REVIEW khi scope hoàn thành; chưa tự USER_APPROVED.

## Những điểm cụ thể để xử lý trước

- LakehouseStatusResponse trong services/api/app/modules/analytics/schemas.py còn PostgreSQL NOT_IMPLEMENTED. Kiểm callers/provider/readiness và sửa đúng semantics, không gán READY hardcode.
- training.py calibrate X_cal/Y_cal, evaluate coverage X_test/Y_test. Đối chiếu run artifact và chỉnh tài liệu diễn giải, không sửa evidence lịch sử.
- validate_provider_answer chỉ kiểm non-empty/length. Ghi giới hạn và hợp đồng references để AI task sau xử lý, không gọi sửa prompt text là đã có numeric verifier.
- ci.yml không chứng minh remote CI live PASS. Không import/retrain/reset để sửa một dòng trạng thái.

