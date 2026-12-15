"""Manual bank transfer (MB static VietQR) instructions, customer reporting, and staff verification."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import secrets
from typing import Any

from sqlalchemy import desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import verify_step_up_credentials
from app.modules.commerce.customer_auth import CustomerPrincipal
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOutboxEvent,
    CommercePaymentAttempt,
    CommerceReconciliationException,
    CommerceRefund,
)
from app.modules.commerce.reservation_service import commit_reservations_and_deduct_stock_in_tx
from app.modules.commerce.schemas import (
    AdminBankTransferVerifyRequest,
    AdminManualRefundPayoutRequest,
    BankTransferPublicInfo,
    PaymentMethodOptionPublic,
    PaymentMethodsResponse,
)
from app.modules.commerce.vnpay import get_vnpay_configuration_status
from app.modules.marketing.models import MarketingCampaign
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile

DEFAULT_MB_QR_ASSET_PATH = (
    Path(__file__).resolve().parent / "assets" / "mb-bank-transfer-qr.png"
)
# Verified lossless crop of user-supplied MB VietQR (BIN 970422, account 023620059999, static, no tag 54/62).
VERIFIED_MB_QR_SHA256 = "aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd"
VERIFIED_MB_QR_BIN = "970422"
VERIFIED_MB_QR_ACCOUNT = "023620059999"
QR_PUBLIC_URL = "/api/v1/storefront/payments/bank-transfer-qr"
TRANSFER_GUIDANCE_VI = (
    "Chuyển đúng số tiền và nhập nội dung bên dưới để cửa hàng xác nhận đơn hàng."
)
BANK_TRANSFER_STATUS_LABELS_VI: dict[str, str] = {
    "AWAITING_TRANSFER": "Chờ chuyển khoản",
    "CUSTOMER_REPORTED": "Chờ xác nhận chuyển khoản",
    "VERIFIED_PAID": "Đã xác nhận nhận tiền",
    "RECONCILIATION_REQUIRED": "Cần đối soát thêm",
    "REJECTED": "Chưa xác minh được giao dịch",
    "EXPIRED": "Đã hết hạn giữ hàng",
    "CANCELLED": "Đã hủy",
}

_VERIFIED_QR_CACHE: dict[tuple[str, int, int], tuple[str, Path]] = {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _format_vnd(amount: int | Decimal) -> str:
    return f"{int(amount):,}".replace(",", ".")


def resolve_bank_transfer_qr_asset(settings: Settings) -> tuple[Path, str]:
    """Fail-closed resolver ensuring the bundled static QR matches the configured MB recipient."""
    if not settings.bank_transfer_manual_enabled:
        raise AppServiceError(
            503,
            "BANK_TRANSFER_DISABLED",
            "Phương thức chuyển khoản ngân hàng hiện chưa được bật.",
        )
    if "BANK_TRANSFER_MANUAL" not in settings.commerce_payment_methods:
        raise AppServiceError(
            503,
            "BANK_TRANSFER_DISABLED",
            "Phương thức chuyển khoản ngân hàng hiện chưa được công bố.",
        )
    asset_path = (settings.bank_transfer_qr_asset_path or DEFAULT_MB_QR_ASSET_PATH).resolve()
    if not asset_path.is_file():
        raise AppServiceError(
            503,
            "BANK_TRANSFER_QR_MISSING",
            "Ảnh mã QR chuyển khoản hiện chưa sẵn sàng. Vui lòng thử lại sau.",
        )
    stat_info = asset_path.stat()
    if stat_info.st_size < 1024:
        raise AppServiceError(
            503,
            "BANK_TRANSFER_QR_INVALID",
            "Ảnh mã QR chuyển khoản không hợp lệ.",
        )
    cache_key = (str(asset_path), stat_info.st_mtime_ns, stat_info.st_size)
    cached = _VERIFIED_QR_CACHE.get(cache_key)
    if cached is not None:
        sha256_hex, cached_path = cached
    else:
        raw = asset_path.read_bytes()
        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise AppServiceError(
                503,
                "BANK_TRANSFER_QR_INVALID",
                "Tệp mã QR không đúng định dạng PNG.",
            )
        sha256_hex = hashlib.sha256(raw).hexdigest()
        # Reject unverified QR files so a fixed-amount or wrong-account QR can never go live silently.
        if sha256_hex != VERIFIED_MB_QR_SHA256:
            raise AppServiceError(
                503,
                "BANK_TRANSFER_QR_UNVERIFIED",
                "Ảnh mã QR chưa qua đối chiếu thông tin người nhận tĩnh. Vui lòng kiểm tra cấu hình.",
            )
        _VERIFIED_QR_CACHE.clear()
        _VERIFIED_QR_CACHE[cache_key] = (sha256_hex, asset_path)
        cached_path = asset_path

    if (
        settings.bank_transfer_bank_bin.strip() != VERIFIED_MB_QR_BIN
        or settings.bank_transfer_account_number.strip() != VERIFIED_MB_QR_ACCOUNT
    ):
        raise AppServiceError(
            503,
            "BANK_TRANSFER_QR_ACCOUNT_MISMATCH",
            "Cấu hình tài khoản nhận tiền không khớp với mã QR đã đối chiếu.",
        )
    return cached_path, sha256_hex


def get_payment_methods_status(settings: Settings) -> PaymentMethodsResponse:
    """Return backend-controlled storefront payment methods with zero secrets."""
    configured_order = list(dict.fromkeys(settings.commerce_payment_methods))
    methods: list[PaymentMethodOptionPublic] = []

    manual_qr_ok = False
    try:
        resolve_bank_transfer_qr_asset(settings)
        manual_qr_ok = True
    except AppServiceError:
        manual_qr_ok = False

    vnpay_status = get_vnpay_configuration_status(settings)
    vnpay_ready = bool(vnpay_status["sandbox_configured"] or vnpay_status["live_configured"])

    for code in configured_order:
        if code == "BANK_TRANSFER_MANUAL":
            methods.append(
                PaymentMethodOptionPublic(
                    code="BANK_TRANSFER_MANUAL",
                    label_vi="Chuyển khoản ngân hàng",
                    description_vi="Quét mã QR hoặc chuyển khoản đúng số tiền và nội dung để cửa hàng xác nhận đơn.",
                    enabled=manual_qr_ok,
                    requires_manual_verification=True,
                    bank_info={
                        "bank_bin": settings.bank_transfer_bank_bin,
                        "bank_short_name": settings.bank_transfer_bank_short_name,
                        "bank_name": settings.bank_transfer_bank_name,
                        "account_number": settings.bank_transfer_account_number,
                        "account_name": settings.bank_transfer_account_name,
                        "qr_url": QR_PUBLIC_URL,
                        "qr_is_static": True,
                        "has_fixed_amount": False,
                        "has_fixed_memo": False,
                        "guidance_vi": TRANSFER_GUIDANCE_VI,
                    }
                    if manual_qr_ok
                    else None,
                )
            )
        elif code == "VNPAY":
            methods.append(
                PaymentMethodOptionPublic(
                    code="VNPAY",
                    label_vi="Thanh toán trực tuyến VNPAY",
                    description_vi="Thanh toán qua cổng VNPAY bằng thẻ nội địa hoặc ứng dụng ngân hàng hỗ trợ.",
                    enabled=vnpay_ready,
                    requires_manual_verification=False,
                    bank_info=None,
                )
            )
        elif code == "SEPAY":
            # Kept isolated until official SePay webhook configuration is provisioned.
            methods.append(
                PaymentMethodOptionPublic(
                    code="SEPAY",
                    label_vi="Chuyển khoản xác nhận tự động",
                    description_vi="Cổng đối soát tự động qua ngân hàng hiện chưa được kích hoạt.",
                    enabled=False,
                    requires_manual_verification=False,
                    bank_info=None,
                )
            )

    default_method = next((m.code for m in methods if m.enabled), None)
    return PaymentMethodsResponse(default_method=default_method, methods=methods)


def validate_requested_payment_method(settings: Settings, requested: str | None) -> str:
    """Validate customer-selected checkout payment method strictly against backend-published enabled options."""
    status_resp = get_payment_methods_status(settings)
    enabled_codes = [m.code for m in status_resp.methods if m.enabled]
    if not requested:
        if enabled_codes:
            return enabled_codes[0]
        raise AppServiceError(
            503,
            "PAYMENT_METHOD_UNAVAILABLE",
            "Hiện chưa có phương thức thanh toán khả dụng. Vui lòng thử lại sau.",
        )
    if requested not in enabled_codes:
        raise AppServiceError(
            422,
            "PAYMENT_METHOD_NOT_AVAILABLE",
            "Phương thức thanh toán đã chọn hiện không khả dụng.",
        )
    return requested


def serialize_bank_transfer_public(
    btr: CommerceBankTransferRequest,
    *,
    order: CommerceOrder,
) -> BankTransferPublicInfo:
    return BankTransferPublicInfo(
        request_id=btr.public_id,
        order_id=order.public_id,
        order_code=order.order_code,
        payment_method="BANK_TRANSFER_MANUAL",
        bank_bin=btr.bank_bin,
        bank_short_name=btr.bank_short_name,
        bank_name=btr.bank_name,
        account_number=btr.account_number,
        account_name=btr.account_name,
        qr_url=QR_PUBLIC_URL,
        qr_is_static=bool(btr.qr_is_static),
        has_fixed_amount=False,
        has_fixed_memo=False,
        expected_amount_vnd=int(btr.expected_amount_vnd),
        received_amount_vnd=int(btr.received_amount_vnd) if btr.received_amount_vnd is not None else None,
        transfer_reference=btr.transfer_reference,
        status=btr.status,  # type: ignore[arg-type]
        status_label_vi=BANK_TRANSFER_STATUS_LABELS_VI.get(btr.status, btr.status),
        guidance_vi=TRANSFER_GUIDANCE_VI,
        customer_reported_at=btr.customer_reported_at,
        verified_at=btr.verified_at,
        reservation_expires_at=order.reservation_expires_at,
    )


def create_or_get_bank_transfer_request(
    session: Session,
    *,
    settings: Settings,
    customer: CustomerPrincipal,
    order_public_id: str,
) -> BankTransferPublicInfo:
    """Create or return the frozen manual bank transfer instruction snapshot for an owned order."""
    _, qr_sha256 = resolve_bank_transfer_qr_asset(settings)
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

    existing = session.scalar(
        select(CommerceBankTransferRequest).where(
            CommerceBankTransferRequest.order_id == order.id,
        )
    )
    if existing is not None:
        return serialize_bank_transfer_public(existing, order=order)

    if order.payment_status == "PAID":
        raise AppServiceError(409, "ORDER_ALREADY_PAID", "Đơn hàng này đã được thanh toán.")
    if order.order_status != "AWAITING_PAYMENT" or order.payment_status not in ("UNPAID", "FAILED", "PENDING"):
        raise AppServiceError(
            409,
            "ORDER_NOT_PAYABLE",
            "Đơn hàng hiện chưa sẵn sàng thanh toán hoặc đã hết hạn/hủy.",
        )
    now = _now()
    exp_utc = _as_utc(order.reservation_expires_at)
    if exp_utc is not None and exp_utc <= now:
        raise AppServiceError(
            409,
            "RESERVATION_EXPIRED",
            "Thời gian giữ hàng đã hết hạn. Vui lòng đặt lại đơn.",
        )
    if order.total_payable_vnd <= 0:
        raise AppServiceError(422, "ZERO_PAYABLE_AMOUNT", "Số tiền cần thanh toán không hợp lệ.")

    # Never silently switch an order that already has an active pending VNPAY payment attempt!
    active_vnpay = session.scalar(
        select(CommercePaymentAttempt.id).where(
            CommercePaymentAttempt.order_id == order.id,
            CommercePaymentAttempt.status == "PENDING",
        )
    )
    if active_vnpay is not None:
        raise AppServiceError(
            409,
            "ACTIVE_VNPAY_ATTEMPT_EXISTS",
            "Đơn hàng đang có giao dịch cổng thanh toán chờ xử lý. Không thể chuyển sang chuyển khoản thủ công.",
        )

    btr = CommerceBankTransferRequest(
        public_id=f"btr_{secrets.token_hex(10)}",
        tenant_id=order.tenant_id,
        source_namespace=order.source_namespace,
        order_id=order.id,
        payment_method="BANK_TRANSFER_MANUAL",
        bank_bin=settings.bank_transfer_bank_bin.strip(),
        bank_short_name=settings.bank_transfer_bank_short_name.strip(),
        bank_name=settings.bank_transfer_bank_name.strip(),
        account_number=settings.bank_transfer_account_number.strip(),
        account_name=settings.bank_transfer_account_name.strip(),
        qr_sha256=qr_sha256,
        qr_is_static=True,
        expected_amount_vnd=Decimal(order.total_payable_vnd),
        transfer_reference=order.order_code,
        status="AWAITING_TRANSFER",
        created_at=now,
        updated_at=now,
    )
    session.add(btr)
    order.selected_payment_method = "BANK_TRANSFER_MANUAL"
    order.updated_at = now
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="CUSTOMER",
            actor_ref_id=customer.public_id,
            event_type="BANK_TRANSFER_INSTRUCTION_CREATED",
            summary_vi=f"Hiển thị thông tin chuyển khoản ngân hàng {_format_vnd(order.total_payable_vnd)} ₫, nội dung {order.order_code}.",
            created_at=now,
        )
    )
    session.commit()
    session.refresh(btr)
    return serialize_bank_transfer_public(btr, order=order)


def report_bank_transfer_sent(
    session: Session,
    *,
    customer: CustomerPrincipal,
    order_public_id: str,
    note: str | None = None,
) -> BankTransferPublicInfo:
    """Customer signals transfer sent — moves ONLY to CUSTOMER_REPORTED, never PAID/stock/revenue/hold extension."""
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

    btr = session.scalar(
        select(CommerceBankTransferRequest)
        .where(CommerceBankTransferRequest.order_id == order.id)
        .with_for_update()
    )
    if btr is None:
        raise AppServiceError(
            404,
            "BANK_TRANSFER_NOT_FOUND",
            "Đơn hàng này chưa có hướng dẫn chuyển khoản ngân hàng.",
        )

    if btr.status == "VERIFIED_PAID" or order.payment_status == "PAID":
        return serialize_bank_transfer_public(btr, order=order)
    if btr.status == "CUSTOMER_REPORTED":
        return serialize_bank_transfer_public(btr, order=order)

    if order.order_status != "AWAITING_PAYMENT" or btr.status in ("CANCELLED", "EXPIRED"):
        raise AppServiceError(
            409,
            "ORDER_NOT_PAYABLE",
            "Đơn hàng đã hết hạn, bị hủy hoặc đang được đối soát.",
        )
    now = _now()
    exp_utc = _as_utc(order.reservation_expires_at)
    if exp_utc is not None and exp_utc <= now:
        raise AppServiceError(
            409,
            "RESERVATION_EXPIRED",
            "Thời gian giữ hàng đã hết hạn. Vui lòng liên hệ cửa hàng nếu bạn đã chuyển khoản.",
        )
    if btr.status not in ("AWAITING_TRANSFER", "REJECTED"):
        raise AppServiceError(
            409,
            "BANK_TRANSFER_STATE_INVALID",
            "Yêu cầu chuyển khoản hiện không ở trạng thái cho phép báo đã chuyển.",
        )

    btr.status = "CUSTOMER_REPORTED"
    btr.customer_reported_at = now
    btr.customer_report_note = (note or "").strip()[:300] or None
    btr.updated_at = now
    # Never mark PAID, never deduct stock, never extend reservation_expires_at!
    order.payment_status = "PENDING"
    order.updated_at = now
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="CUSTOMER",
            actor_ref_id=customer.public_id,
            event_type="BANK_TRANSFER_CUSTOMER_REPORTED",
            summary_vi="Khách hàng đã báo chuyển khoản; đang chờ cửa hàng xác minh giao dịch.",
            created_at=now,
        )
    )
    session.commit()
    session.refresh(btr)
    return serialize_bank_transfer_public(btr, order=order)


def list_admin_bank_transfers(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    filter_group: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 30,
) -> dict[str, Any]:
    """Branch-scoped manual bank transfer verification queue with honest filter counts."""
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)

    base_stmt = (
        select(CommerceBankTransferRequest, CommerceOrder, OrgLocation)
        .join(CommerceOrder, CommerceOrder.id == CommerceBankTransferRequest.order_id)
        .join(OrgLocation, OrgLocation.id == CommerceOrder.fulfilling_location_id)
        .where(CommerceBankTransferRequest.source_namespace == ns)
    )
    if scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_ids:
            return {
                "items": [],
                "total": 0,
                "page": page,
                "page_size": page_size,
                "counts": {
                    "AWAITING_TRANSFER": 0,
                    "CUSTOMER_REPORTED": 0,
                    "VERIFIED_PAID": 0,
                    "RECONCILIATION_REQUIRED": 0,
                },
            }
        base_stmt = base_stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))

    counts_stmt = (
        select(CommerceBankTransferRequest.status, func.count(CommerceBankTransferRequest.id))
        .join(CommerceOrder, CommerceOrder.id == CommerceBankTransferRequest.order_id)
        .where(CommerceBankTransferRequest.source_namespace == ns)
    )
    if scope.enforced and not scope.has_all_access:
        counts_stmt = counts_stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
    raw_counts = {str(st): int(cnt) for st, cnt in session.execute(counts_stmt.group_by(CommerceBankTransferRequest.status)).all()}
    counts = {
        "AWAITING_TRANSFER": raw_counts.get("AWAITING_TRANSFER", 0),
        "CUSTOMER_REPORTED": raw_counts.get("CUSTOMER_REPORTED", 0),
        "VERIFIED_PAID": raw_counts.get("VERIFIED_PAID", 0),
        "RECONCILIATION_REQUIRED": raw_counts.get("RECONCILIATION_REQUIRED", 0),
        "REJECTED": raw_counts.get("REJECTED", 0),
        "EXPIRED": raw_counts.get("EXPIRED", 0),
        "CANCELLED": raw_counts.get("CANCELLED", 0),
    }

    stmt = base_stmt
    if filter_group and filter_group != "ALL":
        stmt = stmt.where(CommerceBankTransferRequest.status == filter_group)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                CommerceOrder.order_code.ilike(like),
                CommerceBankTransferRequest.transfer_reference.ilike(like),
                CommerceBankTransferRequest.bank_transaction_ref.ilike(like),
            )
        )

    total = int(session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = session.execute(
        stmt.order_by(desc(CommerceBankTransferRequest.updated_at)).offset((page - 1) * page_size).limit(page_size)
    ).all()

    items = [
        {
            "request_id": btr.public_id,
            "order_id": order.public_id,
            "order_code": order.order_code,
            "location_id": loc.public_id,
            "location_name": loc.location_name,
            "order_status": order.order_status,
            "payment_status": order.payment_status,
            "bank_short_name": btr.bank_short_name,
            "bank_name": btr.bank_name,
            "account_number": btr.account_number,
            "account_name": btr.account_name,
            "expected_amount_vnd": int(btr.expected_amount_vnd),
            "received_amount_vnd": int(btr.received_amount_vnd) if btr.received_amount_vnd is not None else None,
            "transfer_reference": btr.transfer_reference,
            "status": btr.status,
            "status_label_vi": BANK_TRANSFER_STATUS_LABELS_VI.get(btr.status, btr.status),
            "bank_transaction_ref": btr.bank_transaction_ref,
            "bank_statement_note": btr.bank_statement_note,
            "customer_reported_at": btr.customer_reported_at.isoformat() if btr.customer_reported_at else None,
            "customer_report_note": btr.customer_report_note,
            "transfer_occurred_at": btr.transfer_occurred_at.isoformat() if btr.transfer_occurred_at else None,
            "verified_at": btr.verified_at.isoformat() if btr.verified_at else None,
            "reservation_expires_at": order.reservation_expires_at.isoformat() if order.reservation_expires_at else None,
            "created_at": btr.created_at.isoformat(),
            "updated_at": btr.updated_at.isoformat(),
        }
        for btr, order, loc in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "counts": counts}


def verify_admin_bank_transfer(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    btr_public_id: str,
    payload: AdminBankTransferVerifyRequest,
) -> dict[str, Any]:
    """Staff statement verification with RBAC branch checks, row locks, duplicate ref guard, and central audit."""
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()

    btr = session.scalar(
        select(CommerceBankTransferRequest)
        .where(
            CommerceBankTransferRequest.source_namespace == ns,
            CommerceBankTransferRequest.public_id == btr_public_id,
        )
        .with_for_update()
    )
    if btr is None:
        raise AppServiceError(404, "BANK_TRANSFER_NOT_FOUND", "Không tìm thấy yêu cầu chuyển khoản.")

    order = session.scalar(
        select(CommerceOrder).where(CommerceOrder.id == btr.order_id).with_for_update()
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng liên quan.")

    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    loc = session.get(OrgLocation, order.fulfilling_location_id)
    if loc is None:
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh xử lý đơn hàng.")
    assert_location_id_permitted(scope, loc.public_id)

    if btr.status == "VERIFIED_PAID":
        raise AppServiceError(
            409,
            "BANK_TRANSFER_ALREADY_VERIFIED",
            "Khoản chuyển khoản này đã được xác nhận nhận tiền trước đó.",
        )

    cleaned_tx_ref = (payload.bank_transaction_ref or "").strip() or None
    cleaned_note = (payload.bank_statement_note or "").strip() or None

    def _assert_unique_tx_ref(tx_ref: str) -> None:
        dup = session.scalar(
            select(CommerceBankTransferRequest.id).where(
                CommerceBankTransferRequest.source_namespace == ns,
                func.lower(func.btrim(CommerceBankTransferRequest.bank_transaction_ref)) == tx_ref.lower(),
                CommerceBankTransferRequest.id != btr.id,
            )
        )
        if dup is not None:
            raise AppServiceError(
                409,
                "DUPLICATE_BANK_TRANSACTION_REF",
                "Mã giao dịch ngân hàng này đã được sử dụng cho một đơn hàng khác.",
            )

    actor_role = current_user.role
    outcome_status = btr.status
    summary_vi = ""

    if payload.action == "REJECT":
        if not cleaned_note or len(cleaned_note) < 4:
            raise AppServiceError(422, "REASON_REQUIRED", "Vui lòng nhập lý do chưa xác minh được giao dịch.")
        btr.status = "REJECTED"
        btr.bank_statement_note = cleaned_note
        btr.verified_by_user_id = current_user.id
        btr.verified_at = now
        btr.updated_at = now
        if order.order_status == "AWAITING_PAYMENT" and order.payment_status in ("PENDING", "UNPAID"):
            order.payment_status = "FAILED"
            order.updated_at = now
        outcome_status = "REJECTED"
        summary_vi = f"Chưa xác minh được chuyển khoản đơn {order.order_code}: {cleaned_note[:200]}"
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="STAFF",
                actor_ref_id=current_user.username,
                event_type="BANK_TRANSFER_REJECTED",
                summary_vi=summary_vi,
                created_at=now,
            )
        )

    elif payload.action == "MARK_RECONCILIATION":
        if not cleaned_note or len(cleaned_note) < 4:
            raise AppServiceError(422, "REASON_REQUIRED", "Vui lòng nhập ghi chú đối soát giao dịch.")
        if cleaned_tx_ref:
            _assert_unique_tx_ref(cleaned_tx_ref)
            btr.bank_transaction_ref = cleaned_tx_ref
        if payload.received_amount_vnd is not None:
            btr.received_amount_vnd = Decimal(payload.received_amount_vnd)
        btr.status = "RECONCILIATION_REQUIRED"
        btr.bank_statement_note = cleaned_note
        btr.verified_by_user_id = current_user.id
        btr.verified_at = now
        btr.updated_at = now
        outcome_status = "RECONCILIATION_REQUIRED"
        summary_vi = f"Chuyển khoản đơn {order.order_code} được đánh dấu cần đối soát: {cleaned_note[:200]}"
        session.add(
            CommerceReconciliationException(
                public_id=f"rexc_{secrets.token_hex(10)}",
                tenant_id=order.tenant_id,
                source_namespace=ns,
                order_id=order.id,
                exception_type="BANK_TRANSFER_REVIEW_REQUIRED",
                amount_vnd=Decimal(payload.received_amount_vnd or 0),
                status="OPEN",
                summary_vi=summary_vi[:300],
                created_at=now,
            )
        )
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="STAFF",
                actor_ref_id=current_user.username,
                event_type="BANK_TRANSFER_RECONCILIATION",
                summary_vi=summary_vi,
                created_at=now,
            )
        )

    else:
        # CONFIRM_RECEIVED — require bank tx ref and real positive received amount!
        if not cleaned_tx_ref or len(cleaned_tx_ref) < 4:
            raise AppServiceError(
                422,
                "BANK_TRANSACTION_REF_REQUIRED",
                "Vui lòng nhập mã giao dịch ngân hàng từ sao kê trước khi xác nhận.",
            )
        if payload.received_amount_vnd is None or payload.received_amount_vnd <= 0:
            raise AppServiceError(
                422,
                "RECEIVED_AMOUNT_REQUIRED",
                "Vui lòng nhập số tiền thực nhận lớn hơn 0.",
            )
        _assert_unique_tx_ref(cleaned_tx_ref)

        received_dec = Decimal(payload.received_amount_vnd)
        expected_dec = Decimal(btr.expected_amount_vnd)
        btr.bank_transaction_ref = cleaned_tx_ref
        btr.received_amount_vnd = received_dec
        btr.transfer_occurred_at = payload.transfer_occurred_at or now
        btr.bank_statement_note = cleaned_note
        btr.verified_by_user_id = current_user.id
        btr.verified_at = now
        btr.updated_at = now

        # Case 1: Late money after order cancelled/expired — NEVER reopen or deduct stock!
        if order.order_status in ("CANCELLED", "EXPIRED") or btr.status in ("CANCELLED", "EXPIRED"):
            btr.status = "RECONCILIATION_REQUIRED"
            order.paid_amount_vnd = Decimal(order.paid_amount_vnd) + received_dec
            order.order_status = "EXCEPTION_REVIEW"
            order.payment_status = "OVERPAID_REVIEW"
            order.updated_at = now
            outcome_status = "RECONCILIATION_REQUIRED"
            summary_vi = (
                f"Nhận {_format_vnd(received_dec)} ₫ (mã {cleaned_tx_ref}) sau khi đơn "
                f"{order.order_code} đã hủy/hết hạn; không tự mở đơn, đã chuyển đối soát."
            )
            session.add(
                CommerceReconciliationException(
                    public_id=f"rexc_{secrets.token_hex(10)}",
                    tenant_id=order.tenant_id,
                    source_namespace=ns,
                    order_id=order.id,
                    exception_type="LATE_BANK_TRANSFER_CANCELLED_OR_EXPIRED",
                    amount_vnd=received_dec,
                    status="OPEN",
                    summary_vi=summary_vi[:300],
                    created_at=now,
                )
            )
            session.add(
                CommerceOrderEvent(
                    order_id=order.id,
                    actor_type="STAFF",
                    actor_ref_id=current_user.username,
                    event_type="BANK_TRANSFER_LATE_EXCEPTION",
                    summary_vi=summary_vi,
                    created_at=now,
                )
            )

        # Case 2: Underpayment or overpayment — route to reconciliation without marking PAID or deducting stock!
        elif received_dec != expected_dec:
            exc_type = "BANK_TRANSFER_UNDERPAID" if received_dec < expected_dec else "BANK_TRANSFER_OVERPAID"
            diff_label = "thiếu" if received_dec < expected_dec else "thừa"
            btr.status = "RECONCILIATION_REQUIRED"
            if received_dec > expected_dec:
                order.paid_amount_vnd = Decimal(order.paid_amount_vnd) + received_dec
                order.payment_status = "OVERPAID_REVIEW"
            else:
                order.payment_status = "PENDING"
            order.updated_at = now
            outcome_status = "RECONCILIATION_REQUIRED"
            summary_vi = (
                f"Khách chuyển {diff_label} cho đơn {order.order_code}: nhận {_format_vnd(received_dec)} ₫ "
                f"/ cần {_format_vnd(expected_dec)} ₫ (mã {cleaned_tx_ref}); chuyển đối soát."
            )
            session.add(
                CommerceReconciliationException(
                    public_id=f"rexc_{secrets.token_hex(10)}",
                    tenant_id=order.tenant_id,
                    source_namespace=ns,
                    order_id=order.id,
                    exception_type=exc_type,
                    amount_vnd=received_dec,
                    status="OPEN",
                    summary_vi=summary_vi[:300],
                    created_at=now,
                )
            )
            session.add(
                CommerceOrderEvent(
                    order_id=order.id,
                    actor_type="STAFF",
                    actor_ref_id=current_user.username,
                    event_type="BANK_TRANSFER_AMOUNT_MISMATCH",
                    summary_vi=summary_vi,
                    created_at=now,
                )
            )

        # Case 3: Order already paid or invalid state -> guard double collection!
        elif order.payment_status in ("PAID", "REFUND_PENDING", "PARTIALLY_REFUNDED", "REFUNDED"):
            raise AppServiceError(
                409,
                "ORDER_ALREADY_PAID",
                "Đơn hàng này đã ghi nhận thanh toán trước đó; không thể xác nhận lần hai.",
            )
        elif order.order_status != "AWAITING_PAYMENT":
            raise AppServiceError(
                409,
                "ORDER_NOT_AWAITING_PAYMENT",
                "Đơn hàng hiện không ở trạng thái chờ thanh toán.",
            )
        else:
            # Exact match on eligible AWAITING_PAYMENT order!
            btr.status = "VERIFIED_PAID"
            order.paid_amount_vnd = Decimal(order.paid_amount_vnd) + received_dec
            order.settled_amount_vnd = Decimal(order.settled_amount_vnd) + received_dec
            order.payment_status = "PAID"
            order.version = int(order.version) + 1
            order.updated_at = now
            outcome_status = "VERIFIED_PAID"

            if order.fulfillment_mode in ("PICKUP_IN_STOCK", "DELIVERY"):
                deducted_ok, fail_code = commit_reservations_and_deduct_stock_in_tx(
                    session, order=order, actor_user_id=current_user.id
                )
                if not deducted_ok:
                    btr.status = "RECONCILIATION_REQUIRED"
                    order.order_status = "EXCEPTION_REVIEW"
                    outcome_status = "RECONCILIATION_REQUIRED"
                    summary_vi = (
                        f"Đã xác nhận nhận {_format_vnd(received_dec)} ₫ (mã {cleaned_tx_ref}) "
                        f"nhưng kho không đủ hàng cho đơn {order.order_code}; chuyển đối soát."
                    )
                    session.add(
                        CommerceReconciliationException(
                            public_id=f"rexc_{secrets.token_hex(10)}",
                            tenant_id=order.tenant_id,
                            source_namespace=ns,
                            order_id=order.id,
                            exception_type=fail_code or "LATE_PAYMENT_OUT_OF_STOCK",
                            amount_vnd=received_dec,
                            status="OPEN",
                            summary_vi=summary_vi[:300],
                            created_at=now,
                        )
                    )
                else:
                    order.order_status = "CONFIRMED"
                    order.fulfillment_status = "PREPARING"
                    summary_vi = (
                        f"Đã xác nhận nhận chuyển khoản {_format_vnd(received_dec)} ₫ "
                        f"(mã {cleaned_tx_ref}) cho đơn {order.order_code}."
                    )
            else:
                order.order_status = "CONFIRMED"
                summary_vi = (
                    f"Đã xác nhận nhận chuyển khoản {_format_vnd(received_dec)} ₫ "
                    f"(mã {cleaned_tx_ref}) cho đơn {order.order_code}."
                )

            if outcome_status == "VERIFIED_PAID":
                if order.campaign_id is not None:
                    camp = session.scalar(
                        select(MarketingCampaign)
                        .where(MarketingCampaign.id == order.campaign_id)
                        .with_for_update()
                    )
                    if camp is not None and (
                        camp.usage_limit_total is None
                        or int(camp.redeemed_orders_count) < int(camp.usage_limit_total)
                    ):
                        camp.redeemed_orders_count = int(camp.redeemed_orders_count) + 1
                session.add(
                    CommerceOutboxEvent(
                        public_id=f"cout_{secrets.token_hex(10)}",
                        source_namespace=ns,
                        event_type="PAYMENT_CONFIRMED",
                        aggregate_type="COMMERCE_ORDER",
                        aggregate_id=order.public_id,
                        dedup_key=f"bank_transfer_paid:{order.public_id}:{btr.public_id}",
                        payload_json=json.dumps(
                            {
                                "order_code": order.order_code,
                                "amount_vnd": int(received_dec),
                                "method": "BANK_TRANSFER_MANUAL",
                            }
                        ),
                        status="PENDING",
                        next_retry_at=now,
                        created_at=now,
                    )
                )

            session.add(
                CommerceOrderEvent(
                    order_id=order.id,
                    actor_type="STAFF",
                    actor_ref_id=current_user.username,
                    event_type="BANK_TRANSFER_VERIFIED_PAID"
                    if outcome_status == "VERIFIED_PAID"
                    else "BANK_TRANSFER_STOCK_EXCEPTION",
                    summary_vi=summary_vi,
                    created_at=now,
                )
            )

    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="APPROVAL",
        event_action=f"BANK_TRANSFER_{payload.action}",
        summary_vi=summary_vi,
        severity="WARNING" if outcome_status == "RECONCILIATION_REQUIRED" else "INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=actor_role,
        location_id=order.fulfilling_location_id,
        target_type="COMMERCE_ORDER",
        target_id=order.public_id,
        outcome="SUCCEEDED",
        details={
            "btr_id": btr.public_id,
            "order_code": order.order_code,
            "payment_method": "BANK_TRANSFER_MANUAL",
            "bank_transaction_ref": btr.bank_transaction_ref,
            "expected_amount_vnd": int(btr.expected_amount_vnd),
            "received_amount_vnd": int(btr.received_amount_vnd) if btr.received_amount_vnd is not None else None,
            "outcome_status": outcome_status,
        },
        now=now,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if "uq_com_btr_ns_bank_tx_ref" in str(getattr(exc, "orig", exc)):
            raise AppServiceError(
                409,
                "DUPLICATE_BANK_TRANSACTION_REF",
                "Mã giao dịch ngân hàng này đã được sử dụng cho một đơn hàng khác.",
            )
        raise

    return {
        "request_id": btr.public_id,
        "order_id": order.public_id,
        "order_code": order.order_code,
        "status": btr.status,
        "status_label_vi": BANK_TRANSFER_STATUS_LABELS_VI.get(btr.status, btr.status),
        "order_status": order.order_status,
        "payment_status": order.payment_status,
        "bank_transaction_ref": btr.bank_transaction_ref,
        "received_amount_vnd": int(btr.received_amount_vnd) if btr.received_amount_vnd is not None else None,
        "summary_vi": summary_vi,
    }


def confirm_manual_refund_payout(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    refund_public_id: str,
    payload: AdminManualRefundPayoutRequest,
) -> dict[str, Any]:
    """Mark a manual bank-transfer refund REFUNDED only after staff records the real bank payout reference."""
    if not (current_user.is_admin or "commerce_refunds:approve" in current_user.permissions):
        raise AppServiceError(403, "REFUND_APPROVAL_DENIED", "Tài khoản không có quyền xác nhận hoàn tiền.")
    verify_step_up_credentials(
        session,
        settings=settings,
        user_id=current_user.id,
        current_password=payload.current_password,
        mfa_code=payload.mfa_code,
    )
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    refund = session.scalar(
        select(CommerceRefund)
        .where(CommerceRefund.source_namespace == ns, CommerceRefund.public_id == refund_public_id)
        .with_for_update()
    )
    if refund is None:
        raise AppServiceError(404, "REFUND_NOT_FOUND", "Không tìm thấy phiếu hoàn tiền.")
    order = session.scalar(
        select(CommerceOrder).where(CommerceOrder.id == refund.order_id).with_for_update()
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng liên quan.")
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    loc = session.get(OrgLocation, order.fulfilling_location_id)
    if loc is not None:
        assert_location_id_permitted(scope, loc.public_id)
    if refund.refund_channel != "BANK_TRANSFER_MANUAL":
        raise AppServiceError(
            409,
            "REFUND_CHANNEL_NOT_MANUAL",
            "Phiếu hoàn tiền này không thuộc kênh chuyển khoản ngân hàng thủ công.",
        )
    if refund.status == "REFUNDED":
        raise AppServiceError(409, "REFUND_ALREADY_COMPLETED", "Phiếu hoàn tiền này đã hoàn tất trước đó.")
    if refund.status != "APPROVED_PENDING_MANUAL_PAYOUT":
        raise AppServiceError(409, "REFUND_STATE_INVALID", "Trạng thái phiếu hoàn tiền không hợp lệ.")

    ref_clean = payload.payout_reference.strip()
    refund.payout_reference = ref_clean
    refund.payout_confirmed_by_user_id = current_user.id
    refund.status = "REFUNDED"
    refund.completed_at = now
    refund.updated_at = now
    order.refunded_amount_vnd = Decimal(order.refunded_amount_vnd) + Decimal(refund.amount_vnd)
    order.payment_status = (
        "REFUNDED" if order.refunded_amount_vnd >= order.paid_amount_vnd else "PARTIALLY_REFUNDED"
    )
    order.updated_at = now

    summary_vi = (
        f"Đã xác nhận hoàn chuyển khoản thủ công {_format_vnd(refund.amount_vnd)} ₫ "
        f"cho đơn {order.order_code} (chứng từ {ref_clean})."
    )
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="STAFF",
            actor_ref_id=current_user.username,
            event_type="MANUAL_REFUND_COMPLETED",
            summary_vi=summary_vi,
            created_at=now,
        )
    )
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="APPROVAL",
        event_action="MANUAL_REFUND_PAYOUT_CONFIRMED",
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
            "amount_vnd": int(refund.amount_vnd),
            "payout_reference": ref_clean,
        },
        now=now,
    )
    session.commit()
    return {
        "refund_id": refund.public_id,
        "refund_channel": refund.refund_channel,
        "status": refund.status,
        "payout_reference": refund.payout_reference,
        "amount_vnd": int(refund.amount_vnd),
        "order_payment_status": order.payment_status,
    }
