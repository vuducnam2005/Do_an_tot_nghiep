# Index câu hỏi cần xác nhận

Ngày 2026-11-22. Nguồn chuẩn duy nhất cho câu hỏi nghiệp vụ là [docs/UNCONFIRMED_REQUIREMENTS.md](../UNCONFIRMED_REQUIREMENTS.md); không sao chép toàn bộ danh sách sang đây.

| Nhóm | Cần quyết định | Điều bị chặn |
|---|---|---|
| Nguồn dữ liệu | Nguồn doanh nghiệp ẩn danh hoặc bộ nghiên cứu có giấy phép; quyền sử dụng/xuất context AI | Tuyên bố kết quả có ý nghĩa doanh nghiệp |
| KPI | VAT, chiết khấu, hủy/hoàn, nhiều dòng cùng SKU, tiêu chí top, precision ngoại tệ | Gọi tổng quantity×price là doanh thu thuần |
| Lịch | Ngày đóng cửa, zero-sales, mất dữ liệu, timezone giao dịch | Tự điền mọi ngày thiếu=0 |
| Dự báo | Tổng cửa hàng/SKU, target/horizon 7/14/30, cách sử dụng quyết định | Nghiệm thu bài toán nghiên cứu thành yêu cầu nghiệp vụ |
| ML release | Fixed/rolling origin, validation/test, metric undefined và interval coverage | Gắn cờ RELEASED đáng tin cậy |
| Decision Support | Có tồn kho, lead time, ràng buộc nhập hàng hay không | Đề xuất lượng nhập hàng cụ thể |
| Người dùng | Vai trò/quyền/phạm vi cửa hàng | Auth/RBAC theo danh sách vai trò tự suy diễn |
| Gemini | Dữ liệu được gửi, model/cost/rate limit/key/billing được phép | Gọi API trả phí/thật |
| Git điều phối | Baseline và ai đang ghi file | Chia worktree/parallel deployment an toàn |

Đây là câu hỏi đang mở, không yêu cầu người dùng trả lời tất cả để hoàn thành bootstrap. Hai prompt sửa lỗi đã có đủ bằng chứng, cần chốt baseline/ownership trước triển khai.
