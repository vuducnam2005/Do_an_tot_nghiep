"""Receipts for counter sales confirmed as unpaid: take the money later, in one or several parts, or undo a wrong receipt.

The sale, its stock and its revenue stay as they were on the day of the sale.
"""

from __future__ import annotations

from decimal import Decimal
import secrets
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import OperationalSaleConflictError, OperationalSaleNotFoundError
from app.modules.audit.redaction import sanitize_audit_text
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.schemas import AuthUserPublic
from app.modules.finance.models import SalesCustomerReturn
from app.modules.organization.access import UserLocationScope, assert_location_id_permitted
from app.modules.organization.models import OrgLocation
from app.modules.products.profitability import hide_cost_without_permission
from app.modules.sales import operational_service as sales
from app.modules.sales.models import OperationalSaleCollection, OperationalSaleOrder
from app.modules.sales.operational_schemas import (
    CollectSalePaymentRequest,
    OperationalSaleOrderDetail,
    ReverseSaleCollectionRequest,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.sale_money import read_sale_money


def _vnd(amount: Decimal) -> str:
    return f"{int(amount):,} ₫".replace(",", ".")


def _lock_sale(
    session: Session, *, settings: Settings, current_user: AuthUserPublic, sale_id: str
) -> tuple[OperationalSaleOrder, UserLocationScope]:
    """Receipts and returns of one sale queue up on its row, so none of them works from an old balance."""
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = sales._resolve_scope(session, current_user=current_user, source_namespace=ns)
    sale = session.scalar(
        select(OperationalSaleOrder)
        .where(OperationalSaleOrder.source_namespace == ns, OperationalSaleOrder.public_id == sale_id.strip())
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    loc = session.get(OrgLocation, sale.location_id) if sale is not None else None
    if sale is None or loc is None:
        raise OperationalSaleNotFoundError()
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)
    return sale, scope


def _write_receipt(
    session: Session, *, sale: OperationalSaleOrder, user: AuthUserPublic, action: str, summary: str, details: dict[str, Any], **row: Any
) -> None:
    now = sales._utc_now()
    today = vietnam_date(now)
    receipt = OperationalSaleCollection(
        public_id=f"opsc_{secrets.token_hex(8)}",
        source_namespace=sale.source_namespace,
        collection_code=f"PT-{today:%Y%m%d}-{secrets.token_hex(3).upper()}",
        operational_sale_id=sale.id,
        location_id=sale.location_id,
        collected_on=today,
        created_by_user_id=user.id,
        created_at=now,
        **row,
    )
    session.add(receipt)
    session.flush()
    record_central_audit_event(
        session,
        source_namespace=sale.source_namespace,
        event_domain="OPERATIONS",
        event_action=action,
        severity="INFO" if receipt.reverses_id is None else "WARNING",
        actor_user_id=user.id,
        actor_username=user.username,
        actor_role=user.role,
        location_id=sale.location_id,
        target_type="OPERATIONAL_SALE",
        target_id=sale.sale_code,
        summary_vi=summary,
        details={
            "collection_code": receipt.collection_code,
            "amount_vnd": str(int(receipt.amount)),
            "payment_method": receipt.payment_method,
            **details,
        },
        now=now,
    )
    session.commit()
    from app.modules.analytics.live_today import notify_live_sale_recorded

    notify_live_sale_recorded(sale.source_namespace)
    session.expire_all()


@hide_cost_without_permission
def collect_sale_payment(
    session: Session, *, settings: Settings, current_user: AuthUserPublic, sale_id: str, payload: CollectSalePaymentRequest
) -> OperationalSaleOrderDetail:
    sale, scope = _lock_sale(session, settings=settings, current_user=current_user, sale_id=sale_id)
    ns, public_id = sale.source_namespace, sale.public_id
    earlier = session.scalar(
        select(OperationalSaleCollection).where(
            OperationalSaleCollection.operational_sale_id == sale.id,
            OperationalSaleCollection.idempotency_key == payload.idempotency_key,
        )
    )
    if earlier is not None:
        if (earlier.amount, earlier.payment_method) != (payload.amount, payload.payment_method):
            raise OperationalSaleConflictError(
                "Phiếu thu này đã được ghi với số tiền hoặc phương thức khác. Vui lòng tải lại đơn.",
                error_code="IDEMPOTENCY_PAYLOAD_MISMATCH",
            )
        session.rollback()
    else:
        if sale.status != "CONFIRMED":
            raise OperationalSaleConflictError(
                "Chỉ ghi phiếu thu cho đơn đã xác nhận bán. Đơn nháp thì chọn cách thu tiền khi xác nhận.",
                error_code="SALE_NOT_COLLECTABLE",
            )
        owed = read_sale_money(session, [sale.id])[sale.id].owed
        if owed == 0:
            raise OperationalSaleConflictError("Đơn này không còn khoản nào phải thu.", error_code="NOTHING_TO_COLLECT")
        if payload.amount > owed:
            raise OperationalSaleConflictError(
                f"Khách chỉ còn phải trả {_vnd(owed)}. Vui lòng nhập số tiền không lớn hơn mức này.",
                error_code="COLLECTION_EXCEEDS_DEBT",
            )
        _write_receipt(
            session,
            sale=sale,
            user=current_user,
            action="SALE_PAYMENT_COLLECTED",
            summary=f"Thu {_vnd(payload.amount)} cho đơn {sale.sale_code}, còn phải thu {_vnd(owed - payload.amount)}.",
            details={"outstanding_after_vnd": str(int(owed - payload.amount))},
            amount=payload.amount,
            payment_method=payload.payment_method,
            payment_ref=payload.payment_ref,
            note=payload.note,
            idempotency_key=payload.idempotency_key,
        )
    return sales._load_sale_detail_response(
        session, source_namespace=ns, sale_public_id=public_id, scope=scope, idempotent_replay=earlier is not None
    )


@hide_cost_without_permission
def reverse_sale_collection(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    sale_id: str,
    collection_id: str,
    payload: ReverseSaleCollectionRequest,
) -> OperationalSaleOrderDetail:
    sale, scope = _lock_sale(session, settings=settings, current_user=current_user, sale_id=sale_id)
    ns, public_id = sale.source_namespace, sale.public_id
    receipt = session.scalar(
        select(OperationalSaleCollection).where(
            OperationalSaleCollection.operational_sale_id == sale.id, OperationalSaleCollection.public_id == collection_id
        )
    )
    if receipt is None:
        raise OperationalSaleNotFoundError("Không tìm thấy phiếu thu của đơn này.")
    if receipt.reverses_id is not None:
        raise OperationalSaleConflictError(
            "Đây là phiếu đảo nên không đảo lại được. Nếu khách đã trả tiền, hãy ghi phiếu thu mới.",
            error_code="COLLECTION_IS_REVERSAL",
        )
    if session.scalar(select(OperationalSaleCollection.id).where(OperationalSaleCollection.reverses_id == receipt.id)):
        raise OperationalSaleConflictError("Phiếu thu này đã được đảo trước đó.", error_code="COLLECTION_ALREADY_REVERSED")

    # A refund rests on the money received; it is settled first, so the store never pays back what it did not take.
    refunded, waiting = session.execute(
        select(
            func.coalesce(func.sum(SalesCustomerReturn.refund_amount), 0),
            func.count().filter(SalesCustomerReturn.refund_status == "PENDING_MANUAL"),
        ).where(SalesCustomerReturn.operational_sale_id == sale.id)
    ).one()
    if waiting:
        raise OperationalSaleConflictError(
            "Đơn còn phiếu trả hàng chờ hoàn tiền. Vui lòng xử lý phiếu đó trước khi đảo phiếu thu.",
            error_code="REFUND_PENDING",
        )
    collected = read_sale_money(session, [sale.id])[sale.id].collected
    if collected - receipt.amount < refunded:
        raise OperationalSaleConflictError(
            f"Cửa hàng đã hoàn {_vnd(Decimal(refunded))} cho khách từ khoản tiền này nên không thể đảo phiếu thu.",
            error_code="REFUND_ALREADY_PAID",
        )
    reason = sanitize_audit_text(payload.reason)[0]
    _write_receipt(
        session,
        sale=sale,
        user=current_user,
        action="SALE_PAYMENT_REVERSED",
        summary=f"Đảo phiếu thu {receipt.collection_code} ({_vnd(receipt.amount)}) của đơn {sale.sale_code}.",
        details={"reverses_code": receipt.collection_code, "reason": reason},
        amount=-receipt.amount,
        payment_method=receipt.payment_method,
        note=reason,
        reverses_id=receipt.id,
        idempotency_key=f"reverse:{receipt.public_id}",
    )
    return sales._load_sale_detail_response(session, source_namespace=ns, sale_public_id=public_id, scope=scope)
