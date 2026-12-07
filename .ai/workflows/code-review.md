# Workflow: Code Review (Rà Soát Chất Lượng Mã Nguồn)

> Tài liệu quy trình review thay đổi mã nguồn trước khi hoàn tất nhiệm vụ hoặc merge.

## Mục tiêu & Phạm vi
Phát hiện sớm lỗi logic, lỗ hổng bảo mật, điểm nghẽn hiệu năng, breaking changes và code dư thừa trước khi xác nhận hoàn thành.

## Các bước thực hiện

1. **Kiểm tra diff:** Xem `git status` và `git diff` để nắm toàn bộ file thay đổi; phát hiện code chết, import thừa, `console.log` hoặc file nhạy cảm (`.env`, credentials, artifacts).
2. **Kiểm tra logic:** Đối chiếu nhánh điều kiện, xử lý edge cases (dữ liệu rỗng, chia cho 0, sai định dạng ngày/số, lỗi mạng) và quy tắc nghiệp vụ/demo.
3. **Kiểm tra bảo mật:** Đảm bảo không leak secret sang client, không trả stack trace ở API, không dùng `dangerouslySetInnerHTML`, có validation đầu vào ở Pydantic/API boundary.
4. **Kiểm tra performance:** Rà soát re-render không cần thiết, client bundle size (lạm dụng `'use client'`), N+1 hoặc đọc file lặp lại quá mức.
5. **Kiểm tra breaking changes:** Xác minh API contract `/api/v1/...`, TypeScript types và routes không làm hỏng consumer hiện có.
6. **Kiểm tra test coverage phù hợp:** Đảm bảo logic mới hoặc bug fix có `pytest` tương ứng, không có test bị skip hoặc hạ chuẩn.
7. **Báo cáo lỗi theo mức độ ưu tiên:** Phân loại rõ `Critical / High / Medium / Low`, nêu cụ thể file, dòng và hướng khắc phục ngắn gọn.

## Điều kiện hoàn thành (Definition of Done)
- [ ] Mọi vấn đề mức `Critical` và `High` đã được khắc phục hoặc ghi blocker rõ ràng.
- [ ] Không còn code chết, `any` tùy tiện hoặc lỗi bảo mật/lộ secret trong diff.
- [ ] Kết quả review bám sát file và output thực tế đã đọc, không suy đoán.
