# Máy Trạng Thái Đơn Hàng, Thanh Toán, Giữ Kho & Hoàn Tiền

> Cập nhật `2026-12-15` theo mã nguồn `services/api/app/modules/commerce/`.

Ba trục trạng thái (`order_status`, `payment_status`, `fulfillment_status`) và trạng thái chuyển khoản thủ công (`commerce_bank_transfer_requests.status`) được tách rời tuyệt đối.

## 1. Đặt Hàng & Giữ Tồn Kho (`CommerceOrder` + `CommerceStockReservation`)

| Hình thức (`fulfillment_mode`) | Trạng thái khởi tạo (`order` / `payment` / `fulfillment`) | Giữ hàng (`StockBalance.reserved_quantity`) |
| --- | --- | --- |
| `PICKUP_IN_STOCK` / `DELIVERY` | `AWAITING_PAYMENT` / `UNPAID` / `AWAITING_CONFIRMATION` | Giữ **15 phút** ngay trong transaction tạo đơn (khóa dòng `SELECT FOR UPDATE` theo thứ tự tăng dần). |
| `TRANSFER_PICKUP` | `DRAFT_PREORDER` / `NOT_PAYABLE_YET` / `WAITING_STOCK_TRANSFER` | Không giữ hàng ngay; chờ đề xuất lịch hẹn và khách chấp nhận (`ACCEPTED`) mới chuyển sang `AWAITING_PAYMENT` / `UNPAID`. |
| `PREORDER_PICKUP` | `DRAFT_PREORDER` / `NOT_PAYABLE_YET` / `WAITING_PREORDER_SUPPLY` | Không giữ hàng ngay; chờ cửa hàng đề xuất lịch và khách chấp nhận. |

## 2. Chuyển Khoản Ngân Hàng Thủ Công (`BANK_TRANSFER_MANUAL`)

```mermaid
stateDiagram-v2
    [*] --> AWAITING_TRANSFER: Khởi tạo hướng dẫn (ảnh chụp người nhận cố định)
    AWAITING_TRANSFER --> CUSTOMER_REPORTED: Khách bấm "Tôi đã chuyển khoản" (payment_status=PENDING, không giữ kho vô hạn)
    AWAITING_TRANSFER --> EXPIRED: Quá hạn giữ hàng 15 phút (giải phóng reservation đúng 1 lần)
    CUSTOMER_REPORTED --> EXPIRED: Quá hạn giữ hàng 15 phút (giải phóng reservation đúng 1 lần)
    AWAITING_TRANSFER --> CANCELLED: Khách/nhân viên hủy trước thanh toán
    CUSTOMER_REPORTED --> CANCELLED: Khách hủy trước khi xác minh tiền
    AWAITING_TRANSFER --> VERIFIED_PAID: Nhân viên đối chiếu đúng số tiền & đơn còn AWAITING_PAYMENT
    CUSTOMER_REPORTED --> VERIFIED_PAID: Nhân viên đối chiếu đúng số tiền & đơn còn AWAITING_PAYMENT
    CUSTOMER_REPORTED --> REJECTED: Chưa thấy tiền / từ chối xác nhận (bắt buộc lý do)
    CUSTOMER_REPORTED --> RECONCILIATION_REQUIRED: Chuyển thiếu / thừa / hết hàng / đến sau hủy hoặc hết hạn
    EXPIRED --> RECONCILIATION_REQUIRED: Tiền đến muộn sau hết hạn (không tự mở đơn, không trừ kho)
    CANCELLED --> RECONCILIATION_REQUIRED: Tiền đến muộn sau hủy (không tự mở đơn, không trừ kho)
```

Quy tắc bất biến:
- Khách bấm `"Tôi đã chuyển khoản"` **tuyệt đối không** chuyển `payment_status = PAID`, không trừ kho, không cộng doanh thu và không kéo dài `reservation_expires_at`.
- Chỉ duy nhất nhân viên có quyền `commerce_payments:reconcile` trong đúng phạm vi chi nhánh mới được xác nhận sao kê.
- Mã giao dịch ngân hàng (`bank_transaction_ref`) có ràng buộc duy nhất không phân biệt hoa/thường và khoảng trắng (`uq_com_btr_ns_bank_tx_ref`).
- Khi xác nhận hợp lệ (`VERIFIED_PAID`), đơn chuyển `payment_status=PAID`, cộng cả `paid_amount_vnd` và `settled_amount_vnd` (phí cổng `0`), trừ kho qua `StockLedgerEntry` (`SALE_ISSUE` / `OPERATIONAL_SALE`), và ghi `central_audit_events` (`event_domain='APPROVAL'`).
- Không cho phép chuyển âm thầm đơn đang có `CommercePaymentAttempt` `PENDING` sang chuyển khoản thủ công (`409 ACTIVE_VNPAY_ATTEMPT_EXISTS`), và ngược lại không tạo giao dịch VNPAY mới khi đã có chuyển khoản thủ công đang chờ xác minh/đối soát/đã xác nhận (`409 BANK_TRANSFER_PENDING_VERIFICATION`).

## 3. Giao Nhận, Mã Nhận Hàng & Đồng Bộ Doanh Thu

- Khi `PICKUP_IN_STOCK` chuyển `READY_FOR_PICKUP`: sinh mã 8 ký tự dùng một lần; lưu HMAC để xác minh và bản mã hóa chỉ giải mã cho **chính khách hàng sở hữu đơn**. Nhân viên không bao giờ đọc được mã thô.
- Sai quá 5 lần khóa mã (`LOCKED`). Xác nhận thành công đúng 1 lần chuyển `COMPLETED`, phát sinh `CommerceOutboxEvent` đồng bộ sang `sales_orders` duy nhất 1 lần theo chi nhánh thực hiện (`fulfilling_location_id`).
- Giao thất bại (`DELIVERY_FAILED`) **không tự hoàn kho**; phải qua kiểm hàng QC (`review_return_qc`: `RESTOCK_SELLABLE` hoặc `QUARANTINE_DAMAGED`).

## 4. Hoàn Tiền Tách Kênh (`CommerceRefund`)

- Hoàn tiền yêu cầu quyền `commerce_refunds:approve`, xác thực lại mật khẩu/MFA (step-up), khóa dòng `SELECT FOR UPDATE`, kiểm trần số tiền thực nhận còn lại và `idempotency_key`.
- Kênh **`BANK_TRANSFER_MANUAL`**: Tuyệt đối không gọi API hoàn tiền VNPAY. Khởi tạo trạng thái `APPROVED_PENDING_MANUAL_PAYOUT`. Chỉ khi nhân viên xác nhận chứng từ chi hoàn (`POST /api/v1/commerce/admin/refunds/{id}/confirm-manual-payout` kèm `payout_reference` + step-up) mới chuyển `REFUNDED`, cộng `order.refunded_amount_vnd` và ghi kiểm toán (`event_domain='APPROVAL'`).
- Kênh **`VNPAY`**: Giữ nguyên `APPROVED_PENDING_PROVIDER` / `PROVIDER_PROCESSING` / `REFUNDED` / `REJECTED_BY_PROVIDER`.
