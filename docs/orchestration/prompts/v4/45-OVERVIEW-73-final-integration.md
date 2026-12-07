# Prompt 45 — OVERVIEW-73: Dashboard điều hành đầy đủ và nghiệm thu tích hợp

> Khi soạn: **PROMPT_READY_NOT_RUN**. Chưa có tính năng mới được thực thi bởi việc viết prompt.

Bạn là coding agent tại `D:\luufilecode\DoAnTotNghiep`. Thực hiện **OVERVIEW-73** đến đầu ra kiểm chứng được, không chỉ đưa kế hoạch. Đây là bước 45/45 của v4. Không tự chạy các prompt tiếp theo hoặc kết luận toàn hệ thống đã hoàn tất.

## Đọc trước

- AGENTS.md và instructions trong thư mục sửa; kiểm git status/git diff.
- `docs/orchestration/prompts/v4/PROMPT_RULES.md`: đọc đầy đủ cùng prompt này, ưu tiên yêu cầu người dùng mới nhất/quy tắc cấp cao hơn nếu có xung đột.
- `docs/orchestration/PRODUCT_PLAN_V4.md`, `DASHBOARD_OVERVIEW_SPEC_V4.md`, `PROMPT_CATALOG_V4.md` và source/callers/tests hiện tại.
- §2, §3, §4, §5, §6, §7, §8, §9, §10, §11, §12, §13, §14, §15, §16, §17, §18, §19, §20, §21, §22, §23, §24, §25, §26, §27, §28, §29, §30, §31 trong `docs/orchestration/FEATURE_BACKLOG_V3.md` và handover/results mới nhất. Audit v3 là baseline lịch sử, không thay source.

## Phụ thuộc

- Prompt 02 — `OVERVIEW-55`: Nâng AppShell và Tổng quan theo ảnh — bản đầu.
- Prompt 04 — `OVERVIEW-56`: Dashboard bộ lọc chung và biểu đồ so sánh.
- Prompt 05 — `ORG-45`: Đơn vị, cửa hàng, lịch và quyền dữ liệu.
- Prompt 06 — `PRODUCT-57`: Danh mục nâng cao, biến thể và lịch sử giá.
- Prompt 07 — `IMPORT-43`: Nhập Excel/CSV và mapping cột.
- Prompt 08 — `SOURCE-44`: Quản lý nguồn và connector đầu tiên.
- Prompt 09 — `JOBS-58`: Lịch xử lý và trung tâm tác vụ.
- Prompt 10 — `LAKE-59`: Kho dữ liệu, snapshot và từ điển.
- Prompt 11 — `QUALITY-42`: Chất lượng, profiling, freshness và hợp đồng dữ liệu.
- Prompt 12 — `ANALYTICS-32`: Phân tích chuyên sâu và drill-down.
- Prompt 13 — `REPORT-46`: Báo cáo Excel/PDF, mẫu và lịch sử.
- Prompt 14 — `DASH-47`: Dashboard cá nhân, widget và chia sẻ.
- Prompt 15 — `FORECAST-33A`: Backtest nhiều cửa sổ và dự báo danh mục.
- Prompt 16 — `FORECAST-33B`: Dự báo sản phẩm/cửa hàng và 30 ngày.
- Prompt 17 — `MODEL-48`: Quản lý mô hình, promote/rollback và theo dõi sai số.
- Prompt 18 — `ANOMALY-49`: Phát hiện bất thường có đánh giá.
- Prompt 19 — `ALERTS-36`: Cảnh báo, thông báo và giao việc.
- Prompt 20 — `ASSISTANT-35`: Gemini hội thoại, truy vấn và dẫn chứng.
- Prompt 21 — `LLMOPS-60`: Đánh giá AI, prompt versions và chi phí.
- Prompt 22 — `KNOWLEDGE-51`: RAG tài liệu có quyền và trích dẫn.
- Prompt 23 — `AGENT-61`: AI Agent có công cụ, phê duyệt và hủy.
- Prompt 24 — `SCENARIO-37`: Mô phỏng giá, lượng bán và phương án.
- Prompt 25 — `DECISION-50`: Quyết định có duyệt và theo dõi kết quả.
- Prompt 26 — `STOCK-28`: Sổ kho, kiểm kê và chuyển kho.
- Prompt 27 — `PURCHASE-29`: Nhà cung cấp, mua và nhận hàng.
- Prompt 28 — `SALES-30`: Đơn bán mới và xuất kho.
- Prompt 29 — `FINANCE-31`: Trả hàng, giá vốn và lợi nhuận.
- Prompt 30 — `REPLENISH-34`: Đề xuất bổ sung và phân bổ hàng.
- Prompt 31 — `CUSTOMER-38`: Khách hàng, RFM và cohort.
- Prompt 32 — `MARKETING-62`: Khuyến mãi, chiến dịch và phân tích.
- Prompt 33 — `RECOMMEND-63`: Mua kèm và gợi ý sản phẩm.
- Prompt 34 — `CAUSAL-64`: Thử nghiệm và đánh giá tác động.
- Prompt 35 — `FORECAST-65`: Dự báo đa cấp và phương pháp nâng cao.
- Prompt 36 — `SIMULATION-66`: Monte Carlo, ngân sách và tối ưu phương án.
- Prompt 37 — `AUDIT-67`: Audit tập trung, riêng tư và khôi phục.
- Prompt 38 — `OPS-39`: CI/CD, đóng gói và vận hành có đo lường.
- Prompt 39 — `IDENTITY-68`: Hồ sơ, khôi phục tài khoản, SSO và MFA.
- Prompt 40 — `TENANT-69`: Tổ chức, workspace và tenant isolation.
- Prompt 41 — `SAAS-70`: Thuê bao, hạn mức và thương hiệu tổ chức.
- Prompt 42 — `CONNECT-71`: Connector CSDL, POS/ERP và CDC.
- Prompt 43 — `LAKE-72`: Lakehouse nâng cao và quản trị vòng đời.
- Prompt 44 — `MOBILE-54`: Ứng dụng Mobile dùng chung Backend.

Xác minh bằng code/contracts/tests/evidence, không chỉ tên file READY. Nếu prerequisite bắt buộc thiếu, làm khảo sát/phần độc lập được phép và báo `PREREQUISITE_NOT_READY`; không mock dependency hoặc làm trang placeholder. Provider/dữ liệu ngoài thiếu được ghi riêng phần live chưa kiểm; không bịa kết quả.

## Công việc cụ thể

1. Đối chiếu D01–D20 và 206 mục audit với source/handover mới, tích hợp mọi capability hoàn tất vào dashboard theo quyền/scope.
2. Full overview theo ảnh: filters/cards/trend/Top/category/store/recommendations/DQ/forecast/alerts/targets và links chuyên sâu, tenant/mobile consistency.
3. System workflows từ ingest→metric→forecast→explain→scenario→decision→execution→outcome, release snapshot và acceptance matrix mới.

## Nối vào Tổng quan

Wave D: không thay thế kiểm mỗi module; final gate có thể nghiệm thu từng đợt, trạng thái tổng còn incomplete đến khi mọi mục tiêu được xử lý.

Đọc ảnh tham chiếu trong `docs/orchestration/evidence/dashboard_reference_20261124/` và ma trận D01–D20. Tích hợp với quyền/scope/snapshot đúng sau khi đủ điều kiện. Không chép số ảnh, accuracy97,4%, confidence ngẫu nhiên, interval95%, horizon30 hoặc tự cập nhật15phút khi chưa có implementation/evidence. Không thêm menu rỗng cho giống ảnh.

## Nghiệm thu riêng

- Không gắn xong toàn hệ thống nếu còn capability/provider/research NOT_IMPLEMENTED/NOT_VALIDATED; nêu phần nghiệm thu theo scope.
- Functional/permission/tenant/snapshot/Decimal/edge/fault/security/load/browser/mobile gates đúng phạm vi, sau sửa cuối.
- Ảnh thật 1920/1440/1280/768/375/zoom200 và quyền4roles; no fake accuracy/confidence/count/data.

## Thực hiện và kiểm tra

- Giữ Python/FastAPI /api/v1, PostgreSQL/DuckDB/Parquet, Next.js strict. Không tính KPI trong UI hoặc tạo abstraction/module/dependency chưa cần.
- Trước sửa UI đọc DESIGN.md, docs/DESIGN_SYSTEM.md, docs/BRAND_GUIDELINES.md và skill phù hợp. Tiếng Việt đúng, logo/tokens nhất quán, tác vụ thật, loading/empty/error, keyboard/responsive. Không chú thích demo/giả lập hoặc từ API/model/Parquet trên sản phẩm.
- Bảo vệ DB/admin/namespace/Gold/model/ZIP đã chốt; test có schema/path guard. Không reset password hoặc lộ key/DSN/session; không tự đổi cổng/push/deploy. Web bàn giao http://127.0.0.1:3000, API nội bộ127.0.0.1:8000.
- Dữ liệu tổng hợp hợp lệ để phát triển, provenance giữ chính xác. Không lấy thiếu REAL_DATA chặn phần độc lập; không bịa số liệu để lấp feature thiếu.
- Làm M0–M6 theo PROMPT_RULES, cập nhật tiến độ từng mốc. Backend thay đổi phải pytest; UI quan trọng lint/typecheck/build và browser thật sau sửa cuối. Test tiền/tồn có concurrency/rollback/replay; ML/LLM/RAG có evaluation theo scope.
- Không skip/hạ chuẩn test, báo PASS từ output cũ hoặc chỉ HTTP200. Không tự gửi thông điệp ra ngoài/charge dịch vụ vì task nhắc tích hợp.

## Bàn giao

- `docs/orchestration/progress/OVERVIEW-73.md`.
- `docs/orchestration/handovers/OVERVIEW-73.md`.
- `docs/orchestration/evidence/OVERVIEW-73_RESULTS.json` không secrets.
- Cập nhật PROJECT_STATUS/TASK_BOARD/PROGRESS_SUMMARY và catalog v4 bằng kết quả thật.
- Trả lời tiếng Việt: kết quả, files, lệnh, tests/NOT_RUN, ảnh/link cổng3000 khi có UI, blocker và bước tiếp đủ điều kiện. Chỉ READY_FOR_REVIEW khi scope hoàn thành; chưa tự USER_APPROVED.

