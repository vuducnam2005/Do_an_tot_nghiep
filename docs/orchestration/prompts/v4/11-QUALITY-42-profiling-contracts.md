# Prompt 11 — QUALITY-42: Chất lượng, profiling, freshness và hợp đồng dữ liệu

> Khi soạn: **PROMPT_READY_NOT_RUN**. Chưa có tính năng mới được thực thi bởi việc viết prompt.

Bạn là coding agent tại `D:\luufilecode\DoAnTotNghiep`. Thực hiện **QUALITY-42** đến đầu ra kiểm chứng được, không chỉ đưa kế hoạch. Đây là bước 11/45 của v4. Không tự chạy các prompt tiếp theo hoặc kết luận toàn hệ thống đã hoàn tất.

## Đọc trước

- AGENTS.md và instructions trong thư mục sửa; kiểm git status/git diff.
- `docs/orchestration/prompts/v4/PROMPT_RULES.md`: đọc đầy đủ cùng prompt này, ưu tiên yêu cầu người dùng mới nhất/quy tắc cấp cao hơn nếu có xung đột.
- `docs/orchestration/PRODUCT_PLAN_V4.md`, `DASHBOARD_OVERVIEW_SPEC_V4.md`, `PROMPT_CATALOG_V4.md` và source/callers/tests hiện tại.
- §10, §11 trong `docs/orchestration/FEATURE_BACKLOG_V3.md` và handover/results mới nhất. Audit v3 là baseline lịch sử, không thay source.

## Phụ thuộc

- Prompt 03 — `METRIC-41`: Tầng chỉ số dùng chung và so kỳ có định nghĩa.
- Prompt 09 — `JOBS-58`: Lịch xử lý và trung tâm tác vụ.
- Prompt 10 — `LAKE-59`: Kho dữ liệu, snapshot và từ điển.

Xác minh bằng code/contracts/tests/evidence, không chỉ tên file READY. Nếu prerequisite bắt buộc thiếu, làm khảo sát/phần độc lập được phép và báo `PREREQUISITE_NOT_READY`; không mock dependency hoặc làm trang placeholder. Provider/dữ liệu ngoài thiếu được ghi riêng phần live chưa kiểm; không bịa kết quả.

## Công việc cụ thể

1. Column profiling/null/range/duplicate distributions, business rules/contract versions và approval sửa schema.
2. Freshness thresholds/quality dimensions/score có công thức, impact dependencies và DQ dashboard.
3. AI quality suggestions chỉ là draft có nguồn và duyệt; thực hiện tool mức độ thích hợp sau Prompt 20/23.

## Nối vào Tổng quan

Nối quality/freshness/readiness D03/D11/D17, tránh 99.6% sao chép ảnh.

Đọc ảnh tham chiếu trong `docs/orchestration/evidence/dashboard_reference_20261124/` và ma trận D01–D20. Tích hợp với quyền/scope/snapshot đúng sau khi đủ điều kiện. Không chép số ảnh, accuracy97,4%, confidence ngẫu nhiên, interval95%, horizon30 hoặc tự cập nhật15phút khi chưa có implementation/evidence. Không thêm menu rỗng cho giống ảnh.

## Nghiệm thu riêng

- Counts/rates đúng denominator cùng batch/snapshot; outlier không tự bị xóa.
- Contract drift/quality gate fail giữ Gold active, raw/reject lineage nguyên vẹn.
- Ngưỡng SLA và ý nghĩa timestamp chính xác; không tạo quality% cho đẹp.

## Thực hiện và kiểm tra

- Giữ Python/FastAPI /api/v1, PostgreSQL/DuckDB/Parquet, Next.js strict. Không tính KPI trong UI hoặc tạo abstraction/module/dependency chưa cần.
- Trước sửa UI đọc DESIGN.md, docs/DESIGN_SYSTEM.md, docs/BRAND_GUIDELINES.md và skill phù hợp. Tiếng Việt đúng, logo/tokens nhất quán, tác vụ thật, loading/empty/error, keyboard/responsive. Không chú thích demo/giả lập hoặc từ API/model/Parquet trên sản phẩm.
- Bảo vệ DB/admin/namespace/Gold/model/ZIP đã chốt; test có schema/path guard. Không reset password hoặc lộ key/DSN/session; không tự đổi cổng/push/deploy. Web bàn giao http://127.0.0.1:3000, API nội bộ127.0.0.1:8000.
- Dữ liệu tổng hợp hợp lệ để phát triển, provenance giữ chính xác. Không lấy thiếu REAL_DATA chặn phần độc lập; không bịa số liệu để lấp feature thiếu.
- Làm M0–M6 theo PROMPT_RULES, cập nhật tiến độ từng mốc. Backend thay đổi phải pytest; UI quan trọng lint/typecheck/build và browser thật sau sửa cuối. Test tiền/tồn có concurrency/rollback/replay; ML/LLM/RAG có evaluation theo scope.
- Không skip/hạ chuẩn test, báo PASS từ output cũ hoặc chỉ HTTP200. Không tự gửi thông điệp ra ngoài/charge dịch vụ vì task nhắc tích hợp.

## Bàn giao

- `docs/orchestration/progress/QUALITY-42.md`.
- `docs/orchestration/handovers/QUALITY-42.md`.
- `docs/orchestration/evidence/QUALITY-42_RESULTS.json` không secrets.
- Cập nhật PROJECT_STATUS/TASK_BOARD/PROGRESS_SUMMARY và catalog v4 bằng kết quả thật.
- Trả lời tiếng Việt: kết quả, files, lệnh, tests/NOT_RUN, ảnh/link cổng3000 khi có UI, blocker và bước tiếp đủ điều kiện. Chỉ READY_FOR_REVIEW khi scope hoàn thành; chưa tự USER_APPROVED.

