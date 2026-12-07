# Thứ tự kiểm thử mới: VERIFY-45 → QA-46A → QA-46B

> Ngày2026-11-28. **PROMPT_READY_NOT_EXECUTED.** Người dùng xác nhận chưa chạy hai prompt QA-46A/B và yêu cầu một đợt kiểm tổng thể trước. Lượt này chỉ soạn/kiểm tài liệu, không chạy kiểm thử ứng dụng.

## Gửi prompt nào trước?

| Thứ tự | Prompt | Mục tiêu | Đầu ra / điểm dừng |
|---|---|---|---|
| **1 — Chạy trước** | [VERIFY-45](prompts/VERIFY-45-MASTER-before-QA46.md) | Kiểm chứng kết quả cả45 task: source/contracts, suite mới, dữ liệu/logic/permissions, tích hợp/ML/AI/ops/Mobile và functional journeys | Report, ma trận45/206/D20, findings, evidence, `QA46_HANDOFF.md`; chưa sửa app, chưa tự chạy hai prompt sau |
| **2 — Chạy sau** | [QA-46A](prompts/QA-46A-antigravity-full-system-audit.md) | Điều khiển browser Antigravity, đi sâu từng route/tab/control và quan sát UI/charts/hover/motion/CRUD | Kế thừa V45 findings, bổ sung audit trực tiếp và brief sửa; vẫn chưa sửa ứng dụng |
| **3 — Cuối cùng** | [QA-46B](prompts/QA-46B-fix-and-visual-polish.md) | Sửa chức năng/logic/giao diện theo hồ sơ giai đoạn audit rồi kiểm lại | Before–after, issue resolutions, retest và final report; phần chưa kiểm/blocked phải nói rõ |

Để bắt đầu, mở file VERIFY-45 và gửi nguyên nội dung cho coding agent có workspace. Chưa cần gửi QA-46A/B. Có thể dùng [master QA-46 hai giai đoạn](prompts/QA-46-MASTER-two-phase-browser-and-visual-quality.md) ở bước2, mặc định phase1, nhưng nó không thay nhiệm vụ VERIFY-45 mới.

## Khác biệt giữa đợt tổng kiểm và audit UI

VERIFY-45 yêu cầu thực thi kiểm chứng xuyên toàn bộ chức năng, không chỉ xem danh mục có tên hoặc đọc reports READY. Nó có browser journeys để xác nhận hệ thống nối được end-to-end, nhưng không tuyên bố đã click mọi control và nhận xét thẩm mỹ mọi trang.

QA-46A dành thời gian cho inventory từng control/state, thử mọi loại nút/form/CRUD, nhìn từng trang/overlay trên nhiều viewport, chart/tooltip/hover/motion. Hai đợt có thể dùng chung fixture và issue references; không dùng kết quả tổng kiểm để bỏ qua browser/visual audit.

Các provider ngoại, driver/hạ tầng, remote CI và native device chưa đủ điều kiện phải được tách local/code/simulated/live/not-run rõ, không báo full production PASS. Thiếu dữ liệu doanh nghiệp thật không chặn kiểm local trên data tổng hợp đúng provenance.

## Các hồ sơ khi thực sự chạy

- VERIFY-45: `docs/qa/VERIFY-45/<RUN_ID>/` và pointer `docs/qa/VERIFY-45/LATEST_RUN.json`.
- QA-46A/B: `docs/qa/QA-46/<RUN_ID>/` và pointer riêng. Không tạo run QA46 rỗng để giả hai prompt đã được chạy.
- Đầu vào chuyển tiếp: `FINAL_VERIFICATION_REPORT.md`, `FINDINGS.json`, matrices, golden expectations, mutation ledger và `QA46_HANDOFF.md` từ VERIFY-45; QA46 giữ `origin_issue_refs` khi hợp nhất lỗi.

## Bảo vệ và kiểm tài liệu

Người dùng đã cấp quyền CRUD test nội bộ; prompt không yêu cầu xin lại từng nút. Vẫn dùng test scope/recovery, không reset admin gốc, không lộ credential, không tác động bên ngoài thật khi chưa có sandbox/ủy quyền. Giữ Web3000/API8000 và **tuyệt đối không stop/kill/restart/reconfigure9router20128**.

Catalog hiện ghi01–45 đều có `READY_FOR_REVIEW` theo phạm vi; đó là lý do đợt VERIFY-45 cần kiểm lại chứ không là kết quả mới của lượt này. [Validation của prompt](evidence/verify45_prompt_design/PROMPT_VALIDATION.json) chỉ kiểm cấu trúc/liên kết/phủ45 task, không là test ứng dụng PASS.
