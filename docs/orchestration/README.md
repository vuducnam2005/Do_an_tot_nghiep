# Điều phối Retail Decision AI

Ngày audit: **2026-11-22, Asia/Saigon**. Repository: `D:/luufilecode/DoAnTotNghiep`, nhánh `main`, **HEAD = UNBORN** (chưa có commit). Đây là bộ tài liệu điều phối; không phải phê duyệt phát hành ứng dụng.

**Prompt cần gửi hiện tại:** [SALES-11 — Nhập và quản lý dữ liệu bán hàng](prompts/SALES-11-sales-import-and-management.md), **READY_FOR_HANDOFF**, một agent thực hiện M0–M6. Người dùng đã yêu cầu viết prompt sau khi Auth thật được xác minh; chưa triển khai Sales hoặc tự gán ASSIGNED/USER_APPROVED. Phạm vi: CSV preview/confirm, PostgreSQL orders/items/import history, xử lý nền bền, publish snapshot Gold an toàn, UI `/sales` và đối chiếu Dashboard. Web3000/API8000/PG5433, giữ admin/data/model hiện có. Auth đã đạt [LIVE_PG_VERIFIED](evidence/AUTH_QA_10_LIVE_ACCEPTANCE.md); trạng thái login503/PG skipped trong hồ sơ cũ là lịch sử.

> **Cập nhật triển khai:** Người dùng đã yêu cầu bắt tay code. Codex đã thực hiện BE-01/FE-01 local; xem [kế hoạch](EXECUTION_PLAN.md), [Backend handover](handovers/BE-01.md), [Frontend handover](handovers/FE-01.md). Hai prompt phía dưới lưu brief lịch sử, không cần gửi để làm lại phần đã sửa. Snapshot hiện tại là [BE_FE_01_SOURCE_SNAPSHOT](evidence/BE_FE_01_SOURCE_SNAPSHOT.json); snapshot audit vẫn giữ để đối chiếu.

**Prompt bổ sung mới nhất:** [BRAND-UI-07 — logo, slogan, trang login và thiết kế đồng bộ](prompts/BRAND-UI-07-brand-login-dashboard.md). Gửi toàn bộ cho **một** trong Claude Code hoặc Antigravity; làm assets/UI/tests và cập nhật M0–M6. Dùng DESIGN.md format/tokens từ [repo tham khảo](https://github.com/google-labs-code/design.md), không sao chép brand hoặc tạo auth giả. [DS-06](prompts/DS-06-evidence-based-decision-support.md) vẫn là brief nghiệp vụ đã chuẩn bị; làm tuần tự khi cùng chạm shared UI/docs, không tự hủy hoặc triển khai lại. [Tổng hợp tiến độ](PROGRESS_SUMMARY.md).

**Dùng revision 2 trong cùng file:** đã bỏ yêu cầu badge/CTA demo theo yêu cầu mới nhất; toàn UI dùng copy sản phẩm trung tính, nút “Mở không gian phân tích” và API/hành vi thật. Provenance nội bộ giữ đúng, Auth Backend chưa được giả thành đã xong. Người dùng chưa chạy brief UI cũ; không ghép lại các đoạn nhãn cũ.

## Bắt đầu phiên mới

1. Kiểm tra Git, các tác vụ đang ghi file và đối chiếu [snapshot ML-FE-02](evidence/ML_FE_02_SOURCE_SNAPSHOT.json) hoặc snapshot task mới nhất được bàn giao; source và docs phải đối chiếu theo mốc, không dùng snapshot audit cũ như trạng thái hiện tại.
2. Đọc [bối cảnh](PROJECT_CONTEXT.md), [trạng thái](CURRENT_STATE.md), [nguồn sự thật và xung đột](SOURCE_OF_TRUTH.md).
3. Chọn một việc ở [task board](TASK_BOARD.md); chỉ nạp domain, contract, skill và test liên quan.
4. Áp dụng [hướng dẫn vận hành](CODEX_OPERATOR_GUIDE.md), [bàn giao](HANDOFF_PROTOCOL.md), [nghiệm thu](INTEGRATION_CHECKLIST.md).

## Bản đồ tài liệu

| Nội dung | Tài liệu |
|---|---|
| Mục tiêu, kiến trúc, quyết định | [PROJECT_CONTEXT](PROJECT_CONTEXT.md), [ARCHITECTURE_DECISIONS](ARCHITECTURE_DECISIONS.md) |
| Nghiệp vụ và câu hỏi | [BUSINESS_DOMAIN](BUSINESS_DOMAIN.md), [UNCONFIRMED_REQUIREMENTS](UNCONFIRMED_REQUIREMENTS.md) |
| Mã nguồn và hợp đồng hiện tại | [SYSTEM_INVENTORY](SYSTEM_INVENTORY.md), [API_CONTRACTS](API_CONTRACTS.md) |
| Bằng chứng, kết quả và rủi ro | [CURRENT_STATE](CURRENT_STATE.md), [AUDIT_RESULTS](evidence/AUDIT_RESULTS.md) |
| Rules, skills, workflow | [RULES_AND_SKILLS_AUDIT](RULES_AND_SKILLS_AUDIT.md) |
| Lộ trình và trách nhiệm | [ROADMAP](ROADMAP.md), [TASK_BOARD](TASK_BOARD.md), [AGENT_RESPONSIBILITIES](AGENT_RESPONSIBILITIES.md) |

## Hai prompt đầu tiên

- [BE-01 — Claude Code: độ tin cậy API dự báo và test độc lập](prompts/claude/BE-01-forecast-api-reliability.md).
- [FE-01 — Antigravity: hiển thị đúng tiền tệ Dashboard](prompts/antigravity/FE-01-dashboard-currency.md).

Chưa gửi hoặc khởi chạy hai agent bên ngoài. Có thể thực hiện song song **sau khi có baseline được thống nhất và không còn người khác ghi cùng file**; xem file ownership trong prompt. Không dùng worktree từ một HEAD chưa tồn tại.

## Kết luận audit

Business Analytics chạy được trên dữ liệu giả lập. ML có code, artifact và UI hoạt động trên máy này, nhưng còn lỗi phương pháp đánh giá, lỗi nhánh không cache, lỗi làm lộ chi tiết validation và test phụ thuộc model cục bộ. Kết quả review: **CHANGES_REQUESTED** đối với nghiệm thu Phase 04; bootstrap tài liệu đã được thực hiện, quyết định tích hợp thuộc người dùng.
