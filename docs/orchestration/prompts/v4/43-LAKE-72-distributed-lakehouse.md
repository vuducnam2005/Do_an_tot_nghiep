# Prompt 43 — LAKE-72: Lakehouse nâng cao và quản trị vòng đời

> Khi soạn: **PROMPT_READY_NOT_RUN**. Chưa có tính năng mới được thực thi bởi việc viết prompt.

Bạn là coding agent tại `D:\luufilecode\DoAnTotNghiep`. Thực hiện **LAKE-72** đến đầu ra kiểm chứng được, không chỉ đưa kế hoạch. Đây là bước 43/45 của v4. Không tự chạy các prompt tiếp theo hoặc kết luận toàn hệ thống đã hoàn tất.

## Đọc trước

- AGENTS.md và instructions trong thư mục sửa; kiểm git status/git diff.
- `docs/orchestration/prompts/v4/PROMPT_RULES.md`: đọc đầy đủ cùng prompt này, ưu tiên yêu cầu người dùng mới nhất/quy tắc cấp cao hơn nếu có xung đột.
- `docs/orchestration/PRODUCT_PLAN_V4.md`, `DASHBOARD_OVERVIEW_SPEC_V4.md`, `PROMPT_CATALOG_V4.md` và source/callers/tests hiện tại.
- §9, §10 trong `docs/orchestration/FEATURE_BACKLOG_V3.md` và handover/results mới nhất. Audit v3 là baseline lịch sử, không thay source.

## Phụ thuộc

- Prompt 10 — `LAKE-59`: Kho dữ liệu, snapshot và từ điển.
- Prompt 11 — `QUALITY-42`: Chất lượng, profiling, freshness và hợp đồng dữ liệu.
- Prompt 37 — `AUDIT-67`: Audit tập trung, riêng tư và khôi phục.
- Prompt 38 — `OPS-39`: CI/CD, đóng gói và vận hành có đo lường.
- Prompt 42 — `CONNECT-71`: Connector CSDL, POS/ERP và CDC.

Xác minh bằng code/contracts/tests/evidence, không chỉ tên file READY. Nếu prerequisite bắt buộc thiếu, làm khảo sát/phần độc lập được phép và báo `PREREQUISITE_NOT_READY`; không mock dependency hoặc làm trang placeholder. Provider/dữ liệu ngoài thiếu được ghi riêng phần live chưa kiểm; không bịa kết quả.

## Công việc cụ thể

1. Table format/catalog/object-store upgrade như Iceberg chỉ trên môi trường tách có mục tiêu rõ.
2. Partition/compaction/schema evolution/snapshot/time-travel/retention và multi-source semantics có version.
3. Migration/backfill/rollback strategy giữ DuckDB/local mode tương thích khi chưa chuyển.

## Nối vào Tổng quan

Kho dữ liệu/quality overview vẫn cùng semantic/source contracts sau upgrade.

Đọc ảnh tham chiếu trong `docs/orchestration/evidence/dashboard_reference_20261124/` và ma trận D01–D20. Tích hợp với quyền/scope/snapshot đúng sau khi đủ điều kiện. Không chép số ảnh, accuracy97,4%, confidence ngẫu nhiên, interval95%, horizon30 hoặc tự cập nhật15phút khi chưa có implementation/evidence. Không thêm menu rỗng cho giống ảnh.

## Nghiệm thu riêng

- Pin versions/tool compatibility; không gọi Spark/Iceberg/streaming có sẵn từ Parquet.
- Concurrent publish/schema contract/path/retention refs and restore evidence.
- Infra mới chưa provision không được báo deployed; không xóa local Bronze/Gold canonical.

## Thực hiện và kiểm tra

- Giữ Python/FastAPI /api/v1, PostgreSQL/DuckDB/Parquet, Next.js strict. Không tính KPI trong UI hoặc tạo abstraction/module/dependency chưa cần.
- Trước sửa UI đọc DESIGN.md, docs/DESIGN_SYSTEM.md, docs/BRAND_GUIDELINES.md và skill phù hợp. Tiếng Việt đúng, logo/tokens nhất quán, tác vụ thật, loading/empty/error, keyboard/responsive. Không chú thích demo/giả lập hoặc từ API/model/Parquet trên sản phẩm.
- Bảo vệ DB/admin/namespace/Gold/model/ZIP đã chốt; test có schema/path guard. Không reset password hoặc lộ key/DSN/session; không tự đổi cổng/push/deploy. Web bàn giao http://127.0.0.1:3000, API nội bộ127.0.0.1:8000.
- Dữ liệu tổng hợp hợp lệ để phát triển, provenance giữ chính xác. Không lấy thiếu REAL_DATA chặn phần độc lập; không bịa số liệu để lấp feature thiếu.
- Làm M0–M6 theo PROMPT_RULES, cập nhật tiến độ từng mốc. Backend thay đổi phải pytest; UI quan trọng lint/typecheck/build và browser thật sau sửa cuối. Test tiền/tồn có concurrency/rollback/replay; ML/LLM/RAG có evaluation theo scope.
- Không skip/hạ chuẩn test, báo PASS từ output cũ hoặc chỉ HTTP200. Không tự gửi thông điệp ra ngoài/charge dịch vụ vì task nhắc tích hợp.

## Bàn giao

- `docs/orchestration/progress/LAKE-72.md`.
- `docs/orchestration/handovers/LAKE-72.md`.
- `docs/orchestration/evidence/LAKE-72_RESULTS.json` không secrets.
- Cập nhật PROJECT_STATUS/TASK_BOARD/PROGRESS_SUMMARY và catalog v4 bằng kết quả thật.
- Trả lời tiếng Việt: kết quả, files, lệnh, tests/NOT_RUN, ảnh/link cổng3000 khi có UI, blocker và bước tiếp đủ điều kiện. Chỉ READY_FOR_REVIEW khi scope hoàn thành; chưa tự USER_APPROVED.

