from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
import secrets

import duckdb
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    DataSourceUnavailableError,
    LocationAccessDeniedError,
    OrgResourceConflictError,
    OrgResourceNotFoundError,
    OrgValidationError,
)
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot
from app.modules.analytics.repository import (
    CsvDemoAnalyticsRepository,
    GoldDuckDbAnalyticsRepository,
    resolve_analytics_repository,
)
from app.modules.analytics.service import load_sales_records
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import (
    OrgBusinessCalendarDay,
    OrgChannelLocationMapping,
    OrgLocation,
    OrganizationProfile,
    UserLocationMembership,
    UserOrgPreference,
)
from app.modules.organization.schemas import (
    BranchPerformanceItem,
    BranchPerformanceResponse,
    CreateOrgLocationRequest,
    LocationAccessMode,
    OrgCalendarDayItem,
    OrgCalendarResponse,
    OrgChannelMappingItem,
    OrgChannelMappingsResponse,
    OrgLocationItem,
    OrgLocationsResponse,
    OrgMembershipsResponse,
    OrganizationProfileItem,
    ReportingCalendarType,
    UpdateChannelMappingRequest,
    UpdateOrgLocationRequest,
    UpdateOrganizationProfileRequest,
    UpdateUserMembershipsRequest,
    UpdateUserOrgPreferenceRequest,
    UserLocationMembershipView,
    UserOrgPreferenceResponse,
)
from app.modules.products.models import InventoryLocationStock
from app.modules.products.profitability import hide_cost_without_permission
from app.modules.sales.models import SalesOrder
from app.modules.sales.profiles import resolve_sales_source_profile

_CURRENCY_POLICY_NOTE = (
    "Hệ thống sử dụng đơn vị tiền tệ chuẩn VND trên toàn bộ chỉ số, báo cáo và lưu trữ."
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


def _slug_code(name: str, fallback_idx: int) -> str:
    cleaned = "".join(ch if ch.isalnum() else "_" for ch in name.upper()).strip("_")
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    return (cleaned[:48] or f"LOC_{fallback_idx}").strip("_")


def _discover_active_sales_channels(settings: Settings) -> list[str]:
    try:
        repo = resolve_analytics_repository(settings)
    except Exception:  # noqa: BLE001
        return []
    if isinstance(repo, GoldDuckDbAnalyticsRepository):
        try:
            snap = repo._load_snapshot()  # noqa: SLF001
            if snap.silver_valid_parquet is None or not snap.silver_valid_parquet.is_file():
                return []
            conn = duckdb.connect(":memory:")
            try:
                lit = "'" + snap.silver_valid_parquet.as_posix().replace("'", "''") + "'"
                cols = {
                    str(c[0])
                    for c in conn.execute(
                        f"DESCRIBE SELECT * FROM read_parquet({lit})"
                    ).fetchall()
                }
                if "channel" not in cols:
                    return []
                rows = conn.execute(
                    f"SELECT DISTINCT TRIM(CAST(channel AS VARCHAR)) FROM read_parquet({lit}) "
                    "WHERE channel IS NOT NULL AND TRIM(CAST(channel AS VARCHAR)) <> '' ORDER BY 1 ASC"
                ).fetchall()
                return [str(r[0]) for r in rows]
            finally:
                conn.close()
        except Exception:  # noqa: BLE001
            return []
    if isinstance(repo, CsvDemoAnalyticsRepository):
        try:
            records = load_sales_records(repo.csv_path)
            return sorted(
                {
                    r.channel.strip()
                    for r in records
                    if getattr(r, "channel", None) and r.channel.strip()
                }
            )
        except Exception:  # noqa: BLE001
            return []
    return []


def ensure_org_baseline_for_namespace(
    session: Session,
    *,
    source_namespace: str,
    settings: Settings | None = None,
) -> OrgLocation:
    """Idempotently ensure organization profile, UNKNOWN bucket, and legacy locations/channels exist."""
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"org_bootstrap:{source_namespace}"},
        )

    profile = session.scalar(
        select(OrganizationProfile).where(
            OrganizationProfile.source_namespace == source_namespace
        )
    )
    if profile is None:
        profile = OrganizationProfile(
            source_namespace=source_namespace,
            business_name="Hệ thống bán lẻ Retail Decision AI",
            default_timezone="Asia/Ho_Chi_Minh",
            default_currency="VND",
            reporting_calendar="RETAIL_7DAY",
            fiscal_year_start_month=1,
        )
        session.add(profile)
        session.flush()

    unknown_loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.is_system_unknown.is_(True),
        )
    )
    if unknown_loc is None:
        unknown_loc = OrgLocation(
            public_id=_gen_id("loc"),
            source_namespace=source_namespace,
            location_code="UNKNOWN",
            location_name="Chưa xác định đơn vị",
            location_type="UNKNOWN",
            status="ACTIVE",
            timezone=profile.default_timezone,
            currency=profile.default_currency,
            is_system_unknown=True,
            legacy_inventory_location=None,
        )
        session.add(unknown_loc)
        session.flush()

    existing_locs = list(
        session.scalars(
            select(OrgLocation).where(OrgLocation.source_namespace == source_namespace)
        )
    )
    used_codes = {loc.location_code for loc in existing_locs}
    by_casefold_name = {loc.location_name.casefold(): loc for loc in existing_locs}

    inv_loc_names = list(
        session.scalars(
            select(InventoryLocationStock.location)
            .where(InventoryLocationStock.source_namespace == source_namespace)
            .distinct()
            .order_by(InventoryLocationStock.location.asc())
        )
    )
    for idx, loc_name in enumerate(inv_loc_names, start=1):
        cleaned = loc_name.strip()
        if not cleaned or cleaned.casefold() in by_casefold_name:
            continue
        base_code = _slug_code(cleaned, idx)
        code = base_code
        suffix = 2
        while code in used_codes:
            code = f"{base_code[:40]}_{suffix}"
            suffix += 1
        used_codes.add(code)
        loc_type = "WAREHOUSE" if "kho" in cleaned.casefold() else "STORE"
        new_loc = OrgLocation(
            public_id=_gen_id("loc"),
            source_namespace=source_namespace,
            location_code=code,
            location_name=cleaned,
            location_type=loc_type,
            status="ACTIVE",
            timezone=profile.default_timezone,
            currency=profile.default_currency,
            is_system_unknown=False,
            legacy_inventory_location=cleaned,
        )
        session.add(new_loc)
        session.flush()
        by_casefold_name[cleaned.casefold()] = new_loc

    # Discover channels from operational sales_orders + active analytical source
    discovered_channels = set(
        session.scalars(
            select(SalesOrder.channel)
            .where(SalesOrder.source_namespace == source_namespace)
            .distinct()
        )
    )
    if settings is not None:
        discovered_channels.update(_discover_active_sales_channels(settings))

    existing_mappings = {
        m.legacy_channel
        for m in session.scalars(
            select(OrgChannelLocationMapping).where(
                OrgChannelLocationMapping.source_namespace == source_namespace
            )
        )
    }
    for chan in sorted(c.strip() for c in discovered_channels if c and c.strip()):
        if chan in existing_mappings:
            continue
        exact_match = by_casefold_name.get(chan.casefold())
        if exact_match is not None and not exact_match.is_system_unknown:
            target_loc = exact_match
            m_status = "VERIFIED"
            basis = "EXACT_LOCATION_NAME"
            note = "Khớp chính xác tên đơn vị tồn kho hiện có."
        else:
            target_loc = unknown_loc
            m_status = "UNMAPPED"
            basis = "LEGACY_CHANNEL_NOT_STORE"
            note = "Kênh bán hàng tổng hợp, không phải mã cửa hàng vật lý."
        session.add(
            OrgChannelLocationMapping(
                public_id=_gen_id("map"),
                source_namespace=source_namespace,
                legacy_channel=chan,
                location_id=target_loc.id,
                mapping_status=m_status,
                confidence_basis=basis,
                notes=note,
            )
        )
    session.commit()
    return unknown_loc


def _to_profile_item(profile: OrganizationProfile) -> OrganizationProfileItem:
    cal: ReportingCalendarType = (
        profile.reporting_calendar
        if profile.reporting_calendar in ("GREGORIAN", "RETAIL_7DAY")
        else "RETAIL_7DAY"
    )  # type: ignore[assignment]
    return OrganizationProfileItem(
        source_namespace=profile.source_namespace,
        business_name=profile.business_name,
        default_timezone=profile.default_timezone,
        default_currency=profile.default_currency,
        reporting_calendar=cal,
        fiscal_year_start_month=int(profile.fiscal_year_start_month),
        currency_policy_note=_CURRENCY_POLICY_NOTE,
        updated_at=profile.updated_at,
    )


def _to_location_item(loc: OrgLocation) -> OrgLocationItem:
    return OrgLocationItem(
        location_id=loc.public_id,
        source_namespace=loc.source_namespace,
        location_code=loc.location_code,
        location_name=loc.location_name,
        location_type=loc.location_type,  # type: ignore[arg-type]
        status=loc.status,  # type: ignore[arg-type]
        region_name=loc.region_name,
        address=loc.address,
        timezone=loc.timezone,
        currency=loc.currency,
        is_system_unknown=bool(loc.is_system_unknown),
        legacy_inventory_location=loc.legacy_inventory_location,
        updated_at=loc.updated_at,
    )


def get_org_profile(
    session: Session,
    *,
    settings: Settings,
) -> OrganizationProfileItem:
    profile_meta = resolve_sales_source_profile(settings)
    ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    row = session.scalar(
        select(OrganizationProfile).where(
            OrganizationProfile.source_namespace == profile_meta.source_namespace
        )
    )
    assert row is not None
    return _to_profile_item(row)


def update_org_profile(
    session: Session,
    *,
    settings: Settings,
    payload: UpdateOrganizationProfileRequest,
) -> OrganizationProfileItem:
    profile_meta = resolve_sales_source_profile(settings)
    ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    row = session.scalar(
        select(OrganizationProfile).where(
            OrganizationProfile.source_namespace == profile_meta.source_namespace
        )
    )
    assert row is not None
    if payload.business_name is not None:
        row.business_name = payload.business_name
    if payload.default_timezone is not None:
        row.default_timezone = payload.default_timezone
    if payload.default_currency is not None:
        row.default_currency = payload.default_currency
    if payload.reporting_calendar is not None:
        row.reporting_calendar = payload.reporting_calendar
    if payload.fiscal_year_start_month is not None:
        row.fiscal_year_start_month = payload.fiscal_year_start_month
    row.updated_at = _utc_now()
    session.commit()
    session.refresh(row)
    return _to_profile_item(row)


def list_org_locations(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    include_inactive: bool = False,
) -> OrgLocationsResponse:
    profile_meta = resolve_sales_source_profile(settings)
    ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile_meta.source_namespace,
    )
    stmt = select(OrgLocation).where(
        OrgLocation.source_namespace == profile_meta.source_namespace
    )
    if not include_inactive:
        stmt = stmt.where(OrgLocation.status == "ACTIVE")
    if not scope.has_all_access:
        if not scope.allowed_location_ids:
            return OrgLocationsResponse(
                source_namespace=profile_meta.source_namespace,
                location_access_mode="SCOPED",
                items=[],
                total=0,
            )
        stmt = stmt.where(OrgLocation.id.in_(scope.allowed_location_ids))

    rows = list(
        session.scalars(
            stmt.order_by(
                OrgLocation.is_system_unknown.asc(),
                OrgLocation.location_name.asc(),
                OrgLocation.id.asc(),
            )
        )
    )
    from app.modules.tenant.context import (
        filter_accessible_resource_ids,
        resolve_execution_tenant_context,
    )

    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    if tenant_ctx is not None:
        allowed_loc_pubs = filter_accessible_resource_ids(
            session,
            tenant_ctx=tenant_ctx,
            resource_type="LOCATION",
            candidate_ids=[r.public_id for r in rows],
            allow_unbound_system_ids={r.public_id for r in rows if r.is_system_unknown},
        )
        rows = [r for r in rows if r.public_id in allowed_loc_pubs]
    return OrgLocationsResponse(
        source_namespace=profile_meta.source_namespace,
        location_access_mode="ALL_LOCATIONS" if scope.has_all_access else "SCOPED",
        items=[_to_location_item(r) for r in rows],
        total=len(rows),
    )


def create_org_location(
    session: Session,
    *,
    settings: Settings,
    payload: CreateOrgLocationRequest,
    current_user: AuthUserPublic | None = None,
) -> OrgLocationItem:
    from app.modules.tenant.context import (
        bind_resource_to_tenant,
        enforce_tenant_quota,
        get_current_tenant_execution_context,
        resolve_execution_tenant_context,
    )

    profile_meta = resolve_sales_source_profile(settings)
    ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    if payload.location_code == "UNKNOWN":
        raise OrgValidationError("Mã đơn vị UNKNOWN được hệ thống dành riêng.")

    tenant_ctx = (
        resolve_execution_tenant_context(
            session,
            settings=settings,
            current_user=current_user,
        )
        if current_user is not None
        else get_current_tenant_execution_context()
    )
    enforce_tenant_quota(session, tenant_ctx=tenant_ctx, resource_kind="location")

    loc = OrgLocation(
        public_id=_gen_id("loc"),
        source_namespace=profile_meta.source_namespace,
        location_code=payload.location_code,
        location_name=payload.location_name,
        location_type=payload.location_type,
        status="ACTIVE",
        region_name=payload.region_name.strip() if payload.region_name else None,
        address=payload.address.strip() if payload.address else None,
        timezone=payload.timezone,
        currency=payload.currency,
        is_system_unknown=False,
        legacy_inventory_location=None,
    )
    session.add(loc)
    try:
        session.flush()
        if tenant_ctx is not None:
            bind_resource_to_tenant(
                session,
                tenant_db_id=tenant_ctx.tenant_db_id,
                workspace_db_id=tenant_ctx.workspace_db_id,
                resource_type="LOCATION",
                resource_ref_id=loc.public_id,
                source_namespace=loc.source_namespace,
            )
        session.commit()
    except IntegrityError:
        session.rollback()
        raise OrgResourceConflictError() from None
    session.refresh(loc)
    return _to_location_item(loc)


def update_org_location(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str,
    payload: UpdateOrgLocationRequest,
) -> OrgLocationItem:
    profile_meta = resolve_sales_source_profile(settings)
    ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile_meta.source_namespace,
    )
    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == profile_meta.source_namespace,
            OrgLocation.public_id == location_id,
        )
    )
    if loc is None:
        raise OrgResourceNotFoundError("Không tìm thấy đơn vị/cửa hàng tương ứng.")
    assert_location_id_permitted(scope, loc.public_id)

    if loc.is_system_unknown:
        raise OrgValidationError(
            "Không thể chỉnh sửa hoặc lưu trữ nhóm đơn vị mặc định 'Chưa xác định đơn vị'."
        )

    if payload.location_name is not None:
        loc.location_name = payload.location_name
    if payload.location_type is not None:
        loc.location_type = payload.location_type
    if payload.status is not None:
        loc.status = payload.status
    if payload.region_name is not None:
        loc.region_name = payload.region_name.strip() or None
    if payload.address is not None:
        loc.address = payload.address.strip() or None
    if payload.timezone is not None:
        loc.timezone = payload.timezone
    if payload.currency is not None:
        loc.currency = payload.currency
    loc.updated_at = _utc_now()

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise OrgResourceConflictError() from None
    session.refresh(loc)
    return _to_location_item(loc)


def list_org_calendar(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
) -> OrgCalendarResponse:
    profile_meta = resolve_sales_source_profile(settings)
    ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile_meta.source_namespace,
    )
    if not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    if location_id is not None and location_id.strip():
        assert_location_id_permitted(scope, location_id)

    locs_by_id = {
        loc.id: loc
        for loc in session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == profile_meta.source_namespace
            )
        )
    }

    stmt = select(OrgBusinessCalendarDay).where(
        OrgBusinessCalendarDay.source_namespace == profile_meta.source_namespace
    )
    if location_id is not None and location_id.strip():
        target = next(
            (loc for loc in locs_by_id.values() if loc.public_id == location_id.strip()),
            None,
        )
        if target is None:
            raise OrgResourceNotFoundError("Không tìm thấy đơn vị cần xem lịch.")
        stmt = stmt.where(
            (OrgBusinessCalendarDay.location_id.is_(None))
            | (OrgBusinessCalendarDay.location_id == target.id)
        )
    elif not scope.has_all_access:
        stmt = stmt.where(
            (OrgBusinessCalendarDay.location_id.is_(None))
            | (OrgBusinessCalendarDay.location_id.in_(scope.allowed_location_ids))
        )

    rows = list(
        session.scalars(stmt.order_by(OrgBusinessCalendarDay.calendar_date.desc()))
    )
    items = [
        OrgCalendarDayItem(
            calendar_id=r.public_id,
            location_id=locs_by_id[r.location_id].public_id
            if r.location_id is not None and r.location_id in locs_by_id
            else None,
            location_name=locs_by_id[r.location_id].location_name
            if r.location_id is not None and r.location_id in locs_by_id
            else "Toàn hệ thống",
            calendar_date=r.calendar_date,
            day_status=r.day_status,  # type: ignore[arg-type]
            label=r.label,
        )
        for r in rows
    ]
    return OrgCalendarResponse(
        source_namespace=profile_meta.source_namespace,
        items=items,
        total=len(items),
    )


def upsert_org_calendar_day(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpsertCalendarDayRequest,
) -> OrgCalendarDayItem:
    profile_meta = resolve_sales_source_profile(settings)
    ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile_meta.source_namespace,
    )
    loc_obj: OrgLocation | None = None
    if payload.location_id is not None and payload.location_id.strip():
        assert_location_id_permitted(scope, payload.location_id)
        loc_obj = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == profile_meta.source_namespace,
                OrgLocation.public_id == payload.location_id.strip(),
            )
        )
        if loc_obj is None:
            raise OrgResourceNotFoundError("Không tìm thấy đơn vị cho ngày lịch đã chọn.")
    elif not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Chỉ quản trị viên hoặc tài khoản toàn hệ thống mới được chỉnh lịch chung toàn doanh nghiệp."
        )

    existing = session.scalar(
        select(OrgBusinessCalendarDay).where(
            OrgBusinessCalendarDay.source_namespace == profile_meta.source_namespace,
            OrgBusinessCalendarDay.location_id == (loc_obj.id if loc_obj else None)
            if loc_obj is not None
            else OrgBusinessCalendarDay.location_id.is_(None),
            OrgBusinessCalendarDay.calendar_date == payload.calendar_date,
        )
    )
    cleaned_label = payload.label.strip() if payload.label else None
    if existing is None:
        existing = OrgBusinessCalendarDay(
            public_id=_gen_id("cal"),
            source_namespace=profile_meta.source_namespace,
            location_id=loc_obj.id if loc_obj is not None else None,
            calendar_date=payload.calendar_date,
            day_status=payload.day_status,
            label=cleaned_label,
        )
        session.add(existing)
    else:
        existing.day_status = payload.day_status
        existing.label = cleaned_label
        existing.updated_at = _utc_now()
    session.commit()
    session.refresh(existing)
    return OrgCalendarDayItem(
        calendar_id=existing.public_id,
        location_id=loc_obj.public_id if loc_obj is not None else None,
        location_name=loc_obj.location_name if loc_obj is not None else "Toàn hệ thống",
        calendar_date=existing.calendar_date,
        day_status=existing.day_status,  # type: ignore[arg-type]
        label=existing.label,
    )


def delete_org_calendar_day(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    calendar_id: str,
) -> None:
    profile_meta = resolve_sales_source_profile(settings)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile_meta.source_namespace,
    )
    entry = session.scalar(
        select(OrgBusinessCalendarDay).where(
            OrgBusinessCalendarDay.source_namespace == profile_meta.source_namespace,
            OrgBusinessCalendarDay.public_id == calendar_id,
        )
    )
    if entry is None:
        raise OrgResourceNotFoundError("Không tìm thấy ngày lịch cần xóa.")
    if entry.location_id is None:
        if not scope.has_all_access:
            raise LocationAccessDeniedError()
    else:
        loc = session.scalar(select(OrgLocation).where(OrgLocation.id == entry.location_id))
        if loc is not None:
            assert_location_id_permitted(scope, loc.public_id)
    session.delete(entry)
    session.commit()


def list_channel_mappings(
    session: Session,
    *,
    settings: Settings,
) -> OrgChannelMappingsResponse:
    profile_meta = resolve_sales_source_profile(settings)
    ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    locs = {
        loc.id: loc
        for loc in session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == profile_meta.source_namespace
            )
        )
    }
    rows = list(
        session.scalars(
            select(OrgChannelLocationMapping)
            .where(
                OrgChannelLocationMapping.source_namespace
                == profile_meta.source_namespace
            )
            .order_by(OrgChannelLocationMapping.legacy_channel.asc())
        )
    )
    items: list[OrgChannelMappingItem] = []
    verified_count = 0
    unmapped_count = 0
    for r in rows:
        loc = locs.get(r.location_id)
        if loc is None:
            continue
        if r.mapping_status == "VERIFIED":
            verified_count += 1
        else:
            unmapped_count += 1
        items.append(
            OrgChannelMappingItem(
                mapping_id=r.public_id,
                legacy_channel=r.legacy_channel,
                location_id=loc.public_id,
                location_code=loc.location_code,
                location_name=loc.location_name,
                mapping_status=r.mapping_status,  # type: ignore[arg-type]
                confidence_basis=r.confidence_basis,
                notes=r.notes,
                updated_at=r.updated_at,
            )
        )
    return OrgChannelMappingsResponse(
        source_namespace=profile_meta.source_namespace,
        verified_count=verified_count,
        unmapped_count=unmapped_count,
        items=items,
    )


def update_channel_mapping(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    mapping_id: str,
    payload: UpdateChannelMappingRequest,
) -> OrgChannelMappingItem:
    profile_meta = resolve_sales_source_profile(settings)
    unknown_loc = ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    mapping = session.scalar(
        select(OrgChannelLocationMapping).where(
            OrgChannelLocationMapping.source_namespace == profile_meta.source_namespace,
            OrgChannelLocationMapping.public_id == mapping_id,
        )
    )
    if mapping is None:
        raise OrgResourceNotFoundError("Không tìm thấy liên kết kênh bán cần cập nhật.")

    if payload.mapping_status == "UNMAPPED":
        target_loc = unknown_loc
        basis = "LEGACY_CHANNEL_NOT_STORE"
    else:
        target_loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == profile_meta.source_namespace,
                OrgLocation.public_id == payload.location_id,
            )
        )
        if target_loc is None:
            raise OrgResourceNotFoundError("Không tìm thấy đơn vị đích để liên kết.")
        if target_loc.is_system_unknown:
            raise OrgValidationError(
                "Không thể đánh dấu Đã xác minh khi gán vào nhóm 'Chưa xác định đơn vị'."
            )
        basis = "ADMIN_CONFIRMED"

    mapping.location_id = target_loc.id
    mapping.mapping_status = payload.mapping_status
    mapping.confidence_basis = basis
    mapping.notes = payload.notes.strip() if payload.notes else mapping.notes
    mapping.updated_by_user_id = current_user.id
    mapping.updated_at = _utc_now()
    session.commit()
    session.refresh(mapping)
    return OrgChannelMappingItem(
        mapping_id=mapping.public_id,
        legacy_channel=mapping.legacy_channel,
        location_id=target_loc.public_id,
        location_code=target_loc.location_code,
        location_name=target_loc.location_name,
        mapping_status=mapping.mapping_status,  # type: ignore[arg-type]
        confidence_basis=mapping.confidence_basis,
        notes=mapping.notes,
        updated_at=mapping.updated_at,
    )


def list_user_memberships(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic | None = None,
) -> OrgMembershipsResponse:
    from app.modules.tenant.context import (
        DEFAULT_TENANT_CODE,
        get_current_tenant_execution_context,
        resolve_execution_tenant_context,
        tenant_tables_exist,
    )
    from app.modules.tenant.models import TenantMembership

    profile_meta = resolve_sales_source_profile(settings)
    ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    tenant_ctx = (
        resolve_execution_tenant_context(
            session,
            settings=settings,
            current_user=current_user,
        )
        if current_user is not None
        else get_current_tenant_execution_context()
    )
    users = list(session.scalars(select(AuthUser).where(AuthUser.deleted_at.is_(None)).order_by(AuthUser.id.asc())))
    if tenant_ctx is not None and tenant_tables_exist(session):
        active_tenant_uids = set(
            session.scalars(
                select(TenantMembership.user_id).where(
                    TenantMembership.tenant_id == tenant_ctx.tenant_db_id,
                    TenantMembership.is_active.is_(True),
                )
            )
        )
        if tenant_ctx.tenant_code != DEFAULT_TENANT_CODE:
            users = [u for u in users if u.id in active_tenant_uids]
        else:
            other_tenant_uids = set(
                session.scalars(
                    select(TenantMembership.user_id).where(
                        TenantMembership.tenant_id != tenant_ctx.tenant_db_id,
                        TenantMembership.is_active.is_(True),
                    )
                )
            )
            users = [
                u for u in users if u.id in active_tenant_uids or u.id not in other_tenant_uids
            ]
    locs = {
        loc.id: loc
        for loc in session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == profile_meta.source_namespace
            )
        )
    }
    memberships = list(
        session.scalars(
            select(UserLocationMembership).where(
                UserLocationMembership.source_namespace == profile_meta.source_namespace,
                UserLocationMembership.is_active.is_(True),
            )
        )
    )
    by_user: dict[int, list[OrgLocation]] = defaultdict(list)
    for m in memberships:
        loc = locs.get(m.location_id)
        if loc is not None:
            by_user[m.user_id].append(loc)

    views: list[UserLocationMembershipView] = []
    for u in users:
        assigned = sorted(by_user.get(u.id, []), key=lambda item: item.location_name)
        mode: LocationAccessMode = (
            "ALL_LOCATIONS"
            if u.role == "admin" or u.location_access_mode == "ALL_LOCATIONS"
            else "SCOPED"
        )
        views.append(
            UserLocationMembershipView(
                user_id=u.id,
                username=u.username,
                display_name=u.display_name,
                role=u.role,
                is_active=bool(u.is_active),
                location_access_mode=mode,
                location_ids=[loc.public_id for loc in assigned],
                location_names=[loc.location_name for loc in assigned],
            )
        )
    return OrgMembershipsResponse(
        source_namespace=profile_meta.source_namespace,
        users=views,
    )


def update_user_memberships(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    target_user_id: int,
    payload: UpdateUserMembershipsRequest,
) -> UserLocationMembershipView:
    profile_meta = resolve_sales_source_profile(settings)
    ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    target = session.scalar(select(AuthUser).where(AuthUser.id == target_user_id).with_for_update())
    if target is None or target.deleted_at is not None:
        raise OrgResourceNotFoundError("Không tìm thấy tài khoản cần phân quyền đơn vị.")

    if target.role == "admin" and payload.location_access_mode != "ALL_LOCATIONS":
        raise OrgValidationError(
            "Quản trị viên hệ thống luôn có phạm vi truy cập toàn bộ đơn vị."
        )
    is_branch_role = target.role in ("branch_manager", "branch_staff")
    if is_branch_role and payload.location_access_mode != "SCOPED":
        raise OrgValidationError(
            "Tài khoản chi nhánh bắt buộc giới hạn theo chi nhánh (SCOPED)."
        )

    requested_pub_ids = list(dict.fromkeys(pid.strip() for pid in payload.location_ids if pid.strip()))
    if is_branch_role and not requested_pub_ids:
        raise OrgValidationError(
            "Tài khoản chi nhánh phải được gán ít nhất một chi nhánh đang hoạt động."
        )
    resolved_locs: list[OrgLocation] = []
    if requested_pub_ids:
        found = list(
            session.scalars(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == profile_meta.source_namespace,
                    OrgLocation.public_id.in_(requested_pub_ids),
                )
            )
        )
        found_by_pub = {loc.public_id: loc for loc in found}
        missing = [pid for pid in requested_pub_ids if pid not in found_by_pub]
        if missing:
            raise OrgResourceNotFoundError("Một hoặc nhiều đơn vị được chọn không tồn tại.")
        resolved_locs = [found_by_pub[pid] for pid in requested_pub_ids]
        if is_branch_role:
            for loc in resolved_locs:
                if loc.is_system_unknown or loc.status != "ACTIVE":
                    raise OrgValidationError(
                        "Tài khoản chi nhánh chỉ được gán vào chi nhánh đang hoạt động."
                    )

    prev_mode = target.location_access_mode
    prev_loc_ids = set(
        session.scalars(
            select(UserLocationMembership.location_id).where(
                UserLocationMembership.user_id == target.id,
                UserLocationMembership.source_namespace == profile_meta.source_namespace,
                UserLocationMembership.is_active.is_(True),
            )
        )
    )
    next_mode = "ALL_LOCATIONS" if target.role == "admin" else payload.location_access_mode
    next_loc_ids = {loc.id for loc in resolved_locs}
    now = _utc_now()

    target.location_access_mode = next_mode
    target.updated_at = now

    session.execute(
        delete(UserLocationMembership).where(
            UserLocationMembership.user_id == target.id,
            UserLocationMembership.source_namespace == profile_meta.source_namespace,
        )
    )
    for loc in resolved_locs:
        session.add(
            UserLocationMembership(
                user_id=target.id,
                location_id=loc.id,
                source_namespace=profile_meta.source_namespace,
                is_active=True,
                granted_by_user_id=current_user.id,
            )
        )

    if target.location_access_mode == "SCOPED":
        allowed_pubs = {loc.public_id for loc in resolved_locs}
        pref = session.scalar(
            select(UserOrgPreference).where(
                UserOrgPreference.user_id == target.id,
                UserOrgPreference.source_namespace == profile_meta.source_namespace,
            )
        )
        if pref is not None and pref.selected_location_public_id not in allowed_pubs:
            pref.selected_location_public_id = None
            pref.updated_at = now

    # Revoke active sessions if previously granted access is removed/switched or a branch role changes branches
    scope_narrowed_or_switched = (
        prev_mode != next_mode
        or bool(prev_loc_ids - next_loc_ids)
        or (is_branch_role and prev_loc_ids != next_loc_ids)
    )
    if scope_narrowed_or_switched:
        from sqlalchemy import update as sa_update
        from app.modules.auth.models import AuthSession

        session.execute(
            sa_update(AuthSession)
            .where(AuthSession.user_id == target.id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        if next_mode == "SCOPED":
            try:
                from app.modules.messaging.service import (
                    deactivate_user_branch_memberships_in_tx,
                )

                deactivate_user_branch_memberships_in_tx(
                    session,
                    source_namespace=profile_meta.source_namespace,
                    user_id=target.id,
                    allowed_location_ids=next_loc_ids,
                    now=now,
                )
            except ImportError:
                pass

    record_central_audit_event_safe(
        session,
        source_namespace=profile_meta.source_namespace,
        event_domain="ACCESS_CONTROL",
        event_action="MEMBERSHIP_SCOPE_UPDATED",
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=resolved_locs[0].id if len(resolved_locs) == 1 else None,
        target_type="AUTH_USER_SCOPE",
        target_id=target.username,
        outcome="SUCCEEDED",
        summary_vi=(
            f"Cập nhật phạm vi chi nhánh cho tài khoản {target.username}: "
            f"{target.location_access_mode} ({len(resolved_locs)} đơn vị)."
        ),
        details={
            "target_username": target.username,
            "location_access_mode": target.location_access_mode,
            "location_ids": [loc.public_id for loc in resolved_locs],
        },
    )

    session.commit()
    sorted_locs = sorted(resolved_locs, key=lambda item: item.location_name)
    return UserLocationMembershipView(
        user_id=target.id,
        username=target.username,
        display_name=target.display_name,
        role=target.role,
        is_active=bool(target.is_active),
        location_access_mode=target.location_access_mode,  # type: ignore[arg-type]
        location_ids=[loc.public_id for loc in sorted_locs],
        location_names=[loc.location_name for loc in sorted_locs],
    )


def get_user_org_preference(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> UserOrgPreferenceResponse:
    profile_meta = resolve_sales_source_profile(settings)
    ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile_meta.source_namespace,
    )
    pref = session.scalar(
        select(UserOrgPreference).where(
            UserOrgPreference.user_id == current_user.id,
            UserOrgPreference.source_namespace == profile_meta.source_namespace,
        )
    )
    selected_id: str | None = pref.selected_location_public_id if pref else None
    selected_name: str | None = None
    if selected_id:
        if not scope.has_all_access and selected_id not in scope.allowed_location_public_ids:
            selected_id = None
        else:
            loc = session.scalar(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == profile_meta.source_namespace,
                    OrgLocation.public_id == selected_id,
                    OrgLocation.status == "ACTIVE",
                )
            )
            if loc is None:
                selected_id = None
            else:
                selected_name = loc.location_name

    return UserOrgPreferenceResponse(
        source_namespace=profile_meta.source_namespace,
        location_access_mode="ALL_LOCATIONS" if scope.has_all_access else "SCOPED",
        selected_location_id=selected_id,
        selected_location_name=selected_name,
    )


def update_user_org_preference(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateUserOrgPreferenceRequest,
) -> UserOrgPreferenceResponse:
    profile_meta = resolve_sales_source_profile(settings)
    ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile_meta.source_namespace,
    )
    if not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    selected_id = payload.selected_location_id.strip() if payload.selected_location_id else None
    selected_name: str | None = None
    if selected_id:
        assert_location_id_permitted(scope, selected_id)
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == profile_meta.source_namespace,
                OrgLocation.public_id == selected_id,
                OrgLocation.status == "ACTIVE",
            )
        )
        if loc is None:
            raise OrgResourceNotFoundError("Không tìm thấy đơn vị đang chọn.")
        selected_name = loc.location_name

    pref = session.scalar(
        select(UserOrgPreference).where(
            UserOrgPreference.user_id == current_user.id,
            UserOrgPreference.source_namespace == profile_meta.source_namespace,
        )
    )
    if pref is None:
        pref = UserOrgPreference(
            user_id=current_user.id,
            source_namespace=profile_meta.source_namespace,
            selected_location_public_id=selected_id,
        )
        session.add(pref)
    else:
        pref.selected_location_public_id = selected_id
        pref.updated_at = _utc_now()
    session.commit()
    return UserOrgPreferenceResponse(
        source_namespace=profile_meta.source_namespace,
        location_access_mode="ALL_LOCATIONS" if scope.has_all_access else "SCOPED",
        selected_location_id=selected_id,
        selected_location_name=selected_name,
    )


def _aggregate_sales_by_channel(
    settings: Settings,
    *,
    start_date: date | None,
    end_date: date | None,
) -> tuple[str, dict[str, tuple[int, int, int]], int]:
    """Return (currency, {channel: (revenue, orders_count, units_sold)}, total_distinct_orders)."""
    from app.modules.analytics.repository import _GOLD_ANALYTICS_CACHE, _snapshot_cache_fingerprint

    repo = resolve_analytics_repository(settings)
    if isinstance(repo, GoldDuckDbAnalyticsRepository):
        snap = repo._load_snapshot()  # noqa: SLF001
        silver = snap.silver_valid_parquet
        if silver is None or not silver.is_file():
            raise DataSourceUnavailableError()
        cache_key = (
            *_snapshot_cache_fingerprint(snap),
            "org_sales_by_channel",
            start_date.isoformat() if start_date else None,
            end_date.isoformat() if end_date else None,
        )
        cached = _GOLD_ANALYTICS_CACHE.get(cache_key)
        if cached is not None:
            return cached
        lit = "'" + silver.as_posix().replace("'", "''") + "'"
        conn = duckdb.connect(":memory:")
        try:
            cols = {
                str(c[0])
                for c in conn.execute(f"DESCRIBE SELECT * FROM read_parquet({lit})").fetchall()
            }
            conds = ["1 = 1"]
            params: list[object] = []
            if start_date is not None:
                conds.append("order_date >= ?")
                params.append(start_date)
            if end_date is not None:
                conds.append("order_date <= ?")
                params.append(end_date)
            where_sql = " AND ".join(conds)

            if "channel" not in cols:
                row = conn.execute(
                    f"""
                    SELECT
                        CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                        CAST(COUNT(DISTINCT order_id) AS BIGINT),
                        CAST(COALESCE(SUM(quantity), 0) AS BIGINT)
                    FROM read_parquet({lit})
                    WHERE {where_sql}
                    """,
                    params,
                ).fetchone()
                rev = int(row[0]) if row else 0
                orders = int(row[1]) if row else 0
                units = int(row[2]) if row else 0
                res_no_ch = (snap.manifest.currency, {"": (rev, orders, units)}, orders)
                _GOLD_ANALYTICS_CACHE.set(cache_key, res_no_ch)
                return res_no_ch

            rows = conn.execute(
                f"""
                SELECT
                    COALESCE(NULLIF(TRIM(CAST(channel AS VARCHAR)), ''), '') AS ch,
                    CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                    CAST(COUNT(DISTINCT order_id) AS BIGINT),
                    CAST(COALESCE(SUM(quantity), 0) AS BIGINT)
                FROM read_parquet({lit})
                WHERE {where_sql}
                GROUP BY ch
                """,
                params,
            ).fetchall()
            tot_row = conn.execute(
                f"SELECT CAST(COUNT(DISTINCT order_id) AS BIGINT) FROM read_parquet({lit}) WHERE {where_sql}",
                params,
            ).fetchone()
            res_ch = (
                snap.manifest.currency,
                {str(r[0]): (int(r[1]), int(r[2]), int(r[3])) for r in rows},
                int(tot_row[0]) if tot_row else 0,
            )
            _GOLD_ANALYTICS_CACHE.set(cache_key, res_ch)
            return res_ch
        finally:
            conn.close()

    records = load_sales_records(repo.csv_path) if isinstance(repo, CsvDemoAnalyticsRepository) else []
    filtered = [
        r
        for r in records
        if (start_date is None or r.order_date >= start_date)
        and (end_date is None or r.order_date <= end_date)
    ]
    by_chan: dict[str, dict[str, object]] = defaultdict(
        lambda: {"rev": 0, "orders": set(), "units": 0}
    )
    all_orders: set[str] = set()
    for r in filtered:
        ch = (r.channel or "").strip() if getattr(r, "channel", None) else ""
        b = by_chan[ch]
        b["rev"] = int(b["rev"]) + r.line_revenue  # type: ignore[arg-type]
        b["units"] = int(b["units"]) + r.quantity  # type: ignore[arg-type]
        b["orders"].add(r.order_id)  # type: ignore[union-attr]
        all_orders.add(r.order_id)
    return (
        "VND",
        {
            ch: (int(v["rev"]), len(v["orders"]), int(v["units"]))  # type: ignore[arg-type]
            for ch, v in by_chan.items()
        },
        len(all_orders),
    )


def _aggregate_sales_by_direct_location(
    settings: Settings,
    *,
    start_date: date | None,
    end_date: date | None,
) -> tuple[
    str,
    dict[str, tuple[int, int, int, int | None, int | None, int]],
    tuple[int, int, int, int | None, int | None, int],
    bool,
] | None:
    """Aggregate sales directly by Silver/Gold location_id when populated.

    Returns None when the active snapshot does not carry direct location_id values,
    so callers seamlessly fall back to legacy channel mapping.
    """
    from app.modules.analytics.repository import _GOLD_ANALYTICS_CACHE, _snapshot_cache_fingerprint

    repo = resolve_analytics_repository(settings)
    if not isinstance(repo, GoldDuckDbAnalyticsRepository):
        return None
    snap = repo._load_snapshot()  # noqa: SLF001
    direct_cache_key = (
        *_snapshot_cache_fingerprint(snap),
        "org_sales_by_direct_loc",
        start_date.isoformat() if start_date else None,
        end_date.isoformat() if end_date else None,
    )
    cached_direct = _GOLD_ANALYTICS_CACHE.get(direct_cache_key)
    if cached_direct is not None:
        return None if cached_direct == "__NONE__" else cached_direct

    # Fast path: unfiltered query can read Gold branch_summary.parquet directly.
    if (
        start_date is None
        and end_date is None
        and snap.branch_summary_parquet is not None
        and snap.branch_summary_parquet.is_file()
    ):
        b_lit = "'" + snap.branch_summary_parquet.as_posix().replace("'", "''") + "'"
        conn = duckdb.connect(":memory:")
        try:
            rows = conn.execute(
                f"""
                SELECT
                    CAST(location_id AS VARCHAR),
                    CAST(COALESCE(revenue, 0) AS BIGINT),
                    CAST(COALESCE(orders_count, 0) AS BIGINT),
                    CAST(COALESCE(units_sold, 0) AS BIGINT),
                    CAST(total_cogs AS BIGINT),
                    CAST(total_gross_profit AS BIGINT),
                    CAST(COALESCE(cost_covered_revenue, 0) AS BIGINT)
                FROM read_parquet({b_lit})
                """
            ).fetchall()
        finally:
            conn.close()

        has_direct = any(str(r[0]) not in ("__UNMAPPED__", "UNMAPPED", "") for r in rows)
        if not has_direct:
            _GOLD_ANALYTICS_CACHE.set(direct_cache_key, "__NONE__")
            return None
        by_loc: dict[str, tuple[int, int, int, int | None, int | None, int]] = {}
        unmapped = (0, 0, 0, None, None, 0)
        has_cost = False
        for r in rows:
            lid = str(r[0])
            cogs_v = int(r[4]) if r[4] is not None else None
            gp_v = int(r[5]) if r[5] is not None else None
            cov_rev = int(r[6])
            if cogs_v is not None or gp_v is not None:
                has_cost = True
            entry = (int(r[1]), int(r[2]), int(r[3]), cogs_v, gp_v, cov_rev)
            if lid in ("__UNMAPPED__", "UNMAPPED", ""):
                unmapped = entry
            else:
                by_loc[lid] = entry
        fast_res = (snap.manifest.currency, by_loc, unmapped, has_cost)
        _GOLD_ANALYTICS_CACHE.set(direct_cache_key, fast_res)
        return fast_res

    silver = snap.silver_valid_parquet
    if silver is None or not silver.is_file():
        return None
    s_lit = "'" + silver.as_posix().replace("'", "''") + "'"
    conn = duckdb.connect(":memory:")
    try:
        cols = {
            str(c[0])
            for c in conn.execute(f"DESCRIBE SELECT * FROM read_parquet({s_lit})").fetchall()
        }
        if "location_id" not in cols:
            _GOLD_ANALYTICS_CACHE.set(direct_cache_key, "__NONE__")
            return None
        has_loc_row = conn.execute(
            f"""
            SELECT 1 FROM read_parquet({s_lit})
            WHERE location_id IS NOT NULL AND TRIM(CAST(location_id AS VARCHAR)) <> ''
            LIMIT 1
            """
        ).fetchone()
        if has_loc_row is None:
            _GOLD_ANALYTICS_CACHE.set(direct_cache_key, "__NONE__")
            return None

        has_cost_cols = {"line_cogs", "line_gross_profit"}.issubset(cols)
        conds = ["1 = 1"]
        params: list[object] = []
        if start_date is not None:
            conds.append("order_date >= ?")
            params.append(start_date)
        if end_date is not None:
            conds.append("order_date <= ?")
            params.append(end_date)
        where_sql = " AND ".join(conds)

        cogs_sql = (
            "CASE WHEN COUNT(line_cogs) > 0 THEN CAST(SUM(line_cogs) AS BIGINT) ELSE NULL END"
            if has_cost_cols
            else "CAST(NULL AS BIGINT)"
        )
        gp_sql = (
            "CASE WHEN COUNT(line_gross_profit) > 0 THEN CAST(SUM(line_gross_profit) AS BIGINT) ELSE NULL END"
            if has_cost_cols
            else "CAST(NULL AS BIGINT)"
        )
        cov_sql = (
            "CAST(COALESCE(SUM(CASE WHEN line_cogs IS NOT NULL THEN line_revenue ELSE 0 END), 0) AS BIGINT)"
            if has_cost_cols
            else "CAST(0 AS BIGINT)"
        )
        rows = conn.execute(
            f"""
            SELECT
                COALESCE(NULLIF(TRIM(CAST(location_id AS VARCHAR)), ''), 'UNMAPPED') AS loc_key,
                CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                CAST(COUNT(DISTINCT order_id) AS BIGINT),
                CAST(COALESCE(SUM(quantity), 0) AS BIGINT),
                {cogs_sql},
                {gp_sql},
                {cov_sql}
            FROM read_parquet({s_lit})
            WHERE {where_sql}
            GROUP BY loc_key
            """,
            params,
        ).fetchall()
    finally:
        conn.close()

    by_loc = {}
    unmapped = (0, 0, 0, None, None, 0)
    has_cost = False
    for r in rows:
        lid = str(r[0])
        cogs_v = int(r[4]) if r[4] is not None else None
        gp_v = int(r[5]) if r[5] is not None else None
        cov_rev = int(r[6])
        if cogs_v is not None or gp_v is not None:
            has_cost = True
        entry = (int(r[1]), int(r[2]), int(r[3]), cogs_v, gp_v, cov_rev)
        if lid == "UNMAPPED":
            unmapped = entry
        else:
            by_loc[lid] = entry
    full_res = (snap.manifest.currency, by_loc, unmapped, has_cost)
    _GOLD_ANALYTICS_CACHE.set(direct_cache_key, full_res)
    return full_res


@hide_cost_without_permission
def compute_branch_performance(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    location_id: str | None = None,
) -> BranchPerformanceResponse:
    """Compute reconciled branch revenue and profit breakdown (direct location_id first, channel fallback)."""
    if start_date is not None and end_date is not None and start_date > end_date:
        raise OrgValidationError("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.")

    profile_meta = resolve_sales_source_profile(settings)
    unknown_loc = ensure_org_baseline_for_namespace(
        session,
        source_namespace=profile_meta.source_namespace,
        settings=settings,
    )
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile_meta.source_namespace,
    )
    if not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    req_loc = location_id.strip() if location_id and location_id.strip() else None
    if req_loc is not None:
        assert_location_id_permitted(scope, req_loc)

    locs = {
        loc.id: loc
        for loc in session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == profile_meta.source_namespace
            )
        )
    }
    locs_by_pub = {loc.public_id: loc for loc in locs.values()}

    direct_agg = _aggregate_sales_by_direct_location(
        settings,
        start_date=start_date,
        end_date=end_date,
    )
    if direct_agg is not None:
        currency, by_loc_pub, unmapped_tuple, _ = direct_agg
        matched_entries: list[tuple[OrgLocation, tuple[int, int, int, int | None, int | None, int]]] = []
        unmapped_rev, unmapped_orders, unmapped_units, unm_cogs, unm_gp, unm_cov = (
            unmapped_tuple if (scope.has_all_access and req_loc is None) else (0, 0, 0, None, None, 0)
        )

        for pub_id, stats in by_loc_pub.items():
            loc = locs_by_pub.get(pub_id)
            if loc is None or loc.is_system_unknown:
                if scope.has_all_access and req_loc is None:
                    unmapped_rev += stats[0]
                    unmapped_orders += stats[1]
                    unmapped_units += stats[2]
                    if stats[3] is not None:
                        unm_cogs = (unm_cogs or 0) + stats[3]
                    if stats[4] is not None:
                        unm_gp = (unm_gp or 0) + stats[4]
                    unm_cov += stats[5]
                continue
            if not scope.has_all_access and loc.id not in scope.allowed_location_ids:
                continue
            if req_loc is not None and loc.public_id != req_loc:
                continue
            matched_entries.append((loc, stats))

        mapped_rev = sum(st[0] for _, st in matched_entries)
        total_rev = mapped_rev + unmapped_rev
        coverage_pct = round(mapped_rev * 100.0 / total_rev, 2) if total_rev > 0 else 0.0

        all_cogs_vals = [st[3] for _, st in matched_entries if st[3] is not None]
        if unm_cogs is not None:
            all_cogs_vals.append(unm_cogs)
        all_gp_vals = [st[4] for _, st in matched_entries if st[4] is not None]
        if unm_gp is not None:
            all_gp_vals.append(unm_gp)
        total_cogs = sum(all_cogs_vals) if all_cogs_vals else None
        total_gp = sum(all_gp_vals) if all_gp_vals else None
        total_cov_rev = sum(st[5] for _, st in matched_entries) + unm_cov
        overall_margin = (
            round(total_gp * 100.0 / total_cov_rev, 2)
            if total_gp is not None and total_cov_rev > 0
            else None
        )
        overall_cost_cov = (
            round(total_cov_rev * 100.0 / total_rev, 2)
            if total_rev > 0 and total_cogs is not None
            else (0.0 if total_rev > 0 else None)
        )

        branches: list[BranchPerformanceItem] = []
        for loc, (rev, orders, units, cogs_v, gp_v, cov_rev) in sorted(
            matched_entries,
            key=lambda pair: (-pair[1][0], pair[0].location_name),
        ):
            margin_v = (
                round(gp_v * 100.0 / cov_rev, 2)
                if gp_v is not None and cov_rev > 0
                else None
            )
            cost_cov_v = (
                round(cov_rev * 100.0 / rev, 2)
                if rev > 0 and cogs_v is not None
                else (0.0 if rev > 0 else None)
            )
            profit_share_v = (
                round(gp_v * 100.0 / total_gp, 2)
                if gp_v is not None and total_gp not in (None, 0)
                else None
            )
            branches.append(
                BranchPerformanceItem(
                    location_id=loc.public_id,
                    location_code=loc.location_code,
                    location_name=loc.location_name,
                    location_type=loc.location_type,  # type: ignore[arg-type]
                    revenue=rev,
                    orders_count=orders,
                    units_sold=units,
                    share_pct=round(rev * 100.0 / total_rev, 2) if total_rev > 0 else 0.0,
                    aov=int(round(rev / orders)) if orders > 0 else 0,
                    cogs=cogs_v,
                    gross_profit=gp_v,
                    gross_margin_pct=margin_v,
                    cost_coverage_pct=cost_cov_v,
                    profit_share_pct=profit_share_v,
                )
            )

        unknown_item = (
            BranchPerformanceItem(
                location_id=unknown_loc.public_id,
                location_code=unknown_loc.location_code,
                location_name=unknown_loc.location_name,
                location_type="UNKNOWN",
                revenue=unmapped_rev,
                orders_count=unmapped_orders,
                units_sold=unmapped_units,
                share_pct=round(unmapped_rev * 100.0 / total_rev, 2) if total_rev > 0 else 0.0,
                aov=int(round(unmapped_rev / unmapped_orders)) if unmapped_orders > 0 else 0,
                cogs=unm_cogs,
                gross_profit=unm_gp,
                gross_margin_pct=(
                    round(unm_gp * 100.0 / unm_cov, 2)
                    if unm_gp is not None and unm_cov > 0
                    else None
                ),
                cost_coverage_pct=(
                    round(unm_cov * 100.0 / unmapped_rev, 2)
                    if unmapped_rev > 0 and unm_cogs is not None
                    else (0.0 if unmapped_rev > 0 else None)
                ),
                profit_share_pct=(
                    round(unm_gp * 100.0 / total_gp, 2)
                    if unm_gp is not None and total_gp not in (None, 0)
                    else None
                ),
            )
            if unmapped_rev > 0
            else None
        )

        is_applicable = len(branches) > 0 and mapped_rev > 0
        reason = (
            f"Đã đối chiếu trực tiếp {coverage_pct:.1f}% doanh thu theo {len(branches)} chi nhánh."
            if is_applicable
            else "Chưa có giao dịch thuộc phạm vi chi nhánh và khoảng thời gian đã chọn."
        )
        return BranchPerformanceResponse(
            status="APPLICABLE" if is_applicable else "NOT_APPLICABLE",
            source_namespace=profile_meta.source_namespace,
            currency=currency,
            coverage_pct=coverage_pct,
            mapped_revenue=mapped_rev,
            unmapped_revenue=unmapped_rev,
            total_revenue=total_rev,
            total_cogs=total_cogs,
            total_gross_profit=total_gp,
            overall_gross_margin_pct=overall_margin,
            overall_cost_coverage_pct=overall_cost_cov,
            reconciliation_delta=(mapped_rev + unmapped_rev) - total_rev,
            reason=reason,
            branches=branches,
            unknown_bucket=unknown_item,
        )

    mappings = {
        m.legacy_channel: m
        for m in session.scalars(
            select(OrgChannelLocationMapping).where(
                OrgChannelLocationMapping.source_namespace == profile_meta.source_namespace
            )
        )
    }

    currency, channel_totals, _ = _aggregate_sales_by_channel(
        settings,
        start_date=start_date,
        end_date=end_date,
    )

    verified_by_loc: dict[int, dict[str, int]] = defaultdict(
        lambda: {"rev": 0, "orders": 0, "units": 0}
    )
    unmapped_rev = 0
    unmapped_orders = 0
    unmapped_units = 0

    for chan, (rev, orders, units) in channel_totals.items():
        mapping = mappings.get(chan)
        if mapping is not None and mapping.mapping_status == "VERIFIED":
            loc = locs.get(mapping.location_id)
            if loc is not None and not loc.is_system_unknown:
                # Filter strictly to permitted locations when SCOPED
                if not scope.has_all_access and loc.id not in scope.allowed_location_ids:
                    continue
                if req_loc and loc.public_id != req_loc:
                    continue
                bucket = verified_by_loc[loc.id]
                bucket["rev"] += rev
                bucket["orders"] += orders
                bucket["units"] += units
                continue
        if scope.has_all_access and req_loc is None:
            unmapped_rev += rev
            unmapped_orders += orders
            unmapped_units += units

    mapped_rev = sum(v["rev"] for v in verified_by_loc.values())
    total_rev = mapped_rev + unmapped_rev
    coverage_pct = round(mapped_rev * 100.0 / total_rev, 2) if total_rev > 0 else 0.0

    branches = sorted(
        [
            BranchPerformanceItem(
                location_id=locs[loc_id].public_id,
                location_code=locs[loc_id].location_code,
                location_name=locs[loc_id].location_name,
                location_type=locs[loc_id].location_type,  # type: ignore[arg-type]
                revenue=vals["rev"],
                orders_count=vals["orders"],
                units_sold=vals["units"],
                share_pct=round(vals["rev"] * 100.0 / total_rev, 2)
                if total_rev > 0
                else 0.0,
                aov=int(round(vals["rev"] / vals["orders"])) if vals["orders"] > 0 else 0,
            )
            for loc_id, vals in verified_by_loc.items()
        ],
        key=lambda item: (-item.revenue, item.location_name),
    )

    unknown_item = (
        BranchPerformanceItem(
            location_id=unknown_loc.public_id,
            location_code=unknown_loc.location_code,
            location_name=unknown_loc.location_name,
            location_type="UNKNOWN",
            revenue=unmapped_rev,
            orders_count=unmapped_orders,
            units_sold=unmapped_units,
            share_pct=round(unmapped_rev * 100.0 / total_rev, 2)
            if total_rev > 0
            else 0.0,
            aov=int(round(unmapped_rev / unmapped_orders)) if unmapped_orders > 0 else 0,
        )
        if unmapped_rev > 0 or (scope.has_all_access and not branches)
        else None
    )

    is_applicable = len(branches) > 0 and mapped_rev > 0
    reason = (
        f"Đã đối chiếu {coverage_pct:.1f}% doanh thu gắn với {len(branches)} đơn vị xác minh."
        if is_applicable
        else "Dữ liệu bán hàng hiện chỉ ghi nhận kênh bán tổng hợp, chưa có liên kết tới từng cửa hàng để tính hiệu suất chi nhánh."
    )
    return BranchPerformanceResponse(
        status="APPLICABLE" if is_applicable else "NOT_APPLICABLE",
        source_namespace=profile_meta.source_namespace,
        currency=currency,
        coverage_pct=coverage_pct,
        mapped_revenue=mapped_rev,
        unmapped_revenue=unmapped_rev,
        total_revenue=total_rev,
        reconciliation_delta=(mapped_rev + unmapped_rev) - total_rev,
        reason=reason,
        branches=branches,
        unknown_bucket=unknown_item,
    )
