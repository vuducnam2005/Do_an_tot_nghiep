"""The few figures head office checks to know the system does its job: policies, forecasts, assistant, key actions."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.ai.llmops_models import AiRequestTrace
from app.core.config import Settings
from app.core.errors import LocationAccessDeniedError
from app.modules.audit.models import CentralAuditEvent
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.lot_service import business_today_vn
from app.modules.messaging.models import MsgPolicyDirective, MsgPolicyDirectiveTarget
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile

WINDOW_DAYS = 30
RECENT_ACTIONS = 100
# Actions that change what a store does, who may act, or money. Sign-ins and technical jobs stay in the full log.
_KEY_ACTIONS = (
    "POLICY_DIRECTIVE_",
    "DECISION_PROPOSAL_",
    "REPLENISHMENT_",
    "STOCK_TRANSFER_",
    "STOCK_REBALANCED",
    "STOCK_COST_",
    "STOCKTAKE_",
    "COMMERCE_PROMOTION_",
    "COMMERCE_STORE_CONFIG_",
    "ORDER_MONEY_",
    "BANK_TRANSFER_",
    "MANUAL_REFUND_",
    "BRANCH_",
    "USER_",
    "MEMBERSHIP_",
)

ActionTopic = Literal["DECISION", "STOCK", "PRICE", "MONEY", "ACCOUNT"]


class KeyDirectiveFigures(BaseModel):
    issued_count: int = 0
    active_count: int = 0
    receipts_expected: int = 0
    receipts_confirmed: int = 0
    waiting_stores: list[str] = []


class KeyAssistantFigures(BaseModel):
    is_ready: bool
    question_count: int = 0
    answered_count: int = 0
    checked_count: int = 0
    average_seconds: float | None = None


class KeyAction(BaseModel):
    event_id: str
    topic: ActionTopic
    summary_vi: str
    actor_name: str
    location_name: str | None = None
    succeeded: bool
    created_at: datetime


class OpsKeyDataResponse(BaseModel):
    window_days: int = WINDOW_DAYS
    directives: KeyDirectiveFigures
    assistant: KeyAssistantFigures
    recent_actions: list[KeyAction]
    checked_at: datetime


def get_ops_key_data(
    session: Session, *, settings: Settings, current_user: AuthUserPublic, assistant_ready: bool
) -> OpsKeyDataResponse:
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError("Số liệu vận hành toàn chuỗi yêu cầu quyền truy cập tất cả cơ sở.")
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=WINDOW_DAYS)
    return OpsKeyDataResponse(
        directives=_directives(session, ns=ns, since=since),
        assistant=_assistant(session, ns=ns, since=since, is_ready=assistant_ready),
        recent_actions=_recent_actions(session, ns=ns),
        checked_at=now,
    )


def _directives(session: Session, *, ns: str, since: datetime) -> KeyDirectiveFigures:
    today = business_today_vn()
    issued = (MsgPolicyDirective.source_namespace == ns, MsgPolicyDirective.issued_at >= since)
    running = (MsgPolicyDirective.effective_from <= today) & (
        MsgPolicyDirective.effective_to.is_(None) | (MsgPolicyDirective.effective_to >= today)
    )
    count, active = session.execute(
        select(func.count(), func.coalesce(func.sum(case((running, 1), else_=0)), 0)).where(*issued)
    ).one()
    stores = session.execute(
        select(
            OrgLocation.location_name,
            func.count(),
            func.count(MsgPolicyDirectiveTarget.acknowledged_at),
        )
        .join(MsgPolicyDirectiveTarget, MsgPolicyDirectiveTarget.location_id == OrgLocation.id)
        .join(MsgPolicyDirective, MsgPolicyDirective.id == MsgPolicyDirectiveTarget.directive_id)
        .where(*issued)
        .group_by(OrgLocation.id)
        .order_by(OrgLocation.location_code)
    ).all()
    return KeyDirectiveFigures(
        issued_count=count,
        active_count=active,
        receipts_expected=sum(total for _, total, _ in stores),
        receipts_confirmed=sum(confirmed for _, _, confirmed in stores),
        waiting_stores=[name for name, total, confirmed in stores if confirmed < total],
    )


def _assistant(session: Session, *, ns: str, since: datetime, is_ready: bool) -> KeyAssistantFigures:
    answered = AiRequestTrace.outcome_status.in_(("ANSWERED", "CACHE_HIT"))
    questions, answers, checked, average_ms = session.execute(
        select(
            func.count(),
            func.count().filter(answered),
            func.count().filter(answered, AiRequestTrace.verification_status == "VERIFIED_GROUNDED"),
            func.avg(AiRequestTrace.latency_ms).filter(AiRequestTrace.outcome_status == "ANSWERED"),
        ).where(
            AiRequestTrace.source_namespace == ns,
            AiRequestTrace.surface == "CONVERSATIONAL_BI",
            AiRequestTrace.created_at >= since,
        )
    ).one()
    return KeyAssistantFigures(
        is_ready=is_ready,
        question_count=questions,
        answered_count=answers,
        checked_count=checked,
        average_seconds=None if average_ms is None else round(float(average_ms) / 1000, 1),
    )


def _topic(action: str) -> ActionTopic:
    if action.startswith(("POLICY_", "DECISION_", "BRANCH_REQUEST_")):
        return "DECISION"
    if action.startswith(("COMMERCE_PROMOTION_", "COMMERCE_STORE_CONFIG_", "STOCK_COST_")):
        return "PRICE"
    if action.startswith(("ORDER_MONEY_", "BANK_TRANSFER_", "MANUAL_REFUND_", "BRANCH_CLOSING_")):
        return "MONEY"
    if action.startswith(("USER_", "BRANCH_", "MEMBERSHIP_")):
        return "ACCOUNT"
    return "STOCK"


# Entries are sealed when written, so the codes inside older ones are put into words here.
_WORDS = {
    "APPROVED": "đã duyệt",
    "REJECTED": "đã từ chối",
    "VERIFIED": "khớp",
    "DISCREPANCY_FLAGGED": "cần giải trình chênh lệch",
    "IN_PROGRESS": "đang thực hiện",
    "COMPLETED": "đã hoàn tất",
    "VERIFIED_OUTCOME": "đã đối chiếu kết quả",
    "DRAFT": "bản nháp",
    "SCHEDULED": "chờ đến ngày",
    "ACTIVE": "đang chạy",
    "PAUSED": "tạm dừng",
    "ENDED": "đã kết thúc",
    "EXPIRED": "đã hết hạn",
    "ARCHIVED": "đã lưu trữ",
    "REPLENISHMENT_REQUEST": "nhập thêm hàng",
    "STOCK_TRANSFER_REQUEST": "điều chuyển hàng",
    "LOCAL_PRICE_CHANGE": "đổi giá bán tại cơ sở",
    "STAFF_ACCOUNT_REQUEST": "nhân sự cơ sở",
    "EXPIRY_DAMAGE_HANDLING": "xử lý hàng cận hạn, hư hỏng",
    "hoạt động=True": "đang hoạt động",
    "hoạt động=False": "đã khóa",
    "phạm vi=ALL_LOCATIONS": "toàn chuỗi",
    "phạm vi=SCOPED": "theo cơ sở",
    "vai trò admin": "vai trò quản trị",
    "vai trò manager": "vai trò điều hành chuỗi",
    "vai trò analyst": "vai trò phân tích",
    "vai trò viewer": "vai trò chỉ xem",
    "vai trò branch_manager": "vai trò quản lý cơ sở",
    "vai trò branch_staff": "vai trò nhân viên cơ sở",
    "->": "→",
    "Chi nhánh Cơ sở": "Cơ sở",
}
_WORD_PATTERN = re.compile(
    "|".join(rf"(?<![\w-]){re.escape(word)}(?![\w-])" for word in sorted(_WORDS, key=len, reverse=True))
)
_ISO_DAY = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_RAW_MONEY = re.compile(r"(?<![\d.])(-?\d+)(?:\.\d{2})?(?= ₫)")
_REQUEST_CODE = re.compile(r"đề xuất breq_[0-9a-f]+ \(([^)]+)\)")
_SAID_TWICE = re.compile(r"(gửi đề xuất ([^:]+)): \2: ", re.IGNORECASE)


def _in_words(text: str) -> str:
    text = _WORD_PATTERN.sub(lambda found: _WORDS[found.group()], text)
    text = _REQUEST_CODE.sub(r"đề xuất của \1", text)
    text = _SAID_TWICE.sub(r"\1: ", text)
    text = _ISO_DAY.sub(lambda found: date.fromisoformat(found.group()).strftime("%d/%m/%Y"), text)
    return _RAW_MONEY.sub(lambda found: f"{int(found.group(1)):,}".replace(",", "."), text)


def _recent_actions(session: Session, *, ns: str) -> list[KeyAction]:
    rows = session.execute(
        select(CentralAuditEvent, AuthUser.display_name, OrgLocation.location_name)
        .outerjoin(AuthUser, AuthUser.id == CentralAuditEvent.actor_user_id)
        .outerjoin(OrgLocation, OrgLocation.id == CentralAuditEvent.location_id)
        .where(
            CentralAuditEvent.source_namespace == ns,
            or_(*(CentralAuditEvent.event_action.startswith(prefix, autoescape=True) for prefix in _KEY_ACTIONS)),
        )
        .order_by(CentralAuditEvent.sequence_no.desc())
        .limit(RECENT_ACTIONS)
    ).all()
    return [
        KeyAction(
            event_id=event.public_id,
            topic=_topic(event.event_action),
            summary_vi=_in_words(event.summary_vi),
            actor_name=name or "Hệ thống",
            location_name=place,
            succeeded=event.outcome == "SUCCEEDED",
            created_at=event.created_at,
        )
        for event, name, place in rows
    ]
