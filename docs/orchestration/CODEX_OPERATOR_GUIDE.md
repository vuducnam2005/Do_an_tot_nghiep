# Hướng dẫn làm việc với Codex điều phối

Ngày 2026-11-22. Đọc nhanh [README](README.md) và [CURRENT_STATE](CURRENT_STATE.md) trước.

## Phiên làm việc mới

Nêu mục tiêu nghiệp vụ hoặc Task ID. Codex kiểm tra `git rev-parse --show-toplevel`, branch, HEAD, status và thay đổi đang diễn ra, sau đó đối chiếu snapshot. HEAD hiện chưa tồn tại; không tự bịa hash và không coi diff trống là workspace sạch.

Context nạp theo tầng:

- **Core:** PROJECT_CONTEXT, CURRENT_STATE, SOURCE_OF_TRUTH, root AGENTS.
- **Domain:** BUSINESS_DOMAIN, Data Dictionary, câu hỏi chưa xác nhận.
- **Task:** brief, allowlist file, API_CONTRACTS, skills/workflow đúng nhiệm vụ và tests.
- **Review:** brief đã giao + diff/file list + command evidence + DoD. Không nạp toàn bộ skill/dataset mỗi lần.

## Cách dùng hai prompt

1. Kiểm tra các tác vụ khác đã ngừng ghi cùng file; review baseline và loại trừ secrets/artifacts trước khi tạo commit nếu muốn dùng Git worktree.
2. Mở [BE-01](prompts/claude/BE-01-forecast-api-reliability.md), gửi nguyên văn cho Claude Code đang mở đúng repository/bản sao baseline.
3. Mở [FE-01](prompts/antigravity/FE-01-dashboard-currency.md), gửi cho Antigravity đúng baseline. Có thể chạy song song vì ownership khác nhau; không chạy chung build `.next` đồng thời.
4. Agent phải đọc nguồn theo prompt và trả handover riêng. Đưa file báo cáo cùng patch/file list về Codex; nếu không có commit thì đưa snapshot/base hash và diff cho cả file untracked.
5. Codex review, tái chạy checks, đề xuất APPROVED hoặc CHANGES_REQUESTED. Người dùng quyết định tích hợp; không coi câu Done của agent là nghiệm thu.

Chưa có kết nối điều khiển Claude/Antigravity trong phiên này. Prompt file là cơ chế bàn giao; không có lệnh agent ngoài nào đã được khởi chạy. Subagent nội bộ cũng không chạy được do lỗi model tool, không liên quan khả năng của hai sản phẩm bên ngoài.

## Giới hạn quyền

Local audit/docs/fix đã giao có thể làm theo scope. Đăng nhập/key thật/quyền truy cập/remote/push/merge/xóa dữ liệu/migration rủi ro/billing/hooks quyền cao/production/global config cần phê duyệt riêng. Hoàn thiện kết quả local có thể review trước khi xin quyền cho bước cuối. Không yêu cầu gửi secret vào báo cáo.

Ví dụ yêu cầu tiếp theo: “Giao BE-01 và FE-01 theo hai bản sao baseline đã thống nhất” hoặc “Review handover BE-01”. Không dùng “hoàn thiện toàn hệ thống” làm brief triển khai.
