# Handover DATA-20 — Tiếp nhận dữ liệu doanh nghiệp thật

- **Trạng thái:** `PENDING_USER_ACTION`
- **Đã hoàn thành:** M0 kiểm tra đầu vào
- **Chưa thực hiện:** preview/import/publish/train/browser acceptance M1–M6

Không tìm thấy tệp dữ liệu doanh nghiệp thật trong workspace hoặc thư mục đính kèm. Các tệp hiện có là nguồn tổng hợp, benchmark hoặc template; hệ thống vẫn giữ provenance `DEMO_SYNTHETIC_DATA`. Không có giao dịch, tồn kho, admin, Gold snapshot, model artifact hoặc pointer nào bị thay đổi.

Để tiếp tục, cần cung cấp tệp gốc Sales và nếu cần Products/Inventory, kèm xác nhận `REAL_DATA`, currency, source namespace, khoảng ngày và `provenance_confirmed_by`. Sau đó sẽ chạy preview trước và báo lại số dòng hợp lệ/lỗi, hash, scope, ngày thiếu và xung đột để người dùng xác nhận trước khi nhập.

- Sales CSV UTF-8: [template](../../../apps/web/public/templates/sales-import-template.csv).
- Danh mục sản phẩm CSV UTF-8: [template](../../../apps/web/public/templates/products-import-template.csv).
- Tồn kho CSV UTF-8: [template](../../../apps/web/public/templates/inventory-snapshot-template.csv).
- Đã hash 72 tệp data hiện hữu và đọc header template; không dùng dữ liệu trong template làm nguồn doanh nghiệp.
- Không chạy full gate/pytest/browser trong DATA-20 vì dừng M0 theo yêu cầu; không báo lại các test lịch sử là test mới. Không thay đổi API/UI/schema/KPI nên data dictionary và assumptions không cần sửa.

Chi tiết: [progress DATA-20](../progress/DATA-20.md), [M0 manifest](../evidence/DATA_20_INPUT_MANIFEST.json), [DATA_20_RESULTS](../evidence/DATA_20_RESULTS.json).

**Cập nhật phạm vi 2026-11-24:** Người dùng đã cho phép dùng cấu hình đăng nhập/khóa local để hoàn tất thiết lập. Việc này không tạo ra tệp doanh nghiệp còn thiếu. DATA-20 vẫn `PENDING_USER_ACTION` cho nhánh nhập dữ liệu thật; thiết lập và kiểm thử hệ thống hiện hữu tiến hành riêng, có bằng chứng tại `evidence/setup_20261124/`.
