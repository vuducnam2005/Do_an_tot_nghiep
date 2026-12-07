# Hướng Dẫn Sử Dụng Development Workflows

Thư mục `.ai/workflows/` chứa 14 quy trình chuẩn hóa (6 quy trình phát triển ứng dụng, 4 quy trình Lakehouse và 4 quy trình ML) tại audit 2026-11-22. Đây là tài liệu vận hành thủ công; gate khoa học ML cần đọc cùng [audit điều phối](orchestration/RULES_AND_SKILLS_AUDIT.md).

> **Lưu ý quan trọng:** Các file Markdown trong `.ai/workflows/` là **tài liệu quy trình thực thi chuẩn** dùng chung cho mọi coding agent (Antigravity, Codex CLI, Claude Code, Cursor, v.v.). Không giả định mọi agent đều tự động nhận diện file trong `.ai/workflows/` thành slash command; cách dùng đáng tin cậy nhất là yêu cầu trực tiếp bằng ngôn ngữ tự nhiên kèm tên workflow.

---

## Danh Sách Workflows

| Workflow | Đường dẫn | Mục đích chính | Khi nào sử dụng |
|---|---|---|---|
| **New Feature** | `.ai/workflows/new-feature.md` | Triển khai tính năng mới từ đọc yêu cầu → kế hoạch nhỏ nhất → Backend/Frontend → test → docs | Khi thêm trang, widget dashboard hoặc API mới |
| **Bug Fix** | `.ai/workflows/bug-fix.md` | Tái hiện lỗi, đọc log, tìm root cause, viết regression test và sửa triệt để | Khi phát hiện lỗi API, lỗi hiển thị hoặc lỗi build |
| **UI Design** | `.ai/workflows/ui-design.md` | Thiết kế và kiểm chứng giao diện theo Design System, responsive & accessibility | Khi dựng mới hoặc chỉnh sửa giao diện Web App |
| **API Change** | `.ai/workflows/api-change.md` | Thay đổi/bổ sung endpoint `/api/v1` đồng bộ Pydantic schema, Web client và Mobile contract | Khi mở rộng hoặc chỉnh sửa API Backend |
| **Code Review** | `.ai/workflows/code-review.md` | Rà soát diff, logic, bảo mật, hiệu năng, breaking changes và test coverage | Trước khi hoàn tất tính năng hoặc gộp code |
| **Release Check** | `.ai/workflows/release-check.md` | Kiểm tra tổng thể lint, typecheck, build, pytest, Playwright, secrets và tài liệu | Khi nghiệm thu kết thúc một Phase hoặc chuẩn bị nộp báo cáo |
| **Data Ingestion** | `.ai/workflows/data-ingestion.md` | Tiếp nhận dữ liệu nguồn bất biến vào tầng Bronze kèm checksum & batch ID | Khi nhập file CSV/nguồn mới vào Lakehouse |
| **Data Quality Check** | `.ai/workflows/data-quality-check.md` | Chuẩn hóa Silver, tách `rejected_records` và kiểm tra quality gate | Khi đánh giá dữ liệu hoặc thêm quy tắc kiểm tra |
| **Data Pipeline Development** | `.ai/workflows/data-pipeline-development.md` | Phát triển/mở rộng luồng Bronze → Silver → Gold an toàn, idempotent | Khi nâng cấp pipeline trong `services/api/app/data_pipeline/` |
| **Analytics Dataset Development** | `.ai/workflows/analytics-dataset-development.md` | Xây dựng bảng Gold bằng DuckDB/Parquet và kết nối API read-only | Khi tạo hoặc sửa dataset KPI & AI dataset tầng Gold |
| **ML Experiment** | `.ai/workflows/ml-experiment.md` | Thiết kế thực nghiệm và so sánh baseline | Trước khi huấn luyện hoặc thay phương pháp |
| **Model Training** | `.ai/workflows/model-training.md` | Huấn luyện offline và đóng gói artifact | Khi nguồn và split đã được kiểm định |
| **Model Evaluation** | `.ai/workflows/model-evaluation.md` | Đối chiếu sai số và giới hạn | Khi review kết quả thực nghiệm; không ép mô hình thắng baseline |
| **Model Release Check** | `.ai/workflows/model-release-check.md` | Gate dữ liệu, ML, artifact và Web | Trước phát hành; bổ sung target-aware split theo audit |

---

## Cách Yêu Cầu Agent Thực Hiện Bằng Ngôn Ngữ Tự Nhiên

Bạn chỉ cần nhắc rõ đường dẫn hoặc tên workflow trong prompt gửi cho coding agent:

- **Thêm tính năng mới:**
  > *"Thực hiện theo workflow `.ai/workflows/new-feature.md` để bổ sung bộ lọc khoảng ngày cho API và biểu đồ doanh thu."*
- **Sửa lỗi:**
  > *"Áp dụng `.ai/workflows/bug-fix.md` để điều tra và sửa lỗi hiển thị tiền VND bị sai định dạng trên màn hình `/dashboard`."*
- **Thiết kế giao diện:**
  > *"Tuân thủ `.ai/workflows/ui-design.md` và `docs/DESIGN_SYSTEM.md` để thiết kế bảng Top sản phẩm bán chạy responsive trên mobile."*
- **Thay đổi API:**
  > *"Chạy theo `.ai/workflows/api-change.md` để thêm trường `average_order_value` vào `/api/v1/dashboard/summary` và đồng bộ Web App."*
- **Review code:**
  > *"Áp dụng `.ai/workflows/code-review.md` để rà soát toàn bộ các thay đổi vừa thực hiện trong `services/api` và `apps/web`."*
- **Kiểm tra chốt Phase:**
  > *"Thực hiện `.ai/workflows/release-check.md` và báo cáo kết quả chạy thực tế từng bước cho Phase 01."*
