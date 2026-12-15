# Ma Trận Phân Quyền Thương Mại Điện Tử & CSKH

> Cập nhật `2026-12-15` theo `services/api/app/modules/auth/schemas.py`, `commerce/admin_router.py`, `commerce/public_router.py` và `cskh/`.

Nguyên tắc: quyền tối thiểu, từ chối mặc định phía Backend theo danh tính, phạm vi chi nhánh (`UserLocationScope`) và chủ sở hữu tài nguyên. Không dùng `source_namespace` thay thế kiểm tra quyền chi nhánh.

| Hành động / Endpoint | Khách vãng lai | Khách đăng nhập (`customer`) | `branch_staff` (theo chi nhánh) | `branch_manager` (theo chi nhánh) | `manager` / `admin` (toàn chuỗi) |
| --- | :---: | :---: | :---: | :---: | :---: |
| Xem danh mục, chi nhánh, phương thức thanh toán, ảnh QR tĩnh MB | Có | Có | — | — | — |
| Quản lý giỏ hàng, địa chỉ, tạo đơn, báo đã chuyển khoản (đơn **của chính mình**) | Không (401) | Có (IDOR → 404) | Không (401) | Không (401) | Không (401) |
| Xem mã nhận hàng 8 ký tự dạng rõ | Không | Chỉ đơn của mình | Không (`null`) | Không (`null`) | Không (`null`) |
| Mở `/website-admin` (`website_admin:view`) | Không | Không (401) | Có | Có | Có |
| Sửa hồ sơ sản phẩm online / upload ảnh / CMS (`website_admin:manage_chain`) | Không | Không | Không (403) | Không (403) | Có |
| Bật/tắt cấu hình & niêm yết chi nhánh (`website_admin:manage_branch`) | Không | Không | Không (403) | Chỉ chi nhánh mình (ngoài → 403) | Có |
| Xem đơn & thực hiện giao nhận / xác minh mã pickup / kiểm hàng QC (`commerce_orders:view` / `fulfill`) | Không | Không | Chỉ chi nhánh mình | Chỉ chi nhánh mình | Toàn chuỗi |
| Xem hàng đợi & xác minh chuyển khoản ngân hàng (`commerce_payments:reconcile`) | Không | Không (401/403) | Không (403) | Chỉ chi nhánh mình (ngoài → 403) | Toàn chuỗi |
| Xử lý ngoại lệ đối soát / QueryDr VNPAY (`commerce_payments:reconcile`) | Không | Không | Không (403) | Chỉ chi nhánh mình | Toàn chuỗi |
| Duyệt hoàn tiền & xác nhận chứng từ chi hoàn thủ công (`commerce_refunds:approve` + step-up) | Không | Không | Không (403) | Không (403) | Có |
| Tạo ticket CSKH, nhắn tin công khai (ticket của mình) | Không (401) | Có (IDOR → 404) | — | — | — |
| Xem & viết ghi chú nội bộ CSKH (`STAFF_INTERNAL_NOTE`) | Không | Tuyệt đối không | Chỉ chi nhánh mình | Chỉ chi nhánh mình | Toàn chuỗi |
| Quyền CSKH toàn chuỗi (`cskh:manage_all`) | Không | Không | Không | Không | Có (tách khỏi chat riêng nội bộ `messaging`) |
| Ẩn / khôi phục đánh giá sản phẩm (`website_admin:manage_chain`) | Không | Không | Không (403) | Chỉ trả lời / gắn cờ | Có |
