# Máy Trạng Thái Đơn Hàng, Thanh Toán, Giữ Kho & Hoàn Tiền

> Cập nhật `2026-12-23` (ODOO-W2-02) theo mã nguồn `services/api/app/modules/commerce/`.

Ba trục trạng thái (`order_status`, `payment_status`, `fulfillment_status`) và trạng thái chuyển khoản thủ công (`commerce_bank_transfer_requests.status`) được tách rời tuyệt đối.

## 1. Đặt Hàng & Giữ Tồn Kho (`CommerceOrder` + `CommerceStockReservation`)

| Hình thức (`fulfillment_mode`) | Trạng thái khởi tạo (`order` / `payment` / `fulfillment`) | Giữ hàng (`StockBalance.reserved_quantity`) |
| --- | --- | --- |
| `PICKUP_IN_STOCK` / `DELIVERY` | `AWAITING_PAYMENT` / `UNPAID` / `AWAITING_CONFIRMATION` | Giữ **15 phút** ngay trong transaction tạo đơn (khóa dòng `SELECT FOR UPDATE` theo thứ tự tăng dần). |
| `TRANSFER_PICKUP` | `DRAFT_PREORDER` / `NOT_PAYABLE_YET` / `WAITING_STOCK_TRANSFER` | Khách đồng ý lịch (`ACCEPTED`) thì giữ hàng tại **nơi gửi** và chuyển sang `AWAITING_PAYMENT` / `UNPAID`. Xuất phiếu chuyển thì phần giữ kết thúc, nhận phiếu thì giữ lại tại cửa hàng nhận. |
| `PREORDER_PICKUP` | `DRAFT_PREORDER` / `NOT_PAYABLE_YET` / `WAITING_PREORDER_SUPPLY` | Khách đồng ý lịch thì mở thanh toán, chưa giữ gì. Đơn đã trả tiền được giữ hàng ngay khi hàng về cửa hàng nhận. |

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
- Khi xác nhận hợp lệ (`VERIFIED_PAID`), đơn chuyển `payment_status=PAID`, cộng cả `paid_amount_vnd` và `settled_amount_vnd` (phí cổng `0`). `PICKUP_IN_STOCK` và `DELIVERY` trừ kho ngay lúc này; `TRANSFER_PICKUP` và `PREORDER_PICKUP` trừ kho lúc bàn giao. Cả hai trừ qua `StockLedgerEntry` (`SALE_ISSUE` / `OPERATIONAL_SALE`), và ghi `central_audit_events` (`event_domain='APPROVAL'`).
- Không cho phép chuyển âm thầm đơn đang có `CommercePaymentAttempt` `PENDING` sang chuyển khoản thủ công (`409 ACTIVE_VNPAY_ATTEMPT_EXISTS`), và ngược lại không tạo giao dịch VNPAY mới khi đã có chuyển khoản thủ công đang chờ xác minh/đối soát/đã xác nhận (`409 BANK_TRANSFER_PENDING_VERIFICATION`).

### Tiền thiếu, thừa, muộn (ODOO-W2-02)

| Tình huống | Trạng thái đơn / thanh toán | Hàng | Bước tiếp theo |
| --- | --- | --- | --- |
| Chuyển thiếu, còn hạn | `AWAITING_PAYMENT` / `RECONCILIATION_REQUIRED` | Giữ thêm 120 phút, một lần | Khách chuyển bù thì tự xác nhận khi đủ. Nhân viên gia hạn hoặc hủy |
| Chuyển thiếu, hết hạn | `EXCEPTION_REVIEW` / `RECONCILIATION_REQUIRED` | Đã nhả | Hủy và hoàn tiền; hoặc nhận đơn nếu khách chuyển đủ và còn hàng |
| Chuyển thừa trước khi xác nhận | `AWAITING_PAYMENT` / `OVERPAID_REVIEW` | Giữ tới khi có quyết định | Nhận đơn và giao, hoặc hủy và hoàn tiền |
| Trả hai lần cho đơn đã xác nhận | `CONFIRMED` / `OVERPAID_REVIEW` | Đơn đi tiếp bình thường | Hoàn khoản thừa |
| Đủ tiền, sai nội dung | `AWAITING_PAYMENT` / `RECONCILIATION_REQUIRED` | Giữ tới khi có quyết định | Nhận đơn và giao, hoặc hủy và hoàn tiền |
| Tiền đến sau khi hủy | `EXCEPTION_REVIEW` / `LATE_PAYMENT_EXCEPTION` | Không giữ | Chỉ hủy và hoàn tiền |
| Hoàn một phần trước khi giao | `CONFIRMED` / `REFUND_PENDING` → `PARTIALLY_REFUNDED` | Đơn đi tiếp | Không cần |
| Hoàn hết trước khi giao | `CONFIRMED` / `REFUNDED` | Dừng giao | Lập yêu cầu hủy để đưa hàng về kho |

- `POST /api/v1/commerce/admin/orders/{id}/money-decision` nhận `CONFIRM_ORDER`, `WAIT_FOR_REST`, `CANCEL_ORDER`, bắt buộc lý do, cần quyền `commerce_payments:reconcile` trong đúng chi nhánh. Gửi lại không tạo tác động lần hai.
- `GET /api/v1/commerce/admin/money-decisions` liệt kê đơn cần quyết định, lấy từ số tiền của đơn. Đơn chỉ rời danh sách khi tiền đã được xử lý.
- Ngoại lệ đối soát của đơn còn tiền chưa xử lý không đóng được bằng ghi chú (`409 MONEY_DECISION_REQUIRED`).

## 3. Giao Nhận, Mã Nhận Hàng & Đồng Bộ Doanh Thu

- Khi `PICKUP_IN_STOCK` chuyển `READY_FOR_PICKUP`: sinh mã 8 ký tự dùng một lần; lưu HMAC để xác minh và bản mã hóa chỉ giải mã cho **chính khách hàng sở hữu đơn**. Nhân viên không bao giờ đọc được mã thô.
- Sai quá 5 lần khóa mã (`LOCKED`). Xác nhận thành công đúng 1 lần chuyển `COMPLETED`, phát sinh `CommerceOutboxEvent` đồng bộ sang `sales_orders` duy nhất 1 lần theo chi nhánh thực hiện (`fulfilling_location_id`).
- Giao thất bại (`DELIVERY_FAILED`) **không tự hoàn kho**; phải qua kiểm hàng QC (`review_return_qc`: `RESTOCK_SELLABLE` hoặc `QUARANTINE_DAMAGED`).

### Nhận qua điều chuyển và đặt trước (ODOO-W2-01)

```mermaid
stateDiagram-v2
    [*] --> DRAFT_PREORDER: Khách gửi yêu cầu (chưa trả tiền)
    DRAFT_PREORDER --> AWAITING_CUSTOMER_ACCEPT: Cửa hàng gửi lịch hẹn
    AWAITING_CUSTOMER_ACCEPT --> DRAFT_PREORDER: Khách chờ ngày khác, hoặc quá hạn trả lời
    AWAITING_CUSTOMER_ACCEPT --> AWAITING_PAYMENT: Khách đồng ý lịch đang mở
    AWAITING_PAYMENT --> CONFIRMED: Thu đủ tiền
    AWAITING_PAYMENT --> EXPIRED: Hết hạn thanh toán (nhả hàng)
    CONFIRMED --> COMPLETED: Xác nhận mã nhận hàng (xuất kho một lần)
    DRAFT_PREORDER --> CANCELLED: Hủy
    AWAITING_CUSTOMER_ACCEPT --> CANCELLED: Hủy
    AWAITING_PAYMENT --> CANCELLED: Hủy
    CONFIRMED --> CANCELLED: Yêu cầu hủy được duyệt
```

Trong `CONFIRMED`, trạng thái chuẩn bị đi theo hàng thật: `WAITING_STOCK_TRANSFER` hoặc `WAITING_PREORDER_SUPPLY` → `PREPARING` khi đủ hàng tại cửa hàng nhận → `READY_FOR_PICKUP`. Thiếu, hết hạn hoặc bị cách ly thì quay về trạng thái chờ và mã nhận hàng bị thu hồi. Bảng đầy đủ ở [ODOO-W2-01.md](../orchestration/progress/ODOO-W2-01.md).

## 4. Hoàn Tiền Tách Kênh (`CommerceRefund`)

- Hoàn tiền yêu cầu quyền `commerce_refunds:approve`, xác thực lại mật khẩu/MFA (step-up), khóa dòng `SELECT FOR UPDATE`, kiểm trần số tiền thực nhận còn lại và `idempotency_key`.
- Kênh **`BANK_TRANSFER_MANUAL`**: Tuyệt đối không gọi API hoàn tiền VNPAY. Khởi tạo trạng thái `APPROVED_PENDING_MANUAL_PAYOUT`. Chỉ khi nhân viên xác nhận chứng từ chi hoàn (`POST /api/v1/commerce/admin/refunds/{id}/confirm-manual-payout` kèm `payout_reference` + step-up) mới chuyển `REFUNDED`, cộng `order.refunded_amount_vnd` và ghi kiểm toán (`event_domain='APPROVAL'`).
- Kênh **`VNPAY`** (từ ODOO-W1-06): `APPROVED_PENDING_PROVIDER` (đã lưu, chưa gửi) → `PROVIDER_UNKNOWN` (đã gửi, chưa rõ kết quả) → `REFUNDED` / `PROVIDER_PROCESSING` / `REJECTED_BY_PROVIDER` theo câu trả lời đã xác thực. `PROVIDER_UNKNOWN` và `PROVIDER_PROCESSING` không bao giờ được gửi lại; người có quyền đối chiếu thì chuyển thành `REFUNDED` hoặc `FAILED`. Lệnh chưa gửi có thể gửi hoặc hủy (`FAILED`).
