from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import LateArrivalPolicyError
from app.modules.jobs.models import IngestionReopenEvent, NamespaceIngestionPolicy
from app.modules.sales.models import SalesOrder


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def get_or_create_ingestion_policy(
    session: Session,
    *,
    source_namespace: str,
    for_update: bool = False,
) -> NamespaceIngestionPolicy:
    """Fetch existing namespace late-arrival watermark policy or seed a safe default."""
    stmt = select(NamespaceIngestionPolicy).where(
        NamespaceIngestionPolicy.source_namespace == source_namespace
    )
    if for_update:
        stmt = stmt.with_for_update()
    row = session.scalar(stmt)
    if row is not None:
        return row

    existing_max_date = session.scalar(
        select(func.max(SalesOrder.order_date)).where(
            SalesOrder.source_namespace == source_namespace
        )
    )
    row = NamespaceIngestionPolicy(
        public_id=_gen_id("npol"),
        source_namespace=source_namespace,
        watermark_date=existing_max_date,
        late_arrival_lookback_days=7,
        late_arrival_action="ACCEPT_AND_REPUBLISH",
    )
    session.add(row)
    session.flush()
    return row


def is_reopen_window_active(
    policy: NamespaceIngestionPolicy,
    *,
    min_date: date,
    max_date: date,
    now: datetime,
) -> bool:
    """Return True only if an explicit non-expired reopen window covers [min_date..max_date]."""
    if policy.reopen_expires_at is None or policy.reopen_expires_at <= now:
        return False
    if policy.reopen_start_date is not None and min_date < policy.reopen_start_date:
        return False
    if policy.reopen_end_date is not None and max_date > policy.reopen_end_date:
        return False
    return True


def enforce_and_advance_watermark(
    session: Session,
    *,
    source_namespace: str,
    min_order_date: date | None,
    max_order_date: date | None,
    actor_user_id: int | None,
    source_ref: str,
    advance_watermark: bool = True,
) -> None:
    """Validate incoming batch date range against late-arrival watermark and update monotonically."""
    if min_order_date is None or max_order_date is None:
        return

    now = _utc_now()
    policy = get_or_create_ingestion_policy(
        session,
        source_namespace=source_namespace,
        for_update=True,
    )
    prev_watermark = policy.watermark_date

    if prev_watermark is not None:
        cutoff = prev_watermark - timedelta(days=int(policy.late_arrival_lookback_days))
        if min_order_date < cutoff:
            late_days = (cutoff - min_order_date).days
            if policy.late_arrival_action == "REJECT_LATE":
                raise LateArrivalPolicyError(
                    f"Dữ liệu có ngày bán {min_order_date.isoformat()} sớm hơn ngưỡng chấp nhận ({cutoff.isoformat()}); chính sách đang từ chối ghi nhận dữ liệu trễ.",
                    error_code="LATE_ARRIVAL_REJECTED",
                )
            if policy.late_arrival_action == "REQUIRE_REOPEN":
                if not is_reopen_window_active(
                    policy,
                    min_date=min_order_date,
                    max_date=max_order_date,
                    now=now,
                ):
                    raise LateArrivalPolicyError(
                        f"Dữ liệu có ngày bán {min_order_date.isoformat()} nằm ngoài mốc mở ({cutoff.isoformat()}); vui lòng mở khóa kỳ cũ tại Trung tâm tác vụ.",
                        error_code="LATE_ARRIVAL_WATERMARK_LOCKED",
                    )

            if advance_watermark:
                new_wm = max(prev_watermark, max_order_date)
                session.add(
                    IngestionReopenEvent(
                        public_id=_gen_id("reop"),
                        source_namespace=source_namespace,
                        event_type="LATE_ARRIVAL_ACCEPTED",
                        min_order_date=min_order_date,
                        max_order_date=max_order_date,
                        watermark_before=prev_watermark,
                        watermark_after=new_wm,
                        late_days_behind=late_days,
                        source_ref=source_ref[:160],
                        reason=(
                            policy.reopen_reason
                            if policy.late_arrival_action == "REQUIRE_REOPEN" and policy.reopen_reason
                            else f"Ghi nhận dữ liệu trễ {late_days} ngày theo chính sách {policy.late_arrival_action}."
                        )[:300],
                        actor_user_id=actor_user_id,
                    )
                )

    if advance_watermark:
        if prev_watermark is None or max_order_date > prev_watermark:
            policy.watermark_date = max_order_date
        policy.updated_at = now
