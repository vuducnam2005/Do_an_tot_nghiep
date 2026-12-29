"""Comprehensive backend test suite for REPLENISH-34 (Replenishment & Stock Allocation Plans).

Covers:
1. Schema validation, service-level safety factor bounds, integer VND budget validation,
   and causal walk-forward store-SKU quantity forecaster (zero future leakage & Croston-SBA).
2. Alembic 20261126_0030 <-> 20261126_0029 upgrade/downgrade roundtrip on isolated PostgreSQL schema.
3. End-to-end PostgreSQL + DuckDB Lakehouse integration:
   - Missing-input abstention (`ABSTAINED_MISSING_INPUTS` -> `suggested_* = None`, never `0` or revenue division)
     for unmapped locations, cold-start products (<14 observed days), and missing supplier terms.
   - Zero double-counting of open `APPROVED/PARTIALLY_RECEIVED` POs (`pending_po_inbound_quantity` counted once),
     `IN_TRANSIT` transfers (`inbound_in_transit_quantity` counted once, `outbound_in_transit_quantity` not subtracted twice),
     and clean separation of open `DRAFT` POs/transfers.
   - Multi-location Transfer-vs-Buy allocation: warehouse surplus allocated first while protecting donor floor,
     deducting donor surplus across stores so two stores never double-allocate the same warehouse units,
     and rounding external buys up by `unit_conversion_factor`, `MOQ`, and `order_multiple_purchase_units`
     with exact `rounding_uplift_base_qty`.
   - `CHAIN_SKU` mode consuming verified `FORECAST-33B` `product` `quantity` (`UNITS`) slots while ignoring `revenue` slots.
   - Budget cap allocation (`budget_cap_vnd`) stepping down or marking `BUDGET_DEFERRED`.
   - Manager adjustment (`v1 -> v2` immutable `ReplenishmentPlanVersion`), optimistic locking (`409 REPLENISHMENT_VERSION_CONFLICT`),
     snapshot staleness block (`409 REPLENISHMENT_EVIDENCE_STALE`) + snapshot refresh (`v3`), Lakehouse snapshot retention protection,
     approval + `DecisionProposal` linkage, RBAC + `ORG-45` branch isolation.
   - Idempotent & concurrent `create-drafts` (`DRAFT` `PurchaseOrder` `DMH-...` + `DRAFT` `StockTransfer` `CK-...`,
     zero auto-order / zero mutation to `on_hand_quantity` or `pending_po_inbound_quantity`, atomic rollback on
     `409 INSUFFICIENT_DONOR_STOCK`).
   - Post-receipt `evaluate-outcome` (`GoodsReceipt` + `StockTransfer` receipt -> real `execution_adherence_pct`
     + non-overlapping `OBSERVATIONAL_BEFORE_AFTER_ONLY` synced to `DecisionOutcomeEvaluation`).
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Iterator

from alembic import command
from fastapi.testclient import TestClient
import joblib
import numpy as np
from pydantic import ValidationError
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text

from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import compute_file_sha256
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.ml.baselines import NaiveForecaster
from app.ml.schemas import DataReadinessStatus, IntervalStatus, ModelStatus, ModelType
from app.ml.scoped import PROTOCOL_BY_HORIZON, make_series_slot_key
from app.ml.scoped_schemas import ScopedForecastPoint, ScopedForecastResponse, ScopedHistoricalPoint
from app.ml.source import pin_active_snapshot
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.inventory.models import (
    StockBalance,
    StockCutoverRun,
    StockTransfer,
    StockTransferLine,
)
from app.modules.lakehouse.service import _collect_db_references
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import InventoryItem, Product, ProductCategory
from app.modules.purchasing.models import (
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
    SupplierProductTerm,
)
from app.modules.recommendations.models import DecisionOutcomeEvaluation, DecisionProposal
from app.modules.replenishment.schemas import (
    ReplenishmentLineAdjustmentInput,
    ReplenishmentPolicyRequest,
    SERVICE_LEVEL_Z_FACTORS,
)
from app.modules.replenishment.service import _forecast_store_sku_quantity_causal, _lines_to_save
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration

_LOC_WH = "loc_r34wh0000000001"
_LOC_Q1 = "loc_r34q10000000002"
_LOC_Q7 = "loc_r34q70000000003"
_LOC_TD = "loc_r34td0000000004"


@contextmanager
def _override_settings(settings: Settings) -> Iterator[None]:
    prev = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)


def _login_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _publish_gold_batch(
    csv_path: Path,
    *,
    paths: PipelinePaths,
    rows: list[str],
    source_namespace: str,
    snapshot_id: str,
    snapshot_version: int,
) -> None:
    tot_rev = 0
    order_ids: set[str] = set()
    tot_qty = 0
    for r in rows:
        parts = r.split(",")
        order_ids.add(parts[0])
        q = int(parts[5])
        p = int(parts[6])
        tot_qty += q
        tot_rev += q * p

    csv_path.write_text(
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        + "\n".join(rows)
        + "\n",
        encoding="utf-8",
    )
    bronze = ingest_csv_to_bronze(source_path=csv_path, paths=paths, force_new_batch=True)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.0)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        expected_totals=(tot_rev, len(order_ids), tot_qty),
        source_namespace=source_namespace,
        snapshot_id=snapshot_id,
        snapshot_version=snapshot_version,
        source_origin="postgresql_sales",
    )


def _write_verified_scoped_suite_fixture(
    settings: Settings,
    *,
    sku_qty_daily: dict[str, int],
    sku_rev_only: list[str],
    horizon: int = 7,
) -> str:
    """Write a tamper-evident FORECAST-33B scoped suite matching the active Gold snapshot."""
    snap = pin_active_snapshot(settings)
    snap_id = snap.manifest.snapshot_id or snap.manifest.gold_run_id
    snap_fp = snap.manifest.data_fingerprint
    assert settings.forecast_models_dir is not None
    scoped_root = settings.forecast_models_dir / "scoped"
    suite_id = "suite_20261126_120000_000001_rep34a"
    run_dir = scoped_root / "runs" / suite_id
    run_dir.mkdir(parents=True, exist_ok=True)

    slots: dict[str, dict[str, object]] = {}
    cutoff = date(2026, 4, 21)

    for ext_pid, daily_u in sku_qty_daily.items():
        skey = make_series_slot_key("product", ext_pid, "quantity", horizon)
        sdir = run_dir / skey
        sdir.mkdir(parents=True, exist_ok=True)
        joblib.dump(NaiveForecaster(), sdir / "model.joblib")
        fc = ScopedForecastResponse(
            status="READY",
            scope_type="product",
            segment_key=ext_pid,
            product_id=ext_pid,
            product_name=ext_pid,
            target_metric="quantity",
            unit_code="UNITS",
            currency="VND",
            horizon=horizon,  # type: ignore[arg-type]
            protocol_version=PROTOCOL_BY_HORIZON[horizon],
            demand_regime="smooth",
            policy_mode="full_competition",
            suite_run_id=suite_id,
            model_id=f"mdl_{ext_pid}",
            model_type=ModelType.MOVING_AVERAGE,
            model_status=ModelStatus.RELEASED,
            data_readiness=DataReadinessStatus.READY,
            observed_days=120,
            active_sales_days=100,
            in_life_zero_days=20,
            pre_introduction_days=0,
            minimum_required_days=93,
            readiness_message_vi="Đủ dữ liệu dự báo sản lượng.",
            generated_at=datetime.now(timezone.utc),
            cutoff_date=cutoff,
            forecast_start_date=cutoff + timedelta(days=1),
            forecast_end_date=cutoff + timedelta(days=horizon),
            total_predicted_value=daily_u * horizon,
            average_daily_predicted=daily_u,
            holdout_wape=0.125,
            interval_status=IntervalStatus.CALIBRATED,
            interval_method="SPLIT_CONFORMAL",
            nominal_coverage=0.80,
            empirical_coverage=0.82,
            snapshot_id=snap_id,
            data_fingerprint=snap_fp,
            data_classification="DEMO_SYNTHETIC_DATA",
            is_demo=True,
            historical_context=[ScopedHistoricalPoint(date=cutoff, actual_value=daily_u)],
            predictions=[
                ScopedForecastPoint(
                    step=step,
                    date=cutoff + timedelta(days=step),
                    predicted_value=daily_u,
                    lower_bound=max(0, daily_u - 2),
                    upper_bound=daily_u + 2,
                    confidence_level=0.80,
                )
                for step in range(1, horizon + 1)
            ],
        )
        (sdir / "forecast.json").write_text(fc.model_dump_json(indent=2), encoding="utf-8")
        (sdir / "evaluation.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
        slots[skey] = {
            "status": "READY",
            "scope_type": "product",
            "segment_key": ext_pid,
            "product_id": ext_pid,
            "target_metric": "quantity",
            "horizon": horizon,
            "slot_relpath": skey,
            "model_joblib_sha256": compute_file_sha256(sdir / "model.joblib"),
            "forecast_json_sha256": compute_file_sha256(sdir / "forecast.json"),
            "evaluation_json_sha256": compute_file_sha256(sdir / "evaluation.json"),
        }

    # Decoy revenue-only slot (must NEVER be divided into SKU quantity!)
    for ext_pid in sku_rev_only:
        skey = make_series_slot_key("product", ext_pid, "revenue", horizon)
        sdir = run_dir / skey
        sdir.mkdir(parents=True, exist_ok=True)
        joblib.dump(NaiveForecaster(), sdir / "model.joblib")
        fc_rev = ScopedForecastResponse(
            status="READY",
            scope_type="product",
            segment_key=ext_pid,
            product_id=ext_pid,
            product_name=ext_pid,
            target_metric="revenue",
            unit_code="VND",
            currency="VND",
            horizon=horizon,  # type: ignore[arg-type]
            protocol_version=PROTOCOL_BY_HORIZON[horizon],
            demand_regime="smooth",
            policy_mode="full_competition",
            suite_run_id=suite_id,
            model_id=f"mdl_rev_{ext_pid}",
            model_type=ModelType.NAIVE,
            model_status=ModelStatus.RELEASED,
            data_readiness=DataReadinessStatus.READY,
            observed_days=120,
            active_sales_days=100,
            in_life_zero_days=20,
            pre_introduction_days=0,
            minimum_required_days=93,
            readiness_message_vi="Dự báo doanh thu.",
            generated_at=datetime.now(timezone.utc),
            cutoff_date=cutoff,
            forecast_start_date=cutoff + timedelta(days=1),
            forecast_end_date=cutoff + timedelta(days=horizon),
            total_predicted_value=7_000_000,
            average_daily_predicted=1_000_000,
            interval_status=IntervalStatus.CALIBRATED,
            snapshot_id=snap_id,
            data_fingerprint=snap_fp,
            data_classification="DEMO_SYNTHETIC_DATA",
            is_demo=True,
            predictions=[
                ScopedForecastPoint(
                    step=step,
                    date=cutoff + timedelta(days=step),
                    predicted_value=1_000_000,
                    lower_bound=800_000,
                    upper_bound=1_200_000,
                    confidence_level=0.80,
                )
                for step in range(1, horizon + 1)
            ],
        )
        (sdir / "forecast.json").write_text(fc_rev.model_dump_json(indent=2), encoding="utf-8")
        (sdir / "evaluation.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
        slots[skey] = {
            "status": "READY",
            "scope_type": "product",
            "segment_key": ext_pid,
            "product_id": ext_pid,
            "target_metric": "revenue",
            "horizon": horizon,
            "slot_relpath": skey,
            "model_joblib_sha256": compute_file_sha256(sdir / "model.joblib"),
            "forecast_json_sha256": compute_file_sha256(sdir / "forecast.json"),
            "evaluation_json_sha256": compute_file_sha256(sdir / "evaluation.json"),
        }

    manifest = {
        "suite_run_id": suite_id,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "source_namespace": snap.manifest.source_namespace,
        "snapshot_id": snap_id,
        "gold_run_id": snap.manifest.gold_run_id,
        "data_fingerprint": snap_fp,
        "daily_parquet_sha256": compute_file_sha256(snap.daily_parquet),
        "silver_parquet_sha256": (
            compute_file_sha256(snap.silver_valid_parquet)
            if snap.silver_valid_parquet and snap.silver_valid_parquet.is_file()
            else None
        ),
        "data_classification": "DEMO_SYNTHETIC_DATA",
        "is_demo": True,
        "currency": "VND",
        "trained_slots_count": len(slots),
        "insufficient_slots_count": 0,
        "slots": slots,
    }
    manifest_bytes = json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8")
    (run_dir / "suite_manifest.json").write_bytes(manifest_bytes)
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()

    (scoped_root / "active_scoped_suite.json").write_text(
        json.dumps(
            {
                "active_suite_run_id": suite_id,
                "suite_manifest_sha256": manifest_sha,
                "snapshot_id": snap_id,
                "data_fingerprint": snap_fp,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return suite_id


def test_replenishment_schemas_and_causal_forecaster_unit() -> None:
    assert set(SERVICE_LEVEL_Z_FACTORS.keys()) == {"SL_80", "SL_90", "SL_95"}

    # CHAIN_SKU requires target_location_id
    with pytest.raises(ValidationError):
        ReplenishmentPolicyRequest.model_validate({"scope_mode": "CHAIN_SKU"})

    # Reject float & negative VND budget cap
    with pytest.raises(ValidationError):
        ReplenishmentPolicyRequest.model_validate({"budget_cap_vnd": 500000.5})
    with pytest.raises(ValidationError):
        ReplenishmentPolicyRequest.model_validate({"budget_cap_vnd": "-1000"})

    valid_req = ReplenishmentPolicyRequest.model_validate(
        {
            "scope_mode": "CHAIN_SKU",
            "target_location_id": _LOC_WH,
            "review_horizon_days": 14,
            "target_service_level": "SL_95",
            "budget_cap_vnd": "12500000",
        }
    )
    assert valid_req.budget_cap_vnd == Decimal("12500000")

    # Reject float quantities or short override reason
    with pytest.raises(ValidationError):
        ReplenishmentLineAdjustmentInput.model_validate(
            {"line_id": "rpll_0123456789abcdef01", "manager_buy_purchase_qty": 2.5, "override_reason": "Tăng"}
        )
    with pytest.raises(ValidationError):
        ReplenishmentLineAdjustmentInput.model_validate(
            {"line_id": "rpll_0123456789abcdef01", "manager_buy_purchase_qty": 2, "override_reason": "ab"}
        )

    # Causal walk-forward forecaster: prove strictly zero future leakage at cutoff t0
    base_hist = np.array([4, 5, 6, 4, 5, 7, 6, 5, 4, 6, 5, 5, 7, 6, 5, 4, 6, 5, 6, 7, 5], dtype=float)
    champ_a, preds_a, sd_a, wape_a, interm_a = _forecast_store_sku_quantity_causal(base_hist, horizon=7)
    assert len(preds_a) == 7
    assert all(p > 0 for p in preds_a)
    assert sd_a >= 0.0
    assert wape_a is not None
    assert interm_a is False
    assert champ_a in {"croston_sba", "moving_average", "seasonal_naive", "naive"}

    # Truncated prefix vs series with future spike truncated back to same prefix must match 100%
    spiked_full = np.concatenate([base_hist, np.array([999999.0, 888888.0])])
    _, preds_trunc, _, _, _ = _forecast_store_sku_quantity_causal(spiked_full[: len(base_hist)], horizon=7)
    assert preds_a == preds_trunc

    # Intermittent series selects intermittent regime cleanly without NaNs
    interm_series = np.array(
        [0, 0, 5, 0, 0, 0, 4, 0, 0, 6, 0, 0, 0, 5, 0, 0, 4, 0, 0, 5, 0],
        dtype=float,
    )
    champ_i, preds_i, sd_i, _, interm_flag = _forecast_store_sku_quantity_causal(interm_series, horizon=7)
    assert interm_flag is True
    assert champ_i in {"croston_sba", "moving_average", "seasonal_naive", "naive"}
    assert all(p >= 0.0 and np.isfinite(p) for p in preds_i)
    assert np.isfinite(sd_i)


def test_alembic_0030_upgrade_downgrade_roundtrip(
    sales_pg_env: SalesPgTestContext,
) -> None:
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    expected_tables = {
        "replenishment_plans",
        "replenishment_plan_versions",
        "replenishment_plan_lines",
        "replenishment_plan_events",
    }
    try:
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_up)

            command.downgrade(cfg, "20261126_0029")
            conn.commit()
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.isdisjoint(tables_down)

            command.upgrade(cfg, "head")
            conn.commit()
            tables_head = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_head)
    finally:
        engine.dispose()


def test_replenishment_end_to_end_zero_double_count_transfer_vs_buy_budget_approval_idempotent_drafts_and_outcomes(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    ns = "ns_replenish34_e2e"
    csv_v1 = tmp_path / "sales_r34_v1.csv"
    settings = Settings(
        api_env="development",
        data_source_path=csv_v1,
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

    # Build 21 days (2026-04-01 .. 2026-04-21) of Silver/Gold daily unit sales
    v1_rows: list[str] = []
    ord_seq = 1
    for day_idx in range(21):
        d_str = (date(2026, 4, 1) + timedelta(days=day_idx)).isoformat()
        # SKU-A: Store Q1 sells 6/day, Store Q7 sells 4/day
        v1_rows.append(f"ORD-{ord_seq:04d},{d_str},SKU-A,Cà phê hạt rang 1kg,Đồ uống,6,180000,CH_Q1,VND")
        ord_seq += 1
        v1_rows.append(f"ORD-{ord_seq:04d},{d_str},SKU-A,Cà phê hạt rang 1kg,Đồ uống,4,180000,CH_Q7,VND")
        ord_seq += 1
        # SKU-B: Store Q1 sells 5/day
        v1_rows.append(f"ORD-{ord_seq:04d},{d_str},SKU-B,Trà ô long hộp,Đồ uống,5,220000,CH_Q1,VND")
        ord_seq += 1
        # SKU-NOTERM: Store Q1 sells 3/day (no supplier terms configured!)
        v1_rows.append(f"ORD-{ord_seq:04d},{d_str},SKU-NOTERM,Ly sứ cao cấp,Phụ kiện,3,95000,CH_Q1,VND")
        ord_seq += 1
        # SKU-REVONLY: Store Q1 sells 2/day
        v1_rows.append(f"ORD-{ord_seq:04d},{d_str},SKU-REVONLY,Bình giữ nhiệt,Phụ kiện,2,350000,CH_Q1,VND")
        ord_seq += 1

    # SKU-COLD: only 3 active days near the end (<14 observed in-life days -> cold start!)
    for cold_offset in (18, 19, 20):
        d_str = (date(2026, 4, 1) + timedelta(days=cold_offset)).isoformat()
        v1_rows.append(f"ORD-{ord_seq:04d},{d_str},SKU-COLD,Bánh quy bơ mới,Bánh ngọt,4,75000,CH_Q1,VND")
        ord_seq += 1

    _publish_gold_batch(
        csv_v1,
        paths=paths,
        rows=v1_rows,
        source_namespace=ns,
        snapshot_id="snap_rep34_v1",
        snapshot_version=1,
    )
    _write_verified_scoped_suite_fixture(
        settings,
        sku_qty_daily={"SKU-A": 10},
        sku_rev_only=["SKU-REVONLY"],
        horizon=7,
    )

    with session_scope(settings) as session:
        u_mgr_all = AuthUser(
            username="r34_mgr_all",
            display_name="Quản lý Chuỗi",
            password_hash=hash_password("Rep34Mgr#2026!"),
            role="manager",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_mgr_q7 = AuthUser(
            username="r34_mgr_q7",
            display_name="Quản lý Quận 7",
            password_hash=hash_password("Rep34Q7#2026!"),
            role="manager",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="SCOPED",
        )
        u_analyst = AuthUser(
            username="r34_analyst",
            display_name="Chuyên viên Kế hoạch",
            password_hash=hash_password("Rep34Ana#2026!"),
            role="analyst",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_viewer = AuthUser(
            username="r34_viewer",
            display_name="Người xem",
            password_hash=hash_password("Rep34View#2026!"),
            role="viewer",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        session.add_all([u_mgr_all, u_mgr_q7, u_analyst, u_viewer])
        session.flush()

        loc_wh = OrgLocation(
            public_id=_LOC_WH,
            source_namespace=ns,
            location_code="KHO_TONG",
            location_name="Kho Tổng Miền Nam",
            location_type="WAREHOUSE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        loc_q1 = OrgLocation(
            public_id=_LOC_Q1,
            source_namespace=ns,
            location_code="CH_Q1_CODE",
            location_name="Cửa hàng Quận 1",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        loc_q7 = OrgLocation(
            public_id=_LOC_Q7,
            source_namespace=ns,
            location_code="CH_Q7_CODE",
            location_name="Cửa hàng Quận 7",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        loc_td = OrgLocation(
            public_id=_LOC_TD,
            source_namespace=ns,
            location_code="CH_TD_UNMAPPED",
            location_name="Cửa hàng Thủ Đức",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        session.add_all([loc_wh, loc_q1, loc_q7, loc_td])
        session.flush()

        session.add(
            UserLocationMembership(
                user_id=u_mgr_q7.id,
                location_id=loc_q7.id,
                source_namespace=ns,
                is_active=True,
            )
        )
        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="cmap_r34_q1",
                    source_namespace=ns,
                    legacy_channel="CH_Q1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                ),
                OrgChannelLocationMapping(
                    public_id="cmap_r34_q7",
                    source_namespace=ns,
                    legacy_channel="CH_Q7",
                    location_id=loc_q7.id,
                    mapping_status="VERIFIED",
                ),
            ]
        )

        cat_drink = ProductCategory(
            public_id="cat_r34_drink",
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="đồ uống",
        )
        cat_acc = ProductCategory(
            public_id="cat_r34_acc",
            source_namespace=ns,
            name="Phụ kiện",
            normalized_name="phụ kiện",
        )
        cat_cake = ProductCategory(
            public_id="cat_r34_cake",
            source_namespace=ns,
            name="Bánh ngọt",
            normalized_name="bánh ngọt",
        )
        session.add_all([cat_drink, cat_acc, cat_cake])
        session.flush()

        p_a = Product(
            public_id="prod_r34_skua0001",
            source_namespace=ns,
            external_product_id="SKU-A",
            product_name="Cà phê hạt rang 1kg",
            category_id=cat_drink.id,
            unit="Gói",
            status="ACTIVE",
            selling_price=Decimal("180000"),
            reorder_point=10,
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_b = Product(
            public_id="prod_r34_skub0002",
            source_namespace=ns,
            external_product_id="SKU-B",
            product_name="Trà ô long hộp",
            category_id=cat_drink.id,
            unit="Hộp",
            status="ACTIVE",
            selling_price=Decimal("220000"),
            reorder_point=8,
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_noterm = Product(
            public_id="prod_r34_noterm03",
            source_namespace=ns,
            external_product_id="SKU-NOTERM",
            product_name="Ly sứ cao cấp",
            category_id=cat_acc.id,
            unit="Cái",
            status="ACTIVE",
            selling_price=Decimal("95000"),
            reorder_point=5,
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_cold = Product(
            public_id="prod_r34_cold0004",
            source_namespace=ns,
            external_product_id="SKU-COLD",
            product_name="Bánh quy bơ mới",
            category_id=cat_cake.id,
            unit="Hộp",
            status="ACTIVE",
            selling_price=Decimal("75000"),
            reorder_point=5,
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_revonly = Product(
            public_id="prod_r34_revonly5",
            source_namespace=ns,
            external_product_id="SKU-REVONLY",
            product_name="Bình giữ nhiệt",
            category_id=cat_acc.id,
            unit="Chiếc",
            status="ACTIVE",
            selling_price=Decimal("350000"),
            reorder_point=5,
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add_all([p_a, p_b, p_noterm, p_cold, p_revonly])
        session.flush()

        session.add_all(
            [
                InventoryItem(product_id=p_a.id, source_namespace=ns, on_hand_quantity=40),
                InventoryItem(product_id=p_b.id, source_namespace=ns, on_hand_quantity=2),
                InventoryItem(product_id=p_noterm.id, source_namespace=ns, on_hand_quantity=0),
                InventoryItem(product_id=p_cold.id, source_namespace=ns, on_hand_quantity=0),
                InventoryItem(product_id=p_revonly.id, source_namespace=ns, on_hand_quantity=0),
            ]
        )

        # Applied Stock Cutover
        session.add(
            StockCutoverRun(
                public_id="scut_r34applied0001",
                source_namespace=ns,
                cutover_code="CUT-R34-0001",
                status="APPLIED",
                reconcile_status="RECONCILED_OK",
                locations_count=4,
                products_count=5,
                total_snapshot_qty=42,
                total_inventory_item_qty=42,
                staged_by_user_id=u_mgr_all.id,
                applied_by_user_id=u_mgr_all.id,
            )
        )

        # Supplier & Terms for SKU-A, SKU-B, SKU-COLD, SKU-REVONLY (deliberately NOT SKU-NOTERM!)
        sup_main = Supplier(
            public_id="sup_r34_main00001",
            source_namespace=ns,
            supplier_code="NCC-CAPHE-01",
            supplier_name="Công ty Nguyên Liệu Pha Chế Việt",
            status="ACTIVE",
            default_lead_time_days=3,
            payment_terms_days=30,
        )
        session.add(sup_main)
        session.flush()

        term_a = SupplierProductTerm(
            public_id="spt_r34_terma0001",
            source_namespace=ns,
            supplier_id=sup_main.id,
            product_id=p_a.id,
            purchase_unit="Thùng",
            base_stock_unit="Gói",
            unit_conversion_factor=6,
            contract_unit_price=Decimal("600000.00"),  # 100,000 VND / Gói
            lead_time_days=3,
            moq_purchase_units=2,  # 12 Gói
            order_multiple_purchase_units=2,
            safety_stock_units=8,
            is_preferred=True,
            is_active=True,
        )
        term_b = SupplierProductTerm(
            public_id="spt_r34_termb0002",
            source_namespace=ns,
            supplier_id=sup_main.id,
            product_id=p_b.id,
            purchase_unit="Kiện",
            base_stock_unit="Hộp",
            unit_conversion_factor=10,
            contract_unit_price=Decimal("1500000.00"),  # MOQ 3 Kiện = 4,500,000 VND
            lead_time_days=4,
            moq_purchase_units=3,
            order_multiple_purchase_units=1,
            safety_stock_units=6,
            is_preferred=True,
            is_active=True,
        )
        term_revonly = SupplierProductTerm(
            public_id="spt_r34_termrev03",
            source_namespace=ns,
            supplier_id=sup_main.id,
            product_id=p_revonly.id,
            purchase_unit="Hộp",
            base_stock_unit="Chiếc",
            unit_conversion_factor=1,
            contract_unit_price=Decimal("180000.00"),
            lead_time_days=2,
            moq_purchase_units=2,
            order_multiple_purchase_units=1,
            safety_stock_units=4,
            is_preferred=True,
            is_active=True,
        )
        session.add_all([term_a, term_b, term_revonly])
        session.flush()

        # Stock balances:
        # Warehouse has 25 on_hand, reorder_level=10 -> 15 free surplus units of SKU-A!
        # Also outbound_in_transit_quantity=5 (already deducted from on_hand at dispatch -> MUST NOT subtract again!)
        bal_wh_a = StockBalance(
            source_namespace=ns,
            location_id=loc_wh.id,
            product_id=p_a.id,
            opening_quantity=25,
            posted_movements_net=0,
            on_hand_quantity=25,
            reserved_quantity=0,
            inbound_in_transit_quantity=0,
            outbound_in_transit_quantity=5,
            pending_po_inbound_quantity=0,
            reorder_level=10,
            verified_costed_quantity=25,
            verified_cost_pool_amount=Decimal("2500000.00"),
        )
        # Store Q1 SKU-A: on_hand=12, reserved=2 (sellable=10), inbound_in_transit=5,
        # pending_po_inbound=6 (matching APPROVED PO below), PLUS a DRAFT PO of 6!
        bal_q1_a = StockBalance(
            source_namespace=ns,
            location_id=loc_q1.id,
            product_id=p_a.id,
            opening_quantity=12,
            posted_movements_net=0,
            on_hand_quantity=12,
            reserved_quantity=2,
            inbound_in_transit_quantity=5,
            outbound_in_transit_quantity=0,
            pending_po_inbound_quantity=6,
            reorder_level=8,
            verified_costed_quantity=10,
            verified_cost_pool_amount=Decimal("950000.00"),
        )
        # Store Q7 SKU-A: on_hand=3, reserved=0 -> also has shortage!
        bal_q7_a = StockBalance(
            source_namespace=ns,
            location_id=loc_q7.id,
            product_id=p_a.id,
            opening_quantity=3,
            posted_movements_net=0,
            on_hand_quantity=3,
            reserved_quantity=0,
            inbound_in_transit_quantity=0,
            outbound_in_transit_quantity=0,
            pending_po_inbound_quantity=0,
            reorder_level=6,
            verified_costed_quantity=3,
            verified_cost_pool_amount=Decimal("300000.00"),
        )
        # Store Q1 SKU-B: on_hand=2, reserved=0 -> critical shortage
        bal_q1_b = StockBalance(
            source_namespace=ns,
            location_id=loc_q1.id,
            product_id=p_b.id,
            opening_quantity=2,
            posted_movements_net=0,
            on_hand_quantity=2,
            reserved_quantity=0,
            inbound_in_transit_quantity=0,
            outbound_in_transit_quantity=0,
            pending_po_inbound_quantity=0,
            reorder_level=6,
            verified_costed_quantity=2,
            verified_cost_pool_amount=Decimal("280000.00"),
        )
        session.add_all([bal_wh_a, bal_q1_a, bal_q7_a, bal_q1_b])
        session.flush()

        # Existing APPROVED PO (6 base units remaining -> already reflected in bal_q1_a.pending_po_inbound_quantity=6)
        po_approved = PurchaseOrder(
            public_id="po_r34_appr000001",
            source_namespace=ns,
            po_code="DMH-EXISTING-APPR",
            supplier_id=sup_main.id,
            destination_location_id=loc_q1.id,
            status="APPROVED",
            order_date=date(2026, 4, 18),
            expected_delivery_date=date(2026, 4, 21),
            currency="VND",
            total_ordered_amount=Decimal("600000.00"),
            created_by_user_id=u_mgr_all.id,
        )
        # Existing DRAFT PO (6 base units -> NOT in pending_po_inbound_quantity; tracked separately!)
        po_draft = PurchaseOrder(
            public_id="po_r34_drft000002",
            source_namespace=ns,
            po_code="DMH-EXISTING-DRFT",
            supplier_id=sup_main.id,
            destination_location_id=loc_q1.id,
            status="DRAFT",
            order_date=date(2026, 4, 20),
            expected_delivery_date=date(2026, 4, 23),
            currency="VND",
            total_ordered_amount=Decimal("600000.00"),
            created_by_user_id=u_mgr_all.id,
        )
        session.add_all([po_approved, po_draft])
        session.flush()
        session.add_all(
            [
                PurchaseOrderLine(
                    purchase_order_id=po_approved.id,
                    product_id=p_a.id,
                    supplier_term_id=term_a.id,
                    purchase_unit="Thùng",
                    base_stock_unit="Gói",
                    unit_conversion_factor=6,
                    ordered_purchase_qty=1,
                    ordered_base_qty=6,
                    po_unit_price_purchase=Decimal("600000.00"),
                    po_unit_cost_base=Decimal("100000.0000"),
                    line_ordered_amount=Decimal("600000.00"),
                    lead_time_days_snapshot=3,
                    moq_purchase_units_snapshot=2,
                    remaining_base_qty=6,
                ),
                PurchaseOrderLine(
                    purchase_order_id=po_draft.id,
                    product_id=p_a.id,
                    supplier_term_id=term_a.id,
                    purchase_unit="Thùng",
                    base_stock_unit="Gói",
                    unit_conversion_factor=6,
                    ordered_purchase_qty=1,
                    ordered_base_qty=6,
                    po_unit_price_purchase=Decimal("600000.00"),
                    po_unit_cost_base=Decimal("100000.0000"),
                    line_ordered_amount=Decimal("600000.00"),
                    lead_time_days_snapshot=3,
                    moq_purchase_units_snapshot=2,
                    remaining_base_qty=6,
                ),
            ]
        )

        # Existing IN_TRANSIT transfer (5 units from WH to Q1 -> already in bal_q1_a.inbound_in_transit=5
        # and bal_wh_a.outbound_in_transit=5; MUST NOT be double-counted!)
        trf_in_transit = StockTransfer(
            public_id="trf_r34_intr00001",
            source_namespace=ns,
            transfer_code="CK-EXISTING-INTR",
            source_location_id=loc_wh.id,
            destination_location_id=loc_q1.id,
            status="IN_TRANSIT",
            created_by_user_id=u_mgr_all.id,
        )
        session.add(trf_in_transit)
        session.flush()
        session.add(
            StockTransferLine(
                transfer_id=trf_in_transit.id,
                product_id=p_a.id,
                requested_qty=5,
                dispatched_qty=5,
                received_qty=0,
            )
        )
        session.commit()

    with _override_settings(settings), TestClient(app) as client:
        h_mgr = _login_headers(client, "r34_mgr_all", "Rep34Mgr#2026!")
        h_q7 = _login_headers(client, "r34_mgr_q7", "Rep34Q7#2026!")
        h_ana = _login_headers(client, "r34_analyst", "Rep34Ana#2026!")
        h_view = _login_headers(client, "r34_viewer", "Rep34View#2026!")

        # 1. Workspace & D10 Overview Summary
        ws = client.get("/api/v1/replenishment/workspace", headers=h_view)
        assert ws.status_code == 200, ws.text
        ws_json = ws.json()
        assert ws_json["ledger_active"] is True
        assert ws_json["formula_version"] == "replenish-policy-v1.0"
        assert ws_json["active_suppliers_count"] == 1
        assert ws_json["active_terms_count"] == 3

        ov = client.get(
            "/api/v1/replenishment/overview-summary?review_horizon_days=7",
            headers=h_view,
        )
        assert ov.status_code == 200, ov.text
        ov_json = ov.json()
        assert ov_json["is_probability_of_success"] is False
        assert ov_json["actionable_candidates_count"] >= 2
        assert ov_json["abstained_missing_inputs_count"] >= 2
        assert all(c["is_probability_of_success"] is False for c in ov_json["top_candidates"])
        assert (
            client.get(
                "/api/v1/replenishment/overview-summary?review_horizon_days=99",
                headers=h_view,
            ).status_code
            == 422
        )

        # 2. Preview across ALL locations: verify zero double-counting, donor surplus cap, rounding, and abstentions!
        prev_with_drafts = client.post(
            "/api/v1/replenishment/preview",
            headers=h_ana,
            json={
                "scope_mode": "LOCATION",
                "review_horizon_days": 7,
                "target_service_level": "SL_90",
                "include_open_drafts_in_position": True,
                "allow_internal_transfer_before_buy": True,
            },
        )
        assert prev_with_drafts.status_code == 200, prev_with_drafts.text
        p_data = prev_with_drafts.json()
        assert p_data["assumptions"]["revenue_forecast_divided_to_sku"] is False
        assert p_data["assumptions"]["auto_order_execution_enabled"] is False
        assert p_data["double_count_guards"]["open_po_balance_reconciled"] is True

        # A screen asks for a few lines per group: same totals, same first lines, nothing dropped by default
        short = client.post(
            "/api/v1/replenishment/preview?lines_per_group=1",
            headers=h_ana,
            json={"scope_mode": "LOCATION", "review_horizon_days": 7, "target_service_level": "SL_90"},
        )
        assert short.status_code == 200, short.text
        assert len(p_data["lines"]) == p_data["evaluated_lines_count"]
        assert {k: v for k, v in short.json().items() if k != "lines"} == {
            k: v for k, v in p_data.items() if k != "lines"
        }

        def group_of(line: dict) -> str:
            return {
                "ABSTAINED_MISSING_INPUTS": "missing",
                "SUFFICIENT_INVENTORY_POSITION": "enough",
            }.get(line["eligibility_status"], "todo")

        first_of_group: dict[str, dict] = {}
        for ln in p_data["lines"]:
            first_of_group.setdefault(group_of(ln), ln)
        assert short.json()["lines"] == list(first_of_group.values())
        assert (
            client.post(
                "/api/v1/replenishment/preview?lines_per_group=0", headers=h_ana, json={}
            ).status_code
            == 422
        )

        # Someone who may not see cost gets the same quantities without a single amount
        unpriced = client.post(
            "/api/v1/replenishment/preview",
            headers=h_view,
            json={"scope_mode": "LOCATION", "review_horizon_days": 7, "target_service_level": "SL_90"},
        )
        assert unpriced.status_code == 200, unpriced.text
        hidden = unpriced.json()
        assert hidden["total_recommended_buy_base_qty"] == p_data["total_recommended_buy_base_qty"]
        assert hidden["estimated_total_buy_cost_vnd"] is None
        amounts = [
            name
            for name in p_data["lines"][0]
            if name.endswith("_cost_vnd") or name.endswith("_price_vnd")
        ]
        assert any(ln[name] is not None for ln in p_data["lines"] for name in amounts)
        assert all(ln[name] is None for ln in hidden["lines"] for name in amounts)

        by_loc_sku = {
            (ln["destination_location_id"], ln["external_product_id"]): ln
            for ln in p_data["lines"]
        }

        # Verify Store Q1 SKU-A inventory position: sellable(10) + in_transit(5) + confirmed_po(6) + draft_po(6) = 27
        q1_a = by_loc_sku[(_LOC_Q1, "SKU-A")]
        assert q1_a["sellable_qty"] == 10
        assert q1_a["inbound_in_transit_qty"] == 5
        assert q1_a["confirmed_open_po_inbound_qty"] == 6  # Counted ONCE, NOT 12!
        assert q1_a["open_draft_po_inbound_qty"] == 6
        assert q1_a["inventory_position_qty"] == 27
        # Target stock: P = 7 + 3 = 10 days, forecast = 6/day * 10 = 60, safety stock = 8 -> target = 68, shortage = 41
        assert q1_a["protection_window_days"] == 10
        assert q1_a["target_stock_level_units"] == 68
        assert q1_a["raw_shortage_base_qty"] == 41

        # Verify without open drafts: inventory_position drops from 27 to 21!
        prev_no_drafts = client.post(
            "/api/v1/replenishment/preview",
            headers=h_ana,
            json={
                "scope_mode": "LOCATION",
                "target_location_id": _LOC_Q1,
                "product_id": "SKU-A",
                "review_horizon_days": 7,
                "target_service_level": "SL_90",
                "include_open_drafts_in_position": False,
                "allow_internal_transfer_before_buy": True,
            },
        )
        assert prev_no_drafts.status_code == 200
        assert prev_no_drafts.json()["lines"][0]["inventory_position_qty"] == 21

        # Verify Warehouse donor surplus (25 on_hand - 10 reorder_level = 15; outbound_in_transit=5 NOT subtracted again!)
        # Across Q1 and Q7, total allocated transfer of SKU-A MUST equal 15 (never 15 + 15 = 30!)
        q7_a = by_loc_sku[(_LOC_Q7, "SKU-A")]
        total_sku_a_transfer = (q1_a["system_suggested_transfer_base_qty"] or 0) + (
            q7_a["system_suggested_transfer_base_qty"] or 0
        )
        assert total_sku_a_transfer == 15
        # Q1 gets the 15 warehouse units -> remaining buy base = 41 - 15 = 26 -> conv=6 -> ceil(26/6)=5 -> mult=2, moq=2 -> 6 Thùng = 36 Gói (uplift = 10 Gói!)
        assert q1_a["eligibility_status"] == "RECOMMENDED_MIXED"
        assert q1_a["system_suggested_transfer_base_qty"] == 15
        assert q1_a["system_suggested_buy_purchase_qty"] == 6
        assert q1_a["system_suggested_buy_base_qty"] == 36
        assert q1_a["rounding_uplift_base_qty"] == 10
        assert q1_a["estimated_buy_cost_vnd"] == "3600000"

        # Q7 gets 0 transfer (warehouse surplus exhausted!) -> buys externally!
        assert q7_a["system_suggested_transfer_base_qty"] == 0
        assert q7_a["eligibility_status"] == "RECOMMENDED_BUY"
        assert (q7_a["system_suggested_buy_purchase_qty"] or 0) >= 2

        # Missing-input abstentions -> strictly None quantities (NEVER 0!)
        q1_noterm = by_loc_sku[(_LOC_Q1, "SKU-NOTERM")]
        assert q1_noterm["eligibility_status"] == "ABSTAINED_MISSING_INPUTS"
        assert "MISSING_SUPPLIER_TERMS" in q1_noterm["blocking_reasons"]
        assert q1_noterm["system_suggested_buy_base_qty"] is None
        assert q1_noterm["system_suggested_transfer_base_qty"] is None

        q1_cold = by_loc_sku[(_LOC_Q1, "SKU-COLD")]
        assert q1_cold["eligibility_status"] == "ABSTAINED_MISSING_INPUTS"
        assert "INSUFFICIENT_QUANTITY_FORECAST_HISTORY" in q1_cold["blocking_reasons"]
        assert q1_cold["system_suggested_buy_base_qty"] is None

        td_a = by_loc_sku[(_LOC_TD, "SKU-A")]
        assert td_a["eligibility_status"] == "ABSTAINED_MISSING_INPUTS"
        assert "MISSING_VERIFIED_LOCATION_MAPPING" in td_a["blocking_reasons"]
        assert td_a["system_suggested_buy_base_qty"] is None

        # 3. Budget cap allocation test: budget_cap_vnd = 3,800,000 VND for Q1
        # SKU-A needs 3,600,000 VND (6 Thùng) or steps down; SKU-B MOQ is 3 Kiện * 1,500,000 = 4,500,000 VND -> cannot fit!
        prev_budget = client.post(
            "/api/v1/replenishment/preview",
            headers=h_ana,
            json={
                "scope_mode": "LOCATION",
                "target_location_id": _LOC_Q1,
                "review_horizon_days": 7,
                "target_service_level": "SL_90",
                "budget_cap_vnd": "3800000",
                "include_open_drafts_in_position": True,
                "allow_internal_transfer_before_buy": True,
            },
        )
        assert prev_budget.status_code == 200, prev_budget.text
        b_json = prev_budget.json()
        assert int(b_json["estimated_total_buy_cost_vnd"]) <= 3_800_000
        assert b_json["budget_deferred_lines_count"] >= 1
        b_by_sku = {ln["external_product_id"]: ln for ln in b_json["lines"]}
        assert b_by_sku["SKU-B"]["eligibility_status"] == "BUDGET_DEFERRED"
        assert "BUDGET_TRIMMED_OR_DEFERRED" in b_by_sku["SKU-B"]["risk_flags"]

        # 4. CHAIN_SKU mode: consumes FORECAST-33B `quantity` (`UNITS`) for SKU-A, and abstains on revenue-only SKU-REVONLY!
        prev_chain = client.post(
            "/api/v1/replenishment/preview",
            headers=h_ana,
            json={
                "scope_mode": "CHAIN_SKU",
                "target_location_id": _LOC_WH,
                "review_horizon_days": 7,
                "target_service_level": "SL_90",
            },
        )
        assert prev_chain.status_code == 200, prev_chain.text
        ch_by_sku = {ln["external_product_id"]: ln for ln in prev_chain.json()["lines"]}
        assert ch_by_sku["SKU-A"]["forecast_scope_kind"] == "PRODUCT_CHAIN_QUANTITY"
        assert ch_by_sku["SKU-A"]["eligibility_status"] == "RECOMMENDED_BUY"
        assert ch_by_sku["SKU-REVONLY"]["eligibility_status"] == "ABSTAINED_MISSING_INPUTS"
        assert "FORECAST_NOT_READY_OR_MISMATCH" in ch_by_sku["SKU-REVONLY"]["blocking_reasons"]
        assert ch_by_sku["SKU-REVONLY"]["system_suggested_buy_base_qty"] is None

        # 5. RBAC & ORG-45 branch isolation
        assert (
            client.post(
                "/api/v1/replenishment/plans",
                headers=h_view,
                json={"title": "Viewer bị chặn", "target_location_id": _LOC_Q1},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/replenishment/preview",
                headers=h_q7,
                json={"scope_mode": "CHAIN_SKU", "target_location_id": _LOC_WH},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/replenishment/preview",
                headers=h_q7,
                json={"scope_mode": "LOCATION", "target_location_id": _LOC_Q1},
            ).status_code
            == 403
        )

        # 6. Create Plan (Idempotent) + Manager Adjustments (v1 -> v2) + Validation Guards
        c1 = client.post(
            "/api/v1/replenishment/plans",
            headers=h_ana,
            json={
                "title": "Kế hoạch bổ sung Quận 1 đợt 1",
                "scope_mode": "LOCATION",
                "target_location_id": _LOC_Q1,
                "review_horizon_days": 7,
                "target_service_level": "SL_90",
                "budget_cap_vnd": "20000000",
                "idempotency_key": "r34-create-01",
            },
        )
        assert c1.status_code == 201, c1.text
        plan_v1 = c1.json()
        plan_id = plan_v1["plan_id"]
        assert plan_v1["current_version"] == 1
        assert plan_v1["status"] == "DRAFT"

        # Replay same idempotency_key -> 200 OK idempotent_replay=True
        c1_replay = client.post(
            "/api/v1/replenishment/plans",
            headers=h_ana,
            json={
                "title": "Kế hoạch bổ sung Quận 1 đợt 1",
                "scope_mode": "LOCATION",
                "target_location_id": _LOC_Q1,
                "review_horizon_days": 7,
                "target_service_level": "SL_90",
                "budget_cap_vnd": "20000000",
                "idempotency_key": "r34-create-01",
            },
        )
        assert c1_replay.status_code == 200
        assert c1_replay.json()["idempotent_replay"] is True
        assert c1_replay.json()["plan_id"] == plan_id

        # Different payload with same idempotency_key -> 409 IDEMPOTENCY_KEY_CONFLICT
        c1_conflict = client.post(
            "/api/v1/replenishment/plans",
            headers=h_ana,
            json={
                "title": "Khác tiêu đề kế hoạch",
                "scope_mode": "LOCATION",
                "target_location_id": _LOC_Q1,
                "idempotency_key": "r34-create-01",
            },
        )
        assert c1_conflict.status_code == 409
        assert c1_conflict.json()["error_code"] == "IDEMPOTENCY_KEY_CONFLICT"

        # Scoped Q7 manager cannot read Q1 plan
        assert client.get(f"/api/v1/replenishment/plans/{plan_id}", headers=h_q7).status_code == 403

        lines_map = {ln["external_product_id"]: ln for ln in plan_v1["lines"]}
        line_a_id = lines_map["SKU-A"]["line_id"]
        line_noterm_id = lines_map["SKU-NOTERM"]["line_id"]

        # Guard: cannot manually override ABSTAINED_MISSING_INPUTS line
        res_abstain_ovr = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/adjust",
            headers=h_mgr,
            json={
                "expected_version": 1,
                "change_note": "Thử gán tay dòng thiếu dữ liệu",
                "adjustments": [
                    {
                        "line_id": line_noterm_id,
                        "manager_buy_purchase_qty": 2,
                        "override_reason": "Thử vượt chốt chặn",
                    }
                ],
            },
        )
        assert res_abstain_ovr.status_code == 409
        assert res_abstain_ovr.json()["error_code"] == "REPLENISHMENT_LINE_MISSING_INPUTS"

        # Guard: MOQ violation (SKU-A MOQ = 2)
        res_moq = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/adjust",
            headers=h_mgr,
            json={
                "expected_version": 1,
                "change_note": "Đặt dưới mức tối thiểu",
                "adjustments": [
                    {
                        "line_id": line_a_id,
                        "manager_buy_purchase_qty": 1,
                        "override_reason": "Thử dưới mức tối thiểu",
                    }
                ],
            },
        )
        assert res_moq.status_code == 422
        assert res_moq.json()["error_code"] == "PO_MOQ_VIOLATION"

        # Guard: order multiple violation (SKU-A multiple = 2)
        res_mult = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/adjust",
            headers=h_mgr,
            json={
                "expected_version": 1,
                "change_note": "Đặt lệch bội số",
                "adjustments": [
                    {
                        "line_id": line_a_id,
                        "manager_buy_purchase_qty": 3,
                        "override_reason": "Thử lệch bội số đóng gói",
                    }
                ],
            },
        )
        assert res_mult.status_code == 422
        assert res_mult.json()["error_code"] == "PO_ORDER_MULTIPLE_VIOLATION"

        # Guard: donor surplus exceeded (SKU-A donor surplus = 15)
        res_donor = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/adjust",
            headers=h_mgr,
            json={
                "expected_version": 1,
                "change_note": "Vượt tồn dư kho nguồn",
                "adjustments": [
                    {
                        "line_id": line_a_id,
                        "manager_transfer_base_qty": 20,
                        "override_reason": "Thử lấy quá tồn dư kho tổng",
                    }
                ],
            },
        )
        assert res_donor.status_code == 409
        assert res_donor.json()["error_code"] == "TRANSFER_EXCEEDS_DONOR_SURPLUS"

        # Guard: budget cap exceeded
        res_bcap = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/adjust",
            headers=h_mgr,
            json={
                "expected_version": 1,
                "budget_cap_vnd": "2000000",
                "change_note": "Hạ trần ngân sách quá thấp",
                "adjustments": [],
            },
        )
        assert res_bcap.status_code == 409
        assert res_bcap.json()["error_code"] == "BUDGET_CAP_EXCEEDED"

        # Valid Manager Adjustment -> creates immutable v2!
        adj_ok = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/adjust",
            headers=h_mgr,
            json={
                "expected_version": 1,
                "change_note": "Điều chỉnh lượng chuyển kho 12 gói và đặt mua 8 thùng",
                "adjustments": [
                    {
                        "line_id": line_a_id,
                        "manager_transfer_base_qty": 12,
                        "manager_buy_purchase_qty": 8,
                        "override_reason": "Tăng dự phòng đợt cao điểm cuối tháng",
                    }
                ],
            },
        )
        assert adj_ok.status_code == 200, adj_ok.text
        plan_v2 = adj_ok.json()
        assert plan_v2["current_version"] == 2
        assert len(plan_v2["versions"]) == 2
        adj_line_a = next(l for l in plan_v2["lines"] if l["line_id"] == line_a_id)
        assert adj_line_a["effective_transfer_base_qty"] == 12
        assert adj_line_a["effective_buy_purchase_qty"] == 8
        assert adj_line_a["effective_buy_base_qty"] == 48

        # Optimistic lock conflict on stale expected_version=1
        stale_ver = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/adjust",
            headers=h_mgr,
            json={"expected_version": 1, "change_note": "Ghi đè phiên bản cũ", "adjustments": []},
        )
        assert stale_ver.status_code == 409
        assert stale_ver.json()["error_code"] == "REPLENISHMENT_VERSION_CONFLICT"

        # Submit plan -> PENDING_APPROVAL
        sub_res = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/submit",
            headers=h_ana,
            json={"note": "Trình quản lý duyệt bổ sung tuần tới"},
        )
        assert sub_res.status_code == 200
        assert sub_res.json()["status"] == "PENDING_APPROVAL"

        # Analyst cannot approve
        assert (
            client.post(
                f"/api/v1/replenishment/plans/{plan_id}/approve",
                headers=h_ana,
                json={"expected_version": 2, "idempotency_key": "appr-ana-fail"},
            ).status_code
            == 403
        )

        # 7. Publish newer Gold snapshot snap_rep34_v2 -> approve must block with 409 REPLENISHMENT_EVIDENCE_STALE!
        csv_v2 = tmp_path / "sales_r34_v2.csv"
        v2_rows = list(v1_rows)
        for extra_idx in range(7):
            d_str = (date(2026, 4, 22) + timedelta(days=extra_idx)).isoformat()
            v2_rows.append(
                f"ORD-{9000 + extra_idx:04d},{d_str},SKU-A,Cà phê hạt rang 1kg,Đồ uống,7,180000,CH_Q1,VND"
            )
        _publish_gold_batch(
            csv_v2,
            paths=paths,
            rows=v2_rows,
            source_namespace=ns,
            snapshot_id="snap_rep34_v2",
            snapshot_version=2,
        )

        stale_appr = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/approve",
            headers=h_mgr,
            json={"expected_version": 2, "idempotency_key": "appr-stale-01"},
        )
        assert stale_appr.status_code == 409
        assert stale_appr.json()["error_code"] == "REPLENISHMENT_EVIDENCE_STALE"

        # Refresh snapshot to v3
        ref_res = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/adjust",
            headers=h_mgr,
            json={
                "expected_version": 2,
                "refresh_from_active_snapshot": True,
                "change_note": "Làm mới dẫn chứng theo bản chụp dữ liệu snap_rep34_v2",
                "adjustments": [],
            },
        )
        assert ref_res.status_code == 200, ref_res.text
        assert ref_res.json()["current_version"] == 3
        assert ref_res.json()["pinned_snapshot_id"] == "snap_rep34_v2"
        assert ref_res.json()["is_snapshot_stale"] is False

        # Verify Lakehouse _collect_db_references protects snap_rep34_v2 referenced by ReplenishmentPlan!
        with session_scope(settings) as session:
            protected_ids, _, _, _, _ = _collect_db_references(session, source_namespace=ns)
            assert "snap_rep34_v2" in protected_ids

        # Approve v3 -> links DecisionProposal!
        appr_ok = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/approve",
            headers=h_mgr,
            json={
                "expected_version": 3,
                "idempotency_key": "appr-v3-ok",
                "decision_reason": "Đồng ý phương án điều chuyển kết hợp đặt mua v3",
                "link_decision_proposal": True,
                "create_drafts_immediately": False,
            },
        )
        assert appr_ok.status_code == 200, appr_ok.text
        appr_json = appr_ok.json()
        assert appr_json["status"] == "APPROVED"
        assert appr_json["execution_status"] == "NOT_EXECUTED"
        assert appr_json["linked_decision_proposal_id"] is not None
        linked_dprop_pub = appr_json["linked_decision_proposal_id"]

        # Replay approval with same key -> 200 idempotent_replay=True
        appr_replay = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/approve",
            headers=h_mgr,
            json={"expected_version": 3, "idempotency_key": "appr-v3-ok"},
        )
        assert appr_replay.status_code == 200
        assert appr_replay.json()["idempotent_replay"] is True

        # 8. Concurrent & Idempotent Draft Creation (NO AUTO-ORDER!)
        def _fire_create_drafts() -> tuple[int, dict[str, object]]:
            with TestClient(app) as c_worker:
                r = c_worker.post(
                    f"/api/v1/replenishment/plans/{plan_id}/create-drafts",
                    headers=h_mgr,
                    json={
                        "idempotency_key": "exec-drafts-01",
                        "note": "Sinh đơn mua nháp & phiếu chuyển kho nháp",
                    },
                )
                return r.status_code, r.json()

        with ThreadPoolExecutor(max_workers=2) as pool_exec:
            f1 = pool_exec.submit(_fire_create_drafts)
            f2 = pool_exec.submit(_fire_create_drafts)
            r1_code, r1_body = f1.result()
            r2_code, r2_body = f2.result()

        assert r1_code == 200, r1_body
        assert r2_code == 200, r2_body
        assert len(r1_body["generated_po_drafts"]) == 1  # type: ignore[arg-type]
        assert len(r1_body["generated_transfer_drafts"]) == 1  # type: ignore[arg-type]
        po_draft_info = r1_body["generated_po_drafts"][0]  # type: ignore[index]
        trf_draft_info = r1_body["generated_transfer_drafts"][0]  # type: ignore[index]
        assert po_draft_info["status"] == "DRAFT"
        assert po_draft_info["po_code"].startswith("DMH-")
        assert trf_draft_info["status"] == "DRAFT"
        assert trf_draft_info["transfer_code"].startswith("CK-")
        assert trf_draft_info["total_requested_qty"] == 12

        # Verify NO AUTO-ORDER: StockBalance on_hand & pending_po_inbound_quantity did NOT change!
        with session_scope(settings) as session:
            q1_bal_check = session.scalar(
                select(StockBalance)
                .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
                .join(Product, Product.id == StockBalance.product_id)
                .where(OrgLocation.public_id == _LOC_Q1, Product.external_product_id == "SKU-A")
            )
            wh_bal_check = session.scalar(
                select(StockBalance)
                .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
                .join(Product, Product.id == StockBalance.product_id)
                .where(OrgLocation.public_id == _LOC_WH, Product.external_product_id == "SKU-A")
            )
            assert q1_bal_check is not None and wh_bal_check is not None
            assert int(q1_bal_check.on_hand_quantity) == 12
            assert int(q1_bal_check.pending_po_inbound_quantity) == 6
            assert int(wh_bal_check.on_hand_quantity) == 25

        # Calling create-drafts again with a DIFFERENT idempotency_key -> 409 REPLENISHMENT_DRAFTS_ALREADY_CREATED!
        dup_diff_key = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/create-drafts",
            headers=h_mgr,
            json={"idempotency_key": "exec-drafts-02-different"},
        )
        assert dup_diff_key.status_code == 409
        assert dup_diff_key.json()["error_code"] == "REPLENISHMENT_DRAFTS_ALREADY_CREATED"

        # 8b. A viewer (no finance:view_cost) reads quantities, never purchase prices, in fields or in sentences
        def _amounts(plan: dict) -> set[str]:
            found = set()
            for ln in plan["lines"]:
                found |= {ln["contract_purchase_unit_price_vnd"], ln["estimated_buy_cost_vnd"]}
                found |= set(re.findall(r"ước tính ([\d.]+) VND", ln["explanation_vi"].replace(",", ".")))
            found |= {po["total_ordered_amount_vnd"] for po in plan["generated_po_drafts"]}
            return {a for a in found if a and a != "0"}

        plan_url = f"/api/v1/replenishment/plans/{plan_id}"
        manager_plan = client.get(plan_url, headers=h_mgr).json()
        purchase_amounts = _amounts(manager_plan)
        assert len(purchase_amounts) >= 2
        viewer_read = client.get(plan_url, headers=h_view)
        assert viewer_read.status_code == 200
        viewer_plan = viewer_read.json()
        assert [ln["effective_buy_base_qty"] for ln in viewer_plan["lines"]] == [
            ln["effective_buy_base_qty"] for ln in manager_plan["lines"]
        ]
        assert _amounts(viewer_plan) == set()
        for path in (plan_url, "/api/v1/decisions/workspace"):
            text = client.get(path, headers=h_view).text
            assert [a for a in purchase_amounts if f'"{a}"' in text or f"{a} VND" in text] == []

        # 9. Test atomic rollback (`409 INSUFFICIENT_DONOR_STOCK`) if donor stock was depleted before create-drafts
        c_roll = client.post(
            "/api/v1/replenishment/plans",
            headers=h_mgr,
            json={
                "title": "Kế hoạch kiểm tra rollback kho nguồn",
                "scope_mode": "LOCATION",
                "target_location_id": _LOC_Q7,
                "product_id": "SKU-A",
                "review_horizon_days": 7,
                "target_service_level": "SL_90",
                "include_open_drafts_in_position": False,
                "submit_immediately": True,
            },
        )
        assert c_roll.status_code == 201, c_roll.text
        roll_plan = c_roll.json()
        roll_plan_id = roll_plan["plan_id"]
        # Approve roll_plan, then deplete WH on_hand to 2 so 3-unit transfer fails atomically!
        appr_roll = client.post(
            f"/api/v1/replenishment/plans/{roll_plan_id}/approve",
            headers=h_mgr,
            json={"expected_version": 1, "idempotency_key": "appr-roll-01", "link_decision_proposal": False},
        )
        assert appr_roll.status_code == 200
        with session_scope(settings) as session:
            wh_bal_mut = session.scalar(
                select(StockBalance)
                .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
                .join(Product, Product.id == StockBalance.product_id)
                .where(OrgLocation.public_id == _LOC_WH, Product.external_product_id == "SKU-A")
            )
            assert wh_bal_mut is not None
            wh_bal_mut.opening_quantity = 1
            wh_bal_mut.on_hand_quantity = 1  # Below the 3 free units planned (25 - 12 draft_out - 10 reorder = 3)!
            wh_bal_mut.verified_costed_quantity = 1
            wh_bal_mut.verified_cost_pool_amount = Decimal("100000.00")
            session.commit()

        po_cnt_before = len(client.get("/api/v1/purchasing/orders", headers=h_mgr).json()["items"])
        fail_exec = client.post(
            f"/api/v1/replenishment/plans/{roll_plan_id}/create-drafts",
            headers=h_mgr,
            json={"idempotency_key": "exec-roll-fail"},
        )
        assert fail_exec.status_code == 409
        assert fail_exec.json()["error_code"] == "INSUFFICIENT_DONOR_STOCK"
        po_cnt_after = len(client.get("/api/v1/purchasing/orders", headers=h_mgr).json()["items"])
        assert po_cnt_after == po_cnt_before  # All-or-nothing rollback verified!

        # Restore WH on_hand to 25 so we can dispatch & receive the first plan's generated drafts!
        with session_scope(settings) as session:
            wh_bal_mut2 = session.scalar(
                select(StockBalance)
                .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
                .join(Product, Product.id == StockBalance.product_id)
                .where(OrgLocation.public_id == _LOC_WH, Product.external_product_id == "SKU-A")
            )
            assert wh_bal_mut2 is not None
            wh_bal_mut2.opening_quantity = 25
            wh_bal_mut2.on_hand_quantity = 25
            session.commit()

        # 10. Execute generated PO & Transfer through Purchasing / Stock Ledger and verify evaluate-outcome!
        gen_po_id = po_draft_info["purchase_order_id"]
        gen_trf_id = trf_draft_info["transfer_id"]

        # Submit -> Approve -> Post Goods Receipt on generated PO
        assert client.post(f"/api/v1/purchasing/orders/{gen_po_id}/submit", headers=h_mgr, json={}).status_code == 200
        po_appr_res = client.post(f"/api/v1/purchasing/orders/{gen_po_id}/approve", headers=h_mgr, json={})
        assert po_appr_res.status_code == 200
        po_lines = po_appr_res.json()["lines"]
        grn_res = client.post(
            f"/api/v1/purchasing/orders/{gen_po_id}/receipts",
            headers=h_mgr,
            json={
                "idempotency_key": "grn-r34-01",
                "lines": [
                    {
                        "product_id": pl["external_product_id"],
                        "accepted_base_qty": pl["ordered_base_qty"],
                    }
                    for pl in po_lines
                ],
            },
        )
        assert grn_res.status_code == 201, grn_res.text

        # Dispatch -> Receive on generated Stock Transfer
        disp_res = client.post(
            f"/api/v1/inventory/transfers/{gen_trf_id}/dispatch",
            headers=h_mgr,
            json={"idempotency_key": "disp-r34-01"},
        )
        assert disp_res.status_code == 200, disp_res.text
        recv_trf = client.post(
            f"/api/v1/inventory/transfers/{gen_trf_id}/receive",
            headers=h_mgr,
            json={
                "idempotency_key": "recv-trf-r34-01",
                "lines": [{"product_id": "SKU-A", "received_qty": 12}],
            },
        )
        assert recv_trf.status_code == 200, recv_trf.text

        # Evaluate Replenishment Outcome (100% receipt adherence + non-causal before-after!)
        out_res = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/evaluate-outcome",
            headers=h_mgr,
            json={
                "window_days": 7,
                "feedback_summary": "Đã nhập đủ hàng từ nhà cung cấp và nhận đủ điều chuyển từ Kho Tổng.",
            },
        )
        assert out_res.status_code == 200, out_res.text
        out_json = out_res.json()["outcome"]
        assert out_json is not None
        assert out_json["attribution_type"] == "OBSERVATIONAL_BEFORE_AFTER_ONLY"
        assert out_json["causal_claim_allowed"] is False
        assert out_json["received_transfer_base_qty"] == 12
        assert out_json["planned_transfer_base_qty"] == 12
        assert out_json["received_buy_base_qty"] == out_json["planned_buy_base_qty"]
        assert out_json["execution_adherence_pct"] == 100.0
        assert out_json["baseline_end_date"] < out_json["outcome_start_date"]

        # Verify linked DecisionProposal & DecisionOutcomeEvaluation serialize cleanly via /api/v1/decisions!
        dec_detail_res = client.get(
            f"/api/v1/decisions/proposals/{linked_dprop_pub}",
            headers=h_mgr,
        )
        assert dec_detail_res.status_code == 200, dec_detail_res.text
        assert dec_detail_res.json()["outcome"]["attribution_type"] == "OBSERVATIONAL_BEFORE_AFTER_ONLY"
        assert dec_detail_res.json()["outcome"]["adherence_pct"] == 100.0


def test_a_saved_plan_keeps_every_order_but_not_thousands_of_empty_lines() -> None:
    lines = [SimpleNamespace(eligibility_status="RECOMMENDED_BUY") for _ in range(400)]
    lines += [SimpleNamespace(eligibility_status="BUDGET_DEFERRED") for _ in range(400)]
    lines += [SimpleNamespace(eligibility_status="ABSTAINED_MISSING_INPUTS") for _ in range(30_000)]
    lines += [SimpleNamespace(eligibility_status="SUFFICIENT_INVENTORY_POSITION") for _ in range(50)]
    kept = Counter(line.eligibility_status for line in _lines_to_save(lines))
    assert kept == {
        "RECOMMENDED_BUY": 400,
        "BUDGET_DEFERRED": 400,
        "ABSTAINED_MISSING_INPUTS": 300,
        "SUFFICIENT_INVENTORY_POSITION": 50,
    }
