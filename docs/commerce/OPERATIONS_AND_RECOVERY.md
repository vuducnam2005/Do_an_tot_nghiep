# Vận Hành, Sao Lưu, Khôi Phục & Hoàn Tác (Commerce Platform)

> Cập nhật `2026-12-15`.

## 1. Quy Trình Xử Lý Hằng Ngày Cho Chuyển Khoản Thủ Công

1. Nhân viên có quyền `commerce_payments:reconcile` mở **Quản lý website → Thanh toán & Hoàn tiền** (tab mở riêng từ sidebar `Quản lý website`).
2. Kiểm tra bộ lọc **Khách đã báo chuyển** (`CUSTOMER_REPORTED`).
3. Đối chiếu trực tiếp sao kê ngân hàng MB (`023620059999` — `VU DUC NAM`) theo **số tiền chính xác** và **mã nội dung đơn hàng (`ONL-...`)**.
4. Nhấn **Xác minh sao kê**:
   - Đúng số tiền & đơn còn hiệu lực → nhập mã giao dịch ngân hàng (`bank_transaction_ref`) và số tiền thực nhận → chọn **Đã nhận tiền trên sao kê**.
   - Thiếu/thừa/sai nội dung/đến sau hủy hoặc hết hạn → chọn **Đánh dấu cần đối soát thêm** (hoặc hệ thống tự chuyển ngoại lệ đối soát nếu số tiền lệch hoặc đơn đã hủy/hết hạn).
   - Chưa thấy giao dịch → chọn **Chưa thấy tiền / Từ chối xác nhận** kèm lý do.
5. Hoàn tiền cho đơn chuyển khoản thủ công: duyệt tại mục **Hoàn tiền** (sinh `APPROVED_PENDING_MANUAL_PAYOUT`), chuyển trả thực tế qua ngân hàng, sau đó bấm **Xác nhận đã chuyển hoàn** kèm mã chứng từ chi hoàn (`payout_reference`) và xác thực mật khẩu/MFA.

## 2. Sao Lưu & Diễn Tập Khôi Phục Đã Kiểm Chứng

- Diễn tập khôi phục cô lập (task `bk_20261215T092524Z_4e64bc`):
  - Phân vùng nhạy cảm (`storefront_customer_accounts`, `storefront_customer_sessions`, `commerce_pickup_tokens`) được loại khỏi bản JSON thô và mã hóa CTR-HMAC-SHA256.
  - `tables_verified: 238`, `total_rows_expected: 12`, `total_rows_restored: 12`, `mismatched_tables: []`, `commerce_media_count: 1`, `cskh_attachments_count: 1`, `gold_duckdb_verified: true`, `model_checksums_verified: true`, `canonical_db_untouched: true`.
- Sao lưu trước migration trên `server-pc` luôn lưu vào `D:\RetailBackups\` bằng `pg_dump -Fc` kèm kiểm tra `pg_restore --list`.

## 3. Quy Trình Hoàn Tác (Rollback) Trên `server-pc`

1. Giữ nguyên ảnh Docker phiên bản trước (`retail-api:20261215-525af821`, `retail-web:20261215-fa88f6a4`) để quay lui nhanh chỉ trong vài giây.
2. Để hoàn tác mã nguồn `api`/`web` về bản cũ:
   ```powershell
   docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
     -f D:\RetailReleases\20261215-fa88f6a4\retail-decision-ai-source\infra\compose.deploy.yml `
     -f D:\RetailReleases\20261215-fa88f6a4\retail-decision-ai-source\infra\compose.release.override.yml `
     up -d --no-deps api web
   ```
3. Migration `20261219_0051` và `20261219_0052` là **chỉ bổ sung (additive)**, không xóa hay sửa bảng `sales_orders`/`products`. Nếu bắt buộc phải hoàn tác schema về `20261217_0049`, dừng `api`, khôi phục từ bản dump `D:\RetailBackups\retail_decision_ai_pre_0052_*.dump` vào DB sau khi đã sao lưu trạng thái hiện tại.
4. Tuyệt đối không dừng hoặc sửa `tp-9router`, `retail_ai_named_cloudflared`, `retail_ai_cloudflared`, `retail_ai_postgres`, hay các volume dữ liệu.
