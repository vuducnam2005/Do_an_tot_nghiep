"""Comprehensive unit & real PostgreSQL tests for 5 Hanoi stores, OpenStreetMap/OSRM maps, distance shipping, and unified inventory."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import secrets
import sys
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.core.errors import AppServiceError  # noqa: E402
from app.db.session import dispose_cached_engines  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.auth.dependencies import get_current_user  # noqa: E402
from app.modules.auth.models import AuthUser  # noqa: E402
from app.modules.auth.schemas import AuthUserPublic  # noqa: E402
from app.modules.commerce.models import (  # noqa: E402
    CommerceBranchListing,
    CommerceProductMedia,
    CommerceProductProfile,
    CommerceShippingQuote,
    CommerceStoreConfig,
    StorefrontCustomerAddress,
)
from app.modules.commerce.search_utils import build_product_search_text, normalize_vi  # noqa: E402
from app.modules.commerce.shipping_service import (  # noqa: E402
    calculate_delivery_fee_vnd,
    compute_geodesic_distance_m,
)
from app.modules.commerce.map_service import (  # noqa: E402
    autocomplete_address,
    clear_map_runtime_caches,
    get_place_details,
    get_public_map_config,
    get_route_directions,
    reverse_geocode,
    validate_wgs84_coords,
)
from app.modules.inventory.models import StockBalance, StockCutoverRun, StockLedgerEntry  # noqa: E402
from app.modules.inventory.schemas import (  # noqa: E402
    AdjustmentDocLineInput,
    CreateAdjustmentDocRequest,
    CreateTransferRequest,
    DispatchTransferRequest,
    ReceiveTransferRequest,
    TransferLineInput,
    TransferReceiptLineInput,
)
from app.modules.inventory.service import (  # noqa: E402
    create_adjustment_doc,
    create_transfer,
    dispatch_transfer,
    receive_transfer,
)
from app.modules.organization.models import OrgLocation, UserLocationMembership  # noqa: E402
from app.modules.products.models import Product, ProductCategory  # noqa: E402
from app.modules.products.schemas import CreateProductRequest  # noqa: E402
from app.modules.products.service import create_product  # noqa: E402
from scripts.expand_catalog_300 import run_expansion  # noqa: E402
from scripts.reconcile_inventory import run_reconciliation  # noqa: E402
from scripts.setup_hanoi_stores import HANOI_STORES, run_setup  # noqa: E402
from tests.sales.test_sales_postgres_integration import SalesPgTestContext, sales_pg_env  # noqa: F401


# ---------------------------------------------------------------------------
# 1. Exact fee boundary & OpenStreetMap/OSRM client unit tests (no DB required)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("distance_m", "mode", "expected_extra_km", "expected_fee"),
    [
        (0, "DELIVERY", 0, 0),
        (2999, "DELIVERY", 0, 0),
        (3000, "DELIVERY", 0, 0),
        (3001, "DELIVERY", 1, 5000),
        (4000, "DELIVERY", 1, 5000),
        (4001, "DELIVERY", 2, 10000),
        (5000, "DELIVERY", 2, 10000),
        (5001, "DELIVERY", 3, 15000),
        (10000, "DELIVERY", 7, 35000),
        (10200, "DELIVERY", 8, 40000),
        (10200, "PICKUP_IN_STOCK", 0, 0),
        (7500, "TRANSFER_PICKUP", 0, 0),
        (8100, "PREORDER_PICKUP", 0, 0),
    ],
)
def test_shipping_fee_boundaries_exact(
    distance_m: int,
    mode: str,
    expected_extra_km: int,
    expected_fee: int,
) -> None:
    extra_km, fee = calculate_delivery_fee_vnd(distance_m=distance_m, fulfillment_mode=mode)
    assert extra_km == expected_extra_km
    assert fee == expected_fee


def test_shipping_fee_and_coords_reject_invalid_inputs() -> None:
    with pytest.raises(AppServiceError):
        calculate_delivery_fee_vnd(distance_m=-1, fulfillment_mode="DELIVERY")
    with pytest.raises(AppServiceError):
        validate_wgs84_coords(float("nan"), 105.8)
    with pytest.raises(AppServiceError):
        validate_wgs84_coords(48.8566, 2.3522, require_vietnam_bounds=True)  # Paris outside VN

    # Symmetry & exact zero distance
    assert compute_geodesic_distance_m(21.0285, 105.8542, 21.0285, 105.8542) == 0
    d_ab = compute_geodesic_distance_m(20.955, 105.756, 21.012, 105.801)
    d_ba = compute_geodesic_distance_m(21.012, 105.801, 20.955, 105.756)
    assert d_ab == d_ba
    assert 6500 < d_ab < 9000


def test_open_map_client_photon_nominatim_osrm_and_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_map_runtime_caches()
    cfg = get_public_map_config(get_settings())
    assert cfg["map_enabled"] is True
    assert cfg["autocomplete_enabled"] is True
    assert cfg["provider"] == "OPENFREEMAP_OSM"
    assert "tiles.openfreemap.org" in str(cfg["style_url"])

    calls: list[tuple[str, dict[str, Any]]] = []
    languages: list[str] = []

    class _FakeResp:
        def __init__(self, status_code: int, payload: Any) -> None:
            self.status_code = status_code
            self._payload = payload

        def json(self) -> Any:
            return self._payload

    class _FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> _FakeClient:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def get(self, url: str, params: Any = None, headers: Any = None) -> _FakeResp:
            pdict = dict(params) if isinstance(params, list) else (params or {})
            calls.append((url, pdict))
            languages.append(headers["Accept-Language"])
            if "photon.komoot.io" in url:
                if "fail503" in str(pdict.get("q", "")):
                    return _FakeResp(503, {"message": "unavailable"})
                return _FakeResp(
                    200,
                    {
                        "features": [
                            {
                                "geometry": {"coordinates": [105.8041532, 21.0142044]},
                                "properties": {
                                    "osm_type": "W",
                                    "osm_id": 600619943,
                                    "name": "Ngõ 19A Đường Trần Duy Hưng",
                                    "street": "Đường Trần Duy Hưng",
                                    "housenumber": "19",
                                    "district": "Yên Hoà",
                                    "city": "Hà Nội",
                                },
                            }
                        ]
                    },
                )
            if "nominatim.openstreetmap.org/search" in url:
                return _FakeResp(503, {"error": "unavailable"})
            if "nominatim.openstreetmap.org/lookup" in url:
                return _FakeResp(
                    200,
                    [
                        {
                            "osm_type": "way",
                            "osm_id": 973215954,
                            "lat": "20.9471435",
                            "lon": "105.7585877",
                            "display_name": "1, Phố Xốm, Phường Phú Lương, Hà Nội",
                            "address": {
                                "house_number": "1",
                                "road": "Phố Xốm",
                                "suburb": "Phường Phú Lương",
                                "city": "Hà Nội",
                            },
                        }
                    ],
                )
            if "nominatim.openstreetmap.org/reverse" in url:
                return _FakeResp(
                    200,
                    {
                        "osm_type": "way",
                        "osm_id": 973215954,
                        "lat": "20.9471435",
                        "lon": "105.7585877",
                        "display_name": "1, Phố Xốm, Phường Phú Lương, Hà Nội",
                        "address": {
                            "house_number": "1",
                            "road": "Phố Xốm",
                            "suburb": "Phường Phú Lương",
                            "city": "Hà Nội",
                        },
                    },
                )
            if "router.project-osrm.org" in url:
                return _FakeResp(
                    200,
                    {
                        "code": "Ok",
                        "routes": [
                            {
                                "distance": 6240.5,
                                "duration": 900.4,
                                "geometry": {
                                    "type": "LineString",
                                    "coordinates": [[105.8041532, 21.0142044], [105.815, 21.018]],
                                },
                            }
                        ],
                    },
                )
            return _FakeResp(404, {})

    import app.modules.commerce.map_service as map_mod
    monkeypatch.setattr(map_mod.httpx, "Client", _FakeClient)
    monkeypatch.setattr(map_mod, "_NOMINATIM_MIN_INTERVAL_SEC", 0.0)
    map_settings = get_settings()

    cands = autocomplete_address(map_settings, text="19 Trần Duy Hưng")
    assert len(cands) == 1 and cands[0]["ref_id"] == "osm:W:600619943"
    # Photon answers in English unless asked for the local names, and drops the word "Phường".
    assert calls[0][1]["lang"] == "default" and languages == ["vi"]
    assert "Phường Yên Hòa, Thành phố Hà Nội" in cands[0]["display"]

    # Cached from autocomplete without extra HTTP call
    place = get_place_details(map_settings, refid="osm:W:600619943")
    assert place["lat"] == pytest.approx(21.0142044)
    assert place["lng"] == pytest.approx(105.8041532)
    assert place["ward"] == "Phường Yên Hòa" and place["district"] == "Phường Yên Hòa"

    # Uncached lookup hits Nominatim /lookup
    place_uncached = get_place_details(map_settings, refid="osm:W:973215954")
    assert place_uncached["ward"] == "Phường Phú Lương"

    rev = reverse_geocode(map_settings, lat=20.9471435, lng=105.7585877)
    assert rev["ward"] == "Phường Phú Lương"

    route = get_route_directions(map_settings, origin_lat=21.0142044, origin_lng=105.8041532, dest_lat=21.018, dest_lng=105.815)
    assert route["basis"] == "OSRM_OSM_ROAD"
    assert route["road_distance_m"] == 6240
    assert route["duration_seconds"] == 900
    assert len(route["coordinates_lng_lat"]) == 2

    with pytest.raises(AppServiceError) as err503:
        autocomplete_address(map_settings, text="fail503 address")
    assert err503.value.status_code == 502  # upstream HTTP >= 400 fails closed without fake 0đ fallback
    clear_map_runtime_caches()


# ---------------------------------------------------------------------------
# 2. Full PostgreSQL Integration Tests
# ---------------------------------------------------------------------------
def _seed_base_commerce_env(session: Session, *, ns: str) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    admin = AuthUser(
        username="admin_hn",
        display_name="Quản trị Chuỗi",
        password_hash="unused-test-fixture",
        role="admin",
        is_admin=True,
        location_access_mode="ALL_LOCATIONS",
        is_active=True,
        must_change_password=False,
    )
    mgr_hn01 = AuthUser(
        username="mgr_hn01",
        display_name="Quản lý HN01",
        password_hash="unused-test-fixture",
        role="branch_manager",
        is_admin=False,
        location_access_mode="SCOPED",
        is_active=True,
        must_change_password=False,
    )
    session.add_all([admin, mgr_hn01])
    session.flush()

    cat = ProductCategory(
        public_id=f"cat_{secrets.token_hex(8)}",
        source_namespace=ns,
        name="Gạo và ngũ cốc đóng gói",
        normalized_name="gao va ngu coc dong goi",
        is_active=True,
    )
    session.add(cat)
    session.flush()

    sku_a = Product(
        public_id=f"prd_{secrets.token_hex(8)}",
        source_namespace=ns,
        external_product_id="SKU-MILK-1L",
        product_name="Sữa tươi nguyên chất 1L",
        category_id=cat.id,
        unit="hộp",
        pack_spec="Hộp 1L",
        selling_price=Decimal("200000"),
        cost_price=Decimal("150000"),
        currency="VND",
        status="ACTIVE",
        data_classification="DEMO_SYNTHETIC_DATA",
        search_text_normalized=build_product_search_text(
            product_name="Sữa tươi nguyên chất 1L",
            sku="SKU-MILK-1L",
            category_name=cat.name,
            pack_spec="Hộp 1L",
        ),
        created_by_user_id=admin.id,
        updated_by_user_id=admin.id,
    )
    sku_rare = Product(
        public_id=f"prd_{secrets.token_hex(8)}",
        source_namespace=ns,
        external_product_id="SKU-RARE-1",
        product_name="Gạo đặc sản giới hạn 5kg",
        category_id=cat.id,
        unit="túi",
        pack_spec="Túi 5kg",
        selling_price=Decimal("150000"),
        cost_price=Decimal("110000"),
        currency="VND",
        status="ACTIVE",
        data_classification="DEMO_SYNTHETIC_DATA",
        search_text_normalized=build_product_search_text(
            product_name="Gạo đặc sản giới hạn 5kg",
            sku="SKU-RARE-1",
            category_name=cat.name,
            pack_spec="Túi 5kg",
        ),
        created_by_user_id=admin.id,
        updated_by_user_id=admin.id,
    )
    session.add_all([sku_a, sku_rare])
    session.flush()

    for idx, prod in enumerate([sku_a, sku_rare]):
        session.add(
            CommerceProductProfile(
                source_namespace=ns,
                product_id=prod.id,
                slug=f"{prod.external_product_id.lower()}-{idx}",
                is_published_online=True,
                is_featured=True,
                short_description=prod.product_name,
                description_text=prod.product_name,
                specifications_json="{}",
                display_order=idx + 1,
                published_at=now,
                created_at=now,
                updated_at=now,
            )
        )
        session.add(
            CommerceProductMedia(
                public_id=f"cmed_{secrets.token_hex(10)}",
                source_namespace=ns,
                product_id=prod.id,
                storage_relpath=f"products/{prod.external_product_id}.webp",
                thumbnail_relpath=f"products/thumbs/{prod.external_product_id}.webp",
                mime_type="image/webp",
                size_bytes=1234,
                sha256_hex=hashlib.sha256(prod.external_product_id.encode()).hexdigest(),
                width=800,
                height=800,
                alt_text=prod.product_name,
                is_primary=True,
                source_type="AI_GENERATED_STUDIO",
                match_level="GENERIC_UNBRANDED_SKU_EXACT_PACK",
                verified_at=now,
                verified_by_user_id=admin.id,
                created_at=now,
            )
        )

    loc_legacy = OrgLocation(
        public_id="loc_legacy_an_binh",
        source_namespace=ns,
        location_code="CỬA_HÀNG_AN_BÌNH",
        location_name="Cửa hàng An Bình",
        location_type="STORE",
        status="ACTIVE",
        is_system_unknown=False,
    )
    loc_wh = OrgLocation(
        public_id="loc_wh_center",
        source_namespace=ns,
        location_code="KHO_TRUNG_TAM",
        location_name="Kho trung tâm",
        location_type="WAREHOUSE",
        status="ACTIVE",
        is_system_unknown=False,
    )
    session.add_all([loc_legacy, loc_wh])
    session.flush()

    session.add(
        StockCutoverRun(
            public_id=f"cut_{secrets.token_hex(8)}",
            source_namespace=ns,
            cutover_code="CUTOVER-TEST-1",
            status="APPLIED",
            reconcile_status="RECONCILED_OK",
            locations_count=2,
            products_count=2,
            total_snapshot_qty=40,
            total_inventory_item_qty=40,
            unmapped_locations_count=0,
            unknown_bucket_qty=0,
            staged_by_user_id=admin.id,
            applied_by_user_id=admin.id,
            staged_at=now,
            applied_at=now,
        )
    )

    # Give An Bình 10 units of SKU-MILK-1L & Kho 20 units + Kho 1 unit of SKU-RARE-1
    for loc_obj, prod_obj, qty in [
        (loc_legacy, sku_a, 10),
        (loc_wh, sku_a, 20),
        (loc_wh, sku_rare, 1),
    ]:
        session.add(
            StockBalance(
                source_namespace=ns,
                location_id=loc_obj.id,
                product_id=prod_obj.id,
                opening_quantity=qty,
                posted_movements_net=0,
                on_hand_quantity=qty,
                reserved_quantity=0,
                inbound_in_transit_quantity=0,
                outbound_in_transit_quantity=0,
                updated_at=now,
            )
        )
        session.add(
            StockLedgerEntry(
                public_id=f"sled_{secrets.token_hex(10)}",
                source_namespace=ns,
                location_id=loc_obj.id,
                product_id=prod_obj.id,
                movement_type="OPENING_CUTOVER",
                quantity_delta=qty,
                quantity_before=0,
                quantity_after=qty,
                reference_doc_type="CUTOVER",
                reference_doc_id="CUTOVER-TEST-1",
                reference_code="CUTOVER-TEST-1",
                reason="Test opening cutover balance",
                created_by_user_id=admin.id,
                occurred_at=now,
                created_at=now,
            )
        )

    session.commit()
    return {
        "admin": AuthUserPublic(
            id=admin.id, username=admin.username, display_name=admin.display_name,
            role="admin", is_admin=True, location_access_mode="ALL_LOCATIONS", must_change_password=False,
            permissions=["inventory:view", "inventory:adjust", "inventory:transfer", "website_admin:view", "website_admin:manage_chain", "website_admin:manage_branch", "products:create"],
        ),
        "mgr_hn01": AuthUserPublic(
            id=mgr_hn01.id, username=mgr_hn01.username, display_name=mgr_hn01.display_name,
            role="branch_manager", is_admin=False, location_access_mode="SCOPED", must_change_password=False,
            permissions=["inventory:view", "website_admin:view", "website_admin:manage_branch"],
        ),
        "mgr_hn01_user_id": mgr_hn01.id,
        "sku_a_id": sku_a.public_id,
        "sku_rare_id": sku_rare.public_id,
        "loc_legacy_id": loc_legacy.public_id,
        "loc_wh_id": loc_wh.public_id,
    }


def _configure_test_app_env(env: SalesPgTestContext):
    test_settings = replace(
        env.settings,
        database_url=env.scoped_dsn,
    )
    return test_settings


@pytest.mark.postgres_integration
def test_hanoi_stores_nearest_shipping_quote_checkout_qr_and_policy_versioning(
    sales_pg_env: SalesPgTestContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = sales_pg_env
    settings = _configure_test_app_env(env)
    dispose_cached_engines()
    monkeypatch.setattr("app.core.config.get_settings", lambda: settings)
    monkeypatch.setattr("app.db.session.get_settings", lambda: settings)
    monkeypatch.setattr("scripts.setup_hanoi_stores.get_settings", lambda: settings)
    monkeypatch.setattr("scripts.expand_catalog_300.get_settings", lambda: settings)

    engine = create_engine(env.scoped_dsn, future=True)
    with Session(engine) as session:
        seeded = _seed_base_commerce_env(session, ns=settings.sales_default_namespace)

    # 1. Run idempotent Hanoi stores setup twice -> conserves exact chain total 31 units (10 + 20 + 1)
    first_setup = run_setup(apply=True, verify_osm=False, namespace_override=settings.sales_default_namespace)
    assert first_setup["ok"] is True
    assert first_setup["pre_total_owned_units"] == 31
    assert first_setup["post_total_owned_units"] == 31
    assert first_setup["stock_conserved_exactly"] is True
    assert len(first_setup["legacy_audit_after"]) == 1
    assert first_setup["legacy_audit_after"][0]["status"] == "ARCHIVED"
    assert len(first_setup["stores_processed"]) == 5

    second_setup = run_setup(apply=True, verify_osm=False, namespace_override=settings.sales_default_namespace)
    assert second_setup["post_total_owned_units"] == 31

    # Assign verified coordinates for the 5 Hanoi stores via Admin geo update & ensure HN01/HN02 have different stock
    with Session(engine) as session:
        hn_coords = {
            "HN01": (20.947500, 105.756800),  # Phố Xốm ~12km from central
            "HN02": (21.012400, 105.799500),  # Trần Duy Hưng
            "HN03": (21.018500, 105.810500),  # Huỳnh Thúc Kháng
            "HN04": (21.031500, 105.799000),  # Cầu Giấy
            "HN05": (20.996000, 105.869000),  # Minh Khai
        }
        locs = {
            l.location_code: l
            for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == settings.sales_default_namespace)).all()
        }
        for code, (lat, lng) in hn_coords.items():
            loc = locs[code]
            loc.latitude = Decimal(f"{lat:.7f}")
            loc.longitude = Decimal(f"{lng:.7f}")
            loc.geo_verification_status = "VERIFIED"
            loc.geo_verification_source = "TEST_VERIFIED_FIXTURE"
            loc.geo_verified_at = datetime.now(timezone.utc)
        # Grant mgr_hn01 scoped access strictly to HN01
        session.add(
            UserLocationMembership(
                user_id=seeded["mgr_hn01_user_id"],
                location_id=locs["HN01"].id,
                source_namespace=settings.sales_default_namespace,
                is_active=True,
            )
        )
        session.commit()

    # Test dest at (20.9700, 105.7550) (Văn Quán, Hà Đông): ~2.5 km from HN01 (nearest yet OOS for SKU-RARE-1) and ~6.6 km from HN02 (fulfillable, +4km over 3km -> 20,000đ)
    dest_lat, dest_lng = 20.9700, 105.7550
    d_hn02 = compute_geodesic_distance_m(21.0124, 105.7995, dest_lat, dest_lng)
    assert d_hn02 > 3000
    expected_extra_km, expected_fee = calculate_delivery_fee_vnd(distance_m=d_hn02, fulfillment_mode="DELIVERY")
    assert expected_fee >= 15000

    with Session(engine) as session:
        # Transfer SKU-RARE-1 (qty=1, initially allocated by run_setup to HN01) -> HN02
        hn01_store_id = [l for l in first_setup["stores_processed"] if l["location_code"] == "HN01"][0]["location_id"]
        hn02_store_id = [l for l in first_setup["stores_processed"] if l["location_code"] == "HN02"][0]["location_id"]
        tr = create_transfer(
            session,
            settings=settings,
            current_user=seeded["admin"],
            payload=CreateTransferRequest(
                source_location_id=hn01_store_id,
                destination_location_id=hn02_store_id,
                lines=[TransferLineInput(product_id=seeded["sku_rare_id"], requested_qty=1)],
            ),
        )
        dispatch_transfer(session, settings=settings, current_user=seeded["admin"], transfer_id=tr.transfer_id, payload=DispatchTransferRequest(idempotency_key="disp-rare-1"))
        receive_transfer(
            session,
            settings=settings,
            current_user=seeded["admin"],
            transfer_id=tr.transfer_id,
            payload=ReceiveTransferRequest(
                idempotency_key="recv-rare-1",
                lines=[TransferReceiptLineInput(product_id=seeded["sku_rare_id"], received_qty=1)],
            ),
        )
        session.commit()

    prev_overrides = app.dependency_overrides.copy()
    current_staff = seeded["admin"]
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_current_user] = lambda: current_staff

    try:
        with TestClient(app) as client:
            # Verify legacy An Bình is completely absent from active storefront list
            stores_res = client.get("/api/v1/storefront/stores")
            assert stores_res.status_code == 200
            store_rows = stores_res.json()
            assert len(store_rows) == 5
            assert {s["location_code"] for s in store_rows} == {"HN01", "HN02", "HN03", "HN04", "HN05"}
            assert all("An Bình" not in s["location_name"] for s in store_rows)
            hn01_pub_id = next(s["location_id"] for s in store_rows if s["location_code"] == "HN01")
            hn02_pub_id = next(s["location_id"] for s in store_rows if s["location_code"] == "HN02")

            # Register two separate customers
            r1 = client.post("/api/v1/storefront/auth/register", json={"email": "khach1@test.vn", "full_name": "Khách Một", "password": "Password@123", "phone": "0911111111"})
            assert r1.status_code == 201, r1.text
            tok1 = r1.json()["access_token"]
            hdr1 = {"Authorization": f"Bearer {tok1}"}

            r2 = client.post("/api/v1/storefront/auth/register", json={"email": "khach2@test.vn", "full_name": "Khách Hai", "password": "Password@123", "phone": "0922222222"})
            assert r2.status_code == 201
            hdr2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}

            # Save verified customer address
            addr_res = client.post(
                "/api/v1/storefront/addresses",
                headers=hdr1,
                json={
                    "label": "Nhà riêng",
                    "recipient_name": "Khách Một",
                    "recipient_phone": "0911111111",
                    "city_name": "Thành phố Hà Nội",
                    "district_name": "Nam Từ Liêm",
                    "street_address": "Tây Mỗ",
                    "normalized_address": "Tây Mỗ, Nam Từ Liêm, Hà Nội",
                    "latitude": dest_lat,
                    "longitude": dest_lng,
                    "vietmap_ref_id": "osm:W:600619943",
                    "geo_verification_status": "VERIFIED",
                    "is_default": True,
                },
            )
            assert addr_res.status_code == 201, addr_res.text
            addr_id = addr_res.json()["address_id"]

            # Put SKU-RARE-1 in cart -> nearest store is HN01 (~6.6km vs HN02 ~7km), yet HN01 lacks SKU-RARE-1 so HN02 is nearest_fulfillable_store_id
            put_cart = client.put("/api/v1/storefront/cart/items", headers=hdr1, json={"product_sku": "SKU-RARE-1", "quantity": 1})
            assert put_cart.status_code == 200
            nearest = client.post(
                "/api/v1/storefront/stores/nearest",
                json={"latitude": dest_lat, "longitude": dest_lng, "cart_items": [{"sku": "SKU-RARE-1", "quantity": 1}]},
            )
            assert nearest.status_code == 200
            nj = nearest.json()
            assert nj["nearest_store_id"] == hn01_pub_id
            assert nj["nearest_fulfillable_store_id"] == hn02_pub_id

            # Switch cart to SKU-MILK-1L (200,000đ, stocked at HN02) and get server quote
            client.delete(f"/api/v1/storefront/cart/items/{put_cart.json()['items'][0]['item_id']}", headers=hdr1)
            client.put("/api/v1/storefront/cart/items", headers=hdr1, json={"product_sku": "SKU-MILK-1L", "quantity": 1})

            q_res = client.post(
                "/api/v1/storefront/checkout/shipping-quote",
                headers=hdr1,
                json={"location_id": hn02_pub_id, "fulfillment_mode": "DELIVERY", "address_id": addr_id},
            )
            assert q_res.status_code == 200, q_res.text
            q_data = q_res.json()
            assert q_data["shipping_fee_vnd"] == expected_fee
            assert q_data["chargeable_extra_km"] == expected_extra_km
            quote_id = q_data["quote_id"]

            # Client attempting to smuggle shipping_fee_vnd / total_payable_vnd / distance_m is REJECTED (extra="forbid")
            tamper = client.post(
                "/api/v1/storefront/checkout/orders",
                headers=hdr1,
                json={
                    "location_id": hn02_pub_id,
                    "fulfillment_mode": "DELIVERY",
                    "address_id": addr_id,
                    "shipping_quote_id": quote_id,
                    "shipping_fee_vnd": 0,
                    "idempotency_key": f"tamper_{secrets.token_hex(4)}",
                },
            )
            assert tamper.status_code == 422

            # Force expire quote in DB & verify checkout rejects expired quote
            with Session(engine) as session:
                q_row = session.scalar(select(CommerceShippingQuote).where(CommerceShippingQuote.public_id == quote_id))
                q_row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=60)
                session.commit()
            expired_try = client.post(
                "/api/v1/storefront/checkout/orders",
                headers=hdr1,
                json={
                    "location_id": hn02_pub_id,
                    "fulfillment_mode": "DELIVERY",
                    "address_id": addr_id,
                    "shipping_quote_id": quote_id,
                    "idempotency_key": f"exp_{secrets.token_hex(4)}",
                },
            )
            assert expired_try.status_code == 409

            # Issue fresh valid quote -> place order -> MB static QR total includes shipping fee ONCE
            q_fresh = client.post(
                "/api/v1/storefront/checkout/shipping-quote",
                headers=hdr1,
                json={"location_id": hn02_pub_id, "fulfillment_mode": "DELIVERY", "address_id": addr_id},
            ).json()
            ord_res = client.post(
                "/api/v1/storefront/checkout/orders",
                headers=hdr1,
                json={
                    "location_id": hn02_pub_id,
                    "fulfillment_mode": "DELIVERY",
                    "address_id": addr_id,
                    "shipping_quote_id": q_fresh["quote_id"],
                    "payment_method": "BANK_TRANSFER_MANUAL",
                    "idempotency_key": f"valid_{secrets.token_hex(6)}",
                },
            )
            assert ord_res.status_code == 201, ord_res.text
            ord_data = ord_res.json()
            assert ord_data["subtotal_vnd"] == 200000
            assert ord_data["shipping_fee_vnd"] == expected_fee
            assert ord_data["total_payable_vnd"] == 200000 + expected_fee
            assert ord_data["shipping_policy_version"] == 1

            btr_res = client.post(f"/api/v1/storefront/orders/{ord_data['order_id']}/bank-transfer", headers=hdr1)
            assert btr_res.status_code == 200
            assert btr_res.json()["expected_amount_vnd"] == 200000 + expected_fee

            # Cross-customer access blocked (cust2 cannot view cust1 order)
            assert client.get(f"/api/v1/storefront/orders/{ord_data['order_id']}", headers=hdr2).status_code in {403, 404}

            # Admin creates shipping policy v2 (higher rate) -> v1 confirmed order MUST remain immutable
            pol_v2 = client.put(
                "/api/v1/commerce/admin/shipping-policy",
                json={
                    "policy_name": "Chính sách v2",
                    "free_radius_m": 2000,
                    "step_distance_m": 1000,
                    "fee_per_step_vnd": 15000,
                    "max_delivery_distance_m": 25000,
                    "quote_ttl_seconds": 900,
                },
            )
            assert pol_v2.status_code == 200 and pol_v2.json()["version_number"] == 2
            re_ord = client.get(f"/api/v1/storefront/orders/{ord_data['order_id']}", headers=hdr1).json()
            assert re_ord["total_payable_vnd"] == 200000 + expected_fee
            assert re_ord["shipping_policy_version"] == 1

            # Branch manager scoped to HN01 CANNOT modify HN02 geo or chain shipping policy
            current_staff = seeded["mgr_hn01"]
            assert client.put(
                f"/api/v1/commerce/admin/stores/{hn02_pub_id}/location-geo",
                json={"address": "Unauthorized edit", "geo_verification_status": "UNVERIFIED"},
            ).status_code == 403
            assert client.put(
                "/api/v1/commerce/admin/shipping-policy",
                json={"policy_name": "Hijack", "free_radius_m": 5000, "step_distance_m": 1000, "fee_per_step_vnd": 0, "max_delivery_distance_m": 25000},
            ).status_code == 403
            # Branch manager only sees HN01 in admin store list
            mgr_stores = client.get("/api/v1/commerce/admin/stores")
            assert mgr_stores.status_code == 200
            assert [s["location_code"] for s in mgr_stores.json()] == ["HN01"]

        # Finally verify reconcile_inventory returns 0 violations!
        with Session(engine) as session:
            rec = run_reconciliation(session, source_namespace=settings.sales_default_namespace)
            assert rec["ok"] is True, json.dumps(rec, indent=2)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev_overrides)


@pytest.mark.postgres_integration
def test_unified_inventory_post_cutover_concurrency_transfers_and_expand_idempotency(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = sales_pg_env
    settings = _configure_test_app_env(env)
    dispose_cached_engines()
    monkeypatch.setattr("app.core.config.get_settings", lambda: settings)
    monkeypatch.setattr("app.db.session.get_settings", lambda: settings)
    monkeypatch.setattr("scripts.setup_hanoi_stores.get_settings", lambda: settings)
    monkeypatch.setattr("scripts.expand_catalog_300.get_settings", lambda: settings)

    engine = create_engine(env.scoped_dsn, future=True)
    with Session(engine) as session:
        seeded = _seed_base_commerce_env(session, ns=settings.sales_default_namespace)
    run_setup(apply=True, verify_osm=False, namespace_override=settings.sales_default_namespace)

    # 1. create_product with initial_stock > 0 post-cutover MUST be blocked with 422 USE_STOCK_DOCUMENT_FOR_INITIAL_STOCK
    with Session(engine) as session:
        with pytest.raises(AppServiceError) as exc_prod:
            create_product(
                session,
                settings=settings,
                current_user=seeded["admin"],
                payload=CreateProductRequest(
                    external_product_id="SKU-BLOCKED-1",
                    product_name="Sản phẩm chặn nhập tay",
                    category="Gia vị",
                    selling_price=Decimal("25000"),
                    initial_stock=10,
                ),
            )
        assert exc_prod.value.status_code == 422
        assert exc_prod.value.error_code == "USE_STOCK_DOCUMENT_FOR_INITIAL_STOCK"

        # 2. Adjustment doc idempotency increases branch + total once
        before_rec = run_reconciliation(session, source_namespace=settings.sales_default_namespace)
        assert before_rec["ok"] is True
        stores_map = {
            l.location_code: l
            for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == settings.sales_default_namespace)).all()
        }
        adj1 = create_adjustment_doc(
            session,
            settings=settings,
            current_user=seeded["admin"],
            payload=CreateAdjustmentDocRequest(
                location_id=stores_map["HN01"].public_id,
                doc_type="DISCREPANCY_ADJUSTMENT",
                reason="Nhập điều chỉnh test",
                idempotency_key="adj-idem-1",
                lines=[AdjustmentDocLineInput(product_id=seeded["sku_a_id"], quantity_delta=5)],
            ),
        )
        adj_replay = create_adjustment_doc(
            session,
            settings=settings,
            current_user=seeded["admin"],
            payload=CreateAdjustmentDocRequest(
                location_id=stores_map["HN01"].public_id,
                doc_type="DISCREPANCY_ADJUSTMENT",
                reason="Nhập điều chỉnh test",
                idempotency_key="adj-idem-1",
                lines=[AdjustmentDocLineInput(product_id=seeded["sku_a_id"], quantity_delta=5)],
            ),
        )
        assert adj1.idempotent_replay is False
        assert adj_replay.idempotent_replay is True

        # 3. Partial StockTransfer preserves exact chain owned stock (on_hand + in_transit)
        tr = create_transfer(
            session,
            settings=settings,
            current_user=seeded["admin"],
            payload=CreateTransferRequest(
                source_location_id=stores_map["HN01"].public_id,
                destination_location_id=stores_map["HN03"].public_id,
                lines=[TransferLineInput(product_id=seeded["sku_a_id"], requested_qty=4)],
            ),
        )
        dispatch_transfer(session, settings=settings, current_user=seeded["admin"], transfer_id=tr.transfer_id, payload=DispatchTransferRequest(idempotency_key="disp-p-1"))
        partial = receive_transfer(
            session,
            settings=settings,
            current_user=seeded["admin"],
            transfer_id=tr.transfer_id,
            payload=ReceiveTransferRequest(
                idempotency_key="recv-p-1",
                lines=[TransferReceiptLineInput(product_id=seeded["sku_a_id"], received_qty=2)],
            ),
        )
        assert partial.status == "PARTIALLY_RECEIVED"
        assert partial.total_in_transit_units == 2
        session.commit()

        rec_after_partial = run_reconciliation(session, source_namespace=settings.sales_default_namespace)
        assert rec_after_partial["ok"] is True

    # 4. Concurrent checkout for SKU-RARE-1 (qty = 1, already allocated by run_setup to HN01)
    with Session(engine) as session:
        stores_map = {
            l.location_code: l
            for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == settings.sales_default_namespace)).all()
        }
        hn01_pub = stores_map["HN01"].public_id

    prev_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            t1 = client.post("/api/v1/storefront/auth/register", json={"email": "race1@test.vn", "full_name": "Race 1", "password": "Password@123", "phone": "0933333331"}).json()["access_token"]
            t2 = client.post("/api/v1/storefront/auth/register", json={"email": "race2@test.vn", "full_name": "Race 2", "password": "Password@123", "phone": "0933333332"}).json()["access_token"]
            for tok in (t1, t2):
                assert client.put("/api/v1/storefront/cart/items", headers={"Authorization": f"Bearer {tok}"}, json={"product_sku": "SKU-RARE-1", "quantity": 1}).status_code == 200

            def _place(tok: str, idx: int) -> int:
                return client.post(
                    "/api/v1/storefront/checkout/orders",
                    headers={"Authorization": f"Bearer {tok}"},
                    json={
                        "location_id": hn01_pub,
                        "fulfillment_mode": "PICKUP_IN_STOCK",
                        "payment_method": "BANK_TRANSFER_MANUAL",
                        "idempotency_key": f"race_ord_{idx}_{secrets.token_hex(3)}",
                    },
                ).status_code

            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(_place, t1, 1)
                f2 = pool.submit(_place, t2, 2)
                statuses = sorted([f1.result(), f2.result()])
            # Strictly one 201 succeeds, one 409/422 fails — zero oversell!
            assert statuses[0] == 201 or statuses[1] == 201
            assert statuses.count(201) == 1
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev_overrides)

    # 5. Subset test of expand_catalog_300 idempotency
    assets_dir = tmp_path / "assets"
    prod_img_dir = assets_dir / "products"
    prod_img_dir.mkdir(parents=True)
    img_path = prod_img_dir / "SKU-NEW-301.webp"
    Image.new("RGB", (800, 800), (200, 230, 210)).save(img_path, format="WEBP")
    raw_b = img_path.read_bytes()
    manifest_data = {
        "schema_version": "1.0",
        "total_items": 1,
        "unique_sha256_count": 1,
        "items": [
            {
                "sku": "SKU-NEW-301",
                "product_name": "Trà xanh túi lọc test 100g",
                "category": "Trà và cà phê",
                "pack_spec": "Hộp 100 g",
                "selling_price_vnd": 35000,
                "image_file": "products/SKU-NEW-301.webp",
                "sha256": hashlib.sha256(raw_b).hexdigest(),
                "source_type": "AI_GENERATED_STUDIO",
                "match_level": "GENERIC_UNBRANDED_SKU_EXACT_PACK",
            }
        ],
    }
    (assets_dir / "manifest.json").write_text(json.dumps(manifest_data), encoding="utf-8")
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(
        json.dumps(
            {
                "items_to_prepare": [
                    {
                        "action": "CREATE_NEW",
                        "category": "Trà và cà phê",
                        "sku": "SKU-NEW-301",
                        "product_name": "Trà xanh túi lọc test 100g",
                        "unit": "hộp",
                        "pack_spec": "Hộp 100 g",
                        "selling_price_vnd": 35000,
                        "cost_price_vnd": 25000,
                        "is_published_online": True,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    res1 = run_expansion(plan_path=plan_file, assets_dir=assets_dir, namespace_override=settings.sales_default_namespace, apply=True, seed_project_opening_stock=True)
    assert res1["ok"] is True and res1["products_created"] == 1 and res1["opening_stock_docs_created"] > 0
    res2 = run_expansion(plan_path=plan_file, assets_dir=assets_dir, namespace_override=settings.sales_default_namespace, apply=True, seed_project_opening_stock=True)
    assert res2["ok"] is True and res2["products_created"] == 0 and res2["opening_stock_docs_created"] == 0

    with Session(engine) as session:
        final_rec = run_reconciliation(session, source_namespace=settings.sales_default_namespace)
        assert final_rec["ok"] is True, json.dumps(final_rec, indent=2)
