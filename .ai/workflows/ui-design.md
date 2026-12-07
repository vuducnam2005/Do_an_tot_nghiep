# Workflow: UI Design (Thiết Kế & Kiểm Chứng Giao Diện)

> Tài liệu quy trình thiết kế, xây dựng và nghiệm thu UI/UX cho **Retail Decision AI**.

## Mục tiêu & Phạm vi
Bảo đảm giao diện thống nhất theo chuẩn Enterprise SaaS Dashboard tiếng Việt, đạt chuẩn accessibility, tương phản, responsive và không chứa nút/filter giả.

## Các bước thực hiện

1. **Xác định yêu cầu UI:** Làm rõ mục đích màn hình, đối tượng người dùng, dữ liệu thật/giả lập hiển thị và các trạng thái Loading / Empty / Error.
2. **Đọc design system:** Kiểm tra `docs/DESIGN_SYSTEM.md` và `AGENTS.md` để dùng đúng token màu, typography, spacing, border radius và kích thước icon Lucide.
3. **Dùng `frontend-design` và `ui-ux-pro-max` khi có:** Tham khảo nguyên tắc phân cấp thông tin, bảng/biểu đồ rõ ràng, tránh mẫu landing page quảng cáo hoặc trang trí dư thừa.
4. **Tạo hoặc chỉnh component:** Tái sử dụng primitive trong `apps/web/src/components/ui/` và layout chung; ưu tiên Server Component, chỉ dùng `'use client'` khi cần state/event/Recharts.
5. **Kiểm tra desktop / tablet / mobile:** Kiểm tra thực tế ở các kích thước chuẩn (`1440x900` hoặc `1280x800`, `768x1024`, `375x812`), đảm bảo không bị tràn ngang hay chồng chữ.
6. **Kiểm tra accessibility:** Xác minh keyboard navigation, `focus-visible`, tương phản màu (`>= 4.5:1`), `aria-label` cho nút chỉ có icon, semantic table/heading.
7. **Chụp screenshot:** Sử dụng `playwright-cli` để mở trình duyệt, kiểm tra console error và chụp ảnh màn hình đối chiếu trực quan (xóa ảnh tạm trước khi commit nếu không lưu tài liệu).
8. **Đánh giá kết quả:** Chạy `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build` và báo cáo trung thực kèm minh chứng trình duyệt.

## Điều kiện hoàn thành (Definition of Done)
- [ ] Tuân thủ `docs/DESIGN_SYSTEM.md` và toàn bộ văn bản người dùng bằng tiếng Việt chuẩn.
- [ ] Xử lý đủ Loading, Empty và Error state; không có filter/nút bấm giả.
- [ ] Đã kiểm chứng responsive + console error = 0 trên trình duyệt thật.
- [ ] `lint`, `typecheck`, `build` đều PASS sau lần chỉnh sửa cuối cùng.
