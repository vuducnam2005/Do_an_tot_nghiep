"""Persist and verify sandbox attempts without issuing stock or recognizing revenue."""

from datetime import datetime, timezone
import re
import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError, LocationAccessDeniedError
from app.modules.auth.schemas import AuthUserPublic
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.payments.models import VnpaySandboxAttempt
from app.modules.payments.schemas import CreateSandboxAttempt, SandboxAttemptView, VnpayIpnAck
from app.modules.payments.vnpay import ATTEMPT_LIFETIME, SandboxConfig, payment_url, vnd_amount
from app.modules.sales.models import OperationalSaleOrder
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.tenant.context import (
    assert_resource_accessible_in_tenant, get_current_tenant_execution_context,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _not_found() -> AppServiceError:
    return AppServiceError(404, "PAYMENT_NOT_FOUND", "Không tìm thấy đơn hàng hoặc thanh toán được phép truy cập.")


def _sale_in_scope(
    session: Session, settings: Settings, user: AuthUserPublic, *, sale_id: str,
    lock: bool = False,
) -> OperationalSaleOrder:
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=user, source_namespace=ns)
    if user.location_access_mode == "SCOPED" and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    stmt = select(OperationalSaleOrder).where(
        OperationalSaleOrder.source_namespace == ns, OperationalSaleOrder.public_id == sale_id,
    )
    if not scope.has_all_access:
        stmt = stmt.where(OperationalSaleOrder.location_id.in_(scope.allowed_location_ids))
    if lock:
        stmt = stmt.with_for_update()
    sale = session.scalar(stmt)
    if sale is None:
        raise _not_found()
    assert_resource_accessible_in_tenant(
        session, tenant_ctx=get_current_tenant_execution_context(),
        resource_type="OPERATIONAL_SALE", resource_ref_id=sale.public_id,
    )
    return sale


def _view(attempt: VnpaySandboxAttempt, sale: OperationalSaleOrder, config: SandboxConfig, client_ip: str) -> SandboxAttemptView:
    current = _now()
    expired = _aware(attempt.expires_at) <= current
    pending = attempt.status == "PENDING" and not expired
    link = None
    if (pending and sale.status == "DRAFT" and sale.payment_status == "UNPAID_MANUAL"
            and sale.grand_total_amount == attempt.amount_vnd):
        link = payment_url(
            config, reference=attempt.reference, amount_vnd=int(attempt.amount_vnd),
            created_at=_aware(attempt.created_at), expires_at=_aware(attempt.expires_at),
            client_ip=client_ip, bank_code=attempt.bank_code,
        )
    return SandboxAttemptView(
        attempt_id=attempt.public_id, sale_id=sale.public_id, amount_vnd=int(attempt.amount_vnd),
        status="EXPIRED" if attempt.status == "PENDING" and expired else attempt.status,
        review_reason=attempt.review_reason, expires_at=attempt.expires_at, payment_url=link,
    )


def create_attempt(
    session: Session, *, settings: Settings, config: SandboxConfig,
    user: AuthUserPublic, payload: CreateSandboxAttempt, client_ip: str,
) -> SandboxAttemptView:
    sale = _sale_in_scope(session, settings, user, sale_id=payload.sale_id, lock=True)
    tenant = get_current_tenant_execution_context()
    tenant_id = tenant.tenant_db_id if tenant else None
    existing = session.scalar(select(VnpaySandboxAttempt).where(
        VnpaySandboxAttempt.sale_order_id == sale.id,
        VnpaySandboxAttempt.idempotency_key == payload.idempotency_key,
    ))
    if existing:
        if (existing.bank_code != payload.bank_code or existing.merchant_code != config.tmn_code
                or existing.tenant_id != tenant_id):
            raise AppServiceError(409, "PAYMENT_IDEMPOTENCY_CONFLICT", "Yêu cầu thanh toán đã được dùng với thông tin khác.")
        return _view(existing, sale, config, client_ip)
    if sale.status != "DRAFT" or sale.currency != "VND" or sale.payment_status != "UNPAID_MANUAL":
        raise AppServiceError(409, "PAYMENT_ORDER_NOT_ELIGIBLE", "Chỉ có thể tạo thanh toán cho đơn nháp chưa ghi nhận thu tiền.")
    amount = vnd_amount(sale.grand_total_amount)
    previous = session.scalars(select(VnpaySandboxAttempt).where(
        VnpaySandboxAttempt.sale_order_id == sale.id,
    )).all()
    if any(item.status in {"SUCCEEDED", "REQUIRES_REVIEW"} for item in previous):
        raise AppServiceError(409, "PAYMENT_ALREADY_PROCESSED", "Đơn hàng đã có kết quả thanh toán cần kiểm tra.")
    for item in previous:
        if item.status == "PENDING" and _aware(item.expires_at) > _now():
            raise AppServiceError(409, "PAYMENT_ATTEMPT_PENDING", "Đơn hàng đang có yêu cầu thanh toán còn hiệu lực.")
    now = _now()
    attempt = VnpaySandboxAttempt(
        public_id=f"vpa_{secrets.token_hex(10)}", reference=f"VNP{secrets.token_hex(12).upper()}",
        source_namespace=sale.source_namespace, tenant_id=tenant_id,
        sale_order_id=sale.id, created_by_user_id=user.id,
        merchant_code=config.tmn_code, idempotency_key=payload.idempotency_key,
        amount_vnd=amount, bank_code=payload.bank_code, status="PENDING",
        created_at=now, expires_at=now + ATTEMPT_LIFETIME,
    )
    session.add(attempt)
    session.flush()
    result = _view(attempt, sale, config, client_ip)
    session.commit()
    return result


def get_attempt(
    session: Session, *, settings: Settings, config: SandboxConfig,
    user: AuthUserPublic, attempt_id: str, client_ip: str,
) -> SandboxAttemptView:
    attempt = session.scalar(select(VnpaySandboxAttempt).where(VnpaySandboxAttempt.public_id == attempt_id))
    if attempt is None:
        raise _not_found()
    sale = session.get(OperationalSaleOrder, attempt.sale_order_id)
    if sale is None:
        raise _not_found()
    sale = _sale_in_scope(session, settings, user, sale_id=sale.public_id)
    tenant = get_current_tenant_execution_context()
    if attempt.tenant_id != (tenant.tenant_db_id if tenant else None) or attempt.merchant_code != config.tmn_code:
        raise _not_found()
    return _view(attempt, sale, config, client_ip)


def apply_ipn(session: Session, *, params: dict[str, str], config: SandboxConfig) -> VnpayIpnAck:
    """Called only after protocol authentication. Lock sale before attempt consistently."""
    attempt = session.scalar(select(VnpaySandboxAttempt).where(
        VnpaySandboxAttempt.reference == params["vnp_TxnRef"],
        VnpaySandboxAttempt.merchant_code == config.tmn_code,
    ))
    if attempt is None:
        return VnpayIpnAck(RspCode="01", Message="Order not found")
    sale = session.scalar(select(OperationalSaleOrder).where(
        OperationalSaleOrder.id == attempt.sale_order_id,
    ).with_for_update())
    attempt = session.scalar(select(VnpaySandboxAttempt).where(
        VnpaySandboxAttempt.id == attempt.id,
    ).with_for_update().execution_options(populate_existing=True))
    assert attempt is not None
    if int(params["vnp_Amount"]) != int(attempt.amount_vnd) * 100:
        return VnpayIpnAck(RspCode="04", Message="Invalid amount")
    success = params["vnp_ResponseCode"] == "00" and params["vnp_TransactionStatus"] == "00"
    if attempt.status in {"SUCCEEDED", "REQUIRES_REVIEW"} or (attempt.status == "FAILED" and not success):
        return VnpayIpnAck(RspCode="02", Message="Order already confirmed")
    txn = params.get("vnp_TransactionNo", "")
    if success and not re.fullmatch(r"[1-9][0-9]{0,14}", txn):
        return VnpayIpnAck(RspCode="99", Message="Invalid transaction")
    if success:
        duplicate = session.scalar(select(VnpaySandboxAttempt.id).where(
            VnpaySandboxAttempt.merchant_code == config.tmn_code,
            VnpaySandboxAttempt.provider_transaction_no == txn,
            VnpaySandboxAttempt.id != attempt.id,
        ))
        if duplicate is not None:
            return VnpayIpnAck(RspCode="02", Message="Transaction already recorded")
        previous_status = attempt.status
        attempt.provider_transaction_no = txn
        attempt.status = "SUCCEEDED"
        if previous_status == "FAILED":
            attempt.review_reason = "CONFLICTING_PROVIDER_RESULT"
        elif sale is None or sale.status != "DRAFT" or sale.payment_status != "UNPAID_MANUAL":
            attempt.review_reason = "ORDER_STATE_CHANGED"
        elif sale.grand_total_amount != attempt.amount_vnd:
            attempt.review_reason = "ORDER_AMOUNT_CHANGED"
        elif _now() > _aware(attempt.expires_at):
            attempt.review_reason = "LATE_PAYMENT"
        if attempt.review_reason:
            attempt.status = "REQUIRES_REVIEW"
    else:
        attempt.status = "FAILED"
    attempt.response_code = params["vnp_ResponseCode"]
    attempt.transaction_status = params["vnp_TransactionStatus"]
    attempt.processed_at = _now()
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        diagnostic = getattr(exc.orig, "diag", None)
        if getattr(diagnostic, "constraint_name", "") == "uq_vnps_provider_transaction":
            return VnpayIpnAck(RspCode="02", Message="Transaction already recorded")
        raise
    return VnpayIpnAck(RspCode="00", Message="Confirm success")
