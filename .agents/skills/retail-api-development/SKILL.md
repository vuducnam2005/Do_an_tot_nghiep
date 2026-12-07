---
name: retail-api-development
description: >
  Thiết kế và phát triển REST API bằng Python FastAPI + Pydantic theo kiến trúc
  Modular Monolith dưới tiền tố /api/v1, bảo đảm tương thích dùng chung cho cả
  Web App (Next.js) và Mobile App (React Native + Expo) trong tương lai.
---

# Retail API Development

## 1. Khi nào được kích hoạt

Kích hoạt skill này khi:
- Thiết kế hoặc cập nhật endpoint FastAPI (`/health`, `/api/v1/...`).
- Định nghĩa Pydantic request/response schemas hoặc error responses chuẩn.
- Tổ chức service layer, data loader và quy tắc tính toán trong `services/api/`.
- Viết hoặc mở rộng test `pytest` cho Backend.

### Ví dụ kích hoạt
- *"Thêm endpoint /api/v1/dashboard/revenue-trend trả chuỗi doanh thu theo ngày."*
- *"Kiểm tra xem API contract hiện tại có phụ thuộc trình duyệt hay tái sử dụng được cho Mobile không."*
- *"Viết pytest cho trường hợp file CSV rỗng hoặc dữ liệu không hợp lệ."*

## 2. Input cần thiết

- Yêu cầu nghiệp vụ hoặc API contract dự kiến.
- Mã nguồn hiện tại trong `services/api/` và dữ liệu mẫu trong `data/`.
- `docs/ARCHITECTURE.md`, `AGENTS.md`, `apps/web/src/lib/api/` (để kiểm tra tác động lên Web client).

## 3. Các bước xử lý

1. **Kiểm tra hợp đồng API & tác động:** Đọc endpoint/schema hiện tại và kiểm tra mọi consumer trong `apps/web/`.
2. **Thiết kế Schema Pydantic trước:**
   - Định nghĩa rõ kiểu dữ liệu, mô tả field, đơn vị (`VND`), và metadata nguồn (`data_mode`, `is_demo`, `source_name`, `date_range`).
   - Đảm bảo JSON response thuần túy, không phụ thuộc session cookie hay HTML của Web.
3. **Tách biệt Router – Service – Data Loader:**
   - Router chỉ lo routing, validation đầu vào, status code và trả schema.
   - Service thực hiện tổng hợp và xử lý nghiệp vụ thuần túy, dễ unit test.
   - Chuẩn hóa error handler để trả JSON error rõ ràng, không lộ stack trace hay đường dẫn hệ thống.
4. **Cài đặt Validation & Edge Cases:** Xử lý đầu vào thiếu cột, giá trị âm/không hợp lệ, tập dữ liệu rỗng, giới hạn query params (`limit`, v.v.).
5. **Viết `pytest` toàn diện:** Test happy path, công thức tính toán (doanh thu dòng = quantity × unit_price, đơn hàng duy nhất, tổng số lượng, top sản phẩm), edge case rỗng và lỗi dữ liệu.
6. **Cập nhật tài liệu / client:** Cập nhật `docs/ARCHITECTURE.md` (nếu đổi contract) và đồng bộ client TypeScript ở `apps/web/`.

## 4. Quy tắc bắt buộc

- **Python là ngôn ngữ Backend duy nhất.** Không tạo backend Node.js/NestJS/Express.
- Mọi API nghiệp vụ phải đặt dưới `/api/v1/...` (trừ `/health`).
- Không trả stack trace, đường dẫn nội bộ hoặc biến môi trường nhạy cảm ra response.
- Không tạo cơ chế xác thực giả (`fake JWT`, `bypass login`); nếu chưa có Auth, ghi rõ `NOT_IMPLEMENTED`.

## 5. Output mong đợi

- Endpoint FastAPI sạch sẽ, hiển thị đầy đủ schema trên `/docs` (OpenAPI).
- Service và Pydantic schemas dễ mở rộng sang PostgreSQL ở phase sau.
- Bộ test `pytest` chạy pass 100% sau lần sửa cuối cùng.

## 6. Checklist nghiệm thu

- [ ] Endpoint nằm dưới `/api/v1/...` (ngoại trừ `/health`).
- [ ] Request/Response có Pydantic schema chặt chẽ, không trả dict thô thiếu kiểu.
- [ ] API độc lập với Next.js, sẵn sàng cho Mobile App dùng chung.
- [ ] Error handling không rò rỉ stack trace hoặc secret.
- [ ] Đã chạy `pytest` và tất cả test case pass sau chỉnh sửa cuối.

## 7. Những hành động không được thực hiện

- Không thay đổi cấu trúc JSON đang dùng bởi Frontend mà không cập nhật Web client và test.
- Không trộn code xử lý HTTP với code đọc file/CSV trực tiếp trong route handler phức tạp.
- Không hardcode dữ liệu trả về thay cho tính toán từ nguồn dữ liệu.
