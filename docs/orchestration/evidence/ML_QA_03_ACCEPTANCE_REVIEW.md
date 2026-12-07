# Review local ML-QA-03 trước khi giao AI-04

Ngày **2026-11-22, Asia/Saigon**. Branch `main`, HEAD `UNBORN`. Phạm vi: đọc bàn giao/source chịu tác động, chạy lại check toàn repository và probe độc lập R1–R3; không sửa application source, không thay dữ liệu/model.

**Kết luận:** R1–R3 đã được sửa trong phạm vi kiểm chứng dưới đây. Có thể tiếp tục MVP trợ lý phân tích trên dữ liệu giả lập bằng [AI-04](../prompts/AI-04-grounded-analytics-assistant.md). Không đồng nghĩa USER_APPROVED, tích hợp Git, nghiệm thu toàn Phase hoặc xác nhận độ chính xác kinh doanh.

| Kiểm chứng Codex thực chạy | Kết quả |
|---|---|
| Root `.\scripts\check.ps1` | Exit 0; 69 pytest passed, 2 warnings; 8 Node tests passed; lint, typecheck, build pass; 11 static pages |
| Quantile độc lập, residual 1..14, nominal .8 | Half-width 12, đúng order statistic thứ 12 |
| Parquet GBP / EXTERNAL_RESEARCH_DATA | Từ chối vì ML hiện chỉ hỗ trợ VND, không âm thầm đổi thành VND/demo |
| Parquet VND / EXTERNAL_RESEARCH_DATA | Giữ EXTERNAL_RESEARCH_DATA |
| Runtime missing_day_policy=TYPO | ValueError trước khi xử lý dữ liệu |
| Snapshot ML-QA-03, 120 file | 119 khớp; lệch duy nhất progress/ML-QA-03.md; không thấy lệch application source trong snapshot |

Probe chạy bằng Python trong venv Backend, fixture ở system temporary directory và tự dọn. Kết quả máy đọc được tại [AI_04_PRECHECK.json](AI_04_PRECHECK.json). Baseline chuẩn bị task mới tại [AI_04_BASELINE.json](AI_04_BASELINE.json), gồm 111 file code/test/config/docs liên quan và 26 hash dữ liệu/model. Docs điều phối tiếp tục được cập nhật sau baseline này.

Browser và thí nghiệm retraining **không được Codex chạy lại trong lượt review này**; các kết quả 26+15 browser checks, smoke và coverage 83,67% là bằng chứng agent ML-QA-03 bàn giao. Hai warnings pytest hiện có liên quan Starlette/anyio và nhận diện physical cores của loky; Node có warning module type khi chạy file TypeScript. Không đổi cấu hình để che các warnings này.

Model active vẫn legacy; artifact hiệu chỉnh ở tmp, chưa được promote. Nguồn dữ liệu thật/giấy phép, Git baseline có commit, phát hành atomic và nghiệm thu toàn hệ thống vẫn là các việc riêng chưa được review này đóng. Gemini hiện chỉ có status và scaffold; không có POST insights hoặc UI, không gọi Gemini thật trong review.

AI-04 bổ sung luồng ứng dụng và kiểm thử offline, không thay bước nghiên cứu dữ liệu thật. Chỉ khi được người dùng cho phép riêng mới cấu hình/gọi Gemini thật; không cần key để triển khai và kiểm thử bằng provider giả.
