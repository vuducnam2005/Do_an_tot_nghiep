---
name: retail-domain-analysis
description: >
  Phân tích nghiệp vụ kinh doanh bán lẻ cho dự án Retail Decision AI: xác định thực thể,
  luồng dữ liệu, định nghĩa doanh thu/đơn hàng/tồn kho/KPI, phân biệt yêu cầu đã xác nhận
  với giả định tạm thời và cập nhật tài liệu câu hỏi nghiệp vụ.
---

# Retail Domain Analysis

## 1. Khi nào được kích hoạt

Kích hoạt skill này khi có một trong các yêu cầu sau:
- Phân tích nghiệp vụ bán lẻ, mô hình hóa thực thể (cửa hàng, sản phẩm, đơn hàng, dòng đơn hàng, tồn kho, danh mục).
- Định nghĩa công thức KPI (doanh thu thuần, doanh thu gộp, AOV, số đơn hàng, tỷ suất lợi nhuận, vòng quay tồn kho).
- Kiểm tra tính nhất quán giữa dữ liệu đầu vào (`data/*.csv`, database schema) và báo cáo dashboard.
- Chuẩn bị tài liệu câu hỏi để xác nhận với giảng viên hướng dẫn hoặc chủ thể kinh doanh mẫu.

### Ví dụ kích hoạt
- *"Hãy phân tích dữ liệu demo_sales.csv và chuẩn hóa định nghĩa KPI doanh thu cho Phase 01."*
- *"Kiểm tra xem công thức tính Top 5 sản phẩm bán chạy hiện tại dựa trên giả định nào."*
- *"Cập nhật danh sách câu hỏi nghiệp vụ chưa xác nhận cho module bán hàng."*

## 2. Input cần thiết

- Mô tả yêu cầu hoặc bài toán nghiệp vụ cần phân tích.
- File dữ liệu hoặc schema liên quan (ví dụ `data/demo_sales.csv`, `services/api/app/schemas/`).
- Tài liệu hiện có: `docs/UNCONFIRMED_REQUIREMENTS.md`, `docs/ARCHITECTURE.md`, `AGENTS.md`.

## 3. Các bước xử lý

1. **Đọc tài liệu nguồn:** Kiểm tra `docs/UNCONFIRMED_REQUIREMENTS.md` và `AGENTS.md` để biết các quy ước hiện tại.
2. **Xác định thực thể & thuộc tính:** Liệt kê thực thể cốt lõi (`Order`, `OrderLine`, `Product`, `Category`, `Store/Channel`, `Customer`) và kiểu dữ liệu tương ứng.
3. **Phân tích luồng dữ liệu & công thức:**
   - Tách bạch rõ công thức áp dụng cho `DEMO_SYNTHETIC_DATA` và công thức cần doanh nghiệp phê duyệt.
   - Kiểm tra edge cases nghiệp vụ: đơn hủy/trả hàng, giảm giá/VAT, đơn hàng nhiều dòng, sản phẩm trùng SKU hoặc đổi giá theo thời gian.
4. **Phân loại mức độ xác nhận:**
   - `CONFIRMED`: Đã có nguồn xác thực rõ ràng từ đặc tả dự án hoặc stakeholder.
   - `DEMO_CONVENTION`: Quy ước tạm dùng cho dữ liệu mẫu Phase 01.
   - `UNCONFIRMED_ASSUMPTION`: Giả định chưa được xác nhận, cần đưa vào danh sách hỏi lại.
5. **Cập nhật tài liệu:** Ghi phát hiện và câu hỏi mở vào `docs/UNCONFIRMED_REQUIREMENTS.md`.

## 4. Quy tắc bắt buộc

- **Phân biệt 3 loại dữ liệu:** dữ liệu thực tế đã xác nhận, dữ liệu giả lập (`DEMO_SYNTHETIC_DATA`), và kết quả dự báo AI.
- Mọi công thức KPI chưa được phê duyệt chính thức đều phải gắn trạng thái giả định hoặc quy ước demo.
- Không gọi các phép cộng/trừ/tổng hợp mô tả là "Trí tuệ nhân tạo (AI)".
- Tuân thủ đúng ngôn ngữ tiếng Việt và đơn vị tiền tệ chuẩn của ngữ cảnh bài toán (VND).

## 5. Output mong đợi

- Bản tóm tắt thực thể, luồng dữ liệu và công thức tính rõ ràng (kèm edge cases).
- Danh sách phân loại: Yêu cầu đã xác nhận vs. Quy ước demo vs. Giả định cần hỏi lại.
- File `docs/UNCONFIRMED_REQUIREMENTS.md` được cập nhật đầy đủ nếu phát sinh giả định mới.

## 6. Checklist nghiệm thu

- [ ] Đã phân biệt rõ `DEMO_SYNTHETIC_DATA` với nghiệp vụ thực tế.
- [ ] Công thức KPI có đơn vị tính và điều kiện biên (đơn hủy, giảm giá, chia 0).
- [ ] Mọi giả định mới đều được ghi vào `docs/UNCONFIRMED_REQUIREMENTS.md`.
- [ ] Không gán nhãn thống kê cơ bản là AI.

## 7. Những hành động không được thực hiện

- Không tự bịa số liệu kinh doanh hoặc khẳng định giả định là quy định chính thức của doanh nghiệp.
- Không tự ý thay đổi công thức API đang chạy khi chưa đối chiếu với Frontend và test hiện có.
- Không xóa các câu hỏi mở cũ nếu chưa có bằng chứng đã được giải đáp.
