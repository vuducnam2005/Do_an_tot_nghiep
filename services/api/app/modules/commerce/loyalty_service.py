"""Authoritative server-side Storefront Member Loyalty accounting service.

Security & Integrity Guarantees:
- Never trusts points balance or discount sent by client.
- Uses Decimal + ROUND_HALF_UP for all monetary/point conversions.
- Locks `storefront_loyalty_accounts` with `SELECT ... FOR UPDATE` on every balance mutation.
- Enforces non-negative balance & idempotent ledger keys (earn, redeem, cancel refund, refund clawback).
- Strictly isolated by `(source_namespace, customer_account_id)`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import secrets

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.errors import AppServiceError
from app.modules.commerce.customer_auth import CustomerPrincipal
from app.modules.commerce.models import (
    CommerceOrder,
    StorefrontLoyaltyAccount,
    StorefrontLoyaltyLedger,
)
from app.modules.commerce.schemas import (
    CustomerLoyaltyAccountPublic,
    LoyaltyLedgerEntryPublic,
    LoyaltyTierCode,
)

POINT_VALUE_VND = Decimal("1")         # 1 điểm = 1 ₫ (1.000 điểm = 1.000 ₫)
EARN_STEP_VND = Decimal("1000")        # 1 điểm cho mỗi 1.000 ₫ tiền hàng thực thanh toán (vd: 2.000 ₫ -> 2 điểm, 100.000 ₫ -> 100 điểm)
MAX_REDEEM_PCT = Decimal("0.20")       # Tối đa 20% giá trị tiền hàng sau mã giảm giá

_TIER_THRESHOLDS: tuple[tuple[LoyaltyTierCode, str, int], ...] = (
    ("MEMBER", "Thành viên", 0),
    ("SILVER", "Bạc", 2000),
    ("GOLD", "Vàng", 10000),
    ("DIAMOND", "Kim cương", 30000),
)

_ENTRY_LABELS_VI: dict[str, str] = {
    "EARN_ORDER": "Tích điểm đơn hàng",
    "REDEEM_CHECKOUT": "Đổi điểm giảm giá",
    "REFUND_REDEEM_CANCEL": "Hoàn lại điểm đã đổi",
    "CLAWBACK_REFUND": "Thu hồi điểm do hoàn tiền",
    "ADMIN_ADJUST": "Điều chỉnh điểm hội viên",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _round_int(val: Decimal) -> int:
    return int(val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _fmt_vi_int(val: int | Decimal) -> str:
    return f"{int(val):,}".replace(",", ".")


def resolve_loyalty_tier(lifetime_earned_points: int) -> tuple[LoyaltyTierCode, str, LoyaltyTierCode | None, str | None, int, float]:
    pts = max(0, int(lifetime_earned_points))
    cur_idx = 0
    for idx, (_code, _label, threshold) in enumerate(_TIER_THRESHOLDS):
        if pts >= threshold:
            cur_idx = idx
    cur_code, cur_label, cur_floor = _TIER_THRESHOLDS[cur_idx]
    if cur_idx + 1 < len(_TIER_THRESHOLDS):
        next_code, next_label, next_floor = _TIER_THRESHOLDS[cur_idx + 1]
        span = max(1, next_floor - cur_floor)
        progress = min(100.0, max(0.0, round(((pts - cur_floor) / span) * 100.0, 1)))
        return cur_code, cur_label, next_code, next_label, max(0, next_floor - pts), progress
    return cur_code, cur_label, None, None, 0, 100.0


def compute_max_redeemable_points(
    *,
    points_balance: int,
    merchandise_after_coupon_vnd: Decimal,
) -> int:
    if points_balance <= 0 or merchandise_after_coupon_vnd <= 0:
        return 0
    cap_vnd = (merchandise_after_coupon_vnd * MAX_REDEEM_PCT).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    cap_points = int(cap_vnd // POINT_VALUE_VND)
    return max(0, min(int(points_balance), cap_points))


def points_to_vnd(points: int) -> Decimal:
    if points <= 0:
        return Decimal("0")
    return Decimal(int(points)) * POINT_VALUE_VND


def estimate_earn_points(net_merchandise_vnd: Decimal) -> int:
    if net_merchandise_vnd <= 0:
        return 0
    return int(net_merchandise_vnd // EARN_STEP_VND)


def get_or_create_loyalty_account_in_tx(
    session: Session,
    *,
    source_namespace: str,
    tenant_id: int | None,
    customer_account_id: int,
    lock_for_update: bool = False,
    now: datetime | None = None,
) -> StorefrontLoyaltyAccount:
    stmt = select(StorefrontLoyaltyAccount).where(
        StorefrontLoyaltyAccount.source_namespace == source_namespace,
        StorefrontLoyaltyAccount.customer_account_id == customer_account_id,
    )
    if lock_for_update:
        stmt = stmt.with_for_update()
    acct = session.scalar(stmt)
    if acct is not None:
        return acct

    # Serialize first-time account creation per customer to prevent race on unique key
    lock_tag = f"sf_loyalty_init:{source_namespace}:{customer_account_id}"
    lock_key = int.from_bytes(hashlib.sha256(lock_tag.encode("utf-8")).digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock_key})
    acct = session.scalar(stmt)
    if acct is not None:
        return acct

    ts = now or _now()
    acct = StorefrontLoyaltyAccount(
        public_id=f"loy_{secrets.token_hex(10)}",
        tenant_id=tenant_id,
        source_namespace=source_namespace,
        customer_account_id=customer_account_id,
        points_balance=0,
        lifetime_earned_points=0,
        lifetime_redeemed_points=0,
        tier_code="MEMBER",
        created_at=ts,
        updated_at=ts,
    )
    session.add(acct)
    session.flush()
    if lock_for_update:
        acct = session.scalar(stmt) or acct
    return acct


def redeem_points_for_order_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    points_requested: int,
    merchandise_after_coupon_vnd: Decimal,
    now: datetime,
) -> tuple[int, Decimal]:
    """Atomically lock customer loyalty account and deduct redeemed points for a new order."""
    pts = int(points_requested or 0)
    if pts <= 0:
        return 0, Decimal("0")

    idemp_key = f"redeem:{order.public_id}"
    existing = session.scalar(
        select(StorefrontLoyaltyLedger).where(
            StorefrontLoyaltyLedger.source_namespace == order.source_namespace,
            StorefrontLoyaltyLedger.idempotency_key == idemp_key,
        )
    )
    if existing is not None:
        redeemed = abs(int(existing.points_delta))
        return redeemed, Decimal(existing.vnd_value)

    acct = get_or_create_loyalty_account_in_tx(
        session,
        source_namespace=order.source_namespace,
        tenant_id=order.tenant_id,
        customer_account_id=int(order.customer_account_id),
        lock_for_update=True,
        now=now,
    )
    max_allowed = compute_max_redeemable_points(
        points_balance=int(acct.points_balance),
        merchandise_after_coupon_vnd=merchandise_after_coupon_vnd,
    )
    if pts > int(acct.points_balance):
        raise AppServiceError(
            409,
            "INSUFFICIENT_LOYALTY_POINTS",
            f"Số dư điểm thưởng hiện tại ({_fmt_vi_int(acct.points_balance)} điểm) không đủ để đổi {_fmt_vi_int(pts)} điểm.",
        )
    if pts > max_allowed:
        raise AppServiceError(
            409,
            "LOYALTY_REDEEM_CAP_EXCEEDED",
            f"Đơn hàng này chỉ được đổi tối đa {_fmt_vi_int(max_allowed)} điểm (tối đa 20% giá trị hàng hóa).",
        )

    disc_vnd = points_to_vnd(pts)
    acct.points_balance = int(acct.points_balance) - pts
    acct.lifetime_redeemed_points = int(acct.lifetime_redeemed_points) + pts
    acct.updated_at = now

    session.add(
        StorefrontLoyaltyLedger(
            public_id=f"lled_{secrets.token_hex(10)}",
            account_id=acct.id,
            tenant_id=order.tenant_id,
            source_namespace=order.source_namespace,
            customer_account_id=int(order.customer_account_id),
            order_id=order.id,
            order_code_snapshot=order.order_code,
            entry_type="REDEEM_CHECKOUT",
            points_delta=-pts,
            balance_after=int(acct.points_balance),
            vnd_value=disc_vnd,
            summary_vi=f"Đổi {_fmt_vi_int(pts)} điểm (-{_fmt_vi_int(disc_vnd)} ₫) cho đơn {order.order_code}.",
            idempotency_key=idemp_key,
            created_at=now,
        )
    )
    return pts, disc_vnd


def refund_redeemed_points_for_order_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    reason_vi: str,
    now: datetime,
) -> int:
    """Idempotently restore redeemed points when an unpaid order is cancelled or expires."""
    pts = int(getattr(order, "loyalty_points_redeemed", 0) or 0)
    if pts <= 0:
        return 0
    # Verify a REDEEM_CHECKOUT actually took place for this order
    redeem_row = session.scalar(
        select(StorefrontLoyaltyLedger).where(
            StorefrontLoyaltyLedger.source_namespace == order.source_namespace,
            StorefrontLoyaltyLedger.idempotency_key == f"redeem:{order.public_id}",
        )
    )
    if redeem_row is None:
        return 0

    idemp_key = f"refund_redeem:{order.public_id}"
    if (
        session.scalar(
            select(StorefrontLoyaltyLedger.id).where(
                StorefrontLoyaltyLedger.source_namespace == order.source_namespace,
                StorefrontLoyaltyLedger.idempotency_key == idemp_key,
            )
        )
        is not None
    ):
        return 0

    acct = get_or_create_loyalty_account_in_tx(
        session,
        source_namespace=order.source_namespace,
        tenant_id=order.tenant_id,
        customer_account_id=int(order.customer_account_id),
        lock_for_update=True,
        now=now,
    )
    acct.points_balance = int(acct.points_balance) + pts
    acct.lifetime_redeemed_points = max(0, int(acct.lifetime_redeemed_points) - pts)
    acct.updated_at = now
    vnd_val = points_to_vnd(pts)
    session.add(
        StorefrontLoyaltyLedger(
            public_id=f"lled_{secrets.token_hex(10)}",
            account_id=acct.id,
            tenant_id=order.tenant_id,
            source_namespace=order.source_namespace,
            customer_account_id=int(order.customer_account_id),
            order_id=order.id,
            order_code_snapshot=order.order_code,
            entry_type="REFUND_REDEEM_CANCEL",
            points_delta=pts,
            balance_after=int(acct.points_balance),
            vnd_value=vnd_val,
            summary_vi=f"Hoàn lại {_fmt_vi_int(pts)} điểm ({reason_vi})."[:255],
            idempotency_key=idemp_key,
            created_at=now,
        )
    )
    return pts


def earn_points_for_paid_order_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    now: datetime,
) -> int:
    """Idempotently award points once an order reaches PAID or COMPLETED."""
    if order.payment_status not in ("PAID", "PARTIALLY_REFUNDED") and order.order_status not in ("PAID", "CONFIRMED", "COMPLETED"):
        return 0
    idemp_key = f"earn:{order.public_id}"
    if (
        session.scalar(
            select(StorefrontLoyaltyLedger.id).where(
                StorefrontLoyaltyLedger.source_namespace == order.source_namespace,
                StorefrontLoyaltyLedger.idempotency_key == idemp_key,
            )
        )
        is not None
    ):
        return 0

    net_merch = max(
        Decimal("0"),
        Decimal(order.subtotal_vnd or 0)
        - Decimal(order.discount_vnd or 0)
        - Decimal(getattr(order, "loyalty_discount_vnd", 0) or 0),
    )
    pts = estimate_earn_points(net_merch)
    if pts <= 0:
        return 0

    acct = get_or_create_loyalty_account_in_tx(
        session,
        source_namespace=order.source_namespace,
        tenant_id=order.tenant_id,
        customer_account_id=int(order.customer_account_id),
        lock_for_update=True,
        now=now,
    )
    acct.points_balance = int(acct.points_balance) + pts
    acct.lifetime_earned_points = int(acct.lifetime_earned_points) + pts
    new_tier, *_rest = resolve_loyalty_tier(int(acct.lifetime_earned_points))
    acct.tier_code = new_tier
    acct.updated_at = now

    session.add(
        StorefrontLoyaltyLedger(
            public_id=f"lled_{secrets.token_hex(10)}",
            account_id=acct.id,
            tenant_id=order.tenant_id,
            source_namespace=order.source_namespace,
            customer_account_id=int(order.customer_account_id),
            order_id=order.id,
            order_code_snapshot=order.order_code,
            entry_type="EARN_ORDER",
            points_delta=pts,
            balance_after=int(acct.points_balance),
            vnd_value=points_to_vnd(pts),
            summary_vi=f"Tích +{_fmt_vi_int(pts)} điểm từ đơn hàng {order.order_code}.",
            idempotency_key=idemp_key,
            created_at=now,
        )
    )
    return pts


def clawback_points_for_refund_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    now: datetime,
) -> int:
    """Proportionally & idempotently claw back earned points when an order is refunded (never negative balance)."""
    refunded_vnd = Decimal(order.refunded_amount_vnd or 0)
    paid_vnd = Decimal(order.paid_amount_vnd or 0)
    if refunded_vnd <= 0 or paid_vnd <= 0:
        return 0

    earn_row = session.scalar(
        select(StorefrontLoyaltyLedger).where(
            StorefrontLoyaltyLedger.source_namespace == order.source_namespace,
            StorefrontLoyaltyLedger.idempotency_key == f"earn:{order.public_id}",
        )
    )
    if earn_row is None or int(earn_row.points_delta) <= 0:
        return 0

    earned_pts = int(earn_row.points_delta)
    already_clawed = int(
        session.scalar(
            select(func.coalesce(func.sum(-StorefrontLoyaltyLedger.points_delta), 0)).where(
                StorefrontLoyaltyLedger.source_namespace == order.source_namespace,
                StorefrontLoyaltyLedger.order_id == order.id,
                StorefrontLoyaltyLedger.entry_type == "CLAWBACK_REFUND",
            )
        )
        or 0
    )

    ratio = min(Decimal("1"), refunded_vnd / paid_vnd)
    target_clawback = min(earned_pts, _round_int(Decimal(earned_pts) * ratio))
    delta = target_clawback - already_clawed
    if delta <= 0:
        return 0

    idemp_key = f"clawback:{order.public_id}:{int(refunded_vnd)}"
    if (
        session.scalar(
            select(StorefrontLoyaltyLedger.id).where(
                StorefrontLoyaltyLedger.source_namespace == order.source_namespace,
                StorefrontLoyaltyLedger.idempotency_key == idemp_key,
            )
        )
        is not None
    ):
        return 0

    acct = get_or_create_loyalty_account_in_tx(
        session,
        source_namespace=order.source_namespace,
        tenant_id=order.tenant_id,
        customer_account_id=int(order.customer_account_id),
        lock_for_update=True,
        now=now,
    )
    acct.lifetime_earned_points = max(0, int(acct.lifetime_earned_points) - delta)
    new_tier, *_rest = resolve_loyalty_tier(int(acct.lifetime_earned_points))
    acct.tier_code = new_tier

    actual_deduct = min(int(acct.points_balance), delta)
    acct.points_balance = int(acct.points_balance) - actual_deduct
    acct.updated_at = now

    if actual_deduct > 0:
        session.add(
            StorefrontLoyaltyLedger(
                public_id=f"lled_{secrets.token_hex(10)}",
                account_id=acct.id,
                tenant_id=order.tenant_id,
                source_namespace=order.source_namespace,
                customer_account_id=int(order.customer_account_id),
                order_id=order.id,
                order_code_snapshot=order.order_code,
                entry_type="CLAWBACK_REFUND",
                points_delta=-actual_deduct,
                balance_after=int(acct.points_balance),
                vnd_value=points_to_vnd(actual_deduct),
                summary_vi=f"Thu hồi {_fmt_vi_int(actual_deduct)} điểm do hoàn tiền đơn {order.order_code}.",
                idempotency_key=idemp_key,
                created_at=now,
            )
        )
    return actual_deduct


def get_customer_loyalty_summary(
    session: Session,
    *,
    customer: CustomerPrincipal,
) -> CustomerLoyaltyAccountPublic:
    acct = get_or_create_loyalty_account_in_tx(
        session,
        source_namespace=customer.source_namespace,
        tenant_id=customer.tenant_id,
        customer_account_id=int(customer.id),
        lock_for_update=False,
    )
    session.commit()

    tier_code, tier_label, next_code, next_label, pts_to_next, progress_pct = resolve_loyalty_tier(
        int(acct.lifetime_earned_points)
    )
    ledger_rows = list(
        session.scalars(
            select(StorefrontLoyaltyLedger)
            .where(
                StorefrontLoyaltyLedger.account_id == acct.id,
                StorefrontLoyaltyLedger.customer_account_id == int(customer.id),
            )
            .order_by(StorefrontLoyaltyLedger.created_at.desc(), StorefrontLoyaltyLedger.id.desc())
            .limit(30)
        )
    )
    return CustomerLoyaltyAccountPublic(
        account_id=acct.public_id,
        points_balance=int(acct.points_balance),
        points_balance_vnd=int(points_to_vnd(int(acct.points_balance))),
        point_value_vnd=int(POINT_VALUE_VND),
        earn_step_vnd=int(EARN_STEP_VND),
        max_redeem_pct=int(MAX_REDEEM_PCT * Decimal("100")),
        lifetime_earned_points=int(acct.lifetime_earned_points),
        lifetime_redeemed_points=int(acct.lifetime_redeemed_points),
        tier_code=tier_code,
        tier_label_vi=tier_label,
        next_tier_code=next_code,
        next_tier_label_vi=next_label,
        points_to_next_tier=pts_to_next,
        tier_progress_pct=progress_pct,
        recent_ledger=[
            LoyaltyLedgerEntryPublic(
                entry_id=row.public_id,
                entry_type=row.entry_type,
                entry_label_vi=_ENTRY_LABELS_VI.get(row.entry_type, row.entry_type),
                points_delta=int(row.points_delta),
                balance_after=int(row.balance_after),
                vnd_value=int(row.vnd_value or 0),
                order_code=row.order_code_snapshot,
                summary_vi=row.summary_vi,
                created_at=row.created_at,
            )
            for row in ledger_rows
        ],
    )
