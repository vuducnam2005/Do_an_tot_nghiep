# Sổ Tay Quy Trình Sao Lưu & Khôi Phục Thử Cô Lập (`AUDIT-67`)

> Tài liệu hướng dẫn vận hành quy trình sao lưu đồng bộ (CSDL vận hành + lớp phân tích Gold + mô hình dự báo) và kiểm thử khôi phục trên môi trường tách biệt cho **Retail Decision AI**.

## 1. Nguyên tắc bất biến

1. **Không bao giờ đóng gói bí mật:** Tuyệt đối không sao chép `.env`, `.env.auth.local`, API key, token phiên đăng nhập đang sống, khóa riêng tư hoặc tệp phiên trình duyệt vào bất kỳ gói sao lưu hay hồ sơ kiểm chứng nào.
2. **Tách riêng và mã hóa phân vùng xác thực:** Dữ liệu người dùng và siêu dữ liệu phiên khi cần bảo toàn sẽ được tách sang tệp mã hóa xác thực riêng (`auth_partition.enc`), không lưu dạng văn bản thuần chung với gói xuất dữ liệu nghiệp vụ.
3. **Không khôi phục đè lên CSDL chính khi chưa kiểm thử:** Mọi thao tác xác minh khôi phục từ giao diện `/audit` hoặc API `/api/v1/audit/backups/{backup_id}/verify-restore` chỉ thực thi vào lược đồ PostgreSQL tạm cô lập và thư mục tạm, sau đó đối chiếu đủ số lượng bảng, số dòng từng bảng, chữ ký SHA-256 của Gold/Model và thu dọn sạch môi trường tạm.

## 2. Cấu trúc một gói sao lưu đồng bộ

Mỗi gói sao lưu được lưu dưới `data/backups/<source_namespace>/<bundle_code>/`:
- `manifest.json`: siêu dữ liệu nguồn, mốc thời gian UTC, số bảng, tổng số dòng, ID phiên chụp Gold đang hoạt động, ID mô hình dự báo đang chạy và mã băm SHA-256 tổng.
- `business_tables.json.gz`: ảnh chụp đồng nhất các bảng nghiệp vụ PostgreSQL đọc trong giao dịch `REPEATABLE READ`.
- `auth_partition.enc` *(tùy chọn theo chính sách)*: bản sao phân vùng xác thực được mã hóa xác thực CTR-HMAC-SHA256.
- `gold_snapshot/`: bản sao tệp Parquet Gold đang kích hoạt và `published_gold_manifest.json`.
- `model_snapshot/`: bản sao `active_model.json`, `active_scoped_suite.json` và tệp mô hình thuộc phạm vi nguồn.
- `SHA256SUMS.txt`: danh sách mã băm toàn vẹn mọi tệp trong gói.

## 3. Quy trình kiểm thử khôi phục định kỳ (`Restore Drill`)

1. Quản trị viên (`admin`) mở `/audit?tab=backups` -> chọn **Tạo gói sao lưu đồng bộ** -> kiểm tra trạng thái `Đã xác minh băm`.
2. Chọn **Chạy kiểm thử khôi phục cô lập**:
   - Hệ thống tạo lược đồ PostgreSQL cô lập `audit_restore_<hex>` trên `TEST_DATABASE_URL`, khởi tạo cấu trúc bảng qua Alembic/DDL chuẩn, nạp dữ liệu từ `business_tables.json.gz`, giải mã xác thực `auth_partition.enc` (nếu có) và giải nén Gold/Model ra thư mục tạm.
   - Hệ thống đối soát `100%` số bảng, số dòng từng bảng, truy vấn kiểm tra Gold trên DuckDB, và toàn bộ mã băm SHA-256.
   - Mọi kết quả PASS/FAIL được ghi vào nhật ký kiểm toán bất biến `central_audit_events`.
3. Nếu cần khôi phục khẩn cấp vào CSDL vận hành thật (thao tác thủ công ngoài hệ thống Web có xác nhận của quản trị hạ tầng):
   - Dừng các tiến trình ghi (`/scripts/dev.ps1`), giữ `9router` nếu dùng chung máy trạm.
   - Kiểm tra `SHA256SUMS.txt` và thử khôi phục cô lập trước khi chuyển luồng chính thức.
