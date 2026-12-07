from __future__ import annotations

import csv
from dataclasses import replace
import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy import pool

from app.core.config import REPO_ROOT
from app.core.errors import SalesImportConflictError
from app.modules.analytics.repository import resolve_analytics_repository
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.products.models import InventoryLocationStock
from app.modules.products.schemas import (
    InventoryImportPreviewRequest,
    ProductImportPreviewRequest,
)
from app.modules.products.service import (
    commit_inventory_import_preview,
    commit_product_import_preview,
    create_inventory_import_preview,
    create_product_import_preview,
)
from app.modules.recommendations.repository import load_inventory_decision_context
from app.modules.recommendations.service import build_recommendations_overview
from app.modules.sales.models import SalesOrder
from app.modules.sales.schemas import SalesImportPreviewRequest
from app.modules.sales.service import create_import_preview, enqueue_import_commit
from app.modules.sales.worker import SalesImportWorker
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _create_user_in_schema,
    sales_pg_env,  # noqa: F401
)


@pytest.fixture(scope="module")
def v21_pack_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    existing = REPO_ROOT / "data" / "sources" / "retail_student_pack_v2_1"
    if existing.is_dir() and (existing / "manifest.json").is_file():
        return existing
    import importlib.util

    gen_path = REPO_ROOT / "scripts" / "datasets" / "generate_student_retail.py"
    spec = importlib.util.spec_from_file_location("generate_student_retail", gen_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = tmp_path_factory.mktemp("v21_pack") / "retail_student_pack_v2_1"
    mod.run(out, 42)
    return out


def test_v21_pack_pricing_and_monthly_coverage(v21_pack_dir: Path) -> None:
    with (v21_pack_dir / "products_master.csv").open("r", encoding="utf-8-sig", newline="") as f:
        prices = {r["product_name"]: int(r["selling_price"]) for r in csv.DictReader(f)}

    # Pack-size monotonicity & unit-price bulk discount
    assert prices["Nước tinh khiết 1.5l"] > prices["Nước tinh khiết 500ml"]
    assert prices["Nước tinh khiết 1.5l"] / 3.0 < prices["Nước tinh khiết 500ml"]
    assert prices["Sữa tươi hộp 1l"] > prices["Sữa tươi hộp 180ml"]
    assert prices["Sữa tươi hộp 1l"] / (1000.0 / 180.0) < prices["Sữa tươi hộp 180ml"]
    assert prices["Gạo thơm túi 5kg"] > prices["Gạo thơm túi 1kg"]
    assert prices["Gạo thơm túi 5kg"] / 5.0 < prices["Gạo thơm túi 1kg"]
    assert prices["Mì lốc 5 gói"] > prices["Mì ăn liền gói 75g"]
    assert prices["Mì lốc 5 gói"] / 5.0 < prices["Mì ăn liền gói 75g"]

    profile = json.loads((v21_pack_dir / "dataset_profile.json").read_text(encoding="utf-8"))
    cov = profile["monthly_coverage"]
    assert cov["2024-11"]["observed_days"] == 7 and cov["2024-11"]["is_complete"] is False
    assert cov["2026-11"]["observed_days"] == 23 and cov["2026-11"]["is_complete"] is False
    assert set(profile["month_over_month_excluded_partial_months"]) == {"2024-11", "2026-11"}
    assert profile["month_over_month_revenue_growth_percent"]["max"] < 50.0


@pytest.mark.postgres_integration
def test_v21_duplicate_mixed_conflict_and_inventory_alert_scenarios_isolated_db(
    sales_pg_env: SalesPgTestContext,
    v21_pack_dir: Path,
) -> None:
    admin_id = _create_user_in_schema(
        sales_pg_env.scoped_dsn,
        username="v21_iso_admin",
        display_name="V21 Iso Admin",
        password="V21IsoAdminPass#2026!",
        is_admin=True,
    )

    # 1. Test canonical part 1 + duplicate + mixed_conflict_atomic in namespace v21_canon
    s_canon = replace(
        sales_pg_env.settings,
        sales_default_namespace="v21_canon",
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        analytics_source_mode="gold",
        lakehouse_dir=sales_pg_env.settings.lakehouse_dir / "v21_canon",
        metadata_dir=sales_pg_env.settings.metadata_dir / "v21_canon",
        quality_dir=sales_pg_env.settings.quality_dir / "v21_canon",
    )
    # 2. Test isolated inventory alert scenario in namespace v21_scen
    s_scen = replace(
        sales_pg_env.settings,
        sales_default_namespace="v21_scen",
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        analytics_source_mode="gold",
        lakehouse_dir=sales_pg_env.settings.lakehouse_dir / "v21_scen",
        metadata_dir=sales_pg_env.settings.metadata_dir / "v21_scen",
        quality_dir=sales_pg_env.settings.quality_dir / "v21_scen",
    )

    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            admin_row = session.scalar(select(AuthUser).where(AuthUser.id == admin_id))
            assert admin_row is not None
            actor = AuthUserPublic.model_validate(admin_row)

            # Import part 1 of v2.1 canonical into v21_canon
            p_prev = create_product_import_preview(
                session,
                settings=s_canon,
                current_user=actor,
                payload=ProductImportPreviewRequest(
                    filename="products_master.csv",
                    csv_text=(v21_pack_dir / "products_master.csv").read_bytes().decode("utf-8"),
                    source_confirmed=True,
                ),
            )
            assert p_prev.can_commit
            commit_product_import_preview(session, settings=s_canon, current_user=actor, import_id=p_prev.import_id)

            i_prev = create_inventory_import_preview(
                session,
                settings=s_canon,
                current_user=actor,
                payload=InventoryImportPreviewRequest(
                    filename="inventory_snapshot.csv",
                    csv_text=(v21_pack_dir / "inventory_snapshot.csv").read_bytes().decode("utf-8"),
                    source_confirmed=True,
                ),
            )
            assert i_prev.can_commit
            commit_inventory_import_preview(session, settings=s_canon, current_user=actor, import_id=i_prev.import_id)

            part1_prev = create_import_preview(
                session,
                settings=s_canon,
                current_user=actor,
                payload=SalesImportPreviewRequest(
                    filename="sales_part_001.csv",
                    csv_text=(v21_pack_dir / "sales" / "sales_part_001.csv").read_bytes().decode("utf-8"),
                    source_confirmed=True,
                ),
            )
            enqueue_import_commit(session, settings=s_canon, current_user=actor, import_public_id=part1_prev.import_id)

        worker_canon = SalesImportWorker(lambda: s_canon, worker_id="w_v21_canon")
        assert worker_canon.run_once(s_canon) is True

        with Session(engine) as session:
            base_orders = session.scalars(select(SalesOrder).where(SalesOrder.source_namespace == "v21_canon")).all()
            base_rev = sum(int(o.total_revenue) for o in base_orders)
            assert len(base_orders) == part1_prev.total_orders_in_file

            # Duplicate fixture: 30 duplicate orders skipped, revenue unchanged
            dup_prev = create_import_preview(
                session,
                settings=s_canon,
                current_user=actor,
                payload=SalesImportPreviewRequest(
                    filename="sales_duplicate.csv",
                    csv_text=(v21_pack_dir / "qa_fixtures" / "sales_duplicate.csv").read_bytes().decode("utf-8"),
                    source_confirmed=True,
                ),
            )
            assert dup_prev.import_status == "PREVIEW_VALID"
            assert dup_prev.duplicate_orders_count == 30
            assert dup_prev.new_orders_count == 0
            enqueue_import_commit(session, settings=s_canon, current_user=actor, import_public_id=dup_prev.import_id)

        assert worker_canon.run_once(s_canon) is True
        with Session(engine) as session:
            after_dup = session.scalars(select(SalesOrder).where(SalesOrder.source_namespace == "v21_canon")).all()
            assert len(after_dup) == len(base_orders)
            assert sum(int(o.total_revenue) for o in after_dup) == base_rev

            # Mixed conflict atomic fixture: rejected, 0 partial rows saved (even the 2 valid new orders!)
            mix_prev = create_import_preview(
                session,
                settings=s_canon,
                current_user=actor,
                payload=SalesImportPreviewRequest(
                    filename="mixed_conflict_atomic.csv",
                    csv_text=(v21_pack_dir / "qa_fixtures" / "mixed_conflict_atomic.csv").read_bytes().decode("utf-8"),
                    source_confirmed=True,
                ),
            )
            assert mix_prev.import_status == "PREVIEW_INVALID"
            assert mix_prev.conflict_orders_count == 1
            assert mix_prev.new_orders_count == 2
            with pytest.raises(SalesImportConflictError):
                enqueue_import_commit(session, settings=s_canon, current_user=actor, import_public_id=mix_prev.import_id)

            after_mix = session.scalars(select(SalesOrder).where(SalesOrder.source_namespace == "v21_canon")).all()
            assert len(after_mix) == len(base_orders)

            # Import isolated inventory_alerts scenario into v21_scen
            scen_dir = v21_pack_dir / "scenarios" / "inventory_alerts"
            sp_prev = create_product_import_preview(
                session,
                settings=s_scen,
                current_user=actor,
                payload=ProductImportPreviewRequest(
                    filename="products_master.csv",
                    csv_text=(scen_dir / "products_master.csv").read_bytes().decode("utf-8"),
                    source_confirmed=True,
                ),
            )
            commit_product_import_preview(session, settings=s_scen, current_user=actor, import_id=sp_prev.import_id)

            si_prev = create_inventory_import_preview(
                session,
                settings=s_scen,
                current_user=actor,
                payload=InventoryImportPreviewRequest(
                    filename="inventory_snapshot.csv",
                    csv_text=(scen_dir / "inventory_snapshot.csv").read_bytes().decode("utf-8"),
                    source_confirmed=True,
                ),
            )
            commit_inventory_import_preview(session, settings=s_scen, current_user=actor, import_id=si_prev.import_id)

            ss_prev = create_import_preview(
                session,
                settings=s_scen,
                current_user=actor,
                payload=SalesImportPreviewRequest(
                    filename="sales_scenario.csv",
                    csv_text=(scen_dir / "sales_scenario.csv").read_bytes().decode("utf-8"),
                    source_confirmed=True,
                ),
            )
            enqueue_import_commit(session, settings=s_scen, current_user=actor, import_public_id=ss_prev.import_id)

        worker_scen = SalesImportWorker(lambda: s_scen, worker_id="w_v21_scen")
        assert worker_scen.run_once(s_scen) is True

        with Session(engine) as session:
            inv_ctx = load_inventory_decision_context(session, source_namespace="v21_scen")
            repo = resolve_analytics_repository(s_scen)
            overview = build_recommendations_overview(
                repo,
                window_days=30,
                inventory_ctx=inv_ctx,
                settings=s_scen,
            )
            by_pid = {a.product_id: a for a in overview.product_alerts}
            assert by_pid["SCEN-INV-001"].alert_type == "OUT_OF_STOCK_WITH_DEMAND"
            assert by_pid["SCEN-INV-001"].on_hand_quantity == 0
            assert by_pid["SCEN-INV-002"].alert_type == "SLOW_MOVING_HIGH_STOCK"
            assert by_pid["SCEN-INV-002"].on_hand_quantity == 80
            assert by_pid["SCEN-INV-004"].alert_type == "MISSING_PRODUCT_DATA"
            assert by_pid["SCEN-INV-005"].alert_type == "HEALTHY"
            assert by_pid["SCEN-INV-003"].on_hand_quantity == 28

            # Verify SCEN-INV-003 has 0 at Cửa hàng An Bình while positive at chain
            loc_rows = session.execute(
                select(InventoryLocationStock.location, InventoryLocationStock.quantity_on_hand)
                .where(InventoryLocationStock.source_namespace == "v21_scen")
            ).all()
            assert any(loc == "Cửa hàng An Bình" and qty == 0 for loc, qty in loc_rows)
            # Verify canonical namespace never got touched by scenario namespace
            assert session.scalar(
                select(SalesOrder).where(
                    SalesOrder.source_namespace == "v21_canon",
                    SalesOrder.external_order_id.like("SCEN-%"),
                )
            ) is None
    finally:
        engine.dispose()
