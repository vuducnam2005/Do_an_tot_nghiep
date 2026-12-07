# Workflow: Bug Fix (Sửa Lỗi Hệ Thống)

> Tài liệu quy trình chẩn đoán và sửa lỗi cho **Retail Decision AI**.

## Mục tiêu & Phạm vi
Tìm đúng nguyên nhân gốc (root cause), sửa triệt để tại điểm chung thay vì chắp vá, bổ sung regression test và xác minh không gây lỗi dây chuyền.

## Các bước thực hiện

1. **Tái hiện lỗi:** Xác định chính xác bước tái hiện, URL/endpoint, input và kết quả sai so với kỳ vọng.
2. **Thu thập log:** Đọc stack trace Backend (không để lộ ra client), log Next.js/build, lỗi console trình duyệt hoặc network response từ Playwright/terminal.
3. **Xác định root cause:** Kiểm tra tất cả caller của hàm/component liên quan trước khi sửa để tìm nguyên nhân gốc thực sự.
4. **Viết regression test khi phù hợp:** Tạo test case tái hiện đúng lỗi (`pytest` hoặc kiểm tra trình duyệt/E2E) và xác nhận test thất bại trước khi sửa.
5. **Sửa lỗi:** Sửa tại root cause với diff nhỏ nhất, giữ nguyên validation và error handling an toàn; không tắt rule lint hoặc skip test.
6. **Kiểm tra không ảnh hưởng chức năng khác:** Chạy lại toàn bộ `pytest`, `lint`, `typecheck`, `build` và kiểm tra trực tiếp luồng chính trên trình duyệt sau lần sửa cuối.
7. **Tổng kết:** Báo cáo nguyên nhân gốc, file đã sửa, lệnh kiểm tra đã chạy và kết quả thực tế.

## Điều kiện hoàn thành (Definition of Done)
- [ ] Lỗi gốc không còn tái hiện được theo kịch bản ban đầu.
- [ ] Có regression test (với bug logic/API) và toàn bộ test suite chạy xanh sau lần sửa cuối.
- [ ] Không phát sinh lỗi lint, typecheck, build hay console error mới.
