"""Refunds of online orders.

A refund request is saved and committed before the payment gateway hears about it, so a lost answer or a stopped
process never hides a request that may already have moved money:

1. ``_save_request`` checks the limits under the order lock, stores the request with its gateway id and commits.
2. ``_claim_for_sending`` commits "sent, result unknown". Only one caller can claim, so a request is sent at most once.
3. The gateway is called with no database transaction open.
4. ``_store_answer`` records an answer that proves something. Anything else leaves the result unknown.

VNPAY documents no lookup of a single refund and no replay protection by request id. A request whose result is
unknown therefore keeps its share of the limit until a person records what the gateway's own records show.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
import json
import logging
import secrets
from typing import Any

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import verify_step_up_credentials
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceOrder,
    CommerceOrderEvent,
    CommercePaymentAttempt,
    CommerceRefund,
    CommerceReturnRequest,
)
from app.modules.commerce.order_money import (
    COMMITTED_REFUND_STATUSES,
    OPEN_REFUND_STATUSES,
    UNDECIDED,
    WAITING_FOR_MONEY,
    close_money_notices_in_tx,
    read_order_money,
    settled_payment_status,
)
from app.modules.commerce.payment_service import _now, ask_payment_status
from app.modules.commerce.schemas import AdminRefundReconcileRequest
from app.modules.commerce.vnpay import (
    VnpayCommerceConfig,
    VnpayEnvMode,
    build_refund_payload,
    resolve_vnpay_config,
    verify_refund_response,
)
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile

logger = logging.getLogger(__name__)

NOT_SENT = "APPROVED_PENDING_PROVIDER"
UNKNOWN = "PROVIDER_UNKNOWN"
PROCESSING = "PROVIDER_PROCESSING"
WAITING_FOR_PAYOUT = "APPROVED_PENDING_MANUAL_PAYOUT"
REFUNDED = "REFUNDED"
REJECTED = "REJECTED_BY_PROVIDER"
NOT_REFUNDED = "FAILED"

GATEWAY_TIMEOUT_SECONDS = 20.0
# A request this young may still be waiting for its answer, so nobody can settle it by hand yet.
SENDING_WINDOW = timedelta(seconds=60)
# VNPAY's own words for these: wrong merchant, wrong format, payment not found, payment failed, wrong checksum.
_REFUSED_CODES = frozenset({"02", "03", "91", "95", "97"})
_REFUND_EVENT_TYPES = (
    "REFUND_APPROVED_PENDING_PROVIDER",
    "REFUND_SENT_TO_PROVIDER",
    "REFUND_COMPLETED",
    "REFUND_PROCESSING",
    "REFUND_REJECTED",
    "REFUND_CANCELLED",
    "MANUAL_REFUND_APPROVED",
    "MANUAL_REFUND_COMPLETED",
)


def _vnd(amount: Decimal | int) -> str:
    return f"{int(amount):,} ₫".replace(",", ".")


def committed_refund_vnd(session: Session, *, order_id: int, return_request_id: int | None = None) -> Decimal:
    """Money already refunded or promised by an approved refund, for one order or one return request of it."""
    stmt = select(func.coalesce(func.sum(CommerceRefund.amount_vnd), 0)).where(
        CommerceRefund.order_id == order_id,
        CommerceRefund.status.in_(COMMITTED_REFUND_STATUSES),
    )
    if return_request_id is not None:
        stmt = stmt.where(CommerceRefund.return_request_id == return_request_id)
    return Decimal(session.scalar(stmt) or 0)


def refresh_order_payment_status(session: Session, order: CommerceOrder, *, now: datetime) -> None:
    session.flush()
    waiting = session.scalar(
        select(CommerceRefund.id)
        .where(CommerceRefund.order_id == order.id, CommerceRefund.status.in_(OPEN_REFUND_STATUSES))
        .limit(1)
    )
    if waiting is not None:
        order.payment_status = "REFUND_PENDING"
        order.updated_at = now
        return
    if order.order_status == "EXCEPTION_REVIEW" and not order.stock_deducted and order.refunded_amount_vnd >= order.paid_amount_vnd > 0:
        # Every đồng went back before anybody accepted the order, so there is nothing left to decide.
        from app.modules.commerce.fulfillment_service import cancel_unpaid_order_in_tx

        cancel_unpaid_order_in_tx(
            session,
            order=order,
            release_reason="REFUNDED_IN_FULL",
            cancel_reason=order.cancel_reason or "Đã hoàn lại toàn bộ tiền cho khách",
            actor_user_id=None,
            now=now,
        )
    money = read_order_money(session, order)
    order.payment_status = settled_payment_status(order, money)
    if Decimal(order.refunded_amount_vnd or 0) > Decimal("0") and order.payment_status in ("PARTIALLY_REFUNDED", "REFUNDED"):
        from app.modules.commerce.loyalty_service import clawback_points_for_refund_in_tx

        clawback_points_for_refund_in_tx(session, order=order, now=now)
    if order.order_status not in UNDECIDED and money.to_return == 0:
        session.flush()
        close_money_notices_in_tx(session, order=order, note="Đã hoàn xong số tiền phải trả lại khách.", user_id=None, now=now)
    order.updated_at = now


def add_refund_event(
    session: Session,
    *,
    order: CommerceOrder,
    refund: CommerceRefund,
    event_type: str,
    summary_vi: str,
    actor: AuthUserPublic | None,
    now: datetime,
) -> None:
    """One line in the order's timeline. Customers can read it, so it never carries staff notes."""
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="STAFF" if actor is not None else "PROVIDER",
            actor_ref_id=actor.username if actor is not None else None,
            event_type=event_type,
            summary_vi=summary_vi[:300],
            details_json=json.dumps({"refund_id": refund.public_id}),
            created_at=now,
        )
    )


def _audit(
    session: Session,
    *,
    order: CommerceOrder,
    refund: CommerceRefund,
    action: str,
    summary_vi: str,
    actor: AuthUserPublic | None,
    now: datetime,
    **details: Any,
) -> None:
    record_central_audit_event(
        session,
        source_namespace=order.source_namespace,
        event_domain="APPROVAL",
        event_action=action,
        summary_vi=summary_vi[:300],
        actor_user_id=actor.id if actor is not None else None,
        actor_username=actor.username if actor is not None else None,
        actor_role=actor.role if actor is not None else "system",
        location_id=order.fulfilling_location_id,
        target_type="COMMERCE_ORDER",
        target_id=order.public_id,
        outcome="SUCCEEDED",
        details={
            "refund_id": refund.public_id,
            "order_code": order.order_code,
            "refund_channel": refund.refund_channel,
            "amount_vnd": int(refund.amount_vnd),
            "status": refund.status,
            **details,
        },
        now=now,
    )


def _authorize(
    session: Session, *, settings: Settings, user: AuthUserPublic, current_password: str, mfa_code: str | None
) -> None:
    if not (user.is_admin or "commerce_refunds:approve" in user.permissions):
        raise AppServiceError(403, "REFUND_APPROVAL_DENIED", "Tài khoản không có quyền phê duyệt hoàn tiền trực tuyến.")
    verify_step_up_credentials(
        session, settings=settings, user_id=user.id, current_password=current_password, mfa_code=mfa_code
    )


def _assert_branch(session: Session, *, user: AuthUserPublic, order: CommerceOrder) -> None:
    scope = resolve_user_location_scope_from_session(session, current_user=user, source_namespace=order.source_namespace)
    loc = session.get(OrgLocation, order.fulfilling_location_id)
    if loc is not None:
        assert_location_id_permitted(scope, loc.public_id)


def lock_order_and_refund(
    session: Session, *, settings: Settings, refund_public_id: str
) -> tuple[CommerceOrder, CommerceRefund]:
    """Lock in the same order as payment, cancellation and approval: the order first, then its refund."""
    ns = resolve_sales_source_profile(settings).source_namespace
    order_id = session.scalar(
        select(CommerceRefund.order_id).where(
            CommerceRefund.source_namespace == ns, CommerceRefund.public_id == refund_public_id
        )
    )
    if order_id is None:
        raise AppServiceError(404, "REFUND_NOT_FOUND", "Không tìm thấy phiếu hoàn tiền.")
    order = session.scalar(select(CommerceOrder).where(CommerceOrder.id == order_id).with_for_update())
    refund = session.scalar(
        select(CommerceRefund).where(CommerceRefund.public_id == refund_public_id).with_for_update()
    )
    if order is None or refund is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng liên quan.")
    return order, refund


def _env_mode(label: str) -> VnpayEnvMode:
    return "live" if label == "LIVE_PRODUCTION" else "sandbox"


def _choose_money_source(
    session: Session, *, order: CommerceOrder, amount: Decimal
) -> tuple[CommercePaymentAttempt | None, Decimal]:
    """The VNPAY payment to refund and what it already returns, or no payment when the money came by bank transfer."""
    returned_by_attempt: dict[int | None, Decimal] = {
        attempt_id: Decimal(total)
        for attempt_id, total in session.execute(
            select(CommerceRefund.payment_attempt_id, func.sum(CommerceRefund.amount_vnd))
            .where(CommerceRefund.order_id == order.id, CommerceRefund.status.in_(COMMITTED_REFUND_STATUSES))
            .group_by(CommerceRefund.payment_attempt_id)
        )
    }
    attempts = list(
        session.scalars(
            select(CommercePaymentAttempt)
            .where(
                CommercePaymentAttempt.order_id == order.id,
                CommercePaymentAttempt.status.in_(("PAID", "DUPLICATE_PAID_EXCEPTION", "LATE_PAID_EXCEPTION")),
            )
            .order_by(CommercePaymentAttempt.confirmed_at.desc(), CommercePaymentAttempt.id.desc())
        )
    )
    left_by_attempt = [(a, returned_by_attempt.get(a.id, Decimal("0"))) for a in attempts]
    for attempt, returned in left_by_attempt:
        if amount <= Decimal(attempt.amount_vnd) - returned:
            return attempt, returned
    received_by_transfer = Decimal(
        session.scalar(
            select(func.coalesce(func.sum(CommerceBankTransferRequest.received_amount_vnd), 0)).where(
                CommerceBankTransferRequest.order_id == order.id,
                CommerceBankTransferRequest.status.in_(("VERIFIED_PAID", "RECONCILIATION_REQUIRED")),
            )
        )
        or 0
    )
    returned_by_transfer = returned_by_attempt.get(None, Decimal("0"))
    if not attempts or amount <= received_by_transfer - returned_by_transfer:
        return None, returned_by_transfer
    most = max(
        received_by_transfer - returned_by_transfer, *(Decimal(a.amount_vnd) - r for a, r in left_by_attempt)
    )
    raise AppServiceError(
        422,
        "REFUND_EXCEEDS_ATTEMPT_CAP",
        "Mỗi lệnh hoàn chỉ trả lại qua một giao dịch thanh toán gốc. "
        f"Giao dịch còn nhiều nhất của đơn này hoàn được {_vnd(max(Decimal('0'), most))}.",
    )


def _save_request(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    order_public_id: str,
    amount_vnd: int,
    reason_vi: str,
    idempotency_key: str,
    current_password: str,
    mfa_code: str | None,
    return_request_public_id: str | None,
    env_mode: VnpayEnvMode,
) -> tuple[str, bool]:
    """Approve one refund and commit it. Returns its id and whether the same request had been saved before."""
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        _authorize(
            session, settings=settings, user=current_user, current_password=current_password, mfa_code=mfa_code
        )
        order = session.scalar(
            select(CommerceOrder)
            .where(CommerceOrder.source_namespace == ns, CommerceOrder.public_id == order_public_id)
            .with_for_update()
        )
        if order is None:
            raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng.")
        if env_mode != _env_mode(order.environment_mode):
            raise AppServiceError(
                409, "ENV_MODE_MISMATCH", "Môi trường hoàn tiền không khớp với môi trường gốc của đơn hàng."
            )
        _assert_branch(session, user=current_user, order=order)
        ret_req = None
        if return_request_public_id:
            ret_req = session.scalar(
                select(CommerceReturnRequest)
                .where(
                    CommerceReturnRequest.source_namespace == ns,
                    CommerceReturnRequest.order_id == order.id,
                    CommerceReturnRequest.public_id == return_request_public_id,
                )
                .with_for_update()
            )
            if ret_req is None:
                raise AppServiceError(404, "RETURN_NOT_FOUND", "Không tìm thấy yêu cầu hoàn trả thuộc đơn hàng này.")
        key_reused = AppServiceError(
            409,
            "IDEMPOTENCY_KEY_REUSED",
            "Mã thao tác này đã dùng cho một lệnh hoàn tiền khác. Vui lòng tải lại trang và thử lại.",
        )
        existing = session.scalar(
            select(CommerceRefund).where(
                CommerceRefund.source_namespace == ns, CommerceRefund.idempotency_key == idempotency_key
            )
        )
        if existing is not None:
            if (
                existing.order_id != order.id
                or int(existing.amount_vnd) != int(amount_vnd)
                or existing.return_request_id != (ret_req.id if ret_req is not None else None)
            ):
                raise key_reused
            return existing.public_id, True

        amount = Decimal(amount_vnd)
        if order.order_status in WAITING_FOR_MONEY:
            raise AppServiceError(
                409,
                "MONEY_DECISION_REQUIRED",
                "Đơn đang giữ hàng và chưa được xác nhận. Hãy xác nhận đơn hoặc hủy đơn trước khi hoàn tiền.",
            )
        if ret_req is not None:
            _check_return_limit(session, order=order, ret_req=ret_req, amount=amount)
        remaining = Decimal(order.paid_amount_vnd) - max(
            Decimal(order.refunded_amount_vnd), committed_refund_vnd(session, order_id=order.id)
        )
        if amount <= 0 or amount > remaining:
            raise AppServiceError(
                422,
                "REFUND_EXCEEDS_REMAINING_PAID",
                f"Số tiền hoàn ({_vnd(amount)}) vượt quá số tiền thực nhận còn lại ({_vnd(max(Decimal('0'), remaining))}).",
            )
        attempt, already_returned = _choose_money_source(session, order=order, amount=amount)
        if attempt is not None:
            unclear = session.scalar(
                select(CommerceRefund)
                .where(CommerceRefund.payment_attempt_id == attempt.id, CommerceRefund.status == UNKNOWN)
                .limit(1)
            )
            if unclear is not None:
                raise AppServiceError(
                    409,
                    "REFUND_RESULT_UNKNOWN",
                    f"Đơn này có lệnh hoàn {_vnd(unclear.amount_vnd)} chưa xác định kết quả. "
                    "Hãy kiểm tra và ghi nhận kết quả lệnh đó trước khi tạo lệnh mới.",
                )
        now = _now()
        source_total = Decimal(attempt.amount_vnd if attempt is not None else order.paid_amount_vnd)
        refund = CommerceRefund(
            public_id=f"cref_{secrets.token_hex(10)}",
            tenant_id=order.tenant_id,
            source_namespace=ns,
            order_id=order.id,
            payment_attempt_id=attempt.id if attempt is not None else None,
            return_request_id=ret_req.id if ret_req is not None else None,
            refund_type="FULL" if already_returned == 0 and amount == source_total else "PARTIAL",
            refund_channel="VNPAY" if attempt is not None else "BANK_TRANSFER_MANUAL",
            amount_vnd=amount,
            reason_vi=reason_vi.strip()[:255],
            status=NOT_SENT if attempt is not None else WAITING_FOR_PAYOUT,
            vnp_request_id=f"{'RF' if attempt is not None else 'MRF'}{secrets.token_hex(8).upper()}",
            requested_by_user_id=current_user.id,
            approved_by_user_id=current_user.id,
            step_up_verified_at=now,
            idempotency_key=idempotency_key,
            created_at=now,
            updated_at=now,
        )
        session.add(refund)
        try:
            session.flush()
        except IntegrityError as exc:  # the same key was saved for another order at the same moment
            session.rollback()
            raise key_reused from exc
        order.payment_status = "REFUND_PENDING"
        order.updated_at = now
        if attempt is None:
            action, summary = "MANUAL_REFUND_APPROVED", (
                f"Đã duyệt hoàn tiền chuyển khoản thủ công {_vnd(amount)} cho đơn {order.order_code} "
                "(chờ thực hiện chuyển trả và ghi nhận chứng từ)."
            )
        else:
            action, summary = "REFUND_APPROVED_PENDING_PROVIDER", (
                f"Đã duyệt hoàn tiền {_vnd(amount)} qua VNPAY cho đơn {order.order_code}, chờ gửi tới cổng thanh toán."
            )
        add_refund_event(
            session, order=order, refund=refund, event_type=action, summary_vi=summary, actor=current_user, now=now
        )
        _audit(session, order=order, refund=refund, action=action, summary_vi=summary, actor=current_user, now=now)
        session.commit()
        return refund.public_id, False


def _check_return_limit(
    session: Session, *, order: CommerceOrder, ret_req: CommerceReturnRequest, amount: Decimal
) -> None:
    if ret_req.status != "QC_COMPLETED":
        raise AppServiceError(
            409, "RETURN_NOT_APPROVED", "Yêu cầu hủy/hoàn trả chưa được kiểm hàng và duyệt nên chưa thể hoàn tiền."
        )
    left = Decimal(ret_req.approved_refund_vnd) - committed_refund_vnd(
        session, order_id=order.id, return_request_id=ret_req.id
    )
    if left <= 0:
        raise AppServiceError(
            409,
            "RETURN_ALREADY_REFUNDED",
            "Yêu cầu này đã được hoàn hết số tiền đã duyệt hoặc không có khoản nào được duyệt hoàn.",
        )
    if amount > left:
        raise AppServiceError(
            422,
            "REFUND_EXCEEDS_APPROVED_RETURN",
            f"Số tiền hoàn ({_vnd(amount)}) vượt quá số còn được hoàn theo kết quả kiểm hàng ({_vnd(left)}).",
        )


def _claim_for_sending(settings: Settings, refund_public_id: str) -> bool:
    """Commit "sent, result unknown" before the call. False when the request was already sent or settled."""
    now = _now()
    with session_scope(settings) as session:
        claimed = session.scalar(
            update(CommerceRefund)
            .where(
                CommerceRefund.public_id == refund_public_id,
                CommerceRefund.status == NOT_SENT,
                CommerceRefund.payment_attempt_id.is_not(None),
            )
            .values(
                status=UNKNOWN,
                provider_sent_at=now,
                status_note_vi="Đã gửi lệnh, chưa nhận được kết quả từ cổng thanh toán.",
                updated_at=now,
            )
            .returning(CommerceRefund.id)
        )
        if claimed is None:
            return False
        refund = session.get(CommerceRefund, claimed)
        order = session.get(CommerceOrder, refund.order_id) if refund is not None else None
        if refund is None or order is None:
            return False
        add_refund_event(
            session,
            order=order,
            refund=refund,
            event_type="REFUND_SENT_TO_PROVIDER",
            summary_vi=f"Đã gửi lệnh hoàn {_vnd(refund.amount_vnd)} tới cổng thanh toán, đang chờ kết quả.",
            actor=None,
            now=now,
        )
        session.commit()
        return True


def _ask_gateway(
    config: VnpayCommerceConfig, payload: dict[str, str], http_transport: httpx.BaseTransport | None
) -> dict[str, Any] | None:
    """Send the saved request once. None whenever the answer cannot be read, which never means the refund failed."""
    try:
        with httpx.Client(timeout=GATEWAY_TIMEOUT_SECONDS, transport=http_transport) as client:
            res = client.post(config.api_url, json=payload)
        body = res.json() if res.status_code == 200 else None
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Refund request %s has no readable answer (%s)", payload["vnp_RequestId"], type(exc).__name__)
        return None
    if body is None:
        logger.warning("Refund request %s got HTTP %s", payload["vnp_RequestId"], res.status_code)
    return body if isinstance(body, dict) else None


def read_refund_answer(
    body: dict[str, Any] | None, *, config: VnpayCommerceConfig, txn_ref: str, amount_vnd: Decimal
) -> tuple[str, str]:
    """What an answer proves about this refund: a state and a sentence for staff."""
    if body is None:
        return UNKNOWN, "Cổng thanh toán không trả lời hoặc trả lời không đọc được."
    if not verify_refund_response(body, config, expected_txn_ref=txn_ref):
        return UNKNOWN, "Trả lời của cổng thanh toán không xác thực được."
    code = str(body.get("vnp_ResponseCode") or "")
    state = str(body.get("vnp_TransactionStatus") or "")
    if code in _REFUSED_CODES:
        return REJECTED, f"VNPAY từ chối lệnh hoàn (mã {code})."
    if code == "94":
        return PROCESSING, "VNPAY báo giao dịch này đã có yêu cầu hoàn và đang được xử lý (mã 94)."
    if code != "00":
        return UNKNOWN, f"VNPAY trả mã {code or 'trống'}, chưa cho biết lệnh hoàn đã được nhận hay chưa."
    if str(body.get("vnp_TransactionType") or "") not in ("02", "03"):
        return UNKNOWN, "Trả lời của VNPAY không nói về một lệnh hoàn tiền."
    if str(body.get("vnp_Amount") or "") != str(int(amount_vnd) * 100):
        return UNKNOWN, "Số tiền trong trả lời của VNPAY không khớp với lệnh hoàn."
    if state == "00":
        return REFUNDED, "VNPAY xác nhận đã hoàn tiền."
    if state in ("05", "06"):
        return PROCESSING, (
            "VNPAY đang xử lý lệnh hoàn." if state == "05" else "VNPAY đã chuyển lệnh hoàn sang ngân hàng."
        )
    if state == "09":
        return REJECTED, "VNPAY báo lệnh hoàn bị từ chối (trạng thái 09)."
    return UNKNOWN, f"VNPAY đã nhận lệnh nhưng trả trạng thái {state or 'trống'}, chưa rõ kết quả."


def _settle(
    session: Session, *, order: CommerceOrder, refund: CommerceRefund, status: str, note_vi: str, now: datetime
) -> None:
    """Move an unsettled refund to its next state. The order's refunded total grows here and only once."""
    refund.status = status
    refund.status_note_vi = note_vi[:300]
    refund.updated_at = now
    if status == REFUNDED:
        refund.completed_at = now
        order.refunded_amount_vnd = Decimal(order.refunded_amount_vnd) + Decimal(refund.amount_vnd)
    refresh_order_payment_status(session, order, now=now)


_ANSWER_EVENTS = {
    REFUNDED: ("REFUND_COMPLETED", "Đã hoàn {amount} qua VNPAY."),
    PROCESSING: ("REFUND_PROCESSING", "Cổng thanh toán đang xử lý khoản hoàn {amount}."),
    REJECTED: ("REFUND_REJECTED", "Cổng thanh toán từ chối lệnh hoàn {amount}. Cửa hàng sẽ xử lý lại."),
}


def _store_answer(settings: Settings, refund_public_id: str, body: dict[str, Any] | None, status: str, note: str) -> None:
    now = _now()
    with session_scope(settings) as session:
        order, refund = lock_order_and_refund(session, settings=settings, refund_public_id=refund_public_id)
        if refund.status != UNKNOWN:  # a person settled it while the answer was on its way
            logger.warning("Refund %s was settled before the gateway answered with %s", refund.public_id, status)
            return
        if body is not None and status != UNKNOWN:
            refund.vnp_response_code = str(body.get("vnp_ResponseCode") or "")[:4] or None
            refund.vnp_transaction_status = str(body.get("vnp_TransactionStatus") or "")[:4] or None
            refund.vnp_transaction_no = str(body.get("vnp_TransactionNo") or "")[:24] or None
        _settle(session, order=order, refund=refund, status=status, note_vi=note, now=now)
        if status in _ANSWER_EVENTS:
            event_type, wording = _ANSWER_EVENTS[status]
            summary = wording.format(amount=_vnd(refund.amount_vnd))
            add_refund_event(
                session, order=order, refund=refund, event_type=event_type, summary_vi=summary, actor=None, now=now
            )
            _audit(
                session,
                order=order,
                refund=refund,
                action=event_type,
                summary_vi=summary,
                actor=None,
                now=now,
                response_code=refund.vnp_response_code,
                transaction_status=refund.vnp_transaction_status,
            )
        session.commit()


def _send(
    settings: Settings, refund_public_id: str, *, http_transport: httpx.BaseTransport | None
) -> None:
    """Send a saved request that was never sent. Does nothing when another caller already did."""
    with session_scope(settings) as session:
        row = session.execute(
            select(CommerceRefund, CommercePaymentAttempt, AuthUser.username)
            .join(CommercePaymentAttempt, CommercePaymentAttempt.id == CommerceRefund.payment_attempt_id)
            .join(AuthUser, AuthUser.id == CommerceRefund.approved_by_user_id)
            .where(CommerceRefund.public_id == refund_public_id)
        ).one_or_none()
        if row is None:
            raise AppServiceError(
                409, "REFUND_WITHOUT_PAYMENT", "Lệnh hoàn này không gắn với giao dịch VNPAY nào nên không gửi được."
            )
        refund, attempt, approver = row
        config = resolve_vnpay_config(settings, env_mode=_env_mode(attempt.environment_mode))
        amount, txn_ref = Decimal(refund.amount_vnd), attempt.vnp_txn_ref
        payload = build_refund_payload(
            config,
            request_id=refund.vnp_request_id,
            transaction_type="02" if refund.refund_type == "FULL" else "03",
            vnp_txn_ref=txn_ref,
            amount_vnd=amount,
            vnp_transaction_date=attempt.vnp_create_date,
            created_by=approver,
            create_date=_now(),
            order_info=refund.reason_vi,
            vnp_transaction_no=attempt.vnp_transaction_no or "",
        )
    if not _claim_for_sending(settings, refund_public_id):
        return
    body = _ask_gateway(config, payload, http_transport)
    status, note = read_refund_answer(body, config=config, txn_ref=txn_ref, amount_vnd=amount)
    try:
        _store_answer(settings, refund_public_id, body, status, note)
    except (AppServiceError, SQLAlchemyError):
        # The request stays "result unknown" in the database, which is the truth we can still prove.
        logger.exception("Refund %s was answered with %s but the answer was not stored", refund_public_id, status)


def _describe(settings: Settings, refund_public_id: str, *, replay: bool, configured: bool) -> dict[str, Any]:
    with session_scope(settings) as session:
        refund = session.scalar(select(CommerceRefund).where(CommerceRefund.public_id == refund_public_id))
        if refund is None:
            raise AppServiceError(404, "REFUND_NOT_FOUND", "Không tìm thấy phiếu hoàn tiền.")
        return {
            "refund_id": refund.public_id,
            "refund_channel": refund.refund_channel,
            "status": refund.status,
            "status_note_vi": refund.status_note_vi,
            "amount_vnd": int(refund.amount_vnd),
            "vnp_response_code": refund.vnp_response_code,
            "vnp_transaction_status": refund.vnp_transaction_status,
            "provider_configured": configured,
            "idempotent_replay": replay,
        }


def execute_commerce_refund(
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
    """Approve a refund and, for money that came through VNPAY, send it. Owns its transactions: pass no session."""
    refund_id, replay = _save_request(
        settings=settings,
        current_user=current_user,
        order_public_id=order_public_id,
        amount_vnd=amount_vnd,
        reason_vi=reason_vi,
        idempotency_key=idempotency_key,
        current_password=current_password,
        mfa_code=mfa_code,
        return_request_public_id=return_request_public_id,
        env_mode=env_mode,
    )
    saved = _describe(settings, refund_id, replay=replay, configured=True)
    if saved["refund_channel"] != "VNPAY":
        return saved | {"provider_configured": False}
    if saved["status"] != NOT_SENT:
        return saved
    try:
        _send(settings, refund_id, http_transport=http_transport)
    except AppServiceError as exc:
        if exc.error_code not in ("PAYMENT_PROVIDER_UNCONFIGURED", "REFUND_WITHOUT_PAYMENT"):
            raise
        return saved | {"provider_configured": False}
    return _describe(settings, refund_id, replay=replay, configured=True)


def send_saved_refund(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    refund_public_id: str,
    current_password: str,
    mfa_code: str | None = None,
    http_transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Send a request that was approved but never left, with the gateway id it was saved with."""
    with session_scope(settings) as session:
        _authorize(
            session, settings=settings, user=current_user, current_password=current_password, mfa_code=mfa_code
        )
        order, refund = lock_order_and_refund(session, settings=settings, refund_public_id=refund_public_id)
        _assert_branch(session, user=current_user, order=order)
        if refund.refund_channel != "VNPAY":
            raise AppServiceError(409, "REFUND_CHANNEL_NOT_VNPAY", "Khoản hoàn này không đi qua cổng VNPAY.")
        if refund.status != NOT_SENT:
            raise AppServiceError(
                409, "REFUND_ALREADY_SENT", "Lệnh hoàn này đã được gửi hoặc đã có kết quả nên không gửi lại."
            )
    _send(settings, refund_public_id, http_transport=http_transport)
    return _describe(settings, refund_public_id, replay=False, configured=True)


def check_refund_with_provider(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    refund_public_id: str,
    http_transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Ask VNPAY about the original payment and note the answer. It never settles the refund.

    The query is keyed by the payment, and nothing in the answer says which refund request it describes.
    """
    if not (current_user.is_admin or "commerce_payments:reconcile" in current_user.permissions):
        raise AppServiceError(403, "REFUND_CHECK_DENIED", "Tài khoản không có quyền tra cứu giao dịch hoàn tiền.")
    with session_scope(settings) as session:
        order, refund = lock_order_and_refund(session, settings=settings, refund_public_id=refund_public_id)
        _assert_branch(session, user=current_user, order=order)
        if refund.status not in (UNKNOWN, PROCESSING) or refund.payment_attempt_id is None:
            raise AppServiceError(
                409, "REFUND_NOT_WAITING", "Chỉ tra cứu được lệnh hoàn VNPAY đã gửi và chưa có kết quả."
            )
        attempt = session.get(CommercePaymentAttempt, refund.payment_attempt_id)
        if attempt is None:
            raise AppServiceError(404, "PAYMENT_ATTEMPT_NOT_FOUND", "Không tìm thấy giao dịch thanh toán.")
        config = resolve_vnpay_config(settings, env_mode=_env_mode(attempt.environment_mode))
    body = ask_payment_status(config, attempt, http_transport=http_transport)
    now = _now()
    kind = {"01": "giao dịch thanh toán", "02": "hoàn toàn phần", "03": "hoàn một phần"}.get(
        str(body.get("vnp_TransactionType") or ""), "không rõ loại"
    )
    amount = str(body.get("vnp_Amount") or "")
    note = (
        f"VNPAY trả lời về giao dịch gốc: {kind}, mã {body.get('vnp_ResponseCode') or 'trống'}, "
        f"trạng thái {body.get('vnp_TransactionStatus') or 'trống'}"
        f"{', số tiền ' + _vnd(int(amount) // 100) if amount.isdigit() else ''}. "
        "Thông tin này chưa đủ để kết luận lệnh hoàn; cần đối chiếu trên trang quản lý của VNPAY."
    )
    with session_scope(settings) as session:
        order, refund = lock_order_and_refund(session, settings=settings, refund_public_id=refund_public_id)
        refund.provider_checked_at = now
        if refund.status in (UNKNOWN, PROCESSING):
            refund.status_note_vi = note[:300]
        _audit(
            session,
            order=order,
            refund=refund,
            action="REFUND_CHECKED_WITH_PROVIDER",
            summary_vi=f"Đã tra cứu VNPAY cho lệnh hoàn của đơn {order.order_code}.",
            actor=current_user,
            now=now,
            response_code=str(body.get("vnp_ResponseCode") or ""),
            transaction_status=str(body.get("vnp_TransactionStatus") or ""),
            transaction_type=str(body.get("vnp_TransactionType") or ""),
        )
        session.commit()
    return _describe(settings, refund_public_id, replay=False, configured=True)


def reconcile_refund(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    refund_public_id: str,
    payload: AdminRefundReconcileRequest,
) -> dict[str, Any]:
    """Record what a person proved about a VNPAY refund the gateway left open, or drop one that was never sent."""
    now = _now()
    evidence = (payload.evidence_reference or "").strip()
    with session_scope(settings) as session:
        _authorize(
            session,
            settings=settings,
            user=current_user,
            current_password=payload.current_password,
            mfa_code=payload.mfa_code,
        )
        order, refund = lock_order_and_refund(session, settings=settings, refund_public_id=refund_public_id)
        _assert_branch(session, user=current_user, order=order)
        sent = refund.status in (UNKNOWN, PROCESSING)
        refunded = payload.outcome == "REFUNDED"
        if refund.refund_channel != "VNPAY" or not (sent or (refund.status == NOT_SENT and not refunded)):
            raise AppServiceError(
                409, "REFUND_STATE_INVALID", "Lệnh hoàn này đã có kết quả hoặc chưa được gửi nên không ghi nhận được."
            )
        if refund.status == UNKNOWN and refund.provider_sent_at and refund.provider_sent_at > now - SENDING_WINDOW:
            raise AppServiceError(
                409, "REFUND_STILL_SENDING", "Lệnh hoàn vừa được gửi. Vui lòng chờ một phút rồi ghi nhận kết quả."
            )
        if sent and len(evidence) < 4:
            raise AppServiceError(
                422, "REFUND_EVIDENCE_REQUIRED", "Cần mã giao dịch hoặc chứng từ đối chiếu trên trang quản lý VNPAY."
            )
        refund.payout_reference = evidence or None
        refund.payout_confirmed_by_user_id = current_user.id
        _settle(
            session,
            order=order,
            refund=refund,
            status=REFUNDED if refunded else NOT_REFUNDED,
            note_vi=payload.note_vi.strip(),
            now=now,
        )
        amount = _vnd(refund.amount_vnd)
        if refunded:
            event_type, summary = "REFUND_COMPLETED", f"Đã đối chiếu và xác nhận hoàn {amount} qua VNPAY."
        elif sent:
            event_type, summary = "REFUND_REJECTED", f"Đã đối chiếu: khoản hoàn {amount} chưa được VNPAY thực hiện."
        else:
            event_type, summary = "REFUND_CANCELLED", f"Đã hủy lệnh hoàn {amount} chưa gửi tới cổng thanh toán."
        add_refund_event(
            session, order=order, refund=refund, event_type=event_type, summary_vi=summary, actor=current_user, now=now
        )
        _audit(
            session,
            order=order,
            refund=refund,
            action="REFUND_RECONCILED",
            summary_vi=summary,
            actor=current_user,
            now=now,
            evidence_reference=evidence,
            note=payload.note_vi.strip(),
        )
        session.commit()
    return _describe(settings, refund_public_id, replay=False, configured=True)


def count_unclear_refunds(session: Session, *, source_namespace: str, location_ids: list[int] | None) -> int:
    """Refunds a person has to look at. ``location_ids`` is None for the whole chain."""
    stmt = (
        select(func.count(CommerceRefund.id))
        .join(CommerceOrder, CommerceOrder.id == CommerceRefund.order_id)
        .where(CommerceRefund.source_namespace == source_namespace, _unclear())
    )
    if location_ids is not None:
        stmt = stmt.where(CommerceOrder.fulfilling_location_id.in_(location_ids))
    return int(session.scalar(stmt) or 0)


def _unclear() -> Any:
    return (CommerceRefund.status == NOT_SENT) | (
        (CommerceRefund.status == UNKNOWN) & (CommerceRefund.provider_sent_at <= _now() - SENDING_WINDOW)
    )


def list_refunds(session: Session, *, source_namespace: str, location_ids: list[int] | None) -> list[dict[str, Any]]:
    stmt = (
        select(CommerceRefund, CommerceOrder, CommercePaymentAttempt, CommerceReturnRequest, AuthUser.display_name)
        .join(CommerceOrder, CommerceOrder.id == CommerceRefund.order_id)
        .outerjoin(CommercePaymentAttempt, CommercePaymentAttempt.id == CommerceRefund.payment_attempt_id)
        .outerjoin(CommerceReturnRequest, CommerceReturnRequest.id == CommerceRefund.return_request_id)
        .outerjoin(AuthUser, AuthUser.id == CommerceRefund.approved_by_user_id)
        .where(CommerceRefund.source_namespace == source_namespace)
    )
    if location_ids is not None:
        stmt = stmt.where(CommerceOrder.fulfilling_location_id.in_(location_ids))
    # Whatever still waits for someone comes first, so it cannot fall off the end of the list.
    waiting_first = CommerceRefund.status.in_(OPEN_REFUND_STATUSES).desc()
    rows = session.execute(stmt.order_by(waiting_first, CommerceRefund.created_at.desc()).limit(100)).all()
    order_ids = {order.id for _refund, order, *_rest in rows}
    totals: dict[int, dict[str, int]] = {}
    for order_id, status, amount in session.execute(
        select(CommerceRefund.order_id, CommerceRefund.status, func.sum(CommerceRefund.amount_vnd))
        .where(CommerceRefund.order_id.in_(order_ids))
        .group_by(CommerceRefund.order_id, CommerceRefund.status)
    ):
        totals.setdefault(order_id, {})[status] = int(amount)
    history: dict[str, list[dict[str, str]]] = {}
    for event in session.scalars(
        select(CommerceOrderEvent)
        .where(CommerceOrderEvent.order_id.in_(order_ids), CommerceOrderEvent.event_type.in_(_REFUND_EVENT_TYPES))
        .order_by(CommerceOrderEvent.id)
    ):
        refund_id = json.loads(event.details_json or "{}").get("refund_id")
        if refund_id:
            history.setdefault(refund_id, []).append(
                {"summary_vi": event.summary_vi, "created_at": event.created_at.isoformat()}
            )
    now = _now()
    items = []
    for refund, order, attempt, ret, approver in rows:
        by_status = totals.get(order.id, {})
        pending = sum(by_status.get(s, 0) for s in OPEN_REFUND_STATUSES)
        sending = (
            refund.status == UNKNOWN
            and refund.provider_sent_at is not None
            and refund.provider_sent_at > now - SENDING_WINDOW
        )
        items.append(
            {
                "refund_id": refund.public_id,
                "order_id": order.public_id,
                "order_code": order.order_code,
                "return_request_id": ret.public_id if ret is not None else None,
                "refund_type": refund.refund_type,
                "refund_channel": refund.refund_channel,
                "amount_vnd": int(refund.amount_vnd),
                "status": refund.status,
                "status_note_vi": refund.status_note_vi,
                "is_sending": sending,
                "needs_attention": refund.status == NOT_SENT or (refund.status == UNKNOWN and not sending),
                "reason_vi": refund.reason_vi,
                "request_code": refund.vnp_request_id,
                "payment_reference": attempt.vnp_txn_ref if attempt is not None else None,
                "payment_transaction_no": attempt.vnp_transaction_no if attempt is not None else None,
                "refund_transaction_no": refund.vnp_transaction_no,
                "payout_reference": refund.payout_reference,
                "vnp_response_code": refund.vnp_response_code,
                "vnp_transaction_status": refund.vnp_transaction_status,
                "approved_by": approver,
                "order_paid_vnd": int(order.paid_amount_vnd),
                "order_refunded_vnd": int(order.refunded_amount_vnd),
                "order_pending_vnd": pending,
                "order_remaining_vnd": max(
                    0, int(order.paid_amount_vnd) - max(int(order.refunded_amount_vnd), pending + by_status.get(REFUNDED, 0))
                ),
                "approved_return_vnd": int(ret.approved_refund_vnd) if ret is not None else None,
                "sent_at": refund.provider_sent_at.isoformat() if refund.provider_sent_at else None,
                "checked_at": refund.provider_checked_at.isoformat() if refund.provider_checked_at else None,
                "completed_at": refund.completed_at.isoformat() if refund.completed_at else None,
                "created_at": refund.created_at.isoformat(),
                "updated_at": refund.updated_at.isoformat(),
                "history": history.get(refund.public_id, []),
            }
        )
    return items
