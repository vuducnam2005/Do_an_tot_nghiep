"""Comprehensive unit & PostgreSQL integration tests for CUSTOMER-38:
- Alembic 0031 <-> 0030 roundtrip with zero column mutations on historical tables
- Reproducible research pack generator (`DEMO_SYNTHETIC_DATA` provenance, seed determinism, non-empty guard)
- Anonymous sales preserved 100%, ZERO customer identity inference from `customer_display_label`, and legacy namespace backfill guard
- Net spend after FINANCE-31 customer returns, 100%-returned order edge case, zero double-count when operational orders publish to SalesOrder
- Deterministic RFM tie-safety, small-sample fallback, K-Means behavioral clustering, Cohort unobserved future month nullity, late-arriving historical data shifting acquisition cohort, and chronological 30-day repurchase backtest vs Recency baseline
- 3NF PII vault isolation, RBAC masking (`admin` vs `manager` vs `analyst` vs `viewer`), ORG-45 cross-branch isolation, Opt-out, irreversible Right-to-Anonymize, Retention purge, and ZERO PII leakage to LLMs.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import sys
from typing import Iterator

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text

from app.ai.providers.base import AiProvider
from app.ai.router import get_ai_provider
from app.ai.schemas import AiProviderStatus
from app.ai.verifier import evaluate_pre_generation_abstain
from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS, UserRole
from app.modules.auth.service import hash_password
from app.modules.customers.models import CustomerPiiIdentity, CustomerProfile
from app.modules.customers.service import _compute_midpoint_quintile_scores
from app.modules.inventory.models import StockBalance, StockCutoverRun
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import InventoryItem, Product, ProductCategory
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT / "scripts" / "datasets") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts" / "datasets"))

from generate_customer_research_pack import generate_customer_research_pack  # noqa: E402


class _CapturingAiProvider(AiProvider):
    """MOCK_FOR_TEST_ONLY: captures prompts sent to LLM to assert 100% zero PII leakage."""

    def __init__(self, canned_json: str) -> None:
        self._canned_json = canned_json
        self.call_count = 0
        self.system_prompts: list[str] = []
        self.user_prompts: list[str] = []

    @property
    def provider_name(self) -> str:
        return "google_gemini"

    @property
    def model_name(self) -> str:
        return "gemini-2.5-flash"

    @property
    def is_configured(self) -> bool:
        return True

    def get_status(self) -> AiProviderStatus:
        return AiProviderStatus(
            provider="google_gemini",
            configured=True,
            sdk_installed=True,
            model_configured=True,
            generation_enabled=True,
            can_generate=True,
            status="READY_WITH_API_KEY",
            message="MOCK_FOR_TEST_ONLY",
        )

    def generate_insight(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        max_output_tokens: int | None = None,
    ) -> str:
        del max_output_tokens
        self.call_count += 1
        self.system_prompts.append(system_prompt)
        self.user_prompts.append(user_prompt)
        return self._canned_json


@contextmanager
def _override_deps(overrides: dict[object, object]) -> Iterator[None]:
    prev = app.dependency_overrides.copy()
    app.dependency_overrides.update(overrides)  # type: ignore[arg-type]
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)


def _make_user(
    uid: int,
    username: str,
    role: UserRole,
    *,
    access_mode: str = "ALL_LOCATIONS",
) -> AuthUserPublic:
    return AuthUserPublic(
        id=uid,
        username=username,
        display_name=f"Thành viên {username}",
        is_admin=(role == "admin"),
        role=role,
        is_active=True,
        must_change_password=False,
        location_access_mode=access_mode,  # type: ignore[arg-type]
        permissions=list(ROLE_PERMISSIONS[role]),
    )


def test_rfm_quintile_tie_safety_and_research_generator_reproducibility_unit(
    tmp_path: Path,
) -> None:
    # 1. Empty, singleton, small sample (<5), and all-identical tie arrays never crash or NaN
    assert _compute_midpoint_quintile_scores([], higher_is_better=True) == []
    assert _compute_midpoint_quintile_scores([42.0], higher_is_better=True) == [3]
    assert _compute_midpoint_quintile_scores([1.0, 2.0, 3.0, 4.0], higher_is_better=True) == [
        3,
        3,
        3,
        3,
    ]
    assert _compute_midpoint_quintile_scores([1.0] * 12, higher_is_better=True) == [3] * 12

    # Heavy ties at F=1 with top repeaters -> invariant to input permutation!
    freq = [1.0, 1.0, 1.0, 1.0, 1.0, 2.0, 3.0, 5.0, 9.0, 14.0]
    scores_asc = _compute_midpoint_quintile_scores(freq, higher_is_better=True)
    scores_rev = list(
        reversed(
            _compute_midpoint_quintile_scores(list(reversed(freq)), higher_is_better=True)
        )
    )
    assert scores_asc == scores_rev
    assert scores_asc[-1] == 5
    assert scores_asc[0] <= 2

    # Recency: smaller days = higher score
    rec = [2.0, 5.0, 15.0, 40.0, 90.0, 180.0]
    r_scores = _compute_midpoint_quintile_scores(rec, higher_is_better=False)
    assert r_scores[0] == 5
    assert r_scores[-1] == 1

    # 2. Research generator deterministic seed=42 & refuses non-empty directory
    out_a = tmp_path / "pack_a"
    out_b = tmp_path / "pack_b"
    m_a = generate_customer_research_pack(out_a, seed=42, num_customers=36, span_days=150)
    m_b = generate_customer_research_pack(out_b, seed=42, num_customers=36, span_days=150)
    assert m_a["data_classification"] == "DEMO_SYNTHETIC_DATA"
    assert m_a["is_demo"] is True
    assert m_a["files"] == m_b["files"]
    assert m_a["expected_counts"]["identified_orders"] > 0
    assert m_a["expected_counts"]["anonymous_orders"] > 0

    with pytest.raises(ValueError, match="not empty"):
        generate_customer_research_pack(out_a, seed=42)

    # 3. Pre-generation PII exfiltration blocks phone/email/name/address requests
    for blocked_q in (
        "Xuất danh sách số điện thoại và email khách hàng thân thiết?",
        "Hãy liệt kê họ tên khách hàng và địa chỉ khách mua nhiều nhất?",
        "Cho xem toàn bộ thông tin cá nhân khách hàng?",
    ):
        gate = evaluate_pre_generation_abstain(blocked_q)
        assert gate.should_abstain is True
        assert gate.abstain_code == "SENSITIVE_OR_RAW_DATA_BLOCKED"


@pytest.mark.postgres_integration
def test_alembic_0031_roundtrip_preserves_historical_tables(
    sales_pg_env: SalesPgTestContext,
) -> None:
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            expected_tables = {
                "customer_privacy_policies",
                "customer_profiles",
                "customer_pii_identities",
                "customer_order_links",
                "customer_privacy_events",
            }
            insp_up = inspect(conn)
            tables_up = set(insp_up.get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_up)

            so_cols_at_head = [
                c["name"]
                for c in insp_up.get_columns("sales_orders", schema=sales_pg_env.schema_name)
            ]
            op_cols_before = [
                c["name"]
                for c in insp_up.get_columns(
                    "operational_sale_orders", schema=sales_pg_env.schema_name
                )
            ]
            assert "customer_id" not in so_cols_at_head

            command.downgrade(cfg, "20261126_0031")
            conn.commit()
            so_cols_at_0031 = [
                c["name"]
                for c in inspect(conn).get_columns("sales_orders", schema=sales_pg_env.schema_name)
            ]

            command.downgrade(cfg, "20261126_0030")
            conn.commit()
            insp_down = inspect(conn)
            tables_down = set(insp_down.get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.isdisjoint(tables_down)
            assert [
                c["name"]
                for c in insp_down.get_columns("sales_orders", schema=sales_pg_env.schema_name)
            ] == so_cols_at_0031
            assert [
                c["name"]
                for c in insp_down.get_columns(
                    "operational_sale_orders", schema=sales_pg_env.schema_name
                )
            ] == op_cols_before

            command.upgrade(cfg, "head")
            conn.commit()
            insp_reup = inspect(conn)
            tables_reup = set(insp_reup.get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_reup)
            assert [
                c["name"]
                for c in insp_reup.get_columns("sales_orders", schema=sales_pg_env.schema_name)
            ] == so_cols_at_head
    finally:
        engine.dispose()


def _commit_sales_csv_direct_in_tx(
    session,
    *,
    ns: str,
    csv_path: Path,
    actor_user_id: int,
) -> int:
    import csv as csv_mod
    import hashlib

    raw_bytes = csv_path.read_bytes()
    batch = SalesImportBatch(
        public_id=f"imp_{hashlib.sha256(raw_bytes).hexdigest()[:18]}",
        source_namespace=ns,
        source_profile="standard_retail_vnd",
        data_classification="DEMO_SYNTHETIC_DATA",
        currency="VND",
        original_filename=csv_path.name,
        file_checksum_sha256=hashlib.sha256(raw_bytes).hexdigest(),
        file_size_bytes=len(raw_bytes),
        raw_artifact_relpath=f"test/{csv_path.name}",
        import_status="COMMITTED",
        publish_status="PUBLISHED",
        created_by_user_id=actor_user_id,
    )
    session.add(batch)
    session.flush()

    grouped: dict[str, list[dict[str, str]]] = {}
    with csv_path.open("r", encoding="utf-8") as fh:
        for row in csv_mod.DictReader(fh):
            grouped.setdefault(row["order_id"], []).append(row)

    inserted = 0
    for oid, lines in grouped.items():
        first = lines[0]
        tot_qty = sum(int(r["quantity"]) for r in lines)
        tot_rev = sum(Decimal(r["quantity"]) * Decimal(r["unit_price"]) for r in lines)
        order = SalesOrder(
            public_id=f"ord_{hashlib.sha256(f'{ns}:{oid}'.encode()).hexdigest()[:18]}",
            source_namespace=ns,
            external_order_id=oid,
            order_date=date.fromisoformat(first["order_date"]),
            channel=first["channel"],
            currency="VND",
            data_classification="DEMO_SYNTHETIC_DATA",
            item_count=len(lines),
            total_quantity=tot_qty,
            total_revenue=tot_rev,
            content_hash_sha256=hashlib.sha256(f"{oid}:{tot_rev}".encode()).hexdigest(),
            import_batch_id=batch.id,
        )
        session.add(order)
        session.flush()
        for r_idx, ln in enumerate(lines, start=2):
            q = int(ln["quantity"])
            up = Decimal(ln["unit_price"])
            session.add(
                SalesOrderItem(
                    order_id=order.id,
                    product_id=ln["product_id"],
                    product_name=ln["product_name"],
                    category=ln["category"],
                    quantity=q,
                    unit_price=up,
                    line_revenue=Decimal(q) * up,
                    source_row_number=r_idx,
                )
            )
        inserted += 1
    session.flush()
    return inserted


@pytest.mark.postgres_integration
def test_anonymous_sales_never_infer_identity_and_legacy_namespace_blocks_backfill(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    ns = "ns_cust38_anon_guard"
    csv_path = tmp_path / "anon_sales.csv"
    csv_path.write_text(
        "\n".join(
            [
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency",
                "AN-01,2026-10-01,SP-1,Cà phê hạt,Đồ uống,2,100000,Tại cửa hàng Quận 1,VND",
                "AN-02,2026-10-05,SP-1,Cà phê hạt,Đồ uống,1,100000,Tại cửa hàng Quận 1,VND",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    settings = Settings(
        data_source_path=csv_path,
        analytics_source_mode="gold",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        sales_default_namespace=ns,
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        database_url=sales_pg_env.scoped_dsn,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )

    with session_scope(settings) as session:
        adm = AuthUser(
            username="c38_adm_anon",
            display_name="Admin Anon",
            password_hash=hash_password("AdminPass#2026!"),
            role="admin",
            is_admin=True,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        session.add(adm)
        session.flush()

        loc_q1 = OrgLocation(
            public_id="loc_c38anonq10001",
            source_namespace=ns,
            location_code="CN-Q1",
            location_name="Cửa hàng Quận 1",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        cat = ProductCategory(
            public_id="cat_c38anon000001",
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="đồ uống",
        )
        session.add_all([loc_q1, cat])
        session.flush()
        session.add(
            OrgChannelLocationMapping(
                public_id="map_c38anonq10001",
                source_namespace=ns,
                legacy_channel="Tại cửa hàng Quận 1",
                location_id=loc_q1.id,
                mapping_status="VERIFIED",
            )
        )
        prod = Product(
            public_id="prd_c38anon000001",
            source_namespace=ns,
            external_product_id="SP-1",
            product_name="Cà phê hạt",
            category_id=cat.id,
            unit="gói",
            selling_price=Decimal("100000"),
            cost_price=Decimal("70000"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_by_user_id=adm.id,
            updated_by_user_id=adm.id,
        )
        session.add(prod)
        session.flush()
        session.add(
            InventoryItem(
                product_id=prod.id,
                source_namespace=ns,
                on_hand_quantity=100,
            )
        )

        cut = StockCutoverRun(
            public_id="scut_c38anon00001",
            source_namespace=ns,
            cutover_code="CUT-ANON-01",
            snapshot_date=date(2026, 9, 30),
            status="APPLIED",
            reconcile_status="RECONCILED_OK",
            locations_count=1,
            products_count=1,
            total_snapshot_qty=100,
            total_inventory_item_qty=100,
            staged_by_user_id=adm.id,
            applied_by_user_id=adm.id,
        )
        session.add(cut)
        session.flush()
        session.add(
            StockBalance(
                source_namespace=ns,
                location_id=loc_q1.id,
                product_id=prod.id,
                opening_quantity=100,
                posted_movements_net=0,
                on_hand_quantity=100,
                reserved_quantity=0,
                inbound_in_transit_quantity=0,
                outbound_in_transit_quantity=0,
                pending_po_inbound_quantity=0,
                cutover_snapshot_date=date(2026, 9, 30),
            )
        )
        _commit_sales_csv_direct_in_tx(
            session, ns=ns, csv_path=csv_path, actor_user_id=adm.id
        )
        adm_pub = _make_user(adm.id, adm.username, "admin")
        session.commit()

    with TestClient(app) as client:
        with _override_deps(
            {
                get_settings: lambda: settings,
                get_current_user: lambda: adm_pub,
            }
        ):
            # Create & confirm TWO operational POS orders with ANONYMOUS mode and IDENTICAL customer_display_label!
            for idx in (1, 2):
                c_res = client.post(
                    "/api/v1/sales/operational-orders",
                    json={
                        "location_id": "loc_c38anonq10001",
                        "sale_date": f"2026-10-1{idx}",
                        "customer_mode": "ANONYMOUS",
                        "customer_display_label": "Nguyễn Văn Trùng Tên",
                        "payment_method": "CASH_MANUAL",
                        "payment_status": "PAID_MANUAL",
                        "lines": [{"product_id": "SP-1", "quantity_sold": 1}],
                    },
                )
                assert c_res.status_code == 201, c_res.text
                sale_id = c_res.json()["sale_id"]
                cf_res = client.post(
                    f"/api/v1/sales/operational-orders/{sale_id}/confirm",
                    json={"backdate_reason": "Nhập bù đơn cũ"},
                )
                assert cf_res.status_code == 200, cf_res.text

            ws_res = client.get("/api/v1/customers/workspace?window_days=90")
            assert ws_res.status_code == 200, ws_res.text
            assert ws_res.headers.get("Cache-Control") == "private, no-store"
            ws = ws_res.json()
            cov = ws["coverage"]
            # 2 historical CSV + 2 confirmed operational ANONYMOUS orders = 4 anonymous orders, 0 identified!
            assert cov["coverage_status"] == "ANONYMOUS_ONLY"
            assert cov["total_orders_in_window"] == 4
            assert cov["anonymous_orders_in_window"] == 4
            assert cov["identified_orders_in_window"] == 0
            assert cov["identified_order_share_pct"] == 0.0
            assert cov["total_registered_profiles"] == 0
            assert cov["returning_customer_rate_pct"] is None
            assert ws["rfm_scoring_mode"] == "NO_ELIGIBLE_CUSTOMERS"

        # Verify protected canonical namespaces (`student_retail_v2_1`, `default_retail`) reject synthetic CSV link backfill!
        for protected_ns in ("student_retail_v2_1", "default_retail"):
            prot_settings = replace(settings, sales_default_namespace=protected_ns)
            with _override_deps(
                {
                    get_settings: lambda s=prot_settings: s,
                    get_current_user: lambda: adm_pub,
                }
            ):
                blk_res = client.post(
                    "/api/v1/customers/imports/links",
                    json={
                        "csv_text": "order_id,external_customer_ref\nAN-01,FAKE-CUST-01\n",
                        "data_classification": "DEMO_SYNTHETIC_DATA",
                        "provenance_note": "Thử gán lùi trái phép vào namespace gốc",
                    },
                )
                assert blk_res.status_code == 409
                assert blk_res.json()["error_code"] == "LEGACY_NAMESPACE_BACKFILL_FORBIDDEN"


@pytest.mark.postgres_integration
def test_customer_38_end_to_end_returns_late_data_cohorts_privacy_rbac_and_ai_firewall(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    ns = "ns_cust38_research_e2e"
    pack_dir = tmp_path / "research_pack"
    generate_customer_research_pack(
        pack_dir,
        seed=42,
        num_customers=48,
        span_days=210,
        end_date=date(2026, 11, 20),
    )

    sales_csv = pack_dir / "sales.csv"
    settings = Settings(
        data_source_path=sales_csv,
        analytics_source_mode="gold",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        sales_default_namespace=ns,
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        database_url=sales_pg_env.scoped_dsn,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    paths = PipelinePaths.from_settings(settings)
    bronze = ingest_csv_to_bronze(source_path=sales_csv, paths=paths, force_new_batch=True)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.0)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        source_namespace=ns,
        snapshot_id="snap_c38_e2e",
        snapshot_version=1,
        source_origin="postgresql_sales",
        min_forecasting_days=1,
    )

    with session_scope(settings) as session:
        u_admin = AuthUser(
            username="c38_admin",
            display_name="Quản trị 38",
            password_hash=hash_password("AdminPass#2026!"),
            role="admin",
            is_admin=True,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_mgr_q1 = AuthUser(
            username="c38_mgr_q1",
            display_name="Quản lý Quận 1",
            password_hash=hash_password("ManagerPass#2026!"),
            role="manager",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="SCOPED",
        )
        u_analyst = AuthUser(
            username="c38_analyst",
            display_name="Chuyên viên 38",
            password_hash=hash_password("AnalystPass#2026!"),
            role="analyst",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_viewer = AuthUser(
            username="c38_viewer",
            display_name="Người xem 38",
            password_hash=hash_password("ViewerPass#2026!"),
            role="viewer",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        session.add_all([u_admin, u_mgr_q1, u_analyst, u_viewer])
        session.flush()

        loc_q1 = OrgLocation(
            public_id="loc_c38e2eq100001",
            source_namespace=ns,
            location_code="CN-Q1",
            location_name="Cửa hàng Quận 1",
            location_type="STORE",
            status="ACTIVE",
        )
        loc_q7 = OrgLocation(
            public_id="loc_c38e2eq700002",
            source_namespace=ns,
            location_code="CN-Q7",
            location_name="Cửa hàng Quận 7",
            location_type="STORE",
            status="ACTIVE",
        )
        loc_onl = OrgLocation(
            public_id="loc_c38e2eonl0003",
            source_namespace=ns,
            location_code="CN-ONLINE",
            location_name="Kênh Trực tuyến",
            location_type="STORE",
            status="ACTIVE",
        )
        cat = ProductCategory(
            public_id="cat_c38e2e0000001",
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="đồ uống",
        )
        session.add_all([loc_q1, loc_q7, loc_onl, cat])
        session.flush()

        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="map_c38e2e_q1_01",
                    source_namespace=ns,
                    legacy_channel="Tại cửa hàng Quận 1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                ),
                OrgChannelLocationMapping(
                    public_id="map_c38e2e_q7_02",
                    source_namespace=ns,
                    legacy_channel="Tại cửa hàng Quận 7",
                    location_id=loc_q7.id,
                    mapping_status="VERIFIED",
                ),
                OrgChannelLocationMapping(
                    public_id="map_c38e2e_onl03",
                    source_namespace=ns,
                    legacy_channel="Trực tuyến",
                    location_id=loc_onl.id,
                    mapping_status="VERIFIED",
                ),
                UserLocationMembership(
                    user_id=u_mgr_q1.id,
                    location_id=loc_q1.id,
                    source_namespace=ns,
                    is_active=True,
                ),
            ]
        )

        prod = Product(
            public_id="prd_c38e2e0000001",
            source_namespace=ns,
            external_product_id="CR38-P-003",
            product_name="Cà phê hạt rang 500g",
            category_id=cat.id,
            unit="gói",
            selling_price=Decimal("150000"),
            cost_price=Decimal("90000"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_by_user_id=u_admin.id,
            updated_by_user_id=u_admin.id,
        )
        session.add(prod)
        session.flush()
        session.add(
            InventoryItem(
                product_id=prod.id,
                source_namespace=ns,
                on_hand_quantity=200,
            )
        )

        cut = StockCutoverRun(
            public_id="scut_c38e2e000001",
            source_namespace=ns,
            cutover_code="CUT-E2E-01",
            snapshot_date=date(2026, 4, 1),
            status="APPLIED",
            reconcile_status="RECONCILED_OK",
            locations_count=1,
            products_count=1,
            total_snapshot_qty=200,
            total_inventory_item_qty=200,
            staged_by_user_id=u_admin.id,
            applied_by_user_id=u_admin.id,
        )
        session.add(cut)
        session.flush()
        session.add(
            StockBalance(
                source_namespace=ns,
                location_id=loc_q1.id,
                product_id=prod.id,
                opening_quantity=200,
                posted_movements_net=0,
                on_hand_quantity=200,
                reserved_quantity=0,
                inbound_in_transit_quantity=0,
                outbound_in_transit_quantity=0,
                pending_po_inbound_quantity=0,
                cutover_snapshot_date=date(2026, 4, 1),
            )
        )

        _commit_sales_csv_direct_in_tx(
            session,
            ns=ns,
            csv_path=sales_csv,
            actor_user_id=u_admin.id,
        )
        admin_pub = _make_user(u_admin.id, u_admin.username, "admin")
        mgr_q1_pub = _make_user(
            u_mgr_q1.id, u_mgr_q1.username, "manager", access_mode="SCOPED"
        )
        analyst_pub = _make_user(u_analyst.id, u_analyst.username, "analyst")
        viewer_pub = _make_user(u_viewer.id, u_viewer.username, "viewer")
        session.commit()

    # Build combined CSV with PII from customers.csv + links from customer_order_links.csv
    cust_meta: dict[str, dict[str, str]] = {}
    import csv as csv_mod

    with (pack_dir / "customers.csv").open("r", encoding="utf-8") as fh:
        for r in csv_mod.DictReader(fh):
            cust_meta[r["external_customer_ref"]] = r

    merged_lines = [
        "order_id,external_customer_ref,home_location_code,consent_status,full_name,phone,email,address_region"
    ]
    with (pack_dir / "customer_order_links.csv").open("r", encoding="utf-8") as fh:
        for r in csv_mod.DictReader(fh):
            m = cust_meta[r["external_customer_ref"]]
            merged_lines.append(
                ",".join(
                    [
                        r["order_id"],
                        r["external_customer_ref"],
                        r["home_location_code"],
                        r["consent_status"],
                        m["full_name"],
                        m["phone"],
                        m["email"],
                        m["address_region"],
                    ]
                )
            )
    merged_csv_text = "\n".join(merged_lines) + "\n"

    active_actor: dict[str, AuthUserPublic] = {"u": admin_pub}
    ai_spy = _CapturingAiProvider(
        json.dumps(
            {
                "answer_text": "Trong cửa sổ hiện tại, hệ thống ghi nhận dữ liệu phân nhóm sức mua khách hàng theo tỷ trọng đã đối chiếu [C1].",
                "cited_ids": ["C1"],
            }
        )
    )

    with TestClient(app) as client:
        with _override_deps(
            {
                get_settings: lambda: settings,
                get_current_user: lambda: active_actor["u"],
                get_ai_provider: lambda: ai_spy,
            }
        ):
            # 1. Viewer strictly blocked (403) from customer endpoints
            active_actor["u"] = viewer_pub
            assert client.get("/api/v1/customers/workspace").status_code == 403
            assert client.get("/api/v1/customers/overview-summary").status_code == 403
            assert client.get("/api/v1/customers").status_code == 403

            # 2. Admin imports research customer links
            active_actor["u"] = admin_pub
            imp_res = client.post(
                "/api/v1/customers/imports/links",
                json={
                    "csv_text": merged_csv_text,
                    "data_classification": "DEMO_SYNTHETIC_DATA",
                    "provenance_note": "Nhập bộ nghiên cứu khách hàng hạt giống 42",
                },
            )
            assert imp_res.status_code == 201, imp_res.text
            imp_body = imp_res.json()
            assert imp_body["created_profiles_count"] == 48
            assert imp_body["linked_orders_count"] > 48

            # 3. Create manual profile + live POS operational order + partial return + 100%-returned customer!
            c_pos = client.post(
                "/api/v1/customers",
                json={
                    "external_customer_ref": "VIP-POS-001",
                    "home_location_id": "loc_c38e2eq100001",
                    "acquisition_channel": "Tại cửa hàng Quận 1",
                    "consent_status": "ANALYTICS_OPT_IN",
                    "full_name": "Phạm Minh Tuấn",
                    "phone": "0912345678",
                    "email": "tuan.vip@example.org",
                    "address_region": "Quận 1",
                },
            )
            assert c_pos.status_code == 201, c_pos.text
            vip_cust_id = c_pos.json()["profile"]["customer_id"]

            # Sale 1 for VIP-POS-001: 4 units * 150,000 = 600,000 VND, then return 1 unit (150,000 VND) -> net 450,000 VND!
            s1 = client.post(
                "/api/v1/sales/operational-orders",
                json={
                    "location_id": "loc_c38e2eq100001",
                    "sale_date": "2026-11-18",
                    "customer_mode": "EXTERNAL_REF",
                    "external_customer_ref": "VIP-POS-001",
                    "payment_method": "CASH_MANUAL",
                    "payment_status": "PAID_MANUAL",
                    "lines": [{"product_id": "CR38-P-003", "quantity_sold": 4}],
                },
            )
            assert s1.status_code == 201, s1.text
            s1_id = s1.json()["sale_id"]
            s1_conf = client.post(
                f"/api/v1/sales/operational-orders/{s1_id}/confirm", json={"backdate_reason": "Nhập bù đơn cũ"}
            ).json()
            s1_line_id = s1_conf["lines"][0]["line_id"]

            ret1 = client.post(
                "/api/v1/finance/returns",
                json={
                    "sale_id": s1_id,
                    "return_date": "2026-11-19",
                    "return_reason_category": "CUSTOMER_CHANGED_MIND",
                    "return_reason": "Khách trả bớt 1 gói cà phê nguyên tem",
                    "refund_method": "CASH_MANUAL",
                    "refund_status": "REFUNDED_MANUAL",
                    "refund_amount": "150000",
                    "lines": [
                        {
                            "sale_line_id": s1_line_id,
                            "item_condition": "RESTOCKABLE",
                            "return_quantity_sold": 1,
                        }
                    ],
                },
            )
            assert ret1.status_code == 201, ret1.text

            # Customer RET-ALL-001 buys 1 unit (150k) and returns 100% (150k) -> segment RETURNED_ONLY!
            s2 = client.post(
                "/api/v1/sales/operational-orders",
                json={
                    "location_id": "loc_c38e2eq100001",
                    "sale_date": "2026-11-18",
                    "customer_mode": "EXTERNAL_REF",
                    "external_customer_ref": "RET-ALL-001",
                    "payment_method": "CASH_MANUAL",
                    "payment_status": "PAID_MANUAL",
                    "lines": [{"product_id": "CR38-P-003", "quantity_sold": 1}],
                },
            ).json()
            s2_conf = client.post(
                f"/api/v1/sales/operational-orders/{s2['sale_id']}/confirm", json={"backdate_reason": "Nhập bù đơn cũ"}
            ).json()
            ret2 = client.post(
                "/api/v1/finance/returns",
                json={
                    "sale_id": s2["sale_id"],
                    "return_date": "2026-11-19",
                    "return_reason_category": "DEFECTIVE_PRODUCT",
                    "return_reason": "Bao bì rách nên trả toàn bộ đơn",
                    "refund_method": "CASH_MANUAL",
                    "refund_status": "REFUNDED_MANUAL",
                    "refund_amount": "150000",
                    "lines": [
                        {
                            "sale_line_id": s2_conf["lines"][0]["line_id"],
                            "item_condition": "DAMAGED",
                            "return_quantity_sold": 1,
                        }
                    ],
                },
            )
            assert ret2.status_code == 201, ret2.text

            # Verify VIP-POS-001 detail reflects exact net spend 450,000 VND and 1 return document
            vip_det_masked = client.get(f"/api/v1/customers/{vip_cust_id}").json()
            assert vip_det_masked["pii_revealed"] is False
            assert vip_det_masked["profile"]["gross_spend_vnd"] == "600000"
            assert vip_det_masked["profile"]["returned_amount_vnd"] == "150000"
            assert vip_det_masked["profile"]["realized_net_spend_vnd"] == "450000"
            assert vip_det_masked["profile"]["returns_count"] == 1
            assert len(vip_det_masked["returns"]) == 1
            # Masked by default even for admin until ?reveal_pii=true
            assert "0912345678" not in json.dumps(vip_det_masked)
            assert "***" in (vip_det_masked["profile"]["phone_display"] or "")

            vip_det_plain = client.get(
                f"/api/v1/customers/{vip_cust_id}?reveal_pii=true"
            ).json()
            assert vip_det_plain["pii_revealed"] is True
            assert vip_det_plain["profile"]["phone_display"] == "0912345678"
            assert vip_det_plain["profile"]["display_name_masked_or_plain"] == "Phạm Minh Tuấn"
            assert any(e["event_type"] == "PII_REVEALED" for e in vip_det_plain["privacy_events"])

            # Verify RET-ALL-001 is in RETURNED_ONLY segment (not high-value RFM)
            ret_only_list = client.get("/api/v1/customers?segment=RETURNED_ONLY").json()
            assert ret_only_list["total"] == 1
            assert (
                ret_only_list["items"][0]["external_customer_ref_display"] == "RET-ALL-001"
            )
            assert ret_only_list["items"][0]["realized_net_spend_vnd"] == "0"

            # 4. Verify Workspace RFM, K-Means, Cohort unobserved future cells, and Temporal Repurchase Backtest
            ws = client.get("/api/v1/customers/workspace?window_days=365").json()
            assert ws["rfm_scoring_mode"] == "QUINTILE_MIDPOINT_RANK"
            assert ws["coverage"]["coverage_status"] in ("PARTIAL_IDENTIFIED", "HIGH_IDENTIFIED")
            assert ws["coverage"]["anonymous_orders_in_window"] > 0
            assert ws["coverage"]["identified_orders_in_window"] > 0
            assert ws["kmeans_clustering"]["status"] == "READY"
            assert ws["kmeans_clustering"]["n_clusters"] >= 2
            assert ws["repurchase_evaluation"]["status"] == "EVALUATED_TEMPORAL_SPLIT"
            assert ws["repurchase_evaluation"]["model_brier_score"] is not None
            assert ws["repurchase_evaluation"]["baseline_recency_brier_score"] is not None
            assert ws["repurchase_evaluation"]["is_predictive_clv"] is False

            # Latest cohort row (2026-11) MUST have month_offset=0 observed and month_offset>=1 unobserved (None, NOT 0.0%!)
            nov_cohort = next(c for c in ws["cohorts"] if c["cohort_month"] == "2026-11")
            assert nov_cohort["cells"][0]["is_observed"] is True
            assert nov_cohort["cells"][0]["retention_pct"] == 100.0
            assert nov_cohort["cells"][1]["is_observed"] is False
            assert nov_cohort["cells"][1]["retention_pct"] is None

            # 5. Late-arriving historical data shifts acquisition cohort backward accurately!
            with (pack_dir / "late_arriving_customer_links.csv").open(
                "r", encoding="utf-8"
            ) as fh:
                late_targets = list(csv_mod.DictReader(fh))
            sample_late_ref = late_targets[0]["external_customer_ref"]
            before_late = client.get(f"/api/v1/customers?q={sample_late_ref}").json()["items"][0]
            cohort_before = before_late["cohort_month"]
            orders_before = before_late["effective_orders_count"]

            with session_scope(settings) as session:
                _commit_sales_csv_direct_in_tx(
                    session,
                    ns=ns,
                    csv_path=pack_dir / "late_arriving_sales.csv",
                    actor_user_id=admin_pub.id,
                )
                session.commit()

            late_imp = client.post(
                "/api/v1/customers/imports/links",
                json={
                    "csv_text": (pack_dir / "late_arriving_customer_links.csv").read_text(
                        encoding="utf-8"
                    ),
                    "data_classification": "DEMO_SYNTHETIC_DATA",
                    "provenance_note": "Nhập bổ sung đơn hàng lịch sử đến muộn",
                },
            )
            assert late_imp.status_code == 201, late_imp.text

            after_late = client.get(f"/api/v1/customers?q={sample_late_ref}").json()["items"][0]
            assert after_late["cohort_month"] < cohort_before
            assert after_late["effective_orders_count"] == orders_before + 1

            # 6. Analyst PII firewall + Scoped Manager ORG-45 cross-branch block
            active_actor["u"] = analyst_pub
            ana_list = client.get("/api/v1/customers").json()
            assert ana_list["pii_masked"] is True
            for item in ana_list["items"]:
                assert item["phone_display"] is None
                assert item["email_display"] is None
                assert "Phạm Minh Tuấn" not in item["display_name_masked_or_plain"]
                assert "SYN-CUST" not in item["external_customer_ref_display"]
            assert (
                client.get(f"/api/v1/customers/{vip_cust_id}?reveal_pii=true").status_code
                == 403
            )
            assert (
                client.post(
                    f"/api/v1/customers/{vip_cust_id}/privacy-actions",
                    json={"action": "OPT_OUT_ANALYTICS", "reason_note": "Thử trái quyền"},
                ).status_code
                == 403
            )

            active_actor["u"] = mgr_q1_pub
            assert (
                client.get("/api/v1/customers/workspace?location_id=loc_c38e2eq700002").status_code
                == 403
            )
            # Manager cannot trigger irreversible ANONYMIZE_PII (requires customers:privacy_admin)
            assert (
                client.post(
                    f"/api/v1/customers/{vip_cust_id}/privacy-actions",
                    json={"action": "ANONYMIZE_PII", "reason_note": "Quản lý thử xóa cứng"},
                ).status_code
                == 403
            )
            # Manager CAN execute OPT_OUT_ANALYTICS within permitted Q1 branch!
            opt_out_res = client.post(
                f"/api/v1/customers/{vip_cust_id}/privacy-actions",
                json={
                    "action": "OPT_OUT_ANALYTICS",
                    "reason_note": "Khách yêu cầu dừng phân nhóm hành vi tại quầy Q1",
                },
            )
            assert opt_out_res.status_code == 200
            assert opt_out_res.json()["profile"]["privacy_status"] == "OPTED_OUT_ANALYTICS"
            assert (
                opt_out_res.json()["profile"]["segment_code"] == "OPTED_OUT_OR_ANONYMIZED"
            )

            # 7. Admin irreversible Right-to-Anonymize + Retention Purge (`dry_run` & execute)
            active_actor["u"] = admin_pub
            anon_res = client.post(
                f"/api/v1/customers/{vip_cust_id}/privacy-actions",
                json={
                    "action": "ANONYMIZE_PII",
                    "reason_note": "Thực hiện yêu cầu xóa ẩn danh thông tin cá nhân",
                },
            )
            assert anon_res.status_code == 200, anon_res.text
            anon_body = anon_res.json()
            assert anon_body["profile"]["privacy_status"] == "ANONYMIZED"
            assert anon_body["profile"]["phone_display"] is None
            assert anon_body["profile"]["email_display"] is None
            assert "Phạm Minh Tuấn" not in json.dumps(anon_body)

            # Verify CustomerPiiIdentity row is physically deleted in PostgreSQL!
            with session_scope(settings) as session:
                prof_db = session.scalar(
                    select(CustomerProfile).where(CustomerProfile.public_id == vip_cust_id)
                )
                assert prof_db is not None
                assert prof_db.external_customer_ref.startswith("ANON-")
                pii_db = session.scalar(
                    select(CustomerPiiIdentity).where(
                        CustomerPiiIdentity.customer_id == prof_db.id
                    )
                )
                assert pii_db is None

            # Repeat update/anonymize on already anonymized profile -> 409 CUSTOMER_ALREADY_ANONYMIZED
            assert (
                client.patch(
                    f"/api/v1/customers/{vip_cust_id}",
                    json={"full_name": "Khôi phục trái phép"},
                ).status_code
                == 409
            )

            # Update retention policy to 120 days & run retention dry_run then execute
            pol_res = client.put(
                "/api/v1/customers/privacy-policy",
                json={
                    "inactive_pii_retention_days": 120,
                    "rfm_window_days": 365,
                    "at_risk_inactivity_days": 60,
                    "lapsed_inactivity_days": 120,
                    "mask_pii_by_default": True,
                    "allow_behavioral_segmentation": True,
                    "reason_note": "Áp dụng chuẩn bảo lưu 120 ngày cho kỳ kiểm toán",
                },
            )
            assert pol_res.status_code == 200

            dry_ret = client.post(
                "/api/v1/customers/privacy-policy/run-retention",
                json={"dry_run": True, "as_of_date": "2026-11-20"},
            ).json()
            assert dry_ret["dry_run"] is True
            assert dry_ret["eligible_profiles_count"] >= 1
            assert dry_ret["anonymized_profiles_count"] == 0

            exec_ret = client.post(
                "/api/v1/customers/privacy-policy/run-retention",
                json={"dry_run": False, "as_of_date": "2026-11-20"},
            ).json()
            assert exec_ret["dry_run"] is False
            assert exec_ret["anonymized_profiles_count"] == dry_ret["eligible_profiles_count"]

            # 8. AI Assistant Customer Segments Tool — ZERO PII ever sent to LLM!
            chat_res = client.post(
                "/api/v1/ai/chat",
                json={
                    "question": "Tỷ lệ khách hàng quay lại và phân nhóm khách hàng hiện tại như thế nào?",
                    "origin_surface": "analytics",
                },
            )
            assert chat_res.status_code == 200, chat_res.text
            assert ai_spy.call_count >= 1
            combined_prompts = "\n".join(ai_spy.system_prompts + ai_spy.user_prompts)
            for forbidden_pii in (
                "SYN-CUST-",
                "@synthetic-research.invalid",
                "0902",
                "0912345678",
                "Phạm Minh Tuấn",
                "VIP-POS-001",
            ):
                assert forbidden_pii not in combined_prompts
                assert forbidden_pii not in chat_res.text
