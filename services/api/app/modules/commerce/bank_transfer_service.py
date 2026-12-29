"""Manual bank transfer (MB static VietQR) instructions, customer reporting, and staff verification."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
from typing import Any, NoReturn

from sqlalchemy import desc, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import load_only, Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import verify_step_up_credentials
from app.modules.commerce.customer_auth import CustomerPrincipal
from app.modules.commerce.customer_admin_service import format_customer_code
from app.modules.commerce.models import (
    CommerceBankTransferEvent,
    CommerceBankTransferRequest,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOutboxEvent,
    CommercePaymentAttempt,
    CommerceReconciliationException,
    CommerceStockReservation,
    StorefrontCustomerAccount,
)
from app.modules.commerce.refund_service import (
    add_refund_event,
    lock_order_and_refund,
    refresh_order_payment_status,
)
from app.modules.commerce.scheduled_pickup import resume_paid_order_in_tx, start_paid_order_in_tx
from app.modules.commerce.reservation_service import (
    commit_reservations_and_deduct_stock_in_tx,
    extend_hold_for_missing_money_in_tx,
    release_order_reservations_in_tx,
)
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.commerce.schemas import (
    AdminBankTransferVerifyRequest,
    AdminManualRefundPayoutRequest,
    BankTransferIncomingTransactionInput,
    BankTransferPublicInfo,
    PaymentMethodOptionPublic,
    PaymentMethodsResponse,
    SepayWebhookPayload,
)
from app.modules.commerce.vietqr_emvco import (
    build_vietqr_emvco_payload,
    render_vietqr_png_bytes,
    resolve_bank_bin_from_gateway,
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


def _normalize_bank_name_vi(raw_name: str, bank_bin: str = "") -> str:
    """Repair legacy Windows CP1258/CP1252/Latin-1-decoded UTF-8 mojibake in stored or env bank names."""
    cleaned = (raw_name or "").strip()
    if not cleaned:
        return "Ngân hàng TMCP Quân Đội (MB)" if bank_bin.strip() == "970422" else ""
    if any(tok in cleaned for tok in ("Ă¢", "Ă ", "Ă\xa0", "Ã¢", "Ã ", "Ã\xa0", "á»", "Ä")):
        for enc in ("cp1258", "cp1252", "latin-1"):
            try:
                repaired = cleaned.encode(enc).decode("utf-8").strip()
                if repaired and not any(tok in repaired for tok in ("Ă¢", "Ã¢", "á»")):
                    return repaired
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
        if bank_bin.strip() == "970422" or "(MB)" in cleaned:
            return "Ngân hàng TMCP Quân Đội (MB)"
    return cleaned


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


def is_sepay_auto_reconcile_enabled(settings: Settings) -> bool:
    """Return True only when SePay automatic webhook reconciliation is explicitly enabled and keyed."""
    return bool(settings.sepay_enabled and (settings.sepay_webhook_api_key or "").strip())


def resolve_bank_transfer_configuration(settings: Settings) -> tuple[str, bool]:
    """Validate bank transfer configuration for either verified static MB QR or EMVCo dynamic VietQR.

    Returns (qr_sha256, has_verified_static_qr).
    """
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
    bank_bin = settings.bank_transfer_bank_bin.strip()
    account_number = re.sub(r"[\s\-]+", "", settings.bank_transfer_account_number.strip())
    account_name = settings.bank_transfer_account_name.strip()

    if settings.bank_transfer_qr_asset_path is not None or (
        bank_bin == VERIFIED_MB_QR_BIN and account_number == VERIFIED_MB_QR_ACCOUNT
    ):
        _, sha256_hex = resolve_bank_transfer_qr_asset(settings)
        return sha256_hex, True

    if not settings.bank_transfer_dynamic_qr_enabled:
        raise AppServiceError(
            503,
            "BANK_TRANSFER_QR_ACCOUNT_MISMATCH",
            "Cấu hình tài khoản nhận tiền không khớp với mã QR đã đối chiếu.",
        )
    if not account_name:
        raise AppServiceError(
            503,
            "BANK_TRANSFER_CONFIG_INVALID",
            "Thiếu tên chủ tài khoản nhận chuyển khoản.",
        )
    try:
        base_payload = build_vietqr_emvco_payload(
            bank_bin=bank_bin,
            account_number=account_number,
        )
    except ValueError as exc:
        raise AppServiceError(
            503,
            "BANK_TRANSFER_CONFIG_INVALID",
            f"Cấu hình ngân hàng/số tài khoản VietQR không hợp lệ: {exc}",
        ) from exc
    return hashlib.sha256(base_payload.encode("ascii")).hexdigest(), False


def resolve_bank_transfer_public_qr_bytes(settings: Settings) -> tuple[bytes, str]:
    """Return PNG bytes for the generic public QR endpoint.

    Preserves strict static MB QR verification when MB BIN or a custom QR path is configured,
    while rendering a clean EMVCo static VietQR PNG when another bank (e.g. Techcombank 970407) is configured.
    """
    if (
        settings.bank_transfer_qr_asset_path is not None
        or settings.bank_transfer_bank_bin.strip() == VERIFIED_MB_QR_BIN
    ):
        asset_path, sha256_hex = resolve_bank_transfer_qr_asset(settings)
        return asset_path.read_bytes(), sha256_hex

    resolve_bank_transfer_configuration(settings)
    payload = build_vietqr_emvco_payload(
        bank_bin=settings.bank_transfer_bank_bin.strip(),
        account_number=settings.bank_transfer_account_number.strip(),
    )
    return render_vietqr_png_bytes(payload)


def get_payment_methods_status(settings: Settings) -> PaymentMethodsResponse:
    """Return backend-controlled storefront payment methods with zero secrets."""
    configured_order = list(dict.fromkeys(settings.commerce_payment_methods))
    methods: list[PaymentMethodOptionPublic] = []

    manual_qr_ok = False
    try:
        resolve_bank_transfer_configuration(settings)
        manual_qr_ok = True
    except AppServiceError:
        manual_qr_ok = False

    auto_reconcile = is_sepay_auto_reconcile_enabled(settings)
    vnpay_status = get_vnpay_configuration_status(settings)
    vnpay_ready = bool(vnpay_status["sandbox_configured"] or vnpay_status["live_configured"])

    for code in configured_order:
        if code == "BANK_TRANSFER_MANUAL":
            methods.append(
                PaymentMethodOptionPublic(
                    code="BANK_TRANSFER_MANUAL",
                    label_vi="Chuyển khoản ngân hàng (VietQR)",
                    description_vi=(
                        "Quét mã VietQR tự điền số tiền & nội dung — hệ thống tự động xác nhận sau vài giây."
                        if auto_reconcile
                        else "Quét mã VietQR tự điền số tiền & nội dung để cửa hàng xác nhận đơn hàng nhanh chóng."
                    ),
                    enabled=manual_qr_ok,
                    requires_manual_verification=not auto_reconcile,
                    bank_info={
                        "bank_bin": settings.bank_transfer_bank_bin,
                        "bank_short_name": settings.bank_transfer_bank_short_name,
                        "bank_name": _normalize_bank_name_vi(
                            settings.bank_transfer_bank_name,
                            settings.bank_transfer_bank_bin,
                        ),
                        "account_number": settings.bank_transfer_account_number,
                        "account_name": settings.bank_transfer_account_name,
                        "qr_url": QR_PUBLIC_URL,
                        "qr_is_static": True,
                        "supports_dynamic_order_qr": bool(settings.bank_transfer_dynamic_qr_enabled),
                        "auto_reconcile_enabled": auto_reconcile,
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
            methods.append(
                PaymentMethodOptionPublic(
                    code="SEPAY",
                    label_vi="Chuyển khoản xác nhận tự động",
                    description_vi=(
                        "Tự động xác nhận thanh toán ngân hàng qua webhook SePay."
                        if auto_reconcile
                        else "Cổng đối soát tự động qua ngân hàng hiện chưa được kích hoạt."
                    ),
                    enabled=auto_reconcile,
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


def _compute_payable_transfer_amount_vnd(
    order: CommerceOrder,
    btr: CommerceBankTransferRequest,
) -> int:
    """Compute server-authoritative VND amount to encode in dynamic VietQR (remaining balance if partially paid)."""
    expected = int(btr.expected_amount_vnd)
    paid = int(order.paid_amount_vnd or 0)
    if 0 < paid < expected:
        return expected - paid
    return max(1, expected)


def serialize_bank_transfer_public(
    btr: CommerceBankTransferRequest,
    *,
    order: CommerceOrder,
    settings: Settings | None = None,
) -> BankTransferPublicInfo:
    dynamic_enabled = True if settings is None else bool(settings.bank_transfer_dynamic_qr_enabled)
    auto_reconcile = is_sepay_auto_reconcile_enabled(settings) if settings is not None else False
    vietqr_payload: str | None = None
    if dynamic_enabled:
        try:
            vietqr_payload = build_vietqr_emvco_payload(
                bank_bin=btr.bank_bin,
                account_number=btr.account_number,
                amount_vnd=_compute_payable_transfer_amount_vnd(order, btr),
                memo=btr.transfer_reference,
            )
        except ValueError:
            vietqr_payload = None
    dynamic_qr_url = (
        f"/api/v1/storefront/orders/{order.public_id}/bank-transfer/qr"
        if (dynamic_enabled and vietqr_payload is not None)
        else None
    )
    return BankTransferPublicInfo(
        request_id=btr.public_id,
        order_id=order.public_id,
        order_code=order.order_code,
        payment_method="BANK_TRANSFER_MANUAL",
        bank_bin=btr.bank_bin,
        bank_short_name=btr.bank_short_name,
        bank_name=_normalize_bank_name_vi(btr.bank_name, btr.bank_bin),
        account_number=btr.account_number,
        account_name=btr.account_name,
        qr_url=QR_PUBLIC_URL,
        qr_is_static=bool(btr.qr_is_static),
        dynamic_qr_url=dynamic_qr_url,
        vietqr_payload=vietqr_payload,
        auto_reconcile_enabled=auto_reconcile,
        has_fixed_amount=bool(dynamic_qr_url),
        has_fixed_memo=bool(dynamic_qr_url),
        expected_amount_vnd=int(btr.expected_amount_vnd),
        received_amount_vnd=int(btr.received_amount_vnd) if btr.received_amount_vnd is not None else None,
        transfer_reference=btr.transfer_reference,
        status=btr.status,  # type: ignore[arg-type]
        status_label_vi=BANK_TRANSFER_STATUS_LABELS_VI.get(btr.status, btr.status),
        guidance_vi=(
            "Quét mã VietQR bằng ứng dụng ngân hàng — số tiền và nội dung chuyển khoản được điền sẵn."
            if dynamic_qr_url
            else TRANSFER_GUIDANCE_VI
        ),
        customer_reported_at=btr.customer_reported_at,
        verified_at=btr.verified_at,
        reservation_expires_at=order.reservation_expires_at,
    )


def render_order_dynamic_vietqr_png(
    session: Session,
    *,
    settings: Settings,
    customer: CustomerPrincipal,
    order_public_id: str,
) -> tuple[bytes, str]:
    """Render a server-computed EMVCo dynamic VietQR PNG strictly for an owned order."""
    if not settings.bank_transfer_dynamic_qr_enabled:
        raise AppServiceError(
            503,
            "BANK_TRANSFER_DYNAMIC_QR_DISABLED",
            "Mã VietQR động theo từng đơn hàng hiện chưa được bật.",
        )
    order = session.scalar(
        select(CommerceOrder).where(
            CommerceOrder.source_namespace == customer.source_namespace,
            CommerceOrder.public_id == order_public_id,
            CommerceOrder.customer_account_id == customer.id,
        )
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng của bạn.")

    btr = session.scalar(
        select(CommerceBankTransferRequest).where(
            CommerceBankTransferRequest.order_id == order.id,
        )
    )
    if btr is None:
        if (
            order.order_status == "AWAITING_PAYMENT"
            and order.payment_status in ("UNPAID", "FAILED", "PENDING")
            and order.selected_payment_method == "BANK_TRANSFER_MANUAL"
        ):
            create_or_get_bank_transfer_request(
                session,
                settings=settings,
                customer=customer,
                order_public_id=order_public_id,
            )
            btr = session.scalar(
                select(CommerceBankTransferRequest).where(
                    CommerceBankTransferRequest.order_id == order.id,
                )
            )
    if btr is None:
        raise AppServiceError(
            404,
            "BANK_TRANSFER_NOT_FOUND",
            "Đơn hàng này chưa có hướng dẫn chuyển khoản ngân hàng.",
        )
    amount_vnd = _compute_payable_transfer_amount_vnd(order, btr)
    try:
        payload = build_vietqr_emvco_payload(
            bank_bin=btr.bank_bin,
            account_number=btr.account_number,
            amount_vnd=amount_vnd,
            memo=btr.transfer_reference,
        )
    except ValueError as exc:
        raise AppServiceError(
            503,
            "BANK_TRANSFER_CONFIG_INVALID",
            f"Không thể tạo mã VietQR cho đơn hàng: {exc}",
        ) from exc
    return render_vietqr_png_bytes(payload)


def create_or_get_bank_transfer_request(
    session: Session,
    *,
    settings: Settings,
    customer: CustomerPrincipal,
    order_public_id: str,
) -> BankTransferPublicInfo:
    """Create or return the frozen bank transfer instruction snapshot for an owned order."""
    qr_sha256, has_verified_static_qr = resolve_bank_transfer_configuration(settings)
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
        return serialize_bank_transfer_public(existing, order=order, settings=settings)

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

    if order.fulfillment_mode in ("PICKUP_IN_STOCK", "DELIVERY"):
        resv_rows = list(
            session.scalars(
                select(CommerceStockReservation).where(CommerceStockReservation.order_id == order.id)
            )
        )
        if not resv_rows or any(
            r.status != "ACTIVE" or (_as_utc(r.expires_at) is not None and _as_utc(r.expires_at) <= now)  # type: ignore[operator]
            for r in resv_rows
        ):
            raise AppServiceError(
                409,
                "RESERVATION_EXPIRED",
                "Thời gian giữ hàng của đơn không còn hiệu lực. Vui lòng đặt lại đơn.",
            )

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
        account_number=re.sub(r"[\s\-]+", "", settings.bank_transfer_account_number.strip()),
        account_name=settings.bank_transfer_account_name.strip(),
        qr_sha256=qr_sha256,
        qr_is_static=bool(has_verified_static_qr and not settings.bank_transfer_dynamic_qr_enabled),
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
    from app.modules.commerce.order_realtime_bus import notify_order_realtime

    notify_order_realtime(
        source_namespace=order.source_namespace,
        customer_account_id=order.customer_account_id,
        order_public_id=order.public_id,
        location_id=order.fulfilling_location_id,
        event_type="BANK_TRANSFER_CREATED",
    )
    return serialize_bank_transfer_public(btr, order=order, settings=settings)


def report_bank_transfer_sent(
    session: Session,
    *,
    customer: CustomerPrincipal,
    order_public_id: str,
    note: str | None = None,
    settings: Settings | None = None,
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
        return serialize_bank_transfer_public(btr, order=order, settings=settings)
    if btr.status == "CUSTOMER_REPORTED":
        return serialize_bank_transfer_public(btr, order=order, settings=settings)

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
    if btr.status == "RECONCILIATION_REQUIRED" and 0 < order.paid_amount_vnd < order.total_payable_vnd:
        # Part of the money is already on the books: only note that more is on its way, never undo that state.
        if btr.customer_reported_at is None:
            btr.customer_reported_at = btr.updated_at = now
            btr.customer_report_note = (note or "").strip()[:300] or None
            session.add(
                CommerceOrderEvent(
                    order_id=order.id,
                    actor_type="CUSTOMER",
                    actor_ref_id=customer.public_id,
                    event_type="BANK_TRANSFER_REST_REPORTED",
                    summary_vi="Khách hàng báo đã chuyển phần còn thiếu; đang chờ cửa hàng xác minh.",
                    created_at=now,
                )
            )
            session.commit()
        return serialize_bank_transfer_public(btr, order=order, settings=settings)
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
    from app.modules.commerce.cart_checkout_service import clear_cart_items_matching_order_in_tx

    clear_cart_items_matching_order_in_tx(session, order=order)
    session.commit()
    session.refresh(btr)
    from app.modules.commerce.order_realtime_bus import notify_order_realtime

    notify_order_realtime(
        source_namespace=order.source_namespace,
        customer_account_id=order.customer_account_id,
        order_public_id=order.public_id,
        location_id=order.fulfilling_location_id,
        event_type="BANK_TRANSFER_REPORTED",
    )
    return serialize_bank_transfer_public(btr, order=order, settings=settings)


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

    cust_ids = sorted({int(order.customer_account_id) for _btr, order, _loc in rows})
    cust_map = (
        {
            int(c.id): c
            for c in session.scalars(
                select(StorefrontCustomerAccount).where(StorefrontCustomerAccount.id.in_(cust_ids))
            )
        }
        if cust_ids
        else {}
    )
    items = [
        {
            "request_id": btr.public_id,
            "order_id": order.public_id,
            "order_code": order.order_code,
            "customer_code": format_customer_code(int(order.customer_account_id)),
            "customer_name": cust_map[int(order.customer_account_id)].full_name
            if int(order.customer_account_id) in cust_map
            else "",
            "location_id": loc.public_id,
            "location_name": loc.location_name,
            "order_status": order.order_status,
            "payment_status": order.payment_status,
            "order_paid_vnd": int(order.paid_amount_vnd),
            "bank_short_name": btr.bank_short_name,
            "bank_name": _normalize_bank_name_vi(btr.bank_name, btr.bank_bin),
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


# Receipts of these outcomes reached the store's account and count towards paid_amount_vnd.
_COUNTED_RECEIPT_OUTCOMES = (
    "VERIFIED_PAID",
    "RECONCILIATION_REQUIRED",
    "OVERPAID_REVIEW",
    "LATE_PAYMENT_EXCEPTION",
)
_COUNTED_ATTEMPT_STATUSES = ("PAID", "DUPLICATE_PAID_EXCEPTION", "LATE_PAID_EXCEPTION")


def _lock_bank_tx_ref(session: Session, *, ns: str, tx_ref: str) -> None:
    """Serialize every flow handling one bank transaction. Always taken BEFORE the order row lock."""
    tag = f"com_bt_evt:{ns}:{tx_ref.lower()}"
    key = int.from_bytes(hashlib.sha256(tag.encode("utf-8")).digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": key})


def _find_receipt(session: Session, *, ns: str, tx_ref: str) -> CommerceBankTransferEvent | None:
    return session.scalar(
        select(CommerceBankTransferEvent).where(
            CommerceBankTransferEvent.source_namespace == ns,
            func.lower(func.btrim(CommerceBankTransferEvent.bank_transaction_ref)) == tx_ref.lower(),
        )
    )


def _find_request_by_tx_ref(session: Session, *, ns: str, tx_ref: str) -> CommerceBankTransferRequest | None:
    return session.scalar(
        select(CommerceBankTransferRequest).where(
            CommerceBankTransferRequest.source_namespace == ns,
            func.lower(func.btrim(CommerceBankTransferRequest.bank_transaction_ref)) == tx_ref.lower(),
        )
    )


def _bank_money(session: Session, *, order: CommerceOrder) -> tuple[Decimal, Decimal]:
    """(bank money counted on the order, sum of its bank receipts). Equal unless receipts are missing."""
    receipts = Decimal(
        session.scalar(
            select(func.coalesce(func.sum(CommerceBankTransferEvent.amount_vnd), 0)).where(
                CommerceBankTransferEvent.matched_order_id == order.id,
                CommerceBankTransferEvent.outcome_status.in_(_COUNTED_RECEIPT_OUTCOMES),
            )
        )
        or 0
    )
    gateway = Decimal(
        session.scalar(
            select(func.coalesce(func.sum(CommercePaymentAttempt.amount_vnd), 0)).where(
                CommercePaymentAttempt.order_id == order.id,
                CommercePaymentAttempt.status.in_(_COUNTED_ATTEMPT_STATUSES),
            )
        )
        or 0
    )
    return Decimal(order.paid_amount_vnd) - gateway, receipts


def _legacy_receipt_ref(session: Session, *, order: CommerceOrder, btr: CommerceBankTransferRequest) -> str | None:
    """Ref whose money the former staff flow added to paid_amount_vnd without writing a receipt row."""
    ref = (btr.bank_transaction_ref or "").strip()
    if not ref or _find_receipt(session, ns=order.source_namespace, tx_ref=ref) is not None:
        return None
    bank_paid, receipts = _bank_money(session, order=order)
    return ref if bank_paid > receipts else None


def list_bank_receipt_mismatches(session: Session, *, source_namespace: str) -> list[dict[str, Any]]:
    """Read-only: orders whose counted bank money is not backed by receipts, for an authorised person to settle."""
    receipts = (
        select(
            CommerceBankTransferEvent.matched_order_id.label("order_id"),
            func.sum(CommerceBankTransferEvent.amount_vnd).label("total"),
        )
        .where(CommerceBankTransferEvent.outcome_status.in_(_COUNTED_RECEIPT_OUTCOMES))
        .group_by(CommerceBankTransferEvent.matched_order_id)
        .subquery()
    )
    gateway = (
        select(CommercePaymentAttempt.order_id, func.sum(CommercePaymentAttempt.amount_vnd).label("total"))
        .where(CommercePaymentAttempt.status.in_(_COUNTED_ATTEMPT_STATUSES))
        .group_by(CommercePaymentAttempt.order_id)
        .subquery()
    )
    recorded = func.coalesce(receipts.c.total, 0) + func.coalesce(gateway.c.total, 0)
    # The generated sales history was loaded as already paid and never had bank receipts.
    loaded_as_paid = select(CommerceOrderEvent.order_id).where(
        CommerceOrderEvent.event_type == "SYNTHETIC_PAYMENT_RECORDED"
    )
    rows = session.execute(
        select(CommerceOrder, CommerceBankTransferRequest, recorded, func.coalesce(gateway.c.total, 0))
        .outerjoin(receipts, receipts.c.order_id == CommerceOrder.id)
        .outerjoin(gateway, gateway.c.order_id == CommerceOrder.id)
        .outerjoin(CommerceBankTransferRequest, CommerceBankTransferRequest.order_id == CommerceOrder.id)
        .where(
            CommerceOrder.source_namespace == source_namespace,
            CommerceOrder.paid_amount_vnd != recorded,
            CommerceOrder.id.not_in(loaded_as_paid),
        )
        # Named columns only: this listing is also read while a migration is waiting, before newer columns exist.
        .options(
            load_only(
                CommerceOrder.order_code,
                CommerceOrder.order_status,
                CommerceOrder.payment_status,
                CommerceOrder.total_payable_vnd,
                CommerceOrder.paid_amount_vnd,
            )
        )
        .order_by(CommerceOrder.id)
    ).all()
    out: list[dict[str, Any]] = []
    for order, btr, recorded_total, gateway_total in rows:
        # One old confirmation is still fully described by its own request row (ref + amount).
        if (
            btr is not None
            and _legacy_receipt_ref(session, order=order, btr=btr) is not None
            and Decimal(order.paid_amount_vnd) - Decimal(gateway_total) == Decimal(btr.received_amount_vnd or 0)
        ):
            continue
        out.append(
            {
                "order_code": order.order_code,
                "order_status": order.order_status,
                "payment_status": order.payment_status,
                "total_payable_vnd": int(order.total_payable_vnd),
                "paid_amount_vnd": int(order.paid_amount_vnd),
                "recorded_receipts_vnd": int(recorded_total),
                "difference_vnd": int(Decimal(order.paid_amount_vnd) - Decimal(recorded_total)),
                "bank_transaction_ref": btr.bank_transaction_ref if btr is not None else None,
            }
        )
    return out


def unexplained_bank_money(session: Session, order: CommerceOrder) -> bool:
    """The order counts bank money that no receipt, and no old confirmation on its request, accounts for."""
    bank_paid, receipts = _bank_money(session, order=order)
    if bank_paid == receipts:
        return False
    btr = session.scalar(select(CommerceBankTransferRequest).where(CommerceBankTransferRequest.order_id == order.id))
    return (
        btr is None
        or _legacy_receipt_ref(session, order=order, btr=btr) is None
        or bank_paid != Decimal(btr.received_amount_vnd or 0)
    )


def confirm_fully_paid_order_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    total: Decimal,
    dedup_key: str,
    actor_user_id: int | None,
    staff_agreed: bool,
    now: datetime,
) -> str | None:
    """Turn an order whose money is all there into a confirmed one. Returns why the goods cannot be supplied, if so.

    ``staff_agreed``: a person chose to go on with an order whose time had run out, so its goods are looked for again.
    """
    from app.modules.commerce.cart_checkout_service import clear_cart_items_matching_order_in_tx

    clear_cart_items_matching_order_in_tx(session, order=order)
    confirmed_before = (
        session.scalar(
            select(CommerceOutboxEvent.id)
            .where(CommerceOutboxEvent.aggregate_id == order.public_id, CommerceOutboxEvent.event_type == "PAYMENT_CONFIRMED")
            .limit(1)
        )
        is not None
    )
    fail_code: str | None = None
    if order.fulfillment_mode in ("PICKUP_IN_STOCK", "DELIVERY"):
        supplied, fail_code = commit_reservations_and_deduct_stock_in_tx(session, order=order, actor_user_id=actor_user_id)
    elif confirmed_before:
        supplied = True  # its goods were never taken away, only its money was in question
    elif staff_agreed:
        supplied = resume_paid_order_in_tx(session, order=order, now=now)
    else:
        supplied = start_paid_order_in_tx(session, order=order, now=now)
    if not supplied:
        return fail_code or "LATE_PAYMENT_OUT_OF_STOCK"

    order.settled_amount_vnd = total
    order.payment_status = "PAID"
    order.order_status = "CONFIRMED"
    order.version = int(order.version) + 1
    btr = session.scalar(
        select(CommerceBankTransferRequest).where(CommerceBankTransferRequest.order_id == order.id).with_for_update()
    )
    if btr is not None:
        btr.status = "VERIFIED_PAID"
        btr.verified_at = btr.updated_at = now
    if confirmed_before:
        return None
    if order.fulfillment_mode == "PICKUP_IN_STOCK":
        order.fulfillment_status = "PREPARING"
    elif order.fulfillment_mode == "DELIVERY":
        order.fulfillment_status = "AWAITING_CONFIRMATION"
    from app.modules.commerce.voucher_service import mark_voucher_paid_for_order_in_tx

    mark_voucher_paid_for_order_in_tx(session, order=order, now=now)

    from app.modules.commerce.loyalty_service import earn_points_for_paid_order_in_tx

    earn_points_for_paid_order_in_tx(session, order=order, now=now)
    session.add(
        CommerceOutboxEvent(
            public_id=f"cout_{secrets.token_hex(10)}",
            source_namespace=order.source_namespace,
            event_type="PAYMENT_CONFIRMED",
            aggregate_type="COMMERCE_ORDER",
            aggregate_id=order.public_id,
            dedup_key=dedup_key,
            payload_json=json.dumps(
                {"order_code": order.order_code, "amount_vnd": int(total), "method": order.selected_payment_method}
            ),
            status="PENDING",
            next_retry_at=now,
            created_at=now,
        )
    )
    return None


def _apply_bank_receipt_in_tx(
    session: Session,
    *,
    settings: Settings,
    order: CommerceOrder,
    btr: CommerceBankTransferRequest,
    tx_ref: str,
    amount: Decimal,
    bank_bin: str,
    recipient_account: str,
    memo: str,
    memo_matches: bool,
    occurred_at: datetime,
    current_user: AuthUserPublic | None,
    source_label: str,
    now: datetime,
) -> CommerceBankTransferEvent:
    """Count one bank credit: write its immutable receipt and derive the order state from the TOTAL received.

    Single path for staff confirmation, statement reconciliation and the bank webhook. The caller holds the ref,
    order and request locks (in that order) and has already ruled out a replay of `tx_ref`.
    """
    ns = order.source_namespace
    expected = Decimal(btr.expected_amount_vnd)
    exp_utc = _as_utc(order.reservation_expires_at)
    already_paid = order.payment_status in (
        "PAID",
        "PARTIALLY_REFUNDED",
        "REFUND_PENDING",
        "REFUNDED",
        "OVERPAID_REVIEW",
    )
    late = (
        order.order_status in ("CANCELLED", "EXPIRED", "EXCEPTION_REVIEW")
        or btr.status in ("CANCELLED", "EXPIRED")
        or (exp_utc is not None and (now >= exp_utc or occurred_at >= exp_utc))
    )
    legacy_ref = _legacy_receipt_ref(session, order=order, btr=btr)
    bank_paid, _receipts = _bank_money(session, order=order)
    unexplained = unexplained_bank_money(session, order)

    before = Decimal(order.paid_amount_vnd)
    total = before + amount
    order.paid_amount_vnd = total
    order.updated_at = now
    if not already_paid:
        # The request row keeps an old ref that has no receipt: it is the only proof that money was counted.
        if legacy_ref is None:
            btr.bank_transaction_ref = tx_ref
        btr.received_amount_vnd = bank_paid + amount
        btr.transfer_occurred_at = occurred_at
        btr.status = "RECONCILIATION_REQUIRED"
        btr.updated_at = now
        if current_user is not None:
            btr.verified_by_user_id = current_user.id
            btr.verified_at = now

    exc_type: str | None
    if already_paid:
        outcome = order.payment_status = "OVERPAID_REVIEW"
        exc_type, event_type = "DUPLICATE_BANK_TRANSFER_ON_PAID_ORDER", "BANK_TRANSFER_DUPLICATE_PAID"
        summary_vi = (
            f"Đơn {order.order_code} nhận thêm giao dịch chuyển khoản {_format_vnd(amount)} ₫ "
            f"(mã {tx_ref}); không xuất kho lần hai, chuyển đối soát khoản chuyển thừa."
        )
    elif late:
        release_order_reservations_in_tx(
            session, order=order, target_status="EXPIRED", reason="RESERVATION_EXPIRED"
        )
        order.order_status = "EXCEPTION_REVIEW"
        outcome = order.payment_status = "LATE_PAYMENT_EXCEPTION"
        exc_type, event_type = "LATE_BANK_TRANSFER_CANCELLED_OR_EXPIRED", "BANK_TRANSFER_LATE_EXCEPTION"
        summary_vi = (
            f"Nhận {_format_vnd(amount)} ₫ (mã {tx_ref}) sau khi đơn {order.order_code} đã hủy/hết hạn; "
            "không tự mở đơn, đã chuyển đối soát."
        )
    elif not memo_matches:
        outcome = order.payment_status = "RECONCILIATION_REQUIRED"
        exc_type = event_type = "BANK_TRANSFER_MEMO_MISMATCH"
        summary_vi = (
            f"Giao dịch {tx_ref} ({_format_vnd(amount)} ₫) sai nội dung chuyển khoản "
            f"(cần {btr.transfer_reference}); chuyển đối soát."
        )
    elif unexplained:
        outcome = order.payment_status = "RECONCILIATION_REQUIRED"
        exc_type, event_type = "BANK_TRANSFER_UNEXPLAINED_BALANCE", "BANK_TRANSFER_RECONCILIATION"
        summary_vi = (
            f"Nhận {_format_vnd(amount)} ₫ (mã {tx_ref}) nhưng đơn {order.order_code} đang có số tiền ghi nhận "
            "trước đây không khớp chứng từ; cần đối soát trước khi xác nhận đủ tiền."
        )
    elif total < expected:
        outcome = order.payment_status = "RECONCILIATION_REQUIRED"
        exc_type = event_type = "BANK_TRANSFER_UNDERPAID"
        summary_vi = (
            f"Khách chuyển thiếu cho đơn {order.order_code}: đã nhận {_format_vnd(total)} ₫ "
            f"/ cần {_format_vnd(expected)} ₫ (mã {tx_ref}); còn thiếu {_format_vnd(expected - total)} ₫."
        )
        btr.customer_reported_at = None  # the customer can now tell the store about the rest
        if before == 0:
            # Real money arrived, so the goods wait for the rest. Once only: later parts never prolong it by themselves.
            extend_hold_for_missing_money_in_tx(session, order=order, settings=settings, now=now)
    elif total > expected:
        outcome = order.payment_status = "OVERPAID_REVIEW"
        exc_type = event_type = "BANK_TRANSFER_OVERPAID"
        summary_vi = (
            f"Khách chuyển thừa cho đơn {order.order_code}: đã nhận {_format_vnd(total)} ₫ "
            f"/ cần {_format_vnd(expected)} ₫ (mã {tx_ref}); chờ cửa hàng xác nhận đơn và hoàn phần thừa."
        )
    else:
        fail_code = confirm_fully_paid_order_in_tx(
            session,
            order=order,
            total=total,
            dedup_key=f"bank_transfer_paid:{order.public_id}:{btr.public_id}",
            actor_user_id=current_user.id if current_user is not None else None,
            staff_agreed=False,
            now=now,
        )
        if fail_code is not None:
            order.order_status = "EXCEPTION_REVIEW"
            outcome = order.payment_status = "LATE_PAYMENT_EXCEPTION"
            exc_type, event_type = fail_code, "BANK_TRANSFER_STOCK_EXCEPTION"
            summary_vi = (
                f"Đã nhận đủ {_format_vnd(total)} ₫ (mã {tx_ref}) nhưng kho không đủ hàng "
                f"cho đơn {order.order_code}; chuyển đối soát."
            )
        else:
            exc_type, event_type = None, "BANK_TRANSFER_VERIFIED_PAID"
            outcome = "VERIFIED_PAID"
            summary_vi = (
                f"Đã xác nhận nhận đủ chuyển khoản {_format_vnd(total)} ₫ (mã {tx_ref}) cho đơn {order.order_code}."
            )

    exc_row: CommerceReconciliationException | None = None
    if exc_type is not None:
        exc_row = CommerceReconciliationException(
            public_id=f"rexc_{secrets.token_hex(10)}",
            tenant_id=order.tenant_id,
            source_namespace=ns,
            order_id=order.id,
            exception_type=exc_type,
            amount_vnd=amount,
            status="OPEN",
            summary_vi=summary_vi[:300],
            created_at=now,
        )
        session.add(exc_row)
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="STAFF" if current_user is not None else "PROVIDER",
            actor_ref_id=current_user.username if current_user is not None else source_label,
            event_type=event_type,
            summary_vi=summary_vi,
            created_at=now,
        )
    )
    session.flush()
    receipt = CommerceBankTransferEvent(
        public_id=f"bte_{secrets.token_hex(10)}",
        tenant_id=order.tenant_id,
        source_namespace=ns,
        bank_transaction_ref=tx_ref,
        bank_bin=bank_bin,
        recipient_account_number=recipient_account,
        amount_vnd=amount,
        currency="VND",
        transfer_memo=memo[:500],
        parsed_order_code=order.order_code if memo_matches else None,
        matched_order_id=order.id,
        matched_btr_id=btr.id,
        outcome_status=outcome,
        summary_vi=summary_vi[:300],
        reconciliation_exception_id=exc_row.id if exc_row is not None else None,
        occurred_at=occurred_at,
        received_at=now,
    )
    session.add(receipt)
    session.flush()
    return receipt


def _staff_verify_result(
    order: CommerceOrder, btr: CommerceBankTransferRequest, *, summary_vi: str, idempotent_replay: bool
) -> dict[str, Any]:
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
        "idempotent_replay": idempotent_replay,
    }


def verify_admin_bank_transfer(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    btr_public_id: str,
    payload: AdminBankTransferVerifyRequest,
) -> dict[str, Any]:
    """Staff statement verification with RBAC branch checks, global lock order, idempotent tx-ref replay & central audit."""
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    session.execute(text("SET LOCAL lock_timeout = '8s'"))

    btr_lookup = session.execute(
        select(CommerceBankTransferRequest.id, CommerceBankTransferRequest.order_id).where(
            CommerceBankTransferRequest.source_namespace == ns,
            CommerceBankTransferRequest.public_id == btr_public_id,
        )
    ).first()
    if btr_lookup is None:
        raise AppServiceError(404, "BANK_TRANSFER_NOT_FOUND", "Không tìm thấy yêu cầu chuyển khoản.")

    cleaned_tx_ref = (payload.bank_transaction_ref or "").strip() or None
    cleaned_note = (payload.bank_statement_note or "").strip() or None
    if payload.action == "CONFIRM_RECEIVED":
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
    # Global lock hierarchy shared with the webhook: bank ref -> CommerceOrder -> CommerceBankTransferRequest!
    if cleaned_tx_ref:
        _lock_bank_tx_ref(session, ns=ns, tx_ref=cleaned_tx_ref)
    order = session.scalar(
        select(CommerceOrder).where(CommerceOrder.id == int(btr_lookup.order_id)).with_for_update()
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng liên quan.")

    btr = session.scalar(
        select(CommerceBankTransferRequest)
        .where(CommerceBankTransferRequest.id == int(btr_lookup.id))
        .with_for_update()
    )
    if btr is None:
        raise AppServiceError(404, "BANK_TRANSFER_NOT_FOUND", "Không tìm thấy yêu cầu chuyển khoản.")

    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    loc = session.get(OrgLocation, order.fulfilling_location_id)
    if loc is None:
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh xử lý đơn hàng.")
    assert_location_id_permitted(scope, loc.public_id)

    receipt = _find_receipt(session, ns=ns, tx_ref=cleaned_tx_ref) if cleaned_tx_ref else None
    legacy_ref = _legacy_receipt_ref(session, order=order, btr=btr)
    if cleaned_tx_ref:
        other_btr = _find_request_by_tx_ref(session, ns=ns, tx_ref=cleaned_tx_ref)
        if (receipt is not None and receipt.matched_order_id not in (None, order.id)) or (
            other_btr is not None and other_btr.id != btr.id
        ):
            raise AppServiceError(
                409,
                "DUPLICATE_BANK_TRANSACTION_REF",
                "Mã giao dịch ngân hàng này đã được sử dụng cho một đơn hàng khác.",
            )
        if receipt is not None and receipt.matched_order_id is None:
            if receipt.outcome_status == "REJECTED_INVALID_ACCOUNT":
                raise AppServiceError(
                    409,
                    "BANK_TRANSACTION_REJECTED",
                    "Giao dịch này đã bị loại vì sai tài khoản nhận hoặc sai loại tiền; không thể ghi nhận cho đơn hàng.",
                )
            raise AppServiceError(
                409,
                "BANK_TRANSACTION_UNMATCHED",
                "Giao dịch này đang nằm trong danh sách đối soát vì nội dung chuyển khoản không xác định được đơn hàng.",
            )

    if payload.action == "CONFIRM_RECEIVED" and cleaned_tx_ref:
        # Sending the same bank transaction again never adds money; it only reports the stored result.
        is_legacy_replay = legacy_ref is not None and legacy_ref.lower() == cleaned_tx_ref.lower()
        if receipt is not None or is_legacy_replay:
            stored_amount = int(receipt.amount_vnd if receipt is not None else btr.received_amount_vnd or 0)
            if stored_amount != payload.received_amount_vnd or (payload.currency or "VND").strip().upper() != "VND":
                raise AppServiceError(
                    409,
                    "BANK_TRANSACTION_REF_CONFLICT",
                    f"Mã giao dịch này đã được ghi nhận với số tiền {_format_vnd(stored_amount)} ₫; "
                    "không thể ghi nhận lại với số tiền hoặc loại tiền khác.",
                )
            return _staff_verify_result(
                order,
                btr,
                summary_vi=receipt.summary_vi
                if receipt is not None
                else f"Mã giao dịch {cleaned_tx_ref} đã được ghi nhận trước đó cho đơn {order.order_code}.",
                idempotent_replay=True,
            )

    if btr.status == "VERIFIED_PAID":
        raise AppServiceError(
            409,
            "BANK_TRANSFER_ALREADY_VERIFIED",
            "Khoản chuyển khoản này đã được xác nhận nhận tiền trước đó.",
        )

    actor_role = current_user.role
    outcome_status = btr.status
    summary_vi = ""

    if payload.action == "REJECT":
        if not cleaned_note or len(cleaned_note) < 4:
            raise AppServiceError(422, "REASON_REQUIRED", "Vui lòng nhập lý do chưa xác minh được giao dịch.")
        bank_paid, _receipts = _bank_money(session, order=order)
        if bank_paid > 0:
            raise AppServiceError(
                409,
                "BANK_TRANSFER_HAS_RECEIVED_MONEY",
                f"Đơn đã ghi nhận {_format_vnd(bank_paid)} ₫ chuyển khoản nên không thể từ chối; "
                "vui lòng xử lý qua đối soát hoặc hoàn tiền.",
            )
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
        # Marking for review counts no money, so it must not overwrite the trace of money already counted.
        if legacy_ref is None and receipt is None:
            if cleaned_tx_ref:
                btr.bank_transaction_ref = cleaned_tx_ref
            if payload.received_amount_vnd is not None and Decimal(order.paid_amount_vnd) == 0:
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
        # CONFIRM_RECEIVED of a transaction that was never counted before.
        assert cleaned_tx_ref is not None and payload.received_amount_vnd is not None
        if order.payment_status in ("PAID", "REFUND_PENDING", "PARTIALLY_REFUNDED", "REFUNDED"):
            raise AppServiceError(
                409,
                "ORDER_ALREADY_PAID",
                "Đơn hàng này đã ghi nhận thanh toán trước đó; không thể xác nhận lần hai.",
            )
        if order.order_status not in ("AWAITING_PAYMENT", "CANCELLED", "EXPIRED", "EXCEPTION_REVIEW"):
            raise AppServiceError(
                409,
                "ORDER_NOT_AWAITING_PAYMENT",
                "Đơn hàng hiện không ở trạng thái chờ thanh toán.",
            )

        received_dec = Decimal(payload.received_amount_vnd)
        occurred_utc = _as_utc(payload.transfer_occurred_at) or now
        supplied_currency = (payload.currency or "VND").strip().upper()
        supplied_account = (payload.recipient_account_number or "").strip() or None
        supplied_memo = (payload.transfer_memo or "").strip() or None
        btr.bank_statement_note = cleaned_note

        if supplied_currency != (order.currency or "VND").upper() or (
            supplied_account is not None and supplied_account != btr.account_number.strip()
        ):
            # Not our money: count nothing and write no receipt, so a corrected entry of the same ref still works.
            if legacy_ref is None:
                btr.bank_transaction_ref = cleaned_tx_ref
            btr.status = "RECONCILIATION_REQUIRED"
            btr.transfer_occurred_at = occurred_utc
            btr.verified_by_user_id = current_user.id
            btr.verified_at = now
            btr.updated_at = now
            order.payment_status = "RECONCILIATION_REQUIRED"
            order.updated_at = now
            summary_vi = (
                f"Giao dịch {cleaned_tx_ref} cho đơn {order.order_code} sai tài khoản nhận hoặc tiền tệ; "
                "chuyển đối soát."
            )
            session.add(
                CommerceReconciliationException(
                    public_id=f"rexc_{secrets.token_hex(10)}",
                    tenant_id=order.tenant_id,
                    source_namespace=ns,
                    order_id=order.id,
                    exception_type="BANK_TRANSFER_WRONG_ACCOUNT_OR_CURRENCY",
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
                    event_type="BANK_TRANSFER_RECONCILIATION",
                    summary_vi=summary_vi,
                    created_at=now,
                )
            )
        else:
            memo_codes = extract_order_codes_from_transfer_memo(supplied_memo) if supplied_memo is not None else None
            summary_vi = _apply_bank_receipt_in_tx(
                session,
                settings=settings,
                order=order,
                btr=btr,
                tx_ref=cleaned_tx_ref,
                amount=received_dec,
                bank_bin=btr.bank_bin,
                recipient_account=btr.account_number.strip(),
                memo=supplied_memo or cleaned_note or "Nhân viên xác nhận theo sao kê",
                memo_matches=memo_codes is None or memo_codes == [btr.transfer_reference.upper()],
                occurred_at=occurred_utc,
                current_user=current_user,
                source_label="STAFF_VERIFY",
                now=now,
            ).summary_vi
        outcome_status = btr.status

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
            "bank_transaction_ref": cleaned_tx_ref or btr.bank_transaction_ref,
            "expected_amount_vnd": int(btr.expected_amount_vnd),
            "received_amount_vnd": payload.received_amount_vnd,
            "outcome_status": outcome_status,
        },
        now=now,
    )
    try:
        session.commit()
        invalidate_catalog_cache(ns)
        from app.modules.analytics.live_today import notify_live_sale_recorded
        from app.modules.commerce.order_realtime_bus import notify_order_realtime

        notify_order_realtime(
            source_namespace=ns,
            customer_account_id=order.customer_account_id,
            order_public_id=order.public_id,
            location_id=order.fulfilling_location_id,
            event_type=f"BANK_TRANSFER_{payload.action}",
        )
        notify_live_sale_recorded(ns)
    except IntegrityError as exc:
        session.rollback()
        if any(ix in str(getattr(exc, "orig", exc)) for ix in ("uq_com_btr_ns_bank_tx_ref", "uq_com_bt_evt_ns_tx_ref")):
            raise AppServiceError(
                409,
                "DUPLICATE_BANK_TRANSACTION_REF",
                "Mã giao dịch ngân hàng này đã được sử dụng cho một đơn hàng khác.",
            )
        raise

    return _staff_verify_result(order, btr, summary_vi=summary_vi, idempotent_replay=False)


_MEMO_ORDER_CODE_RE = re.compile(r"\bONL[\s\-]*(\d{6})[\s\-]*([0-9A-Fa-f]{6})\b", re.IGNORECASE)


def extract_order_codes_from_transfer_memo(memo: str) -> list[str]:
    """Extract distinct canonical ONL-YYMMDD-XXXXXX order references from bank transfer memo (never matches by amount)."""
    seen: list[str] = []
    for match in _MEMO_ORDER_CODE_RE.finditer(memo or ""):
        code = f"ONL-{match.group(1)}-{match.group(2).upper()}"
        if code not in seen:
            seen.append(code)
    return seen


def verify_sepay_webhook_auth(
    *,
    settings: Settings,
    authorization_header: str | None,
) -> None:
    """Fail-closed constant-time verification for SePay 'Authorization: Apikey <key>' webhook requests."""
    configured_key = (settings.sepay_webhook_api_key or "").strip()
    if not settings.sepay_enabled or not configured_key:
        raise AppServiceError(
            503,
            "SEPAY_WEBHOOK_DISABLED",
            "Cổng nhận thông báo chuyển khoản tự động SePay chưa được bật hoặc chưa cấu hình API Key.",
        )
    raw_header = (authorization_header or "").strip()
    if not raw_header:
        raise AppServiceError(
            401,
            "INVALID_SEPAY_API_KEY",
            "Thiếu header Authorization Apikey của SePay.",
        )
    parts = raw_header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() not in ("apikey", "bearer"):
        raise AppServiceError(
            401,
            "INVALID_SEPAY_API_KEY",
            "Định dạng Authorization của SePay không hợp lệ.",
        )
    provided_key = parts[1].strip()
    if not provided_key or not hmac.compare_digest(
        configured_key.encode("utf-8"),
        provided_key.encode("utf-8"),
    ):
        raise AppServiceError(
            401,
            "INVALID_SEPAY_API_KEY",
            "API Key xác thực webhook SePay không khớp.",
        )


def _parse_sepay_transaction_datetime(raw_dt: str | None) -> datetime | None:
    text_dt = (raw_dt or "").strip()
    if not text_dt:
        return None
    vn_tz = timezone(timedelta(hours=7))
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text_dt, fmt).replace(tzinfo=vn_tz).astimezone(timezone.utc)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(text_dt.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=vn_tz).astimezone(timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def process_sepay_webhook(
    session: Session,
    *,
    settings: Settings,
    payload: SepayWebhookPayload,
) -> dict[str, Any]:
    """Reconcile an authenticated SePay bank transaction webhook into CommerceOrder payment state."""
    if payload.transferType.strip().lower() != "in":
        return {
            "success": True,
            "ignored": True,
            "reason": "NON_INCOMING_TRANSFER",
            "sepay_id": payload.id,
        }

    if payload.transferAmount <= 0 or payload.transferAmount != int(payload.transferAmount):
        raise AppServiceError(
            422,
            "INVALID_SEPAY_AMOUNT",
            "Số tiền giao dịch SePay phải là số nguyên dương (VND).",
        )
    amount_vnd = int(payload.transferAmount)
    bank_bin = resolve_bank_bin_from_gateway(payload.gateway)

    expected_account = re.sub(r"[\s\-]+", "", settings.bank_transfer_account_number.strip())
    cleaned_account = re.sub(r"[\s\-]+", "", payload.accountNumber.strip())
    cleaned_sub_account = re.sub(r"[\s\-]+", "", (payload.subAccount or "").strip())
    matched_account = (
        expected_account
        if (cleaned_account == expected_account or (cleaned_sub_account and cleaned_sub_account == expected_account))
        else cleaned_account
    )

    memo_parts: list[str] = []
    if payload.content and payload.content.strip():
        memo_parts.append(payload.content.strip())
    if payload.code and payload.code.strip():
        if not memo_parts or payload.code.strip().lower() not in memo_parts[0].lower():
            memo_parts.append(payload.code.strip())
    if not memo_parts and payload.description and payload.description.strip():
        memo_parts.append(payload.description.strip())
    combined_memo = " | ".join(memo_parts)[:500] or f"SEPAY-{payload.id}"

    tx_input = BankTransferIncomingTransactionInput(
        bank_transaction_ref=f"SEPAY-{payload.id}",
        bank_bin=bank_bin,
        recipient_account_number=matched_account,
        amount_vnd=amount_vnd,
        currency="VND",
        transfer_memo=combined_memo,
        occurred_at=_parse_sepay_transaction_datetime(payload.transactionDate),
    )
    result = reconcile_incoming_bank_transaction(
        session,
        settings=settings,
        tx=tx_input,
        current_user=None,
        source_label="SEPAY_WEBHOOK",
    )
    return {
        "success": True,
        "ignored": False,
        "sepay_id": payload.id,
        "sepay_reference_code": payload.referenceCode,
        **result,
    }


def verify_bank_webhook_signature(
    *,
    settings: Settings,
    raw_body: bytes,
    signature_header: str | None,
    token_header: str | None = None,
) -> None:
    """Verify server-to-server bank transfer webhook authenticity via HMAC-SHA256 or constant-time secret token."""
    secret = (settings.commerce_bank_webhook_secret or "").strip()
    if not secret:
        raise AppServiceError(
            503,
            "BANK_WEBHOOK_UNCONFIGURED",
            "Cổng nhận thông báo biến động số dư tự động chưa được cấu hình khóa xác thực.",
        )
    if signature_header and signature_header.strip():
        provided = signature_header.strip().lower()
        if provided.startswith("sha256="):
            provided = provided[7:]
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest().lower()
        if hmac.compare_digest(expected, provided):
            return
    if token_header and token_header.strip():
        if hmac.compare_digest(secret, token_header.strip()):
            return
    raise AppServiceError(
        401,
        "INVALID_BANK_WEBHOOK_SIGNATURE",
        "Chữ ký xác thực thông báo giao dịch ngân hàng không hợp lệ.",
    )


def _incoming_result(
    receipt: CommerceBankTransferEvent, order: CommerceOrder | None, *, idempotent_replay: bool
) -> dict[str, Any]:
    return {
        "event_id": receipt.public_id,
        "bank_transaction_ref": receipt.bank_transaction_ref,
        "parsed_order_code": receipt.parsed_order_code,
        "order_id": order.public_id if order is not None else None,
        "order_code": order.order_code if order is not None else None,
        "order_status": order.order_status if order is not None else None,
        "payment_status": order.payment_status if order is not None else None,
        "outcome_status": receipt.outcome_status,
        "summary_vi": receipt.summary_vi,
        "idempotent_replay": idempotent_replay,
    }


def _refuse_conflicting_receipt(
    session: Session, *, ns: str, order: CommerceOrder | None, tx_ref: str, amount: Decimal, now: datetime
) -> NoReturn:
    """The bank describes a known ref differently from what is on file: keep the money, tell a person once, refuse."""
    summary_vi = (
        f"Ngân hàng báo mã giao dịch {tx_ref} với số tiền {_format_vnd(amount)} ₫ hoặc mã đơn khác với thông tin "
        f"đã ghi nhận{f' cho đơn {order.order_code}' if order is not None else ''}; cần đối soát lại."
    )[:300]
    known = session.scalar(
        select(CommerceReconciliationException.id).where(
            CommerceReconciliationException.source_namespace == ns,
            CommerceReconciliationException.exception_type == "BANK_TRANSFER_REF_CONFLICT",
            CommerceReconciliationException.summary_vi == summary_vi,
        )
    )
    if known is None:
        session.add(
            CommerceReconciliationException(
                public_id=f"rexc_{secrets.token_hex(10)}",
                tenant_id=order.tenant_id if order is not None else None,
                source_namespace=ns,
                order_id=order.id if order is not None else None,
                exception_type="BANK_TRANSFER_REF_CONFLICT",
                amount_vnd=amount,
                status="OPEN",
                summary_vi=summary_vi,
                created_at=now,
            )
        )
        session.commit()
    raise AppServiceError(
        409,
        "DUPLICATE_BANK_TRANSACTION_REF",
        "Mã giao dịch ngân hàng này đã được ghi nhận với số tiền hoặc đơn hàng khác.",
    )


def reconcile_incoming_bank_transaction(
    session: Session,
    *,
    settings: Settings,
    tx: BankTransferIncomingTransactionInput,
    current_user: AuthUserPublic | None = None,
    source_label: str = "BANK_WEBHOOK",
) -> dict[str, Any]:
    """Idempotently reconcile an incoming bank credit against CommerceOrder using unique bank_transaction_ref & order_code.

    Strict invariants:
    - Never matches by amount_vnd alone (e.g. two 90.000đ orders are strictly distinguished by order_code).
    - One bank_transaction_ref can pair with at most one order; replays return idempotent stored outcome.
    - Underpayment -> RECONCILIATION_REQUIRED (no PAID, no stock deduction, no revenue).
    - Overpayment -> OVERPAID_REVIEW.
    - Missing/wrong/ambiguous memo -> RECONCILIATION_REQUIRED.
    - Late payment after reservation expiry/cancel -> LATE_PAYMENT_EXCEPTION + EXCEPTION_REVIEW.
    """
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    cleaned_tx_ref = tx.bank_transaction_ref.strip()
    cleaned_memo = tx.transfer_memo.strip()
    cleaned_bin = tx.bank_bin.strip()
    cleaned_account = tx.recipient_account_number.strip()
    cleaned_currency = tx.currency.strip().upper()
    amount_dec = Decimal(int(tx.amount_vnd))
    occurred_utc = _as_utc(tx.occurred_at) or now

    session.execute(text("SET LOCAL lock_timeout = '8s'"))
    # Serialize concurrent webhooks and staff confirmations carrying the exact same bank_transaction_ref.
    _lock_bank_tx_ref(session, ns=ns, tx_ref=cleaned_tx_ref)
    parsed_codes = extract_order_codes_from_transfer_memo(cleaned_memo)
    parsed_code = parsed_codes[0] if len(parsed_codes) == 1 else None

    def _assert_order_permitted(target: CommerceOrder) -> None:
        if current_user is None:
            return
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        loc = session.get(OrgLocation, target.fulfilling_location_id)
        if loc is not None:
            assert_location_id_permitted(scope, loc.public_id)

    receipt = _find_receipt(session, ns=ns, tx_ref=cleaned_tx_ref)
    if receipt is not None:
        known_order = session.get(CommerceOrder, receipt.matched_order_id) if receipt.matched_order_id else None
        if known_order is not None:
            _assert_order_permitted(known_order)
        if (
            int(receipt.amount_vnd) != int(amount_dec)
            or receipt.currency != cleaned_currency
            or (known_order is not None and parsed_code not in (None, known_order.order_code))
        ):
            _refuse_conflicting_receipt(
                session, ns=ns, order=known_order, tx_ref=cleaned_tx_ref, amount=amount_dec, now=now
            )
        return _incoming_result(receipt, known_order, idempotent_replay=True)

    # Staff may have noted this ref on a request without a receipt: the former flow (money already counted) or a
    # "needs review" mark (nothing counted yet, so the credit continues below when the order is the same).
    noted_btr = _find_request_by_tx_ref(session, ns=ns, tx_ref=cleaned_tx_ref)
    if noted_btr is not None:
        noted_order = session.scalar(
            select(CommerceOrder).where(CommerceOrder.id == noted_btr.order_id).with_for_update()
        )
        assert noted_order is not None
        _assert_order_permitted(noted_order)
        session.refresh(noted_btr)
        counted = _legacy_receipt_ref(session, order=noted_order, btr=noted_btr) is not None
        if (
            counted
            and parsed_code in (None, noted_order.order_code)
            and int(noted_btr.received_amount_vnd or 0) == int(amount_dec)
        ):
            return {
                "event_id": None,
                "bank_transaction_ref": noted_btr.bank_transaction_ref,
                "parsed_order_code": parsed_code,
                "order_id": noted_order.public_id,
                "order_code": noted_order.order_code,
                "order_status": noted_order.order_status,
                "payment_status": noted_order.payment_status,
                "outcome_status": "VERIFIED_PAID" if noted_order.payment_status == "PAID" else noted_btr.status,
                "summary_vi": f"Mã giao dịch {cleaned_tx_ref} đã được xác minh trước đó cho đơn {noted_order.order_code}.",
                "idempotent_replay": True,
            }
        if counted or parsed_code != noted_order.order_code:
            _refuse_conflicting_receipt(
                session, ns=ns, order=noted_order, tx_ref=cleaned_tx_ref, amount=amount_dec, now=now
            )

    # 1. Validate recipient account, bank BIN, and currency
    expected_account = re.sub(r"[\s\-]+", "", settings.bank_transfer_account_number.strip())
    expected_bin = settings.bank_transfer_bank_bin.strip()
    cleaned_account = re.sub(r"[\s\-]+", "", cleaned_account)
    if cleaned_account != expected_account or cleaned_bin != expected_bin or cleaned_currency != "VND":
        summary_vi = (
            f"Giao dịch {cleaned_tx_ref} ({_format_vnd(amount_dec)} {cleaned_currency}) không khớp tài khoản đích "
            f"({cleaned_bin}/{cleaned_account}) hoặc đơn vị tiền tệ."
        )
        exc = CommerceReconciliationException(
            public_id=f"rexc_{secrets.token_hex(10)}",
            source_namespace=ns,
            order_id=None,
            exception_type="BANK_TRANSFER_WRONG_ACCOUNT_OR_CURRENCY",
            amount_vnd=amount_dec,
            status="OPEN",
            summary_vi=summary_vi[:300],
            created_at=now,
        )
        session.add(exc)
        session.flush()
        evt = CommerceBankTransferEvent(
            public_id=f"bte_{secrets.token_hex(10)}",
            source_namespace=ns,
            bank_transaction_ref=cleaned_tx_ref,
            bank_bin=cleaned_bin,
            recipient_account_number=cleaned_account,
            amount_vnd=amount_dec,
            currency=cleaned_currency,
            transfer_memo=cleaned_memo[:500],
            parsed_order_code=parsed_code,
            matched_order_id=None,
            matched_btr_id=None,
            outcome_status="REJECTED_INVALID_ACCOUNT",
            summary_vi=summary_vi[:300],
            reconciliation_exception_id=exc.id,
            occurred_at=occurred_utc,
            received_at=now,
        )
        session.add(evt)
        session.commit()
        return {
            "event_id": evt.public_id,
            "bank_transaction_ref": cleaned_tx_ref,
            "parsed_order_code": parsed_code,
            "order_id": None,
            "order_code": None,
            "order_status": None,
            "payment_status": None,
            "outcome_status": evt.outcome_status,
            "summary_vi": summary_vi,
            "idempotent_replay": False,
        }

    # 2. Match strictly by unique order_code in memo (NEVER match by amount alone!)
    order_lookup_id: int | None = None
    if parsed_code is not None:
        order_lookup_id = session.scalar(
            select(CommerceOrder.id).where(
                CommerceOrder.source_namespace == ns,
                CommerceOrder.order_code == parsed_code,
            )
        )

    if len(parsed_codes) != 1 or order_lookup_id is None:
        exc_type = (
            "BANK_TRANSFER_AMBIGUOUS_MEMO"
            if len(parsed_codes) > 1
            else ("BANK_TRANSFER_UNKNOWN_ORDER_CODE" if parsed_code else "BANK_TRANSFER_UNMATCHED_MEMO")
        )
        summary_vi = (
            f"Giao dịch {cleaned_tx_ref} ({_format_vnd(amount_dec)} ₫) có nội dung '{cleaned_memo[:120]}' "
            "không xác định được mã đơn hàng duy nhất; không tự khớp theo số tiền, chuyển đối soát."
        )
        exc = CommerceReconciliationException(
            public_id=f"rexc_{secrets.token_hex(10)}",
            source_namespace=ns,
            order_id=None,
            exception_type=exc_type,
            amount_vnd=amount_dec,
            status="OPEN",
            summary_vi=summary_vi[:300],
            created_at=now,
        )
        session.add(exc)
        session.flush()
        evt = CommerceBankTransferEvent(
            public_id=f"bte_{secrets.token_hex(10)}",
            source_namespace=ns,
            bank_transaction_ref=cleaned_tx_ref,
            bank_bin=cleaned_bin,
            recipient_account_number=cleaned_account,
            amount_vnd=amount_dec,
            currency=cleaned_currency,
            transfer_memo=cleaned_memo[:500],
            parsed_order_code=parsed_code,
            matched_order_id=None,
            matched_btr_id=None,
            outcome_status="RECONCILIATION_REQUIRED",
            summary_vi=summary_vi[:300],
            reconciliation_exception_id=exc.id,
            occurred_at=occurred_utc,
            received_at=now,
        )
        session.add(evt)
        session.commit()
        return {
            "event_id": evt.public_id,
            "bank_transaction_ref": cleaned_tx_ref,
            "parsed_order_code": parsed_code,
            "order_id": None,
            "order_code": None,
            "order_status": None,
            "payment_status": None,
            "outcome_status": evt.outcome_status,
            "summary_vi": summary_vi,
            "idempotent_replay": False,
        }

    # 3. Lock CommerceOrder FIRST, then CommerceBankTransferRequest SECOND (global lock hierarchy!)
    order = session.scalar(
        select(CommerceOrder).where(CommerceOrder.id == int(order_lookup_id)).with_for_update()
    )
    assert order is not None
    _assert_order_permitted(order)

    btr = session.scalar(
        select(CommerceBankTransferRequest)
        .where(CommerceBankTransferRequest.order_id == order.id)
        .with_for_update()
    )
    if btr is None:
        try:
            fallback_qr_sha256, has_verified_static_qr = resolve_bank_transfer_configuration(settings)
        except AppServiceError:
            fallback_qr_sha256 = VERIFIED_MB_QR_SHA256
            has_verified_static_qr = True
        btr = CommerceBankTransferRequest(
            public_id=f"btr_{secrets.token_hex(10)}",
            tenant_id=order.tenant_id,
            source_namespace=order.source_namespace,
            order_id=order.id,
            payment_method="BANK_TRANSFER_MANUAL",
            bank_bin=expected_bin,
            bank_short_name=settings.bank_transfer_bank_short_name.strip(),
            bank_name=settings.bank_transfer_bank_name.strip(),
            account_number=expected_account,
            account_name=settings.bank_transfer_account_name.strip(),
            qr_sha256=fallback_qr_sha256,
            qr_is_static=bool(has_verified_static_qr and not settings.bank_transfer_dynamic_qr_enabled),
            expected_amount_vnd=Decimal(order.total_payable_vnd),
            transfer_reference=order.order_code,
            status="AWAITING_TRANSFER",
            created_at=now,
            updated_at=now,
        )
        session.add(btr)
        session.flush()

    evt = _apply_bank_receipt_in_tx(
        session,
        settings=settings,
        order=order,
        btr=btr,
        tx_ref=cleaned_tx_ref,
        amount=amount_dec,
        bank_bin=cleaned_bin,
        recipient_account=cleaned_account,
        memo=cleaned_memo,
        memo_matches=True,
        occurred_at=occurred_utc,
        current_user=current_user,
        source_label=source_label,
        now=now,
    )
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="APPROVAL" if current_user is not None else "OPERATIONS",
        event_action="BANK_TRANSFER_RECONCILED",
        summary_vi=evt.summary_vi,
        severity="INFO" if evt.outcome_status == "VERIFIED_PAID" else "WARNING",
        actor_user_id=current_user.id if current_user is not None else None,
        actor_username=current_user.username if current_user is not None else "bank_webhook",
        actor_role=current_user.role if current_user is not None else "system",
        location_id=order.fulfilling_location_id,
        target_type="COMMERCE_ORDER",
        target_id=order.public_id,
        outcome="SUCCEEDED",
        details={
            "event_id": evt.public_id,
            "order_code": order.order_code,
            "bank_transaction_ref": cleaned_tx_ref,
            "amount_vnd": int(amount_dec),
            "outcome_status": evt.outcome_status,
            "source_label": source_label,
        },
        now=now,
    )
    session.commit()
    invalidate_catalog_cache(ns)
    from app.modules.analytics.live_today import notify_live_sale_recorded
    from app.modules.commerce.order_realtime_bus import notify_order_realtime

    notify_order_realtime(
        source_namespace=ns,
        customer_account_id=order.customer_account_id,
        order_public_id=order.public_id,
        location_id=order.fulfilling_location_id,
        event_type=f"BANK_TRANSFER_{evt.outcome_status}",
    )
    notify_live_sale_recorded(ns)
    return _incoming_result(evt, order, idempotent_replay=False)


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
    order, refund = lock_order_and_refund(session, settings=settings, refund_public_id=refund_public_id)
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
    refresh_order_payment_status(session, order, now=now)

    summary_vi = (
        f"Đã xác nhận hoàn chuyển khoản thủ công {_format_vnd(refund.amount_vnd)} ₫ "
        f"cho đơn {order.order_code} (chứng từ {ref_clean})."
    )
    add_refund_event(
        session,
        order=order,
        refund=refund,
        event_type="MANUAL_REFUND_COMPLETED",
        summary_vi=summary_vi,
        actor=current_user,
        now=now,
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
