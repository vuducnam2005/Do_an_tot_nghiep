"""Every store and the central warehouse on one page: who runs it, what it holds, which policies run there."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.lot_service import business_today_vn
from app.modules.inventory.models import StockBalance
from app.modules.messaging.models import MsgPolicyDirective, MsgPolicyDirectiveTarget, MsgUserPresence
from app.modules.messaging.schemas import PRESENCE_ONLINE_TIMEOUT_SECONDS
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.sales.profiles import resolve_sales_source_profile

_PLACE_ORDER = {"STORE": 0, "ONLINE": 1, "WAREHOUSE": 2}


class NetworkPerson(BaseModel):
    user_id: int
    username: str
    display_name: str
    is_active: bool
    is_online: bool
    last_seen_at: datetime | None = None


class NetworkPlace(BaseModel):
    location_id: str
    location_code: str
    location_name: str
    location_type: str
    status: str
    region_name: str | None = None
    address: str | None = None
    managers: list[NetworkPerson]
    staff_count: int = 0
    stock_units: int = 0
    stocked_products: int = 0
    policies_running: int = 0
    policies_unconfirmed: int = 0


class OrgNetworkResponse(BaseModel):
    places: list[NetworkPlace]
    store_count: int
    warehouse_count: int
    stock_units: int
    manager_count: int
    policies_running: int
    checked_at: datetime


def get_org_network(session: Session, *, settings: Settings, current_user: AuthUserPublic) -> OrgNetworkResponse:
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    places = select(OrgLocation).where(
        OrgLocation.source_namespace == ns,
        OrgLocation.is_system_unknown.is_(False),
        OrgLocation.status != "ARCHIVED",
    )
    if scope.enforced and not scope.has_all_access:
        places = places.where(OrgLocation.id.in_(scope.allowed_location_ids))
    rows = sorted(
        session.scalars(places), key=lambda place: (_PLACE_ORDER.get(place.location_type, 3), place.location_code)
    )
    ids = [place.id for place in rows]

    now = datetime.now(timezone.utc)
    managers, staff = _people(session, ns=ns, ids=ids, now=now)
    stock = {
        place_id: (int(units), int(products))
        for place_id, units, products in session.execute(
            select(
                StockBalance.location_id,
                func.coalesce(func.sum(StockBalance.on_hand_quantity), 0),
                func.count().filter(StockBalance.on_hand_quantity > 0),
            )
            .where(StockBalance.source_namespace == ns, StockBalance.location_id.in_(ids))
            .group_by(StockBalance.location_id)
        )
    }
    policies, running = _policies(session, ns=ns, ids=ids)

    items = [
        NetworkPlace(
            location_id=place.public_id,
            location_code=place.location_code,
            location_name=place.location_name,
            location_type=place.location_type,
            status=place.status,
            region_name=place.region_name,
            address=place.address,
            managers=managers.get(place.id, []),
            staff_count=staff.get(place.id, 0),
            stock_units=stock.get(place.id, (0, 0))[0],
            stocked_products=stock.get(place.id, (0, 0))[1],
            policies_running=policies.get(place.id, (0, 0))[0],
            policies_unconfirmed=policies.get(place.id, (0, 0))[1],
        )
        for place in rows
    ]
    working = [item for item in items if item.status == "ACTIVE"]
    return OrgNetworkResponse(
        places=items,
        store_count=sum(item.location_type == "STORE" for item in working),
        warehouse_count=sum(item.location_type == "WAREHOUSE" for item in working),
        stock_units=sum(item.stock_units for item in items),
        manager_count=len({person.user_id for item in items for person in item.managers if person.is_active}),
        policies_running=running,
        checked_at=now,
    )


def _people(
    session: Session, *, ns: str, ids: list[int], now: datetime
) -> tuple[dict[int, list[NetworkPerson]], dict[int, int]]:
    """The managers of each place, and how many counter staff who may sign in work there."""
    managers: dict[int, list[NetworkPerson]] = {}
    staff: dict[int, int] = {}
    rows = session.execute(
        select(UserLocationMembership.location_id, AuthUser, MsgUserPresence.last_seen_at)
        .join(AuthUser, AuthUser.id == UserLocationMembership.user_id)
        .outerjoin(MsgUserPresence, MsgUserPresence.user_id == AuthUser.id)
        .where(
            UserLocationMembership.source_namespace == ns,
            UserLocationMembership.location_id.in_(ids),
            UserLocationMembership.is_active.is_(True),
            AuthUser.role.in_(("branch_manager", "branch_staff")),
        )
        .order_by(AuthUser.is_active.desc(), AuthUser.display_name, AuthUser.id)
    )
    for place_id, person, seen in rows:
        if person.role == "branch_staff":
            staff[place_id] = staff.get(place_id, 0) + int(person.is_active)
            continue
        managers.setdefault(place_id, []).append(
            NetworkPerson(
                user_id=person.id,
                username=person.username,
                display_name=person.display_name,
                is_active=person.is_active,
                is_online=person.is_active
                and seen is not None
                and now - seen <= timedelta(seconds=PRESENCE_ONLINE_TIMEOUT_SECONDS),
                last_seen_at=seen,
            )
        )
    return managers, staff


def _policies(session: Session, *, ns: str, ids: list[int]) -> tuple[dict[int, tuple[int, int]], int]:
    """Policies in force today: per place (running, not yet confirmed), and how many different ones there are."""
    today = business_today_vn()
    in_force = (
        MsgPolicyDirective.source_namespace == ns,
        MsgPolicyDirective.effective_from <= today,
        or_(MsgPolicyDirective.effective_to.is_(None), MsgPolicyDirective.effective_to >= today),
        MsgPolicyDirectiveTarget.location_id.in_(ids),
    )
    joined = MsgPolicyDirective.id == MsgPolicyDirectiveTarget.directive_id
    per_place = {
        place_id: (int(running), int(running) - int(confirmed))
        for place_id, running, confirmed in session.execute(
            select(
                MsgPolicyDirectiveTarget.location_id,
                func.count(),
                func.count(MsgPolicyDirectiveTarget.acknowledged_at),
            )
            .join(MsgPolicyDirective, joined)
            .where(*in_force)
            .group_by(MsgPolicyDirectiveTarget.location_id)
        )
    }
    different = session.scalar(
        select(func.count(func.distinct(MsgPolicyDirective.id)))
        .join(MsgPolicyDirectiveTarget, joined)
        .where(*in_force)
    )
    return per_place, int(different or 0)
