# Miền nghiệp vụ và quy ước đo lường

Audit 2026-11-22, HEAD `UNBORN`. Nguồn: [Data Dictionary](../DATA_DICTIONARY.md), [quy tắc Silver](../../services/api/app/data_pipeline/validation/rules.py), [schema analytics](../../services/api/app/modules/analytics/schemas.py), [câu hỏi nghiệp vụ gốc](../UNCONFIRMED_REQUIREMENTS.md).

`CONFIRMED` chỉ dùng cho quyết định người dùng đã nêu; `IMPLEMENTED` cho dữ liệu/code quan sát được, không đồng nghĩa doanh nghiệp phê duyệt. `PROPOSED` là thiết kế đề xuất; `UNCONFIRMED` là quy tắc chưa chốt; `NOT_AVAILABLE` là trường không tìm thấy trong nguồn hiện tại.

## Thực thể và trường

| Thực thể | Trường / trạng thái | Ý nghĩa thực tế |
|---|---|---|
| Product | `product_id`, `product_name`, `category`: IMPLEMENTED | Thuộc tính trên dòng CSV/Silver; chưa có bảng master sản phẩm |
| Product | `category_id`, product status: NOT_AVAILABLE | Không tự tạo schema từ danh sách tham khảo |
| Sales line | `order_id`, `order_date`, `quantity`, `unit_price`, `channel`: IMPLEMENTED | 8 cột nguồn cùng 3 thuộc tính sản phẩm; đơn giá tại giao dịch, chưa phải bảng giá master |
| Sales line chuẩn hóa | `transaction_id`, `currency`, `line_revenue`, batch/classification/source row: IMPLEMENTED | `transaction_id` có thể sinh từ batch + dòng; currency thiếu cột được mặc định VND theo quy ước demo |
| Order | mã và ngày: IMPLEMENTED; tổng suy ra: IMPLEMENTED | Không có bảng order riêng; hủy/hoàn có alias hỗ trợ, nguồn demo không có status |
| Inventory | tồn, biến động, kho, ngưỡng nhập, lead time: NOT_AVAILABLE | `quantity sold` không cung cấp lượng tồn |
| Analytics dataset | daily/product/category/summary: IMPLEMENTED | Gold Parquet có lineage; monthly report riêng chưa triển khai |
| Forecast | model/forecast id, cutoff, horizon, predictions, metrics: IMPLEMENTED | Schema + cache + API; chưa đạt kiểm định phương pháp, xem CURRENT_STATE |
| Người dùng / phân quyền | vai trò, quyền: UNCONFIRMED; auth: NOT_IMPLEMENTED | Nhóm quản lý/nhân viên chỉ là tham khảo |

## KPI đang triển khai — quy ước demo

| KPI | Công thức / điều kiện |
|---|---|
| Doanh thu dòng | `quantity × unit_price`, làm tròn nguyên bằng Decimal; chưa phải doanh thu thuần sau thuế/chiết khấu |
| Tổng doanh thu | Tổng `line_revenue` hợp lệ trong phạm vi lọc |
| Số đơn | `COUNT(DISTINCT order_id)` trong phạm vi lọc; với category là số đơn chứa danh mục đó |
| Sản lượng | Tổng quantity hợp lệ; không suy ra tồn kho |
| AOV | Doanh thu / số đơn, bằng 0 khi không có đơn, trả số nguyên theo implementation |
| Doanh thu theo ngày | Tổng theo ngày giao dịch; không tự diễn giải ngày bị thiếu là ngày doanh thu 0 |
| Top sản phẩm | Doanh thu giảm dần, rồi lượng bán, rồi tên; không gọi là xếp hạng lợi nhuận |

Silver cách ly hủy/hoàn và quantity âm, từ chối quantity 0; giá 0 được giữ kèm warning; trùng `(order_id, product_id)` bị cách ly. Đây là IMPLEMENTED + UNCONFIRMED về tính đúng cho dữ liệu doanh nghiệp. Ngoại tệ được giữ mã tiền tệ, không có FX. Làm tròn nguyên ngoại tệ có nguy cơ mất phần lẻ, cần chốt precision trước dữ liệu thực.

## Luồng nghiệp vụ hiện tại và khoảng trống

CSV → CLI batch Bronze/Silver/Gold → API phân tích → Web là luồng đã kiểm tra bằng test và runtime. ML benchmark có đường đọc CSV riêng, chưa bảo đảm cùng quy tắc làm sạch như Silver. Gemini mới có status, context builder, provider và test mock; chưa có endpoint hỏi đáp. Decision Support chưa triển khai.

Dự báo doanh thu toàn cửa hàng 7 ngày là bài toán đã được cài đặt theo hướng nghiên cứu, **chưa phải nhu cầu doanh nghiệp được khảo sát**. Chưa đủ dữ liệu tồn kho để tính số lượng nhập hàng. Các nhận xét về nguyên nhân giảm doanh thu cần thêm bằng chứng; không suy ra quan hệ nhân quả từ tương quan.
