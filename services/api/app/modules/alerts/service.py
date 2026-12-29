from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
import json
import logging
import re
import secrets
import smtplib
from typing import Any, Callable

from sqlalchemy import and_, case, func, or_, select, text
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import (
    AlertChannelDeliveryBlockedError,
    AlertEventNotFoundError,
    AlertRuleNotFoundError,
    AlertSourceNotImplementedError,
    AlertStateConflictError,
    AlertValidationError,
    AppServiceError,
    LocationAccessDeniedError,
    OperationalTaskNotFoundError,
    RolePermissionDeniedError,
)
from app.ml.registry_models import MlSuiteRun
from app.ml.registry_service import get_forecast_monitoring
from app.modules.alerts.models import (
    AlertChannelDeliveryLog,
    AlertChannelPreference,
    AlertEvent,
    AlertOperationalTask,
    AlertOperationalTaskEvent,
    AlertRuleConfig,
    AlertUserState,
)
from app.modules.alerts.schemas import (
    AddOperationalTaskNoteRequest,
    AlertChannelDeliveryLogItem,
    AlertChannelPreferencePublic,
    AlertChannelReadinessSummary,
    AlertChannelType,
    AlertDeliveryStatus,
    AlertEvaluationSummaryResponse,
    AlertInboxItem,
    AlertInboxSummaryResponse,
    AlertLifecycleStatus,
    AlertRuleCapability,
    AlertRuleConfigItem,
    AlertSeverity,
    AlertsWorkspaceCounts,
    AlertsWorkspaceResponse,
    AssignableUserOption,
    CreateOperationalTaskRequest,
    MarkAlertReadRequest,
    MarkAllAlertsReadResponse,
    NavigationAlertsCounts,
    NavigationBranchOpsCounts,
    NavigationDecisionsCounts,
    NavigationMessagesCounts,
    NavigationPoliciesCounts,
    NavigationPolicyItem,
    NavigationNotificationSummaryResponse,
    NavigationWebsiteAdminCounts,
    OperationalTaskEventItem,
    OperationalTaskEventType,
    OperationalTaskItem,
    OperationalTaskListResponse,
    OperationalTaskPriority,
    OperationalTaskStatus,
    SnoozeAlertRequest,
    ChannelDispatchCheckRequest,
    TriageAlertRequest,
    UpdateAlertChannelPreferenceRequest,
    UpdateAlertRuleConfigRequest,
    UpdateOperationalTaskRequest,
)
from app.modules.anomalies.models import (
    AnomalyDetectorRun,
    AnomalyEvent,
    AnomalyFeedbackLabel,
)
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.jobs.models import PlatformJob
from app.modules.organization.access import (
    UserLocationScope,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.analytics.repository import resolve_analytics_repository
from app.modules.products.models import InventoryItem, Product, ProductCategory
from app.modules.products.profitability import hide_cost
from app.modules.quality.service import get_quality_overview
from app.modules.recommendations.repository import load_inventory_decision_context
from app.modules.recommendations.service import build_recommendations_overview
from app.modules.sales.profiles import resolve_sales_source_profile

AlertSmtpSenderFn = Callable[[Settings, EmailMessage], None]

SEVERITY_LABELS_VI: dict[str, str] = {
    "CRITICAL": "Khẩn cấp",
    "WARNING": "Cần chú ý",
    "INFO": "Thông tin",
}

SEVERITY_RANK: dict[str, int] = {
    "CRITICAL": 3,
    "WARNING": 2,
    "INFO": 1,
}

LIFECYCLE_LABELS_VI: dict[str, str] = {
    "OPEN": "Mới phát sinh",
    "ACKNOWLEDGED": "Đã tiếp nhận",
    "RESOLVED": "Đã xử lý xong",
}

SOURCE_DOMAIN_LABELS_VI: dict[str, str] = {
    "ANOMALY": "Biến động bất thường",
    "DECISION_REVENUE": "Biến động doanh thu",
    "INVENTORY_DECISION": "Tồn kho & mặt hàng",
    "DATA_QUALITY": "Chất lượng & đồng bộ dữ liệu",
    "FORECAST_MONITORING": "Giám sát dự báo",
    "PROCUREMENT_FUTURE": "Mua hàng & nhà cung cấp",
    "RETURNS_FUTURE": "Hoàn trả & đổi hàng",
}

TASK_PRIORITY_LABELS_VI: dict[str, str] = {
    "CRITICAL": "Khẩn cấp",
    "HIGH": "Ưu tiên cao",
    "MEDIUM": "Trung bình",
    "LOW": "Theo dõi thường",
}

TASK_PRIORITY_RANK: dict[str, int] = {
    "CRITICAL": 0,
    "HIGH": 1,
    "MEDIUM": 2,
    "LOW": 3,
}

TASK_STATUS_LABELS_VI: dict[str, str] = {
    "OPEN": "Mới mở",
    "IN_PROGRESS": "Đang xử lý",
    "RESOLVED": "Đã hoàn tất",
}

TASK_EVENT_LABELS_VI: dict[str, str] = {
    "CREATED": "Tạo công việc mới",
    "STATUS_CHANGED": "Cập nhật trạng thái xử lý",
    "ASSIGNEE_CHANGED": "Thay đổi người phụ trách",
    "DUE_DATE_CHANGED": "Điều chỉnh hạn hoàn thành",
    "PRIORITY_CHANGED": "Điều chỉnh mức ưu tiên",
    "NOTE_ADDED": "Thêm ghi chú tiến độ",
}

CHANNEL_LABELS_VI: dict[str, str] = {
    "WEB_INBOX": "Hộp thư trên trình duyệt",
    "EMAIL_SMTP": "Thư điện tử vận hành",
    "MOBILE_PUSH": "Thông báo đẩy trên di động",
}

DELIVERY_STATUS_LABELS_VI: dict[str, str] = {
    "DELIVERED_IN_APP": "Đã ghi nhận trong hộp thư",
    "SKIPPED_NOT_OPTED_IN": "Bỏ qua do chưa bật nhận",
    "BLOCKED_PROVIDER_DISABLED": "Chặn an toàn (chưa cấu hình dịch vụ thư)",
    "BLOCKED_NO_DEVICE_TOKEN": "Chặn an toàn (chưa có thiết bị di động đăng ký)",
    "FAILED_TRANSPORT": "Gửi không thành công",
    "SENT_SMTP": "Đã chuyển qua máy chủ thư",
}

# "Gold", "Silver" and "Model" are also product names, so they are only technical next to one of these words.
_LAYER_BEFORE = r"(?:tầng|lớp|bảng|tệp|kho|dữ liệu|bản chụp|snapshot|dataset)"
_LAYER_AFTER = r"(?:snapshot|layer|dataset|run|parquet|table)"


def _layer(name: str) -> re.Pattern[str]:
    return re.compile(rf"\b{_LAYER_BEFORE}\s+{name}\b|\b{name}\s+{_LAYER_AFTER}\b", re.IGNORECASE)


_SANITIZE_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (_layer("Gold"), "dữ liệu tổng hợp"),
    (_layer("Silver"), "dữ liệu chuẩn hóa"),
    (_layer("Bronze"), "dữ liệu nguyên bản"),
    (re.compile(r"\bBackend\s+FastAPI\b", re.IGNORECASE), "hệ thống máy chủ"),
    (re.compile(r"\bFastAPI\b", re.IGNORECASE), "hệ thống"),
    (re.compile(r"\bBackend\b", re.IGNORECASE), "hệ thống"),
    (re.compile(r"\bPostgreSQL\b", re.IGNORECASE), "sổ dữ liệu vận hành"),
    (re.compile(r"\bDuckDB\b", re.IGNORECASE), "bộ phân tích"),
    (re.compile(r"\bParquet\b", re.IGNORECASE), "tệp phân tích"),
    (re.compile(r"\bHoldout\s*Test\b", re.IGNORECASE), "kỳ kiểm định độc lập"),
    (re.compile(r"\bHoldout\b", re.IGNORECASE), "kỳ kiểm định"),
    (re.compile(r"\bWAPE\b"), "tỷ lệ sai số"),
    (re.compile(r"\bMAE\b"), "sai số tuyệt đối"),
    (re.compile(r"\bRMSE\b"), "sai số bình phương"),
    (re.compile(r"\bMã\s+SKU\b", re.IGNORECASE), "Mã mặt hàng"),
    (re.compile(r"\bSKU\b"), "mã hàng"),
    (re.compile(r"\(AOV\)", re.IGNORECASE), ""),
    (re.compile(r"\bAOV\b"), "giá trị đơn bình quân"),
    (re.compile(r"\bKPI\b"), "chỉ số"),
    (re.compile(r"\bpipeline\b", re.IGNORECASE), "quy trình dữ liệu"),
    (re.compile(r"\bmanifest\b", re.IGNORECASE), "phiên dữ liệu"),
    (re.compile(r"\blineage\b", re.IGNORECASE), "nguồn gốc dữ liệu"),
    (re.compile(r"\bmodel\s+(?:dự báo|forecast)\b|\b(?:forecast|ML|AI)\s+model\b", re.IGNORECASE), "bản dự báo"),
    (re.compile(r"\bdemo\b", re.IGNORECASE), "kinh doanh"),
    (re.compile(r"giả lập|dữ liệu mẫu|\bsynthetic\b|\bmock\b", re.IGNORECASE), "kinh doanh"),
    (re.compile(r"gian lận|\bfraud\b", re.IGNORECASE), "biến động cần kiểm tra"),
)


def sanitize_alert_text_vi(raw: str) -> str:
    text_val = raw
    for pattern, repl in _SANITIZE_REPLACEMENTS:
        text_val = pattern.sub(repl, text_val)
    return " ".join(text_val.split())


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _redact_email(email_addr: str | None) -> str | None:
    if not email_addr or "@" not in email_addr:
        return None
    local, domain = email_addr.split("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "***"
    else:
        masked_local = local[:2] + "***"
    return f"{masked_local}@{domain}"


@dataclass(frozen=True)
class DefaultRuleSeed:
    rule_code: str
    name_vi: str
    description_vi: str
    source_domain: str
    required_permission: str
    capability_status: AlertRuleCapability
    unavailable_reason_vi: str | None
    is_enabled: bool
    severity: AlertSeverity
    threshold_value: float | None
    threshold_unit_label_vi: str | None
    dedupe_window_hours: int
    cooldown_minutes: int


DEFAULT_ALERT_RULES: tuple[DefaultRuleSeed, ...] = (
    DefaultRuleSeed(
        rule_code="ANOMALY_HIGH_IMPACT",
        name_vi="Biến động bất thường doanh thu, đơn hàng & sản lượng",
        description_vi=(
            "Cảnh báo khi phát hiện tăng vọt, sụt giảm hoặc lệch tương quan vượt ngưỡng mùa vụ "
            "đã qua cổng kiểm tra chất lượng dữ liệu và lịch nghỉ cửa hàng."
        ),
        source_domain="ANOMALY",
        required_permission="anomalies:view",
        capability_status="AVAILABLE",
        unavailable_reason_vi=None,
        is_enabled=True,
        severity="CRITICAL",
        threshold_value=0.0,
        threshold_unit_label_vi="điểm vượt ngưỡng tối thiểu",
        dedupe_window_hours=24,
        cooldown_minutes=60,
    ),
    DefaultRuleSeed(
        rule_code="REVENUE_DECLINE_RULE",
        name_vi="Sụt giảm doanh thu kỳ 7 ngày liên tiếp",
        description_vi=(
            "Cảnh báo khi tổng doanh thu 7 ngày gần nhất giảm sâu hơn mức ngưỡng phần trăm "
            "so với 7 ngày liền trước trên tập dữ liệu đủ ngày quan sát."
        ),
        source_domain="DECISION_REVENUE",
        required_permission="decisions:view",
        capability_status="AVAILABLE",
        unavailable_reason_vi=None,
        is_enabled=True,
        severity="WARNING",
        threshold_value=10.0,
        threshold_unit_label_vi="% giảm tối thiểu",
        dedupe_window_hours=24,
        cooldown_minutes=120,
    ),
    DefaultRuleSeed(
        rule_code="STOCKOUT_IMMINENT",
        name_vi="Sắp hết hàng tại cơ sở",
        description_vi=(
            "Cảnh báo khi hàng bán được tại một cơ sở chỉ còn đủ bán trong số ngày đã đặt, "
            "tính theo dự báo số lượng hoặc nhịp bán gần đây."
        ),
        source_domain="INVENTORY_DECISION",
        required_permission="decisions:view",
        capability_status="AVAILABLE",
        unavailable_reason_vi=None,
        is_enabled=True,
        severity="CRITICAL",
        threshold_value=3.0,
        threshold_unit_label_vi="ngày đủ bán",
        dedupe_window_hours=24,
        cooldown_minutes=120,
    ),
    DefaultRuleSeed(
        rule_code="HIGH_DEMAND_SURGE",
        name_vi="Sức mua tăng cao tại cơ sở",
        description_vi=(
            "Cảnh báo khi số lượng bán 7 ngày gần nhất tại một cơ sở tăng vượt tỷ lệ đã đặt so với 7 ngày trước đó "
            "và tồn không còn dư nhiều."
        ),
        source_domain="INVENTORY_DECISION",
        required_permission="decisions:view",
        capability_status="AVAILABLE",
        unavailable_reason_vi=None,
        is_enabled=True,
        severity="WARNING",
        threshold_value=50.0,
        threshold_unit_label_vi="% tăng tối thiểu",
        dedupe_window_hours=24,
        cooldown_minutes=120,
    ),
    DefaultRuleSeed(
        rule_code="LOW_STOCK_PRIORITY",
        name_vi="Mặt hàng tồn kho thấp hoặc hết hàng cần chú ý",
        description_vi=(
            "Theo dõi các mặt hàng đang kinh doanh có số lượng tồn kho tại quầy/kho chạm hoặc thấp hơn "
            "ngưỡng cảnh báo để kiểm kiểm kê và bổ sung kịp thời."
        ),
        source_domain="INVENTORY_DECISION",
        required_permission="decisions:view",
        capability_status="AVAILABLE",
        unavailable_reason_vi=None,
        is_enabled=True,
        severity="WARNING",
        threshold_value=5.0,
        threshold_unit_label_vi="đơn vị tồn tối thiểu",
        dedupe_window_hours=24,
        cooldown_minutes=120,
    ),
    DefaultRuleSeed(
        rule_code="DATA_QUALITY_AND_PIPELINE",
        name_vi="Độ mới dữ liệu, hợp đồng kiểm định & tác vụ nền lỗi",
        description_vi=(
            "Phát cảnh báo khi dữ liệu bán hàng quá hạn cập nhật, đợt nhập bị chặn do tỷ lệ lỗi cao, "
            "điểm chất lượng dưới ngưỡng hoặc tác vụ đồng bộ nền gặp sự cố."
        ),
        source_domain="DATA_QUALITY",
        required_permission="data_quality:view",
        capability_status="AVAILABLE",
        unavailable_reason_vi=None,
        is_enabled=True,
        severity="CRITICAL",
        threshold_value=95.0,
        threshold_unit_label_vi="% điểm chất lượng tối thiểu",
        dedupe_window_hours=12,
        cooldown_minutes=60,
    ),
    DefaultRuleSeed(
        rule_code="FORECAST_DRIFT_AND_REVIEW",
        name_vi="Trôi sai số dự báo & phiên bản dự báo chờ duyệt",
        description_vi=(
            "Thông báo khi sai số dự báo thực tế vượt ngưỡng giám sát, nguồn dữ liệu thay đổi cần cập nhật lại "
            "hoặc có phiên bản dự báo ứng viên mới chờ phê duyệt."
        ),
        source_domain="FORECAST_MONITORING",
        required_permission="forecasting:view",
        capability_status="AVAILABLE",
        unavailable_reason_vi=None,
        is_enabled=True,
        severity="WARNING",
        threshold_value=20.0,
        threshold_unit_label_vi="% sai số giám sát tối đa",
        dedupe_window_hours=24,
        cooldown_minutes=180,
    ),
    DefaultRuleSeed(
        rule_code="PURCHASE_ORDER_OVERDUE",
        name_vi="Đơn mua hàng nhà cung cấp trễ hẹn giao",
        description_vi=(
            "Theo dõi các đơn đặt mua hàng vượt ngày giao dự kiến của nhà cung cấp. "
            "Tự động mở khóa khi phân hệ Mua hàng & Nhà cung cấp có sự kiện vận hành."
        ),
        source_domain="PROCUREMENT_FUTURE",
        required_permission="products:view",
        capability_status="AWAITING_SOURCE_MODULE",
        unavailable_reason_vi="Chưa bật được vì phân hệ đơn mua hàng & nhà cung cấp chưa phát sinh sự kiện nguồn.",
        is_enabled=False,
        severity="WARNING",
        threshold_value=2.0,
        threshold_unit_label_vi="ngày trễ tối đa",
        dedupe_window_hours=24,
        cooldown_minutes=120,
    ),
    DefaultRuleSeed(
        rule_code="RETURN_SPIKE_ALERT",
        name_vi="Tỷ lệ hoàn trả và đổi hàng tăng đột biến",
        description_vi=(
            "Cảnh báo khi phiếu trả hàng hoặc hàng lỗi hoàn kho tăng vượt ngưỡng theo mặt hàng. "
            "Tự động mở khóa khi phân hệ Quản lý hoàn trả đi vào hoạt động."
        ),
        source_domain="RETURNS_FUTURE",
        required_permission="sales:view",
        capability_status="AWAITING_SOURCE_MODULE",
        unavailable_reason_vi="Chưa bật được vì phân hệ phiếu hoàn trả chưa phát sinh sự kiện nguồn.",
        is_enabled=False,
        severity="WARNING",
        threshold_value=5.0,
        threshold_unit_label_vi="% tỷ lệ hoàn trả",
        dedupe_window_hours=24,
        cooldown_minutes=120,
    ),
)


@dataclass
class CandidateAlertSignal:
    rule_code: str
    source_domain: str
    required_permission: str
    dedupe_key: str
    severity: AlertSeverity
    location_public_id: str | None
    location_name: str | None
    category_name: str | None
    product_public_id: str | None
    headline_vi: str
    summary_vi: str
    source_ref_type: str
    source_ref_id: str | None
    source_link_path: str
    source_link_label_vi: str
    evidence: dict[str, Any]


def _acquire_namespace_alert_lock(session: Session, source_namespace: str) -> None:
    lock_key = f"alerts_36:{source_namespace}"
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": lock_key},
    )


def ensure_default_alert_rules(session: Session, *, source_namespace: str) -> list[AlertRuleConfig]:
    """Idempotently seed the canonical alert rule catalog under an advisory transaction lock."""
    _acquire_namespace_alert_lock(session, source_namespace)
    existing_rows = session.scalars(
        select(AlertRuleConfig).where(AlertRuleConfig.source_namespace == source_namespace)
    ).all()
    by_code = {row.rule_code: row for row in existing_rows}

    created = False
    for seed in DEFAULT_ALERT_RULES:
        if seed.rule_code in by_code:
            continue
        row = AlertRuleConfig(
            public_id=_gen_id("arule"),
            source_namespace=source_namespace,
            rule_code=seed.rule_code,
            name_vi=seed.name_vi,
            description_vi=seed.description_vi,
            source_domain=seed.source_domain,
            required_permission=seed.required_permission,
            capability_status=seed.capability_status,
            unavailable_reason_vi=seed.unavailable_reason_vi,
            is_enabled=seed.is_enabled,
            severity=seed.severity,
            threshold_value=seed.threshold_value,
            threshold_unit_label_vi=seed.threshold_unit_label_vi,
            dedupe_window_hours=seed.dedupe_window_hours,
            cooldown_minutes=seed.cooldown_minutes,
        )
        session.add(row)
        by_code[seed.rule_code] = row
        created = True

    from app.modules.purchasing.models import PurchaseOrder
    from app.modules.finance.models import SalesCustomerReturn

    has_po_records = (
        session.scalar(
            select(PurchaseOrder.id)
            .where(PurchaseOrder.source_namespace == source_namespace)
            .limit(1)
        )
        is not None
    )

    po_rule = by_code.get("PURCHASE_ORDER_OVERDUE")
    if (
        has_po_records
        and po_rule is not None
        and po_rule.capability_status == "AWAITING_SOURCE_MODULE"
    ):
        po_rule.capability_status = "AVAILABLE"
        po_rule.unavailable_reason_vi = None
        po_rule.is_enabled = True
        created = True

    has_return_records = (
        session.scalar(
            select(SalesCustomerReturn.id)
            .where(SalesCustomerReturn.source_namespace == source_namespace)
            .limit(1)
        )
        is not None
    )

    ret_rule = by_code.get("RETURN_SPIKE_ALERT")
    if (
        has_return_records
        and ret_rule is not None
        and ret_rule.capability_status == "AWAITING_SOURCE_MODULE"
    ):
        ret_rule.capability_status = "AVAILABLE"
        ret_rule.unavailable_reason_vi = None
        ret_rule.is_enabled = True
        created = True

    if created:
        session.flush()

    order_map = {seed.rule_code: idx for idx, seed in enumerate(DEFAULT_ALERT_RULES)}
    return sorted(by_code.values(), key=lambda r: order_map.get(r.rule_code, 999))


def _resolve_system_eval_user(session: Session) -> AuthUserPublic:
    admin_row = session.scalar(
        select(AuthUser)
        .where(AuthUser.is_active.is_(True), AuthUser.is_admin.is_(True))
        .order_by(AuthUser.id.asc())
        .limit(1)
    )
    if admin_row is not None:
        return AuthUserPublic(
            id=int(admin_row.id),
            username=admin_row.username,
            display_name=admin_row.display_name,
            is_admin=True,
            role="admin",
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
            permissions=list(ROLE_PERMISSIONS["admin"]),
        )
    return AuthUserPublic(
        id=1,
        username="system.alerts",
        display_name="Hệ thống giám sát",
        is_admin=True,
        role="admin",
        location_access_mode="ALL_LOCATIONS",
        must_change_password=False,
        permissions=list(ROLE_PERMISSIONS["admin"]),
    )


def _escalate_or_cap_severity(rule_severity: str, natural_severity: str) -> AlertSeverity:
    # Allow rule_severity to govern default urgency while keeping HIGH anomalies CRITICAL if configured CRITICAL
    if rule_severity == "INFO":
        return "INFO"
    if rule_severity == "CRITICAL" and natural_severity == "CRITICAL":
        return "CRITICAL"
    if rule_severity == "CRITICAL" and natural_severity == "WARNING":
        return "WARNING"
    if natural_severity == "CRITICAL" and rule_severity == "WARNING":
        return "WARNING"
    return "WARNING" if rule_severity not in ("CRITICAL", "WARNING", "INFO") else rule_severity  # type: ignore[return-value]


def _collect_live_signals(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
    enabled_rules: dict[str, AlertRuleConfig],
) -> list[CandidateAlertSignal]:
    signals: list[CandidateAlertSignal] = []

    loc_rows = session.scalars(
        select(OrgLocation).where(OrgLocation.source_namespace == source_namespace)
    ).all()
    loc_name_by_pub = {row.public_id: row.location_name for row in loc_rows}
    loc_pub_by_id = {int(row.id): (row.public_id, row.location_name) for row in loc_rows}

    # 1. ANOMALY_HIGH_IMPACT (from ANOMALY-49 active detector run)
    anom_rule = enabled_rules.get("ANOMALY_HIGH_IMPACT")
    if anom_rule is not None:
        active_run = session.scalar(
            select(AnomalyDetectorRun)
            .where(
                AnomalyDetectorRun.source_namespace == source_namespace,
                AnomalyDetectorRun.lifecycle_status == "ACTIVE",
            )
            .order_by(AnomalyDetectorRun.created_at.desc(), AnomalyDetectorRun.id.desc())
            .limit(1)
        )
        if active_run is not None and active_run.pipeline_gate_status != "OUTAGE_OR_HALTED":
            false_alarm_fps = set(
                session.scalars(
                    select(AnomalyFeedbackLabel.episode_fingerprint).where(
                        AnomalyFeedbackLabel.source_namespace == source_namespace,
                        AnomalyFeedbackLabel.verdict == "FALSE_ALARM",
                    )
                ).all()
            )
            min_score = float(anom_rule.threshold_value or 0.0)
            anom_events = session.scalars(
                select(AnomalyEvent)
                .where(
                    AnomalyEvent.detector_run_pk == active_run.id,
                    AnomalyEvent.severity.in_(["HIGH", "MEDIUM"]),
                    AnomalyEvent.anomaly_score >= min_score,
                )
                .order_by(AnomalyEvent.anomaly_score.desc(), AnomalyEvent.peak_date.desc())
                .limit(25)
            ).all()
            for ev in anom_events:
                if ev.episode_fingerprint in false_alarm_fps:
                    continue
                nat_sev = "CRITICAL" if ev.severity == "HIGH" else "WARNING"
                eff_sev: AlertSeverity = (
                    "INFO"
                    if anom_rule.severity == "INFO"
                    else ("CRITICAL" if (ev.severity == "HIGH" and anom_rule.severity == "CRITICAL") else "WARNING")
                )
                loc_pub = ev.location_public_id
                loc_name = loc_name_by_pub.get(loc_pub) if loc_pub else None
                signals.append(
                    CandidateAlertSignal(
                        rule_code="ANOMALY_HIGH_IMPACT",
                        source_domain=anom_rule.source_domain,
                        required_permission=anom_rule.required_permission,
                        dedupe_key=f"anom:{ev.episode_fingerprint}",
                        severity=eff_sev,
                        location_public_id=loc_pub,
                        location_name=loc_name,
                        category_name=ev.category_name,
                        product_public_id=ev.product_public_id,
                        headline_vi=sanitize_alert_text_vi(ev.headline_vi)[:250],
                        summary_vi=sanitize_alert_text_vi(ev.summary_vi),
                        source_ref_type="ANOMALY_EVENT",
                        source_ref_id=ev.public_id,
                        source_link_path=f"/anomalies?event_id={ev.public_id}",
                        source_link_label_vi="Mở sự kiện bất thường",
                        evidence={
                            "peak_date": ev.peak_date.isoformat(),
                            "metric_id": ev.metric_id,
                            "observed_value": ev.observed_value,
                            "expected_value": ev.expected_value,
                            "impact_delta": ev.impact_delta,
                            "impact_pct": ev.impact_pct,
                            "natural_severity": nat_sev,
                        },
                    )
                )

    # 2 & 3. REVENUE_DECLINE_RULE & LOW_STOCK_PRIORITY
    rev_rule = enabled_rules.get("REVENUE_DECLINE_RULE")
    stock_rule = enabled_rules.get("LOW_STOCK_PRIORITY")
    rec_overview = None
    if rev_rule is not None or stock_rule is not None:
        try:
            repo = resolve_analytics_repository(settings)
            inv_ctx = load_inventory_decision_context(
                session,
                source_namespace=source_namespace,
            )
            rec_overview = build_recommendations_overview(
                repo,
                window_days=7,
                inventory_ctx=inv_ctx,
                settings=settings,
            )
        except Exception:
            rec_overview = None

    if rev_rule is not None and rec_overview is not None:
        min_drop_pct = abs(float(rev_rule.threshold_value if rev_rule.threshold_value is not None else 10.0))
        for r_item in rec_overview.rules:
            ev_obj = r_item.evidence
            if (
                r_item.rule_code == "REVENUE_DECLINE"
                and ev_obj is not None
                and getattr(ev_obj, "evidence_type", None) == "REVENUE_COMPARISON"
            ):
                chg = getattr(ev_obj, "change_percent", None)
                if chg is not None and chg <= -min_drop_pct:
                    end_iso = (
                        rec_overview.current_period.end_date.isoformat()
                        if rec_overview.current_period.end_date is not None
                        else "latest"
                    )
                    signals.append(
                        CandidateAlertSignal(
                            rule_code="REVENUE_DECLINE_RULE",
                            source_domain=rev_rule.source_domain,
                            required_permission=rev_rule.required_permission,
                            dedupe_key=f"rev_decline:all:{end_iso}",
                            severity=rev_rule.severity,  # type: ignore[arg-type]
                            location_public_id=None,
                            location_name=None,
                            category_name=None,
                            product_public_id=None,
                            headline_vi=sanitize_alert_text_vi(
                                f"Doanh thu 7 ngày giảm {abs(chg):.1f}% so với kỳ liền trước"
                            ),
                            summary_vi=sanitize_alert_text_vi(r_item.summary),
                            source_ref_type="REVENUE_RULE",
                            source_ref_id="REVENUE_DECLINE",
                            source_link_path="/decisions",
                            source_link_label_vi="Mở hỗ trợ quyết định",
                            evidence={
                                "period_end": end_iso,
                                "change_percent": chg,
                                "current_revenue": getattr(ev_obj, "current_revenue", 0),
                                "previous_revenue": getattr(ev_obj, "previous_revenue", 0),
                            },
                        )
                    )

    # Shortages and surges per branch, each linked to its policy on the decision page
    policy_signals: list[CandidateAlertSignal] = []
    try:
        from app.modules.alerts.policy_signals import collect_policy_signals

        policy_signals = collect_policy_signals(session, settings=settings, enabled_rules=enabled_rules)
    except Exception:
        # The other alert sources must still be scanned
        logger.exception("Could not collect shortage and surge alerts")
    signals.extend(policy_signals)

    if stock_rule is not None:
        max_on_hand = max(0, int(round(stock_rule.threshold_value if stock_rule.threshold_value is not None else 5.0)))
        # One alert per shortage: the branch alert above says more than a chain-wide low-stock line
        emitted_products: set[str] = {
            sig.product_public_id
            for sig in policy_signals
            if sig.rule_code == "STOCKOUT_IMMINENT" and sig.product_public_id
        }
        if rec_overview is not None:
            for p_alert in rec_overview.product_alerts[:12]:
                if p_alert.alert_type in (
                    "OUT_OF_STOCK_WITH_DEMAND",
                    "OUT_OF_STOCK",
                    "HIGH_DEMAND_LOW_STOCK",
                    "BELOW_REORDER_POINT",
                ) and (
                    p_alert.on_hand_quantity is None or p_alert.on_hand_quantity <= max_on_hand
                ) and p_alert.product_id not in emitted_products:
                    emitted_products.add(p_alert.product_id)
                    eff_sev = (
                        "CRITICAL"
                        if p_alert.alert_type in ("OUT_OF_STOCK_WITH_DEMAND", "OUT_OF_STOCK")
                        and stock_rule.severity != "INFO"
                        else stock_rule.severity
                    )
                    signals.append(
                        CandidateAlertSignal(
                            rule_code="LOW_STOCK_PRIORITY",
                            source_domain=stock_rule.source_domain,
                            required_permission=stock_rule.required_permission,
                            dedupe_key=f"low_stock:all:{p_alert.product_id}",
                            severity=eff_sev,  # type: ignore[arg-type]
                            location_public_id=None,
                            location_name=None,
                            category_name=p_alert.category,
                            product_public_id=p_alert.product_id,
                            headline_vi=sanitize_alert_text_vi(
                                f"Tồn kho cần kiểm tra: {p_alert.product_name} (còn {p_alert.on_hand_quantity or 0} đơn vị)"
                            )[:250],
                            summary_vi=sanitize_alert_text_vi(p_alert.summary),
                            source_ref_type="PRODUCT_INVENTORY",
                            source_ref_id=p_alert.product_id,
                            source_link_path="/decisions",
                            source_link_label_vi="Xem cảnh báo mặt hàng",
                            evidence={
                                "product_id": p_alert.product_id,
                                "product_name": p_alert.product_name,
                                "on_hand_quantity": p_alert.on_hand_quantity,
                                "units_sold_window": p_alert.units_sold_in_window,
                            },
                        )
                    )

        low_inv_rows = session.execute(
            select(Product, InventoryItem, ProductCategory.name)
            .join(InventoryItem, InventoryItem.product_id == Product.id)
            .outerjoin(ProductCategory, Product.category_id == ProductCategory.id)
            .where(
                Product.source_namespace == source_namespace,
                Product.status == "ACTIVE",
                InventoryItem.on_hand_quantity <= max_on_hand,
            )
            .order_by(InventoryItem.on_hand_quantity.asc(), Product.id.asc())
            .limit(12)
        ).all()
        for prod, inv, cat_name in low_inv_rows:
            if prod.external_product_id in emitted_products:
                continue
            emitted_products.add(prod.external_product_id)
            unit_label = (prod.unit or "đơn vị").strip() or "đơn vị"
            eff_sev = (
                "CRITICAL"
                if inv.on_hand_quantity == 0 and stock_rule.severity != "INFO"
                else stock_rule.severity
            )
            signals.append(
                CandidateAlertSignal(
                    rule_code="LOW_STOCK_PRIORITY",
                    source_domain=stock_rule.source_domain,
                    required_permission=stock_rule.required_permission,
                    dedupe_key=f"low_stock:all:{prod.external_product_id}",
                    severity=eff_sev,  # type: ignore[arg-type]
                    location_public_id=None,
                    location_name=None,
                    category_name=str(cat_name) if cat_name else None,
                    product_public_id=prod.external_product_id,
                    headline_vi=sanitize_alert_text_vi(
                        f"Mặt hàng {prod.product_name} chạm ngưỡng tồn thấp ({inv.on_hand_quantity} {unit_label})"
                    )[:250],
                    summary_vi=sanitize_alert_text_vi(
                        f"Tồn kho hiện tại của {prod.product_name} là {inv.on_hand_quantity} {unit_label}, "
                        f"thấp hơn hoặc bằng ngưỡng cảnh báo {max_on_hand} đơn vị."
                    ),
                    source_ref_type="PRODUCT_INVENTORY",
                    source_ref_id=prod.external_product_id,
                    source_link_path="/products",
                    source_link_label_vi="Mở danh mục & tồn kho",
                    evidence={
                        "product_id": prod.external_product_id,
                        "product_name": prod.product_name,
                        "on_hand_quantity": int(inv.on_hand_quantity),
                        "threshold_units": max_on_hand,
                    },
                )
            )

    # 4. DATA_QUALITY_AND_PIPELINE
    dq_rule = enabled_rules.get("DATA_QUALITY_AND_PIPELINE")
    if dq_rule is not None:
        cutoff_7d = _utc_now() - timedelta(days=7)
        failed_jobs = session.scalars(
            select(PlatformJob)
            .where(
                PlatformJob.source_namespace == source_namespace,
                PlatformJob.status == "FAILED",
                PlatformJob.created_at >= cutoff_7d,
            )
            .order_by(PlatformJob.created_at.desc(), PlatformJob.id.desc())
            .limit(10)
        ).all()
        for fjob in failed_jobs:
            loc_pair = loc_pub_by_id.get(int(fjob.location_id)) if fjob.location_id is not None else None
            loc_pub = loc_pair[0] if loc_pair else None
            loc_name = loc_pair[1] if loc_pair else None
            req_perm = "jobs:view" if fjob.location_id is not None else dq_rule.required_permission
            signals.append(
                CandidateAlertSignal(
                    rule_code="DATA_QUALITY_AND_PIPELINE",
                    source_domain=dq_rule.source_domain,
                    required_permission=req_perm,
                    dedupe_key=f"pjob_fail:{fjob.public_id}",
                    severity=dq_rule.severity,  # type: ignore[arg-type]
                    location_public_id=loc_pub,
                    location_name=loc_name,
                    category_name=None,
                    product_public_id=None,
                    headline_vi=sanitize_alert_text_vi(
                        f"Tác vụ nền {fjob.public_id} dừng do lỗi xử lý"
                    )[:250],
                    summary_vi=sanitize_alert_text_vi(
                        fjob.error_message
                        or "Tác vụ đồng bộ hoặc xuất báo cáo nền không hoàn tất sau các lần thử lại."
                    ),
                    source_ref_type="PLATFORM_JOB",
                    source_ref_id=fjob.public_id,
                    source_link_path="/jobs",
                    source_link_label_vi="Mở trung tâm tác vụ",
                    evidence={
                        "job_id": fjob.public_id,
                        "job_type": fjob.job_type,
                        "attempt_count": fjob.attempt_count,
                        "error_code": fjob.error_code,
                    },
                )
            )

        try:
            q_ov = get_quality_overview(session, settings=settings)
        except Exception:
            q_ov = None

        if q_ov is not None:
            snap_key = q_ov.active_snapshot_id or "latest"
            if q_ov.freshness.sla_status == "BREACHED":
                signals.append(
                    CandidateAlertSignal(
                        rule_code="DATA_QUALITY_AND_PIPELINE",
                        source_domain=dq_rule.source_domain,
                        required_permission=dq_rule.required_permission,
                        dedupe_key=f"dq_sla:{snap_key}",
                        severity=dq_rule.severity,  # type: ignore[arg-type]
                        location_public_id=None,
                        location_name=None,
                        category_name=None,
                        product_public_id=None,
                        headline_vi="Độ mới dữ liệu bán hàng vượt hạn cam kết cập nhật",
                        summary_vi=sanitize_alert_text_vi(
                            q_ov.freshness.explanation_vi
                            or "Phiên dữ liệu phân tích chưa được làm mới trong khung giờ quy định."
                        ),
                        source_ref_type="QUALITY_SLA",
                        source_ref_id=snap_key,
                        source_link_path="/sales",
                        source_link_label_vi="Kiểm tra chất lượng dữ liệu",
                        evidence={
                            "sla_status": q_ov.freshness.sla_status,
                            "age_minutes": q_ov.freshness.snapshot_age_minutes,
                        },
                    )
                )
            if q_ov.halted_batch_alert is not None:
                hb = q_ov.halted_batch_alert
                signals.append(
                    CandidateAlertSignal(
                        rule_code="DATA_QUALITY_AND_PIPELINE",
                        source_domain=dq_rule.source_domain,
                        required_permission=dq_rule.required_permission,
                        dedupe_key=f"dq_halted:{hb.batch_id}",
                        severity="CRITICAL" if dq_rule.severity != "INFO" else "INFO",
                        location_public_id=None,
                        location_name=None,
                        category_name=None,
                        product_public_id=None,
                        headline_vi="Một đợt nhập dữ liệu bị chặn do vượt ngưỡng bản ghi lỗi",
                        summary_vi=sanitize_alert_text_vi(
                            f"Đợt nhập ghi nhận {hb.rejected_row_count}/{hb.input_row_count} dòng chưa hợp lệ; "
                            "hệ thống đã giữ nguyên phiên dữ liệu ổn định trước đó."
                        ),
                        source_ref_type="QUALITY_HALTED_BATCH",
                        source_ref_id=hb.batch_id,
                        source_link_path="/sales",
                        source_link_label_vi="Xem bản ghi bị chặn",
                        evidence={
                            "batch_id": hb.batch_id,
                            "rejected_row_count": hb.rejected_row_count,
                            "input_row_count": hb.input_row_count,
                        },
                    )
                )
            min_q_score = float(dq_rule.threshold_value if dq_rule.threshold_value is not None else 95.0)
            if (
                q_ov.score.status == "COMPUTED"
                and q_ov.score.overall_score_pct is not None
                and q_ov.score.overall_score_pct < min_q_score
            ):
                signals.append(
                    CandidateAlertSignal(
                        rule_code="DATA_QUALITY_AND_PIPELINE",
                        source_domain=dq_rule.source_domain,
                        required_permission=dq_rule.required_permission,
                        dedupe_key=f"dq_score:{snap_key}",
                        severity="WARNING" if dq_rule.severity != "INFO" else "INFO",
                        location_public_id=None,
                        location_name=None,
                        category_name=None,
                        product_public_id=None,
                        headline_vi=(
                            f"Điểm chất lượng dữ liệu ({q_ov.score.overall_score_pct:.1f}%) thấp hơn ngưỡng {min_q_score:.1f}%"
                        ),
                        summary_vi="Cần rà soát các dòng bị loại bỏ hoặc trường dữ liệu thiếu trước khi chốt báo cáo.",
                        source_ref_type="QUALITY_SCORE",
                        source_ref_id=snap_key,
                        source_link_path="/sales",
                        source_link_label_vi="Mở chất lượng dữ liệu",
                        evidence={
                            "overall_score_pct": q_ov.score.overall_score_pct,
                            "threshold_pct": min_q_score,
                        },
                    )
                )

    # 5. FORECAST_DRIFT_AND_REVIEW
    fc_rule = enabled_rules.get("FORECAST_DRIFT_AND_REVIEW")
    if fc_rule is not None:
        pending_candidates = session.scalars(
            select(MlSuiteRun)
            .where(
                MlSuiteRun.source_namespace == source_namespace,
                MlSuiteRun.lifecycle_status == "CANDIDATE",
                MlSuiteRun.approval_status == "PENDING_REVIEW",
            )
            .order_by(MlSuiteRun.trained_at.desc())
            .limit(5)
        ).all()
        for cand in pending_candidates:
            signals.append(
                CandidateAlertSignal(
                    rule_code="FORECAST_DRIFT_AND_REVIEW",
                    source_domain=fc_rule.source_domain,
                    required_permission=fc_rule.required_permission,
                    dedupe_key=f"ml_candidate:{cand.suite_run_id}",
                    severity="INFO" if fc_rule.severity == "INFO" else "WARNING",
                    location_public_id=None,
                    location_name=None,
                    category_name=None,
                    product_public_id=None,
                    headline_vi="Có phiên bản dự báo ứng viên mới đang chờ phê duyệt",
                    summary_vi=(
                        f"Đợt huấn luyện định kỳ đã tạo bộ dự báo ứng viên ({cand.ready_slots_count} phạm vi đủ chuẩn) "
                        "chờ người quản lý đối chiếu và kích hoạt."
                    ),
                    source_ref_type="FORECAST_CANDIDATE",
                    source_ref_id=cand.suite_run_id,
                    source_link_path="/forecasting?view=monitoring",
                    source_link_label_vi="Đối chiếu & duyệt dự báo",
                    evidence={
                        "suite_run_id": cand.suite_run_id,
                        "ready_slots_count": cand.ready_slots_count,
                    },
                )
            )

        try:
            mon = get_forecast_monitoring(session, settings)
        except Exception:
            mon = None

        if mon is not None and mon.health_status in (
            "DRIFT_DETECTED",
            "DEGRADED_DRIFT",
            "SOURCE_OUTDATED",
            "STALE_SOURCE_CHANGED",
        ):
            cutoff_key = mon.model_cutoff_date.isoformat() if mon.model_cutoff_date else "latest"
            signals.append(
                CandidateAlertSignal(
                    rule_code="FORECAST_DRIFT_AND_REVIEW",
                    source_domain=fc_rule.source_domain,
                    required_permission=fc_rule.required_permission,
                    dedupe_key=f"ml_health:{mon.health_status}:{cutoff_key}",
                    severity=fc_rule.severity,  # type: ignore[arg-type]
                    location_public_id=None,
                    location_name=None,
                    category_name=None,
                    product_public_id=None,
                    headline_vi=(
                        "Sai số dự báo thực tế vượt ngưỡng giám sát"
                        if mon.health_status in ("DRIFT_DETECTED", "DEGRADED_DRIFT")
                        else "Dữ liệu bán hàng mới hơn ngày chốt của bản dự báo đang dùng"
                    ),
                    summary_vi=sanitize_alert_text_vi(mon.status_reason_vi),
                    source_ref_type="FORECAST_MONITORING",
                    source_ref_id=mon.active_suite_run_id,
                    source_link_path="/forecasting?view=monitoring",
                    source_link_label_vi="Mở giám sát dự báo",
                    evidence={
                        "health_status": mon.health_status,
                        "live_wape": mon.live_wape,
                        "matched_days_count": mon.matched_days_count,
                    },
                )
            )

    # 6. PURCHASE_ORDER_OVERDUE (when PURCHASE-29 has PurchaseOrder records in namespace)
    po_rule = enabled_rules.get("PURCHASE_ORDER_OVERDUE")
    if po_rule is not None:
        from app.modules.purchasing.models import PurchaseOrder, PurchaseOrderLine, Supplier

        min_days_overdue = max(1, int(round(po_rule.threshold_value if po_rule.threshold_value is not None else 2.0)))
        today_utc = vietnam_date(_utc_now())
        open_pos = session.execute(
            select(PurchaseOrder, Supplier)
            .join(Supplier, Supplier.id == PurchaseOrder.supplier_id)
            .where(
                PurchaseOrder.source_namespace == source_namespace,
                PurchaseOrder.status.in_(("APPROVED", "PARTIALLY_RECEIVED")),
            )
            .order_by(PurchaseOrder.expected_delivery_date.asc(), PurchaseOrder.id.asc())
            .limit(25)
        ).all()
        if open_pos:
            rem_by_po: dict[int, int] = {}
            for po_id_fk, rem_sum in session.execute(
                select(
                    PurchaseOrderLine.purchase_order_id,
                    func.coalesce(func.sum(PurchaseOrderLine.remaining_base_qty), 0),
                )
                .where(PurchaseOrderLine.purchase_order_id.in_([int(po.id) for po, _ in open_pos]))
                .group_by(PurchaseOrderLine.purchase_order_id)
            ).all():
                rem_by_po[int(po_id_fk)] = int(rem_sum or 0)

            for po, sup in open_pos:
                days_overdue = (today_utc - po.expected_delivery_date).days
                rem_units = rem_by_po.get(int(po.id), 0)
                if days_overdue < min_days_overdue or rem_units <= 0:
                    continue
                loc_pair = loc_pub_by_id.get(int(po.destination_location_id))
                loc_pub = loc_pair[0] if loc_pair else None
                loc_name = loc_pair[1] if loc_pair else "Kho nhận"
                eff_sev = (
                    "CRITICAL"
                    if days_overdue >= min_days_overdue * 2 and po_rule.severity != "INFO"
                    else po_rule.severity
                )
                signals.append(
                    CandidateAlertSignal(
                        rule_code="PURCHASE_ORDER_OVERDUE",
                        source_domain=po_rule.source_domain,
                        required_permission="inventory:view",
                        dedupe_key=f"po_overdue:{po.public_id}",
                        severity=eff_sev,  # type: ignore[arg-type]
                        location_public_id=loc_pub,
                        location_name=loc_name,
                        category_name=None,
                        product_public_id=None,
                        headline_vi=sanitize_alert_text_vi(
                            f"Đơn mua {po.po_code} trễ giao {days_overdue} ngày ({sup.supplier_name})"
                        )[:250],
                        summary_vi=sanitize_alert_text_vi(
                            f"Đơn mua {po.po_code} dự kiến giao ngày {po.expected_delivery_date.isoformat()} về {loc_name} "
                            f"hiện còn {rem_units} đơn vị chờ nhập kho."
                        ),
                        source_ref_type="PURCHASE_ORDER",
                        source_ref_id=po.public_id,
                        source_link_path=f"/purchasing?tab=orders&po_id={po.public_id}",
                        source_link_label_vi="Mở đơn mua hàng trễ hẹn",
                        evidence={
                            "po_id": po.public_id,
                            "po_code": po.po_code,
                            "supplier_name": sup.supplier_name,
                            "expected_delivery_date": po.expected_delivery_date.isoformat(),
                            "days_overdue": days_overdue,
                            "remaining_base_units": rem_units,
                        },
                    )
                )

    # 7. RETURN_SPIKE_ALERT (when FINANCE-31 has SalesCustomerReturn records in namespace)
    ret_rule = enabled_rules.get("RETURN_SPIKE_ALERT")
    if ret_rule is not None:
        from app.modules.finance.models import SalesCustomerReturn, SalesCustomerReturnLine
        from app.modules.sales.models import OperationalSaleLine, OperationalSaleOrder

        min_ret_pct = max(
            0.1,
            float(ret_rule.threshold_value if ret_rule.threshold_value is not None else 5.0),
        )
        sold_rows = session.execute(
            select(
                OperationalSaleOrder.location_id,
                OperationalSaleLine.product_id,
                func.max(OperationalSaleLine.external_product_id_snapshot),
                func.max(OperationalSaleLine.product_name_snapshot),
                func.max(OperationalSaleLine.category_name_snapshot),
                func.coalesce(func.sum(OperationalSaleLine.issued_base_qty), 0),
            )
            .join(
                OperationalSaleOrder,
                OperationalSaleOrder.id == OperationalSaleLine.operational_sale_id,
            )
            .where(
                OperationalSaleOrder.source_namespace == source_namespace,
                OperationalSaleOrder.status == "CONFIRMED",
            )
            .group_by(
                OperationalSaleOrder.location_id,
                OperationalSaleLine.product_id,
            )
        ).all()
        ret_rows = session.execute(
            select(
                SalesCustomerReturn.location_id,
                SalesCustomerReturnLine.product_id,
                func.coalesce(func.sum(SalesCustomerReturnLine.return_base_qty), 0),
            )
            .join(
                SalesCustomerReturn,
                SalesCustomerReturn.id == SalesCustomerReturnLine.customer_return_id,
            )
            .where(
                SalesCustomerReturn.source_namespace == source_namespace,
                SalesCustomerReturn.operational_sale_id.is_not(None),  # the rate is against counter sales
            )
            .group_by(SalesCustomerReturn.location_id, SalesCustomerReturnLine.product_id)
        ).all()
        ret_by_pair = {(int(lid), int(pid)): int(rqty or 0) for lid, pid, rqty in ret_rows}
        prod_pub_map = {
            int(p.id): p.public_id
            for p in session.scalars(
                select(Product).where(Product.source_namespace == source_namespace)
            ).all()
        }
        for lid, pid, ext_sku, pname, cname, sold_qty in sold_rows:
            s_qty = int(sold_qty or 0)
            r_qty = ret_by_pair.get((int(lid), int(pid)), 0)
            if s_qty <= 0 or r_qty <= 0:
                continue
            rate_pct = round((r_qty / s_qty) * 100.0, 2)
            if rate_pct < min_ret_pct:
                continue
            loc_pair = loc_pub_by_id.get(int(lid))
            loc_pub = loc_pair[0] if loc_pair else None
            loc_name = loc_pair[1] if loc_pair else "Cửa hàng"
            eff_sev = (
                "CRITICAL"
                if rate_pct >= min_ret_pct * 2 and ret_rule.severity != "INFO"
                else ret_rule.severity
            )
            signals.append(
                CandidateAlertSignal(
                    rule_code="RETURN_SPIKE_ALERT",
                    source_domain=ret_rule.source_domain,
                    required_permission="sales:view",
                    dedupe_key=f"return_spike:{loc_pub or lid}:{ext_sku}",
                    severity=eff_sev,  # type: ignore[arg-type]
                    location_public_id=loc_pub,
                    location_name=loc_name,
                    category_name=cname,
                    product_public_id=prod_pub_map.get(int(pid)),
                    headline_vi=sanitize_alert_text_vi(
                        f"Tỷ lệ hoàn trả mặt hàng {pname} tại {loc_name} đạt {rate_pct:.1f}%"
                    )[:250],
                    summary_vi=sanitize_alert_text_vi(
                        f"Đã ghi nhận trả {r_qty}/{s_qty} đơn vị xuất bán ({rate_pct:.1f}% >= ngưỡng {min_ret_pct:.1f}%) tại {loc_name}."
                    ),
                    source_ref_type="CUSTOMER_RETURN_RATE",
                    source_ref_id=prod_pub_map.get(int(pid)) or ext_sku,
                    source_link_path=f"/finance?tab=returns&location_id={loc_pub or ''}",
                    source_link_label_vi="Mở phiếu trả hàng & lợi nhuận",
                    evidence={
                        "returned_base_units": r_qty,
                        "sold_base_units": s_qty,
                        "return_rate_pct": rate_pct,
                        "threshold_pct": min_ret_pct,
                    },
                )
            )

    return signals


def run_alert_evaluation_scan(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str | None = None,
    only_rules: Collection[str] | None = None,
) -> AlertEvaluationSummaryResponse:
    """Evaluate the enabled alert rules, or just `only_rules`; alerts of the other rules are left as they are."""
    ns = source_namespace or resolve_sales_source_profile(settings, None).source_namespace
    rules = ensure_default_alert_rules(session, source_namespace=ns)
    now = _utc_now()

    available_enabled: dict[str, AlertRuleConfig] = {}
    skipped_unbuilt = 0
    for r in rules:
        if r.capability_status != "AVAILABLE":
            skipped_unbuilt += 1
            continue
        if r.is_enabled and (only_rules is None or r.rule_code in only_rules):
            available_enabled[r.rule_code] = r

    signals = _collect_live_signals(
        session,
        settings=settings,
        source_namespace=ns,
        enabled_rules=available_enabled,
    )

    seen_dedupe_keys = {sig.dedupe_key for sig in signals}
    evaluated_rule_codes = set(available_enabled.keys())

    # Mark open/ack alerts from evaluated rules whose signal is no longer observed as signal_active=False
    if evaluated_rule_codes:
        active_existing = session.scalars(
            select(AlertEvent).where(
                AlertEvent.source_namespace == ns,
                AlertEvent.rule_code.in_(list(evaluated_rule_codes)),
                AlertEvent.lifecycle_status.in_(["OPEN", "ACKNOWLEDGED"]),
            )
        ).all()
        for row in active_existing:
            if row.dedupe_key not in seen_dedupe_keys and row.signal_active:
                row.signal_active = False
                row.updated_at = now

    created_count = 0
    deduped_count = 0
    cooldown_suppressed_count = 0

    for sig in signals:
        rule_cfg = available_enabled[sig.rule_code]
        open_or_ack = session.scalar(
            select(AlertEvent).where(
                AlertEvent.source_namespace == ns,
                AlertEvent.dedupe_key == sig.dedupe_key,
                AlertEvent.lifecycle_status.in_(["OPEN", "ACKNOWLEDGED"]),
            )
        )
        if open_or_ack is not None:
            # Deduplicate: increment occurrence_count & refresh last_seen_at without creating duplicate unread rows
            open_or_ack.occurrence_count = int(open_or_ack.occurrence_count or 1) + 1
            open_or_ack.last_seen_at = now
            open_or_ack.signal_active = True
            open_or_ack.headline_vi = sig.headline_vi
            open_or_ack.summary_vi = sig.summary_vi
            open_or_ack.evidence_json = json.dumps(sig.evidence, ensure_ascii=False)
            open_or_ack.updated_at = now
            deduped_count += 1
            continue

        latest_resolved = session.scalar(
            select(AlertEvent)
            .where(
                AlertEvent.source_namespace == ns,
                AlertEvent.dedupe_key == sig.dedupe_key,
                AlertEvent.lifecycle_status == "RESOLVED",
            )
            .order_by(AlertEvent.episode_number.desc(), AlertEvent.id.desc())
            .limit(1)
        )
        next_episode = 1
        if latest_resolved is not None:
            next_episode = int(latest_resolved.episode_number) + 1
            cooldown_cutoff = (latest_resolved.resolved_at or latest_resolved.updated_at) + timedelta(
                minutes=max(0, int(rule_cfg.cooldown_minutes))
            )
            dedupe_cutoff = latest_resolved.first_seen_at + timedelta(
                hours=max(1, int(rule_cfg.dedupe_window_hours))
            )
            effective_quiet_until = max(cooldown_cutoff, dedupe_cutoff)
            if now < effective_quiet_until:
                cooldown_suppressed_count += 1
                continue

        new_ev = AlertEvent(
            public_id=_gen_id("alrt"),
            source_namespace=ns,
            rule_code=sig.rule_code,
            source_domain=sig.source_domain,
            required_permission=sig.required_permission,
            dedupe_key=sig.dedupe_key,
            episode_number=next_episode,
            severity=sig.severity,
            lifecycle_status="OPEN",
            signal_active=True,
            location_public_id=sig.location_public_id,
            location_name=sig.location_name,
            category_name=sig.category_name,
            product_public_id=sig.product_public_id,
            headline_vi=sig.headline_vi,
            summary_vi=sig.summary_vi,
            source_ref_type=sig.source_ref_type,
            source_ref_id=sig.source_ref_id,
            source_link_path=sig.source_link_path,
            source_link_label_vi=sig.source_link_label_vi,
            evidence_json=json.dumps(sig.evidence, ensure_ascii=False),
            occurrence_count=1,
            first_seen_at=now,
            last_seen_at=now,
        )
        session.add(new_ev)
        session.flush()
        created_count += 1

    session.commit()
    return AlertEvaluationSummaryResponse(
        source_namespace=ns,
        evaluated_rules_count=len(available_enabled),
        skipped_unbuilt_rules_count=skipped_unbuilt,
        active_signals_found=len(signals),
        created_events_count=created_count,
        deduplicated_existing_count=deduped_count,
        suppressed_cooldown_count=cooldown_suppressed_count,
        evaluated_at=now,
    )


def _ensure_bootstrapped_if_empty(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
) -> list[AlertRuleConfig]:
    pre_awaiting = set(
        session.scalars(
            select(AlertRuleConfig.rule_code).where(
                AlertRuleConfig.source_namespace == source_namespace,
                AlertRuleConfig.capability_status == "AWAITING_SOURCE_MODULE",
            )
        ).all()
    )
    rules = ensure_default_alert_rules(session, source_namespace=source_namespace)
    newly_unlocked = any(
        r.rule_code in pre_awaiting and r.capability_status == "AVAILABLE"
        for r in rules
    )
    any_event_id = session.scalar(
        select(AlertEvent.id)
        .where(AlertEvent.source_namespace == source_namespace)
        .limit(1)
    )
    if any_event_id is None or newly_unlocked:
        run_alert_evaluation_scan(
            session,
            settings=settings,
            source_namespace=source_namespace,
        )
    else:
        session.commit()
    return rules


def _is_alert_visible_to_user(
    alert: AlertEvent,
    *,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
    requested_location_id: str | None = None,
) -> bool:
    if alert.required_permission not in current_user.permissions:
        return False
    if scope.enforced and not scope.has_all_access:
        allowed_pubs = set(scope.allowed_location_public_ids)
        if not alert.location_public_id or alert.location_public_id not in allowed_pubs:
            return False
    if requested_location_id:
        if alert.location_public_id != requested_location_id:
            return False
    return True


def _assert_alert_access_or_raise(
    alert: AlertEvent,
    *,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
) -> None:
    if alert.required_permission not in current_user.permissions:
        raise RolePermissionDeniedError("Bạn không có quyền truy cập miền dữ liệu của cảnh báo này.")
    if scope.enforced and not scope.has_all_access:
        allowed_pubs = set(scope.allowed_location_public_ids)
        if not alert.location_public_id or alert.location_public_id not in allowed_pubs:
            raise LocationAccessDeniedError(
                "Cảnh báo này nằm ngoài phạm vi chi nhánh được phân quyền cho tài khoản."
            )


def _is_task_visible_to_user(
    task: AlertOperationalTask,
    *,
    scope: UserLocationScope,
    requested_location_id: str | None = None,
) -> bool:
    if scope.enforced and not scope.has_all_access:
        allowed_pubs = set(scope.allowed_location_public_ids)
        if not task.location_public_id or task.location_public_id not in allowed_pubs:
            return False
    if requested_location_id and task.location_public_id != requested_location_id:
        return False
    return True


def _assert_task_access_or_raise(
    task: AlertOperationalTask,
    *,
    scope: UserLocationScope,
) -> None:
    if scope.enforced and not scope.has_all_access:
        allowed_pubs = set(scope.allowed_location_public_ids)
        if not task.location_public_id or task.location_public_id not in allowed_pubs:
            raise LocationAccessDeniedError(
                "Công việc này thuộc chi nhánh nằm ngoài phạm vi phân quyền của bạn."
            )


def _validate_requested_location_filter(
    session: Session,
    *,
    source_namespace: str,
    location_id: str | None,
    scope: UserLocationScope,
) -> str | None:
    if not location_id or not location_id.strip():
        return None
    cleaned = location_id.strip()
    loc_row = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.public_id == cleaned,
        )
    )
    if loc_row is None:
        raise AlertValidationError("Chi nhánh lọc không tồn tại trong hệ thống.")
    if scope.enforced and not scope.has_all_access:
        if cleaned not in set(scope.allowed_location_public_ids):
            raise LocationAccessDeniedError("Bạn không có quyền xem cảnh báo của chi nhánh này.")
    return cleaned


def _build_user_lookup(session: Session) -> dict[int, AuthUser]:
    rows = session.scalars(select(AuthUser)).all()
    return {int(r.id): r for r in rows}


def _alert_to_item(
    row: AlertEvent,
    *,
    rule_name_map: dict[str, str],
    user_state: AlertUserState | None,
    user_map: dict[int, AuthUser],
    task_counts: tuple[int, int],
    now: datetime,
) -> AlertInboxItem:
    is_read = bool(user_state.is_read) if user_state is not None else False
    read_at = user_state.read_at if user_state is not None else None
    snoozed_until = user_state.snoozed_until if user_state is not None else None
    is_snoozed = snoozed_until is not None and snoozed_until > now
    snooze_reason = user_state.snooze_reason if (user_state is not None and is_snoozed) else None

    evidence_obj: dict[str, Any] = {}
    if row.evidence_json:
        try:
            loaded = json.loads(row.evidence_json)
            if isinstance(loaded, dict):
                evidence_obj = loaded
        except (ValueError, TypeError):
            evidence_obj = {}

    ack_user = user_map.get(int(row.acknowledged_by_user_id)) if row.acknowledged_by_user_id else None
    res_user = user_map.get(int(row.resolved_by_user_id)) if row.resolved_by_user_id else None

    return AlertInboxItem(
        alert_id=row.public_id,
        rule_code=row.rule_code,
        rule_name_vi=rule_name_map.get(row.rule_code, row.rule_code),
        source_domain=row.source_domain,
        source_domain_label_vi=SOURCE_DOMAIN_LABELS_VI.get(row.source_domain, row.source_domain),
        severity=row.severity,  # type: ignore[arg-type]
        severity_label_vi=SEVERITY_LABELS_VI.get(row.severity, "Cần chú ý"),
        lifecycle_status=row.lifecycle_status,  # type: ignore[arg-type]
        lifecycle_label_vi=LIFECYCLE_LABELS_VI.get(row.lifecycle_status, row.lifecycle_status),
        signal_active=bool(row.signal_active),
        is_read=is_read,
        read_at=read_at,
        is_snoozed=is_snoozed,
        snoozed_until=snoozed_until if is_snoozed else None,
        snooze_reason=snooze_reason,
        location_public_id=row.location_public_id,
        location_name=row.location_name,
        category_name=row.category_name,
        product_public_id=row.product_public_id,
        headline_vi=row.headline_vi,
        summary_vi=row.summary_vi,
        source_ref_type=row.source_ref_type,
        source_ref_id=row.source_ref_id,
        source_link_path=row.source_link_path,
        source_link_label_vi=row.source_link_label_vi,
        evidence=evidence_obj,
        occurrence_count=int(row.occurrence_count),
        first_seen_at=row.first_seen_at,
        last_seen_at=row.last_seen_at,
        acknowledged_by_username=ack_user.username if ack_user else None,
        acknowledged_at=row.acknowledged_at,
        acknowledge_note=row.acknowledge_note,
        resolved_by_username=res_user.username if res_user else None,
        resolved_at=row.resolved_at,
        resolution_note=row.resolution_note,
        linked_tasks_count=task_counts[0],
        open_tasks_count=task_counts[1],
    )


def _task_to_item(
    row: AlertOperationalTask,
    *,
    alert_map: dict[int, AlertEvent],
    events_by_task: dict[int, list[AlertOperationalTaskEvent]],
    user_map: dict[int, AuthUser],
    today: date,
) -> OperationalTaskItem:
    linked_alert = alert_map.get(int(row.alert_event_id)) if row.alert_event_id else None
    assignee = user_map.get(int(row.assignee_user_id)) if row.assignee_user_id else None
    creator = user_map.get(int(row.created_by_user_id)) if row.created_by_user_id else None
    resolver = user_map.get(int(row.resolved_by_user_id)) if row.resolved_by_user_id else None
    is_overdue = (
        row.status != "RESOLVED"
        and row.due_date is not None
        and row.due_date < today
    )

    ev_items: list[OperationalTaskEventItem] = []
    for ev in events_by_task.get(int(row.id), []):
        actor = user_map.get(int(ev.actor_user_id)) if ev.actor_user_id else None
        ev_items.append(
            OperationalTaskEventItem(
                event_id=ev.public_id,
                event_type=ev.event_type,  # type: ignore[arg-type]
                event_label_vi=TASK_EVENT_LABELS_VI.get(ev.event_type, ev.event_type),
                from_status=ev.from_status,  # type: ignore[arg-type]
                to_status=ev.to_status,  # type: ignore[arg-type]
                note=ev.note,
                actor_username=actor.username if actor else None,
                actor_display_name=actor.display_name if actor else None,
                created_at=ev.created_at,
            )
        )

    return OperationalTaskItem(
        task_id=row.public_id,
        alert_id=linked_alert.public_id if linked_alert else None,
        alert_headline_vi=linked_alert.headline_vi if linked_alert else None,
        alert_lifecycle_status=(
            linked_alert.lifecycle_status if linked_alert else None  # type: ignore[arg-type]
        ),
        location_public_id=row.location_public_id,
        location_name=row.location_name,
        title=row.title,
        description=row.description,
        priority=row.priority,  # type: ignore[arg-type]
        priority_label_vi=TASK_PRIORITY_LABELS_VI.get(row.priority, row.priority),
        status=row.status,  # type: ignore[arg-type]
        status_label_vi=TASK_STATUS_LABELS_VI.get(row.status, row.status),
        is_overdue=is_overdue,
        source_module=row.source_module,
        source_ref_id=row.source_ref_id,
        source_link_path=row.source_link_path,
        source_link_label_vi=row.source_link_label_vi,
        assignee_user_id=int(row.assignee_user_id) if row.assignee_user_id else None,
        assignee_username=assignee.username if assignee else None,
        assignee_display_name=assignee.display_name if assignee else None,
        due_date=row.due_date,
        resolution_note=row.resolution_note,
        created_by_username=creator.username if creator else None,
        resolved_by_username=resolver.username if resolver else None,
        resolved_at=row.resolved_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
        events=ev_items,
    )


def _get_or_create_channel_pref(
    session: Session,
    *,
    source_namespace: str,
    user_id: int,
) -> AlertChannelPreference:
    pref = session.scalar(
        select(AlertChannelPreference).where(
            AlertChannelPreference.source_namespace == source_namespace,
            AlertChannelPreference.user_id == user_id,
        )
    )
    if pref is not None:
        return pref
    _acquire_namespace_alert_lock(session, f"pref:{source_namespace}:{user_id}")
    pref = session.scalar(
        select(AlertChannelPreference).where(
            AlertChannelPreference.source_namespace == source_namespace,
            AlertChannelPreference.user_id == user_id,
        )
    )
    if pref is None:
        pref = AlertChannelPreference(
            public_id=_gen_id("achp"),
            source_namespace=source_namespace,
            user_id=user_id,
            web_in_app_enabled=True,
            email_enabled=False,
            email_min_severity="CRITICAL",
            mobile_push_enabled=False,
            mobile_min_severity="CRITICAL",
            mobile_permission_state="NOT_SUPPORTED_WEB_ONLY",
        )
        session.add(pref)
        session.flush()
    return pref


def _build_channel_readiness(settings: Settings) -> AlertChannelReadinessSummary:
    smtp_configured = bool(
        settings.report_smtp_host.strip() and settings.report_smtp_sender.strip()
    )
    email_ready = bool(settings.report_email_delivery_enabled and smtp_configured)
    return AlertChannelReadinessSummary(
        web_inbox_ready=True,
        web_inbox_status_vi="Đang hoạt động trực tiếp trên trình duyệt (ưu tiên mặc định).",
        email_provider_configured=smtp_configured,
        email_delivery_enabled=email_ready,
        email_status_vi=(
            "Máy chủ thư điện tử đã cấu hình và sẵn sàng gửi khi người dùng bật nhận."
            if email_ready
            else "Chưa bật dịch vụ gửi thư điện tử bên ngoài; hệ thống giữ chế độ chặn an toàn, không tự gửi thư."
        ),
        mobile_push_supported=False,
        mobile_status_vi=(
            "Ứng dụng di động chưa triển khai và chưa có mã thiết bị đăng ký; hệ thống giữ chế độ chặn an toàn."
        ),
    )


def _pref_to_public(pref: AlertChannelPreference) -> AlertChannelPreferencePublic:
    return AlertChannelPreferencePublic(
        preference_id=pref.public_id,
        web_in_app_enabled=bool(pref.web_in_app_enabled),
        email_enabled=bool(pref.email_enabled),
        email_address=pref.email_address,
        email_min_severity=pref.email_min_severity,  # type: ignore[arg-type]
        email_consent_granted_at=pref.email_consent_granted_at,
        mobile_push_enabled=bool(pref.mobile_push_enabled),
        mobile_min_severity=pref.mobile_min_severity,  # type: ignore[arg-type]
        mobile_permission_state=pref.mobile_permission_state,  # type: ignore[arg-type]
        updated_at=pref.updated_at,
    )


def _best_of_each_kind_first(feed: list[AlertInboxItem], per_kind: int = 5) -> list[AlertInboxItem]:
    """A burst of one kind of alert must not push running out and rising demand out of the short bell list."""
    seen: dict[str, int] = {}
    lead: list[AlertInboxItem] = []
    rest: list[AlertInboxItem] = []
    for item in feed:
        kind = item.rule_code if item.rule_code in ("STOCKOUT_IMMINENT", "HIGH_DEMAND_SURGE") else "OTHER"
        seen[kind] = seen.get(kind, 0) + 1
        (lead if seen[kind] <= per_kind else rest).append(item)
    return lead + rest


def get_inbox_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    limit: int = 8,
) -> AlertInboxSummaryResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    req_loc = _validate_requested_location_filter(
        session,
        source_namespace=ns,
        location_id=location_id,
        scope=scope,
    )
    rules = _ensure_bootstrapped_if_empty(session, settings=settings, source_namespace=ns)
    rule_name_map = {r.rule_code: r.name_vi for r in rules}
    user_map = _build_user_lookup(session)
    now = _utc_now()
    today = vietnam_date(now)

    all_events = session.scalars(
        select(AlertEvent)
        .where(AlertEvent.source_namespace == ns)
        .order_by(AlertEvent.last_seen_at.desc(), AlertEvent.id.desc())
        .limit(200)
    ).all()
    visible_events = [
        ev
        for ev in all_events
        if _is_alert_visible_to_user(
            ev,
            current_user=current_user,
            scope=scope,
            requested_location_id=req_loc,
        )
    ]

    event_ids = [int(ev.id) for ev in visible_events]
    state_map: dict[int, AlertUserState] = {}
    task_counts_map: dict[int, tuple[int, int]] = {}
    if event_ids:
        state_rows = session.scalars(
            select(AlertUserState).where(
                AlertUserState.user_id == current_user.id,
                AlertUserState.alert_event_id.in_(event_ids),
            )
        ).all()
        state_map = {int(s.alert_event_id): s for s in state_rows}

        linked_tasks = session.scalars(
            select(AlertOperationalTask).where(
                AlertOperationalTask.source_namespace == ns,
                AlertOperationalTask.alert_event_id.in_(event_ids),
            )
        ).all()
        for t in linked_tasks:
            if t.alert_event_id is None or not _is_task_visible_to_user(t, scope=scope, requested_location_id=req_loc):
                continue
            eid = int(t.alert_event_id)
            tot, opn = task_counts_map.get(eid, (0, 0))
            task_counts_map[eid] = (tot + 1, opn + (1 if t.status != "RESOLVED" else 0))

    inbox_items = [
        _alert_to_item(
            ev,
            rule_name_map=rule_name_map,
            user_state=state_map.get(int(ev.id)),
            user_map=user_map,
            task_counts=task_counts_map.get(int(ev.id), (0, 0)),
            now=now,
        )
        for ev in visible_events
    ]

    unread_items = [
        item
        for item in inbox_items
        if item.lifecycle_status != "RESOLVED" and (not item.is_read) and (not item.is_snoozed)
    ]
    unread_count = len(unread_items)
    unread_critical_count = sum(1 for item in unread_items if item.severity == "CRITICAL")
    unread_warning_count = sum(1 for item in unread_items if item.severity == "WARNING")
    unread_info_count = sum(1 for item in unread_items if item.severity == "INFO")
    active_open_count = sum(
        1 for item in inbox_items if item.lifecycle_status == "OPEN" and not item.is_snoozed
    )
    ack_count = sum(1 for item in inbox_items if item.lifecycle_status == "ACKNOWLEDGED")
    unresolved_count = sum(
        1 for item in inbox_items if item.lifecycle_status != "RESOLVED" and not item.is_snoozed
    )
    read_but_unresolved_count = sum(
        1
        for item in inbox_items
        if item.lifecycle_status != "RESOLVED" and item.is_read and not item.is_snoozed
    )
    snoozed_count = sum(1 for item in inbox_items if item.is_snoozed)

    # Pulse candidates: unread alerts that are still OPEN (unacknowledged) and severity WARNING/CRITICAL.
    # Once read OR acknowledged, the item leaves pulse_candidates so red pulse stops cleanly while
    # unresolved_count preserves operational status.
    pulse_candidates = [
        item
        for item in unread_items
        if item.lifecycle_status == "OPEN" and item.severity in ("CRITICAL", "WARNING")
    ]
    pulse_candidates.sort(
        key=lambda x: (-SEVERITY_RANK.get(x.severity, 1), -x.last_seen_at.timestamp())
    )
    latest_pulse = pulse_candidates[0] if pulse_candidates else None
    highest_unread_severity: AlertSeverity | None = (
        latest_pulse.severity
        if latest_pulse is not None
        else ("INFO" if unread_info_count > 0 else None)
    )

    # Sort active non-snoozed unread/high-severity first for the header bell feed
    active_feed = [
        item for item in inbox_items if item.lifecycle_status != "RESOLVED" and not item.is_snoozed
    ]
    active_feed.sort(
        key=lambda x: (
            0 if not x.is_read else 1,
            -SEVERITY_RANK.get(x.severity, 1),
            -x.last_seen_at.timestamp(),
        )
    )
    active_feed = _best_of_each_kind_first(active_feed)

    all_tasks = session.scalars(
        select(AlertOperationalTask).where(AlertOperationalTask.source_namespace == ns)
    ).all()
    visible_tasks = [
        t for t in all_tasks if _is_task_visible_to_user(t, scope=scope, requested_location_id=req_loc)
    ]
    assigned_open_count = sum(
        1
        for t in visible_tasks
        if t.status != "RESOLVED" and t.assignee_user_id == current_user.id
    )
    overdue_tasks_count = sum(
        1
        for t in visible_tasks
        if t.status != "RESOLVED" and t.due_date is not None and t.due_date < today
    )

    return AlertInboxSummaryResponse(
        source_namespace=ns,
        data_classification=profile.data_classification,
        unread_count=unread_count,
        unread_critical_count=unread_critical_count,
        unread_warning_count=unread_warning_count,
        unread_info_count=unread_info_count,
        active_open_count=active_open_count,
        acknowledged_count=ack_count,
        unresolved_count=unresolved_count,
        read_but_unresolved_count=read_but_unresolved_count,
        snoozed_count=snoozed_count,
        assigned_open_tasks_count=assigned_open_count,
        overdue_tasks_count=overdue_tasks_count,
        highest_unread_severity=highest_unread_severity,
        latest_unread_alert_id=latest_pulse.alert_id if latest_pulse else None,
        latest_unread_alert_at=latest_pulse.last_seen_at if latest_pulse else None,
        items=active_feed[: max(1, min(25, limit))],
        generated_at=now,
    )


def get_navigation_notification_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> NavigationNotificationSummaryResponse:
    """Compute a single lightweight, RBAC + branch-scoped summary of all real notification counters."""
    from app.modules.commerce.models import (
        CommerceOrder,
        CommerceProductMedia,
        CommerceProductProfile,
    )
    from app.modules.commerce.order_money import count_money_reviews
    from app.modules.cskh.models import CskhConversation, CskhRealtimeEvent
    from app.modules.messaging.directives import unconfirmed_directives
    from app.modules.messaging.models import MsgConversation, MsgParticipant, MsgRealtimeEvent
    from app.modules.organization.branch_ops_models import (
        BranchDailyClosing,
        BranchOperationalRequest,
    )
    from app.modules.recommendations.models import DecisionProposal

    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    perms = set(current_user.permissions or ())
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    now = _utc_now()
    today = vietnam_date(now)

    # 1. Alerts (read-only lightweight scan — never triggers heavy evaluation scans during badge polls)
    can_view_alerts = bool(current_user.is_admin or "alerts:view" in perms)
    alerts_counts = NavigationAlertsCounts(can_view=can_view_alerts)
    if can_view_alerts:
        active_events = session.scalars(
            select(AlertEvent)
            .where(
                AlertEvent.source_namespace == ns,
                AlertEvent.lifecycle_status != "RESOLVED",
            )
            .order_by(AlertEvent.last_seen_at.desc(), AlertEvent.id.desc())
            .limit(200)
        ).all()
        visible_events = [
            ev
            for ev in active_events
            if _is_alert_visible_to_user(
                ev,
                current_user=current_user,
                scope=scope,
                requested_location_id=None,
            )
        ]
        event_ids = [int(ev.id) for ev in visible_events]
        state_map: dict[int, AlertUserState] = {}
        if event_ids:
            for st in session.scalars(
                select(AlertUserState).where(
                    AlertUserState.user_id == current_user.id,
                    AlertUserState.alert_event_id.in_(event_ids),
                )
            ).all():
                state_map[int(st.alert_event_id)] = st

        unread_cnt = 0
        unread_crit = 0
        unread_warn = 0
        unread_info = 0
        open_cnt = 0
        ack_cnt = 0
        unresolved_cnt = 0
        read_unresolved_cnt = 0
        pulse_best: AlertEvent | None = None
        stockout_cnt = 0
        surge_cnt = 0

        for ev in visible_events:
            st = state_map.get(int(ev.id))
            is_read = bool(st.is_read) if st is not None else False
            is_snoozed = False
            if st is not None and st.snoozed_until is not None:
                su = st.snoozed_until
                if su.tzinfo is None:
                    su = su.replace(tzinfo=timezone.utc)
                is_snoozed = su > now
            if ev.lifecycle_status == "ACKNOWLEDGED":
                ack_cnt += 1
            if is_snoozed:
                continue
            unresolved_cnt += 1
            if ev.lifecycle_status == "OPEN":
                open_cnt += 1
                stockout_cnt += ev.rule_code == "STOCKOUT_IMMINENT"
                surge_cnt += ev.rule_code == "HIGH_DEMAND_SURGE"
            if is_read:
                read_unresolved_cnt += 1
            else:
                unread_cnt += 1
                if ev.severity == "CRITICAL":
                    unread_crit += 1
                elif ev.severity == "WARNING":
                    unread_warn += 1
                else:
                    unread_info += 1
                if ev.lifecycle_status == "OPEN" and ev.severity in ("CRITICAL", "WARNING"):
                    if pulse_best is None:
                        pulse_best = ev
                    else:
                        best_key = (
                            SEVERITY_RANK.get(pulse_best.severity, 1),
                            pulse_best.last_seen_at.timestamp(),
                        )
                        cur_key = (
                            SEVERITY_RANK.get(ev.severity, 1),
                            ev.last_seen_at.timestamp(),
                        )
                        if cur_key > best_key:
                            pulse_best = ev

        open_tasks = session.scalars(
            select(AlertOperationalTask)
            .where(
                AlertOperationalTask.source_namespace == ns,
                AlertOperationalTask.status != "RESOLVED",
            )
            .limit(200)
        ).all()
        visible_tasks = [
            t for t in open_tasks if _is_task_visible_to_user(t, scope=scope, requested_location_id=None)
        ]
        assigned_open_tasks = sum(
            1 for t in visible_tasks if t.assignee_user_id == current_user.id
        )
        overdue_tasks = sum(
            1 for t in visible_tasks if t.due_date is not None and t.due_date < today
        )

        highest_sev: AlertSeverity | None = (
            pulse_best.severity  # type: ignore[assignment]
            if pulse_best is not None
            else ("INFO" if unread_info > 0 else None)
        )
        alerts_counts = NavigationAlertsCounts(
            can_view=True,
            unread_count=unread_cnt,
            unread_critical_count=unread_crit,
            unread_warning_count=unread_warn,
            unread_info_count=unread_info,
            active_open_count=open_cnt,
            acknowledged_count=ack_cnt,
            unresolved_count=unresolved_cnt,
            read_but_unresolved_count=read_unresolved_cnt,
            assigned_open_tasks_count=assigned_open_tasks,
            overdue_tasks_count=overdue_tasks,
            highest_unread_severity=highest_sev,
            latest_unread_alert_id=pulse_best.public_id if pulse_best else None,
            latest_unread_alert_at=pulse_best.last_seen_at if pulse_best else None,
            stockout_open_count=stockout_cnt,
            surge_open_count=surge_cnt,
        )

    # 2. Internal Messaging (single indexed SQL aggregate; own messages excluded via last_read_seq)
    can_use_messages = bool(current_user.is_admin or "messages:use" in perms)
    messages_counts = NavigationMessagesCounts(can_use=can_use_messages)
    if can_use_messages:
        eff_floor = case(
            (MsgParticipant.visible_from_seq > MsgParticipant.last_read_seq, MsgParticipant.visible_from_seq),
            else_=MsgParticipant.last_read_seq,
        )
        row_unread = case(
            (MsgConversation.last_seq > eff_floor, MsgConversation.last_seq - eff_floor),
            else_=0,
        )
        msg_agg = session.execute(
            select(
                func.coalesce(func.sum(row_unread), 0),
                func.coalesce(func.sum(case((MsgConversation.last_seq > eff_floor, 1), else_=0)), 0),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    MsgConversation.conversation_type == "ANNOUNCEMENT",
                                    MsgParticipant.member_role == "READ_ONLY",
                                    MsgConversation.last_seq > 0,
                                    MsgParticipant.announcement_ack_seq < MsgConversation.last_seq,
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            )
            .select_from(MsgParticipant)
            .join(MsgConversation, MsgConversation.id == MsgParticipant.conversation_id)
            .where(
                MsgParticipant.user_id == current_user.id,
                MsgParticipant.is_active.is_(True),
                MsgConversation.source_namespace == ns,
                MsgConversation.is_archived.is_(False),
                MsgConversation.channel_key.is_(None),
            )
        ).first()
        latest_msg_ev = int(
            session.scalar(
                select(func.coalesce(func.max(MsgRealtimeEvent.id), 0)).where(
                    MsgRealtimeEvent.source_namespace == ns
                )
            )
            or 0
        )
        messages_counts = NavigationMessagesCounts(
            can_use=True,
            unread_messages_count=int(msg_agg[0] or 0) if msg_agg else 0,
            unread_conversations_count=int(msg_agg[1] or 0) if msg_agg else 0,
            unacked_announcements_count=int(msg_agg[2] or 0) if msg_agg else 0,
            latest_event_id=latest_msg_ev,
        )

    # Directives have their own count: a store confirms each one, reading the chat does not
    policies_counts = NavigationPoliciesCounts()
    if can_use_messages and "decisions:acknowledge" in perms:
        unconfirmed, newest = unconfirmed_directives(session, ns=ns, current_user=current_user, scope=scope)
        policies_counts = NavigationPoliciesCounts(
            can_view=True,
            unconfirmed_count=unconfirmed,
            newest=[
                NavigationPolicyItem(
                    directive_id=d.public_id,
                    title=d.title,
                    priority=d.priority,  # type: ignore[arg-type]
                    issued_at=d.issued_at,
                )
                for d in newest
            ],
        )

    # 3. Decision Proposals awaiting approval (strictly separated from alerts unread_count)
    can_view_decisions = bool(current_user.is_admin or "decisions:view" in perms)
    can_approve_decisions = bool(current_user.is_admin or "decisions:approve" in perms)
    decisions_counts = NavigationDecisionsCounts(
        can_view=can_view_decisions,
        can_approve=can_approve_decisions,
    )
    if can_view_decisions:
        prop_stmt = select(func.count(DecisionProposal.id)).where(
            DecisionProposal.source_namespace == ns,
            DecisionProposal.status == "PENDING_APPROVAL",
        )
        if scope.enforced and not scope.has_all_access:
            allowed_pubs = list(scope.allowed_location_public_ids)
            if allowed_pubs:
                prop_stmt = prop_stmt.where(
                    or_(
                        DecisionProposal.location_public_id.is_(None),
                        DecisionProposal.location_public_id.in_(allowed_pubs),
                    )
                )
            else:
                prop_stmt = prop_stmt.where(DecisionProposal.location_public_id.is_(None))
        from app.modules.recommendations.policy_board import visible_plans
        from app.modules.replenishment.models import ReplenishmentPlan

        decisions_counts = NavigationDecisionsCounts(
            can_view=True,
            can_approve=can_approve_decisions,
            pending_proposals_count=int(session.scalar(prop_stmt) or 0),
            pending_plans_count=int(
                session.scalar(
                    select(func.count(ReplenishmentPlan.id)).where(
                        ReplenishmentPlan.id.in_(visible_plans(ns, scope)),
                        ReplenishmentPlan.status == "PENDING_APPROVAL",
                    )
                )
                or 0
            ),
        )

    # 4. Branch Ops (daily closings awaiting review / discrepancy follow-up + operational requests)
    can_review_closings = bool(current_user.is_admin or "branch_closing:review" in perms)
    can_submit_closings = bool("branch_closing:submit" in perms)
    can_approve_requests = bool(current_user.is_admin or "branch_requests:approve" in perms)
    can_view_branch_ops = bool(
        can_review_closings
        or can_submit_closings
        or can_approve_requests
        or "branch_requests:create" in perms
    )
    branch_ops_counts = NavigationBranchOpsCounts(
        can_view=can_view_branch_ops,
        can_review_closings=can_review_closings,
        can_approve_requests=can_approve_requests,
    )
    if can_view_branch_ops:
        pending_closings = 0
        discrepancy_closings = 0
        pending_requests = 0
        allowed_loc_ids = list(scope.allowed_location_ids)

        if can_review_closings or can_submit_closings:
            if not (scope.enforced and not scope.has_all_access and not allowed_loc_ids):
                base_cl = select(func.count(BranchDailyClosing.id)).where(
                    BranchDailyClosing.source_namespace == ns
                )
                if scope.enforced and not scope.has_all_access:
                    base_cl = base_cl.where(BranchDailyClosing.location_id.in_(allowed_loc_ids))
                if can_review_closings:
                    pending_closings = int(
                        session.scalar(base_cl.where(BranchDailyClosing.status == "SUBMITTED")) or 0
                    )
                discrepancy_closings = int(
                    session.scalar(base_cl.where(BranchDailyClosing.status == "DISCREPANCY_FLAGGED"))
                    or 0
                )
                if not can_review_closings and can_submit_closings:
                    # Branch managers need to explain/resubmit discrepancy-flagged closings of their branch.
                    pending_closings = discrepancy_closings

        if can_approve_requests:
            if not (scope.enforced and not scope.has_all_access and not allowed_loc_ids):
                req_stmt = select(func.count(BranchOperationalRequest.id)).where(
                    BranchOperationalRequest.source_namespace == ns,
                    BranchOperationalRequest.status == "PENDING_APPROVAL",
                )
                if scope.enforced and not scope.has_all_access:
                    req_stmt = req_stmt.where(BranchOperationalRequest.location_id.in_(allowed_loc_ids))
                pending_requests = int(session.scalar(req_stmt) or 0)

        branch_ops_counts = NavigationBranchOpsCounts(
            can_view=True,
            can_review_closings=can_review_closings,
            can_approve_requests=can_approve_requests,
            pending_closings_count=pending_closings,
            discrepancy_closings_count=discrepancy_closings,
            pending_requests_count=pending_requests,
            total_pending_count=pending_closings + pending_requests,
        )

    # 5. Website Admin / CSKH / Commerce Payments / Orders (strictly branch-scoped!)
    can_view_web_admin = bool(current_user.is_admin or "website_admin:view" in perms)
    can_cskh = bool(current_user.is_admin or "cskh:use" in perms)
    can_cskh_all = bool(
        (current_user.is_admin or "cskh:manage_all" in perms)
        and getattr(current_user, "location_access_mode", "ALL_LOCATIONS") == "ALL_LOCATIONS"
    )
    can_reconcile = bool(current_user.is_admin or "commerce_payments:reconcile" in perms)
    can_fulfill = bool(current_user.is_admin or "commerce_orders:fulfill" in perms)
    can_manage_chain = bool(current_user.is_admin or "website_admin:manage_chain" in perms)

    web_admin_counts = NavigationWebsiteAdminCounts(
        can_view=can_view_web_admin,
        can_cskh=can_cskh,
        can_reconcile=can_reconcile,
        can_fulfill=can_fulfill,
    )
    if can_view_web_admin or can_cskh:
        cskh_unread_msgs = 0
        cskh_unread_tickets = 0
        latest_cskh_ev = 0
        pending_transfers = 0
        pending_orders = 0
        missing_img_pub = 0
        allowed_loc_ids = list(scope.allowed_location_ids)

        if can_cskh:
            if can_cskh_all or allowed_loc_ids:
                cskh_stmt = select(
                    func.coalesce(func.sum(CskhConversation.staff_unread_count), 0),
                    func.coalesce(
                        func.sum(case((CskhConversation.staff_unread_count > 0, 1), else_=0)), 0
                    ),
                ).where(CskhConversation.source_namespace == ns)
                if not can_cskh_all:
                    cskh_stmt = cskh_stmt.where(CskhConversation.location_id.in_(allowed_loc_ids))
                cskh_agg = session.execute(cskh_stmt).first()
                if cskh_agg:
                    cskh_unread_msgs = int(cskh_agg[0] or 0)
                    cskh_unread_tickets = int(cskh_agg[1] or 0)
            latest_cskh_ev = int(
                session.scalar(
                    select(func.coalesce(func.max(CskhRealtimeEvent.id), 0)).where(
                        CskhRealtimeEvent.source_namespace == ns
                    )
                )
                or 0
            )

        if can_view_web_admin and can_reconcile:
            if not (scope.enforced and not scope.has_all_access and not allowed_loc_ids):
                pending_transfers = count_money_reviews(
                    session,
                    source_namespace=ns,
                    location_ids=allowed_loc_ids if scope.enforced and not scope.has_all_access else None,
                )

        if can_fulfill or "commerce_orders:view" in current_user.permissions:
            if not (scope.enforced and not scope.has_all_access and not allowed_loc_ids):
                ord_stmt = select(func.count(CommerceOrder.id)).where(
                    CommerceOrder.source_namespace == ns,
                    or_(
                        and_(
                            CommerceOrder.order_status == "CONFIRMED",
                            CommerceOrder.fulfillment_status.in_(
                                (
                                    "AWAITING_CONFIRMATION",
                                    "PENDING",
                                    "PREPARING",
                                    "PICKUP_OVERDUE",
                                    "WAITING_STOCK_TRANSFER",
                                )
                            ),
                        ),
                        CommerceOrder.order_status == "EXCEPTION_REVIEW",
                    ),
                )
                if scope.enforced and not scope.has_all_access:
                    ord_stmt = ord_stmt.where(
                        CommerceOrder.fulfilling_location_id.in_(allowed_loc_ids)
                    )
                pending_orders = int(session.scalar(ord_stmt) or 0)

        if can_view_web_admin and can_manage_chain:
            has_media_subq = (
                select(CommerceProductMedia.product_id)
                .where(CommerceProductMedia.source_namespace == ns)
                .distinct()
            )
            missing_img_pub = int(
                session.scalar(
                    select(func.count(CommerceProductProfile.id))
                    .join(Product, Product.id == CommerceProductProfile.product_id)
                    .where(
                        CommerceProductProfile.source_namespace == ns,
                        Product.source_namespace == ns,
                        Product.status == "ACTIVE",
                        CommerceProductProfile.is_published_online.is_(True),
                        ~Product.id.in_(has_media_subq),
                    )
                )
                or 0
            )

        web_admin_counts = NavigationWebsiteAdminCounts(
            can_view=can_view_web_admin,
            can_cskh=can_cskh,
            can_reconcile=can_reconcile,
            can_fulfill=can_fulfill,
            cskh_unread_messages_count=cskh_unread_msgs,
            cskh_unread_tickets_count=cskh_unread_tickets,
            pending_bank_transfers_count=pending_transfers,
            pending_orders_count=pending_orders,
            missing_image_published_count=missing_img_pub,
            total_actionable_count=cskh_unread_msgs + pending_transfers + pending_orders,
            latest_cskh_event_id=latest_cskh_ev,
        )

    return NavigationNotificationSummaryResponse(
        user_id=current_user.id,
        source_namespace=ns,
        alerts=alerts_counts,
        messages=messages_counts,
        policies=policies_counts,
        decisions=decisions_counts,
        branch_ops=branch_ops_counts,
        website_admin=web_admin_counts,
        generated_at=now,
    )


def _list_assignable_users(
    session: Session,
    *,
    source_namespace: str,
    scope: UserLocationScope,
) -> list[AssignableUserOption]:
    users = session.scalars(
        select(AuthUser)
        .where(AuthUser.is_active.is_(True))
        .order_by(AuthUser.display_name.asc(), AuthUser.id.asc())
    ).all()
    if not scope.enforced or scope.has_all_access:
        return [
            AssignableUserOption(
                user_id=int(u.id),
                username=u.username,
                display_name=u.display_name,
                role=u.role,  # type: ignore[arg-type]
                location_access_mode=u.location_access_mode,  # type: ignore[arg-type]
            )
            for u in users
            if u.role in ("admin", "manager", "analyst")
        ]

    allowed_loc_ids = set(scope.allowed_location_ids)
    member_user_ids = set(
        session.scalars(
            select(UserLocationMembership.user_id).where(
                UserLocationMembership.source_namespace == source_namespace,
                UserLocationMembership.is_active.is_(True),
                UserLocationMembership.location_id.in_(list(allowed_loc_ids)),
            )
        ).all()
    ) if allowed_loc_ids else set()

    result: list[AssignableUserOption] = []
    for u in users:
        if u.role not in ("admin", "manager", "analyst"):
            continue
        if u.is_admin or u.location_access_mode == "ALL_LOCATIONS" or int(u.id) in member_user_ids:
            result.append(
                AssignableUserOption(
                    user_id=int(u.id),
                    username=u.username,
                    display_name=u.display_name,
                    role=u.role,  # type: ignore[arg-type]
                    location_access_mode=u.location_access_mode,  # type: ignore[arg-type]
                )
            )
    return result


def get_alerts_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    severity: AlertSeverity | None = None,
    lifecycle_status: AlertLifecycleStatus | None = None,
    source_domain: str | None = None,
    inbox_filter: str | None = None,
    task_status: OperationalTaskStatus | None = None,
    assignee_filter: str | None = None,
) -> AlertsWorkspaceResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    req_loc = _validate_requested_location_filter(
        session,
        source_namespace=ns,
        location_id=location_id,
        scope=scope,
    )
    rules = _ensure_bootstrapped_if_empty(session, settings=settings, source_namespace=ns)
    rule_name_map = {r.rule_code: r.name_vi for r in rules}
    user_map = _build_user_lookup(session)
    now = _utc_now()
    today = vietnam_date(now)

    all_events = session.scalars(
        select(AlertEvent)
        .where(AlertEvent.source_namespace == ns)
        .order_by(AlertEvent.last_seen_at.desc(), AlertEvent.id.desc())
        .limit(200)
    ).all()
    visible_events = [
        ev
        for ev in all_events
        if _is_alert_visible_to_user(
            ev,
            current_user=current_user,
            scope=scope,
            requested_location_id=req_loc,
        )
    ]

    event_ids = [int(ev.id) for ev in visible_events]
    state_map: dict[int, AlertUserState] = {}
    if event_ids:
        for st in session.scalars(
            select(AlertUserState).where(
                AlertUserState.user_id == current_user.id,
                AlertUserState.alert_event_id.in_(event_ids),
            )
        ).all():
            state_map[int(st.alert_event_id)] = st

    all_tasks = session.scalars(
        select(AlertOperationalTask)
        .where(AlertOperationalTask.source_namespace == ns)
        .order_by(AlertOperationalTask.updated_at.desc(), AlertOperationalTask.id.desc())
        .limit(200)
    ).all()
    visible_tasks = [
        t for t in all_tasks if _is_task_visible_to_user(t, scope=scope, requested_location_id=req_loc)
    ]

    task_counts_map: dict[int, tuple[int, int]] = {}
    for t in visible_tasks:
        if t.alert_event_id is not None:
            eid = int(t.alert_event_id)
            tot, opn = task_counts_map.get(eid, (0, 0))
            task_counts_map[eid] = (tot + 1, opn + (1 if t.status != "RESOLVED" else 0))

    all_inbox_items = [
        _alert_to_item(
            ev,
            rule_name_map=rule_name_map,
            user_state=state_map.get(int(ev.id)),
            user_map=user_map,
            task_counts=task_counts_map.get(int(ev.id), (0, 0)),
            now=now,
        )
        for ev in visible_events
    ]

    counts = AlertsWorkspaceCounts(
        unread_count=sum(
            1
            for item in all_inbox_items
            if item.lifecycle_status != "RESOLVED" and (not item.is_read) and (not item.is_snoozed)
        ),
        open_alerts_count=sum(
            1 for item in all_inbox_items if item.lifecycle_status == "OPEN" and not item.is_snoozed
        ),
        acknowledged_alerts_count=sum(
            1 for item in all_inbox_items if item.lifecycle_status == "ACKNOWLEDGED"
        ),
        resolved_alerts_count=sum(
            1 for item in all_inbox_items if item.lifecycle_status == "RESOLVED"
        ),
        snoozed_alerts_count=sum(1 for item in all_inbox_items if item.is_snoozed),
        open_tasks_count=sum(1 for t in visible_tasks if t.status == "OPEN"),
        in_progress_tasks_count=sum(1 for t in visible_tasks if t.status == "IN_PROGRESS"),
        resolved_tasks_count=sum(1 for t in visible_tasks if t.status == "RESOLVED"),
        overdue_tasks_count=sum(
            1
            for t in visible_tasks
            if t.status != "RESOLVED" and t.due_date is not None and t.due_date < today
        ),
        assigned_to_me_open_count=sum(
            1
            for t in visible_tasks
            if t.status != "RESOLVED" and t.assignee_user_id == current_user.id
        ),
    )

    filtered_alerts = all_inbox_items
    if severity:
        filtered_alerts = [a for a in filtered_alerts if a.severity == severity]
    if lifecycle_status:
        filtered_alerts = [a for a in filtered_alerts if a.lifecycle_status == lifecycle_status]
    if source_domain and source_domain.strip():
        dom = source_domain.strip().upper()
        filtered_alerts = [a for a in filtered_alerts if a.source_domain == dom]
    if inbox_filter == "UNREAD":
        filtered_alerts = [
            a for a in filtered_alerts if not a.is_read and not a.is_snoozed and a.lifecycle_status != "RESOLVED"
        ]
    elif inbox_filter == "SNOOZED":
        filtered_alerts = [a for a in filtered_alerts if a.is_snoozed]
    elif inbox_filter == "ACTIVE":
        filtered_alerts = [
            a for a in filtered_alerts if a.lifecycle_status != "RESOLVED" and not a.is_snoozed
        ]

    filtered_alerts.sort(
        key=lambda x: (
            1 if x.lifecycle_status == "RESOLVED" else 0,
            1 if x.is_snoozed else 0,
            -SEVERITY_RANK.get(x.severity, 1),
            -x.last_seen_at.timestamp(),
        )
    )

    alert_by_pk = {int(ev.id): ev for ev in all_events}
    task_ids = [int(t.id) for t in visible_tasks]
    events_by_task: dict[int, list[AlertOperationalTaskEvent]] = {}
    if task_ids:
        for tev in session.scalars(
            select(AlertOperationalTaskEvent)
            .where(AlertOperationalTaskEvent.task_id.in_(task_ids))
            .order_by(AlertOperationalTaskEvent.created_at.asc(), AlertOperationalTaskEvent.id.asc())
        ).all():
            events_by_task.setdefault(int(tev.task_id), []).append(tev)

    task_items = [
        _task_to_item(
            t,
            alert_map=alert_by_pk,
            events_by_task=events_by_task,
            user_map=user_map,
            today=today,
        )
        for t in visible_tasks
    ]
    hide_cost(current_user, task_items)
    if task_status:
        task_items = [t for t in task_items if t.status == task_status]
    if assignee_filter == "MINE":
        task_items = [t for t in task_items if t.assignee_user_id == current_user.id]
    elif assignee_filter == "UNASSIGNED":
        task_items = [t for t in task_items if t.assignee_user_id is None]

    task_items.sort(
        key=lambda t: (
            1 if t.status == "RESOLVED" else 0,
            0 if t.is_overdue else 1,
            TASK_PRIORITY_RANK.get(t.priority, 2),
            t.due_date.isoformat() if t.due_date else "9999-12-31",
            -t.updated_at.timestamp(),
        )
    )

    rule_items = [
        AlertRuleConfigItem(
            rule_id=r.public_id,
            rule_code=r.rule_code,
            name_vi=r.name_vi,
            description_vi=r.description_vi,
            source_domain=r.source_domain,
            source_domain_label_vi=SOURCE_DOMAIN_LABELS_VI.get(r.source_domain, r.source_domain),
            required_permission=r.required_permission,
            capability_status=r.capability_status,  # type: ignore[arg-type]
            unavailable_reason_vi=r.unavailable_reason_vi,
            is_enabled=bool(r.is_enabled),
            severity=r.severity,  # type: ignore[arg-type]
            severity_label_vi=SEVERITY_LABELS_VI.get(r.severity, r.severity),
            threshold_value=r.threshold_value,
            threshold_unit_label_vi=r.threshold_unit_label_vi,
            dedupe_window_hours=int(r.dedupe_window_hours),
            cooldown_minutes=int(r.cooldown_minutes),
            updated_by_username=(
                user_map[int(r.updated_by_user_id)].username
                if r.updated_by_user_id and int(r.updated_by_user_id) in user_map
                else None
            ),
            updated_at=r.updated_at,
        )
        for r in rules
        if r.required_permission in current_user.permissions or "alerts:manage" in current_user.permissions
    ]

    pref = _get_or_create_channel_pref(session, source_namespace=ns, user_id=current_user.id)
    session.commit()
    log_rows = session.execute(
        select(AlertChannelDeliveryLog, AlertEvent.public_id)
        .outerjoin(AlertEvent, AlertChannelDeliveryLog.alert_event_id == AlertEvent.id)
        .where(
            AlertChannelDeliveryLog.source_namespace == ns,
            AlertChannelDeliveryLog.user_id == current_user.id,
        )
        .order_by(AlertChannelDeliveryLog.created_at.desc(), AlertChannelDeliveryLog.id.desc())
        .limit(20)
    ).all()
    delivery_logs = [
        AlertChannelDeliveryLogItem(
            delivery_id=lrow.public_id,
            alert_id=str(apub) if apub else None,
            channel=lrow.channel,  # type: ignore[arg-type]
            channel_label_vi=CHANNEL_LABELS_VI.get(lrow.channel, lrow.channel),
            delivery_status=lrow.delivery_status,  # type: ignore[arg-type]
            delivery_status_label_vi=DELIVERY_STATUS_LABELS_VI.get(
                lrow.delivery_status, lrow.delivery_status
            ),
            recipient_redacted=lrow.recipient_redacted,
            reason_code=lrow.reason_code,
            reason_vi=lrow.reason_vi,
            created_at=lrow.created_at,
        )
        for lrow, apub in log_rows
    ]

    return AlertsWorkspaceResponse(
        source_namespace=ns,
        data_classification=profile.data_classification,
        counts=counts,
        alerts=filtered_alerts,
        tasks=task_items,
        rules=rule_items,
        assignable_users=_list_assignable_users(session, source_namespace=ns, scope=scope),
        channel_preferences=_pref_to_public(pref),
        channel_readiness=_build_channel_readiness(settings),
        delivery_logs=delivery_logs,
        generated_at=now,
    )


def list_operational_tasks(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    status_filter: OperationalTaskStatus | None = None,
    limit: int = 20,
) -> OperationalTaskListResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    req_loc = _validate_requested_location_filter(
        session,
        source_namespace=ns,
        location_id=location_id,
        scope=scope,
    )
    today = vietnam_date(_utc_now())
    user_map = _build_user_lookup(session)

    all_tasks = session.scalars(
        select(AlertOperationalTask)
        .where(AlertOperationalTask.source_namespace == ns)
        .order_by(AlertOperationalTask.updated_at.desc(), AlertOperationalTask.id.desc())
        .limit(200)
    ).all()
    visible_tasks = [
        t for t in all_tasks if _is_task_visible_to_user(t, scope=scope, requested_location_id=req_loc)
    ]

    open_cnt = sum(1 for t in visible_tasks if t.status == "OPEN")
    prog_cnt = sum(1 for t in visible_tasks if t.status == "IN_PROGRESS")
    res_cnt = sum(1 for t in visible_tasks if t.status == "RESOLVED")
    overdue_cnt = sum(
        1 for t in visible_tasks if t.status != "RESOLVED" and t.due_date is not None and t.due_date < today
    )

    alert_ids = [int(t.alert_event_id) for t in visible_tasks if t.alert_event_id is not None]
    alert_map: dict[int, AlertEvent] = {}
    if alert_ids:
        for arow in session.scalars(select(AlertEvent).where(AlertEvent.id.in_(alert_ids))).all():
            alert_map[int(arow.id)] = arow

    task_ids = [int(t.id) for t in visible_tasks]
    events_by_task: dict[int, list[AlertOperationalTaskEvent]] = {}
    if task_ids:
        for tev in session.scalars(
            select(AlertOperationalTaskEvent)
            .where(AlertOperationalTaskEvent.task_id.in_(task_ids))
            .order_by(AlertOperationalTaskEvent.created_at.asc(), AlertOperationalTaskEvent.id.asc())
        ).all():
            events_by_task.setdefault(int(tev.task_id), []).append(tev)

    items = [
        _task_to_item(
            t,
            alert_map=alert_map,
            events_by_task=events_by_task,
            user_map=user_map,
            today=today,
        )
        for t in visible_tasks
        if (status_filter is None or t.status == status_filter)
    ]
    hide_cost(current_user, items)
    items.sort(
        key=lambda t: (
            1 if t.status == "RESOLVED" else 0,
            0 if t.is_overdue else 1,
            TASK_PRIORITY_RANK.get(t.priority, 2),
            t.due_date.isoformat() if t.due_date else "9999-12-31",
            -t.updated_at.timestamp(),
        )
    )
    return OperationalTaskListResponse(
        source_namespace=ns,
        total_open_count=open_cnt,
        total_in_progress_count=prog_cnt,
        total_resolved_count=res_cnt,
        overdue_count=overdue_cnt,
        items=items[: max(1, min(100, limit))],
    )


def _get_scoped_alert_or_raise(
    session: Session,
    *,
    source_namespace: str,
    alert_public_id: str,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
) -> AlertEvent:
    row = session.scalar(
        select(AlertEvent).where(
            AlertEvent.source_namespace == source_namespace,
            AlertEvent.public_id == alert_public_id.strip(),
        )
    )
    if row is None:
        raise AlertEventNotFoundError()
    _assert_alert_access_or_raise(row, current_user=current_user, scope=scope)
    return row


def _upsert_user_state(
    session: Session,
    *,
    alert_event_id: int,
    user_id: int,
) -> AlertUserState:
    _acquire_namespace_alert_lock(session, f"ustate:{alert_event_id}:{user_id}")
    st = session.scalar(
        select(AlertUserState).where(
            AlertUserState.alert_event_id == alert_event_id,
            AlertUserState.user_id == user_id,
        )
    )
    if st is None:
        st = AlertUserState(
            alert_event_id=alert_event_id,
            user_id=user_id,
            is_read=False,
        )
        session.add(st)
        session.flush()
    return st


def mark_alert_read_state(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    alert_public_id: str,
    payload: MarkAlertReadRequest,
) -> AlertInboxItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    alert = _get_scoped_alert_or_raise(
        session,
        source_namespace=ns,
        alert_public_id=alert_public_id,
        current_user=current_user,
        scope=scope,
    )
    now = _utc_now()
    st = _upsert_user_state(session, alert_event_id=int(alert.id), user_id=current_user.id)
    st.is_read = bool(payload.is_read)
    st.read_at = now if payload.is_read else None
    st.updated_at = now
    session.flush()

    rules = ensure_default_alert_rules(session, source_namespace=ns)
    user_map = _build_user_lookup(session)
    session.commit()
    return _alert_to_item(
        alert,
        rule_name_map={r.rule_code: r.name_vi for r in rules},
        user_state=st,
        user_map=user_map,
        task_counts=(0, 0),
        now=now,
    )


def mark_all_visible_alerts_read(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
) -> MarkAllAlertsReadResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    req_loc = _validate_requested_location_filter(
        session,
        source_namespace=ns,
        location_id=location_id,
        scope=scope,
    )
    now = _utc_now()
    all_events = session.scalars(
        select(AlertEvent).where(
            AlertEvent.source_namespace == ns,
            AlertEvent.lifecycle_status != "RESOLVED",
        )
    ).all()
    visible = [
        ev
        for ev in all_events
        if _is_alert_visible_to_user(
            ev,
            current_user=current_user,
            scope=scope,
            requested_location_id=req_loc,
        )
    ]
    marked = 0
    for ev in visible:
        st = _upsert_user_state(session, alert_event_id=int(ev.id), user_id=current_user.id)
        if not st.is_read:
            st.is_read = True
            st.read_at = now
            st.updated_at = now
            marked += 1
    session.commit()

    summary_after = get_inbox_summary(
        session,
        settings=settings,
        current_user=current_user,
        location_id=req_loc,
        limit=1,
    )
    return MarkAllAlertsReadResponse(
        marked_count=marked,
        unread_count_after=summary_after.unread_count,
    )


def snooze_alert_for_user(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    alert_public_id: str,
    payload: SnoozeAlertRequest,
) -> AlertInboxItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    alert = _get_scoped_alert_or_raise(
        session,
        source_namespace=ns,
        alert_public_id=alert_public_id,
        current_user=current_user,
        scope=scope,
    )
    now = _utc_now()
    st = _upsert_user_state(session, alert_event_id=int(alert.id), user_id=current_user.id)
    if payload.snooze_minutes <= 0:
        st.snoozed_until = None
        st.snooze_reason = None
    else:
        st.snoozed_until = now + timedelta(minutes=int(payload.snooze_minutes))
        st.snooze_reason = payload.reason
    st.updated_at = now
    session.flush()

    rules = ensure_default_alert_rules(session, source_namespace=ns)
    user_map = _build_user_lookup(session)
    session.commit()
    return _alert_to_item(
        alert,
        rule_name_map={r.rule_code: r.name_vi for r in rules},
        user_state=st,
        user_map=user_map,
        task_counts=(0, 0),
        now=now,
    )


def triage_alert_event(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    alert_public_id: str,
    payload: TriageAlertRequest,
) -> AlertInboxItem:
    """Apply operational triage: ACKNOWLEDGE (distinct from RESOLVE!), RESOLVE, or REOPEN."""
    if payload.action in ("RESOLVE", "REOPEN") and "alerts:manage" not in current_user.permissions:
        raise RolePermissionDeniedError(
            "Chỉ Quản trị viên hoặc Quản lý mới được đóng hoàn tất hoặc mở lại cảnh báo vận hành."
        )
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    _acquire_namespace_alert_lock(session, ns)
    alert = _get_scoped_alert_or_raise(
        session,
        source_namespace=ns,
        alert_public_id=alert_public_id,
        current_user=current_user,
        scope=scope,
    )
    now = _utc_now()

    if payload.action == "ACKNOWLEDGE":
        if alert.lifecycle_status == "RESOLVED":
            raise AlertStateConflictError(
                "Cảnh báo đã xử lý xong không thể chuyển lùi về tiếp nhận; hãy dùng thao tác mở lại nếu cần."
            )
        # ACKNOWLEDGED is strictly distinct from RESOLVED: alert remains active in inbox!
        alert.lifecycle_status = "ACKNOWLEDGED"
        alert.acknowledged_by_user_id = current_user.id
        alert.acknowledged_at = now
        if payload.note is not None:
            alert.acknowledge_note = payload.note
    elif payload.action == "RESOLVE":
        alert.lifecycle_status = "RESOLVED"
        alert.resolved_by_user_id = current_user.id
        alert.resolved_at = now
        alert.resolution_note = payload.note or "Đã kiểm tra và xử lý hoàn tất."
        if alert.acknowledged_at is None:
            alert.acknowledged_by_user_id = current_user.id
            alert.acknowledged_at = now
    elif payload.action == "REOPEN":
        other_active = session.scalar(
            select(AlertEvent.id).where(
                AlertEvent.source_namespace == ns,
                AlertEvent.dedupe_key == alert.dedupe_key,
                AlertEvent.id != alert.id,
                AlertEvent.lifecycle_status.in_(["OPEN", "ACKNOWLEDGED"]),
            )
        )
        if other_active is not None:
            raise AlertStateConflictError(
                "Đã có một đợt cảnh báo mới hơn đang mở cho cùng nguồn phát sinh này."
            )
        alert.lifecycle_status = "OPEN"
        alert.resolved_by_user_id = None
        alert.resolved_at = None
        if payload.note is not None:
            alert.acknowledge_note = payload.note

    alert.updated_at = now
    st = _upsert_user_state(session, alert_event_id=int(alert.id), user_id=current_user.id)
    st.is_read = True
    st.read_at = st.read_at or now
    st.updated_at = now
    session.flush()

    rules = ensure_default_alert_rules(session, source_namespace=ns)
    user_map = _build_user_lookup(session)
    session.commit()
    return _alert_to_item(
        alert,
        rule_name_map={r.rule_code: r.name_vi for r in rules},
        user_state=st,
        user_map=user_map,
        task_counts=(0, 0),
        now=now,
    )


def _validate_assignee_for_location(
    session: Session,
    *,
    assignee_user_id: int,
    location_row: OrgLocation | None,
) -> AuthUser:
    assignee = session.scalar(
        select(AuthUser).where(
            AuthUser.id == assignee_user_id,
            AuthUser.is_active.is_(True),
        )
    )
    if assignee is None:
        raise AlertValidationError("Không tìm thấy thành viên được phân công hoặc tài khoản đã ngưng hoạt động.")
    if assignee.role == "viewer":
        raise AlertValidationError(
            "Tài khoản chỉ xem báo cáo không thể nhận phân công xử lý công việc vận hành."
        )
    if location_row is not None and not assignee.is_admin and assignee.location_access_mode == "SCOPED":
        has_membership = session.scalar(
            select(UserLocationMembership.id).where(
                UserLocationMembership.user_id == assignee.id,
                UserLocationMembership.location_id == location_row.id,
                UserLocationMembership.is_active.is_(True),
            )
        )
        if has_membership is None:
            raise AlertValidationError(
                "Thành viên được chọn không thuộc danh sách phụ trách chi nhánh của công việc này."
            )
    return assignee


def create_operational_task(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateOperationalTaskRequest,
    commit: bool = True,
) -> OperationalTaskItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    now = _utc_now()

    linked_alert: AlertEvent | None = None
    if payload.alert_id and payload.alert_id.strip():
        linked_alert = _get_scoped_alert_or_raise(
            session,
            source_namespace=ns,
            alert_public_id=payload.alert_id.strip(),
            current_user=current_user,
            scope=scope,
        )

    eff_loc_pub = (
        payload.location_public_id.strip()
        if payload.location_public_id and payload.location_public_id.strip()
        else (linked_alert.location_public_id if linked_alert else None)
    )
    loc_row: OrgLocation | None = None
    if eff_loc_pub:
        loc_row = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == eff_loc_pub,
            )
        )
        if loc_row is None:
            raise AlertValidationError("Chi nhánh gắn với công việc không tồn tại.")
        if scope.enforced and not scope.has_all_access:
            if eff_loc_pub not in set(scope.allowed_location_public_ids):
                raise LocationAccessDeniedError(
                    "Bạn không có quyền tạo công việc cho chi nhánh ngoài phạm vi phụ trách."
                )
    elif scope.enforced and not scope.has_all_access:
        if len(scope.allowed_location_public_ids) == 1:
            eff_loc_pub = scope.allowed_location_public_ids[0]
            loc_row = session.scalar(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.public_id == eff_loc_pub,
                )
            )
        else:
            raise LocationAccessDeniedError(
                "Tài khoản giới hạn theo chi nhánh cần chọn cụ thể đơn vị phụ trách khi tạo việc."
            )

    assignee_row: AuthUser | None = None
    if payload.assignee_user_id is not None:
        assignee_row = _validate_assignee_for_location(
            session,
            assignee_user_id=payload.assignee_user_id,
            location_row=loc_row,
        )

    eff_source_module = (
        payload.source_module.strip().upper()
        if payload.source_module and payload.source_module.strip()
        else (linked_alert.source_domain if linked_alert else "OPERATIONS")
    )
    eff_source_ref = (
        payload.source_ref_id.strip()
        if payload.source_ref_id and payload.source_ref_id.strip()
        else (linked_alert.public_id if linked_alert else None)
    )
    eff_link_path = (
        payload.source_link_path
        if payload.source_link_path
        else (linked_alert.source_link_path if linked_alert else "/alerts")
    )
    eff_link_label = (
        payload.source_link_label_vi.strip()
        if payload.source_link_label_vi and payload.source_link_label_vi.strip()
        else (linked_alert.source_link_label_vi if linked_alert else "Mở trung tâm cảnh báo")
    )

    task = AlertOperationalTask(
        public_id=_gen_id("otask"),
        source_namespace=ns,
        alert_event_id=int(linked_alert.id) if linked_alert else None,
        location_public_id=eff_loc_pub,
        location_name=loc_row.location_name if loc_row else None,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
        status="OPEN",
        source_module=eff_source_module,
        source_ref_id=eff_source_ref,
        source_link_path=eff_link_path,
        source_link_label_vi=eff_link_label,
        assignee_user_id=int(assignee_row.id) if assignee_row else None,
        due_date=payload.due_date,
        created_by_user_id=current_user.id,
        updated_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(task)
    session.flush()

    created_note_parts = [f"Khởi tạo công việc mức {TASK_PRIORITY_LABELS_VI[payload.priority].lower()}."]
    if assignee_row is not None:
        created_note_parts.append(f"Phân công cho {assignee_row.display_name} (@{assignee_row.username}).")
    if payload.due_date is not None:
        created_note_parts.append(f"Hạn xử lý: {payload.due_date.isoformat()}.")

    ev = AlertOperationalTaskEvent(
        public_id=_gen_id("otev"),
        task_id=int(task.id),
        event_type="CREATED",
        from_status=None,
        to_status="OPEN",
        note=" ".join(created_note_parts),
        metadata_json=json.dumps(
            {"alert_id": linked_alert.public_id if linked_alert else None},
            ensure_ascii=False,
        ),
        actor_user_id=current_user.id,
        created_at=now,
    )
    session.add(ev)

    # Linking a task automatically acknowledges an OPEN alert (without resolving it!)
    if linked_alert is not None and linked_alert.lifecycle_status == "OPEN":
        linked_alert.lifecycle_status = "ACKNOWLEDGED"
        linked_alert.acknowledged_by_user_id = current_user.id
        linked_alert.acknowledged_at = now
        linked_alert.acknowledge_note = f"Đã giao việc xử lý ({task.public_id})."
        linked_alert.updated_at = now

    if commit:
        session.commit()
    else:
        session.flush()
    user_map = _build_user_lookup(session)
    alert_map = {int(linked_alert.id): linked_alert} if linked_alert else {}
    return _task_to_item(
        task,
        alert_map=alert_map,
        events_by_task={int(task.id): [ev]},
        user_map=user_map,
        today=vietnam_date(now),
    )


def get_operational_task_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    task_public_id: str,
) -> OperationalTaskItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    task = session.scalar(
        select(AlertOperationalTask).where(
            AlertOperationalTask.source_namespace == ns,
            AlertOperationalTask.public_id == task_public_id.strip(),
        )
    )
    if task is None:
        raise OperationalTaskNotFoundError()
    _assert_task_access_or_raise(task, scope=scope)

    alert_map: dict[int, AlertEvent] = {}
    if task.alert_event_id is not None:
        arow = session.scalar(select(AlertEvent).where(AlertEvent.id == task.alert_event_id))
        if arow is not None:
            alert_map[int(arow.id)] = arow

    events = session.scalars(
        select(AlertOperationalTaskEvent)
        .where(AlertOperationalTaskEvent.task_id == task.id)
        .order_by(AlertOperationalTaskEvent.created_at.asc(), AlertOperationalTaskEvent.id.asc())
    ).all()
    return hide_cost(
        current_user,
        _task_to_item(
            task,
            alert_map=alert_map,
            events_by_task={int(task.id): list(events)},
            user_map=_build_user_lookup(session),
            today=vietnam_date(_utc_now()),
        ),
    )


def update_operational_task(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    task_public_id: str,
    payload: UpdateOperationalTaskRequest,
) -> OperationalTaskItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    task = session.scalar(
        select(AlertOperationalTask)
        .where(
            AlertOperationalTask.source_namespace == ns,
            AlertOperationalTask.public_id == task_public_id.strip(),
        )
        .with_for_update()
    )
    if task is None:
        raise OperationalTaskNotFoundError()
    _assert_task_access_or_raise(task, scope=scope)

    can_manage = "alerts:manage" in current_user.permissions
    is_assignee = task.assignee_user_id is not None and int(task.assignee_user_id) == current_user.id
    if not can_manage and not is_assignee:
        raise RolePermissionDeniedError(
            "Bạn chỉ được cập nhật các công việc được phân công trực tiếp cho mình hoặc cần quyền Quản lý."
        )
    if not can_manage and (
        payload.assignee_user_id is not None
        or payload.title is not None
        or payload.priority is not None
        or payload.due_date is not None
        or payload.clear_due_date
    ):
        raise RolePermissionDeniedError(
            "Chỉ Quản trị viên hoặc Quản lý mới được đổi người phụ trách, hạn xử lý hoặc mức ưu tiên."
        )

    now = _utc_now()
    if payload.title is not None:
        task.title = payload.title
    if payload.description is not None:
        task.description = payload.description

    if payload.priority is not None and payload.priority != task.priority:
        old_prio = task.priority
        task.priority = payload.priority
        session.add(
            AlertOperationalTaskEvent(
                public_id=_gen_id("otev"),
                task_id=int(task.id),
                event_type="PRIORITY_CHANGED",
                note=(
                    f"Đổi mức ưu tiên từ {TASK_PRIORITY_LABELS_VI.get(old_prio, old_prio)} "
                    f"sang {TASK_PRIORITY_LABELS_VI[payload.priority]}."
                ),
                actor_user_id=current_user.id,
                created_at=now,
            )
        )

    if payload.assignee_user_id is not None:
        loc_row = (
            session.scalar(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.public_id == task.location_public_id,
                )
            )
            if task.location_public_id
            else None
        )
        if payload.assignee_user_id == 0:
            if task.assignee_user_id is not None:
                task.assignee_user_id = None
                session.add(
                    AlertOperationalTaskEvent(
                        public_id=_gen_id("otev"),
                        task_id=int(task.id),
                        event_type="ASSIGNEE_CHANGED",
                        note="Đã gỡ người phụ trách khỏi công việc.",
                        actor_user_id=current_user.id,
                        created_at=now,
                    )
                )
        elif payload.assignee_user_id != task.assignee_user_id:
            new_assignee = _validate_assignee_for_location(
                session,
                assignee_user_id=payload.assignee_user_id,
                location_row=loc_row,
            )
            task.assignee_user_id = int(new_assignee.id)
            session.add(
                AlertOperationalTaskEvent(
                    public_id=_gen_id("otev"),
                    task_id=int(task.id),
                    event_type="ASSIGNEE_CHANGED",
                    note=f"Chuyển người phụ trách sang {new_assignee.display_name} (@{new_assignee.username}).",
                    actor_user_id=current_user.id,
                    created_at=now,
                )
            )

    if payload.clear_due_date and task.due_date is not None:
        task.due_date = None
        session.add(
            AlertOperationalTaskEvent(
                public_id=_gen_id("otev"),
                task_id=int(task.id),
                event_type="DUE_DATE_CHANGED",
                note="Đã xóa hạn hoàn thành.",
                actor_user_id=current_user.id,
                created_at=now,
            )
        )
    elif payload.due_date is not None and payload.due_date != task.due_date:
        task.due_date = payload.due_date
        session.add(
            AlertOperationalTaskEvent(
                public_id=_gen_id("otev"),
                task_id=int(task.id),
                event_type="DUE_DATE_CHANGED",
                note=f"Cập nhật hạn hoàn thành sang ngày {payload.due_date.isoformat()}.",
                actor_user_id=current_user.id,
                created_at=now,
            )
        )

    if payload.status is not None and payload.status != task.status:
        prev_status = task.status
        task.status = payload.status
        if payload.status == "RESOLVED":
            task.resolved_by_user_id = current_user.id
            task.resolved_at = now
            task.resolution_note = payload.note or task.resolution_note or "Đã xử lý hoàn tất."
        else:
            task.resolved_by_user_id = None
            task.resolved_at = None
        session.add(
            AlertOperationalTaskEvent(
                public_id=_gen_id("otev"),
                task_id=int(task.id),
                event_type="STATUS_CHANGED",
                from_status=prev_status,
                to_status=payload.status,
                note=payload.note
                or (
                    f"Chuyển trạng thái từ {TASK_STATUS_LABELS_VI.get(prev_status, prev_status)} "
                    f"sang {TASK_STATUS_LABELS_VI[payload.status]}."
                ),
                actor_user_id=current_user.id,
                created_at=now,
            )
        )
    elif payload.note:
        session.add(
            AlertOperationalTaskEvent(
                public_id=_gen_id("otev"),
                task_id=int(task.id),
                event_type="NOTE_ADDED",
                note=payload.note,
                actor_user_id=current_user.id,
                created_at=now,
            )
        )

    task.updated_by_user_id = current_user.id
    task.updated_at = now
    session.commit()
    return get_operational_task_detail(
        session,
        settings=settings,
        current_user=current_user,
        task_public_id=task.public_id,
    )


def add_operational_task_note(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    task_public_id: str,
    payload: AddOperationalTaskNoteRequest,
) -> OperationalTaskItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    task = session.scalar(
        select(AlertOperationalTask).where(
            AlertOperationalTask.source_namespace == ns,
            AlertOperationalTask.public_id == task_public_id.strip(),
        )
    )
    if task is None:
        raise OperationalTaskNotFoundError()
    _assert_task_access_or_raise(task, scope=scope)

    now = _utc_now()
    session.add(
        AlertOperationalTaskEvent(
            public_id=_gen_id("otev"),
            task_id=int(task.id),
            event_type="NOTE_ADDED",
            note=payload.note,
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    task.updated_by_user_id = current_user.id
    task.updated_at = now
    session.commit()
    return get_operational_task_detail(
        session,
        settings=settings,
        current_user=current_user,
        task_public_id=task.public_id,
    )


def update_alert_rule_config(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    rule_code: str,
    payload: UpdateAlertRuleConfigRequest,
) -> AlertRuleConfigItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Chỉnh sửa quy tắc cảnh báo toàn hệ thống yêu cầu quyền quản lý toàn bộ chi nhánh."
        )

    ensure_default_alert_rules(session, source_namespace=ns)
    row = session.scalar(
        select(AlertRuleConfig)
        .where(
            AlertRuleConfig.source_namespace == ns,
            AlertRuleConfig.rule_code == rule_code.strip().upper(),
        )
        .with_for_update()
    )
    if row is None:
        raise AlertRuleNotFoundError()

    if row.capability_status != "AVAILABLE":
        if payload.is_enabled is True:
            raise AlertSourceNotImplementedError(
                row.unavailable_reason_vi
                or "Quy tắc này thuộc phân hệ chưa phát sinh sự kiện nguồn nên chưa thể bật."
            )

    if payload.is_enabled is not None:
        row.is_enabled = bool(payload.is_enabled)
    if payload.severity is not None:
        row.severity = payload.severity
    if payload.threshold_value is not None:
        row.threshold_value = float(payload.threshold_value)
    if payload.dedupe_window_hours is not None:
        row.dedupe_window_hours = int(payload.dedupe_window_hours)
    if payload.cooldown_minutes is not None:
        row.cooldown_minutes = int(payload.cooldown_minutes)

    row.updated_by_user_id = current_user.id
    row.updated_at = _utc_now()
    session.commit()

    return AlertRuleConfigItem(
        rule_id=row.public_id,
        rule_code=row.rule_code,
        name_vi=row.name_vi,
        description_vi=row.description_vi,
        source_domain=row.source_domain,
        source_domain_label_vi=SOURCE_DOMAIN_LABELS_VI.get(row.source_domain, row.source_domain),
        required_permission=row.required_permission,
        capability_status=row.capability_status,  # type: ignore[arg-type]
        unavailable_reason_vi=row.unavailable_reason_vi,
        is_enabled=bool(row.is_enabled),
        severity=row.severity,  # type: ignore[arg-type]
        severity_label_vi=SEVERITY_LABELS_VI.get(row.severity, row.severity),
        threshold_value=row.threshold_value,
        threshold_unit_label_vi=row.threshold_unit_label_vi,
        dedupe_window_hours=int(row.dedupe_window_hours),
        cooldown_minutes=int(row.cooldown_minutes),
        updated_by_username=current_user.username,
        updated_at=row.updated_at,
    )


def update_channel_preferences(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateAlertChannelPreferenceRequest,
) -> AlertChannelPreferencePublic:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    pref = _get_or_create_channel_pref(session, source_namespace=ns, user_id=current_user.id)
    now = _utc_now()

    if payload.email_address is not None:
        pref.email_address = payload.email_address
    if payload.email_min_severity is not None:
        pref.email_min_severity = payload.email_min_severity
    if payload.email_enabled is not None:
        if payload.email_enabled and not pref.email_address:
            raise AlertValidationError(
                "Vui lòng nhập địa chỉ thư điện tử hợp lệ trước khi bật nhận cảnh báo qua thư."
            )
        pref.email_enabled = bool(payload.email_enabled)
        if payload.email_enabled and pref.email_consent_granted_at is None:
            pref.email_consent_granted_at = now

    if payload.mobile_min_severity is not None:
        pref.mobile_min_severity = payload.mobile_min_severity
    if payload.mobile_push_enabled is not None:
        if payload.mobile_push_enabled and pref.mobile_permission_state != "DEVICE_REGISTERED":
            raise AlertChannelDeliveryBlockedError(
                message=(
                    "Chưa có thiết bị di động đăng ký quyền nhận thông báo đẩy; "
                    "không thể bật gửi thông báo di động khi ứng dụng di động chưa kết nối."
                ),
                error_code="MOBILE_DEVICE_NOT_REGISTERED",
            )
        pref.mobile_push_enabled = bool(payload.mobile_push_enabled)

    pref.updated_at = now
    session.commit()
    return _pref_to_public(pref)


def _default_smtp_sender(settings: Settings, msg: EmailMessage) -> None:
    with smtplib.SMTP(settings.report_smtp_host, settings.report_smtp_port, timeout=10) as smtp:
        if settings.report_smtp_use_tls:
            smtp.starttls()
        if settings.report_smtp_username and settings.report_smtp_password:
            smtp.login(settings.report_smtp_username, settings.report_smtp_password)
        smtp.send_message(msg)


def dispatch_alert_channel_check(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: ChannelDispatchCheckRequest,
    smtp_sender: AlertSmtpSenderFn | None = None,
) -> AlertChannelDeliveryLogItem:
    """Execute a fail-closed delivery adapter dispatch without ever faking external email/mobile delivery."""
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    pref = _get_or_create_channel_pref(session, source_namespace=ns, user_id=current_user.id)
    now = _utc_now()

    linked_alert: AlertEvent | None = None
    if payload.alert_id and payload.alert_id.strip():
        linked_alert = _get_scoped_alert_or_raise(
            session,
            source_namespace=ns,
            alert_public_id=payload.alert_id.strip(),
            current_user=current_user,
            scope=scope,
        )

    status_val: AlertDeliveryStatus
    recipient_redacted: str | None = None
    reason_code: str | None = None
    reason_vi: str

    if payload.channel == "WEB_INBOX":
        status_val = "DELIVERED_IN_APP"
        recipient_redacted = f"@{current_user.username}"
        reason_code = "IN_APP_PERSISTED"
        reason_vi = "Thông báo được lưu trực tiếp vào hộp thư trình duyệt theo đúng phân quyền."
    elif payload.channel == "MOBILE_PUSH":
        status_val = "BLOCKED_NO_DEVICE_TOKEN"
        recipient_redacted = f"@{current_user.username}"
        reason_code = "MOBILE_DEVICE_NOT_REGISTERED"
        reason_vi = (
            "Ứng dụng di động chưa triển khai và chưa có quyền thiết bị đăng ký; "
            "hệ thống chặn gửi và không ghi nhận trạng thái đã gửi."
        )
    else:
        recipient_redacted = _redact_email(pref.email_address)
        if not pref.email_enabled or not pref.email_address:
            status_val = "SKIPPED_NOT_OPTED_IN"
            reason_code = "EMAIL_NOT_OPTED_IN"
            reason_vi = "Tài khoản chưa bật xác nhận nhận cảnh báo qua thư điện tử."
        elif not settings.report_email_delivery_enabled or not settings.report_smtp_host.strip():
            status_val = "BLOCKED_PROVIDER_DISABLED"
            reason_code = "EMAIL_PROVIDER_DISABLED"
            reason_vi = (
                "Dịch vụ máy chủ thư điện tử đang tắt trong cấu hình vận hành; "
                "hệ thống giữ chế độ an toàn và không báo đã gửi thư."
            )
        else:
            msg = EmailMessage()
            msg["Subject"] = (
                f"[Retail Decision AI] Cảnh báo vận hành: {linked_alert.headline_vi}"
                if linked_alert
                else "[Retail Decision AI] Kiểm tra kết nối thông báo vận hành"
            )
            msg["From"] = settings.report_smtp_sender.strip() or "alerts@localhost"
            msg["To"] = pref.email_address
            msg.set_content(
                linked_alert.summary_vi
                if linked_alert
                else "Thông báo kiểm tra kênh thư điện tử theo yêu cầu của tài khoản đang đăng nhập."
            )
            sender_fn = smtp_sender or _default_smtp_sender
            try:
                sender_fn(settings, msg)
                status_val = "SENT_SMTP"
                reason_code = "SMTP_ACCEPTED"
                reason_vi = "Đã chuyển thông báo tới máy chủ thư điện tử đã cấu hình."
            except Exception:
                status_val = "FAILED_TRANSPORT"
                reason_code = "SMTP_TRANSPORT_ERROR"
                reason_vi = "Không thể kết nối tới máy chủ thư điện tử; vui lòng kiểm tra cấu hình dịch vụ."

    log_row = AlertChannelDeliveryLog(
        public_id=_gen_id("adlv"),
        source_namespace=ns,
        alert_event_id=int(linked_alert.id) if linked_alert else None,
        user_id=current_user.id,
        channel=payload.channel,
        delivery_status=status_val,
        recipient_redacted=recipient_redacted,
        reason_code=reason_code,
        reason_vi=reason_vi,
        created_at=now,
    )
    session.add(log_row)
    session.commit()

    return AlertChannelDeliveryLogItem(
        delivery_id=log_row.public_id,
        alert_id=linked_alert.public_id if linked_alert else None,
        channel=payload.channel,
        channel_label_vi=CHANNEL_LABELS_VI[payload.channel],
        delivery_status=status_val,
        delivery_status_label_vi=DELIVERY_STATUS_LABELS_VI[status_val],
        recipient_redacted=recipient_redacted,
        reason_code=reason_code,
        reason_vi=reason_vi,
        created_at=log_row.created_at,
    )
