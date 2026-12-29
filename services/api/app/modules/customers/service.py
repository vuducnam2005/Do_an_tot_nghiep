"""Customer analytics, deterministic RFM/Cohort/K-Means/Repurchase evaluation, and 3NF PII/retention governance (CUSTOMER-38)."""

from __future__ import annotations

from collections import defaultdict
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import io
import json
import math
import secrets
from typing import Iterable, Sequence

import numpy as np
from sklearn.cluster import KMeans
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import (
    CustomerConflictError,
    CustomerNotFoundError,
    InvalidCustomerOperationError,
    LocationAccessDeniedError,
    RolePermissionDeniedError,
)
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.customers.models import (
    CustomerOrderLink,
    CustomerPiiIdentity,
    CustomerPrivacyEvent,
    CustomerPrivacyPolicy,
    CustomerProfile,
)
from app.modules.customers.schemas import (
    CohortRetentionCell,
    CohortRetentionRow,
    CreateCustomerProfileRequest,
    CustomerAnalyticsWorkspaceResponse,
    CustomerCoverageStatus,
    CustomerDatasetCoverageProfile,
    CustomerDetailResponse,
    CustomerDirectoryItem,
    CustomerDirectoryResponse,
    CustomerImportLinksResponse,
    CustomerJourneyStage,
    CustomerJourneyStageSummary,
    CustomerKmeansClusterItem,
    CustomerKmeansSummary,
    CustomerLocationOption,
    CustomerOrderHistoryItem,
    CustomerOverviewSummaryResponse,
    CustomerPermissionsContext,
    CustomerPrivacyActionRequest,
    CustomerPrivacyEventView,
    CustomerPrivacyPolicyPublic,
    CustomerRetentionRunResponse,
    CustomerReturnHistoryItem,
    CustomerSegmentCode,
    ImportCustomerOrderLinksRequest,
    RepurchaseModelBacktestSummary,
    RepurchasePropensityBand,
    RfmScoringMode,
    RfmSegmentSummaryItem,
    RunCustomerRetentionRequest,
    UpdateCustomerPrivacyPolicyRequest,
    UpdateCustomerProfileRequest,
)
from app.modules.commerce.models import CommerceOrder
from app.modules.finance.models import SalesCustomerReturn
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_sales_channels_for_scope,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.sales.models import OperationalSaleOrder, SalesOrder
from app.modules.sales.profiles import resolve_sales_source_profile

PROTECTED_LEGACY_ANONYMOUS_NAMESPACES: frozenset[str] = frozenset(
    {"student_retail_v2_1", "default_retail"}
)

RFM_FORMULA_VERSION = "rfm-quantile-v1.0"
KMEANS_VERSION = "standardized-log-rfm-kmeans-v1.0"
REPURCHASE_PROTOCOL_VERSION = "temporal-holdout-30d-v1.0"

SEGMENT_META_VI: dict[CustomerSegmentCode, tuple[str, str]] = {
    "CHAMPIONS": (
        "Khách hàng chủ lực",
        "Mua gần đây, tần suất lặp lại cao và giá trị chi tiêu ròng dẫn đầu.",
    ),
    "LOYAL": (
        "Khách hàng thân thiết",
        "Duy trì nhịp mua lặp lại ổn định và đóng góp doanh thu bền vững.",
    ),
    "NEW_PROMISING": (
        "Khách mới tiềm năng",
        "Mới phát sinh giao dịch gần đây, tần suất còn ít nhưng có tiềm năng quay lại.",
    ),
    "REGULAR": (
        "Khách mua định kỳ",
        "Tần suất và giá trị chi tiêu ở mức trung bình trong cửa sổ quan sát.",
    ),
    "AT_RISK": (
        "Khách có nguy cơ rời bỏ",
        "Từng mua nhiều lần hoặc chi tiêu khá nhưng đã gián đoạn vượt ngưỡng theo dõi.",
    ),
    "HIBERNATING": (
        "Khách lâu chưa quay lại",
        "Thời gian kể từ lần mua gần nhất đã kéo dài vượt ngưỡng ngưng mua.",
    ),
    "RETURNED_ONLY": (
        "Đơn đã hoàn trả toàn bộ",
        "Có đơn hàng phát sinh nhưng đã hoàn trả hết giá trị ròng trong kỳ.",
    ),
    "NO_PURCHASE_IN_WINDOW": (
        "Chưa phát sinh đơn trong kỳ",
        "Hồ sơ đã đăng ký nhưng chưa có giao dịch hợp lệ trong cửa sổ đang chọn.",
    ),
    "OPTED_OUT_OR_ANONYMIZED": (
        "Từ chối phân tích / Đã ẩn danh",
        "Hồ sơ được bảo vệ quyền riêng tư, không đưa vào chấm điểm phân nhóm cá nhân.",
    ),
}

JOURNEY_LABELS_VI: dict[CustomerJourneyStage, str] = {
    "FIRST_TIME": "Khách mua lần đầu",
    "ACTIVE_REPEAT": "Khách mua lặp lại đang hoạt động",
    "REACTIVATED": "Khách quay lại sau gián đoạn",
    "AT_RISK": "Khách chậm nhịp mua cần chú ý",
    "LAPSED": "Khách ngưng mua dài ngày",
    "RETURNED_ONLY": "Khách hoàn trả toàn bộ đơn",
    "INACTIVE_NO_ORDERS": "Chưa có giao dịch trong phạm vi",
}

ORDERED_REPORTED_SEGMENTS: tuple[CustomerSegmentCode, ...] = (
    "CHAMPIONS",
    "LOYAL",
    "NEW_PROMISING",
    "REGULAR",
    "AT_RISK",
    "HIBERNATING",
    "RETURNED_ONLY",
)

ORDERED_JOURNEY_STAGES: tuple[CustomerJourneyStage, ...] = (
    "FIRST_TIME",
    "ACTIVE_REPEAT",
    "REACTIVATED",
    "AT_RISK",
    "LAPSED",
    "RETURNED_ONLY",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str, hex_bytes: int = 10) -> str:
    return f"{prefix}_{secrets.token_hex(hex_bytes)}"


def _fmt_int_vnd(val: Decimal | int) -> str:
    d = Decimal(val).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return str(int(d))


def mask_phone_value(raw_phone: str | None) -> str | None:
    if not raw_phone:
        return None
    digits = "".join(ch for ch in raw_phone if ch.isdigit())
    if len(digits) < 6:
        return "***"
    return f"{digits[:3]}***{digits[-3:]}"


def mask_email_value(raw_email: str | None) -> str | None:
    if not raw_email or "@" not in raw_email:
        return None
    local, domain = raw_email.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@{domain}"


def mask_name_value(raw_name: str | None, fallback_code: str) -> str:
    if not raw_name or not raw_name.strip():
        return f"Khách hàng {fallback_code}"
    parts = raw_name.strip().split()
    if len(parts) == 1:
        return f"{parts[0][:1]}*** ({fallback_code})"
    return f"{parts[0]} *** {parts[-1]}"


def _next_customer_code(session: Session, source_namespace: str) -> str:
    total = int(
        session.scalar(
            select(func.count(CustomerProfile.id)).where(
                CustomerProfile.source_namespace == source_namespace
            )
        )
        or 0
    )
    candidate = f"KH-{total + 1:06d}"
    exists = session.scalar(
        select(CustomerProfile.id).where(
            CustomerProfile.source_namespace == source_namespace,
            CustomerProfile.customer_code == candidate,
        )
    )
    if exists is None:
        return candidate
    return f"KH-{secrets.token_hex(4).upper()}"


def ensure_customer_privacy_policy_in_tx(
    session: Session,
    *,
    source_namespace: str,
    actor_user_id: int | None = None,
) -> CustomerPrivacyPolicy:
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"cust_priv_policy:{source_namespace}"},
    )
    existing = session.scalar(
        select(CustomerPrivacyPolicy).where(
            CustomerPrivacyPolicy.source_namespace == source_namespace
        )
    )
    if existing is not None:
        return existing

    created = CustomerPrivacyPolicy(
        public_id=_gen_id("cpol", 8),
        source_namespace=source_namespace,
        inactive_pii_retention_days=365,
        rfm_window_days=365,
        at_risk_inactivity_days=60,
        lapsed_inactivity_days=120,
        mask_pii_by_default=True,
        allow_behavioral_segmentation=True,
        updated_by_user_id=actor_user_id,
    )
    session.add(created)
    session.flush()
    return created


def _to_policy_public(row: CustomerPrivacyPolicy) -> CustomerPrivacyPolicyPublic:
    win = row.rfm_window_days if row.rfm_window_days in (90, 180, 365, 730) else 365
    return CustomerPrivacyPolicyPublic(
        policy_id=row.public_id,
        source_namespace=row.source_namespace,
        inactive_pii_retention_days=row.inactive_pii_retention_days,
        rfm_window_days=win,  # type: ignore[arg-type]
        at_risk_inactivity_days=row.at_risk_inactivity_days,
        lapsed_inactivity_days=row.lapsed_inactivity_days,
        mask_pii_by_default=row.mask_pii_by_default,
        allow_behavioral_segmentation=row.allow_behavioral_segmentation,
        updated_at=row.updated_at,
    )


def _record_privacy_event_in_tx(
    session: Session,
    *,
    source_namespace: str,
    event_type: str,
    actor_user_id: int | None,
    customer_id: int | None = None,
    customer_code_snapshot: str | None = None,
    reason_note: str | None = None,
    affected_count: int = 1,
    metadata: dict[str, object] | None = None,
) -> CustomerPrivacyEvent:
    ev = CustomerPrivacyEvent(
        public_id=_gen_id("cpev", 10),
        source_namespace=source_namespace,
        customer_id=customer_id,
        customer_code_snapshot=customer_code_snapshot,
        event_type=event_type,
        reason_note=reason_note,
        affected_count=max(0, affected_count),
        scrubbed_metadata_json=(
            json.dumps(metadata, ensure_ascii=False, sort_keys=True) if metadata else None
        ),
        actor_user_id=actor_user_id,
    )
    session.add(ev)
    session.flush()
    return ev


def sync_confirmed_operational_customer_links_in_tx(
    session: Session,
    *,
    source_namespace: str,
    default_classification: str,
) -> None:
    """
    Idempotently link CONFIRMED OperationalSaleOrders with customer_mode='EXTERNAL_REF'
    to CustomerProfile + CustomerOrderLink.
    NEVER infers identity from customer_display_label or ANONYMOUS orders!
    """
    op_rows = list(
        session.scalars(
            select(OperationalSaleOrder)
            .where(
                OperationalSaleOrder.source_namespace == source_namespace,
                OperationalSaleOrder.status == "CONFIRMED",
                OperationalSaleOrder.customer_mode == "EXTERNAL_REF",
                OperationalSaleOrder.external_customer_ref.is_not(None),
            )
            .order_by(OperationalSaleOrder.id.asc())
        )
    )
    if not op_rows:
        return

    op_ids = [int(op.id) for op in op_rows]
    existing_links = {
        int(lnk.operational_sale_id): lnk
        for lnk in session.scalars(
            select(CustomerOrderLink).where(CustomerOrderLink.operational_sale_id.in_(op_ids))
        )
        if lnk.operational_sale_id is not None
    }

    for op in op_rows:
        ext_ref = (op.external_customer_ref or "").strip()
        if not ext_ref:
            continue
        existing_lnk = existing_links.get(int(op.id))
        if existing_lnk is not None:
            # Keep linked_sales_order_id synced if operational order was subsequently published
            if (
                op.linked_sales_order_id is not None
                and existing_lnk.sales_order_id != op.linked_sales_order_id
            ):
                clash = session.scalar(
                    select(CustomerOrderLink.id).where(
                        CustomerOrderLink.sales_order_id == op.linked_sales_order_id,
                        CustomerOrderLink.id != existing_lnk.id,
                    )
                )
                if clash is None:
                    existing_lnk.sales_order_id = op.linked_sales_order_id
                    session.flush()
            continue

        profile = session.scalar(
            select(CustomerProfile).where(
                CustomerProfile.source_namespace == source_namespace,
                CustomerProfile.external_customer_ref == ext_ref,
            )
        )
        if profile is None:
            profile = CustomerProfile(
                public_id=_gen_id("cust", 10),
                source_namespace=source_namespace,
                customer_code=_next_customer_code(session, source_namespace),
                external_customer_ref=ext_ref,
                home_location_id=op.location_id,
                acquisition_channel=op.sales_channel_snapshot,
                privacy_status="ACTIVE",
                consent_status="ANALYTICS_OPT_IN",
                data_classification=default_classification,
                profile_origin="OPERATIONAL_POS_AUTO_REF",
                created_by_user_id=op.confirmed_by_user_id or op.created_by_user_id,
            )
            session.add(profile)
            session.flush()

        # Check if linked_sales_order_id already has a link
        by_sales_order = (
            session.scalar(
                select(CustomerOrderLink).where(
                    CustomerOrderLink.sales_order_id == op.linked_sales_order_id
                )
            )
            if op.linked_sales_order_id is not None
            else None
        )
        if by_sales_order is not None:
            by_sales_order.operational_sale_id = op.id
            by_sales_order.location_id = op.location_id
            session.flush()
        else:
            session.add(
                CustomerOrderLink(
                    public_id=_gen_id("colk", 10),
                    source_namespace=source_namespace,
                    customer_id=profile.id,
                    sales_order_id=op.linked_sales_order_id,
                    operational_sale_id=op.id,
                    location_id=op.location_id,
                    link_source="OPERATIONAL_POS_REF",
                    data_classification=default_classification,
                    created_by_user_id=op.confirmed_by_user_id or op.created_by_user_id,
                )
            )
            session.flush()


@dataclass(frozen=True)
class _UnifiedCustomerTx:
    customer_id: int
    order_origin: str  # 'OPERATIONAL_POS' | 'HISTORICAL_IMPORT'
    order_public_id: str
    order_code: str
    order_date: date
    channel_or_store_label: str
    location_id_int: int | None
    location_public_id: str | None
    total_quantity: int
    returned_qty: int
    gross_net_revenue_vnd: Decimal
    returned_revenue_vnd: Decimal
    net_after_return_vnd: Decimal
    link_source: str


@dataclass
class _ComputedCustomerMetrics:
    profile: CustomerProfile
    home_location_public_id: str | None
    home_location_name: str | None
    first_purchase_date: date | None
    last_purchase_date: date | None
    cohort_month: str | None
    recency_days: int | None
    confirmed_orders_count: int
    effective_orders_count: int
    returns_count: int
    gross_spend_vnd: Decimal
    returned_amount_vnd: Decimal
    realized_net_spend_vnd: Decimal
    avg_net_order_value_vnd: Decimal | None
    avg_interpurchase_days: float | None
    max_interpurchase_gap_days: int
    r_score: int | None = None
    f_score: int | None = None
    m_score: int | None = None
    segment_code: CustomerSegmentCode = "NO_PURCHASE_IN_WINDOW"
    journey_stage: CustomerJourneyStage = "INACTIVE_NO_ORDERS"
    repurchase_30d_band: RepurchasePropensityBand = "UNAVAILABLE"


def _resolve_scope_and_locations(
    session: Session,
    *,
    current_user: AuthUserPublic,
    source_namespace: str,
    requested_location_id: str | None,
) -> tuple[
    UserLocationScope,
    int | None,
    tuple[str, ...] | None,
    dict[int, OrgLocation],
    list[CustomerLocationOption],
]:
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    loc_clean = (requested_location_id or "").strip() or None
    if loc_clean is not None:
        assert_location_id_permitted(scope, loc_clean)

    all_locs = list(
        session.scalars(
            select(OrgLocation)
            .where(OrgLocation.source_namespace == source_namespace)
            .order_by(OrgLocation.location_name.asc(), OrgLocation.id.asc())
        )
    )
    loc_by_id = {int(loc.id): loc for loc in all_locs}
    loc_by_pub = {loc.public_id: loc for loc in all_locs}

    requested_loc_int: int | None = None
    if loc_clean is not None:
        target_loc = loc_by_pub.get(loc_clean)
        if target_loc is None:
            raise CustomerNotFoundError("Không tìm thấy đơn vị/cửa hàng đã chọn.")
        requested_loc_int = int(target_loc.id)

    allowed_channels = resolve_sales_channels_for_scope(
        scope,
        session=session,
        source_namespace=source_namespace,
        requested_location_id=loc_clean,
    )

    available_options: list[CustomerLocationOption] = []
    for loc in all_locs:
        if loc.is_system_unknown or loc.status != "ACTIVE":
            continue
        if scope.enforced and not scope.has_all_access and loc.id not in scope.allowed_location_ids:
            continue
        available_options.append(
            CustomerLocationOption(
                location_id=loc.public_id,
                location_code=loc.location_code,
                location_name=loc.location_name,
            )
        )

    return scope, requested_loc_int, allowed_channels, loc_by_id, available_options


def _compute_midpoint_quintile_scores(
    values: Sequence[float],
    *,
    higher_is_better: bool,
) -> list[int]:
    """
    Deterministic tie-safe quintile scoring (1..5) invariant to input row order.
    Uses empirical midpoint rank percentile across unique values so heavy ties (e.g. F=1)
    never crash with duplicate bin edges or produce NaN.
    """
    n = len(values)
    if n == 0:
        return []
    if n < 5 or min(values) == max(values):
        return [3] * n

    counts_by_val: dict[float, int] = defaultdict(int)
    for v in values:
        counts_by_val[v] += 1

    sorted_unique = sorted(counts_by_val.keys(), reverse=not higher_is_better)
    # sorted_unique goes from WORST -> BEST so higher rank = better score 1..5
    cumulative = 0
    score_by_val: dict[float, int] = {}
    for uval in sorted_unique:
        cnt = counts_by_val[uval]
        midpoint_rank = cumulative + (cnt + 1) / 2.0
        pct = midpoint_rank / float(n)
        score = min(5, max(1, int(math.ceil(pct * 5.0))))
        score_by_val[uval] = score
        cumulative += cnt

    return [score_by_val[v] for v in values]


def _classify_rfm_segment(
    *,
    r_score: int,
    f_score: int,
    m_score: int,
    recency_days: int,
    frequency_orders: int,
    at_risk_days: int,
    lapsed_days: int,
    small_sample: bool,
) -> CustomerSegmentCode:
    if recency_days >= lapsed_days:
        return "HIBERNATING"
    if recency_days >= at_risk_days:
        return "AT_RISK"

    if small_sample:
        if recency_days <= max(14, at_risk_days // 2) and frequency_orders >= 3:
            return "CHAMPIONS"
        if frequency_orders >= 2:
            return "LOYAL"
        if recency_days <= max(21, at_risk_days // 2):
            return "NEW_PROMISING"
        return "REGULAR"

    if r_score >= 4 and f_score >= 4 and m_score >= 4:
        return "CHAMPIONS"
    if r_score >= 3 and f_score >= 3:
        return "LOYAL"
    if r_score >= 4 and f_score <= 2:
        return "NEW_PROMISING"
    if r_score == 1:
        return "HIBERNATING"
    if r_score == 2 and (f_score >= 2 or m_score >= 3):
        return "AT_RISK"
    return "REGULAR"


def _classify_journey_stage(
    *,
    recency_days: int,
    effective_orders_count: int,
    max_interpurchase_gap_days: int,
    at_risk_days: int,
    lapsed_days: int,
) -> CustomerJourneyStage:
    if effective_orders_count <= 0:
        return "RETURNED_ONLY"
    if recency_days >= lapsed_days:
        return "LAPSED"
    if recency_days >= at_risk_days:
        return "AT_RISK"
    if effective_orders_count == 1:
        return "FIRST_TIME"
    if max_interpurchase_gap_days >= at_risk_days:
        return "REACTIVATED"
    return "ACTIVE_REPEAT"


def _month_str(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _add_months(ym: str, offset: int) -> str:
    yr, mo = (int(part) for part in ym.split("-"))
    total_m = (yr * 12 + (mo - 1)) + offset
    return f"{total_m // 12:04d}-{(total_m % 12) + 1:02d}"


def _month_diff(ym_start: str, ym_end: str) -> int:
    y1, m1 = (int(p) for p in ym_start.split("-"))
    y2, m2 = (int(p) for p in ym_end.split("-"))
    return (y2 - y1) * 12 + (m2 - m1)


def _build_kmeans_summary(
    eligible_items: list[_ComputedCustomerMetrics],
    *,
    allow_segmentation: bool,
) -> CustomerKmeansSummary:
    if not allow_segmentation:
        return CustomerKmeansSummary(
            status="DISABLED_BY_PRIVACY_POLICY",
            eligible_customers_count=len(eligible_items),
            note_vi="Chức năng gom cụm hành vi đang tạm tắt theo cấu hình quyền riêng tư hiện hành.",
        )

    n = len(eligible_items)
    if n < 12:
        return CustomerKmeansSummary(
            status="INSUFFICIENT_CUSTOMERS_FOR_CLUSTERING",
            eligible_customers_count=n,
            minimum_required_customers=12,
            note_vi=(
                f"Cần tối thiểu 12 khách hàng định danh có chi tiêu ròng dương trong kỳ để gom cụm hành vi ổn định "
                f"(hiện có {n} khách đủ điều kiện)."
            ),
        )

    k = min(4, max(2, n // 5))
    features = np.array(
        [
            [
                math.log1p(float(item.recency_days or 0)),
                math.log1p(float(item.effective_orders_count)),
                math.log1p(float(item.realized_net_spend_vnd)),
            ]
            for item in eligible_items
        ],
        dtype=float,
    )
    scaler = StandardScaler()
    scaled = scaler.fit_transform(features)

    # Check non-degenerate variance
    if float(np.std(scaled)) < 1e-9:
        return CustomerKmeansSummary(
            status="INSUFFICIENT_CUSTOMERS_FOR_CLUSTERING",
            eligible_customers_count=n,
            minimum_required_customers=12,
            note_vi="Các hồ sơ khách hàng trong kỳ có chỉ số hoàn toàn trùng khớp nên không tách cụm.",
        )

    km = KMeans(n_clusters=k, random_state=42, n_init=10)
    labels = km.fit_predict(scaled)
    distinct_labels = sorted(set(int(lbl) for lbl in labels))
    sil: float | None = None
    if len(distinct_labels) >= 2 and n > len(distinct_labels):
        try:
            sil = round(float(silhouette_score(scaled, labels)), 4)
        except Exception:  # noqa: BLE001
            sil = None

    raw_clusters: list[tuple[Decimal, int, float, float, Decimal]] = []
    for cid in distinct_labels:
        members = [eligible_items[idx] for idx, lbl in enumerate(labels) if int(lbl) == cid]
        if not members:
            continue
        cnt = len(members)
        mean_rec = sum(float(m.recency_days or 0) for m in members) / cnt
        mean_freq = sum(float(m.effective_orders_count) for m in members) / cnt
        tot_spend = sum((m.realized_net_spend_vnd for m in members), Decimal("0"))
        mean_spend = (tot_spend / Decimal(cnt)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        raw_clusters.append((mean_spend, cnt, mean_rec, mean_freq, tot_spend))

    # Deterministic ordering: highest average net spend first
    raw_clusters.sort(key=lambda t: (t[0], t[3], -t[2]), reverse=True)
    cluster_titles = (
        "Cụm hành vi 1 — Sức mua & nhịp lặp lại cao",
        "Cụm hành vi 2 — Chi tiêu khá & mua ổn định",
        "Cụm hành vi 3 — Mua thưa hoặc giỏ hàng vừa",
        "Cụm hành vi 4 — Tần suất thấp / ngưng mua lâu",
    )
    cluster_items: list[CustomerKmeansClusterItem] = []
    for idx, (mean_spend, cnt, mean_rec, mean_freq, tot_spend) in enumerate(raw_clusters):
        title = cluster_titles[idx] if idx < len(cluster_titles) else f"Cụm hành vi {idx + 1}"
        cluster_items.append(
            CustomerKmeansClusterItem(
                cluster_rank=idx + 1,
                cluster_label_vi=title,
                customer_count=cnt,
                customer_share_pct=round(cnt * 100.0 / n, 2),
                centroid_recency_days=round(mean_rec, 1),
                centroid_frequency_orders=round(mean_freq, 2),
                centroid_net_spend_vnd=_fmt_int_vnd(mean_spend),
                total_net_spend_vnd=_fmt_int_vnd(tot_spend),
            )
        )

    return CustomerKmeansSummary(
        status="READY",
        eligible_customers_count=n,
        minimum_required_customers=12,
        n_clusters=len(cluster_items),
        silhouette_score=sil,
        note_vi=(
            "Phân cụm tự động trên không gian chuẩn hóa độ trễ mua, tần suất và chi tiêu ròng (hạt giống cố định 42)."
        ),
        clusters=cluster_items,
    )


def _evaluate_temporal_repurchase_propensity(
    *,
    active_profiles: list[CustomerProfile],
    tx_by_customer_all_time: dict[int, list[_UnifiedCustomerTx]],
    as_of_date: date | None,
    allow_segmentation: bool,
) -> tuple[RepurchaseModelBacktestSummary, dict[int, RepurchasePropensityBand]]:
    bands: dict[int, RepurchasePropensityBand] = {}
    if not allow_segmentation:
        return (
            RepurchaseModelBacktestSummary(
                status="DISABLED_BY_PRIVACY_POLICY",
                note_vi="Đánh giá xu hướng mua lại 30 ngày đang tạm tắt theo cấu hình quyền riêng tư.",
            ),
            bands,
        )

    if as_of_date is None or not active_profiles:
        return (
            RepurchaseModelBacktestSummary(
                status="INSUFFICIENT_HISTORY_FOR_REPURCHASE_MODEL",
                note_vi="Chưa có giao dịch khách hàng định danh để kiểm định lùi theo thời gian.",
            ),
            bands,
        )

    all_dates = [
        tx.order_date
        for p in active_profiles
        for tx in tx_by_customer_all_time.get(int(p.id), ())
        if tx.net_after_return_vnd > 0 and tx.order_date <= as_of_date
    ]
    if not all_dates:
        return (
            RepurchaseModelBacktestSummary(
                status="INSUFFICIENT_HISTORY_FOR_REPURCHASE_MODEL",
                note_vi="Chưa có đơn hàng định danh có chi tiêu ròng dương.",
            ),
            bands,
        )

    min_date = min(all_dates)
    span_days = (as_of_date - min_date).days + 1
    if span_days < 90:
        return (
            RepurchaseModelBacktestSummary(
                status="INSUFFICIENT_HISTORY_FOR_REPURCHASE_MODEL",
                note_vi=(
                    f"Cần tối thiểu 90 ngày lịch sử để tách tập huấn luyện và tập kiểm định 30 ngày không rò rỉ dữ liệu "
                    f"(hiện có {span_days} ngày)."
                ),
            ),
            bands,
        )

    # Strict chronological split:
    # - Train origin T_train = as_of_date - 60d, label in (T_train, T_train + 30d]
    # - Holdout origin T_hold = as_of_date - 30d, label in (T_hold, as_of_date]
    # - Live scoring origin T_live = as_of_date (predicting next 30d)
    t_hold = as_of_date - timedelta(days=30)
    t_train = as_of_date - timedelta(days=60)

    def _build_snapshot_dataset(
        origin_cutoff: date,
        label_end: date | None,
    ) -> tuple[list[int], np.ndarray, list[int], list[float]]:
        cids: list[int] = []
        rows_x: list[list[float]] = []
        y_true: list[int] = []
        baseline_probs: list[float] = []

        for prof in active_profiles:
            cid = int(prof.id)
            txs = [
                tx
                for tx in tx_by_customer_all_time.get(cid, ())
                if tx.net_after_return_vnd > 0
            ]
            past = [tx for tx in txs if tx.order_date <= origin_cutoff]
            if not past:
                continue
            first_d = min(tx.order_date for tx in past)
            last_d = max(tx.order_date for tx in past)
            rec = float((origin_cutoff - last_d).days)
            freq = float(len(past))
            mon = float(sum((tx.net_after_return_vnd for tx in past), Decimal("0")))
            tenure = float(max(1, (origin_cutoff - first_d).days))
            repeat_flag = 1.0 if len(past) >= 2 else 0.0

            cids.append(cid)
            rows_x.append(
                [
                    math.log1p(rec),
                    math.log1p(freq),
                    math.log1p(mon),
                    math.log1p(tenure),
                    repeat_flag,
                ]
            )
            # Deterministic Recency Baseline: smooth calibrated decay from active_30d vs >30d
            baseline_probs.append(0.65 if rec <= 30.0 else (0.35 if rec <= 60.0 else 0.15))

            if label_end is not None:
                has_future_buy = any(
                    origin_cutoff < tx.order_date <= label_end for tx in txs
                )
                y_true.append(1 if has_future_buy else 0)

        x_arr = np.array(rows_x, dtype=float) if rows_x else np.zeros((0, 5), dtype=float)
        return cids, x_arr, y_true, baseline_probs

    _, x_tr, y_tr, _ = _build_snapshot_dataset(t_train, t_hold)
    _, x_ho, y_ho, base_ho = _build_snapshot_dataset(t_hold, as_of_date)
    live_cids, x_live, _, base_live = _build_snapshot_dataset(as_of_date, None)

    if (
        len(y_tr) < 20
        or len(y_ho) < 20
        or len(set(y_tr)) < 2
        or len(set(y_ho)) < 2
    ):
        return (
            RepurchaseModelBacktestSummary(
                status="INSUFFICIENT_HISTORY_FOR_REPURCHASE_MODEL",
                feature_cutoff_date=t_hold,
                holdout_end_date=as_of_date,
                train_customers_count=len(y_tr),
                holdout_customers_count=len(y_ho),
                note_vi=(
                    "Cần tối thiểu 20 khách hàng hoạt động trước mỗi mốc cắt thời gian và đủ hai nhóm mua lại / không mua lại "
                    "để kiểm định xác suất 30 ngày trung thực."
                ),
            ),
            bands,
        )

    clf = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("logreg", LogisticRegression(C=1.0, max_iter=500, random_state=42)),
        ]
    )
    clf.fit(x_tr, np.array(y_tr, dtype=int))
    prob_ho = np.clip(clf.predict_proba(x_ho)[:, 1], 1e-4, 1.0 - 1e-4)
    base_ho_arr = np.clip(np.array(base_ho, dtype=float), 1e-4, 1.0 - 1e-4)
    y_ho_arr = np.array(y_ho, dtype=int)

    brier_mod = float(brier_score_loss(y_ho_arr, prob_ho))
    brier_base = float(brier_score_loss(y_ho_arr, base_ho_arr))
    ll_mod = float(log_loss(y_ho_arr, prob_ho, labels=[0, 1]))
    ll_base = float(log_loss(y_ho_arr, base_ho_arr, labels=[0, 1]))

    champion: str = (
        "LOGISTIC_REGRESSION" if brier_mod <= brier_base else "RECENCY_30D_BASELINE"
    )

    # Fit on holdout-aligned latest labeled split (t_hold -> as_of_date) before scoring live as_of_date
    if champion == "LOGISTIC_REGRESSION" and len(x_live) > 0:
        clf_final = Pipeline(
            [
                ("scaler", StandardScaler()),
                ("logreg", LogisticRegression(C=1.0, max_iter=500, random_state=42)),
            ]
        )
        clf_final.fit(x_ho, y_ho_arr)
        live_probs = clf_final.predict_proba(x_live)[:, 1].tolist()
    else:
        live_probs = list(base_live)

    high_cnt = 0
    med_cnt = 0
    low_cnt = 0
    for cid, prob in zip(live_cids, live_probs):
        if prob >= 0.55:
            bands[cid] = "HIGH"
            high_cnt += 1
        elif prob >= 0.25:
            bands[cid] = "MEDIUM"
            med_cnt += 1
        else:
            bands[cid] = "LOW"
            low_cnt += 1

    pos_rate = round(float(np.mean(y_ho_arr)) * 100.0, 2)
    return (
        RepurchaseModelBacktestSummary(
            status="EVALUATED_TEMPORAL_SPLIT",
            feature_cutoff_date=t_hold,
            holdout_end_date=as_of_date,
            train_customers_count=len(y_tr),
            holdout_customers_count=len(y_ho),
            holdout_positive_rate_pct=pos_rate,
            model_brier_score=round(brier_mod, 4),
            baseline_recency_brier_score=round(brier_base, 4),
            model_log_loss=round(ll_mod, 4),
            baseline_recency_log_loss=round(ll_base, 4),
            champion_method=champion,  # type: ignore[arg-type]
            high_propensity_customers_count=high_cnt,
            medium_propensity_customers_count=med_cnt,
            low_propensity_customers_count=low_cnt,
            note_vi=(
                "Kiểm định tách thời gian nghiêm ngặt 30 ngày không rò rỉ dữ liệu tương lai, đối chứng trực tiếp với "
                "quy tắc cơ sở theo độ trễ mua 30 ngày. Hệ thống chỉ hiển thị chi tiêu ròng lịch sử thực tế, "
                "không gán số tiền giá trị vòng đời dự đoán."
            ),
        ),
        bands,
    )


@dataclass
class _AnalyticsEngineBundle:
    coverage: CustomerDatasetCoverageProfile
    policy: CustomerPrivacyPolicy
    scope: UserLocationScope
    rfm_scoring_mode: RfmScoringMode
    segments: list[RfmSegmentSummaryItem]
    journey_stages: list[CustomerJourneyStageSummary]
    cohorts: list[CohortRetentionRow]
    kmeans_clustering: CustomerKmeansSummary
    repurchase_evaluation: RepurchaseModelBacktestSummary
    metrics_by_customer_id: dict[int, _ComputedCustomerMetrics]
    tx_by_customer_all_time: dict[int, list[_UnifiedCustomerTx]]
    loc_by_id: dict[int, OrgLocation]
    available_locations: list[CustomerLocationOption]


def _run_customer_analytics_engine(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    window_days: int | None = None,
    as_of_date: date | None = None,
    location_id: str | None = None,
) -> _AnalyticsEngineBundle:
    src_profile = resolve_sales_source_profile(settings)
    ns = src_profile.source_namespace
    data_cls = src_profile.data_classification
    is_demo = data_cls != "REAL_DATA"

    policy = ensure_customer_privacy_policy_in_tx(
        session,
        source_namespace=ns,
        actor_user_id=current_user.id,
    )
    sync_confirmed_operational_customer_links_in_tx(
        session,
        source_namespace=ns,
        default_classification=data_cls,
    )

    scope, req_loc_int, allowed_channels, loc_by_id, available_locations = (
        _resolve_scope_and_locations(
            session,
            current_user=current_user,
            source_namespace=ns,
            requested_location_id=location_id,
        )
    )

    eff_window = window_days if window_days in (90, 180, 365, 730) else policy.rfm_window_days
    if eff_window not in (90, 180, 365, 730):
        eff_window = 365

    # Subquery of SalesOrder IDs already represented by OperationalSaleOrder.linked_sales_order_id
    linked_so_subq = (
        select(OperationalSaleOrder.linked_sales_order_id)
        .where(
            OperationalSaleOrder.source_namespace == ns,
            OperationalSaleOrder.linked_sales_order_id.is_not(None),
        )
        .scalar_subquery()
    )

    # Determine effective as_of_date if omitted
    eff_as_of = as_of_date
    if eff_as_of is None:
        max_so_stmt = select(func.max(SalesOrder.order_date)).where(
            SalesOrder.source_namespace == ns,
            SalesOrder.id.not_in(linked_so_subq),
        )
        if allowed_channels is not None:
            if allowed_channels:
                max_so_stmt = max_so_stmt.where(SalesOrder.channel.in_(allowed_channels))
            else:
                max_so_stmt = max_so_stmt.where(sa_false())

        max_op_stmt = select(func.max(OperationalSaleOrder.sale_date)).where(
            OperationalSaleOrder.source_namespace == ns,
            OperationalSaleOrder.status == "CONFIRMED",
        )
        if req_loc_int is not None:
            max_op_stmt = max_op_stmt.where(OperationalSaleOrder.location_id == req_loc_int)
        elif scope.enforced and not scope.has_all_access:
            max_op_stmt = max_op_stmt.where(
                OperationalSaleOrder.location_id.in_(scope.allowed_location_ids)
            )

        max_so_d = session.scalar(max_so_stmt)
        max_op_d = session.scalar(max_op_stmt)
        candidate_dates = [d for d in (max_so_d, max_op_d) if d is not None]
        eff_as_of = max(candidate_dates) if candidate_dates else None

    window_start = (
        eff_as_of - timedelta(days=eff_window - 1) if eff_as_of is not None else None
    )

    # 1. Fast SQL aggregation for Anonymous Set 1 (Standalone SalesOrder not in customer_order_links)
    linked_standalone_so_subq = (
        select(CustomerOrderLink.sales_order_id)
        .where(
            CustomerOrderLink.source_namespace == ns,
            CustomerOrderLink.sales_order_id.is_not(None),
        )
        .scalar_subquery()
    )

    anon_so_count = 0
    anon_so_rev = Decimal("0")
    if eff_as_of is not None and window_start is not None:
        if allowed_channels is None or len(allowed_channels) > 0:
            anon_so_stmt = select(
                func.count(SalesOrder.id),
                func.coalesce(func.sum(SalesOrder.total_revenue), 0),
            ).where(
                SalesOrder.source_namespace == ns,
                SalesOrder.order_date >= window_start,
                SalesOrder.order_date <= eff_as_of,
                SalesOrder.id.not_in(linked_so_subq),
                SalesOrder.id.not_in(linked_standalone_so_subq),
            )
            if allowed_channels is not None:
                anon_so_stmt = anon_so_stmt.where(SalesOrder.channel.in_(allowed_channels))
            so_row = session.execute(anon_so_stmt).one()
            anon_so_count = int(so_row[0] or 0)
            anon_so_rev = Decimal(so_row[1] or 0)

    # 2. Fast SQL aggregation for Anonymous Set 2 (CONFIRMED OperationalSaleOrder with customer_mode='ANONYMOUS')
    anon_op_count = 0
    anon_op_net_rev = Decimal("0")
    if eff_as_of is not None and window_start is not None:
        ret_sum_subq = (
            select(
                SalesCustomerReturn.operational_sale_id.label("op_id"),
                func.coalesce(func.sum(SalesCustomerReturn.reversed_net_revenue_amount), 0).label(
                    "ret_rev"
                ),
            )
            .where(
                SalesCustomerReturn.source_namespace == ns,
                SalesCustomerReturn.status == "POSTED",
                SalesCustomerReturn.operational_sale_id.is_not(None),
                SalesCustomerReturn.return_date <= eff_as_of,
            )
            .group_by(SalesCustomerReturn.operational_sale_id)
            .subquery()
        )
        anon_op_stmt = (
            select(
                func.count(OperationalSaleOrder.id),
                func.coalesce(
                    func.sum(
                        func.greatest(
                            0,
                            OperationalSaleOrder.net_revenue_amount
                            - func.coalesce(ret_sum_subq.c.ret_rev, 0),
                        )
                    ),
                    0,
                ),
            )
            .outerjoin(ret_sum_subq, ret_sum_subq.c.op_id == OperationalSaleOrder.id)
            .where(
                OperationalSaleOrder.source_namespace == ns,
                OperationalSaleOrder.status == "CONFIRMED",
                OperationalSaleOrder.customer_mode == "ANONYMOUS",
                OperationalSaleOrder.sale_date >= window_start,
                OperationalSaleOrder.sale_date <= eff_as_of,
            )
        )
        if req_loc_int is not None:
            anon_op_stmt = anon_op_stmt.where(OperationalSaleOrder.location_id == req_loc_int)
        elif scope.enforced and not scope.has_all_access:
            anon_op_stmt = anon_op_stmt.where(
                OperationalSaleOrder.location_id.in_(scope.allowed_location_ids)
            )
        op_row = session.execute(anon_op_stmt).one()
        anon_op_count = int(op_row[0] or 0)
        anon_op_net_rev = Decimal(op_row[1] or 0)

    anonymous_orders_in_window = anon_so_count + anon_op_count
    anonymous_net_rev = anon_so_rev + anon_op_net_rev

    # 3. Load Customer Profiles & Identified Transactions (up to eff_as_of for cohort + all-time first purchase)
    all_profiles_raw = list(
        session.scalars(
            select(CustomerProfile)
            .where(CustomerProfile.source_namespace == ns)
            .order_by(CustomerProfile.id.asc())
        )
    )

    # Channel -> verified OrgLocation lookup for historical imported links
    chan_loc_map: dict[str, int] = {
        m.legacy_channel: int(m.location_id)
        for m in session.scalars(
            select(OrgChannelLocationMapping).where(
                OrgChannelLocationMapping.source_namespace == ns,
                OrgChannelLocationMapping.mapping_status == "VERIFIED",
            )
        )
    }

    tx_by_customer_all_time: dict[int, list[_UnifiedCustomerTx]] = defaultdict(list)
    return_counts_by_customer_window: dict[int, int] = defaultdict(int)

    if eff_as_of is not None and all_profiles_raw:
        # 3a. Identified OperationalSaleOrders (CONFIRMED, sale_date <= eff_as_of)
        ret_by_op: dict[int, tuple[Decimal, int, int]] = {}
        for op_id_val, rev_sum, qty_sum, ret_cnt in session.execute(
            select(
                SalesCustomerReturn.operational_sale_id,
                func.coalesce(func.sum(SalesCustomerReturn.reversed_net_revenue_amount), 0),
                func.coalesce(func.sum(SalesCustomerReturn.total_returned_qty_sold), 0),
                func.count(SalesCustomerReturn.id),
            )
            .where(
                SalesCustomerReturn.source_namespace == ns,
                SalesCustomerReturn.status == "POSTED",
                SalesCustomerReturn.operational_sale_id.is_not(None),
                SalesCustomerReturn.return_date <= eff_as_of,
            )
            .group_by(SalesCustomerReturn.operational_sale_id)
        ):
            ret_by_op[int(op_id_val)] = (
                Decimal(rev_sum or 0),
                int(qty_sum or 0),
                int(ret_cnt or 0),
            )

        ret_by_so: dict[int, tuple[Decimal, int, int]] = {
            int(so_id): (Decimal(rev_sum or 0), int(qty_sum or 0), int(ret_cnt or 0))
            for so_id, rev_sum, qty_sum, ret_cnt in session.execute(
                select(
                    CommerceOrder.synced_sales_order_id,
                    func.sum(SalesCustomerReturn.reversed_net_revenue_amount),
                    func.sum(SalesCustomerReturn.total_returned_qty_sold),
                    func.count(SalesCustomerReturn.id),
                )
                .join(CommerceOrder, CommerceOrder.id == SalesCustomerReturn.commerce_order_id)
                .where(
                    SalesCustomerReturn.source_namespace == ns,
                    SalesCustomerReturn.status == "POSTED",
                    CommerceOrder.synced_sales_order_id.is_not(None),
                    SalesCustomerReturn.return_date <= eff_as_of,
                )
                .group_by(CommerceOrder.synced_sales_order_id)
            )
        }

        op_link_stmt = (
            select(CustomerOrderLink, OperationalSaleOrder)
            .join(
                OperationalSaleOrder,
                OperationalSaleOrder.id == CustomerOrderLink.operational_sale_id,
            )
            .where(
                CustomerOrderLink.source_namespace == ns,
                OperationalSaleOrder.status == "CONFIRMED",
                OperationalSaleOrder.sale_date <= eff_as_of,
            )
        )
        if req_loc_int is not None:
            op_link_stmt = op_link_stmt.where(OperationalSaleOrder.location_id == req_loc_int)
        elif scope.enforced and not scope.has_all_access:
            op_link_stmt = op_link_stmt.where(
                OperationalSaleOrder.location_id.in_(scope.allowed_location_ids)
            )

        for lnk, op in session.execute(op_link_stmt):
            ret_rev, ret_qty, ret_cnt = ret_by_op.get(int(op.id), (Decimal("0"), 0, 0))
            net_after = max(Decimal("0"), Decimal(op.net_revenue_amount) - ret_rev)
            loc_obj = loc_by_id.get(int(op.location_id))
            tx_by_customer_all_time[int(lnk.customer_id)].append(
                _UnifiedCustomerTx(
                    customer_id=int(lnk.customer_id),
                    order_origin="OPERATIONAL_POS",
                    order_public_id=op.public_id,
                    order_code=op.sale_code,
                    order_date=op.sale_date,
                    channel_or_store_label=(
                        loc_obj.location_name if loc_obj else op.sales_channel_snapshot
                    ),
                    location_id_int=int(op.location_id),
                    location_public_id=loc_obj.public_id if loc_obj else None,
                    total_quantity=int(op.total_quantity_sold),
                    returned_qty=ret_qty,
                    gross_net_revenue_vnd=Decimal(op.net_revenue_amount),
                    returned_revenue_vnd=ret_rev,
                    net_after_return_vnd=net_after,
                    link_source=lnk.link_source,
                )
            )
            if window_start is not None and op.sale_date >= window_start and ret_cnt > 0:
                return_counts_by_customer_window[int(lnk.customer_id)] += ret_cnt

        # 3b. Identified Standalone Historical SalesOrders (operational_sale_id IS NULL and not in linked_so_subq)
        if allowed_channels is None or len(allowed_channels) > 0:
            so_link_stmt = (
                select(CustomerOrderLink, SalesOrder)
                .join(SalesOrder, SalesOrder.id == CustomerOrderLink.sales_order_id)
                .where(
                    CustomerOrderLink.source_namespace == ns,
                    CustomerOrderLink.operational_sale_id.is_(None),
                    SalesOrder.id.not_in(linked_so_subq),
                    SalesOrder.order_date <= eff_as_of,
                )
            )
            if allowed_channels is not None:
                so_link_stmt = so_link_stmt.where(SalesOrder.channel.in_(allowed_channels))
            for lnk, so in session.execute(so_link_stmt):
                resolved_loc_int = lnk.location_id or chan_loc_map.get(so.channel)
                if req_loc_int is not None and resolved_loc_int != req_loc_int:
                    continue
                if (
                    scope.enforced
                    and not scope.has_all_access
                    and resolved_loc_int not in scope.allowed_location_ids
                ):
                    continue
                loc_obj = loc_by_id.get(resolved_loc_int) if resolved_loc_int else None
                ret_rev, ret_qty, ret_cnt = ret_by_so.get(int(so.id), (Decimal("0"), 0, 0))
                if window_start is not None and so.order_date >= window_start and ret_cnt > 0:
                    return_counts_by_customer_window[int(lnk.customer_id)] += ret_cnt
                tx_by_customer_all_time[int(lnk.customer_id)].append(
                    _UnifiedCustomerTx(
                        customer_id=int(lnk.customer_id),
                        order_origin="HISTORICAL_IMPORT",
                        order_public_id=so.public_id,
                        order_code=so.external_order_id,
                        order_date=so.order_date,
                        channel_or_store_label=(
                            loc_obj.location_name if loc_obj else so.channel
                        ),
                        location_id_int=resolved_loc_int,
                        location_public_id=loc_obj.public_id if loc_obj else None,
                        total_quantity=int(so.total_quantity),
                        returned_qty=ret_qty,
                        gross_net_revenue_vnd=Decimal(so.total_revenue),
                        returned_revenue_vnd=ret_rev,
                        net_after_return_vnd=max(Decimal("0"), Decimal(so.total_revenue) - ret_rev),
                        link_source=lnk.link_source,
                    )
                )

    # Filter profiles visible within ORG-45 scope & requested_location_id
    scoped_profiles: list[CustomerProfile] = []
    for prof in all_profiles_raw:
        cid = int(prof.id)
        has_scoped_tx = len(tx_by_customer_all_time.get(cid, ())) > 0
        if req_loc_int is not None:
            if prof.home_location_id != req_loc_int and not has_scoped_tx:
                continue
        elif scope.enforced and not scope.has_all_access:
            if (
                prof.home_location_id not in scope.allowed_location_ids
                and not has_scoped_tx
            ):
                continue
        scoped_profiles.append(prof)

    # Compute per-customer metrics
    metrics_by_cid: dict[int, _ComputedCustomerMetrics] = {}
    identified_orders_in_window = 0
    identified_net_rev_in_window = Decimal("0")
    opted_out_count = 0
    anonymized_count = 0

    eligible_for_rfm: list[_ComputedCustomerMetrics] = []

    for prof in scoped_profiles:
        cid = int(prof.id)
        if prof.privacy_status == "OPTED_OUT_ANALYTICS":
            opted_out_count += 1
        elif prof.privacy_status == "ANONYMIZED":
            anonymized_count += 1

        all_txs = sorted(
            tx_by_customer_all_time.get(cid, ()),
            key=lambda t: (t.order_date, t.order_code),
        )
        win_txs = (
            [t for t in all_txs if window_start is not None and t.order_date >= window_start]
            if window_start is not None
            else []
        )

        identified_orders_in_window += len(win_txs)
        win_net_spend = sum((t.net_after_return_vnd for t in win_txs), Decimal("0"))
        win_gross_spend = sum((t.gross_net_revenue_vnd for t in win_txs), Decimal("0"))
        win_ret_spend = sum((t.returned_revenue_vnd for t in win_txs), Decimal("0"))
        identified_net_rev_in_window += win_net_spend

        effective_all = [
            t for t in all_txs if t.net_after_return_vnd > 0 or (t.total_quantity - t.returned_qty) > 0
        ]
        effective_win = [
            t for t in win_txs if t.net_after_return_vnd > 0 or (t.total_quantity - t.returned_qty) > 0
        ]

        first_d = effective_all[0].order_date if effective_all else (all_txs[0].order_date if all_txs else None)
        last_d = effective_win[-1].order_date if effective_win else (effective_all[-1].order_date if effective_all else None)
        cohort_m = _month_str(first_d) if first_d is not None else None
        rec_days = (
            (eff_as_of - last_d).days
            if (eff_as_of is not None and last_d is not None)
            else None
        )

        distinct_eff_dates = sorted({t.order_date for t in effective_all})
        avg_gap: float | None = None
        max_gap = 0
        if len(distinct_eff_dates) >= 2:
            gaps = [
                (distinct_eff_dates[i] - distinct_eff_dates[i - 1]).days
                for i in range(1, len(distinct_eff_dates))
            ]
            avg_gap = round(sum(gaps) / float(len(gaps)), 1)
            max_gap = max(gaps)

        eff_cnt = len(effective_win)
        avg_aov = (
            (win_net_spend / Decimal(eff_cnt)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            if eff_cnt > 0
            else None
        )
        home_loc = loc_by_id.get(int(prof.home_location_id)) if prof.home_location_id else None

        cm = _ComputedCustomerMetrics(
            profile=prof,
            home_location_public_id=home_loc.public_id if home_loc else None,
            home_location_name=home_loc.location_name if home_loc else None,
            first_purchase_date=first_d,
            last_purchase_date=last_d,
            cohort_month=cohort_m,
            recency_days=rec_days,
            confirmed_orders_count=len(win_txs),
            effective_orders_count=eff_cnt,
            returns_count=return_counts_by_customer_window.get(cid, 0),
            gross_spend_vnd=win_gross_spend,
            returned_amount_vnd=win_ret_spend,
            realized_net_spend_vnd=win_net_spend,
            avg_net_order_value_vnd=avg_aov,
            avg_interpurchase_days=avg_gap,
            max_interpurchase_gap_days=max_gap,
        )

        if prof.privacy_status != "ACTIVE" or not policy.allow_behavioral_segmentation:
            cm.segment_code = "OPTED_OUT_OR_ANONYMIZED"
            cm.journey_stage = "INACTIVE_NO_ORDERS"
        elif len(win_txs) == 0:
            cm.segment_code = "NO_PURCHASE_IN_WINDOW"
            cm.journey_stage = (
                "LAPSED"
                if (rec_days is not None and rec_days >= policy.lapsed_inactivity_days)
                else "INACTIVE_NO_ORDERS"
            )
        elif win_net_spend <= 0 or eff_cnt == 0:
            cm.segment_code = "RETURNED_ONLY"
            cm.journey_stage = "RETURNED_ONLY"
        else:
            eligible_for_rfm.append(cm)

        metrics_by_cid[cid] = cm

    # 4. Compute RFM Quintiles & Segments over eligible ACTIVE customers
    n_elig = len(eligible_for_rfm)
    if n_elig == 0:
        rfm_mode: RfmScoringMode = "NO_ELIGIBLE_CUSTOMERS"
    elif n_elig < 5:
        rfm_mode = "SMALL_SAMPLE_FIXED_THRESHOLD"
    else:
        rfm_mode = "QUINTILE_MIDPOINT_RANK"

    if n_elig > 0:
        r_vals = [float(c.recency_days or 0) for c in eligible_for_rfm]
        f_vals = [float(c.effective_orders_count) for c in eligible_for_rfm]
        m_vals = [float(c.realized_net_spend_vnd) for c in eligible_for_rfm]

        r_scores = _compute_midpoint_quintile_scores(r_vals, higher_is_better=False)
        f_scores = _compute_midpoint_quintile_scores(f_vals, higher_is_better=True)
        m_scores = _compute_midpoint_quintile_scores(m_vals, higher_is_better=True)

        is_small = rfm_mode == "SMALL_SAMPLE_FIXED_THRESHOLD"
        for idx, cm in enumerate(eligible_for_rfm):
            cm.r_score = r_scores[idx]
            cm.f_score = f_scores[idx]
            cm.m_score = m_scores[idx]
            cm.segment_code = _classify_rfm_segment(
                r_score=cm.r_score,
                f_score=cm.f_score,
                m_score=cm.m_score,
                recency_days=cm.recency_days or 0,
                frequency_orders=cm.effective_orders_count,
                at_risk_days=policy.at_risk_inactivity_days,
                lapsed_days=policy.lapsed_inactivity_days,
                small_sample=is_small,
            )
            cm.journey_stage = _classify_journey_stage(
                recency_days=cm.recency_days or 0,
                effective_orders_count=cm.effective_orders_count,
                max_interpurchase_gap_days=cm.max_interpurchase_gap_days,
                at_risk_days=policy.at_risk_inactivity_days,
                lapsed_days=policy.lapsed_inactivity_days,
            )

    # 5. Temporal Repurchase Backtest + Propensity Band Assignment
    active_opt_in_profiles = [
        p for p in scoped_profiles if p.privacy_status == "ACTIVE"
    ]
    repurchase_eval, propensity_bands = _evaluate_temporal_repurchase_propensity(
        active_profiles=active_opt_in_profiles,
        tx_by_customer_all_time=tx_by_customer_all_time,
        as_of_date=eff_as_of,
        allow_segmentation=policy.allow_behavioral_segmentation,
    )
    for cid, band in propensity_bands.items():
        if cid in metrics_by_cid:
            metrics_by_cid[cid].repurchase_30d_band = band

    # 6. Aggregate RFM Segment Summaries
    seg_buckets: dict[CustomerSegmentCode, list[_ComputedCustomerMetrics]] = defaultdict(list)
    for cm in metrics_by_cid.values():
        seg_buckets[cm.segment_code].append(cm)

    denom_customers = sum(len(seg_buckets[code]) for code in ORDERED_REPORTED_SEGMENTS)
    denom_spend = sum(
        (
            sum((c.realized_net_spend_vnd for c in seg_buckets[code]), Decimal("0"))
            for code in ORDERED_REPORTED_SEGMENTS
        ),
        Decimal("0"),
    )

    segment_items: list[RfmSegmentSummaryItem] = []
    for code in ORDERED_REPORTED_SEGMENTS:
        members = seg_buckets[code]
        cnt = len(members)
        if cnt == 0 and code == "RETURNED_ONLY":
            continue
        lbl, desc = SEGMENT_META_VI[code]
        tot_ord = sum(m.effective_orders_count for m in members)
        tot_sp = sum((m.realized_net_spend_vnd for m in members), Decimal("0"))
        avg_rec = (
            round(sum(float(m.recency_days or 0) for m in members) / cnt, 1)
            if cnt > 0 and any(m.recency_days is not None for m in members)
            else None
        )
        avg_freq = round(tot_ord / float(cnt), 2) if cnt > 0 else None
        avg_sp = (
            _fmt_int_vnd((tot_sp / Decimal(cnt)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            if cnt > 0
            else None
        )
        segment_items.append(
            RfmSegmentSummaryItem(
                segment_code=code,
                segment_label_vi=lbl,
                description_vi=desc,
                customer_count=cnt,
                customer_share_pct=(
                    round(cnt * 100.0 / denom_customers, 2) if denom_customers > 0 else 0.0
                ),
                total_orders_count=tot_ord,
                net_spend_after_returns_vnd=_fmt_int_vnd(tot_sp),
                revenue_share_pct=(
                    round(float(tot_sp) * 100.0 / float(denom_spend), 2)
                    if denom_spend > 0
                    else 0.0
                ),
                avg_recency_days=avg_rec,
                avg_frequency_orders=avg_freq,
                avg_net_spend_vnd=avg_sp,
            )
        )

    # 7. Aggregate Customer Journey Summaries
    journey_buckets: dict[CustomerJourneyStage, list[_ComputedCustomerMetrics]] = defaultdict(list)
    for cm in metrics_by_cid.values():
        if cm.journey_stage in ORDERED_JOURNEY_STAGES:
            journey_buckets[cm.journey_stage].append(cm)
    denom_j = sum(len(v) for v in journey_buckets.values())
    journey_items: list[CustomerJourneyStageSummary] = []
    for st_code in ORDERED_JOURNEY_STAGES:
        members = journey_buckets[st_code]
        if len(members) == 0 and st_code == "RETURNED_ONLY":
            continue
        sp = sum((m.realized_net_spend_vnd for m in members), Decimal("0"))
        journey_items.append(
            CustomerJourneyStageSummary(
                stage_code=st_code,
                stage_label_vi=JOURNEY_LABELS_VI[st_code],
                customer_count=len(members),
                customer_share_pct=round(len(members) * 100.0 / denom_j, 2) if denom_j > 0 else 0.0,
                net_spend_after_returns_vnd=_fmt_int_vnd(sp),
            )
        )

    # 8. Build Cohort Retention Matrix (up to latest 12 acquisition months <= as_of_month)
    cohort_rows: list[CohortRetentionRow] = []
    if eff_as_of is not None and policy.allow_behavioral_segmentation:
        as_of_ym = _month_str(eff_as_of)
        by_cohort: dict[str, list[tuple[int, list[_UnifiedCustomerTx]]]] = defaultdict(list)
        for prof in active_opt_in_profiles:
            cid = int(prof.id)
            eff_txs = [
                t
                for t in tx_by_customer_all_time.get(cid, ())
                if t.net_after_return_vnd > 0 and t.order_date <= eff_as_of
            ]
            if not eff_txs:
                continue
            c_ym = _month_str(min(t.order_date for t in eff_txs))
            by_cohort[c_ym].append((cid, eff_txs))

        recent_cohort_months = sorted(by_cohort.keys())[-12:]
        for c_ym in recent_cohort_months:
            cohort_members = by_cohort[c_ym]
            c_size = len(cohort_members)
            if c_size == 0:
                continue
            max_obs_offset = _month_diff(c_ym, as_of_ym)
            m0_rev = Decimal("0")
            cum_rev = Decimal("0")
            repeat_ever = 0

            active_by_offset: dict[int, set[int]] = defaultdict(set)
            rev_by_offset: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))

            for cid, eff_txs in cohort_members:
                if len(eff_txs) >= 2:
                    repeat_ever += 1
                for tx in eff_txs:
                    cum_rev += tx.net_after_return_vnd
                    off = _month_diff(c_ym, _month_str(tx.order_date))
                    if off == 0:
                        m0_rev += tx.net_after_return_vnd
                    if 0 <= off <= 11:
                        active_by_offset[off].add(cid)
                        rev_by_offset[off] += tx.net_after_return_vnd

            cells: list[CohortRetentionCell] = []
            for off in range(12):
                target_ym = _add_months(c_ym, off)
                if off > max_obs_offset:
                    cells.append(
                        CohortRetentionCell(
                            month_offset=off,
                            target_month=target_ym,
                            is_observed=False,
                            active_customers=None,
                            retention_pct=None,
                            net_revenue_vnd=None,
                        )
                    )
                else:
                    act_cnt = len(active_by_offset.get(off, set()))
                    cells.append(
                        CohortRetentionCell(
                            month_offset=off,
                            target_month=target_ym,
                            is_observed=True,
                            active_customers=act_cnt,
                            retention_pct=round(act_cnt * 100.0 / c_size, 2),
                            net_revenue_vnd=_fmt_int_vnd(rev_by_offset[off]),
                        )
                    )

            cohort_rows.append(
                CohortRetentionRow(
                    cohort_month=c_ym,
                    cohort_size=c_size,
                    initial_month_net_revenue_vnd=_fmt_int_vnd(m0_rev),
                    cumulative_net_revenue_vnd=_fmt_int_vnd(cum_rev),
                    repeat_customers_ever=repeat_ever,
                    repeat_rate_ever_pct=round(repeat_ever * 100.0 / c_size, 2),
                    cells=cells,
                )
            )

    # 9. K-Means Behavioral Clustering
    kmeans_summary = _build_kmeans_summary(
        eligible_for_rfm,
        allow_segmentation=policy.allow_behavioral_segmentation,
    )

    # 10. Dataset Coverage & Returning Customer Summary
    total_orders = identified_orders_in_window + anonymous_orders_in_window
    total_net_rev = identified_net_rev_in_window + anonymous_net_rev
    id_ord_pct = (
        round(identified_orders_in_window * 100.0 / total_orders, 2)
        if total_orders > 0
        else None
    )
    anon_ord_pct = (
        round(anonymous_orders_in_window * 100.0 / total_orders, 2)
        if total_orders > 0
        else None
    )
    id_rev_pct = (
        round(float(identified_net_rev_in_window) * 100.0 / float(total_net_rev), 2)
        if total_net_rev > 0
        else None
    )

    active_identified_in_win = n_elig
    returning_in_win = sum(
        1 for c in eligible_for_rfm if c.effective_orders_count >= 2
    )
    returning_rate = (
        round(returning_in_win * 100.0 / active_identified_in_win, 2)
        if active_identified_in_win > 0
        else None
    )

    if total_orders == 0:
        cov_status: CustomerCoverageStatus = "NO_TRANSACTIONS"
        cov_note = "Chưa có giao dịch bán hàng trong cửa sổ thời gian và phạm vi chi nhánh đang chọn."
    elif identified_orders_in_window == 0:
        cov_status = "ANONYMOUS_ONLY"
        cov_note = (
            f"Toàn bộ {total_orders:,}".replace(",", ".")
            + " đơn hàng trong kỳ là giao dịch khách lẻ không gắn mã khách hàng. "
            "Hệ thống giữ nguyên bản chất bán ẩn danh, không tự suy danh tính từ tên hiển thị; "
            "khi thu ngân gắn mã khách hàng trên đơn bán mới, chỉ số mua lặp lại sẽ tự động cập nhật."
        )
    elif (id_ord_pct or 0.0) < 50.0:
        cov_status = "PARTIAL_IDENTIFIED"
        cov_note = (
            f"Đơn hàng gắn mã khách hàng chiếm {id_ord_pct:.2f}% tổng đơn trong kỳ ".replace(".", ",")
            + "(phần còn lại là khách mua lẻ không định danh). Tỷ lệ quay lại và phân nhóm chỉ tính trên phần giao dịch đã định danh."
        )
    else:
        cov_status = "HIGH_IDENTIFIED"
        cov_note = (
            f"Độ phủ đơn hàng có mã khách hàng đạt {id_ord_pct:.2f}% ".replace(".", ",")
            + "tổng giao dịch trong kỳ; các đơn khách lẻ không định danh vẫn được tách riêng minh bạch."
        )

    coverage = CustomerDatasetCoverageProfile(
        source_namespace=ns,
        data_classification=data_cls,  # type: ignore[arg-type]
        is_demo=is_demo,
        currency="VND",
        as_of_date=eff_as_of,
        window_days=eff_window,
        window_start_date=window_start,
        total_orders_in_window=total_orders,
        identified_orders_in_window=identified_orders_in_window,
        anonymous_orders_in_window=anonymous_orders_in_window,
        identified_order_share_pct=id_ord_pct,
        anonymous_order_share_pct=anon_ord_pct,
        total_net_revenue_after_returns_vnd=_fmt_int_vnd(total_net_rev),
        identified_net_revenue_after_returns_vnd=_fmt_int_vnd(identified_net_rev_in_window),
        anonymous_net_revenue_after_returns_vnd=_fmt_int_vnd(anonymous_net_rev),
        identified_revenue_share_pct=id_rev_pct,
        total_registered_profiles=len(scoped_profiles),
        active_identified_customers_in_window=active_identified_in_win,
        returning_customers_in_window=returning_in_win,
        returning_customer_rate_pct=returning_rate,
        opted_out_customers_count=opted_out_count,
        anonymized_customers_count=anonymized_count,
        coverage_status=cov_status,
        coverage_note_vi=cov_note,
    )

    return _AnalyticsEngineBundle(
        coverage=coverage,
        policy=policy,
        scope=scope,
        rfm_scoring_mode=rfm_mode,
        segments=segment_items,
        journey_stages=journey_items,
        cohorts=cohort_rows,
        kmeans_clustering=kmeans_summary,
        repurchase_evaluation=repurchase_eval,
        metrics_by_customer_id=metrics_by_cid,
        tx_by_customer_all_time=tx_by_customer_all_time,
        loc_by_id=loc_by_id,
        available_locations=available_locations,
    )


def sa_false():
    return text("false")


def _resolve_actor_names(
    session: Session,
    user_ids: Iterable[int | None],
) -> dict[int, str]:
    clean = sorted({uid for uid in user_ids if uid is not None})
    if not clean:
        return {}
    return {
        int(u.id): u.display_name
        for u in session.scalars(select(AuthUser).where(AuthUser.id.in_(clean)))
    }


def _to_privacy_event_views(
    session: Session,
    events: Sequence[CustomerPrivacyEvent],
) -> list[CustomerPrivacyEventView]:
    names = _resolve_actor_names(session, (e.actor_user_id for e in events))
    return [
        CustomerPrivacyEventView(
            event_id=e.public_id,
            customer_code_snapshot=e.customer_code_snapshot,
            event_type=e.event_type,
            reason_note=e.reason_note,
            affected_count=e.affected_count,
            actor_display_name=(
                names.get(e.actor_user_id) if e.actor_user_id is not None else None
            ),
            created_at=e.created_at,
        )
        for e in events
    ]


def _format_directory_item(
    cm: _ComputedCustomerMetrics,
    *,
    pii: CustomerPiiIdentity | None,
    can_view_pii: bool,
    reveal_unmasked_pii: bool,
    mask_pii_by_default: bool,
) -> CustomerDirectoryItem:
    prof = cm.profile
    seg_lbl, _ = SEGMENT_META_VI[cm.segment_code]
    j_lbl = JOURNEY_LABELS_VI[cm.journey_stage]

    if prof.privacy_status == "ANONYMIZED":
        ext_disp = "Đã ẩn danh vĩnh viễn"
        name_disp = f"Hồ sơ ẩn danh ({prof.customer_code})"
        phone_disp = None
        email_disp = None
    elif not can_view_pii:
        # Strict PII firewall for roles without customers:view_pii (e.g. analyst)
        ext_disp = prof.customer_code
        name_disp = f"Khách hàng {prof.customer_code}"
        phone_disp = None
        email_disp = None
    elif reveal_unmasked_pii or not mask_pii_by_default:
        ext_disp = prof.external_customer_ref
        name_disp = (
            pii.full_name
            if (pii and pii.full_name)
            else f"Khách hàng {prof.customer_code}"
        )
        phone_disp = pii.phone if pii else None
        email_disp = pii.email if pii else None
    else:
        ext_disp = prof.external_customer_ref
        name_disp = mask_name_value(
            pii.full_name if pii else None,
            prof.customer_code,
        )
        phone_disp = pii.phone_masked if pii else None
        email_disp = pii.email_masked if pii else None

    return CustomerDirectoryItem(
        customer_id=prof.public_id,
        customer_code=prof.customer_code,
        external_customer_ref_display=ext_disp,
        display_name_masked_or_plain=name_disp,
        phone_display=phone_disp,
        email_display=email_disp,
        home_location_id=cm.home_location_public_id,
        home_location_name=cm.home_location_name,
        acquisition_channel=prof.acquisition_channel,
        privacy_status=prof.privacy_status,  # type: ignore[arg-type]
        consent_status=prof.consent_status,  # type: ignore[arg-type]
        profile_origin=prof.profile_origin,  # type: ignore[arg-type]
        first_purchase_date=cm.first_purchase_date,
        last_purchase_date=cm.last_purchase_date,
        cohort_month=cm.cohort_month,
        recency_days=cm.recency_days,
        confirmed_orders_count=cm.confirmed_orders_count,
        effective_orders_count=cm.effective_orders_count,
        returns_count=cm.returns_count,
        gross_spend_vnd=_fmt_int_vnd(cm.gross_spend_vnd),
        returned_amount_vnd=_fmt_int_vnd(cm.returned_amount_vnd),
        realized_net_spend_vnd=_fmt_int_vnd(cm.realized_net_spend_vnd),
        avg_net_order_value_vnd=(
            _fmt_int_vnd(cm.avg_net_order_value_vnd)
            if cm.avg_net_order_value_vnd is not None
            else None
        ),
        r_score=cm.r_score,
        f_score=cm.f_score,
        m_score=cm.m_score,
        segment_code=cm.segment_code,
        segment_label_vi=seg_lbl,
        journey_stage=cm.journey_stage,
        journey_label_vi=j_lbl,
        repurchase_30d_band=cm.repurchase_30d_band,
        created_at=prof.created_at,
    )


# --- Public Service Functions ---


def get_customer_analytics_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    window_days: int | None = None,
    as_of_date: date | None = None,
    location_id: str | None = None,
) -> CustomerAnalyticsWorkspaceResponse:
    bundle = _run_customer_analytics_engine(
        session,
        settings=settings,
        current_user=current_user,
        window_days=window_days,
        as_of_date=as_of_date,
        location_id=location_id,
    )
    ns = bundle.coverage.source_namespace
    can_priv_admin = (
        "customers:privacy_admin" in current_user.permissions
        and (not bundle.scope.enforced or bundle.scope.has_all_access)
    )
    perms = CustomerPermissionsContext(
        can_view_customers="customers:view" in current_user.permissions,
        can_manage_customers="customers:manage" in current_user.permissions,
        can_view_pii="customers:view_pii" in current_user.permissions,
        can_manage_privacy_policy=can_priv_admin,
        location_access_mode=bundle.scope.location_access_mode,
    )

    recent_events: list[CustomerPrivacyEventView] = []
    if perms.can_manage_customers or perms.can_manage_privacy_policy:
        ev_rows = list(
            session.scalars(
                select(CustomerPrivacyEvent)
                .where(CustomerPrivacyEvent.source_namespace == ns)
                .order_by(
                    CustomerPrivacyEvent.created_at.desc(),
                    CustomerPrivacyEvent.id.desc(),
                )
                .limit(20)
            )
        )
        recent_events = _to_privacy_event_views(session, ev_rows)

    session.commit()
    return CustomerAnalyticsWorkspaceResponse(
        coverage=bundle.coverage,
        privacy_policy=_to_policy_public(bundle.policy),
        permissions=perms,
        rfm_scoring_mode=bundle.rfm_scoring_mode,
        rfm_formula_version=RFM_FORMULA_VERSION,
        segments=bundle.segments,
        journey_stages=bundle.journey_stages,
        cohorts=bundle.cohorts,
        kmeans_clustering=bundle.kmeans_clustering,
        repurchase_evaluation=bundle.repurchase_evaluation,
        available_locations=bundle.available_locations,
        recent_privacy_events=recent_events,
    )


def get_customer_overview_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    window_days: int | None = None,
    as_of_date: date | None = None,
    location_id: str | None = None,
) -> CustomerOverviewSummaryResponse:
    bundle = _run_customer_analytics_engine(
        session,
        settings=settings,
        current_user=current_user,
        window_days=window_days,
        as_of_date=as_of_date,
        location_id=location_id,
    )
    non_zero_segments = [s for s in bundle.segments if s.customer_count > 0][:4]
    at_risk_cnt = sum(
        s.customer_count
        for s in bundle.segments
        if s.segment_code in ("AT_RISK", "HIBERNATING")
    )
    active_repeat_cnt = sum(
        j.customer_count
        for j in bundle.journey_stages
        if j.stage_code in ("ACTIVE_REPEAT", "REACTIVATED")
    )

    latest_c_month: str | None = None
    latest_c_m1: float | None = None
    for crow in reversed(bundle.cohorts):
        if len(crow.cells) > 1 and crow.cells[1].is_observed:
            latest_c_month = crow.cohort_month
            latest_c_m1 = crow.cells[1].retention_pct
            break

    session.commit()
    return CustomerOverviewSummaryResponse(
        coverage=bundle.coverage,
        rfm_scoring_mode=bundle.rfm_scoring_mode,
        top_segments=non_zero_segments,
        active_repeat_customers_count=active_repeat_cnt,
        at_risk_or_hibernating_count=at_risk_cnt,
        latest_cohort_month=latest_c_month,
        latest_cohort_m1_retention_pct=latest_c_m1,
    )


def list_customers_directory(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    window_days: int | None = None,
    as_of_date: date | None = None,
    location_id: str | None = None,
    segment_filter: str | None = None,
    privacy_status_filter: str | None = None,
    search_q: str | None = None,
    page: int = 1,
    page_size: int = 20,
    token_hash: str | None = None,
) -> CustomerDirectoryResponse:
    bundle = _run_customer_analytics_engine(
        session,
        settings=settings,
        current_user=current_user,
        window_days=window_days,
        as_of_date=as_of_date,
        location_id=location_id,
    )
    can_view_pii = "customers:view_pii" in current_user.permissions
    ns = bundle.coverage.source_namespace

    pii_by_cid: dict[int, CustomerPiiIdentity] = {}
    if can_view_pii and bundle.metrics_by_customer_id:
        for p_row in session.scalars(
            select(CustomerPiiIdentity).where(
                CustomerPiiIdentity.source_namespace == ns,
                CustomerPiiIdentity.customer_id.in_(list(bundle.metrics_by_customer_id.keys())),
            )
        ):
            pii_by_cid[int(p_row.customer_id)] = p_row

    q_norm = (search_q or "").strip().lower()
    seg_norm = (segment_filter or "").strip().upper()
    priv_norm = (privacy_status_filter or "").strip().upper()

    filtered: list[_ComputedCustomerMetrics] = []
    for cid, cm in bundle.metrics_by_customer_id.items():
        if seg_norm and seg_norm != "ALL" and cm.segment_code != seg_norm:
            continue
        if priv_norm and priv_norm != "ALL" and cm.profile.privacy_status != priv_norm:
            continue
        if q_norm:
            haystack = [cm.profile.customer_code.lower()]
            if can_view_pii and cm.profile.privacy_status != "ANONYMIZED":
                haystack.append(cm.profile.external_customer_ref.lower())
                pii_row = pii_by_cid.get(cid)
                if pii_row is not None:
                    if pii_row.full_name:
                        haystack.append(pii_row.full_name.lower())
                    if pii_row.phone_masked:
                        haystack.append(pii_row.phone_masked.lower())
            if not any(q_norm in token for token in haystack):
                continue
        filtered.append(cm)

    filtered.sort(
        key=lambda c: (
            c.realized_net_spend_vnd,
            c.effective_orders_count,
            c.profile.id,
        ),
        reverse=True,
    )

    total = len(filtered)
    offset = (page - 1) * page_size
    sliced = filtered[offset : offset + page_size]

    unmasked_in_directory = bool(can_view_pii and not bundle.policy.mask_pii_by_default)
    if unmasked_in_directory and sliced:
        from app.modules.identity.abac import enforce_abac_access
        from app.modules.audit.writer import record_central_audit_event_safe

        enforce_abac_access(
            session,
            settings=settings,
            current_user=current_user,
            resource_domain="SENSITIVE_PII",
            action_scope="READ",
            token_hash=token_hash,
        )
        _record_privacy_event_in_tx(
            session,
            source_namespace=ns,
            event_type="PII_REVEALED",
            actor_user_id=current_user.id,
            customer_id=None,
            customer_code_snapshot=f"PAGE_{page}_COUNT_{len(sliced)}",
            reason_note="Hiển thị danh bạ không che giấu mặc định theo chính sách riêng tư",
        )
        record_central_audit_event_safe(
            session,
            source_namespace=ns,
            event_domain="DATA_PRIVACY",
            event_action="CUSTOMER_DIRECTORY_PII_REVEALED",
            severity="WARNING",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="CUSTOMER_PII",
            target_id=f"directory:p{page}",
            outcome="SUCCEEDED",
            summary_vi=f"Xem {len(sliced)} dòng danh bạ khách hàng không che giấu mặc định.",
            details={"page": page, "count": len(sliced)},
        )

    items = [
        _format_directory_item(
            cm,
            pii=pii_by_cid.get(int(cm.profile.id)),
            can_view_pii=can_view_pii,
            reveal_unmasked_pii=unmasked_in_directory,
            mask_pii_by_default=bundle.policy.mask_pii_by_default,
        )
        for cm in sliced
    ]
    session.commit()
    return CustomerDirectoryResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        as_of_date=bundle.coverage.as_of_date,
        window_days=bundle.coverage.window_days,
        pii_masked=not unmasked_in_directory,
    )


def get_customer_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    customer_public_id: str,
    reveal_pii: bool = False,
    window_days: int | None = None,
    as_of_date: date | None = None,
    token_hash: str | None = None,
) -> CustomerDetailResponse:
    src_profile = resolve_sales_source_profile(settings)
    ns = src_profile.source_namespace

    target = session.scalar(
        select(CustomerProfile).where(
            CustomerProfile.source_namespace == ns,
            CustomerProfile.public_id == customer_public_id,
        )
    )
    if target is None:
        raise CustomerNotFoundError()

    can_view_pii = "customers:view_pii" in current_user.permissions
    if reveal_pii and not can_view_pii:
        raise RolePermissionDeniedError(
            "Tài khoản hiện tại không được cấp quyền xem thông tin cá nhân chi tiết của khách hàng."
        )

    bundle = _run_customer_analytics_engine(
        session,
        settings=settings,
        current_user=current_user,
        window_days=window_days,
        as_of_date=as_of_date,
    )
    cid = int(target.id)
    if cid not in bundle.metrics_by_customer_id:
        # Customer belongs outside the user's permitted ORG-45 location scope!
        raise LocationAccessDeniedError(
            "Hồ sơ khách hàng này thuộc đơn vị nằm ngoài phạm vi chi nhánh được phân quyền."
        )

    cm = bundle.metrics_by_customer_id[cid]
    pii_row: CustomerPiiIdentity | None = None
    if can_view_pii and target.privacy_status != "ANONYMIZED":
        pii_row = session.scalar(
            select(CustomerPiiIdentity).where(CustomerPiiIdentity.customer_id == cid)
        )

    effective_reveal_request = bool(reveal_pii or not bundle.policy.mask_pii_by_default)
    actually_revealed = bool(
        effective_reveal_request
        and can_view_pii
        and target.privacy_status != "ANONYMIZED"
        and pii_row is not None
    )
    if actually_revealed:
        if not reveal_pii:
            from app.modules.identity.abac import enforce_abac_access

            enforce_abac_access(
                session,
                settings=settings,
                current_user=current_user,
                resource_domain="SENSITIVE_PII",
                action_scope="READ",
                token_hash=token_hash,
            )
        _record_privacy_event_in_tx(
            session,
            source_namespace=ns,
            event_type="PII_REVEALED",
            actor_user_id=current_user.id,
            customer_id=cid,
            customer_code_snapshot=target.customer_code,
            reason_note="Mở xem chi tiết thông tin liên hệ trên hồ sơ khách hàng",
        )
        from app.modules.audit.writer import record_central_audit_event_safe

        record_central_audit_event_safe(
            session,
            source_namespace=ns,
            event_domain="DATA_PRIVACY",
            event_action="CUSTOMER_PII_REVEALED",
            severity="WARNING",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="CUSTOMER_PII",
            target_id=target.public_id,
            outcome="SUCCEEDED",
            summary_vi=f"Mở xem thông tin liên hệ khách hàng {target.customer_code}.",
            details={"customer_code": target.customer_code},
        )

    dir_item = _format_directory_item(
        cm,
        pii=pii_row,
        can_view_pii=can_view_pii,
        reveal_unmasked_pii=actually_revealed,
        mask_pii_by_default=bundle.policy.mask_pii_by_default,
    )

    all_txs = sorted(
        bundle.tx_by_customer_all_time.get(cid, ()),
        key=lambda t: (t.order_date, t.order_code),
        reverse=True,
    )
    order_items = [
        CustomerOrderHistoryItem(
            order_origin=tx.order_origin,  # type: ignore[arg-type]
            order_public_id=tx.order_public_id,
            order_code=tx.order_code,
            order_date=tx.order_date,
            channel_or_store_label=tx.channel_or_store_label,
            location_id=tx.location_public_id,
            total_quantity=tx.total_quantity,
            net_revenue_vnd=_fmt_int_vnd(tx.gross_net_revenue_vnd),
            returned_revenue_vnd=_fmt_int_vnd(tx.returned_revenue_vnd),
            net_after_return_vnd=_fmt_int_vnd(tx.net_after_return_vnd),
            link_source=tx.link_source,
        )
        for tx in all_txs[:50]
    ]

    # Load return documents linked to this customer's operational orders within permitted scope
    op_pub_ids = [tx.order_public_id for tx in all_txs if tx.order_origin == "OPERATIONAL_POS"]
    return_items: list[CustomerReturnHistoryItem] = []
    if op_pub_ids:
        ret_stmt = (
            select(SalesCustomerReturn, OperationalSaleOrder.sale_code)
            .join(
                OperationalSaleOrder,
                OperationalSaleOrder.id == SalesCustomerReturn.operational_sale_id,
            )
            .where(
                SalesCustomerReturn.source_namespace == ns,
                SalesCustomerReturn.status == "POSTED",
                OperationalSaleOrder.public_id.in_(op_pub_ids),
            )
            .order_by(SalesCustomerReturn.return_date.desc(), SalesCustomerReturn.id.desc())
            .limit(30)
        )
        for r_doc, s_code in session.execute(ret_stmt):
            return_items.append(
                CustomerReturnHistoryItem(
                    return_id=r_doc.public_id,
                    return_code=r_doc.return_code,
                    sale_code=s_code,
                    return_date=r_doc.return_date,
                    return_reason_category=r_doc.return_reason_category,
                    returned_qty_sold=r_doc.total_returned_qty_sold,
                    reversed_net_revenue_vnd=_fmt_int_vnd(r_doc.reversed_net_revenue_amount),
                    refund_amount_vnd=_fmt_int_vnd(r_doc.refund_amount),
                )
            )

    priv_events = _to_privacy_event_views(
        session,
        list(
            session.scalars(
                select(CustomerPrivacyEvent)
                .where(
                    CustomerPrivacyEvent.source_namespace == ns,
                    CustomerPrivacyEvent.customer_id == cid,
                )
                .order_by(
                    CustomerPrivacyEvent.created_at.desc(),
                    CustomerPrivacyEvent.id.desc(),
                )
                .limit(20)
            )
        ),
    )

    addr_disp: str | None = None
    if can_view_pii and target.privacy_status != "ANONYMIZED" and pii_row:
        addr_disp = pii_row.address_region

    session.commit()
    return CustomerDetailResponse(
        profile=dir_item,
        pii_revealed=actually_revealed,
        address_region_display=addr_disp,
        note=target.note if target.privacy_status != "ANONYMIZED" else None,
        opted_out_at=target.opted_out_at,
        anonymized_at=target.anonymized_at,
        is_predictive_clv=False,
        avg_interpurchase_days=cm.avg_interpurchase_days,
        orders=order_items,
        returns=return_items,
        privacy_events=priv_events,
    )


def create_customer_profile(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateCustomerProfileRequest,
) -> CustomerDetailResponse:
    src_profile = resolve_sales_source_profile(settings)
    ns = src_profile.source_namespace
    data_cls = src_profile.data_classification

    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    home_loc_int: int | None = None
    if payload.home_location_id:
        assert_location_id_permitted(scope, payload.home_location_id)
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == payload.home_location_id,
            )
        )
        if loc is None or loc.is_system_unknown or loc.status != "ACTIVE":
            raise InvalidCustomerOperationError("Cửa hàng quản lý hồ sơ không hợp lệ.")
        home_loc_int = int(loc.id)
    elif scope.enforced and not scope.has_all_access:
        if len(scope.allowed_location_ids) == 1:
            home_loc_int = int(scope.allowed_location_ids[0])
        else:
            raise InvalidCustomerOperationError(
                "Tài khoản phân quyền theo chi nhánh cần chọn rõ cửa hàng quản lý hồ sơ khách hàng."
            )

    dup = session.scalar(
        select(CustomerProfile.id).where(
            CustomerProfile.source_namespace == ns,
            CustomerProfile.external_customer_ref == payload.external_customer_ref,
        )
    )
    if dup is not None:
        raise CustomerConflictError(
            "Mã tham chiếu khách hàng này đã tồn tại trong không gian dữ liệu hiện hành.",
            error_code="CUSTOMER_REF_ALREADY_EXISTS",
        )

    priv_status = (
        "ACTIVE"
        if payload.consent_status == "ANALYTICS_OPT_IN"
        else "OPTED_OUT_ANALYTICS"
    )
    now = _utc_now()
    prof = CustomerProfile(
        public_id=_gen_id("cust", 10),
        source_namespace=ns,
        customer_code=_next_customer_code(session, ns),
        external_customer_ref=payload.external_customer_ref,
        home_location_id=home_loc_int,
        acquisition_channel=payload.acquisition_channel,
        privacy_status=priv_status,
        consent_status=payload.consent_status,
        data_classification=data_cls,
        profile_origin="MANUAL_REGISTRATION",
        note=payload.note,
        opted_out_at=now if priv_status == "OPTED_OUT_ANALYTICS" else None,
        created_by_user_id=current_user.id,
    )
    session.add(prof)
    session.flush()

    if any([payload.full_name, payload.phone, payload.email, payload.address_region]):
        session.add(
            CustomerPiiIdentity(
                customer_id=prof.id,
                source_namespace=ns,
                full_name=payload.full_name,
                phone=payload.phone,
                phone_masked=mask_phone_value(payload.phone),
                email=payload.email,
                email_masked=mask_email_value(payload.email),
                address_region=payload.address_region,
                updated_by_user_id=current_user.id,
            )
        )
        session.flush()

    _record_privacy_event_in_tx(
        session,
        source_namespace=ns,
        event_type="PROFILE_CREATED",
        actor_user_id=current_user.id,
        customer_id=prof.id,
        customer_code_snapshot=prof.customer_code,
        reason_note="Đăng ký hồ sơ khách hàng tùy chọn",
        metadata={"consent_status": payload.consent_status},
    )
    session.commit()
    return get_customer_detail(
        session,
        settings=settings,
        current_user=current_user,
        customer_public_id=prof.public_id,
    )


def update_customer_profile(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    customer_public_id: str,
    payload: UpdateCustomerProfileRequest,
) -> CustomerDetailResponse:
    src_profile = resolve_sales_source_profile(settings)
    ns = src_profile.source_namespace

    prof = session.scalar(
        select(CustomerProfile)
        .where(
            CustomerProfile.source_namespace == ns,
            CustomerProfile.public_id == customer_public_id,
        )
        .with_for_update()
    )
    if prof is None:
        raise CustomerNotFoundError()
    if prof.privacy_status == "ANONYMIZED":
        raise CustomerConflictError(
            "Hồ sơ khách hàng đã xóa ẩn danh vĩnh viễn nên không thể chỉnh sửa lại thông tin cá nhân.",
            error_code="CUSTOMER_ALREADY_ANONYMIZED",
        )

    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access:
        if prof.home_location_id not in scope.allowed_location_ids:
            raise LocationAccessDeniedError()

    if payload.home_location_id is not None:
        assert_location_id_permitted(scope, payload.home_location_id)
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == payload.home_location_id,
            )
        )
        if loc is None or loc.is_system_unknown or loc.status != "ACTIVE":
            raise InvalidCustomerOperationError("Cửa hàng quản lý hồ sơ không hợp lệ.")
        prof.home_location_id = int(loc.id)

    if payload.acquisition_channel is not None:
        prof.acquisition_channel = payload.acquisition_channel
    if payload.note is not None:
        prof.note = payload.note

    if any(
        val is not None
        for val in (payload.full_name, payload.phone, payload.email, payload.address_region)
    ):
        pii = session.scalar(
            select(CustomerPiiIdentity)
            .where(CustomerPiiIdentity.customer_id == prof.id)
            .with_for_update()
        )
        if pii is None:
            pii = CustomerPiiIdentity(
                customer_id=prof.id,
                source_namespace=ns,
                updated_by_user_id=current_user.id,
            )
            session.add(pii)
        if payload.full_name is not None:
            pii.full_name = payload.full_name
        if payload.phone is not None:
            pii.phone = payload.phone
            pii.phone_masked = mask_phone_value(payload.phone)
        if payload.email is not None:
            pii.email = payload.email
            pii.email_masked = mask_email_value(payload.email)
        if payload.address_region is not None:
            pii.address_region = payload.address_region
        pii.updated_by_user_id = current_user.id

    _record_privacy_event_in_tx(
        session,
        source_namespace=ns,
        event_type="PROFILE_UPDATED",
        actor_user_id=current_user.id,
        customer_id=prof.id,
        customer_code_snapshot=prof.customer_code,
        reason_note="Cập nhật thông tin hồ sơ khách hàng",
    )
    session.commit()
    return get_customer_detail(
        session,
        settings=settings,
        current_user=current_user,
        customer_public_id=prof.public_id,
    )


def apply_customer_privacy_action(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    customer_public_id: str,
    payload: CustomerPrivacyActionRequest,
) -> CustomerDetailResponse:
    src_profile = resolve_sales_source_profile(settings)
    ns = src_profile.source_namespace

    prof = session.scalar(
        select(CustomerProfile)
        .where(
            CustomerProfile.source_namespace == ns,
            CustomerProfile.public_id == customer_public_id,
        )
        .with_for_update()
    )
    if prof is None:
        raise CustomerNotFoundError()

    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access:
        if prof.home_location_id not in scope.allowed_location_ids:
            raise LocationAccessDeniedError()

    if prof.privacy_status == "ANONYMIZED":
        raise CustomerConflictError(
            "Hồ sơ đã ẩn danh hóa vĩnh viễn nên không thể khôi phục hay thực hiện lại thao tác này.",
            error_code="CUSTOMER_ALREADY_ANONYMIZED",
        )

    now = _utc_now()
    if payload.action == "OPT_OUT_ANALYTICS":
        prof.privacy_status = "OPTED_OUT_ANALYTICS"
        prof.consent_status = "OPTED_OUT"
        prof.opted_out_at = now
        _record_privacy_event_in_tx(
            session,
            source_namespace=ns,
            event_type="OPT_OUT_ANALYTICS",
            actor_user_id=current_user.id,
            customer_id=prof.id,
            customer_code_snapshot=prof.customer_code,
            reason_note=payload.reason_note,
        )
    elif payload.action == "OPT_IN_ANALYTICS":
        prof.privacy_status = "ACTIVE"
        prof.consent_status = "ANALYTICS_OPT_IN"
        prof.opted_out_at = None
        _record_privacy_event_in_tx(
            session,
            source_namespace=ns,
            event_type="OPT_IN_ANALYTICS",
            actor_user_id=current_user.id,
            customer_id=prof.id,
            customer_code_snapshot=prof.customer_code,
            reason_note=payload.reason_note,
        )
    else:  # ANONYMIZE_PII (irreversible erasure)
        if "customers:privacy_admin" not in current_user.permissions:
            raise RolePermissionDeniedError(
                "Thao tác xóa ẩn danh vĩnh viễn yêu cầu quyền quản trị bảo mật dữ liệu."
            )
        session.execute(
            delete(CustomerPiiIdentity).where(CustomerPiiIdentity.customer_id == prof.id)
        )
        irreversible_token = hashlib.sha256(
            f"{ns}:{prof.id}:{secrets.token_hex(16)}".encode("utf-8")
        ).hexdigest()[:20].upper()
        prof.external_customer_ref = f"ANON-{irreversible_token}"
        prof.privacy_status = "ANONYMIZED"
        prof.consent_status = "ANONYMIZED_ERASED"
        prof.note = None
        prof.acquisition_channel = None
        prof.anonymized_at = now
        _record_privacy_event_in_tx(
            session,
            source_namespace=ns,
            event_type="ANONYMIZED_PII",
            actor_user_id=current_user.id,
            customer_id=prof.id,
            customer_code_snapshot=prof.customer_code,
            reason_note=payload.reason_note,
        )
        from app.modules.audit.writer import record_central_audit_event_safe

        record_central_audit_event_safe(
            session,
            source_namespace=ns,
            event_domain="DATA_PRIVACY",
            event_action="CUSTOMER_PII_ANONYMIZED",
            severity="HIGH",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="CUSTOMER_PII",
            target_id=prof.public_id,
            outcome="SUCCEEDED",
            summary_vi=f"Xóa ẩn danh vĩnh viễn dữ liệu cá nhân khách hàng {prof.customer_code}.",
            details={"customer_code": prof.customer_code},
        )

    session.commit()
    return get_customer_detail(
        session,
        settings=settings,
        current_user=current_user,
        customer_public_id=prof.public_id,
    )


def update_customer_privacy_policy(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateCustomerPrivacyPolicyRequest,
) -> CustomerPrivacyPolicyPublic:
    src_profile = resolve_sales_source_profile(settings)
    ns = src_profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Cấu hình chính sách bảo lưu toàn hệ thống yêu cầu quyền toàn đơn vị."
        )

    policy = ensure_customer_privacy_policy_in_tx(
        session,
        source_namespace=ns,
        actor_user_id=current_user.id,
    )
    policy.inactive_pii_retention_days = payload.inactive_pii_retention_days
    policy.rfm_window_days = payload.rfm_window_days
    policy.at_risk_inactivity_days = payload.at_risk_inactivity_days
    policy.lapsed_inactivity_days = payload.lapsed_inactivity_days
    policy.mask_pii_by_default = payload.mask_pii_by_default
    policy.allow_behavioral_segmentation = payload.allow_behavioral_segmentation
    policy.updated_by_user_id = current_user.id

    _record_privacy_event_in_tx(
        session,
        source_namespace=ns,
        event_type="RETENTION_POLICY_UPDATED",
        actor_user_id=current_user.id,
        reason_note=payload.reason_note or "Cập nhật chính sách bảo lưu và ngưỡng phân nhóm khách hàng",
        metadata={
            "inactive_pii_retention_days": payload.inactive_pii_retention_days,
            "rfm_window_days": payload.rfm_window_days,
            "at_risk_inactivity_days": payload.at_risk_inactivity_days,
            "lapsed_inactivity_days": payload.lapsed_inactivity_days,
            "mask_pii_by_default": payload.mask_pii_by_default,
            "allow_behavioral_segmentation": payload.allow_behavioral_segmentation,
        },
    )
    out = _to_policy_public(policy)
    session.commit()
    return out


def run_customer_retention_purge(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: RunCustomerRetentionRequest,
) -> CustomerRetentionRunResponse:
    src_profile = resolve_sales_source_profile(settings)
    ns = src_profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError()

    policy = ensure_customer_privacy_policy_in_tx(
        session,
        source_namespace=ns,
        actor_user_id=current_user.id,
    )
    ref_date = payload.as_of_date or vietnam_date(_utc_now())
    cutoff_date = ref_date - timedelta(days=policy.inactive_pii_retention_days)

    # Identify non-anonymized profiles whose last order_date (or created_at.date if 0 orders) < cutoff_date
    candidates = list(
        session.scalars(
            select(CustomerProfile)
            .where(
                CustomerProfile.source_namespace == ns,
                CustomerProfile.privacy_status != "ANONYMIZED",
            )
            .order_by(CustomerProfile.id.asc())
            .with_for_update()
        )
    )

    last_so_dates = dict(
        session.execute(
            select(CustomerOrderLink.customer_id, func.max(SalesOrder.order_date))
            .join(SalesOrder, SalesOrder.id == CustomerOrderLink.sales_order_id)
            .where(CustomerOrderLink.source_namespace == ns)
            .group_by(CustomerOrderLink.customer_id)
        ).all()
    )
    last_op_dates = dict(
        session.execute(
            select(CustomerOrderLink.customer_id, func.max(OperationalSaleOrder.sale_date))
            .join(
                OperationalSaleOrder,
                OperationalSaleOrder.id == CustomerOrderLink.operational_sale_id,
            )
            .where(
                CustomerOrderLink.source_namespace == ns,
                OperationalSaleOrder.status == "CONFIRMED",
            )
            .group_by(CustomerOrderLink.customer_id)
        ).all()
    )

    eligible: list[CustomerProfile] = []
    for prof in candidates:
        cid = int(prof.id)
        d1 = last_so_dates.get(cid)
        d2 = last_op_dates.get(cid)
        obs = [d for d in (d1, d2) if d is not None]
        last_activity = max(obs) if obs else prof.created_at.date()
        if last_activity < cutoff_date:
            eligible.append(prof)

    now = _utc_now()
    sample_codes = [p.customer_code for p in eligible[:10]]
    anonymized_cnt = 0

    if not payload.dry_run and eligible:
        elig_ids = [int(p.id) for p in eligible]
        session.execute(
            delete(CustomerPiiIdentity).where(CustomerPiiIdentity.customer_id.in_(elig_ids))
        )
        for p in eligible:
            tok = hashlib.sha256(
                f"{ns}:ret:{p.id}:{secrets.token_hex(16)}".encode("utf-8")
            ).hexdigest()[:20].upper()
            p.external_customer_ref = f"ANON-{tok}"
            p.privacy_status = "ANONYMIZED"
            p.consent_status = "ANONYMIZED_ERASED"
            p.note = None
            p.acquisition_channel = None
            p.anonymized_at = now
        anonymized_cnt = len(eligible)

    ev = _record_privacy_event_in_tx(
        session,
        source_namespace=ns,
        event_type="RETENTION_PURGE_DRY_RUN" if payload.dry_run else "RETENTION_PURGE_EXECUTED",
        actor_user_id=current_user.id,
        affected_count=len(eligible) if payload.dry_run else anonymized_cnt,
        reason_note=payload.reason_note
        or (
            "Xem trước rà soát hồ sơ quá hạn bảo lưu"
            if payload.dry_run
            else "Thực thi ẩn danh hóa hồ sơ quá thời hạn bảo lưu"
        ),
        metadata={
            "reference_date": ref_date.isoformat(),
            "cutoff_date": cutoff_date.isoformat(),
            "eligible_count": len(eligible),
            "anonymized_count": anonymized_cnt,
        },
    )
    session.commit()
    return CustomerRetentionRunResponse(
        dry_run=payload.dry_run,
        reference_date=ref_date,
        inactive_pii_retention_days=policy.inactive_pii_retention_days,
        cutoff_date=cutoff_date,
        eligible_profiles_count=len(eligible),
        anonymized_profiles_count=anonymized_cnt,
        sample_customer_codes=sample_codes,
        audit_event_id=ev.public_id,
    )


def import_customer_order_links_csv(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: ImportCustomerOrderLinksRequest,
) -> CustomerImportLinksResponse:
    """
    Import explicit (order_id, external_customer_ref) mappings + optional customer metadata
    strictly in non-legacy namespaces. NEVER infers identity from names and NEVER mutates
    protected canonical historical namespaces (`student_retail_v2_1`, `default_retail`).
    """
    src_profile = resolve_sales_source_profile(settings)
    ns = src_profile.source_namespace
    if ns in PROTECTED_LEGACY_ANONYMOUS_NAMESPACES:
        raise CustomerConflictError(
            "Không được phép gán lùi hoặc tạo khách hàng giả vào không gian dữ liệu lịch sử gốc "
            f"({ns}). Vui lòng sử dụng không gian dữ liệu nghiên cứu tách biệt hoặc lập đơn bán mới có mã khách hàng.",
            error_code="LEGACY_NAMESPACE_BACKFILL_FORBIDDEN",
        )

    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Nhập tệp liên kết khách hàng hàng loạt yêu cầu quyền toàn đơn vị."
        )

    reader = csv.DictReader(io.StringIO(payload.csv_text.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise InvalidCustomerOperationError("Tệp CSV thiếu dòng tiêu đề cột.")

    headers = {h.strip() for h in reader.fieldnames if h}
    if not {"order_id", "external_customer_ref"}.issubset(headers):
        raise InvalidCustomerOperationError(
            "Tệp CSV bắt buộc có hai cột 'order_id' và 'external_customer_ref' (không tự suy danh tính từ cột họ tên)."
        )

    loc_by_code = {
        loc.location_code.upper(): int(loc.id)
        for loc in session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.is_system_unknown.is_(False),
            )
        )
    }

    rows = list(reader)
    if not rows or len(rows) > 10_000:
        raise InvalidCustomerOperationError(
            "Số dòng liên kết trong tệp CSV phải từ 1 đến 10.000 dòng."
        )

    order_ids_needed = {
        (r.get("order_id") or "").strip() for r in rows if (r.get("order_id") or "").strip()
    }
    sales_orders_by_ext = {
        so.external_order_id: so
        for so in session.scalars(
            select(SalesOrder).where(
                SalesOrder.source_namespace == ns,
                SalesOrder.external_order_id.in_(order_ids_needed),
            )
        )
    }

    created_profiles = 0
    existing_profiles = 0
    linked_orders = 0
    skipped_linked = 0
    seen_new_profiles: set[str] = set()

    for idx, row in enumerate(rows, start=2):
        oid = (row.get("order_id") or "").strip()
        ext_ref = (row.get("external_customer_ref") or "").strip()
        if not oid or not ext_ref:
            raise InvalidCustomerOperationError(
                f"Dòng {idx}: Thiếu 'order_id' hoặc 'external_customer_ref'."
            )
        if ext_ref.upper().startswith("ANON-"):
            raise InvalidCustomerOperationError(
                f"Dòng {idx}: Tiền tố ANON- chỉ dành cho hồ sơ đã ẩn danh."
            )
        so = sales_orders_by_ext.get(oid)
        if so is None:
            raise CustomerNotFoundError(
                f"Dòng {idx}: Không tìm thấy đơn hàng '{oid}' trong không gian dữ liệu hiện tại."
            )

        loc_code = (row.get("home_location_code") or "").strip().upper()
        loc_int = loc_by_code.get(loc_code) if loc_code else None
        raw_consent = (row.get("consent_status") or "ANALYTICS_OPT_IN").strip().upper()
        if raw_consent not in ("ANALYTICS_OPT_IN", "TRANSACTIONAL_ONLY", "OPTED_OUT"):
            raise InvalidCustomerOperationError(
                f"Dòng {idx}: Giá trị 'consent_status' không hợp lệ ({raw_consent})."
            )

        prof = session.scalar(
            select(CustomerProfile).where(
                CustomerProfile.source_namespace == ns,
                CustomerProfile.external_customer_ref == ext_ref,
            )
        )
        if prof is None:
            priv_st = (
                "ACTIVE" if raw_consent == "ANALYTICS_OPT_IN" else "OPTED_OUT_ANALYTICS"
            )
            prof = CustomerProfile(
                public_id=_gen_id("cust", 10),
                source_namespace=ns,
                customer_code=_next_customer_code(session, ns),
                external_customer_ref=ext_ref,
                home_location_id=loc_int,
                acquisition_channel=so.channel,
                privacy_status=priv_st,
                consent_status=raw_consent,
                data_classification=payload.data_classification,
                profile_origin="CSV_RESEARCH_IMPORT",
                opted_out_at=_utc_now() if priv_st == "OPTED_OUT_ANALYTICS" else None,
                created_by_user_id=current_user.id,
            )
            session.add(prof)
            session.flush()
            created_profiles += 1
            seen_new_profiles.add(ext_ref)

            full_name = (row.get("full_name") or "").strip() or None
            phone = (row.get("phone") or "").strip() or None
            email = (row.get("email") or "").strip().lower() or None
            region = (row.get("address_region") or "").strip() or None
            if any([full_name, phone, email, region]):
                session.add(
                    CustomerPiiIdentity(
                        customer_id=prof.id,
                        source_namespace=ns,
                        full_name=full_name,
                        phone=phone,
                        phone_masked=mask_phone_value(phone),
                        email=email,
                        email_masked=mask_email_value(email),
                        address_region=region,
                        updated_by_user_id=current_user.id,
                    )
                )
                session.flush()
        elif ext_ref not in seen_new_profiles:
            existing_profiles += 1
            seen_new_profiles.add(ext_ref)

        existing_link = session.scalar(
            select(CustomerOrderLink).where(CustomerOrderLink.sales_order_id == so.id)
        )
        if existing_link is not None:
            if existing_link.customer_id != prof.id:
                raise CustomerConflictError(
                    f"Dòng {idx}: Đơn hàng '{oid}' đã được gắn với một mã khách hàng khác.",
                    error_code="ORDER_CUSTOMER_LINK_CONFLICT",
                )
            skipped_linked += 1
            continue

        session.add(
            CustomerOrderLink(
                public_id=_gen_id("colk", 10),
                source_namespace=ns,
                customer_id=prof.id,
                sales_order_id=so.id,
                operational_sale_id=None,
                location_id=loc_int,
                link_source="EXPLICIT_CSV_IMPORT",
                data_classification=payload.data_classification,
                created_by_user_id=current_user.id,
            )
        )
        session.flush()
        linked_orders += 1

    ev = _record_privacy_event_in_tx(
        session,
        source_namespace=ns,
        event_type="EXPLICIT_LINKS_IMPORTED",
        actor_user_id=current_user.id,
        affected_count=linked_orders,
        reason_note=payload.provenance_note,
        metadata={
            "data_classification": payload.data_classification,
            "processed_rows": len(rows),
            "created_profiles": created_profiles,
            "linked_orders": linked_orders,
        },
    )
    session.commit()
    return CustomerImportLinksResponse(
        source_namespace=ns,
        data_classification=payload.data_classification,
        processed_rows=len(rows),
        created_profiles_count=created_profiles,
        existing_profiles_count=existing_profiles,
        linked_orders_count=linked_orders,
        skipped_already_linked_count=skipped_linked,
        audit_event_id=ev.public_id,
    )
