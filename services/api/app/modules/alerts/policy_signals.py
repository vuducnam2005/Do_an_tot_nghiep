"""Alerts that lead straight to a decision: a shelf about to run empty, or an item suddenly selling faster."""

from __future__ import annotations

from urllib.parse import quote, urlencode

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.alerts.models import AlertEvent, AlertRuleConfig
from app.modules.alerts.service import (
    CandidateAlertSignal,
    _resolve_system_eval_user,
    _upsert_user_state,
    _utc_now,
)
from app.modules.auth.schemas import AuthUserPublic
from app.modules.recommendations.policy_cards import num
from app.modules.recommendations.policy_rows import RULE_STOCKOUT, RULE_SURGE, PolicyRow, load_policy_data

# The bell is for what needs a decision today. The board itself lists everything.
MAX_PER_LOCATION = 5
KEY_PREFIX = {"RESTOCK": "stockout", "RAISE_MIN_STOCK": "surge"}


def alert_key(kind: str, location_id: str | None, product_id: str) -> str:
    return f"{KEY_PREFIX[kind]}:{location_id}:{product_id}"[:160]


def collect_policy_signals(
    session: Session, *, settings: Settings, enabled_rules: dict[str, AlertRuleConfig]
) -> list[CandidateAlertSignal]:
    """At most five shortages and five surges per location, most urgent first."""
    if not {RULE_STOCKOUT, RULE_SURGE} & set(enabled_rules):
        return []
    data = load_policy_data(session, settings=settings, current_user=_resolve_system_eval_user(session))
    signals: list[CandidateAlertSignal] = []
    used: dict[tuple[str, str | None], int] = {}
    for row in data.rows:
        rule_code = _rule_for(row)
        rule = enabled_rules.get(rule_code) if rule_code else None
        slot = (rule_code or "", row.location_id)
        if rule is None or used.get(slot, 0) >= MAX_PER_LOCATION:
            continue
        used[slot] = used.get(slot, 0) + 1
        signals.append(_signal(row, rule, horizon=data.horizon_days))
    return signals


def _rule_for(row: PolicyRow) -> str | None:
    # An imminent shortage that a document already covers has nothing left to decide
    if row.kind == "RESTOCK" and row.severity == "CRITICAL":
        needs_decision = bool(row.reference_units) or (
            row.line is not None and row.line.eligibility_status.startswith("RECOMMENDED")
        )
        return RULE_STOCKOUT if needs_decision else None
    return RULE_SURGE if row.kind == "RAISE_MIN_STOCK" else None


def _signal(row: PolicyRow, rule: AlertRuleConfig, *, horizon: int) -> CandidateAlertSignal:
    place = row.location_name
    if row.kind == "RESTOCK":
        if row.sellable == 0:
            tail = f"tại {place} đã hết hàng bán được"
        elif row.days_of_cover is not None:
            tail = f"tại {place} chỉ đủ bán ~{num(row.days_of_cover)} ngày"
        else:
            tail = f"tại {place} đã dưới ngưỡng tồn"
        lead = "[Sắp hết hàng]"
        need = f", nhu cầu {horizon} ngày tới khoảng {num(row.demand_in_horizon)}" if row.demand_in_horizon else ""
        summary = f"Còn bán được {num(row.sellable)} {row.unit}, đang về {num(row.inbound)}{need}."
    else:
        lead = f"[Nhu cầu mua tăng cao{f' +{num(row.surge_pct, 0)}%' if row.surge_pct is not None else ''}]"
        tail = f"tại {place} — Cần điều chỉnh chính sách nhập xuất"
        summary = (
            f"Bán {num(row.sales.current_units)} {row.unit} trong {horizon} ngày, "
            f"kỳ trước {num(row.sales.previous_units)}. Còn bán được {num(row.sellable)} {row.unit}."
        )
    # The place and the message matter most, so a very long product name is the part that gets cut
    room = 250 - len(lead) - len(tail) - 2
    name = row.product_name if len(row.product_name) <= room else row.product_name[: room - 1] + "…"
    query = urlencode(
        {"location_id": row.location_id, "product_id": row.product_id, "policy": row.kind}, quote_via=quote
    )
    path = f"/decisions?{query}"
    return CandidateAlertSignal(
        rule_code=rule.rule_code,
        source_domain=rule.source_domain,
        required_permission=rule.required_permission,
        dedupe_key=alert_key(row.kind, row.location_id, row.product_id),
        severity=rule.severity,  # type: ignore[arg-type]
        location_public_id=row.location_id,
        location_name=place,
        category_name=row.category,
        product_public_id=row.product_id[:120],
        headline_vi=f"{lead} {name} {tail}",
        summary_vi=summary,
        source_ref_type="POLICY_CARD",
        source_ref_id=row.product_public_id,
        source_link_path=path if len(path) <= 240 else "/decisions",
        source_link_label_vi="Mở chính sách",
        evidence={
            "sellable_units": row.sellable,
            "inbound_units": row.inbound,
            "days_of_cover": row.days_of_cover,
            "demand_in_horizon_units": row.demand_in_horizon,
            "horizon_days": horizon,
            "growth_pct": row.surge_pct,
        },
    )


def acknowledge_policy_alert(
    session: Session,
    *,
    source_namespace: str,
    current_user: AuthUserPublic,
    kind: str,
    location_id: str | None,
    product_id: str,
    note: str,
) -> None:
    """After approval the alert is marked as taken care of, but stays open until the stock is actually back."""
    if kind not in KEY_PREFIX:
        return
    alert = session.scalar(
        select(AlertEvent).where(
            AlertEvent.source_namespace == source_namespace,
            AlertEvent.dedupe_key == alert_key(kind, location_id, product_id),
            AlertEvent.lifecycle_status.in_(("OPEN", "ACKNOWLEDGED")),
        )
    )
    if alert is None:
        return
    now = _utc_now()
    if alert.lifecycle_status == "OPEN":
        alert.lifecycle_status = "ACKNOWLEDGED"
        alert.acknowledged_by_user_id = current_user.id
        alert.acknowledged_at = now
    alert.acknowledge_note = note[:500]
    alert.updated_at = now
    state = _upsert_user_state(session, alert_event_id=int(alert.id), user_id=current_user.id)
    state.is_read = True
    state.read_at = state.read_at or now
    state.updated_at = now
