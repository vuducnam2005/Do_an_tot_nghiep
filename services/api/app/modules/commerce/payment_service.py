"""Commerce VNPAY payment attempts, IPN atomic settlement & QueryDr reconciliation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import secrets
from typing import Any, Iterable

import httpx
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.auth.schemas import AuthUserPublic
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.commerce.customer_auth import CustomerPrincipal
from app.modules.audit.writer import record_central_audit_event
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOrderItem,
    CommerceOutboxEvent,
    CommercePaymentAttempt,
    CommercePaymentWebhookLog,
    CommerceReconciliationException,
    CommerceStockReservation,
)
from app.modules.commerce.scheduled_pickup import start_paid_order_in_tx
from app.modules.commerce.reservation_service import (
    commit_reservations_and_deduct_stock_in_tx,
    release_order_reservations_in_tx,
)
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.commerce.schemas import PaymentAttemptCreatedResponse
from app.modules.commerce.vnpay import (
    ATTEMPT_LIFETIME,
    VnpayCommerceConfig,
    VnpayEnvMode,
    build_querydr_payload,
    build_vnpay_payment_url,
    resolve_vnpay_config,
    verify_querydr_response,
    verify_vnpay_callback_params,
)
from app.modules.marketing.models import MarketingCampaign


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_payment_attempt_for_order(
    session: Session,
    *,
    settings: Settings,
    customer: CustomerPrincipal,
    order_public_id: str,
    env_mode: VnpayEnvMode = "sandbox",
    bank_code: str | None = None,
    idempotency_key: str | None = None,
    client_ip: str = "127.0.0.1",
) -> PaymentAttemptCreatedResponse:
    """Create a unique VNPAY payment attempt using strictly server-computed order total & single-active-attempt guard."""
    if "VNPAY" not in settings.commerce_payment_methods:
        raise AppServiceError(
            503,
            "PAYMENT_METHOD_DISABLED",
            "Phương thức thanh toán trực tuyến VNPAY hiện chưa được bật.",
        )
    config = resolve_vnpay_config(settings, env_mode=env_mode)
    session.execute(text("SET LOCAL lock_timeout = '8s'"))
    order = session.scalar(
        select(CommerceOrder)
        .where(
            CommerceOrder.source_namespace == customer.source_namespace,
            CommerceOrder.public_id == order_public_id,
            CommerceOrder.customer_account_id == customer.id,
        )
        .with_for_update()
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng của bạn.")
    pending_btr = session.scalar(
        select(CommerceBankTransferRequest.id).where(
            CommerceBankTransferRequest.order_id == order.id,
            CommerceBankTransferRequest.status.in_(
                ("CUSTOMER_REPORTED", "RECONCILIATION_REQUIRED", "VERIFIED_PAID")
            ),
        )
    )
    if pending_btr is not None:
        raise AppServiceError(
            409,
            "BANK_TRANSFER_PENDING_VERIFICATION",
            "Đơn hàng đang chờ cửa hàng xác nhận chuyển khoản thủ công. Không thể tạo giao dịch cổng thanh toán mới.",
        )
    if order.payment_status == "PAID":
        raise AppServiceError(409, "ORDER_ALREADY_PAID", "Đơn hàng này đã được thanh toán.")
    if order.order_status not in ("AWAITING_PAYMENT", "PAYMENT_PENDING") or order.payment_status not in (
        "UNPAID",
        "FAILED",
        "PENDING",
    ):
        raise AppServiceError(
            409,
            "ORDER_NOT_PAYABLE",
            "Đơn hàng hiện chưa sẵn sàng thanh toán hoặc đã hết hạn/hủy.",
        )

    now = _now()
    res_exp_utc: datetime | None = None
    if order.reservation_expires_at is not None:
        exp = order.reservation_expires_at
        res_exp_utc = exp.replace(tzinfo=timezone.utc) if exp.tzinfo is None else exp
        if res_exp_utc <= now:
            raise AppServiceError(409, "RESERVATION_EXPIRED", "Thời gian giữ hàng đã hết hạn. Vui lòng đặt lại đơn.")

    # Verify inventory reservation rows are still ACTIVE for immediate-stock fulfillment modes.
    if order.fulfillment_mode in ("PICKUP_IN_STOCK", "DELIVERY"):
        reservations = list(
            session.scalars(
                select(CommerceStockReservation).where(CommerceStockReservation.order_id == order.id)
            )
        )
        if not reservations or any(
            r.status != "ACTIVE"
            or (
                (r.expires_at.replace(tzinfo=timezone.utc) if r.expires_at.tzinfo is None else r.expires_at)
                <= now
            )
            for r in reservations
        ):
            raise AppServiceError(
                409,
                "RESERVATION_EXPIRED",
                "Thời gian giữ hàng của đơn không còn hiệu lực. Vui lòng kiểm tra lại tồn kho và đặt lại đơn.",
            )

    if order.total_payable_vnd <= 0:
        raise AppServiceError(422, "ZERO_PAYABLE_AMOUNT", "Số tiền cần thanh toán không hợp lệ.")

    cleaned_idemp = (idempotency_key or "").strip() or None
    if cleaned_idemp:
        existing_idemp = session.scalar(
            select(CommercePaymentAttempt).where(
                CommercePaymentAttempt.order_id == order.id,
                CommercePaymentAttempt.idempotency_key == cleaned_idemp,
            )
        )
        if existing_idemp is not None and existing_idemp.payment_url:
            att_exp = existing_idemp.expires_at or res_exp_utc or (now + ATTEMPT_LIFETIME)
            return PaymentAttemptCreatedResponse(
                attempt_id=existing_idemp.public_id,
                order_id=order.public_id,
                vnp_txn_ref=existing_idemp.vnp_txn_ref,
                environment_mode=existing_idemp.environment_mode,
                amount_vnd=int(existing_idemp.amount_vnd),
                payment_url=existing_idemp.payment_url,
                expires_at=att_exp,
                idempotent_replay=True,
            )

    # Expire any stale PENDING attempts whose TTL already elapsed; block uncontrolled parallel active attempts.
    existing_pending = list(
        session.scalars(
            select(CommercePaymentAttempt)
            .where(
                CommercePaymentAttempt.order_id == order.id,
                CommercePaymentAttempt.status == "PENDING",
            )
            .with_for_update()
        )
    )
    for pend in existing_pending:
        p_exp = pend.expires_at
        if p_exp is not None:
            p_exp_utc = p_exp.replace(tzinfo=timezone.utc) if p_exp.tzinfo is None else p_exp
            if p_exp_utc <= now:
                pend.status = "EXPIRED"
                pend.updated_at = now
                continue
        raise AppServiceError(
            409,
            "PAYMENT_ATTEMPT_ALREADY_ACTIVE",
            "Đơn hàng đang có giao dịch thanh toán VNPAY đang chờ xử lý. Vui lòng hoàn tất giao dịch hiện tại.",
        )
    session.flush()

    vnpay_ttl = timedelta(seconds=max(60, int(settings.commerce_vnpay_ttl_seconds)))
    txn_ref = f"C{now.strftime('%y%m%d%H%M%S')}{secrets.token_hex(4).upper()}"
    # Strictly bound VNPAY expiry by order reservation_expires_at (never extend past stock hold!).
    expires_at = min(now + vnpay_ttl, res_exp_utc) if res_exp_utc is not None else (now + vnpay_ttl)
    pay_url, create_str, expire_str = build_vnpay_payment_url(
        config,
        vnp_txn_ref=txn_ref,
        amount_vnd=Decimal(order.total_payable_vnd),
        created_at=now,
        expires_at=expires_at,
        client_ip=client_ip,
        order_info=f"Thanh toan don hang {order.order_code}",
        bank_code=bank_code,
    )
    attempt = CommercePaymentAttempt(
        public_id=f"cpay_{secrets.token_hex(10)}",
        tenant_id=order.tenant_id,
        source_namespace=order.source_namespace,
        order_id=order.id,
        provider="VNPAY",
        environment_mode=config.environment_db_label,
        vnp_tmn_code=config.tmn_code,
        vnp_txn_ref=txn_ref,
        vnp_create_date=create_str,
        vnp_expire_date=expire_str,
        amount_vnd=Decimal(order.total_payable_vnd),
        vnp_amount_x100=Decimal(order.total_payable_vnd) * 100,
        currency="VND",
        bank_code=bank_code,
        idempotency_key=cleaned_idemp,
        payment_url=pay_url,
        expires_at=expires_at,
        status="PENDING",
        created_at=now,
        updated_at=now,
    )
    session.add(attempt)
    order.payment_status = "PENDING"
    order.selected_payment_method = "VNPAY"
    order.updated_at = now
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="CUSTOMER",
            actor_ref_id=customer.public_id,
            event_type="PAYMENT_ATTEMPT_CREATED",
            summary_vi=f"Khởi tạo giao dịch VNPAY ({config.env_mode}) mã {txn_ref}.",
            created_at=now,
        )
    )
    session.commit()
    return PaymentAttemptCreatedResponse(
        attempt_id=attempt.public_id,
        order_id=order.public_id,
        vnp_txn_ref=txn_ref,
        environment_mode=attempt.environment_mode,
        amount_vnd=int(attempt.amount_vnd),
        payment_url=pay_url,
        expires_at=expires_at,
        idempotent_replay=False,
    )


def _record_webhook_log(
    session: Session,
    *,
    env_label: str,
    params: dict[str, str],
    signature_valid: bool,
    ack_rsp_code: str,
    note: str,
) -> None:
    session.add(
        CommercePaymentWebhookLog(
            provider="VNPAY",
            environment_mode=env_label,
            vnp_txn_ref=(params.get("vnp_TxnRef") or None),
            vnp_transaction_no=(params.get("vnp_TransactionNo") or None),
            vnp_response_code=(params.get("vnp_ResponseCode") or None),
            vnp_transaction_status=(params.get("vnp_TransactionStatus") or None),
            signature_valid=signature_valid,
            ack_rsp_code=ack_rsp_code,
            outcome_note=note[:120],
            received_at=_now(),
        )
    )


def apply_verified_payment_result_in_tx(
    session: Session,
    *,
    config: VnpayCommerceConfig,
    params: dict[str, str],
    source_label: str = "IPN",
) -> dict[str, str]:
    """Process one cryptographically verified VNPAY payment outcome atomically with global lock ordering & idempotency."""
    now = _now()
    session.execute(text("SET LOCAL lock_timeout = '8s'"))
    txn_ref = params["vnp_TxnRef"]

    # Look up attempt & parent order_id first, then lock CommerceOrder -> CommercePaymentAttempt in global lock order!
    attempt_lookup = session.execute(
        select(CommercePaymentAttempt.id, CommercePaymentAttempt.order_id).where(
            CommercePaymentAttempt.vnp_txn_ref == txn_ref,
            CommercePaymentAttempt.vnp_tmn_code == config.tmn_code,
            CommercePaymentAttempt.environment_mode == config.environment_db_label,
        )
    ).first()
    if attempt_lookup is None:
        _record_webhook_log(
            session,
            env_label=config.environment_db_label,
            params=params,
            signature_valid=True,
            ack_rsp_code="01",
            note=f"{source_label}:ORDER_NOT_FOUND",
        )
        return {"RspCode": "01", "Message": "Order not found"}

    order = session.scalar(
        select(CommerceOrder).where(CommerceOrder.id == int(attempt_lookup.order_id)).with_for_update()
    )
    if order is None:
        _record_webhook_log(
            session,
            env_label=config.environment_db_label,
            params=params,
            signature_valid=True,
            ack_rsp_code="01",
            note=f"{source_label}:PARENT_ORDER_MISSING",
        )
        return {"RspCode": "01", "Message": "Order not found"}

    attempt = session.scalar(
        select(CommercePaymentAttempt).where(CommercePaymentAttempt.id == int(attempt_lookup.id)).with_for_update()
    )
    if attempt is None:
        return {"RspCode": "01", "Message": "Order not found"}

    supplied_amount_x100 = int(params["vnp_Amount"])
    if supplied_amount_x100 != int(attempt.vnp_amount_x100):
        session.add(
            CommerceReconciliationException(
                public_id=f"rexc_{secrets.token_hex(10)}",
                tenant_id=order.tenant_id,
                source_namespace=order.source_namespace,
                order_id=order.id,
                payment_attempt_id=attempt.id,
                exception_type="AMOUNT_MISMATCH",
                amount_vnd=Decimal(supplied_amount_x100 // 100),
                status="OPEN",
                summary_vi=f"Số tiền VNPAY trả về ({supplied_amount_x100 // 100:,} ₫) lệch với đơn hàng ({int(attempt.amount_vnd):,} ₫).".replace(",", "."),
                created_at=now,
            )
        )
        _record_webhook_log(
            session,
            env_label=config.environment_db_label,
            params=params,
            signature_valid=True,
            ack_rsp_code="04",
            note=f"{source_label}:INVALID_AMOUNT",
        )
        return {"RspCode": "04", "Message": "Invalid amount"}

    # Already finalized? Idempotency guard returns RspCode=02 (stop provider retries, never double-book!).
    resp_code = params.get("vnp_ResponseCode", "")
    tx_status = params.get("vnp_TransactionStatus", "")
    tx_no = params.get("vnp_TransactionNo") or None
    is_paid = resp_code == "00" and tx_status == "00"

    if attempt.status in ("PAID", "SUSPECTED_FRAUD", "DUPLICATE_PAID_EXCEPTION", "LATE_PAID_EXCEPTION"):
        _record_webhook_log(
            session,
            env_label=config.environment_db_label,
            params=params,
            signature_valid=True,
            ack_rsp_code="02",
            note=f"{source_label}:ALREADY_CONFIRMED",
        )
        return {"RspCode": "02", "Message": "Order already confirmed"}

    attempt.vnp_response_code = resp_code
    attempt.vnp_transaction_status = tx_status
    attempt.vnp_pay_date = params.get("vnp_PayDate") or attempt.vnp_pay_date
    attempt.bank_code = params.get("vnp_BankCode") or attempt.bank_code
    attempt.card_type = params.get("vnp_CardType") or attempt.card_type
    attempt.updated_at = now

    if tx_no:
        dup_other = session.scalar(
            select(CommercePaymentAttempt.id).where(
                CommercePaymentAttempt.vnp_tmn_code == config.tmn_code,
                CommercePaymentAttempt.vnp_transaction_no == tx_no,
                CommercePaymentAttempt.id != attempt.id,
            )
        )
        if dup_other is not None:
            _record_webhook_log(
                session,
                env_label=config.environment_db_label,
                params=params,
                signature_valid=True,
                ack_rsp_code="02",
                note=f"{source_label}:DUPLICATE_TXN_NO",
            )
            return {"RspCode": "02", "Message": "Order already confirmed"}
        attempt.vnp_transaction_no = tx_no

    if resp_code == "07":
        attempt.status = "SUSPECTED_FRAUD"
        order.order_status = "EXCEPTION_REVIEW"
        order.payment_status = "OVERPAID_REVIEW"
        session.add(
            CommerceReconciliationException(
                public_id=f"rexc_{secrets.token_hex(10)}",
                tenant_id=order.tenant_id,
                source_namespace=order.source_namespace,
                order_id=order.id,
                payment_attempt_id=attempt.id,
                exception_type="SUSPECTED_FRAUD_07",
                amount_vnd=attempt.amount_vnd,
                status="OPEN",
                summary_vi="VNPAY báo giao dịch bị nghi ngờ gian lận (mã 07); cần đối soát trước khi xuất hàng.",
                created_at=now,
            )
        )
        _record_webhook_log(
            session,
            env_label=config.environment_db_label,
            params=params,
            signature_valid=True,
            ack_rsp_code="00",
            note=f"{source_label}:SUSPECTED_FRAUD_07",
        )
        return {"RspCode": "00", "Message": "Confirm Success"}

    if not is_paid:
        if attempt.status == "PENDING":
            attempt.status = "FAILED"
            if order.payment_status == "PENDING":
                order.payment_status = "FAILED"
                order.updated_at = now
            session.add(
                CommerceOrderEvent(
                    order_id=order.id,
                    actor_type="PROVIDER",
                    event_type="PAYMENT_FAILED",
                    summary_vi=f"Thanh toán VNPAY chưa thành công (mã phản hồi {resp_code}, trạng thái {tx_status}).",
                    created_at=now,
                )
            )
        _record_webhook_log(
            session,
            env_label=config.environment_db_label,
            params=params,
            signature_valid=True,
            ack_rsp_code="00",
            note=f"{source_label}:PAYMENT_FAILED_{resp_code}_{tx_status}",
        )
        return {"RspCode": "00", "Message": "Confirm Success"}

    # --- Confirmed PAID (vnp_ResponseCode == '00' AND vnp_TransactionStatus == '00') ---
    attempt.confirmed_at = now

    # Case 1: Duplicate paid attempt on an already-PAID order -> route to refund/reconciliation exception!
    if order.payment_status in ("PAID", "REFUND_PENDING", "PARTIALLY_REFUNDED", "REFUNDED") or (
        order.payment_status == "OVERPAID_REVIEW" and order.paid_amount_vnd > 0
    ):
        attempt.status = "DUPLICATE_PAID_EXCEPTION"
        order.paid_amount_vnd = Decimal(order.paid_amount_vnd) + Decimal(attempt.amount_vnd)
        order.payment_status = "OVERPAID_REVIEW"
        order.updated_at = now
        session.add(
            CommerceReconciliationException(
                public_id=f"rexc_{secrets.token_hex(10)}",
                tenant_id=order.tenant_id,
                source_namespace=order.source_namespace,
                order_id=order.id,
                payment_attempt_id=attempt.id,
                exception_type="DUPLICATE_PAID_ATTEMPT",
                amount_vnd=attempt.amount_vnd,
                status="OPEN",
                summary_vi=f"Đơn {order.order_code} nhận thêm một khoản thanh toán trùng ({txn_ref}); cần hoàn tiền khoản dư.",
                created_at=now,
            )
        )
        _record_webhook_log(
            session,
            env_label=config.environment_db_label,
            params=params,
            signature_valid=True,
            ack_rsp_code="00",
            note=f"{source_label}:DUPLICATE_PAID_EXCEPTION",
        )
        return {"RspCode": "00", "Message": "Confirm Success"}

    # Case 2: Customer already cancelled order before IPN arrived -> do NOT fulfill; mark refund review!
    if order.order_status == "CANCELLED":
        attempt.status = "LATE_PAID_EXCEPTION"
        order.paid_amount_vnd = Decimal(order.paid_amount_vnd) + Decimal(attempt.amount_vnd)
        order.order_status = "EXCEPTION_REVIEW"
        order.payment_status = "LATE_PAYMENT_EXCEPTION"
        order.updated_at = now
        summary_cancel_late = f"Tiền thanh toán đến sau khi đơn {order.order_code} đã hủy; không xuất kho, đã chuyển đối soát hoàn tiền."
        session.add(
            CommerceReconciliationException(
                public_id=f"rexc_{secrets.token_hex(10)}",
                tenant_id=order.tenant_id,
                source_namespace=order.source_namespace,
                order_id=order.id,
                payment_attempt_id=attempt.id,
                exception_type="LATE_PAID_CANCELLED_ORDER",
                amount_vnd=attempt.amount_vnd,
                status="OPEN",
                summary_vi=summary_cancel_late,
                created_at=now,
            )
        )
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="PROVIDER",
                actor_ref_id=tx_no or txn_ref,
                event_type="PAYMENT_LATE_AFTER_CANCEL",
                summary_vi=summary_cancel_late,
                created_at=now,
            )
        )
        record_central_audit_event(
            session,
            source_namespace=order.source_namespace,
            event_domain="OPERATIONS",
            event_action="VNPAY_LATE_PAID_CANCELLED_ORDER",
            summary_vi=summary_cancel_late,
            severity="WARNING",
            location_id=order.fulfilling_location_id,
            target_type="COMMERCE_ORDER",
            target_id=order.public_id,
            outcome="SUCCEEDED",
            details={"order_code": order.order_code, "vnp_txn_ref": txn_ref, "amount_vnd": int(attempt.amount_vnd)},
            now=now,
        )
        _record_webhook_log(
            session,
            env_label=config.environment_db_label,
            params=params,
            signature_valid=True,
            ack_rsp_code="00",
            note=f"{source_label}:LATE_PAID_CANCELLED",
        )
        return {"RspCode": "00", "Message": "Confirm Success"}

    # Case 3: Normal or expired-reservation late payment -> verify stock atomically without overselling!
    attempt.status = "PAID"
    order.paid_amount_vnd = Decimal(order.paid_amount_vnd) + Decimal(attempt.amount_vnd)
    order.payment_status = "PAID"
    order.version = int(order.version) + 1
    order.updated_at = now

    if order.fulfillment_mode in ("PICKUP_IN_STOCK", "DELIVERY"):
        supplied, fail_code = commit_reservations_and_deduct_stock_in_tx(session, order=order)
        if supplied:
            order.order_status = "CONFIRMED"
            order.fulfillment_status = (
                "AWAITING_CONFIRMATION" if order.fulfillment_mode == "DELIVERY" else "PREPARING"
            )
    else:
        supplied, fail_code = start_paid_order_in_tx(session, order=order, now=now), None
    if not supplied:
        attempt.status = "LATE_PAID_EXCEPTION"
        order.order_status = "EXCEPTION_REVIEW"
        order.payment_status = "LATE_PAYMENT_EXCEPTION"
        late_oos_summary = (
            f"Thanh toán đến muộn sau khi hết hạn giữ hàng và kho không còn đủ tồn cho đơn {order.order_code}; "
            "không tự mở lại đơn, không xuất kho âm, đã đưa vào hàng đợi đối soát."
        )
        session.add(
            CommerceReconciliationException(
                public_id=f"rexc_{secrets.token_hex(10)}",
                tenant_id=order.tenant_id,
                source_namespace=order.source_namespace,
                order_id=order.id,
                payment_attempt_id=attempt.id,
                exception_type=fail_code or "LATE_PAYMENT_OUT_OF_STOCK",
                amount_vnd=attempt.amount_vnd,
                status="OPEN",
                summary_vi=late_oos_summary[:300],
                created_at=now,
            )
        )
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="PROVIDER",
                actor_ref_id=tx_no or txn_ref,
                event_type="PAYMENT_LATE_OUT_OF_STOCK",
                summary_vi=late_oos_summary[:300],
                created_at=now,
            )
        )
        record_central_audit_event(
            session,
            source_namespace=order.source_namespace,
            event_domain="OPERATIONS",
            event_action="VNPAY_LATE_PAYMENT_OUT_OF_STOCK",
            summary_vi=late_oos_summary[:300],
            severity="WARNING",
            location_id=order.fulfilling_location_id,
            target_type="COMMERCE_ORDER",
            target_id=order.public_id,
            outcome="SUCCEEDED",
            details={"order_code": order.order_code, "vnp_txn_ref": txn_ref, "amount_vnd": int(attempt.amount_vnd)},
            now=now,
        )
        _record_webhook_log(
            session,
            env_label=config.environment_db_label,
            params=params,
            signature_valid=True,
            ack_rsp_code="00",
            note=f"{source_label}:LATE_PAID_OUT_OF_STOCK",
        )
        return {"RspCode": "00", "Message": "Confirm Success"}

    # Increment coupon redemption quota atomically once upon confirmed payment.
    from app.modules.commerce.voucher_service import mark_voucher_paid_for_order_in_tx

    mark_voucher_paid_for_order_in_tx(session, order=order, now=now)

    from app.modules.commerce.cart_checkout_service import clear_cart_items_matching_order_in_tx
    from app.modules.commerce.loyalty_service import earn_points_for_paid_order_in_tx

    clear_cart_items_matching_order_in_tx(session, order=order)
    earn_points_for_paid_order_in_tx(session, order=order, now=now)

    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="PROVIDER",
            actor_ref_id=tx_no or txn_ref,
            event_type="PAYMENT_CONFIRMED",
            summary_vi=f"Đã xác nhận thanh toán VNPAY {int(attempt.amount_vnd):,} ₫ qua {source_label}.".replace(",", "."),
            created_at=now,
        )
    )
    session.add(
        CommerceOutboxEvent(
            public_id=f"cout_{secrets.token_hex(10)}",
            source_namespace=order.source_namespace,
            event_type="PAYMENT_CONFIRMED",
            aggregate_type="COMMERCE_ORDER",
            aggregate_id=order.public_id,
            dedup_key=f"payment_confirmed:{order.public_id}:{attempt.vnp_txn_ref}",
            payload_json=json.dumps({"order_code": order.order_code, "amount_vnd": int(attempt.amount_vnd)}),
            status="PENDING",
            next_retry_at=now,
            created_at=now,
        )
    )
    _record_webhook_log(
        session,
        env_label=config.environment_db_label,
        params=params,
        signature_valid=True,
        ack_rsp_code="00",
        note=f"{source_label}:CONFIRMED_PAID",
    )
    return {"RspCode": "00", "Message": "Confirm Success"}


def process_vnpay_ipn(
    session: Session,
    *,
    settings: Settings,
    env_mode: VnpayEnvMode,
    query_pairs: Iterable[tuple[str, str]],
) -> dict[str, str]:
    try:
        config = resolve_vnpay_config(settings, env_mode=env_mode)
    except AppServiceError:
        return {"RspCode": "99", "Message": "Payment provider unconfigured"}
    params, sig_ok, reason = verify_vnpay_callback_params(query_pairs, config)
    if not sig_ok:
        _record_webhook_log(
            session,
            env_label=config.environment_db_label,
            params=params,
            signature_valid=False,
            ack_rsp_code="97",
            note=f"IPN:{reason or 'INVALID_SIGNATURE'}",
        )
        session.commit()
        return {"RspCode": "97", "Message": "Invalid signature"}
    try:
        ack = apply_verified_payment_result_in_tx(session, config=config, params=params, source_label="IPN")
        session.commit()
        ns = resolve_sales_source_profile(settings).source_namespace
        invalidate_catalog_cache(ns)
        from app.modules.commerce.order_realtime_bus import notify_order_realtime

        notify_order_realtime(source_namespace=ns, event_type="VNPAY_IPN")
        return ack
    except Exception:
        session.rollback()
        return {"RspCode": "99", "Message": "Unknown error"}


def ask_payment_status(
    config: VnpayCommerceConfig,
    attempt: CommercePaymentAttempt,
    *,
    http_transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Ask VNPAY about one payment (QueryDr v2.1.0) and return the verified answer. Changes nothing."""
    payload = build_querydr_payload(
        config,
        request_id=f"QDR{secrets.token_hex(8).upper()}",
        vnp_txn_ref=attempt.vnp_txn_ref,
        vnp_transaction_date=attempt.vnp_create_date,
        create_date=_now(),
        vnp_transaction_no=attempt.vnp_transaction_no,
    )
    try:
        with httpx.Client(timeout=15.0, transport=http_transport) as client:
            res = client.post(config.api_url, json=payload)
            res.raise_for_status()
            body = res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise AppServiceError(
            502, "VNPAY_NO_ANSWER", "Cổng thanh toán VNPAY không trả lời. Vui lòng thử tra cứu lại sau."
        ) from exc
    if not isinstance(body, dict) or not verify_querydr_response(body, config, expected_txn_ref=attempt.vnp_txn_ref):
        raise AppServiceError(502, "VNPAY_QUERYDR_BAD_SIGNATURE", "Phản hồi truy vấn VNPAY không hợp lệ chữ ký hoặc mã tham chiếu.")
    return body


def execute_querydr_for_attempt(
    session: Session,
    *,
    settings: Settings,
    attempt_public_id: str,
    env_mode: VnpayEnvMode = "sandbox",
    current_user: AuthUserPublic | None = None,
    http_transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Query VNPAY transaction status via QueryDr v2.1.0. Checks ResponseCode AND TransactionStatus separately!"""
    ns = resolve_sales_source_profile(settings).source_namespace
    attempt = session.scalar(
        select(CommercePaymentAttempt).where(
            CommercePaymentAttempt.source_namespace == ns,
            CommercePaymentAttempt.public_id == attempt_public_id,
        )
    )
    if attempt is None:
        raise AppServiceError(404, "PAYMENT_ATTEMPT_NOT_FOUND", "Không tìm thấy giao dịch thanh toán.")
    expected_env_mode: VnpayEnvMode = "live" if attempt.environment_mode == "LIVE_PRODUCTION" else "sandbox"
    if env_mode != expected_env_mode:
        raise AppServiceError(
            409,
            "ENV_MODE_MISMATCH",
            "Môi trường truy vấn không khớp với môi trường gốc của giao dịch thanh toán.",
        )
    if current_user is not None:
        order = session.get(CommerceOrder, attempt.order_id)
        if order is None:
            raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng liên quan.")
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        loc = session.get(OrgLocation, order.fulfilling_location_id)
        if loc is None:
            raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh xử lý đơn hàng.")
        assert_location_id_permitted(scope, loc.public_id)
    config = resolve_vnpay_config(settings, env_mode=expected_env_mode)
    body = ask_payment_status(config, attempt, http_transport=http_transport)
    attempt.last_query_at = _now()
    api_rc = str(body.get("vnp_ResponseCode") or "")
    tx_status = str(body.get("vnp_TransactionStatus") or "")
    result_ack = None
    if api_rc == "00":
        raw_txn_ref = str(body.get("vnp_TxnRef") or "").strip()
        raw_amt = str(body.get("vnp_Amount") or "").strip()
        if not raw_txn_ref or raw_txn_ref != attempt.vnp_txn_ref or not raw_amt.isdigit():
            raise AppServiceError(502, "VNPAY_QUERYDR_INVALID_FIELDS", "Phản hồi truy vấn VNPAY thiếu hoặc sai lệch thông tin giao dịch.")
        # Leave PENDING attempts untouched when transaction is still in progress (01).
        if tx_status == "01":
            result_ack = {"RspCode": "00", "Message": "Transaction still pending"}
        elif str(body.get("vnp_TransactionType") or "01") != "01":
            # The answer describes a refund of this payment. Its amount and state say nothing about money received.
            result_ack = {"RspCode": "00", "Message": "Answer describes a refund"}
        else:
            # Crucial: QueryDr API 00 does NOT mean paid! Map tx_status=07 to fraud review!
            mapped_rc = "00" if tx_status == "00" else ("07" if tx_status == "07" else api_rc)
            synth_params = {
                "vnp_TmnCode": str(body.get("vnp_TmnCode") or ""),
                "vnp_TxnRef": raw_txn_ref,
                "vnp_Amount": raw_amt,
                "vnp_ResponseCode": mapped_rc,
                "vnp_TransactionStatus": tx_status,
                "vnp_TransactionNo": str(body.get("vnp_TransactionNo") or ""),
                "vnp_BankCode": str(body.get("vnp_BankCode") or ""),
                "vnp_PayDate": str(body.get("vnp_PayDate") or ""),
            }
            result_ack = apply_verified_payment_result_in_tx(
                session,
                config=config,
                params=synth_params,
                source_label="QUERYDR",
            )
    session.commit()
    invalidate_catalog_cache(ns)
    from app.modules.commerce.order_realtime_bus import notify_order_realtime

    notify_order_realtime(source_namespace=ns, event_type="VNPAY_QUERYDR")
    return {
        "attempt_id": attempt.public_id,
        "api_response_code": api_rc,
        "transaction_status": tx_status,
        "payment_confirmed": api_rc == "00" and tx_status == "00",
        "applied_ack": result_ack,
    }
