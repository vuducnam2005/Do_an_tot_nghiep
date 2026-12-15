"""Commerce VNPAY payment attempts, IPN atomic settlement, QueryDr reconciliation & step-up refunds."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import secrets
from typing import Any, Iterable

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import verify_step_up_credentials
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
    CommerceRefund,
    CommerceReturnRequest,
)
from app.modules.commerce.reservation_service import (
    commit_reservations_and_deduct_stock_in_tx,
    release_order_reservations_in_tx,
)
from app.modules.commerce.schemas import PaymentAttemptCreatedResponse
from app.modules.commerce.vnpay import (
    ATTEMPT_LIFETIME,
    VnpayCommerceConfig,
    VnpayEnvMode,
    build_querydr_payload,
    build_refund_payload,
    build_vnpay_payment_url,
    resolve_vnpay_config,
    verify_querydr_response,
    verify_refund_response,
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
    client_ip: str = "127.0.0.1",
) -> PaymentAttemptCreatedResponse:
    """Create a unique VNPAY payment attempt using strictly server-computed order total."""
    if "VNPAY" not in settings.commerce_payment_methods:
        raise AppServiceError(
            503,
            "PAYMENT_METHOD_DISABLED",
            "Phương thức thanh toán trực tuyến VNPAY hiện chưa được bật.",
        )
    config = resolve_vnpay_config(settings, env_mode=env_mode)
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
    if order.order_status != "AWAITING_PAYMENT" or order.payment_status not in ("UNPAID", "FAILED", "PENDING"):
        raise AppServiceError(
            409,
            "ORDER_NOT_PAYABLE",
            "Đơn hàng hiện chưa sẵn sàng thanh toán hoặc đã hết hạn/hủy.",
        )
    now = _now()
    if order.reservation_expires_at is not None:
        exp = order.reservation_expires_at
        exp_utc = exp.replace(tzinfo=timezone.utc) if exp.tzinfo is None else exp
        if exp_utc <= now:
            raise AppServiceError(409, "RESERVATION_EXPIRED", "Thời gian giữ hàng đã hết hạn. Vui lòng đặt lại đơn.")
    if order.total_payable_vnd <= 0:
        raise AppServiceError(422, "ZERO_PAYABLE_AMOUNT", "Số tiền cần thanh toán không hợp lệ.")

    txn_ref = f"C{now.strftime('%y%m%d%H%M%S')}{secrets.token_hex(4).upper()}"
    expires_at = min(
        now + ATTEMPT_LIFETIME,
        order.reservation_expires_at.replace(tzinfo=timezone.utc)
        if order.reservation_expires_at and order.reservation_expires_at.tzinfo is None
        else (order.reservation_expires_at or now + ATTEMPT_LIFETIME),
    )
    if expires_at <= now + timedelta(seconds=30):
        expires_at = now + timedelta(minutes=5)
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
        status="PENDING",
        created_at=now,
        updated_at=now,
    )
    session.add(attempt)
    order.payment_status = "PENDING"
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
    """Process one cryptographically verified VNPAY payment outcome atomically with row locks & idempotency."""
    now = _now()
    txn_ref = params["vnp_TxnRef"]
    attempt = session.scalar(
        select(CommercePaymentAttempt)
        .where(
            CommercePaymentAttempt.vnp_txn_ref == txn_ref,
            CommercePaymentAttempt.vnp_tmn_code == config.tmn_code,
            CommercePaymentAttempt.environment_mode == config.environment_db_label,
        )
        .with_for_update()
    )
    if attempt is None:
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
        select(CommerceOrder).where(CommerceOrder.id == attempt.order_id).with_for_update()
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
    if order.payment_status in ("PAID", "REFUND_PENDING", "PARTIALLY_REFUNDED", "REFUNDED"):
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
        order.payment_status = "OVERPAID_REVIEW"
        order.updated_at = now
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
                summary_vi=f"Tiền thanh toán đến sau khi đơn {order.order_code} đã hủy; cần liên hệ hoàn tiền.",
                created_at=now,
            )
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
        deducted_ok, fail_code = commit_reservations_and_deduct_stock_in_tx(session, order=order)
        if not deducted_ok:
            attempt.status = "LATE_PAID_EXCEPTION"
            order.order_status = "EXCEPTION_REVIEW"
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
                    summary_vi=f"Thanh toán đến muộn nhưng kho không đủ hàng cho đơn {order.order_code}; cần hoàn tiền hoặc đổi chi nhánh.",
                    created_at=now,
                )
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
        order.order_status = "CONFIRMED"
        order.fulfillment_status = "PREPARING"
    else:
        # Transfer/Preorder stays waiting for transfer receipt or supply delivery!
        order.order_status = "CONFIRMED"

    # Increment coupon redemption quota atomically if used (re-check total cap to prevent race overshoot).
    if order.campaign_id is not None:
        camp = session.scalar(
            select(MarketingCampaign).where(MarketingCampaign.id == order.campaign_id).with_for_update()
        )
        if camp is not None:
            if camp.usage_limit_total is None or int(camp.redeemed_orders_count) < int(camp.usage_limit_total):
                camp.redeemed_orders_count = int(camp.redeemed_orders_count) + 1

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
        return ack
    except Exception:
        session.rollback()
        return {"RspCode": "99", "Message": "Unknown error"}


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
    now = _now()
    req_id = f"QDR{secrets.token_hex(8).upper()}"
    payload = build_querydr_payload(
        config,
        request_id=req_id,
        vnp_txn_ref=attempt.vnp_txn_ref,
        vnp_transaction_date=attempt.vnp_create_date,
        create_date=now,
        vnp_transaction_no=attempt.vnp_transaction_no,
    )
    with httpx.Client(timeout=15.0, transport=http_transport) as client:
        res = client.post(config.api_url, json=payload)
        res.raise_for_status()
        body = res.json()
    if not verify_querydr_response(body, config, expected_txn_ref=attempt.vnp_txn_ref):
        raise AppServiceError(502, "VNPAY_QUERYDR_BAD_SIGNATURE", "Phản hồi truy vấn VNPAY không hợp lệ chữ ký hoặc mã tham chiếu.")
    attempt.last_query_at = now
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
    return {
        "attempt_id": attempt.public_id,
        "api_response_code": api_rc,
        "transaction_status": tx_status,
        "payment_confirmed": api_rc == "00" and tx_status == "00",
        "applied_ack": result_ack,
    }


def execute_commerce_refund(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    order_public_id: str,
    amount_vnd: int,
    reason_vi: str,
    idempotency_key: str,
    current_password: str,
    mfa_code: str | None = None,
    return_request_public_id: str | None = None,
    env_mode: VnpayEnvMode = "sandbox",
    http_transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Execute full/partial refund requiring step-up password/TOTP, strict remaining-paid cap, and idempotency."""
    if not (current_user.is_admin or "commerce_refunds:approve" in current_user.permissions):
        raise AppServiceError(403, "REFUND_APPROVAL_DENIED", "Tài khoản không có quyền phê duyệt hoàn tiền trực tuyến.")
    verify_step_up_credentials(
        session,
        settings=settings,
        user_id=current_user.id,
        current_password=current_password,
        mfa_code=mfa_code,
    )
    ns = resolve_sales_source_profile(settings).source_namespace
    order = session.scalar(
        select(CommerceOrder)
        .where(CommerceOrder.source_namespace == ns, CommerceOrder.public_id == order_public_id)
        .with_for_update()
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng.")
    expected_env_mode: VnpayEnvMode = "live" if order.environment_mode == "LIVE_PRODUCTION" else "sandbox"
    if env_mode != expected_env_mode:
        raise AppServiceError(
            409,
            "ENV_MODE_MISMATCH",
            "Môi trường hoàn tiền không khớp với môi trường gốc của đơn hàng.",
        )
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    loc = session.get(OrgLocation, order.fulfilling_location_id)
    if loc is not None:
        assert_location_id_permitted(scope, loc.public_id)
    existing = session.scalar(
        select(CommerceRefund).where(
            CommerceRefund.source_namespace == order.source_namespace,
            CommerceRefund.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        return {
            "refund_id": existing.public_id,
            "status": existing.status,
            "amount_vnd": int(existing.amount_vnd),
            "idempotent_replay": True,
        }
    committed_or_inflight = Decimal(
        session.scalar(
            select(func.coalesce(func.sum(CommerceRefund.amount_vnd), 0)).where(
                CommerceRefund.order_id == order.id,
                CommerceRefund.status.in_(
                    ("APPROVED_PENDING_PROVIDER", "APPROVED_PENDING_MANUAL_PAYOUT", "PROVIDER_PROCESSING", "REFUNDED")
                ),
            )
        )
        or 0
    )
    remaining = Decimal(order.paid_amount_vnd) - max(Decimal(order.refunded_amount_vnd), committed_or_inflight)
    req_amount = Decimal(amount_vnd)
    if req_amount <= 0 or req_amount > remaining:
        raise AppServiceError(
            422,
            "REFUND_EXCEEDS_REMAINING_PAID",
            f"Số tiền hoàn ({amount_vnd:,} ₫) vượt quá số tiền thực nhận còn lại ({int(max(Decimal('0'), remaining)):,} ₫).".replace(",", "."),
        )
    paid_attempt = session.scalar(
        select(CommercePaymentAttempt)
        .where(
            CommercePaymentAttempt.order_id == order.id,
            CommercePaymentAttempt.status.in_(("PAID", "DUPLICATE_PAID_EXCEPTION", "LATE_PAID_EXCEPTION")),
        )
        .order_by(CommercePaymentAttempt.confirmed_at.desc())
        .limit(1)
    )
    manual_btr = session.scalar(
        select(CommerceBankTransferRequest)
        .where(
            CommerceBankTransferRequest.order_id == order.id,
            CommerceBankTransferRequest.status.in_(("VERIFIED_PAID", "RECONCILIATION_REQUIRED")),
            CommerceBankTransferRequest.received_amount_vnd.is_not(None),
            CommerceBankTransferRequest.received_amount_vnd > 0,
        )
        .order_by(CommerceBankTransferRequest.verified_at.desc())
        .limit(1)
    )
    is_manual_channel = paid_attempt is None and (
        manual_btr is not None or order.selected_payment_method == "BANK_TRANSFER_MANUAL"
    )
    prior_on_attempt = Decimal("0")
    if paid_attempt is not None:
        prior_on_attempt = Decimal(
            session.scalar(
                select(func.coalesce(func.sum(CommerceRefund.amount_vnd), 0)).where(
                    CommerceRefund.payment_attempt_id == paid_attempt.id,
                    CommerceRefund.status.in_(
                        ("APPROVED_PENDING_PROVIDER", "APPROVED_PENDING_MANUAL_PAYOUT", "PROVIDER_PROCESSING", "REFUNDED")
                    ),
                )
            )
            or 0
        )
        if req_amount > (Decimal(paid_attempt.amount_vnd) - prior_on_attempt):
            raise AppServiceError(
                422,
                "REFUND_EXCEEDS_ATTEMPT_CAP",
                "Số tiền hoàn vượt quá số dư còn lại của giao dịch thanh toán gốc.",
            )
    ret_req = (
        session.scalar(
            select(CommerceReturnRequest).where(
                CommerceReturnRequest.source_namespace == ns,
                CommerceReturnRequest.order_id == order.id,
                CommerceReturnRequest.public_id == return_request_public_id,
            )
        )
        if return_request_public_id
        else None
    )
    if return_request_public_id and ret_req is None:
        raise AppServiceError(404, "RETURN_NOT_FOUND", "Không tìm thấy yêu cầu hoàn trả thuộc đơn hàng này.")
    now = _now()
    refund_type = (
        "02"
        if (
            (paid_attempt is not None and prior_on_attempt == 0 and req_amount == Decimal(paid_attempt.amount_vnd))
            or (is_manual_channel and req_amount == Decimal(order.paid_amount_vnd) and Decimal(order.refunded_amount_vnd) == 0)
        )
        else "03"
    )
    vnp_req_id = f"{'MRF' if is_manual_channel else 'RF'}{secrets.token_hex(8).upper()}"
    refund = CommerceRefund(
        public_id=f"cref_{secrets.token_hex(10)}",
        tenant_id=order.tenant_id,
        source_namespace=order.source_namespace,
        order_id=order.id,
        payment_attempt_id=paid_attempt.id if paid_attempt else None,
        return_request_id=ret_req.id if ret_req else None,
        refund_type="FULL" if refund_type == "02" else "PARTIAL",
        refund_channel="BANK_TRANSFER_MANUAL" if is_manual_channel else "VNPAY",
        amount_vnd=req_amount,
        reason_vi=reason_vi.strip()[:255],
        status="APPROVED_PENDING_MANUAL_PAYOUT" if is_manual_channel else "APPROVED_PENDING_PROVIDER",
        vnp_request_id=vnp_req_id,
        requested_by_user_id=current_user.id,
        approved_by_user_id=current_user.id,
        step_up_verified_at=now,
        idempotency_key=idempotency_key,
        created_at=now,
        updated_at=now,
    )
    session.add(refund)
    order.payment_status = "REFUND_PENDING"
    order.updated_at = now
    session.flush()

    # Never invoke VNPAY Refund API for money transferred directly to the store's bank account!
    if is_manual_channel:
        summary_vi = (
            f"Đã duyệt hoàn tiền chuyển khoản thủ công {amount_vnd:,} ₫ cho đơn {order.order_code} "
            "(chờ thực hiện chuyển trả và ghi nhận chứng từ)."
        ).replace(",", ".")
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="STAFF",
                actor_ref_id=current_user.username,
                event_type="MANUAL_REFUND_APPROVED",
                summary_vi=summary_vi,
                created_at=now,
            )
        )
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="APPROVAL",
            event_action="MANUAL_REFUND_APPROVED",
            summary_vi=summary_vi,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            location_id=order.fulfilling_location_id,
            target_type="COMMERCE_ORDER",
            target_id=order.public_id,
            outcome="SUCCEEDED",
            details={
                "refund_id": refund.public_id,
                "order_code": order.order_code,
                "refund_channel": "BANK_TRANSFER_MANUAL",
                "amount_vnd": int(req_amount),
                "status": refund.status,
            },
            now=now,
        )
        session.commit()
        return {
            "refund_id": refund.public_id,
            "refund_channel": refund.refund_channel,
            "status": refund.status,
            "amount_vnd": int(refund.amount_vnd),
            "provider_configured": False,
            "idempotent_replay": False,
        }

    # Call VNPAY Refund API if configured & attempt exists; otherwise honestly stay APPROVED_PENDING_PROVIDER!
    try:
        config = resolve_vnpay_config(settings, env_mode=expected_env_mode)
    except AppServiceError:
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="STAFF",
                actor_ref_id=current_user.username,
                event_type="REFUND_APPROVED_PENDING_PROVIDER",
                summary_vi=f"Đã duyệt hoàn tiền {amount_vnd:,} ₫ (chờ cấu hình API hoàn tiền VNPAY).".replace(",", "."),
                created_at=now,
            )
        )
        session.commit()
        return {
            "refund_id": refund.public_id,
            "status": refund.status,
            "amount_vnd": int(refund.amount_vnd),
            "provider_configured": False,
            "idempotent_replay": False,
        }

    if paid_attempt is not None:
        rf_payload = build_refund_payload(
            config,
            request_id=vnp_req_id,
            transaction_type=refund_type,  # type: ignore[arg-type]
            vnp_txn_ref=paid_attempt.vnp_txn_ref,
            amount_vnd=req_amount,
            vnp_transaction_date=paid_attempt.vnp_create_date,
            created_by=current_user.username,
            create_date=now,
            order_info=reason_vi,
            vnp_transaction_no=paid_attempt.vnp_transaction_no or "",
        )
        with httpx.Client(timeout=20.0, transport=http_transport) as client:
            res = client.post(config.api_url, json=rf_payload)
            res.raise_for_status()
            body = res.json()
        if not verify_refund_response(body, config, expected_txn_ref=paid_attempt.vnp_txn_ref):
            refund.status = "PROVIDER_PROCESSING"
            session.commit()
            raise AppServiceError(502, "VNPAY_REFUND_BAD_SIGNATURE", "Phản hồi hoàn tiền VNPAY không hợp lệ chữ ký.")
        rc = str(body.get("vnp_ResponseCode") or "")
        tx_st = str(body.get("vnp_TransactionStatus") or "")
        refund.vnp_response_code = rc
        refund.vnp_transaction_status = tx_st
        refund.vnp_transaction_no = str(body.get("vnp_TransactionNo") or "") or None
        if rc == "00" and tx_st == "00":
            refund.status = "REFUNDED"
            refund.completed_at = now
            order.refunded_amount_vnd = Decimal(order.refunded_amount_vnd) + req_amount
            order.payment_status = (
                "REFUNDED" if order.refunded_amount_vnd >= order.paid_amount_vnd else "PARTIALLY_REFUNDED"
            )
        elif rc == "94" or tx_st in ("05", "06"):
            # Duplicate / in-progress at provider: never retry blindly or double-refund!
            refund.status = "PROVIDER_PROCESSING"
        else:
            refund.status = "REJECTED_BY_PROVIDER"
            order.payment_status = (
                "PARTIALLY_REFUNDED" if order.refunded_amount_vnd > 0 else "PAID"
            )
        refund.updated_at = now

    session.commit()
    return {
        "refund_id": refund.public_id,
        "status": refund.status,
        "amount_vnd": int(refund.amount_vnd),
        "vnp_response_code": refund.vnp_response_code,
        "vnp_transaction_status": refund.vnp_transaction_status,
        "provider_configured": True,
        "idempotent_replay": False,
    }
