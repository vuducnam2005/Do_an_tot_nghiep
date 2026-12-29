"""Regression tests for Phase C UI-audit backend fixes (BUG-UI-002, 015, 022, 024, 026)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import secrets
import time

from alembic import command
from alembic.config import Config
import duckdb
import pytest
from sqlalchemy import create_engine, pool, text
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings
from app.data_pipeline.gold_manifest import ResolvedGoldSnapshot
from app.data_pipeline.schemas import GoldDatasetArtifact, LineageRecord
from app.db.session import session_scope
from app.ml.scoped import extract_snapshot_series_catalog
from app.modules.audit.writer import record_central_audit_event, verify_central_audit_chain
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.commerce.map_service import _dedup_address_signature
from app.modules.commerce.media_utils import (
    CachedMediaEntry,
    build_media_etag,
    check_etag_not_modified,
    get_cached_media_entry,
    invalidate_media_cache,
    set_cached_media_entry,
)
from app.modules.commerce.models import CommerceShippingPolicy
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.commerce.shipping_service import serialize_shipping_policy
from app.modules.ops.telemetry import EXPECTED_ALEMBIC_HEAD
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)


def test_shipping_policy_summary_vi_preserves_vietnamese_comma() -> None:
    assert EXPECTED_ALEMBIC_HEAD == "20270121_0079"
    now = datetime.now(timezone.utc)
    pol = CommerceShippingPolicy(
        public_id="spol_test1234",
        source_namespace="default",
        version_number=1,
        is_active=True,
        policy_name="Chính sách giao hàng tiêu chuẩn Hà Nội",
        distance_basis="HAVERSINE_GEODESIC",
        free_radius_m=3000,
        step_distance_m=1000,
        fee_per_step_vnd=Decimal("5000"),
        rounding_mode="CEIL",
        max_delivery_distance_m=25000,
        pickup_fee_vnd=Decimal("0"),
        quote_ttl_seconds=900,
        notes_vi="Ghi chú",
        effective_from=now,
        created_at=now,
    )
    out = serialize_shipping_policy(pol)
    assert "≤ 3 km" in out["summary_vi"]
    assert "5.000 ₫/km, làm tròn lên." in out["summary_vi"]
    assert ". làm tròn lên" not in out["summary_vi"]


def test_address_dedup_signature_merges_near_duplicate_admin_prefixes() -> None:
    curated = "Số 100 Đường Cầu Giấy, Phường Quan Hoa, Quận Cầu Giấy, Thành phố Hà Nội"
    photon = "Số 100 Cầu Giấy, Quan Hoa, Cầu Giấy, Hà Nội"
    different = "Số 102 Cầu Giấy, Quan Hoa, Cầu Giấy, Hà Nội"
    assert _dedup_address_signature(curated) == _dedup_address_signature(photon)
    assert _dedup_address_signature(curated) != _dedup_address_signature(different)


def test_media_metadata_cache_etag_and_catalog_invalidation(tmp_path: Path) -> None:
    invalidate_media_cache()
    settings = Settings(commerce_storage_dir=tmp_path)
    entry = CachedMediaEntry(
        storage_relpath="products/a.webp",
        thumbnail_relpath="products/a_thumb.webp",
        mime_type="image/webp",
        sha256_hex="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
        is_public_online=True,
    )
    set_cached_media_entry(settings, source_namespace="ns_a", media_id="cmed_0123456789abcdef", entry=entry)
    assert get_cached_media_entry(settings, source_namespace="ns_a", media_id="cmed_0123456789abcdef") == entry

    etag = build_media_etag(entry.sha256_hex, "thumb")
    assert check_etag_not_modified(etag, etag) is True
    assert check_etag_not_modified(f"W/{etag}", etag) is True
    assert check_etag_not_modified('"other-thumb"', etag) is False

    invalidate_catalog_cache("ns_a")
    assert get_cached_media_entry(settings, source_namespace="ns_a", media_id="cmed_0123456789abcdef") is None


def test_empty_snapshot_catalog_avoids_dataframe_copy_storm(tmp_path: Path) -> None:
    gold_dir = tmp_path / "gold"
    gold_dir.mkdir(parents=True, exist_ok=True)
    daily_pq = gold_dir / "daily_revenue.parquet"
    prod_pq = gold_dir / "product_performance.parquet"
    summary_pq = gold_dir / "sales_summary.parquet"

    con = duckdb.connect(":memory:")
    con.execute(
        f"COPY (SELECT CAST(NULL AS DATE) AS date, 0::BIGINT AS revenue, 0::BIGINT AS order_count, 0::BIGINT AS quantity_sold WHERE 1=0) "
        f"TO '{daily_pq.as_posix()}' (FORMAT PARQUET)"
    )
    con.execute(
        f"COPY (SELECT '' AS product_id, '' AS product_name, '' AS category, 0::BIGINT AS total_quantity_sold, 0::BIGINT AS total_revenue, 0::BIGINT AS order_count WHERE 1=0) "
        f"TO '{prod_pq.as_posix()}' (FORMAT PARQUET)"
    )
    con.execute(
        f"COPY (SELECT CAST(NULL AS DATE) AS period_start, CAST(NULL AS DATE) AS period_end, 0::BIGINT AS total_revenue, 0::BIGINT AS total_orders, 0::BIGINT AS total_quantity_sold, 0::BIGINT AS total_valid_records) "
        f"TO '{summary_pq.as_posix()}' (FORMAT PARQUET)"
    )
    con.close()

    manifest = LineageRecord(
        manifest_version=2,
        gold_run_id="gold_empty_test",
        silver_run_id="silver_empty_test",
        bronze_batch_id="batch_empty_test",
        source_name="empty_ns",
        source_checksum_sha256="0" * 64,
        data_classification="DEMO_SYNTHETIC_DATA",
        published_at=datetime.now(timezone.utc),
        gold_checks_passed=True,
        source_namespace="empty_ns",
        snapshot_id="gold_empty_test",
        snapshot_version=1,
        datasets=[
            GoldDatasetArtifact(
                dataset_name="sales_summary",
                parquet_relpath="sales_summary.parquet",
                row_count=1,
                schema_columns=["total_revenue", "total_orders"],
                status="PUBLISHED",
                sha256=hashlib.sha256(summary_pq.read_bytes()).hexdigest(),
            ),
            GoldDatasetArtifact(
                dataset_name="daily_revenue",
                parquet_relpath="daily_revenue.parquet",
                row_count=0,
                schema_columns=["date", "revenue", "order_count", "quantity_sold"],
                status="PUBLISHED",
                sha256=hashlib.sha256(daily_pq.read_bytes()).hexdigest(),
            ),
            GoldDatasetArtifact(
                dataset_name="product_performance",
                parquet_relpath="product_performance.parquet",
                row_count=0,
                schema_columns=["product_id", "product_name", "category"],
                status="PUBLISHED",
                sha256=hashlib.sha256(prod_pq.read_bytes()).hexdigest(),
            ),
        ],
    )
    snap = ResolvedGoldSnapshot(
        manifest=manifest,
        manifest_version=2,
        version_dir=gold_dir,
        summary_parquet=summary_pq,
        daily_parquet=daily_pq,
        product_parquet=prod_pq,
        category_parquet=None,
        forecasting_parquet=None,
        silver_valid_parquet=None,
        silver_rejected_parquet=None,
    )
    settings = Settings(database_url="")
    t0 = time.perf_counter()
    for _ in range(5):
        cat = extract_snapshot_series_catalog(snap, settings=settings, allow_empty=True)
        assert cat.store_observed_days == 0
        assert cat.overall_series.total_revenue_vnd == 0
    elapsed = time.perf_counter() - t0
    assert elapsed < 1.0


def test_migration_0058_allows_deleting_retired_user_without_mutating_immutable_audit() -> None:
    raw_base = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_base:
        pytest.skip("TEST_DATABASE_URL not configured")
    target = validate_test_database_url(raw_base, raw_app_url=os.getenv("DATABASE_URL", ""))
    run_id = secrets.token_hex(6)
    registry = OwnedSchemaRegistry()
    eng = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema: str | None = None
    try:
        api_dir = Path(__file__).resolve().parents[2]
        with eng.connect() as conn:
            schema = create_owned_test_schema(
                conn,
                target=target,
                registry=registry,
                run_id=run_id,
                prefix="sales_test_",
            )
            cfg = Config(str(api_dir / "alembic.ini"))
            cfg.set_main_option("script_location", str(api_dir / "migrations"))
            cfg.attributes["connection"] = conn
            cfg.attributes["database_url"] = target.dsn
            cfg.attributes["target_schema"] = schema
            cfg.attributes["skip_logging_config"] = True
            command.upgrade(cfg, "head")
            conn.commit()

        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema)
        settings = Settings(database_url=scoped_dsn, sales_default_namespace="audit_fk_ns")
        with session_scope(settings) as session:
            temp_user = AuthUser(
                username="temp_viewer_retire",
                display_name="Tài khoản kiểm thử thu hồi",
                password_hash=hash_password("TempViewerPass#2026!"),
                role="viewer",
                is_admin=False,
                is_active=True,
            )
            session.add(temp_user)
            session.flush()
            ev = record_central_audit_event(
                session,
                source_namespace="audit_fk_ns",
                event_domain="AUTH",
                event_action="USER_LOGIN",
                summary_vi="Đăng nhập tài khoản tạm thời.",
                actor_user_id=temp_user.id,
                actor_username=temp_user.username,
                actor_role=temp_user.role,
            )
            session.commit()
            uid = int(temp_user.id)
            ev_id = int(ev.id)

        with session_scope(settings) as session:
            session.execute(text("DELETE FROM auth_users WHERE id = :uid"), {"uid": uid})
            session.commit()

        with session_scope(settings) as session:
            kept_actor_id = session.execute(
                text("SELECT actor_user_id FROM central_audit_events WHERE id = :eid"),
                {"eid": ev_id},
            ).scalar_one()
            assert int(kept_actor_id) == uid

            with pytest.raises(DBAPIError) as exc_upd:
                session.execute(
                    text("UPDATE central_audit_events SET summary_vi = 'tamper' WHERE id = :eid"),
                    {"eid": ev_id},
                )
            assert "CENTRAL_AUDIT_APPEND_ONLY_IMMUTABLE" in str(exc_upd.value)
            session.rollback()

            ok, count, broken = verify_central_audit_chain(session, source_namespace="audit_fk_ns")
            assert ok is True
            assert count == 1
            assert broken is None
    finally:
        if schema is not None:
            with eng.connect() as conn:
                drop_owned_test_schema(
                    conn,
                    target=target,
                    registry=registry,
                    schema_name=schema,
                    run_id=run_id,
                )
                conn.commit()
        eng.dispose()


def test_branch_listings_endpoint_default_limit_covers_all_online_products() -> None:
    import inspect

    from app.modules.commerce.admin_router import admin_list_branch_listings_endpoint

    sig = inspect.signature(admin_list_branch_listings_endpoint)
    limit_param = sig.parameters["limit"]
    assert limit_param.default.default >= 2000

