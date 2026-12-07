# Hướng Dẫn Nhận Diện Thương Hiệu (Brand Guidelines) — Bán Lẻ Thông Minh

> Tài liệu chuẩn hóa thương hiệu hiển thị **Bán Lẻ Thông Minh** (hệ thống thiết kế **Retail Signal**, mã nội bộ dự án `retail-decision-ai`). Mọi token màu, typography và quy tắc thành phần dẫn chiếu trực tiếp từ [DESIGN.md](../DESIGN.md) và [docs/DESIGN_SYSTEM.md](DESIGN_SYSTEM.md). Xem bảng trình bày lịch sử tại [docs/brand/brand-sheet.html](brand/brand-sheet.html).

---

## 1. Nhận Diện Cốt Lõi

- **Tên sản phẩm hiển thị:** **Bán Lẻ Thông Minh** *(thay cho tên tạm Retail Decision AI trên giao diện người dùng cuối; giữ nguyên tên đề tài, tên DB, namespace, đường dẫn API và package IDs)*.
- **Slogan chính:** **“Hiểu dữ liệu. Vững quyết định.”**
  *(Slogan mang ý nghĩa định hướng thiết kế sản phẩm; không phải tuyên bố về độ chính xác AI hay hiệu quả kinh doanh đã kiểm chứng.)*
- **Ngành & tính chất:** Nền tảng phân tích dữ liệu và hỗ trợ ra quyết định kinh doanh bán lẻ (**Enterprise Retail Analytics Dashboard**).

---

## 2. Biểu Trưng (Logo — “Signal R Monogram”)

Biểu trưng được thiết kế nguyên gốc bằng vector SVG trên lưới `48×48`:
- **Trụ dọc trái (`Navy #102A43`):** đại diện cho sổ dữ liệu bán lẻ chuẩn hóa và độ ổn định nền tảng.
- **Vòng cung chữ R (`Cobalt #2457D6`):** nhịp tín hiệu dữ liệu và hành động phân tích.
- **Chân chéo (`Teal #0F766E`):** đường xu hướng tăng tiến dẫn tới quyết định.
- **Điểm Beacon (`Amber #F59E0B`):** tín hiệu cảnh báo/nhận biết điểm cần lưu ý.

*(Ghi chú: Bộ nhận diện vector được tạo mới nguyên gốc trong phạm vi dự án `BRAND-UI-07`; chưa thực hiện thủ tục đăng ký nhãn hiệu thương mại.)*

### Tài nguyên & Thành phần dùng chung
- **React component chuẩn:** `apps/web/src/components/brand/brand-logo.tsx` (dùng chung một hình học vector với toàn bộ file xuất).
- **SVG tĩnh:** `apps/web/public/brand/`:
  - `logo-mark.svg` — bản màu chuẩn trên nền sáng (`#FFFFFF`, `#F4F7FB`).
  - `logo-mark-dark.svg` — bản sáng trên nền tối (`#102A43` Navy).
  - `logo-mark-mono.svg` — bản đơn sắc (`#102A43`).
  - `logo-lockup.svg` — lockup ngang kèm wordmark và slogan `"Hiểu dữ liệu. Vững quyết định."`.
- **Icons / PNG:** `logo-mark-512.png` (512×512 nền trong suốt), `apple-icon-180.png` (180×180), `apps/web/src/app/icon.svg`, `apps/web/src/app/apple-icon.png`.

### Quy tắc sử dụng logo
- **Khoảng an toàn (Clear space):** tối thiểu `0.25×` chiều rộng mark ở mọi phía.
- **Kích thước tối thiểu:** `20px` cho mark đơn lẻ (`16px` chỉ cho tab favicon), `120px` cho lockup ngang.
- **Không vi phạm:** không kéo méo tỷ lệ; không nhồi slogan vào favicon hay sidebar nhỏ; không đặt bản mark tối lên nền Navy `#102A43`.

---

## 3. Giọng Điệu & Nội Dung Giao Diện (Voice & Copy Rules)

1. **Tiếng Việt chuẩn xác, rõ nghĩa vận hành:** dùng thuật ngữ nghiệp vụ trực tiếp (`Tổng doanh thu`, `Số đơn hàng`, `Kỳ phân tích`, `Nguồn dữ liệu`).
2. **Không hiển thị nhãn demo/giả lập trên UI:** không hiển thị chữ `demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, tên file nguồn thô (`data/demo_sales.csv`) hay tên phase triển khai trên màn hình người dùng, tooltip, ARIA label hoặc footer.
3. **Trung thực với giới hạn thực tế:** nêu rõ khi tính năng hoặc dữ liệu còn thiếu (ví dụ: *“Đăng nhập tài khoản chưa khả dụng”*, *“Chưa có dữ liệu tồn kho, giá vốn và thời gian giao hàng”*, *“Diễn giải AI chưa được xác minh”*); giữ nguyên provenance (`DEMO_SYNTHETIC_DATA`, `is_demo`) trong API metadata, hồ sơ kỹ thuật và câu trả lời khi người dùng hỏi trực tiếp về nguồn gốc dữ liệu.
