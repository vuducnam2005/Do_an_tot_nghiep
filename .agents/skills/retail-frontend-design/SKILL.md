---
name: retail-frontend-design
description: >
  Thiết kế giao diện và hệ thống design tokens cho Retail Decision AI theo chuẩn
  Professional Retail Analytics Platform / Enterprise SaaS Dashboard bằng tiếng Việt,
  đảm bảo tương phản, accessibility, responsive và tính nhất quán.
---

# Retail Frontend Design

## 1. Khi nào được kích hoạt

Kích hoạt skill này khi:
- Thiết kế hoặc cập nhật `docs/DESIGN_SYSTEM.md`.
- Xây dựng mới hoặc chỉnh sửa App Shell (Sidebar, Header, Navigation, Status Badge).
- Tạo UI components dùng chung trong `apps/web/src/components/ui/` hoặc `components/layout/`.
- Rà soát màu sắc, typography, spacing, kích thước icon, độ tương phản và responsive trên desktop/tablet/mobile.

### Ví dụ kích hoạt
- *"Thiết kế lại sidebar và header cho dashboard quản trị bán lẻ."*
- *"Kiểm tra xem bảng top sản phẩm có bị vỡ layout trên màn hình mobile 375px không."*
- *"Chuẩn hóa token màu sắc và kích thước icon Lucide trong Design System."*

## 2. Input cần thiết

- `docs/DESIGN_SYSTEM.md` và `AGENTS.md`.
- Yêu cầu giao diện hoặc trang cần thiết kế.
- Các component hiện có trong `apps/web/src/components/`.

## 3. Các bước xử lý

1. **Đọc tài liệu nền tảng:** Đối chiếu `docs/DESIGN_SYSTEM.md` và `AGENTS.md` trước khi thêm màu, font hoặc kích thước mới.
2. **Tham khảo có chọn lọc:** Kết hợp hướng dẫn từ `frontend-design`, `ui-ux-pro-max` và `web-design-guidelines`, nhưng lọc bỏ các mẫu landing page quảng cáo không phù hợp SaaS dashboard.
3. **Định nghĩa phân cấp thị giác:**
   - Giao diện sáng sạch (`#F8FAFC` background, `#FFFFFF` surface card, `#E2E8F0` border), chữ tương phản cao (`#0F172A`, `#475569`), màu nhấn chính xanh dương/navy (`#1E40AF`) và màu cảnh báo demo (`#D97706`).
   - Sử dụng `tabular-nums` cho toàn bộ số liệu tiền tệ, số đơn hàng và phần trăm.
4. **Chuẩn hóa Icon & Trạng thái tương tác:**
   - Dùng `lucide-react` đồng bộ kích thước (`16px` trong nút/nav phụ, `20px` trong sidebar/card header).
   - Mọi nút/link tương tác đều có `cursor-pointer`, hover transition mượt và `focus-visible` ring rõ ràng.
5. **Kiểm tra Responsive & Accessibility:** Xác minh ở các ngưỡng `375px`, `768px`, `1024px`, `1440px`; đảm bảo semantic HTML (`nav`, `main`, `header`, `table`, `th`), `aria-label` và contrast đạt tối thiểu `4.5:1`.

## 4. Quy tắc bắt buộc

- Toàn bộ nhãn hiển thị cho người dùng cuối phải dùng **tiếng Việt đúng chính tả**.
- Không tạo nút bấm, dropdown hoặc bộ lọc giả không có hành vi thực tế.
- Không dùng gradient trang trí quá mức, không lặp nhiều card giống hệt nhau thiếu phân cấp.
- Chỉ dùng `'use client'` cho component thực sự cần tương tác trình duyệt hoặc state.

## 5. Output mong đợi

- `docs/DESIGN_SYSTEM.md` cập nhật (nếu thay đổi token/quy chuẩn).
- Component UI sạch sẽ trong `apps/web/src/components/` tuân thủ TypeScript strict và Tailwind CSS.
- Giao diện hoạt động ổn định, không tràn ngang (horizontal overflow) trên mobile/tablet/desktop.

## 6. Checklist nghiệm thu

- [ ] Màu sắc, font, spacing khớp `docs/DESIGN_SYSTEM.md`.
- [ ] Độ tương phản văn bản và trạng thái focus bàn phím rõ ràng.
- [ ] Icon đồng nhất kích thước và khoảng cách.
- [ ] Không có control giả hoặc chữ tiếng Anh sót lại ở giao diện người dùng (trừ mã định danh kỹ thuật như `DEMO_SYNTHETIC_DATA` khi có giải thích).
- [ ] Đã kiểm tra responsive ở `375px`, `768px`, `1280px`/`1440px`.

## 7. Những hành động không được thực hiện

- Không thiết kế theo phong cách landing page marketing (hero banner, nút CTA bán hàng).
- Không dùng `any`, inline style tùy tiện phá vỡ design tokens, hoặc emoji thay thế icon hệ thống.
- Không nhúng số liệu giả cứng vào giao diện dưới danh nghĩa dữ liệu thật.
