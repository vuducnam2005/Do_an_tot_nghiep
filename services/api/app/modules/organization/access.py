from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import LocationAccessDeniedError
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)


@dataclass(frozen=True)
class UserLocationScope:
    """Resolved row-level data access scope for a user within a source_namespace."""

    enforced: bool
    has_all_access: bool
    location_access_mode: str
    allowed_location_ids: tuple[int, ...]
    allowed_location_public_ids: tuple[str, ...]
    allowed_location_names: tuple[str, ...]
    allowed_inventory_location_names: tuple[str, ...]
    allowed_sales_channels: tuple[str, ...] | None


def _open_scope_from_user_only(current_user: AuthUserPublic) -> UserLocationScope:
    if current_user.role == "admin" or current_user.location_access_mode == "ALL_LOCATIONS":
        return UserLocationScope(
            enforced=False,
            has_all_access=True,
            location_access_mode="ALL_LOCATIONS",
            allowed_location_ids=(),
            allowed_location_public_ids=(),
            allowed_location_names=(),
            allowed_inventory_location_names=(),
            allowed_sales_channels=None,
        )
    return UserLocationScope(
        enforced=True,
        has_all_access=False,
        location_access_mode="SCOPED",
        allowed_location_ids=(),
        allowed_location_public_ids=(),
        allowed_location_names=(),
        allowed_inventory_location_names=(),
        allowed_sales_channels=(),
    )


def resolve_user_location_scope_from_session(
    session: Session,
    *,
    current_user: AuthUserPublic,
    source_namespace: str,
) -> UserLocationScope:
    """Resolve user's active location memberships using an open SQLAlchemy Session."""
    loc_count = int(
        session.scalar(
            select(func.count(OrgLocation.id)).where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.is_system_unknown.is_(False),
            )
        )
        or 0
    )

    if loc_count == 0:
        if current_user.role != "admin":
            if current_user.location_access_mode == "SCOPED" or current_user.role in (
                "branch_manager",
                "branch_staff",
            ):
                return UserLocationScope(
                    enforced=True,
                    has_all_access=False,
                    location_access_mode="SCOPED",
                    allowed_location_ids=(),
                    allowed_location_public_ids=(),
                    allowed_location_names=(),
                    allowed_inventory_location_names=(),
                    allowed_sales_channels=(),
                )

    all_locations = list(
        session.scalars(
            select(OrgLocation)
            .where(OrgLocation.source_namespace == source_namespace)
            .order_by(OrgLocation.location_name.asc(), OrgLocation.id.asc())
        )
    )

    try:
        from app.modules.tenant.context import (
            DEFAULT_TENANT_CODE,
            get_current_tenant_execution_context,
        )
        from app.modules.tenant.models import TenantResourceBinding

        tenant_ctx = get_current_tenant_execution_context()
        if tenant_ctx is not None and tenant_ctx.tenant_code != DEFAULT_TENANT_CODE:
            bound_refs = set(
                session.scalars(
                    select(TenantResourceBinding.resource_ref_id).where(
                        TenantResourceBinding.tenant_id == tenant_ctx.tenant_db_id,
                        TenantResourceBinding.resource_type == "LOCATION",
                    )
                )
            )
            all_locations = [
                loc for loc in all_locations if loc.public_id in bound_refs
            ]
    except Exception:
        pass

    db_user = session.scalar(select(AuthUser).where(AuthUser.id == current_user.id))
    effective_mode = (
        db_user.location_access_mode
        if db_user is not None
        else current_user.location_access_mode
    )
    if current_user.role == "admin" or effective_mode == "ALL_LOCATIONS":
        return UserLocationScope(
            enforced=True,
            has_all_access=True,
            location_access_mode="ALL_LOCATIONS",
            allowed_location_ids=tuple(loc.id for loc in all_locations),
            allowed_location_public_ids=tuple(loc.public_id for loc in all_locations),
            allowed_location_names=tuple(loc.location_name for loc in all_locations),
            allowed_inventory_location_names=tuple(
                loc.legacy_inventory_location or loc.location_name
                for loc in all_locations
                if not loc.is_system_unknown
            ),
            allowed_sales_channels=None,
        )

    memberships = list(
        session.scalars(
            select(UserLocationMembership)
            .where(
                UserLocationMembership.user_id == current_user.id,
                UserLocationMembership.source_namespace == source_namespace,
                UserLocationMembership.is_active.is_(True),
            )
        )
    )
    allowed_ids = {m.location_id for m in memberships}
    permitted_locs = [
        loc
        for loc in all_locations
        if loc.id in allowed_ids and loc.status == "ACTIVE"
    ]

    if not permitted_locs:
        return UserLocationScope(
            enforced=True,
            has_all_access=False,
            location_access_mode="SCOPED",
            allowed_location_ids=(),
            allowed_location_public_ids=(),
            allowed_location_names=(),
            allowed_inventory_location_names=(),
            allowed_sales_channels=(),
        )

    permitted_id_tuple = tuple(loc.id for loc in permitted_locs)
    inv_names = tuple(
        dict.fromkeys(
            loc.legacy_inventory_location or loc.location_name
            for loc in permitted_locs
            if not loc.is_system_unknown
        )
    )

    verified_channels = tuple(
        sorted(
            set(
                session.scalars(
                    select(OrgChannelLocationMapping.legacy_channel).where(
                        OrgChannelLocationMapping.source_namespace == source_namespace,
                        OrgChannelLocationMapping.mapping_status == "VERIFIED",
                        OrgChannelLocationMapping.location_id.in_(permitted_id_tuple),
                    )
                )
            )
        )
    )
    return UserLocationScope(
        enforced=True,
        has_all_access=False,
        location_access_mode="SCOPED",
        allowed_location_ids=permitted_id_tuple,
        allowed_location_public_ids=tuple(loc.public_id for loc in permitted_locs),
        allowed_location_names=tuple(loc.location_name for loc in permitted_locs),
        allowed_inventory_location_names=inv_names,
        allowed_sales_channels=verified_channels,
    )


def resolve_user_location_scope(
    settings: Settings,
    *,
    current_user: AuthUserPublic,
    source_namespace: str,
    session: Session | None = None,
) -> UserLocationScope:
    """Resolve user's location scope, safely handling test configs without PostgreSQL."""
    if session is not None:
        return resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=source_namespace,
        )
    if not settings.database_url.strip():
        return _open_scope_from_user_only(current_user)
    with session_scope(settings) as scoped_session:
        return resolve_user_location_scope_from_session(
            scoped_session,
            current_user=current_user,
            source_namespace=source_namespace,
        )


def assert_location_name_permitted(
    scope: UserLocationScope,
    location_name: str | None,
) -> None:
    """Reject cross-location inventory/report requests with HTTP 403 LOCATION_ACCESS_DENIED."""
    if not scope.enforced:
        return
    if not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    if location_name is None or not location_name.strip():
        return
    if scope.has_all_access:
        return
    cleaned = location_name.strip().casefold()
    allowed_set = {
        *(name.casefold() for name in scope.allowed_location_names),
        *(name.casefold() for name in scope.allowed_inventory_location_names),
    }
    if cleaned not in allowed_set:
        raise LocationAccessDeniedError()


def assert_location_id_permitted(
    scope: UserLocationScope,
    location_public_id: str | None,
) -> None:
    """Reject access to unpermitted org_locations.public_id with HTTP 403."""
    if not scope.enforced:
        return
    if not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    if location_public_id is None or not location_public_id.strip():
        return
    if scope.has_all_access:
        return
    if location_public_id.strip() not in scope.allowed_location_public_ids:
        raise LocationAccessDeniedError()


def resolve_sales_channels_for_scope(
    scope: UserLocationScope,
    *,
    session: Session | None = None,
    settings: Settings | None = None,
    source_namespace: str,
    requested_channel: str | None = None,
    requested_location_id: str | None = None,
) -> tuple[str, ...] | None:
    """
    Validate requested channel/location_id against user's permitted scope and return
    an explicit tuple of allowed legacy sales channels (or None when unrestricted).
    """
    if not scope.enforced:
        return None

    if not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    if requested_location_id is not None and requested_location_id.strip():
        assert_location_id_permitted(scope, requested_location_id)

        def _query_loc_channels(s: Session) -> tuple[str, ...]:
            loc = s.scalar(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == source_namespace,
                    OrgLocation.public_id == requested_location_id.strip(),
                )
            )
            if loc is None:
                return ()
            return tuple(
                sorted(
                    set(
                        s.scalars(
                            select(OrgChannelLocationMapping.legacy_channel).where(
                                OrgChannelLocationMapping.source_namespace == source_namespace,
                                OrgChannelLocationMapping.mapping_status == "VERIFIED",
                                OrgChannelLocationMapping.location_id == loc.id,
                            )
                        )
                    )
                )
            )

        if session is not None:
            loc_channels = _query_loc_channels(session)
        elif settings is not None and settings.database_url.strip():
            with session_scope(settings) as scoped_session:
                loc_channels = _query_loc_channels(scoped_session)
        else:
            loc_channels = ()

        if requested_channel is not None and requested_channel.strip():
            if requested_channel.strip() not in loc_channels:
                return ()
            return (requested_channel.strip(),)
        return loc_channels

    if scope.has_all_access:
        return None

    # SCOPED user must have at least one verified sales channel to view whole-sales data
    allowed_channels = scope.allowed_sales_channels or ()
    if not allowed_channels:
        raise LocationAccessDeniedError(
            "Tài khoản giới hạn theo cửa hàng và chưa có kênh bán hàng gắn với đơn vị được cấp quyền."
        )
    if requested_channel is not None and requested_channel.strip():
        if requested_channel.strip() not in allowed_channels:
            raise LocationAccessDeniedError(
                "Bạn không có quyền xem dữ liệu bán hàng của kênh này."
            )
        return (requested_channel.strip(),)
    return allowed_channels
