# Prompt 18 — ANOMALY-49: Phát hiện bất thường có đánh giá

> Khi soạn: **PROMPT_READY_NOT_RUN**. Chưa có tính năng mới được thực thi bởi việc viết prompt.

Bạn là coding agent tại `D:\luufilecode\DoAnTotNghiep`. Thực hiện **ANOMALY-49** đến đầu ra kiểm chứng được, không chỉ đưa kế hoạch. Đây là bước 18/45 của v4. Không tự chạy các prompt tiếp theo hoặc kết luận toàn hệ thống đã hoàn tất.

## Đọc trước

- AGENTS.md và instructions trong thư mục sửa; kiểm git status/git diff.
- `docs/orchestration/prompts/v4/PROMPT_RULES.md`: đọc đầy đủ cùng prompt này, ưu tiên yêu cầu người dùng mới nhất/quy tắc cấp cao hơn nếu có xung đột.
- `docs/orchestration/PRODUCT_PLAN_V4.md`, `DASHBOARD_OVERVIEW_SPEC_V4.md`, `PROMPT_CATALOG_V4.md` và source/callers/tests hiện tại.
- §16, §18 trong `docs/orchestration/FEATURE_BACKLOG_V3.md` và handover/results mới nhất. Audit v3 là baseline lịch sử, không thay source.

## Phụ thuộc

- Prompt 11 — `QUALITY-42`: Chất lượng, profiling, freshness và hợp đồng dữ liệu.
- Prompt 12 — `ANALYTICS-32`: Phân tích chuyên sâu và drill-down.
- Prompt 17 — `MODEL-48`: Quản lý mô hình, promote/rollback và theo dõi sai số.

Xác minh bằng code/contracts/tests/evidence, không chỉ tên file READY. Nếu prerequisite bắt buộc thiếu, làm khảo sát/phần độc lập được phép và báo `PREREQUISITE_NOT_READY`; không mock dependency hoặc làm trang placeholder. Provider/dữ liệu ngoài thiếu được ghi riêng phần live chưa kiểm; không bịa kết quả.

## Công việc cụ thể

1. Robust/seasonal baseline cho revenue/order/product/store; benchmark model khi phù hợp.
2. Anomaly score/severity/event grouping/impact context; feedback đúng-sai và change-point/multivariate nghiên cứu có protocol.
3. UI anomaly list/detail và explanation căn cứ; không suy fraud hoặc causal root cause.

## Nối vào Tổng quan

Nối khối bất thường D13 và warning trên trend khi có event thật.

Đọc ảnh tham chiếu trong `docs/orchestration/evidence/dashboard_reference_20261124/` và ma trận D01–D20. Tích hợp với quyền/scope/snapshot đúng sau khi đủ điều kiện. Không chép số ảnh, accuracy97,4%, confidence ngẫu nhiên, interval95%, horizon30 hoặc tự cập nhật15phút khi chưa có implementation/evidence. Không thêm menu rỗng cho giống ảnh.

## Nghiệm thu riêng

- Đo precision/false-alert/detection delay theo nhãn/kịch bản phù hợp, threshold validation-only.
- Pipeline outage/missing data không bị gọi doanh thu giảm thật.
- Score/calibration/source/model versions, no future leakage, reference artifacts.

## Thực hiện và kiểm tra

- Giữ Python/FastAPI /api/v1, PostgreSQL/DuckDB/Parquet, Next.js strict. Không tính KPI trong UI hoặc tạo abstraction/module/dependency chưa cần.
- Trước sửa UI đọc DESIGN.md, docs/DESIGN_SYSTEM.md, docs/BRAND_GUIDELINES.md và skill phù hợp. Tiếng Việt đúng, logo/tokens nhất quán, tác vụ thật, loading/empty/error, keyboard/responsive. Không chú thích demo/giả lập hoặc từ API/model/Parquet trên sản phẩm.
- Bảo vệ DB/admin/namespace/Gold/model/ZIP đã chốt; test có schema/path guard. Không reset password hoặc lộ key/DSN/session; không tự đổi cổng/push/deploy. Web bàn giao http://127.0.0.1:3000, API nội bộ127.0.0.1:8000.
- Dữ liệu tổng hợp hợp lệ để phát triển, provenance giữ chính xác. Không lấy thiếu REAL_DATA chặn phần độc lập; không bịa số liệu để lấp feature thiếu.
- Làm M0–M6 theo PROMPT_RULES, cập nhật tiến độ từng mốc. Backend thay đổi phải pytest; UI quan trọng lint/typecheck/build và browser thật sau sửa cuối. Test tiền/tồn có concurrency/rollback/replay; ML/LLM/RAG có evaluation theo scope.
- Không skip/hạ chuẩn test, báo PASS từ output cũ hoặc chỉ HTTP200. Không tự gửi thông điệp ra ngoài/charge dịch vụ vì task nhắc tích hợp.

## Bàn giao

- `docs/orchestration/progress/ANOMALY-49.md`.
- `docs/orchestration/handovers/ANOMALY-49.md`.
- `docs/orchestration/evidence/ANOMALY-49_RESULTS.json` không secrets.
- Cập nhật PROJECT_STATUS/TASK_BOARD/PROGRESS_SUMMARY và catalog v4 bằng kết quả thật.
- Trả lời tiếng Việt: kết quả, files, lệnh, tests/NOT_RUN, ảnh/link cổng3000 khi có UI, blocker và bước tiếp đủ điều kiện. Chỉ READY_FOR_REVIEW khi scope hoàn thành; chưa tự USER_APPROVED.

