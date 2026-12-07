# Cách dùng bộ siêu prompt QA-46

> **Thứ tự mới theo người dùng — 2026-11-28:** Hai prompt QA-46A/B chưa chạy. Trước tiên gửi [VERIFY-45](prompts/VERIFY-45-MASTER-before-QA46.md) để kiểm tổng thể kết quả45 task; sau đó QA-46A rà browser/UI từng control và QA-46B sửa/retest. Xem [hướng dẫn ba đợt](VERIFY45_BEFORE_QA46_README.md). VERIFY-45 không tự kích hoạt QA46 và không được coi thay cho audit từng trang/nút.

> Ngày2026-11-27. **PROMPTS_READY_NOT_EXECUTED.** Bộ này dùng sau chuỗi45 prompt hoặc để audit phạm vi hiện có; không có kết quả test ứng dụng mới trong lượt viết tài liệu.

## Một prompt tổng, hai lần thực hiện tách rõ

- [Siêu prompt đầy đủ hai giai đoạn](prompts/QA-46-MASTER-two-phase-browser-and-visual-quality.md): copy toàn bộ gửi agent/Antigravity, mặc định chỉ chạy audit giai đoạn1.
- [Chỉ giai đoạn1 — điều khiển browser, kiểm thử và audit giao diện](prompts/QA-46A-antigravity-full-system-audit.md).
- [Chỉ giai đoạn2 — sửa theo findings rồi retest](prompts/QA-46B-fix-and-visual-polish.md).

Để tránh phase1 vừa kiểm vừa sửa mất dấu lỗi, master có `RUN_PHASE=1` mặc định và gate rõ: không patch ứng dụng cho đến lượt người dùng chọn phase2. Khi phase1 xong, gửi riêng PromptB; nó đọc đúng run audit qua `docs/qa/QA-46/LATEST_RUN.json`, xử lý từng issue và giữ evidence trước/sau.

## Những yêu cầu đã đưa vào prompt

1. Đội9 vai trò QA/UX/browser/business/data/AI/security/reliability có phân công thật; giới hạn concurrency theo môi trường, không giả subagent. Một owner cho một browser context, tách account/data/tenant context để tránh tranh nhau.
2. Dùng browser thật đang mở trong Antigravity theo tools thực có. Thiếu khả năng attach/control phải ghi NOT_RUN, không thay curl/headless khác rồi nói đã bấm trực tiếp Anti.
3. Inventory mọi route/tab/overlay và loại hành động; click/type/select/hover/scroll/drag/upload/download/print/confirm/cancel, thử đủ CRUD/transition, persistence và ca âm. Coverage có ID và mẫu số, không nhận “mọi tổ hợp trạng thái đã kiểm”.
4. Xem trực tiếp và lưu nhận xét UI từng page/state, bảng/form/chart, desktop/tablet/mobile/zoom, hover/focus/touch/animation/reduced-motion. Cosmetic/visual issues có acceptance và phải được đưa sang phase2.
5. Oracle số liệu độc lập, luồng từ nhập dữ liệu tới quyết định và từ mua/nhận tới bán/trả/chuyển kho/lợi nhuận; không chỉ kiểm các trang tách rời.
6. Đã cho phép CRUD dữ liệu để kiểm thử, không xin lại từng nút; dùng scope/bản ghi QA có journal/recovery, không phải phá dữ liệu gốc/admin để test nút. Tác động ngoài như gửi mail/charge/đơn mua thật vẫn cần sandbox/ủy quyền riêng.
7. Không dừng/kill/restart9router20128. Giữ Web3000/API8000; fault injection trong test context; không kill process theo tên hoặc cả tree rộng.
8. Không bịa PASS, screenshots, agent review, accuracy hoặc UI coverage. Giai đoạn1 có thể hoàn thành audit với lỗi; điều đó không là hệ thống PASS. Giai đoạn2 chỉ đóng issue sau browser retest/ảnh trước–sau và kiểm thử phù hợp.

## Đầu ra khi thực sự chạy

Mỗi run ở `docs/qa/QA-46/<RUN_ID>/`: route/control inventory, coverage, mutation ledger, golden expectations, findings JSON/Markdown, UI review/ảnh/clip, business-flow report, report phase1 và brief sửa. Phase2 bổ sung `remediation/` với fix plan, issue resolutions, retest matrix, before/after UI, test runs và final report.

Những đường dẫn này mô tả **đầu ra tương lai**. Lượt viết prompt không tạo run rỗng để giả đã audit. Không có report ứng dụng PASS nào được tạo trước lúc thao tác/test thật.

## Trạng thái tại lúc soạn

Catalog hiện ghi01–40 đã có handover `READY_FOR_REVIEW`,41–45 chưa chạy. Đây chỉ là quan sát hồ sơ, không phải tái nghiệm thu từng task. Bộ QA46 được chuẩn bị sẵn theo yêu cầu “nếu chạy xong45”; khi sử dụng, agent phải đọc lại trạng thái thực và ghi tính năng thiếu nếu còn.

## Kiểm tra tài liệu

Xem [validation](evidence/qa46_prompt_design/PROMPT_VALIDATION.json) để biết các tệp/lệnh/kiểm cấu trúc của lượt soạn. Chưa chạy QA, browser automation, CRUD hoặc suite pytest/lint/build. Trong lượt này công cụ subagent không khởi tạo được do model kế thừa không hỗ trợ; không có kết quả review agent thứ hai. Quy tắc đội agent trong prompt là yêu cầu cho lần thực hiện sau, không là lời khẳng định đội đã test.
