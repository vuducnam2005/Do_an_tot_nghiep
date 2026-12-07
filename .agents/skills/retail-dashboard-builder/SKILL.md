---
name: retail-dashboard-builder
description: >
  Phát triển các màn hình và widget dashboard bán lẻ (KPI cards, biểu đồ Recharts,
  bảng Top sản phẩm) kết nối API FastAPI với đầy đủ trạng thái Loading, Empty, Error,
  định dạng VND và gắn nhãn dữ liệu giả lập rõ ràng.
---

# Retail Dashboard Builder

## 1. Khi nào được kích hoạt

Kích hoạt skill này khi:
- Xây dựng hoặc mở rộng trang `/dashboard` và các widget phân tích dữ liệu bán lẻ.
- Kết nối biểu đồ (Recharts), KPI overview, bảng tổng hợp với endpoint `/api/v1/dashboard/*`.
- Bổ sung định dạng tiền tệ VND, số lượng, ngày tháng hoặc xử lý trạng thái Loading / Empty / Error.

### Ví dụ kích hoạt
- *"Xây dựng trang /dashboard hiển thị KPI, biểu đồ doanh thu theo ngày và Top 5 sản phẩm."*
- *"Thêm xử lý lỗi rõ ràng khi FastAPI Backend chưa được bật."*
- *"Chuẩn hóa hàm format tiền tệ VND và định dạng ngày Việt Nam."*

## 2. Input cần thiết

- API contract từ `services/api` (`/api/v1/dashboard/summary`, `/api/v1/dashboard/revenue-trend`, v.v.).
- TypeScript types trong `apps/web/src/types/` và API client trong `apps/web/src/lib/api/`.
- Quy chuẩn giao diện trong `docs/DESIGN_SYSTEM.md`.

## 3. Các bước xử lý

1. **Xác nhận nguồn dữ liệu:** Kiểm tra endpoint và Pydantic response schema thực tế từ Backend trước khi viết UI.
2. **Tách biệt tầng dữ liệu & hiển thị:**
   - Đặt cấu hình `API_BASE_URL` và hàm `fetch` chuẩn hóa trong `apps/web/src/lib/api/`.
   - Đặt formatter tiền tệ VND, số nguyên, ngày trong `apps/web/src/lib/formatters/`.
3. **Thiết kế đủ 4 trạng thái cho mỗi khối dữ liệu:**
   - **Loading:** Skeleton khớp cấu trúc thẻ/biểu đồ/bảng để tránh layout shift.
   - **Success:** Hiển thị đúng số liệu từ API kèm badge nguồn (`Dữ liệu giả lập` / `DEMO_SYNTHETIC_DATA`) và khoảng thời gian dữ liệu.
   - **Empty:** Thông báo rõ khi không có bản ghi bán hàng phù hợp.
   - **Error:** Thông báo thân thiện tiếng Việt khi Backend không phản hồi hoặc trả lỗi, kèm nút **Thử lại** thực sự gọi lại API.
4. **Xây dựng trực quan hóa dữ liệu:**
   - Biểu đồ Recharts có tooltip định dạng VND, trục dễ đọc trên cả mobile và desktop, không chồng chữ.
   - Bảng Top sản phẩm căn phải các cột số (`tabular-nums`), hiển thị rõ thứ hạng, tên sản phẩm, số lượng bán và doanh thu.
5. **Kiểm tra lại với Browser & API tắt/bật:** Thử tắt Backend để xác nhận Error state hoạt động thật, bật Backend để xác nhận số liệu khớp API.

## 4. Quy tắc bắt buộc

- **Tuyệt đối không hardcode số liệu bán hàng giả trong UI component.**
- Gắn nhãn rõ `Dữ liệu giả lập` (`DEMO_SYNTHETIC_DATA`) khi nguồn dữ liệu là dữ liệu mẫu.
- Không viết suy luận kinh doanh bịa đặt (như *"doanh thu tăng mạnh nhờ chiến dịch X"*) nếu dữ liệu không chứng minh.
- Không lặp URL API rải rác trong nhiều component; gọi thông qua API client tập trung.

## 5. Output mong đợi

- Trang `/dashboard` và các component con trong `apps/web/src/components/dashboard/`.
- API client, types và formatters sạch sẽ, không chứa `any`.
- Giao diện dashboard hoạt động thông suốt với Backend thực tế.

## 6. Checklist nghiệm thu

- [ ] Mọi con số KPI, biểu đồ, bảng đều lấy từ Backend API.
- [ ] Có nhãn hiển thị nguồn dữ liệu (`Dữ liệu giả lập` / `DEMO_SYNTHETIC_DATA`) và trạng thái kết nối API.
- [ ] Có đầy đủ Loading skeleton, Empty state và Error state + nút thử lại hoạt động thật.
- [ ] Tiền tệ định dạng đúng VND (`₫` / `VND`, phân tách hàng nghìn chuẩn Việt Nam).
- [ ] Không còn lỗi TypeScript, ESLint hoặc console error khi render biểu đồ trên trình duyệt.

## 7. Những hành động không được thực hiện

- Không fallback ngầm sang mock JSON tĩnh trong Frontend khi API chết mà không báo lỗi cho người dùng.
- Không đặt logic cộng trừ/tổng hợp doanh thu phức tạp bên trong React component.
- Không thêm filter/dropdown chỉ để trang trí mà không gửi query hoặc lọc dữ liệu thật.
