"""Idempotent setup of 5 Hanoi stores, OpenStreetMap verification, legitimate StockTransfer reallocation, and legacy branch archiving.

Guarantees:
- Never hard-deletes legacy branches or alters user RBAC memberships.
- Reallocates stock strictly via official `StockTransfer` (create -> dispatch -> receive), conserving total chain stock.
- Never invents coordinates, phone numbers, or business confirmations; keeps unverified coords NULL unless verified against live OpenStreetMap.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
import secrets
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, update

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTAINER_APP_DIR = Path("/app")
API_ROOT = CONTAINER_APP_DIR if (CONTAINER_APP_DIR / "app").is_dir() else (REPO_ROOT / "services" / "api")
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.modules.auth.models import AuthUser  # noqa: E402
from app.modules.auth.schemas import AuthUserPublic  # noqa: E402
from app.modules.commerce.models import (  # noqa: E402
    CommerceBranchListing,
    CommerceCart,
    CommerceOrder,
    CommerceProductProfile,
    CommerceShippingQuote,
    CommerceStoreConfig,
)
from app.modules.commerce.search_utils import invalidate_catalog_cache, normalize_vi  # noqa: E402
from app.modules.commerce.shipping_service import get_or_create_active_shipping_policy  # noqa: E402
from app.modules.commerce.map_service import autocomplete_address, get_place_details  # noqa: E402
from app.modules.inventory.models import StockBalance, StockLedgerEntry, StockTransfer  # noqa: E402
from app.modules.inventory.schemas import (  # noqa: E402
    CreateTransferRequest,
    DispatchTransferRequest,
    ReceiveTransferRequest,
    TransferLineInput,
    TransferReceiptLineInput,
)
from app.modules.inventory.service import (  # noqa: E402
    _sync_legacy_projections_for_products_in_tx,
    create_transfer,
    dispatch_transfer,
    receive_transfer,
)
from app.modules.organization.models import OrgLocation, UserLocationMembership  # noqa: E402
from app.modules.products.models import Product  # noqa: E402
from app.modules.sales.profiles import resolve_sales_source_profile  # noqa: E402

HANOI_STORES: list[dict[str, Any]] = [
    {
        "location_code": "HN01",
        "location_name": "Cơ sở Phố Xốm",
        "address": "Số 1 Phố Xốm, Phường Phú Lương, Hà Nội",
        "ward_name": "Phường Phú Lương",
        "district_name": None,
        "city_name": "Thành phố Hà Nội",
        "region_name": "Hà Nội",
        "osm_ref_id": "osm:W:973215954",
        "is_project_configured_proposal": False,
        "local_notice_text": None,
        "match_note": "Địa chỉ do người dùng chỉ định (HN01); đối chiếu OpenStreetMap số nhà 1 Phố Xốm, Phường Phú Lương.",
    },
    {
        "location_code": "HN02",
        "location_name": "Cơ sở Trần Duy Hưng",
        "address": "Số 19 Trần Duy Hưng, Phường Yên Hòa, Hà Nội",
        "ward_name": "Phường Yên Hòa",
        "district_name": None,
        "city_name": "Thành phố Hà Nội",
        "region_name": "Hà Nội",
        "osm_ref_id": "osm:W:600619943",
        "is_project_configured_proposal": False,
        "local_notice_text": None,
        "match_note": "Địa chỉ do người dùng chỉ định (HN02); đối chiếu OpenStreetMap khu vực 19 Trần Duy Hưng, Phường Yên Hòa (không gán Thanh Xuân).",
    },
    {
        "location_code": "HN03",
        "location_name": "Cơ sở Huỳnh Thúc Kháng",
        "address": "Số 1 Huỳnh Thúc Kháng, Phường Láng, Hà Nội",
        "ward_name": "Phường Láng",
        "district_name": None,
        "city_name": "Thành phố Hà Nội",
        "region_name": "Hà Nội",
        "osm_ref_id": "osm:W:601455441",
        "is_project_configured_proposal": False,
        "local_notice_text": None,
        "match_note": "Địa chỉ do người dùng chỉ định (HN03); đối chiếu OpenStreetMap đầu Phố Huỳnh Thúc Kháng (cạnh số 3-5 Đài PT-TH Hà Nội).",
    },
    {
        "location_code": "HN04",
        "location_name": "Cơ sở Cầu Giấy",
        "address": "Số 100 Đường Cầu Giấy, Phường Cầu Giấy, Hà Nội",
        "ward_name": "Phường Cầu Giấy",
        "district_name": None,
        "city_name": "Thành phố Hà Nội",
        "region_name": "Hà Nội",
        "osm_ref_id": "osm:W:1325575768",
        "is_project_configured_proposal": True,
        "local_notice_text": None,
        "match_note": "Cơ sở đề xuất bổ sung cấu hình dự án (HN04); đối chiếu OpenStreetMap đoạn số 100-110 Đường Cầu Giấy; chưa phải địa điểm doanh nghiệp xác nhận.",
    },
    {
        "location_code": "HN05",
        "location_name": "Cơ sở Minh Khai",
        "address": "Số 458 Phố Minh Khai, Phường Vĩnh Tuy, Hà Nội",
        "ward_name": "Phường Vĩnh Tuy",
        "district_name": None,
        "city_name": "Thành phố Hà Nội",
        "region_name": "Hà Nội",
        "osm_ref_id": "osm:W:685980639",
        "is_project_configured_proposal": True,
        "local_notice_text": None,
        "match_note": "Cơ sở đề xuất bổ sung cấu hình dự án (HN05); đối chiếu OpenStreetMap mặt tiền 458 Phố Minh Khai; chưa phải địa điểm doanh nghiệp xác nhận.",
    },
]

LEGACY_STORE_CODES = frozenset({"CỬA_HÀNG_AN_BÌNH", "CỬA_HÀNG_BÌNH_MINH", "CUA_HANG_AN_BINH", "CUA_HANG_BINH_MINH"})
LEGACY_STORE_NAMES = frozenset({"Cửa hàng An Bình", "Cửa hàng Bình Minh"})


def _admin_principal(session: Any) -> AuthUserPublic:
    user = session.scalar(
        select(AuthUser).where(AuthUser.is_admin.is_(True), AuthUser.is_active.is_(True)).order_by(AuthUser.id.asc()).limit(1)
    )
    if user is None:
        raise RuntimeError("No active admin AuthUser found to post inventory transfers.")
    return AuthUserPublic(
        id=int(user.id),
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        is_admin=True,
        is_active=bool(user.is_active),
        must_change_password=bool(user.must_change_password),
        location_access_mode="ALL_LOCATIONS",
        permissions=[
            "inventory:view",
            "inventory:adjust",
            "inventory:transfer",
            "website_admin:view",
            "website_admin:manage_chain",
            "website_admin:manage_branch",
        ],
    )


def _score_osm_candidate(address: str, cand: dict[str, Any]) -> tuple[int, str]:
    target_norm = normalize_vi(address)
    cand_norm = normalize_vi(cand.get("display") or f"{cand.get('name', '')} {cand.get('address', '')}")
    first_num = next((tok for tok in target_norm.split() if tok.isdigit()), None)
    has_num = bool(first_num and first_num in cand_norm.split())
    street_tokens = [t for t in target_norm.split() if not t.isdigit() and t not in ("so", "phuong", "quan", "ha", "noi", "thanh", "pho", "viet", "nam", "khu", "vuc")]
    matched_tokens = sum(1 for t in street_tokens if t in cand_norm)
    score = (100 if has_num else 0) + matched_tokens * 10
    return score, f"house_num_match={has_num}, tokens={matched_tokens}/{len(street_tokens)}"


def _audit_legacy_stores(session: Any, *, source_namespace: str, locs: list[OrgLocation]) -> list[dict[str, Any]]:
    audit: list[dict[str, Any]] = []
    for loc in locs:
        bal_qty = int(
            session.scalar(
                select(func.coalesce(func.sum(StockBalance.on_hand_quantity), 0)).where(
                    StockBalance.source_namespace == source_namespace,
                    StockBalance.location_id == loc.id,
                )
            )
            or 0
        )
        ledger_cnt = int(
            session.scalar(
                select(func.count(StockLedgerEntry.id)).where(
                    StockLedgerEntry.source_namespace == source_namespace,
                    StockLedgerEntry.location_id == loc.id,
                )
            )
            or 0
        )
        orders_cnt = int(
            session.scalar(
                select(func.count(CommerceOrder.id)).where(
                    CommerceOrder.source_namespace == source_namespace,
                    CommerceOrder.fulfilling_location_id == loc.id,
                )
            )
            or 0
        )
        open_orders_cnt = int(
            session.scalar(
                select(func.count(CommerceOrder.id)).where(
                    CommerceOrder.source_namespace == source_namespace,
                    CommerceOrder.fulfilling_location_id == loc.id,
                    CommerceOrder.order_status.not_in(("COMPLETED", "CANCELLED", "EXPIRED")),
                )
            )
            or 0
        )
        carts_cnt = int(
            session.scalar(
                select(func.count(CommerceCart.id)).where(
                    CommerceCart.source_namespace == source_namespace,
                    CommerceCart.selected_location_id == loc.id,
                )
            )
            or 0
        )
        members_cnt = int(
            session.scalar(
                select(func.count(UserLocationMembership.id)).where(
                    UserLocationMembership.location_id == loc.id,
                )
            )
            or 0
        )
        audit.append(
            {
                "location_id": loc.public_id,
                "location_code": loc.location_code,
                "location_name": loc.location_name,
                "status": loc.status,
                "on_hand_qty": bal_qty,
                "ledger_entries_count": ledger_cnt,
                "commerce_orders_count": orders_cnt,
                "open_commerce_orders_count": open_orders_cnt,
                "commerce_carts_count": carts_cnt,
                "user_memberships_count": members_cnt,
            }
        )
    return audit


def run_setup(
    *,
    apply: bool,
    verify_osm: bool = False,
    namespace_override: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    ns = namespace_override or resolve_sales_source_profile(settings).source_namespace
    now = datetime.now(timezone.utc)

    with session_scope(settings) as session:
        all_locs = list(
            session.scalars(
                select(OrgLocation).where(OrgLocation.source_namespace == ns).order_by(OrgLocation.id.asc())
            ).all()
        )
        legacy_locs = [
            l for l in all_locs
            if l.location_code in LEGACY_STORE_CODES or l.location_name in LEGACY_STORE_NAMES
        ]
        warehouse = next((l for l in all_locs if l.location_type == "WAREHOUSE" and l.status == "ACTIVE"), None)
        if warehouse is None:
            raise RuntimeError("Active WAREHOUSE location (Kho trung tâm) not found.")

        legacy_audit = _audit_legacy_stores(session, source_namespace=ns, locs=legacy_locs)
        open_legacy_orders = sum(int(x["open_commerce_orders_count"]) for x in legacy_audit)
        if open_legacy_orders > 0:
            raise RuntimeError(f"Aborting archive: {open_legacy_orders} open commerce_orders still attached to legacy stores.")

        pre_total_on_hand = int(
            session.scalar(
                select(func.coalesce(func.sum(StockBalance.on_hand_quantity), 0)).where(
                    StockBalance.source_namespace == ns
                )
            )
            or 0
        )
        pre_total_out_tr = int(
            session.scalar(
                select(func.coalesce(func.sum(StockBalance.outbound_in_transit_quantity), 0)).where(
                    StockBalance.source_namespace == ns
                )
            )
            or 0
        )

        report: dict[str, Any] = {
            "mode": "APPLY" if apply else "DRY_RUN",
            "source_namespace": ns,
            "warehouse": {"id": warehouse.public_id, "name": warehouse.location_name},
            "pre_total_owned_units": pre_total_on_hand + pre_total_out_tr,
            "legacy_audit_before": legacy_audit,
            "map_provider": "OPENFREEMAP_OSM",
            "stores_processed": [],
            "transfers_executed": [],
        }

        if not apply:
            report["planned_hanoi_stores"] = [s["location_code"] + " - " + s["location_name"] for s in HANOI_STORES]
            return report

        get_or_create_active_shipping_policy(session, source_namespace=ns)

        # 1. Create or update the 5 Hanoi stores + configs idempotently
        hn_locs: dict[str, OrgLocation] = {}
        for spec in HANOI_STORES:
            loc = session.scalar(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.location_code == spec["location_code"],
                )
            )
            if loc is None:
                loc = OrgLocation(
                    public_id=f"loc_{secrets.token_hex(8)}",
                    source_namespace=ns,
                    location_code=spec["location_code"],
                    location_name=spec["location_name"],
                    location_type="STORE",
                    status="ACTIVE",
                    region_name=spec["region_name"],
                    address=spec["address"],
                    ward_name=spec["ward_name"],
                    district_name=spec["district_name"],
                    city_name=spec["city_name"],
                    geo_verification_status="PENDING_VERIFICATION",
                    geo_match_note=spec["match_note"],
                    is_project_configured_proposal=bool(spec["is_project_configured_proposal"]),
                    timezone="Asia/Ho_Chi_Minh",
                    currency="VND",
                    is_system_unknown=False,
                    created_at=now,
                    updated_at=now,
                )
                session.add(loc)
                session.flush()
            else:
                loc.location_name = spec["location_name"]
                loc.location_type = "STORE"
                loc.status = "ACTIVE"
                loc.region_name = spec["region_name"]
                loc.address = spec["address"]
                if spec["ward_name"] is not None:
                    loc.ward_name = spec["ward_name"]
                loc.city_name = spec["city_name"]
                loc.is_project_configured_proposal = bool(spec["is_project_configured_proposal"])
                if loc.geo_verification_status in ("UNVERIFIED", "PENDING_VIETMAP_VERIFICATION"):
                    loc.geo_verification_status = "PENDING_VERIFICATION"
                    loc.geo_match_note = spec["match_note"]
                loc.updated_at = now

            if verify_osm:
                try:
                    place = None
                    osm_ref = str(spec.get("osm_ref_id") or "").strip()
                    if osm_ref:
                        place = get_place_details(settings, refid=osm_ref)
                    if place is None:
                        cands = autocomplete_address(settings, text=spec["address"], limit=5)
                        scored = sorted(
                            ((_score_osm_candidate(spec["address"], c), c) for c in cands),
                            key=lambda x: -x[0][0],
                        )
                        if scored and scored[0][0][0] >= 20:
                            place = get_place_details(settings, refid=scored[0][1]["ref_id"])
                    if place is not None:
                        loc.normalized_address = spec["address"]
                        loc.ward_name = spec["ward_name"] or place.get("ward") or loc.ward_name
                        loc.district_name = place.get("district") or loc.district_name
                        loc.city_name = place.get("city") or loc.city_name
                        loc.latitude = Decimal(f"{place['lat']:.7f}")
                        loc.longitude = Decimal(f"{place['lng']:.7f}")
                        loc.vietmap_ref_id = place.get("ref_id") or osm_ref
                        loc.geo_verification_status = "VERIFIED"
                        loc.geo_verification_source = "OPENSTREETMAP_OSM"
                        loc.geo_verified_at = now
                        loc.geo_match_note = f"{spec['match_note']} | OSM {loc.vietmap_ref_id}".strip()[:255]
                    else:
                        loc.geo_verification_status = "MANUAL_REVIEW_REQUIRED"
                        loc.geo_match_note = f"Cần rà soát OpenStreetMap cho '{spec['address']}'."[:255]
                except Exception as exc:
                    loc.geo_verification_status = "PENDING_VERIFICATION"
                    loc.geo_match_note = f"Lỗi tra cứu OpenStreetMap tạm thời: {type(exc).__name__}"[:255]

            cfg = session.scalar(
                select(CommerceStoreConfig).where(
                    CommerceStoreConfig.source_namespace == ns,
                    CommerceStoreConfig.location_id == loc.id,
                )
            )
            if cfg is None:
                cfg = CommerceStoreConfig(
                    source_namespace=ns,
                    location_id=loc.id,
                    created_at=now,
                    updated_at=now,
                )
                session.add(cfg)
            cfg.is_online_enabled = True
            cfg.accepting_new_orders = True
            cfg.pickup_enabled = True
            cfg.delivery_enabled = True
            cfg.contact_phone = None
            cfg.open_time_hhmm = "07:30"
            cfg.close_time_hhmm = "21:30"
            cfg.order_cutoff_hhmm = "19:30"
            cfg.prep_time_minutes = 30
            cfg.pickup_hold_hours = 48
            cfg.max_daily_online_orders = 300
            cfg.base_shipping_fee_vnd = Decimal("0")
            cfg.free_shipping_threshold_vnd = None
            cfg.service_radius_km = Decimal("25.00")
            cfg.delivery_districts_json = "[]"
            cfg.local_notice_text = spec["local_notice_text"]
            cfg.updated_at = now

            hn_locs[spec["location_code"]] = loc
            report["stores_processed"].append(
                {
                    "location_id": loc.public_id,
                    "location_code": loc.location_code,
                    "location_name": loc.location_name,
                    "address": loc.address,
                    "normalized_address": loc.normalized_address,
                    "latitude": float(loc.latitude) if loc.latitude is not None else None,
                    "longitude": float(loc.longitude) if loc.longitude is not None else None,
                    "vietmap_ref_id": loc.vietmap_ref_id,
                    "geo_verification_status": loc.geo_verification_status,
                    "is_project_configured_proposal": bool(loc.is_project_configured_proposal),
                }
            )
        session.commit()
        invalidate_catalog_cache(ns)

        wh_id = int(warehouse.id)
        wh_pub = str(warehouse.public_id)
        wh_name = str(warehouse.location_name)
        hn_meta = {
            code: (int(loc.id), str(loc.public_id), str(loc.location_name))
            for code, loc in hn_locs.items()
        }
        leg_meta = [
            (int(leg.id), str(leg.public_id), str(leg.location_name))
            for leg in legacy_locs
        ]

        admin_user = _admin_principal(session)

        # 2. Consolidate remaining available stock from legacy stores -> Kho trung tâm via official StockTransfer
        for leg_id, leg_pub, leg_name in leg_meta:
            idemp_key = f"hn_arc_pool_{leg_id}"
            existing_tr = session.scalar(
                select(StockTransfer).where(
                    StockTransfer.source_namespace == ns,
                    StockTransfer.dispatch_idempotency_key == f"{idemp_key}_disp",
                )
            )
            if existing_tr is not None:
                continue
            bals = list(
                session.scalars(
                    select(StockBalance)
                    .where(
                        StockBalance.source_namespace == ns,
                        StockBalance.location_id == leg_id,
                        StockBalance.on_hand_quantity > StockBalance.reserved_quantity,
                    )
                    .order_by(StockBalance.product_id.asc())
                ).all()
            )
            if not bals:
                continue
            prod_map = {
                p.id: p
                for p in session.scalars(select(Product).where(Product.id.in_([b.product_id for b in bals]))).all()
            }
            lines_in = []
            recv_lines = []
            for b in bals:
                avail = int(b.on_hand_quantity) - int(b.reserved_quantity)
                p = prod_map.get(b.product_id)
                if avail > 0 and p is not None:
                    lines_in.append(TransferLineInput(product_id=p.public_id, requested_qty=avail))
                    recv_lines.append(TransferReceiptLineInput(product_id=p.public_id, received_qty=avail))
            if not lines_in:
                continue
            chunk_size = 180
            for part_idx in range(0, len(lines_in), chunk_size):
                chunk_in = lines_in[part_idx : part_idx + chunk_size]
                chunk_recv = recv_lines[part_idx : part_idx + chunk_size]
                part_no = part_idx // chunk_size + 1
                part_key = idemp_key if part_no == 1 else f"{idemp_key}_p{part_no}"
                existing_part = session.scalar(
                    select(StockTransfer).where(
                        StockTransfer.source_namespace == ns,
                        StockTransfer.dispatch_idempotency_key == f"{part_key}_disp",
                    )
                )
                if existing_part is not None:
                    continue
                tr_created = create_transfer(
                    session,
                    settings=settings,
                    current_user=admin_user,
                    payload=CreateTransferRequest(
                        source_location_id=leg_pub,
                        destination_location_id=wh_pub,
                        lines=chunk_in,
                        note=f"Thu hồi tồn kho từ chi nhánh lưu trữ {leg_name} về {wh_name} (đợt {part_no})",
                    ),
                )
                dispatch_transfer(
                    session,
                    settings=settings,
                    current_user=admin_user,
                    transfer_id=tr_created.transfer_id,
                    payload=DispatchTransferRequest(idempotency_key=f"{part_key}_disp"),
                )
                recv_res = receive_transfer(
                    session,
                    settings=settings,
                    current_user=admin_user,
                    transfer_id=tr_created.transfer_id,
                    payload=ReceiveTransferRequest(lines=chunk_recv, idempotency_key=f"{part_key}_recv"),
                )
                report["transfers_executed"].append(
                    {
                        "transfer_id": recv_res.transfer_id,
                        "transfer_code": recv_res.transfer_code,
                        "from": leg_name,
                        "to": wh_name,
                        "total_qty": recv_res.total_received_units,
                    }
                )

        # 3. Distribute working stock from Kho trung tâm -> HN01..HN05 via 5 idempotent StockTransfers
        wh_bals = list(
            session.scalars(
                select(StockBalance)
                .where(
                    StockBalance.source_namespace == ns,
                    StockBalance.location_id == wh_id,
                    StockBalance.on_hand_quantity > StockBalance.reserved_quantity,
                )
                .order_by(StockBalance.product_id.asc())
            ).all()
        )
        wh_prod_map = {
            p.id: p
            for p in session.scalars(select(Product).where(Product.id.in_([b.product_id for b in wh_bals]))).all()
        }
        # Compute deterministic share per store conserving warehouse buffer (~15% per store up to total <= 75% of wh)
        alloc_plan: dict[str, list[tuple[str, int]]] = {s["location_code"]: [] for s in HANOI_STORES}
        hn_codes = [s["location_code"] for s in HANOI_STORES]
        for b in wh_bals:
            p = wh_prod_map.get(b.product_id)
            avail = max(0, int(b.on_hand_quantity) - int(b.reserved_quantity))
            if p is None or avail <= 0:
                continue
            # Keep at least ~25% (min 1 when avail>=2) in Kho trung tâm, spread the rest across HN01..HN05
            if avail <= 5:
                distributable = avail
            else:
                keep_wh = max(1, avail // 4)
                distributable = avail - keep_wh
            base_each = distributable // 5
            rem = distributable % 5
            for idx, code in enumerate(hn_codes):
                qty = base_each + (1 if idx < rem else 0)
                if qty > 0:
                    alloc_plan[code].append((p.public_id, qty))

        for code in hn_codes:
            _loc_id, target_pub, target_name = hn_meta[code]
            idemp_key = f"hn_seed_xfer_{code}"
            existing_tr = session.scalar(
                select(StockTransfer).where(
                    StockTransfer.source_namespace == ns,
                    StockTransfer.dispatch_idempotency_key == f"{idemp_key}_disp",
                )
            )
            if existing_tr is not None:
                continue
            items = alloc_plan[code]
            if not items:
                continue
            lines_in = [TransferLineInput(product_id=pid, requested_qty=q) for pid, q in items]
            recv_lines = [TransferReceiptLineInput(product_id=pid, received_qty=q) for pid, q in items]
            chunk_size = 180
            for part_idx in range(0, len(lines_in), chunk_size):
                chunk_in = lines_in[part_idx : part_idx + chunk_size]
                chunk_recv = recv_lines[part_idx : part_idx + chunk_size]
                part_no = part_idx // chunk_size + 1
                part_key = idemp_key if part_no == 1 else f"{idemp_key}_p{part_no}"
                existing_part = session.scalar(
                    select(StockTransfer).where(
                        StockTransfer.source_namespace == ns,
                        StockTransfer.dispatch_idempotency_key == f"{part_key}_disp",
                    )
                )
                if existing_part is not None:
                    continue
                tr_created = create_transfer(
                    session,
                    settings=settings,
                    current_user=admin_user,
                    payload=CreateTransferRequest(
                        source_location_id=wh_pub,
                        destination_location_id=target_pub,
                        lines=chunk_in,
                        note=f"Phân bổ tồn kho ban đầu từ {wh_name} sang {target_name} ({code}, đợt {part_no})",
                    ),
                )
                dispatch_transfer(
                    session,
                    settings=settings,
                    current_user=admin_user,
                    transfer_id=tr_created.transfer_id,
                    payload=DispatchTransferRequest(idempotency_key=f"{part_key}_disp"),
                )
                recv_res = receive_transfer(
                    session,
                    settings=settings,
                    current_user=admin_user,
                    transfer_id=tr_created.transfer_id,
                    payload=ReceiveTransferRequest(lines=chunk_recv, idempotency_key=f"{part_key}_recv"),
                )
                report["transfers_executed"].append(
                    {
                        "transfer_id": recv_res.transfer_id,
                        "transfer_code": recv_res.transfer_code,
                        "from": wh_name,
                        "to": target_name,
                        "total_qty": recv_res.total_received_units,
                    }
                )

        # 4. Archive legacy stores safely (disable online & hide branch listings without deleting history)
        for leg_id, _leg_pub, _leg_name in leg_meta:
            leg_obj = session.get(OrgLocation, leg_id)
            if leg_obj is not None:
                leg_obj.status = "ARCHIVED"
                leg_obj.updated_at = now
            l_cfg = session.scalar(
                select(CommerceStoreConfig).where(
                    CommerceStoreConfig.source_namespace == ns,
                    CommerceStoreConfig.location_id == leg_id,
                )
            )
            if l_cfg is not None:
                l_cfg.is_online_enabled = False
                l_cfg.accepting_new_orders = False
                l_cfg.pickup_enabled = False
                l_cfg.delivery_enabled = False
                l_cfg.updated_at = now
            session.execute(
                update(CommerceBranchListing)
                .where(
                    CommerceBranchListing.source_namespace == ns,
                    CommerceBranchListing.location_id == leg_id,
                )
                .values(is_listed=False, updated_at=now)
            )
            session.execute(
                update(CommerceShippingQuote)
                .where(
                    CommerceShippingQuote.location_id == leg_id,
                    CommerceShippingQuote.status == "ACTIVE",
                )
                .values(status="INVALIDATED")
            )

        # 5. Ensure Warehouse stays online-disabled and create active CommerceBranchListings on HN01..HN05
        wh_cfg = session.scalar(
            select(CommerceStoreConfig).where(
                CommerceStoreConfig.source_namespace == ns,
                CommerceStoreConfig.location_id == wh_id,
            )
        )
        if wh_cfg is not None:
            wh_cfg.is_online_enabled = False
            wh_cfg.accepting_new_orders = False
            wh_cfg.pickup_enabled = False
            wh_cfg.delivery_enabled = False
            wh_cfg.updated_at = now

        pub_prod_ids = list(
            session.scalars(
                select(CommerceProductProfile.product_id).where(
                    CommerceProductProfile.source_namespace == ns,
                    CommerceProductProfile.is_published_online.is_(True),
                )
            ).all()
        )
        for hn_id, _hn_pub, _hn_name in hn_meta.values():
            existing_pids = set(
                session.scalars(
                    select(CommerceBranchListing.product_id).where(
                        CommerceBranchListing.source_namespace == ns,
                        CommerceBranchListing.location_id == hn_id,
                    )
                ).all()
            )
            for pid in pub_prod_ids:
                if pid not in existing_pids:
                    session.add(
                        CommerceBranchListing(
                            source_namespace=ns,
                            location_id=hn_id,
                            product_id=pid,
                            is_listed=True,
                            allow_preorder_local=False,
                            max_qty_per_order=20,
                            created_at=now,
                            updated_at=now,
                        )
                    )

        _sync_legacy_projections_for_products_in_tx(
            session,
            source_namespace=ns,
            product_ids=pub_prod_ids or list(wh_prod_map.keys()),
            actor_user_id=admin_user.id,
            now=now,
        )
        session.commit()
        invalidate_catalog_cache(ns)

        post_total_on_hand = int(
            session.scalar(
                select(func.coalesce(func.sum(StockBalance.on_hand_quantity), 0)).where(
                    StockBalance.source_namespace == ns
                )
            )
            or 0
        )
        post_total_out_tr = int(
            session.scalar(
                select(func.coalesce(func.sum(StockBalance.outbound_in_transit_quantity), 0)).where(
                    StockBalance.source_namespace == ns
                )
            )
            or 0
        )
        report["post_total_owned_units"] = post_total_on_hand + post_total_out_tr
        report["stock_conserved_exactly"] = report["pre_total_owned_units"] == report["post_total_owned_units"]
        reloaded_leg = [session.get(OrgLocation, lid) for lid, _, _ in leg_meta]
        report["legacy_audit_after"] = _audit_legacy_stores(
            session,
            source_namespace=ns,
            locs=[x for x in reloaded_leg if x is not None],
        )

    if not report.get("stock_conserved_exactly"):
        raise RuntimeError("Total chain stock conservation check failed after transfers!")
    report["ok"] = True
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Setup 5 Hanoi stores, OpenStreetMap verification, stock transfers & safe archive.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Inspect current state and planned transfers without committing.")
    mode.add_argument("--apply", action="store_true", help="Apply 5 Hanoi stores, transfers, and archive legacy stores.")
    parser.add_argument("--verify-osm", action="store_true", help="Verify store coordinates via live OpenStreetMap lookup.")
    parser.add_argument("--namespace", default=None, help="Override source_namespace.")
    args = parser.parse_args()

    report = run_setup(
        apply=bool(args.apply),
        verify_osm=bool(args.verify_osm),
        namespace_override=args.namespace,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
