from __future__ import annotations

from dataclasses import dataclass
import re

from app.core.config import Settings
from app.core.errors import InvalidSalesDataError, SalesConfigurationError
from app.data_pipeline.schemas import DataClassification

DEFAULT_SOURCE_PROFILE_ID = "standard_retail_vnd"
_NAMESPACE_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_ALLOWED_CLASSIFICATIONS = frozenset(
    {"REAL_DATA", "DEMO_SYNTHETIC_DATA", "EXTERNAL_RESEARCH_DATA"}
)


@dataclass(frozen=True)
class SalesSourceProfile:
    """Server-owned sales source profile enforcing namespace, currency, and provenance rules."""

    profile_id: str
    display_label: str
    source_namespace: str
    currency: str
    data_classification: DataClassification
    provenance_confirmed_by: str | None
    allow_missing_currency_default: bool = True


def resolve_sales_source_profile(
    settings: Settings,
    profile_id: str | None = None,
) -> SalesSourceProfile:
    """Resolve and validate the V1 sales source profile strictly on the server."""
    normalized_profile = (profile_id or DEFAULT_SOURCE_PROFILE_ID).strip() or DEFAULT_SOURCE_PROFILE_ID
    if normalized_profile != DEFAULT_SOURCE_PROFILE_ID:
        raise InvalidSalesDataError(
            f"Cấu hình nguồn '{normalized_profile}' không được hỗ trợ trong phiên bản hiện tại."
        )

    namespace = (settings.sales_default_namespace or "").strip()
    try:
        from app.modules.tenant.context import (
            DEFAULT_TENANT_CODE,
            get_current_tenant_execution_context,
        )

        tenant_ctx = get_current_tenant_execution_context()
        if (
            tenant_ctx is not None
            and tenant_ctx.tenant_code != DEFAULT_TENANT_CODE
            and tenant_ctx.bound_source_namespace
            and _NAMESPACE_RE.fullmatch(tenant_ctx.bound_source_namespace.strip())
        ):
            namespace = tenant_ctx.bound_source_namespace.strip()
    except Exception:
        # Keep strict server default namespace if tenant context cannot be imported early.
        pass
    if not _NAMESPACE_RE.fullmatch(namespace):
        raise SalesConfigurationError(
            "Không gian nguồn dữ liệu bán hàng (SALES_DEFAULT_NAMESPACE) không hợp lệ."
        )

    raw_classification = (settings.sales_default_classification or "").strip()
    if raw_classification not in _ALLOWED_CLASSIFICATIONS:
        raise SalesConfigurationError(
            "Phân loại nguồn dữ liệu bán hàng (SALES_DEFAULT_CLASSIFICATION) không hợp lệ."
        )

    confirmed_by = (
        settings.sales_provenance_confirmed_by.strip()
        if settings.sales_provenance_confirmed_by
        else None
    )
    if raw_classification == "REAL_DATA" and not confirmed_by:
        raise SalesConfigurationError(
            "Không thể đánh dấu REAL_DATA khi chưa có xác nhận nguồn gốc (SALES_PROVENANCE_CONFIRMED_BY)."
        )

    return SalesSourceProfile(
        profile_id=DEFAULT_SOURCE_PROFILE_ID,
        display_label="Nguồn bán hàng chuẩn (VND)",
        source_namespace=namespace,
        currency="VND",
        data_classification=raw_classification,  # type: ignore[arg-type]
        provenance_confirmed_by=confirmed_by,
        allow_missing_currency_default=True,
    )
