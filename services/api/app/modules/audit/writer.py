"""Append-only SHA-256 hash-chained audit writer and verifier (AUDIT-67)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets
from typing import Any

from sqlalchemy import func, inspect, select, text
from sqlalchemy.orm import Session

from app.modules.audit.models import CentralAuditEvent, PrivacyAccessReviewPolicy
from app.modules.audit.redaction import (
    mask_ip_address,
    redact_audit_details,
    sanitize_audit_text,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _advisory_lock_key(namespace: str) -> int:
    digest = hashlib.sha256(f"central_audit_seq|{namespace}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


def compute_audit_entry_hash(
    *,
    source_namespace: str,
    sequence_no: int,
    prev_entry_hash: str,
    event_domain: str,
    event_action: str,
    severity: str,
    actor_username_redacted: str,
    actor_role: str,
    target_type: str,
    target_id: str | None,
    outcome: str,
    summary_vi: str,
    details_redacted_json: str,
    created_at: datetime,
) -> str:
    """Compute canonical SHA-256 chain hash tying sequence, previous hash, and redacted payload."""
    ts_utc = (
        created_at.astimezone(timezone.utc).isoformat()
        if created_at.tzinfo is not None
        else created_at.replace(tzinfo=timezone.utc).isoformat()
    )
    canonical = json.dumps(
        {
            "source_namespace": source_namespace,
            "sequence_no": sequence_no,
            "prev_entry_hash": prev_entry_hash,
            "event_domain": event_domain,
            "event_action": event_action,
            "severity": severity,
            "actor_username_redacted": actor_username_redacted,
            "actor_role": actor_role,
            "target_type": target_type,
            "target_id": target_id or "",
            "outcome": outcome,
            "summary_vi": summary_vi,
            "details_redacted_json": details_redacted_json,
            "created_at": ts_utc,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record_central_audit_event(
    session: Session,
    *,
    source_namespace: str,
    event_domain: str,
    event_action: str,
    summary_vi: str,
    severity: str = "INFO",
    actor_user_id: int | None = None,
    actor_username: str | None = None,
    actor_role: str = "system",
    location_id: int | None = None,
    target_type: str = "SYSTEM",
    target_id: str | None = None,
    outcome: str = "SUCCEEDED",
    client_ip: str | None = None,
    details: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> CentralAuditEvent:
    """Append one immutable, redacted, hash-chained audit entry inside the caller's transaction."""
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": _advisory_lock_key(source_namespace)},
        )

    policy = session.scalar(
        select(PrivacyAccessReviewPolicy).where(
            PrivacyAccessReviewPolicy.source_namespace == source_namespace
        )
    )
    retention_days = int(policy.audit_retention_days) if policy is not None else 365
    mask_ip = bool(policy.mask_ip_addresses) if policy is not None else True

    last_row = session.scalar(
        select(CentralAuditEvent)
        .where(CentralAuditEvent.source_namespace == source_namespace)
        .order_by(CentralAuditEvent.sequence_no.desc())
        .limit(1)
    )
    next_seq = (int(last_row.sequence_no) + 1) if last_row is not None else 1
    prev_hash = last_row.entry_hash if last_row is not None else "GENESIS"

    clean_summary, sum_redacted = sanitize_audit_text(summary_vi)
    summary_final = (clean_summary or event_action)[:400]
    actor_clean, actor_redacted = sanitize_audit_text(actor_username or "system")
    actor_final = (actor_clean or "system")[:80]
    details_json, det_redacted = redact_audit_details(details)
    ip_final = mask_ip_address(client_ip, mask_enabled=mask_ip)

    created_ts = _utc_now() if now is None else now
    if created_ts.tzinfo is None:
        created_ts = created_ts.replace(tzinfo=timezone.utc)
    else:
        created_ts = created_ts.astimezone(timezone.utc)

    target_id_clean = (
        sanitize_audit_text(target_id)[0][:96] if target_id is not None else None
    )
    entry_hash = compute_audit_entry_hash(
        source_namespace=source_namespace,
        sequence_no=next_seq,
        prev_entry_hash=prev_hash,
        event_domain=event_domain,
        event_action=event_action,
        severity=severity,
        actor_username_redacted=actor_final,
        actor_role=actor_role[:32],
        target_type=target_type[:64],
        target_id=target_id_clean,
        outcome=outcome,
        summary_vi=summary_final,
        details_redacted_json=details_json,
        created_at=created_ts,
    )

    row = CentralAuditEvent(
        public_id=_gen_id("caud"),
        source_namespace=source_namespace,
        sequence_no=next_seq,
        prev_entry_hash=prev_hash,
        entry_hash=entry_hash,
        event_domain=event_domain,
        event_action=event_action[:64],
        severity=severity,
        actor_user_id=actor_user_id,
        actor_username_redacted=actor_final,
        actor_role=actor_role[:32],
        location_id=location_id,
        target_type=target_type[:64],
        target_id=target_id_clean,
        outcome=outcome,
        ip_masked=ip_final,
        summary_vi=summary_final,
        details_redacted_json=details_json,
        redaction_applied=bool(sum_redacted or actor_redacted or det_redacted or ip_final),
        retention_until=created_ts + timedelta(days=retention_days),
        created_at=created_ts,
    )
    session.add(row)
    return row


def _central_audit_table_exists(session: Session) -> bool:
    if not isinstance(session, Session):
        return False
    bind = session.get_bind()
    if bind is None:
        return False
    inspector = inspect(session.connection())
    schema = None
    if bind.dialect.name == "postgresql":
        schema = session.execute(text("SELECT current_schema()")).scalar()
    return bool(inspector.has_table("central_audit_events", schema=schema))


def record_central_audit_event_safe(
    session: Session,
    *,
    source_namespace: str,
    event_domain: str,
    event_action: str,
    summary_vi: str,
    severity: str = "INFO",
    actor_user_id: int | None = None,
    actor_username: str | None = None,
    actor_role: str = "system",
    location_id: int | None = None,
    target_type: str = "SYSTEM",
    target_id: str | None = None,
    outcome: str = "SUCCEEDED",
    client_ip: str | None = None,
    details: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> CentralAuditEvent | None:
    """Write central audit row when schema >= 0037 is active; safe no-op during pre-0037 downgrade tests."""
    if not _central_audit_table_exists(session):
        return None
    with session.begin_nested():
        row = record_central_audit_event(
            session,
            source_namespace=source_namespace,
            event_domain=event_domain,
            event_action=event_action,
            summary_vi=summary_vi,
            severity=severity,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            actor_role=actor_role,
            location_id=location_id,
            target_type=target_type,
            target_id=target_id,
            outcome=outcome,
            client_ip=client_ip,
            details=details,
            now=now,
        )
        session.flush()
        return row


def verify_central_audit_chain(
    session: Session,
    *,
    source_namespace: str,
) -> tuple[bool, int, str | None]:
    """Verify full monotonic SHA-256 hash chain continuity for central_audit_events."""
    rows = list(
        session.scalars(
            select(CentralAuditEvent)
            .where(CentralAuditEvent.source_namespace == source_namespace)
            .order_by(CentralAuditEvent.sequence_no.asc(), CentralAuditEvent.id.asc())
        )
    )
    expected_seq = 1
    expected_prev = "GENESIS"
    for row in rows:
        if int(row.sequence_no) != expected_seq or row.prev_entry_hash != expected_prev:
            return False, len(rows), row.public_id
        recomputed = compute_audit_entry_hash(
            source_namespace=row.source_namespace,
            sequence_no=int(row.sequence_no),
            prev_entry_hash=row.prev_entry_hash,
            event_domain=row.event_domain,
            event_action=row.event_action,
            severity=row.severity,
            actor_username_redacted=row.actor_username_redacted,
            actor_role=row.actor_role,
            target_type=row.target_type,
            target_id=row.target_id,
            outcome=row.outcome,
            summary_vi=row.summary_vi,
            details_redacted_json=row.details_redacted_json,
            created_at=row.created_at,
        )
        if recomputed != row.entry_hash:
            return False, len(rows), row.public_id
        expected_seq += 1
        expected_prev = row.entry_hash
    return True, len(rows), None
