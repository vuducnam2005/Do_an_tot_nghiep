"""Pydantic v2 contracts for Customer profiles, RFM/Cohort/Journey analytics, and Privacy governance (CUSTOMER-38)."""

from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data_pipeline.schemas import DataClassification

CustomerPrivacyStatus = Literal["ACTIVE", "OPTED_OUT_ANALYTICS", "ANONYMIZED"]
CustomerConsentStatus = Literal[
    "TRANSACTIONAL_ONLY",
    "ANALYTICS_OPT_IN",
    "OPTED_OUT",
    "ANONYMIZED_ERASED",
]
CustomerProfileOrigin = Literal[
    "MANUAL_REGISTRATION",
    "OPERATIONAL_POS_AUTO_REF",
    "CSV_RESEARCH_IMPORT",
]
RfmWindowDays = Literal[90, 180, 365, 730]
RfmScoringMode = Literal[
    "QUINTILE_MIDPOINT_RANK",
    "SMALL_SAMPLE_FIXED_THRESHOLD",
    "NO_ELIGIBLE_CUSTOMERS",
]
CustomerSegmentCode = Literal[
    "CHAMPIONS",
    "LOYAL",
    "NEW_PROMISING",
    "REGULAR",
    "AT_RISK",
    "HIBERNATING",
    "RETURNED_ONLY",
    "NO_PURCHASE_IN_WINDOW",
    "OPTED_OUT_OR_ANONYMIZED",
]
CustomerJourneyStage = Literal[
    "FIRST_TIME",
    "ACTIVE_REPEAT",
    "REACTIVATED",
    "AT_RISK",
    "LAPSED",
    "RETURNED_ONLY",
    "INACTIVE_NO_ORDERS",
]
CustomerCoverageStatus = Literal[
    "NO_TRANSACTIONS",
    "ANONYMOUS_ONLY",
    "PARTIAL_IDENTIFIED",
    "HIGH_IDENTIFIED",
]
CustomerPrivacyActionType = Literal[
    "OPT_OUT_ANALYTICS",
    "OPT_IN_ANALYTICS",
    "ANONYMIZE_PII",
]
RepurchasePropensityBand = Literal["HIGH", "MEDIUM", "LOW", "UNAVAILABLE"]

_CODE_REF_RE = re.compile(r"^[A-Za-z0-9._:/@-]{1,64}$")
_EMAIL_SIMPLE_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_SIMPLE_RE = re.compile(r"^[0-9+() .-]{7,24}$")


def _coerce_window_days(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.isdigit():
            return int(stripped)
    return value


def _clean_text(value: str, *, label: str, min_len: int, max_len: int) -> str:
    if any(ord(ch) < 32 and ch not in ("\n", "\t") for ch in value):
        raise ValueError(f"{label} chứa ký tự điều khiển không hợp lệ.")
    cleaned = " ".join(value.strip().split())
    if len(cleaned) < min_len:
        raise ValueError(f"{label} cần tối thiểu {min_len} ký tự.")
    if len(cleaned) > max_len:
        raise ValueError(f"{label} không được vượt quá {max_len} ký tự.")
    return cleaned


def _clean_opt_text(value: str | None, *, label: str, max_len: int) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    return _clean_text(stripped, label=label, min_len=1, max_len=max_len)


class CreateCustomerProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    external_customer_ref: str = Field(min_length=2, max_length=64)
    home_location_id: str | None = Field(default=None, max_length=40)
    acquisition_channel: str | None = Field(default=None, max_length=120)
    consent_status: Literal["TRANSACTIONAL_ONLY", "ANALYTICS_OPT_IN"] = "ANALYTICS_OPT_IN"
    full_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=160)
    address_region: str | None = Field(default=None, max_length=160)
    note: str | None = Field(default=None, max_length=500)

    @field_validator("external_customer_ref")
    @classmethod
    def _val_ext_ref(cls, v: str) -> str:
        cleaned = _clean_text(v, label="Mã tham chiếu khách hàng", min_len=2, max_len=64)
        if not _CODE_REF_RE.fullmatch(cleaned):
            raise ValueError("Mã tham chiếu khách hàng chỉ gồm chữ, số hoặc . _ : / @ -.")
        if cleaned.upper().startswith("ANON-"):
            raise ValueError("Tiền tố ANON- được dành riêng cho hồ sơ đã ẩn danh hóa.")
        return cleaned

    @field_validator("home_location_id")
    @classmethod
    def _val_loc(cls, v: str | None) -> str | None:
        return _clean_opt_text(v, label="Mã đơn vị/cửa hàng", max_len=40)

    @field_validator("acquisition_channel")
    @classmethod
    def _val_chan(cls, v: str | None) -> str | None:
        return _clean_opt_text(v, label="Kênh tiếp nhận", max_len=120)

    @field_validator("full_name")
    @classmethod
    def _val_name(cls, v: str | None) -> str | None:
        return _clean_opt_text(v, label="Họ tên khách hàng", max_len=160)

    @field_validator("phone")
    @classmethod
    def _val_phone(cls, v: str | None) -> str | None:
        cleaned = _clean_opt_text(v, label="Số điện thoại", max_len=32)
        if cleaned is not None and not _PHONE_SIMPLE_RE.fullmatch(cleaned):
            raise ValueError("Số điện thoại không đúng định dạng hợp lệ.")
        return cleaned

    @field_validator("email")
    @classmethod
    def _val_email(cls, v: str | None) -> str | None:
        cleaned = _clean_opt_text(v, label="Thư điện tử", max_len=160)
        if cleaned is not None:
            lowered = cleaned.lower()
            if not _EMAIL_SIMPLE_RE.fullmatch(lowered):
                raise ValueError("Địa chỉ thư điện tử không hợp lệ.")
            return lowered
        return None

    @field_validator("address_region")
    @classmethod
    def _val_region(cls, v: str | None) -> str | None:
        return _clean_opt_text(v, label="Khu vực liên hệ", max_len=160)

    @field_validator("note")
    @classmethod
    def _val_note(cls, v: str | None) -> str | None:
        return _clean_opt_text(v, label="Ghi chú", max_len=500)


class UpdateCustomerProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    home_location_id: str | None = Field(default=None, max_length=40)
    acquisition_channel: str | None = Field(default=None, max_length=120)
    full_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=160)
    address_region: str | None = Field(default=None, max_length=160)
    note: str | None = Field(default=None, max_length=500)

    @field_validator("home_location_id")
    @classmethod
    def _val_loc(cls, v: str | None) -> str | None:
        return _clean_opt_text(v, label="Mã đơn vị/cửa hàng", max_len=40)

    @field_validator("acquisition_channel")
    @classmethod
    def _val_chan(cls, v: str | None) -> str | None:
        return _clean_opt_text(v, label="Kênh tiếp nhận", max_len=120)

    @field_validator("full_name")
    @classmethod
    def _val_name(cls, v: str | None) -> str | None:
        return _clean_opt_text(v, label="Họ tên khách hàng", max_len=160)

    @field_validator("phone")
    @classmethod
    def _val_phone(cls, v: str | None) -> str | None:
        cleaned = _clean_opt_text(v, label="Số điện thoại", max_len=32)
        if cleaned is not None and not _PHONE_SIMPLE_RE.fullmatch(cleaned):
            raise ValueError("Số điện thoại không đúng định dạng hợp lệ.")
        return cleaned

    @field_validator("email")
    @classmethod
    def _val_email(cls, v: str | None) -> str | None:
        cleaned = _clean_opt_text(v, label="Thư điện tử", max_len=160)
        if cleaned is not None:
            lowered = cleaned.lower()
            if not _EMAIL_SIMPLE_RE.fullmatch(lowered):
                raise ValueError("Địa chỉ thư điện tử không hợp lệ.")
            return lowered
        return None

    @field_validator("address_region")
    @classmethod
    def _val_region(cls, v: str | None) -> str | None:
        return _clean_opt_text(v, label="Khu vực liên hệ", max_len=160)

    @field_validator("note")
    @classmethod
    def _val_note(cls, v: str | None) -> str | None:
        return _clean_opt_text(v, label="Ghi chú", max_len=500)


class CustomerPrivacyActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: CustomerPrivacyActionType
    reason_note: str = Field(min_length=3, max_length=500)

    @field_validator("reason_note")
    @classmethod
    def _val_reason(cls, v: str) -> str:
        return _clean_text(v, label="Lý do thực hiện quyền riêng tư", min_len=3, max_len=500)


class UpdateCustomerPrivacyPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inactive_pii_retention_days: int = Field(default=365, ge=30, le=3650)
    rfm_window_days: RfmWindowDays = 365
    at_risk_inactivity_days: int = Field(default=60, ge=7, le=365)
    lapsed_inactivity_days: int = Field(default=120, ge=14, le=1095)
    mask_pii_by_default: bool = True
    allow_behavioral_segmentation: bool = True
    reason_note: str | None = Field(default=None, max_length=500)

    @field_validator("rfm_window_days", mode="before")
    @classmethod
    def _val_win(cls, v: Any) -> Any:
        return _coerce_window_days(v)

    @field_validator("reason_note")
    @classmethod
    def _val_reason(cls, v: str | None) -> str | None:
        return _clean_opt_text(v, label="Ghi chú cập nhật chính sách", max_len=500)

    @model_validator(mode="after")
    def _check_inactivity_order(self) -> "UpdateCustomerPrivacyPolicyRequest":
        if self.lapsed_inactivity_days <= self.at_risk_inactivity_days:
            raise ValueError(
                "Số ngày ngưng mua dài hạn phải lớn hơn ngưỡng ngày cảnh báo nguy cơ rời bỏ."
            )
        return self


class RunCustomerRetentionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dry_run: bool = True
    as_of_date: date | None = None
    reason_note: str | None = Field(default=None, max_length=500)

    @field_validator("reason_note")
    @classmethod
    def _val_reason(cls, v: str | None) -> str | None:
        return _clean_opt_text(v, label="Ghi chú rà soát bảo lưu", max_len=500)


class ImportCustomerOrderLinksRequest(BaseModel):
    """Explicit CSV attribution import (strictly blocked on historical anonymous canonical namespaces)."""

    model_config = ConfigDict(extra="forbid")

    csv_text: str = Field(min_length=10, max_length=1_500_000)
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA"
    provenance_note: str = Field(min_length=5, max_length=400)

    @field_validator("provenance_note")
    @classmethod
    def _val_prov(cls, v: str) -> str:
        return _clean_text(v, label="Ghi chú nguồn gốc dữ liệu", min_len=5, max_len=400)


class CustomerImportLinksResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    data_classification: DataClassification
    processed_rows: int
    created_profiles_count: int
    existing_profiles_count: int
    linked_orders_count: int
    skipped_already_linked_count: int
    audit_event_id: str


class CustomerPrivacyPolicyPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    source_namespace: str
    inactive_pii_retention_days: int
    rfm_window_days: RfmWindowDays
    at_risk_inactivity_days: int
    lapsed_inactivity_days: int
    mask_pii_by_default: bool
    allow_behavioral_segmentation: bool
    updated_at: datetime


class CustomerPrivacyEventView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    customer_code_snapshot: str | None = None
    event_type: str
    reason_note: str | None = None
    affected_count: int
    actor_display_name: str | None = None
    created_at: datetime


class CustomerRetentionRunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dry_run: bool
    reference_date: date
    inactive_pii_retention_days: int
    cutoff_date: date
    eligible_profiles_count: int
    anonymized_profiles_count: int
    sample_customer_codes: list[str] = Field(default_factory=list)
    audit_event_id: str


class CustomerPermissionsContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    can_view_customers: bool
    can_manage_customers: bool
    can_view_pii: bool
    can_manage_privacy_policy: bool
    location_access_mode: str


class CustomerLocationOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str


class CustomerDatasetCoverageProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    data_classification: DataClassification
    is_demo: bool
    currency: str = "VND"
    as_of_date: date | None = None
    window_days: int
    window_start_date: date | None = None
    total_orders_in_window: int
    identified_orders_in_window: int
    anonymous_orders_in_window: int
    identified_order_share_pct: float | None = None
    anonymous_order_share_pct: float | None = None
    total_net_revenue_after_returns_vnd: str
    identified_net_revenue_after_returns_vnd: str
    anonymous_net_revenue_after_returns_vnd: str
    identified_revenue_share_pct: float | None = None
    total_registered_profiles: int
    active_identified_customers_in_window: int
    returning_customers_in_window: int
    returning_customer_rate_pct: float | None = None
    opted_out_customers_count: int
    anonymized_customers_count: int
    coverage_status: CustomerCoverageStatus
    coverage_note_vi: str


class RfmSegmentSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    segment_code: CustomerSegmentCode
    segment_label_vi: str
    description_vi: str
    customer_count: int
    customer_share_pct: float
    total_orders_count: int
    net_spend_after_returns_vnd: str
    revenue_share_pct: float
    avg_recency_days: float | None = None
    avg_frequency_orders: float | None = None
    avg_net_spend_vnd: str | None = None


class CustomerJourneyStageSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage_code: CustomerJourneyStage
    stage_label_vi: str
    customer_count: int
    customer_share_pct: float
    net_spend_after_returns_vnd: str


class CohortRetentionCell(BaseModel):
    model_config = ConfigDict(extra="forbid")

    month_offset: int = Field(ge=0, le=11)
    target_month: str
    is_observed: bool
    active_customers: int | None = None
    retention_pct: float | None = None
    net_revenue_vnd: str | None = None


class CohortRetentionRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cohort_month: str
    cohort_size: int
    initial_month_net_revenue_vnd: str
    cumulative_net_revenue_vnd: str
    repeat_customers_ever: int
    repeat_rate_ever_pct: float
    cells: list[CohortRetentionCell]


class CustomerKmeansClusterItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cluster_rank: int
    cluster_label_vi: str
    customer_count: int
    customer_share_pct: float
    centroid_recency_days: float
    centroid_frequency_orders: float
    centroid_net_spend_vnd: str
    total_net_spend_vnd: str


class CustomerKmeansSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "READY",
        "DISABLED_BY_PRIVACY_POLICY",
        "INSUFFICIENT_CUSTOMERS_FOR_CLUSTERING",
    ]
    algorithm_version: str = "standardized-log-rfm-kmeans-v1.0"
    eligible_customers_count: int
    minimum_required_customers: int = 12
    n_clusters: int = 0
    silhouette_score: float | None = None
    note_vi: str
    clusters: list[CustomerKmeansClusterItem] = Field(default_factory=list)


class RepurchaseModelBacktestSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "EVALUATED_TEMPORAL_SPLIT",
        "DISABLED_BY_PRIVACY_POLICY",
        "INSUFFICIENT_HISTORY_FOR_REPURCHASE_MODEL",
    ]
    protocol_version: str = "temporal-holdout-30d-v1.0"
    horizon_days: int = 30
    is_predictive_clv: bool = False
    feature_cutoff_date: date | None = None
    holdout_end_date: date | None = None
    train_customers_count: int = 0
    holdout_customers_count: int = 0
    holdout_positive_rate_pct: float | None = None
    model_brier_score: float | None = None
    baseline_recency_brier_score: float | None = None
    model_log_loss: float | None = None
    baseline_recency_log_loss: float | None = None
    champion_method: Literal["LOGISTIC_REGRESSION", "RECENCY_30D_BASELINE"] | None = None
    high_propensity_customers_count: int = 0
    medium_propensity_customers_count: int = 0
    low_propensity_customers_count: int = 0
    note_vi: str


class CustomerAnalyticsWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coverage: CustomerDatasetCoverageProfile
    privacy_policy: CustomerPrivacyPolicyPublic
    permissions: CustomerPermissionsContext
    rfm_scoring_mode: RfmScoringMode
    rfm_formula_version: str = "rfm-quantile-v1.0"
    segments: list[RfmSegmentSummaryItem]
    journey_stages: list[CustomerJourneyStageSummary]
    cohorts: list[CohortRetentionRow]
    kmeans_clustering: CustomerKmeansSummary
    repurchase_evaluation: RepurchaseModelBacktestSummary
    available_locations: list[CustomerLocationOption]
    recent_privacy_events: list[CustomerPrivacyEventView]


class CustomerOverviewSummaryResponse(BaseModel):
    """PII-free executive summary surfaced on /dashboard according to RBAC and data coverage."""

    model_config = ConfigDict(extra="forbid")

    coverage: CustomerDatasetCoverageProfile
    rfm_scoring_mode: RfmScoringMode
    top_segments: list[RfmSegmentSummaryItem]
    active_repeat_customers_count: int
    at_risk_or_hibernating_count: int
    latest_cohort_month: str | None = None
    latest_cohort_m1_retention_pct: float | None = None


class CustomerDirectoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: str
    customer_code: str
    external_customer_ref_display: str
    display_name_masked_or_plain: str
    phone_display: str | None = None
    email_display: str | None = None
    home_location_id: str | None = None
    home_location_name: str | None = None
    acquisition_channel: str | None = None
    privacy_status: CustomerPrivacyStatus
    consent_status: CustomerConsentStatus
    profile_origin: CustomerProfileOrigin
    first_purchase_date: date | None = None
    last_purchase_date: date | None = None
    cohort_month: str | None = None
    recency_days: int | None = None
    confirmed_orders_count: int
    effective_orders_count: int
    returns_count: int
    gross_spend_vnd: str
    returned_amount_vnd: str
    realized_net_spend_vnd: str
    avg_net_order_value_vnd: str | None = None
    r_score: int | None = None
    f_score: int | None = None
    m_score: int | None = None
    segment_code: CustomerSegmentCode
    segment_label_vi: str
    journey_stage: CustomerJourneyStage
    journey_label_vi: str
    repurchase_30d_band: RepurchasePropensityBand = "UNAVAILABLE"
    created_at: datetime


class CustomerDirectoryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[CustomerDirectoryItem]
    total: int
    page: int
    page_size: int
    as_of_date: date | None = None
    window_days: int
    pii_masked: bool


class CustomerOrderHistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_origin: Literal["OPERATIONAL_POS", "HISTORICAL_IMPORT"]
    order_public_id: str
    order_code: str
    order_date: date
    channel_or_store_label: str
    location_id: str | None = None
    total_quantity: int
    net_revenue_vnd: str
    returned_revenue_vnd: str
    net_after_return_vnd: str
    link_source: str


class CustomerReturnHistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    return_id: str
    return_code: str
    sale_code: str
    return_date: date
    return_reason_category: str
    returned_qty_sold: int
    reversed_net_revenue_vnd: str
    refund_amount_vnd: str


class CustomerDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile: CustomerDirectoryItem
    pii_revealed: bool
    address_region_display: str | None = None
    note: str | None = None
    opted_out_at: datetime | None = None
    anonymized_at: datetime | None = None
    is_predictive_clv: bool = False
    avg_interpurchase_days: float | None = None
    orders: list[CustomerOrderHistoryItem]
    returns: list[CustomerReturnHistoryItem]
    privacy_events: list[CustomerPrivacyEventView]
