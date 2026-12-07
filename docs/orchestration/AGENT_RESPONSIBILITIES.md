# Trách nhiệm, ownership và chiến lược Git

Ngày 2026-11-22, HEAD `UNBORN`. Đây là phân công đề xuất để người dùng chuyển prompt, không khẳng định có kết nối tới hai sản phẩm bên ngoài.

| Hoạt động | Codex | Claude Code | Antigravity | Người dùng |
|---|---|---|---|---|
| Nghiệp vụ, scope, kiến trúc | Phân tích/đề xuất | Đối chiếu khả thi | Đối chiếu UX | Xác nhận quyết định |
| Contract/schema/error | Chủ trì review | Đề xuất/cài đặt Backend | Kiểm tra consumer | Duyệt thay đổi đáng kể |
| Backend/data/ML | Review + kiểm chứng | Triển khai theo brief | Đọc contract | Duyệt tích hợp |
| Web/visual/accessibility | Review + integration | Đọc consumer khi cần | Triển khai theo brief | Nghiệm thu UX |
| Test và bằng chứng | Chạy lại/đánh giá độc lập | Test phần mình | Test phần mình | Nhận giới hạn đã nêu |
| Git/push/merge/release | Chuẩn bị kết quả review | Không tự push/merge | Không tự push/merge | Phê duyệt riêng |

Việc chọn Claude cho Backend/ML và Antigravity cho UI là phân công theo phạm vi, không phải khẳng định năng lực độc quyền hay benchmark hai agent. Có thể điều chỉnh theo công cụ người dùng thực sự dùng.

## Ownership đợt đầu

BE-01 và FE-01 có allowlist riêng trong prompt. File chung (AGENTS, package/dependencies, API schemas, `.env*`, root status/ADR, orchestration core) do Codex điều phối; agent không tự sửa. Mọi thay đổi ngoài allowlist phải báo yêu cầu mở scope, không âm thầm sửa cho tiện.

## Git an toàn với trạng thái thực tế

1. `git status --short`, `git ls-files`, `git diff`/`--cached`; do chưa có commit, diff không bao gồm các file untracked. Đọc và lưu diff/file list trước khi làm.
2. Người dùng kiểm tra file nhạy cảm và artifact; `.gitignore` chưa loại `data/models/`. Không `git add .` hàng loạt, không commit model/.env/venv/log/build.
3. Chỉ khi được yêu cầu: tạo baseline commit đã review, sau đó mới tạo branch/worktree từ commit đó. Đề xuất tên `codex/be-01-forecast-api`, `codex/fe-01-dashboard-currency`; **chưa tạo** trong audit.
4. Nếu chưa có baseline: dùng bản sao workspace được kiểm tra đầy đủ hoặc làm tuần tự trong cùng checkout. Parallel trong cùng checkout chỉ khi đã chốt snapshot, không có người thứ ba ghi file và ownership không giao nhau; cần tránh rebuild `.next` cùng lúc.
5. Không reset/clean/xóa dữ liệu hay checkout ghi đè file người dùng; không tự merge/push. Mọi tích hợp đối chiếu đúng base và thay đổi được giao.

Phiên bootstrap có tác vụ khác ghi file cùng lúc; cần kết thúc hoặc thống nhất ownership với tác vụ đó trước khi triển khai tiếp. Không đoán danh tính tác vụ qua timestamp.
