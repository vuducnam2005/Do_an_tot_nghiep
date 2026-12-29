"""Distance-based shipping fee engine, versioned policies, nearest-store ranking, and timed quotes.

Core rules:
- Exact WGS84 Haversine geodesic distance (distance_basis = 'HAVERSINE_GEODESIC') in integer meters.
- Default policy: 0đ within <= 3,000 m; 5,000đ per ceil((distance_m - 3000) / 1000) above 3,000 m; pickup = 0đ.
- Strict separation between geodesic billing distance and optional OSRM road route distance.
- Never invents 0đ fees when store or destination coordinates are missing/unverified.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
import secrets
from typing import Any

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import (
    CommerceBranchListing,
    CommerceCartItem,
    CommerceShippingPolicy,
    CommerceShippingQuote,
    CommerceStoreConfig,
    StorefrontCustomerAddress,
)
from app.modules.commerce.reservation_service import compute_online_sellable_qty_map
from app.modules.commerce.map_service import validate_wgs84_coords
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductVariant
from app.modules.products.pricing import pack_factor

EARTH_RADIUS_M = 6_371_008.8
DEFAULT_DISTANCE_BASIS = "HAVERSINE_GEODESIC"
STORE_GEO_VERIFIED_STATUSES = frozenset({"VERIFIED", "VERIFIED_VIETMAP"})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _round_int(value: float) -> int:
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def is_store_geo_verified(loc: OrgLocation) -> bool:
    return (
        loc.geo_verification_status in STORE_GEO_VERIFIED_STATUSES
        and loc.latitude is not None
        and loc.longitude is not None
    )


def is_address_geo_verified(addr: StorefrontCustomerAddress | None) -> bool:
    return (
        addr is not None
        and addr.geo_verification_status != "UNVERIFIED"
        and addr.latitude is not None
        and addr.longitude is not None
    )


def compute_geodesic_distance_m(
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
    *,
    require_vietnam_bounds: bool = False,
) -> int:
    """Compute exact WGS84 Haversine distance rounded half-up to integer meters."""
    la1, ln1 = validate_wgs84_coords(float(lat1), float(lng1), require_vietnam_bounds=require_vietnam_bounds)
    la2, ln2 = validate_wgs84_coords(float(lat2), float(lng2), require_vietnam_bounds=require_vietnam_bounds)

    phi1 = math.radians(la1)
    phi2 = math.radians(la2)
    dphi = math.radians(la2 - la1)
    dlam = math.radians(ln2 - ln1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * (math.sin(dlam / 2.0) ** 2)
    a = max(0.0, min(1.0, a))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return max(0, _round_int(EARTH_RADIUS_M * c))


def calculate_delivery_fee_vnd(
    *,
    distance_m: int,
    fulfillment_mode: str,
    free_radius_m: int = 3000,
    step_distance_m: int = 1000,
    fee_per_step_vnd: int = 5000,
    pickup_fee_vnd: int = 0,
) -> tuple[int, int]:
    """Compute `(chargeable_extra_km, shipping_fee_vnd)` using exact integer ceiling arithmetic."""
    if distance_m < 0:
        raise AppServiceError(422, "INVALID_DISTANCE", "Khoảng cách giao hàng không hợp lệ.")
    if fulfillment_mode != "DELIVERY":
        return 0, max(0, int(pickup_fee_vnd))
    if distance_m <= int(free_radius_m):
        return 0, 0
    step_m = max(1, int(step_distance_m))
    excess_m = int(distance_m) - int(free_radius_m)
    # Integer ceiling division prevents float rounding bugs at 3000 / 3001 / 4000 boundaries.
    extra_km = (excess_m + step_m - 1) // step_m
    fee = int(extra_km) * max(0, int(fee_per_step_vnd))
    return int(extra_km), int(fee)


def effective_service_radius_m(
    policy: CommerceShippingPolicy,
    cfg: CommerceStoreConfig | None,
) -> int:
    pol_max = max(0, int(policy.max_delivery_distance_m))
    if cfg is not None and cfg.service_radius_km is not None:
        cfg_m = int((Decimal(str(cfg.service_radius_km)) * Decimal("1000")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return max(0, min(pol_max, cfg_m))
    return pol_max


def compute_cart_fingerprint(
    cart_items: list[tuple[int, str, int]],
) -> str:
    canonical = sorted((int(pid), str(vkey or "BASE"), int(qty)) for pid, vkey, qty in cart_items)
    payload = json.dumps(canonical, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_customer_cart_fingerprint(session: Session, *, cart_id: int | None) -> str:
    if cart_id is None:
        return compute_cart_fingerprint([])
    rows = session.execute(
        select(
            CommerceCartItem.product_id,
            CommerceCartItem.variant_key,
            CommerceCartItem.quantity,
        ).where(CommerceCartItem.cart_id == cart_id)
    ).all()
    return compute_cart_fingerprint([(int(pid), str(vk), int(qty)) for pid, vk, qty in rows])


def get_or_create_active_shipping_policy(
    session: Session,
    *,
    source_namespace: str,
    tenant_id: int | None = None,
) -> CommerceShippingPolicy:
    policy = session.scalar(
        select(CommerceShippingPolicy)
        .where(
            CommerceShippingPolicy.source_namespace == source_namespace,
            CommerceShippingPolicy.is_active.is_(True),
        )
        .order_by(CommerceShippingPolicy.version_number.desc())
        .limit(1)
    )
    if policy is not None:
        return policy

    init_tag = f"com_ship_pol_init:{source_namespace}"
    init_lock_key = int.from_bytes(hashlib.sha256(init_tag.encode("utf-8")).digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": init_lock_key})
    policy = session.scalar(
        select(CommerceShippingPolicy)
        .where(
            CommerceShippingPolicy.source_namespace == source_namespace,
            CommerceShippingPolicy.is_active.is_(True),
        )
        .order_by(CommerceShippingPolicy.version_number.desc())
        .limit(1)
    )
    if policy is not None:
        return policy

    now = _now()
    max_ver = int(
        session.scalar(
            select(func.coalesce(func.max(CommerceShippingPolicy.version_number), 0)).where(
                CommerceShippingPolicy.source_namespace == source_namespace
            )
        )
        or 0
    )
    policy = CommerceShippingPolicy(
        public_id=f"spol_{secrets.token_hex(8)}",
        tenant_id=tenant_id,
        source_namespace=source_namespace,
        version_number=max_ver + 1,
        is_active=True,
        policy_name="Chính sách giao hàng tiêu chuẩn Hà Nội v1",
        distance_basis=DEFAULT_DISTANCE_BASIS,
        free_radius_m=3000,
        step_distance_m=1000,
        fee_per_step_vnd=Decimal("5000"),
        rounding_mode="CEIL",
        max_delivery_distance_m=25000,
        pickup_fee_vnd=Decimal("0"),
        quote_ttl_seconds=900,
        notes_vi="Miễn phí trong bán kính 3 km. Phần vượt 3 km tính 5.000 đ/km, làm tròn lên.",
        effective_from=now,
        created_at=now,
    )
    session.add(policy)
    session.flush()
    return policy


def serialize_shipping_policy(policy: CommerceShippingPolicy) -> dict[str, Any]:
    fee_fmt = f"{int(policy.fee_per_step_vnd):,}".replace(",", ".")
    return {
        "policy_id": policy.public_id,
        "version_number": int(policy.version_number),
        "is_active": bool(policy.is_active),
        "policy_name": policy.policy_name,
        "distance_basis": policy.distance_basis,
        "free_radius_m": int(policy.free_radius_m),
        "step_distance_m": int(policy.step_distance_m),
        "fee_per_step_vnd": int(policy.fee_per_step_vnd),
        "rounding_mode": policy.rounding_mode,
        "max_delivery_distance_m": int(policy.max_delivery_distance_m),
        "pickup_fee_vnd": int(policy.pickup_fee_vnd),
        "quote_ttl_seconds": int(policy.quote_ttl_seconds),
        "notes_vi": policy.notes_vi,
        "summary_vi": (
            f"Miễn phí giao ≤ {policy.free_radius_m / 1000:g} km; "
            f"phần vượt tính {fee_fmt} ₫/km, làm tròn lên."
        ),
        "effective_from": policy.effective_from.isoformat(),
        "created_at": policy.created_at.isoformat(),
    }


def create_shipping_policy_version(
    session: Session,
    *,
    source_namespace: str,
    current_user: AuthUserPublic,
    policy_name: str,
    free_radius_m: int,
    step_distance_m: int,
    fee_per_step_vnd: int,
    max_delivery_distance_m: int,
    quote_ttl_seconds: int = 900,
    notes_vi: str | None = None,
) -> CommerceShippingPolicy:
    """Publish a new immutable version of the shipping policy without mutating historical orders."""
    now = _now()
    current_active = list(
        session.scalars(
            select(CommerceShippingPolicy)
            .where(
                CommerceShippingPolicy.source_namespace == source_namespace,
                CommerceShippingPolicy.is_active.is_(True),
            )
            .with_for_update()
        )
    )
    old_snap = serialize_shipping_policy(current_active[0]) if current_active else None
    for row in current_active:
        row.is_active = False
    if current_active:
        session.flush()

    max_ver = int(
        session.scalar(
            select(func.coalesce(func.max(CommerceShippingPolicy.version_number), 0)).where(
                CommerceShippingPolicy.source_namespace == source_namespace
            )
        )
        or 0
    )
    new_pol = CommerceShippingPolicy(
        public_id=f"spol_{secrets.token_hex(8)}",
        source_namespace=source_namespace,
        version_number=max_ver + 1,
        is_active=True,
        policy_name=policy_name.strip(),
        distance_basis=DEFAULT_DISTANCE_BASIS,
        free_radius_m=int(free_radius_m),
        step_distance_m=int(step_distance_m),
        fee_per_step_vnd=Decimal(int(fee_per_step_vnd)),
        rounding_mode="CEIL",
        max_delivery_distance_m=int(max_delivery_distance_m),
        pickup_fee_vnd=Decimal("0"),
        quote_ttl_seconds=int(quote_ttl_seconds),
        notes_vi=(notes_vi or "").strip() or (
            f"Miễn phí trong bán kính {free_radius_m / 1000:g} km. "
            f"Phần vượt tính {int(fee_per_step_vnd):,} đ/km, làm tròn lên."
        ).replace(",", "."),
        effective_from=now,
        created_by_user_id=current_user.id,
        created_at=now,
    )
    session.add(new_pol)
    session.flush()

    # Invalidate active unconsumed quotes so in-flight checkouts re-quote cleanly under the new policy.
    session.execute(
        update(CommerceShippingQuote)
        .where(
            CommerceShippingQuote.source_namespace == source_namespace,
            CommerceShippingQuote.status == "ACTIVE",
        )
        .values(status="INVALIDATED")
    )

    record_central_audit_event(
        session,
        source_namespace=source_namespace,
        event_domain="OPERATIONS",
        event_action="SHIPPING_POLICY_VERSION_CREATED",
        summary_vi=(
            f"Xuất bản chính sách phí giao hàng v{new_pol.version_number} ({new_pol.policy_name}): "
            f"miễn phí <= {new_pol.free_radius_m} m, +{int(new_pol.fee_per_step_vnd)}đ/{new_pol.step_distance_m} m."
        ),
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="SHIPPING_POLICY",
        target_id=new_pol.public_id,
        outcome="SUCCEEDED",
        details={
            "previous_version": old_snap["version_number"] if old_snap else None,
            "new_version": new_pol.version_number,
            "free_radius_m": new_pol.free_radius_m,
            "fee_per_step_vnd": int(new_pol.fee_per_step_vnd),
            "max_delivery_distance_m": new_pol.max_delivery_distance_m,
        },
        now=now,
    )
    session.commit()
    return new_pol


def rank_nearest_stores(
    session: Session,
    *,
    source_namespace: str,
    dest_lat: float,
    dest_lng: float,
    cart_items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Rank active online stores by geodesic distance and inspect full-cart fulfillability per store."""
    v_lat, v_lng = validate_wgs84_coords(dest_lat, dest_lng, require_vietnam_bounds=True)
    policy = get_or_create_active_shipping_policy(session, source_namespace=source_namespace)

    locs = list(
        session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.location_type == "STORE",
            )
            .order_by(OrgLocation.location_code.asc())
        )
    )
    cfgs_by_loc = {
        int(c.location_id): c
        for c in session.scalars(
            select(CommerceStoreConfig).where(CommerceStoreConfig.source_namespace == source_namespace)
        )
    }
    eligible: list[tuple[OrgLocation, CommerceStoreConfig | None]] = []
    for loc in locs:
        cfg = cfgs_by_loc.get(int(loc.id))
        if cfg is not None and not cfg.is_online_enabled:
            continue
        eligible.append((loc, cfg))

    need_by_pid: dict[int, tuple[str, str, int, int]] = {}
    if cart_items:
        skus = sorted({str(it["sku"]).strip() for it in cart_items if str(it.get("sku", "")).strip()})
        prods = {
            p.external_product_id: p
            for p in session.scalars(
                select(Product).where(
                    Product.source_namespace == source_namespace,
                    Product.external_product_id.in_(skus),
                )
            )
        }
        variant_ids = [str(it["variant_id"]).strip() for it in cart_items if it.get("variant_id")]
        variants = (
            {
                v.public_id: v
                for v in session.scalars(
                    select(ProductVariant).where(
                        ProductVariant.source_namespace == source_namespace,
                        ProductVariant.public_id.in_(variant_ids),
                    )
                )
            }
            if variant_ids
            else {}
        )
        for it in cart_items:
            sku = str(it.get("sku", "")).strip()
            qty = max(1, int(it.get("quantity", 1)))
            prod = prods.get(sku)
            if prod is None:
                continue
            vid = str(it.get("variant_id") or "").strip()
            var = variants.get(vid) if vid else None
            base_qty = qty * (pack_factor(var) or 1)
            prev = need_by_pid.get(int(prod.id))
            need_by_pid[int(prod.id)] = (
                prod.external_product_id,
                prod.product_name,
                (prev[2] if prev else 0) + base_qty,
                0,
            )

    sellable_map: dict[tuple[int, int], int] = {}
    listed_map: dict[tuple[int, int], bool] = {}
    if need_by_pid and eligible:
        loc_ids = [int(loc.id) for loc, _ in eligible]
        pids = list(need_by_pid.keys())
        sellable_map = compute_online_sellable_qty_map(
            session,
            source_namespace=source_namespace,
            location_ids=loc_ids,
            product_ids=pids,
        )
        for bl in session.scalars(
            select(CommerceBranchListing).where(
                CommerceBranchListing.source_namespace == source_namespace,
                CommerceBranchListing.location_id.in_(loc_ids),
                CommerceBranchListing.product_id.in_(pids),
            )
        ):
            listed_map[(int(bl.location_id), int(bl.product_id))] = bool(bl.is_listed)

    verified_rows: list[dict[str, Any]] = []
    unverified_rows: list[dict[str, Any]] = []
    for loc, cfg in eligible:
        geo_ok = is_store_geo_verified(loc)
        radius_m = effective_service_radius_m(policy, cfg)
        accepting = bool(cfg.accepting_new_orders) if cfg else True
        pickup_ok = bool(cfg.pickup_enabled) if cfg else True
        delivery_cfg_ok = bool(cfg.delivery_enabled) if cfg else False

        missing_items: list[dict[str, Any]] = []
        cart_fulfillable = True
        if need_by_pid:
            for pid, (sku, pname, needed_qty, _) in need_by_pid.items():
                listed = listed_map.get((int(loc.id), pid), True)
                avail = sellable_map.get((int(loc.id), pid), 0) if listed else 0
                if not listed or avail < needed_qty:
                    cart_fulfillable = False
                    missing_items.append(
                        {
                            "sku": sku,
                            "product_name": pname,
                            "needed_qty": needed_qty,
                            "available_qty": avail,
                            "reason_vi": (
                                f"Không mở bán tại {loc.location_name}"
                                if not listed
                                else f"Tồn khả dụng {avail}, cần {needed_qty}"
                            ),
                        }
                    )

        if not geo_ok:
            unverified_rows.append(
                {
                    "location_id": loc.public_id,
                    "location_code": loc.location_code,
                    "location_name": loc.location_name,
                    "address_line": loc.normalized_address or loc.address,
                    "latitude": None,
                    "longitude": None,
                    "geo_verification_status": loc.geo_verification_status,
                    "distance_m": None,
                    "distance_km": None,
                    "distance_basis": policy.distance_basis,
                    "within_service_radius": False,
                    "service_radius_km": round(radius_m / 1000.0, 2),
                    "pickup_enabled": pickup_ok and accepting,
                    "delivery_enabled": False,
                    "can_deliver": False,
                    "estimated_shipping_fee_vnd": None,
                    "chargeable_extra_km": None,
                    "cart_fulfillable": cart_fulfillable,
                    "missing_items": missing_items,
                    "is_nearest_verified_store": False,
                    "is_nearest_fulfillable_store": False,
                    "unavailable_reason_vi": "Cơ sở đang chờ xác minh tọa độ bản đồ nên chưa thể tính phí giao hàng.",
                }
            )
            continue

        dist_m = compute_geodesic_distance_m(float(loc.latitude), float(loc.longitude), v_lat, v_lng)  # type: ignore[arg-type]
        within_radius = dist_m <= radius_m
        can_deliver = bool(accepting and delivery_cfg_ok and within_radius)
        if within_radius and delivery_cfg_ok:
            extra_km, est_fee = calculate_delivery_fee_vnd(
                distance_m=dist_m,
                fulfillment_mode="DELIVERY",
                free_radius_m=int(policy.free_radius_m),
                step_distance_m=int(policy.step_distance_m),
                fee_per_step_vnd=int(policy.fee_per_step_vnd),
                pickup_fee_vnd=int(policy.pickup_fee_vnd),
            )
        else:
            extra_km, est_fee = None, None

        reason_vi: str | None = None
        if not accepting:
            reason_vi = "Cơ sở tạm ngừng nhận đơn mới."
        elif not delivery_cfg_ok:
            reason_vi = "Cơ sở hiện chỉ nhận tại quầy."
        elif not within_radius:
            reason_vi = f"Khoảng cách {dist_m / 1000:.2f} km vượt phạm vi giao {radius_m / 1000:g} km của cơ sở."

        verified_rows.append(
            {
                "location_id": loc.public_id,
                "location_code": loc.location_code,
                "location_name": loc.location_name,
                "address_line": loc.normalized_address or loc.address,
                "latitude": float(loc.latitude),  # type: ignore[arg-type]
                "longitude": float(loc.longitude),  # type: ignore[arg-type]
                "geo_verification_status": loc.geo_verification_status,
                "distance_m": dist_m,
                "distance_km": round(dist_m / 1000.0, 2),
                "distance_basis": policy.distance_basis,
                "within_service_radius": within_radius,
                "service_radius_km": round(radius_m / 1000.0, 2),
                "pickup_enabled": pickup_ok and accepting,
                "delivery_enabled": delivery_cfg_ok,
                "can_deliver": can_deliver,
                "estimated_shipping_fee_vnd": est_fee,
                "chargeable_extra_km": extra_km,
                "cart_fulfillable": cart_fulfillable,
                "missing_items": missing_items,
                "is_nearest_verified_store": False,
                "is_nearest_fulfillable_store": False,
                "unavailable_reason_vi": reason_vi,
            }
        )

    # Deterministic tie-breaking by (distance_m, location_code)
    verified_rows.sort(key=lambda r: (int(r["distance_m"]), str(r["location_code"])))
    nearest_store_id: str | None = verified_rows[0]["location_id"] if verified_rows else None
    if verified_rows:
        verified_rows[0]["is_nearest_verified_store"] = True

    nearest_deliverable_id: str | None = None
    nearest_fulfillable_id: str | None = None
    for row in verified_rows:
        if nearest_deliverable_id is None and row["can_deliver"]:
            nearest_deliverable_id = row["location_id"]
        if nearest_fulfillable_id is None and row["cart_fulfillable"] and (row["can_deliver"] or row["pickup_enabled"]):
            nearest_fulfillable_id = row["location_id"]
            row["is_nearest_fulfillable_store"] = True

    combined = [*verified_rows, *sorted(unverified_rows, key=lambda r: str(r["location_code"]))]
    return {
        "policy": serialize_shipping_policy(policy),
        "destination": {"latitude": round(v_lat, 7), "longitude": round(v_lng, 7)},
        "nearest_store_id": nearest_store_id,
        "nearest_deliverable_store_id": nearest_deliverable_id,
        "nearest_fulfillable_store_id": nearest_fulfillable_id,
        "stores": combined,
    }


def serialize_shipping_quote(q: CommerceShippingQuote, *, policy_summary_vi: str | None = None) -> dict[str, Any]:
    return {
        "quote_id": q.public_id,
        "location_id_int": int(q.location_id),
        "fulfillment_mode": q.fulfillment_mode,
        "policy_version": int(q.policy_version),
        "distance_basis": q.distance_basis,
        "distance_m": int(q.distance_m),
        "distance_km": round(int(q.distance_m) / 1000.0, 2),
        "chargeable_extra_km": int(q.chargeable_extra_km),
        "shipping_fee_vnd": int(q.shipping_fee_vnd),
        "status": q.status,
        "expires_at": q.expires_at.isoformat(),
        "dest_normalized_address": q.dest_normalized_address,
        "policy_summary_vi": policy_summary_vi
        or "Miễn phí trong bán kính 3 km. Phần vượt tính 5.000 đ/km, làm tròn lên.",
    }


def issue_shipping_quote_in_tx(
    session: Session,
    *,
    source_namespace: str,
    tenant_id: int | None,
    customer_account_id: int,
    cart_id: int | None,
    cart_fingerprint: str,
    location: OrgLocation,
    store_config: CommerceStoreConfig | None,
    fulfillment_mode: str,
    address: StorefrontCustomerAddress | None,
    invalidate_previous: bool = True,
) -> CommerceShippingQuote:
    """Authoritatively compute and persist a timed shipping quote on the Backend."""
    now = _now()
    policy = get_or_create_active_shipping_policy(session, source_namespace=source_namespace, tenant_id=tenant_id)

    if invalidate_previous:
        session.execute(
            update(CommerceShippingQuote)
            .where(
                CommerceShippingQuote.source_namespace == source_namespace,
                CommerceShippingQuote.customer_account_id == customer_account_id,
                CommerceShippingQuote.status == "ACTIVE",
            )
            .values(status="INVALIDATED")
        )

    store_lat: Decimal | None = location.latitude
    store_lng: Decimal | None = location.longitude
    dest_lat: Decimal | None = address.latitude if address else None
    dest_lng: Decimal | None = address.longitude if address else None

    if fulfillment_mode == "DELIVERY":
        if store_config is not None and not store_config.delivery_enabled:
            raise AppServiceError(
                422,
                "STORE_DELIVERY_DISABLED",
                f"Cơ sở {location.location_name} hiện chưa mở giao hàng tận nơi.",
            )
        if not is_store_geo_verified(location):
            raise AppServiceError(
                409,
                "STORE_GEO_UNVERIFIED",
                f"Cơ sở {location.location_name} chưa hoàn tất kiểm chứng tọa độ bản đồ nên chưa thể tính phí giao hàng.",
            )
        if address is None:
            raise AppServiceError(422, "ADDRESS_REQUIRED", "Vui lòng chọn địa chỉ giao hàng đã xác minh.")
        if not is_address_geo_verified(address):
            raise AppServiceError(
                422,
                "ADDRESS_GEO_UNVERIFIED",
                "Địa chỉ giao hàng chưa được xác minh tọa độ trên bản đồ. Vui lòng chọn gợi ý địa chỉ, ghim trên bản đồ hoặc dùng vị trí hiện tại.",
            )
        dist_m = compute_geodesic_distance_m(
            float(location.latitude),  # type: ignore[arg-type]
            float(location.longitude),  # type: ignore[arg-type]
            float(address.latitude),  # type: ignore[arg-type]
            float(address.longitude),  # type: ignore[arg-type]
            require_vietnam_bounds=True,
        )
        max_rad_m = effective_service_radius_m(policy, store_config)
        if dist_m > max_rad_m:
            raise AppServiceError(
                422,
                "OUT_OF_DELIVERY_RADIUS",
                f"Địa chỉ cách cơ sở {location.location_name} {dist_m / 1000:.2f} km, vượt quá bán kính phục vụ {max_rad_m / 1000:g} km.",
            )
        extra_km, fee_vnd = calculate_delivery_fee_vnd(
            distance_m=dist_m,
            fulfillment_mode="DELIVERY",
            free_radius_m=int(policy.free_radius_m),
            step_distance_m=int(policy.step_distance_m),
            fee_per_step_vnd=int(policy.fee_per_step_vnd),
            pickup_fee_vnd=int(policy.pickup_fee_vnd),
        )
    else:
        if (
            is_store_geo_verified(location)
            and is_address_geo_verified(address)
        ):
            dist_m = compute_geodesic_distance_m(
                float(location.latitude),  # type: ignore[arg-type]
                float(location.longitude),  # type: ignore[arg-type]
                float(address.latitude),  # type: ignore[arg-type]
                float(address.longitude),  # type: ignore[arg-type]
                require_vietnam_bounds=False,
            )
        else:
            dist_m = 0
        extra_km, fee_vnd = calculate_delivery_fee_vnd(
            distance_m=dist_m,
            fulfillment_mode=fulfillment_mode,
            free_radius_m=int(policy.free_radius_m),
            step_distance_m=int(policy.step_distance_m),
            fee_per_step_vnd=int(policy.fee_per_step_vnd),
            pickup_fee_vnd=int(policy.pickup_fee_vnd),
        )

    quote_row = CommerceShippingQuote(
        public_id=f"sqt_{secrets.token_hex(10)}",
        tenant_id=tenant_id,
        source_namespace=source_namespace,
        customer_account_id=customer_account_id,
        cart_id=cart_id,
        cart_fingerprint=cart_fingerprint,
        location_id=location.id,
        address_id=address.id if address else None,
        fulfillment_mode=fulfillment_mode,
        policy_id=policy.id,
        policy_version=int(policy.version_number),
        distance_basis=policy.distance_basis,
        store_lat=store_lat,
        store_lng=store_lng,
        dest_lat=dest_lat,
        dest_lng=dest_lng,
        dest_vietmap_ref_id=address.vietmap_ref_id if address else None,
        dest_normalized_address=(
            (address.normalized_address or f"{address.street_address}, {address.district_name}, {address.city_name}")
            if address
            else None
        ),
        distance_m=int(dist_m),
        chargeable_extra_km=int(extra_km),
        shipping_fee_vnd=Decimal(int(fee_vnd)),
        status="ACTIVE",
        computed_at=now,
        expires_at=now + timedelta(seconds=int(policy.quote_ttl_seconds)),
    )
    session.add(quote_row)
    session.flush()
    return quote_row


def validate_and_lock_quote_for_order_in_tx(
    session: Session,
    *,
    source_namespace: str,
    customer_account_id: int,
    quote_public_id: str,
    cart_fingerprint: str,
    location: OrgLocation,
    store_config: CommerceStoreConfig | None,
    fulfillment_mode: str,
    address: StorefrontCustomerAddress | None,
) -> CommerceShippingQuote:
    """Lock and verify an active shipping quote matches current cart, store, address, mode, and policy."""
    now = _now()
    quote = session.scalar(
        select(CommerceShippingQuote)
        .where(
            CommerceShippingQuote.source_namespace == source_namespace,
            CommerceShippingQuote.customer_account_id == customer_account_id,
            CommerceShippingQuote.public_id == quote_public_id.strip(),
        )
        .with_for_update()
    )
    if quote is None:
        raise AppServiceError(409, "SHIPPING_QUOTE_NOT_FOUND", "Không tìm thấy báo giá giao hàng. Vui lòng tính lại phí giao.")
    if quote.status == "CONSUMED":
        raise AppServiceError(409, "SHIPPING_QUOTE_ALREADY_USED", "Báo giá giao hàng đã được dùng cho một đơn khác. Vui lòng tính lại.")
    if quote.status == "INVALIDATED":
        raise AppServiceError(409, "SHIPPING_QUOTE_INVALIDATED", "Báo giá giao hàng cũ đã thay đổi. Vui lòng kiểm tra lại tổng tiền mới.")
    exp_utc = quote.expires_at.replace(tzinfo=timezone.utc) if quote.expires_at.tzinfo is None else quote.expires_at
    if quote.status == "EXPIRED" or exp_utc <= now:
        quote.status = "EXPIRED"
        session.flush()
        raise AppServiceError(409, "SHIPPING_QUOTE_EXPIRED", "Báo giá giao hàng đã hết hiệu lực. Vui lòng làm mới báo giá.")

    if int(quote.location_id) != int(location.id):
        raise AppServiceError(409, "SHIPPING_QUOTE_STORE_MISMATCH", "Cơ sở xuất hàng đã thay đổi so với báo giá giao hàng.")
    if quote.fulfillment_mode != fulfillment_mode:
        raise AppServiceError(409, "SHIPPING_QUOTE_MODE_MISMATCH", "Hình thức nhận hàng đã thay đổi so với báo giá.")
    if quote.cart_fingerprint != cart_fingerprint:
        raise AppServiceError(409, "SHIPPING_QUOTE_CART_MISMATCH", "Giỏ hàng đã thay đổi. Vui lòng làm mới báo giá trước khi đặt đơn.")

    active_policy = get_or_create_active_shipping_policy(session, source_namespace=source_namespace)
    if int(quote.policy_id) != int(active_policy.id) or int(quote.policy_version) != int(active_policy.version_number):
        raise AppServiceError(
            409,
            "SHIPPING_QUOTE_POLICY_CHANGED",
            "Chính sách phí giao hàng vừa được cập nhật. Vui lòng xem lại báo giá mới.",
        )

    if fulfillment_mode == "DELIVERY":
        if address is None or int(quote.address_id or 0) != int(address.id):
            raise AppServiceError(409, "SHIPPING_QUOTE_ADDRESS_MISMATCH", "Địa chỉ giao hàng đã thay đổi so với báo giá.")
        if not is_store_geo_verified(location) or not is_address_geo_verified(address):
            raise AppServiceError(409, "SHIPPING_GEO_UNVERIFIED", "Tọa độ giao hàng chưa được xác minh hợp lệ.")
        recheck_dist_m = compute_geodesic_distance_m(
            float(location.latitude),  # type: ignore[arg-type]
            float(location.longitude),  # type: ignore[arg-type]
            float(address.latitude),  # type: ignore[arg-type]
            float(address.longitude),  # type: ignore[arg-type]
            require_vietnam_bounds=True,
        )
        max_rad_m = effective_service_radius_m(active_policy, store_config)
        if recheck_dist_m > max_rad_m:
            raise AppServiceError(422, "OUT_OF_DELIVERY_RADIUS", "Địa chỉ vượt quá bán kính phục vụ hiện tại của cơ sở.")
        _, recheck_fee = calculate_delivery_fee_vnd(
            distance_m=recheck_dist_m,
            fulfillment_mode="DELIVERY",
            free_radius_m=int(active_policy.free_radius_m),
            step_distance_m=int(active_policy.step_distance_m),
            fee_per_step_vnd=int(active_policy.fee_per_step_vnd),
            pickup_fee_vnd=int(active_policy.pickup_fee_vnd),
        )
        if abs(recheck_dist_m - int(quote.distance_m)) > 5 or recheck_fee != int(quote.shipping_fee_vnd):
            raise AppServiceError(
                409,
                "SHIPPING_QUOTE_STALE_COORDS",
                "Tọa độ hoặc phí giao hàng vừa thay đổi. Vui lòng làm mới báo giá trước khi đặt.",
            )
    return quote
