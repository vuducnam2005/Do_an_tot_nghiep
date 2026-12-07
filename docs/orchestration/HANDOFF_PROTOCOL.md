# Quy trình giao việc và bàn giao

Ngày 2026-11-22. Mặc định giao bằng file prompt; Codex chưa có kết nối thực thi Claude Code/Antigravity.

## Trước khi giao

1. Đọc core context, Git state, rule lồng nhau và file liên quan. So snapshot với workspace để phát hiện brief lỗi thời.
2. Chốt mục tiêu nghiệp vụ, scope, dependency, dữ liệu được phép dùng, contract và trạng thái unavailable.
3. Định nghĩa owner theo đường dẫn, allowlist và file chung cần giữ nguyên. Không giao hai prompt cùng ghi một file.
4. Codex đối chiếu schema với consumer, ghi CONTRACT_REVIEWED. Người dùng chuyển prompt và xác nhận cơ chế/baseline, sau đó ghi ASSIGNED; không tự suy ra agent đã nhận việc.

## Mẫu bắt buộc A–N

Mỗi prompt phải có: A Metadata (id/agent/priority/deps/base/time/status), B Business Context, C Current System Context (files/rules/skills/workflow), D Objective, E In Scope, F Out of Scope, G Implementation Requirements, H Data & API Contract, I File Ownership, J Quality, K Testing, L Definition of Done, M Handover Format, N Prohibited Actions.

Brief trỏ file nguồn, không chép toàn repository. Contract thay đổi phải trở lại Codex review và cập nhật cả hai consumer/producer trước khi tiếp tục phần phụ thuộc. Không dùng mock không nhãn hoặc dữ liệu bịa cho demo thành công.

## Khi agent bàn giao

Trả báo cáo Markdown ở file handover riêng được chỉ định trong prompt, gồm:

- Task ID, base commit hoặc snapshot hash nếu chưa có commit, commit/hash đầu ra nếu được phép tạo, file list và diff có thể review.
- Mục tiêu đã đạt, behavior trước/sau, API/schema/error thay đổi; breaking changes phải ghi rõ.
- Lệnh chính xác, cwd, exit code, số test pass/fail/skip, thời điểm sau lần sửa cuối.
- Browser screenshot/log với đường dẫn và kích thước viewport khi liên quan; fixture/mock phải nêu rõ.
- Vấn đề còn tồn tại, giới hạn dữ liệu/khoa học, câu hỏi/blocker; không gửi API key hoặc raw dữ liệu nhạy cảm.

Codex đọc connected code và tái hiện lỗi gốc, không chỉ đọc diff hoặc tin lời Done. Kết luận APPROVED / APPROVED_WITH_NOTES / CHANGES_REQUESTED / BLOCKED phải kèm bằng chứng. USER_APPROVED mới cho phép chuyển sang INTEGRATED khi thao tác cụ thể đã được cho phép; CLOSED cần đủ DoD, integration và verification.

Nếu chưa có quyền đăng nhập/key/billing/deploy/push/merge: hoàn thiện patch và bằng chứng local trước, rồi ghi PENDING_USER_ACTION cho bước cụ thể. Không cản các phần độc lập đã được phép.
