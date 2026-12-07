from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from app.core.config import Settings
from app.data_pipeline.pipeline import run_medallion_pipeline
from app.modules.analytics.deep_service import query_deep_analytics
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS


def _admin_user() -> AuthUserPublic:
    return AuthUserPublic(
        id=1,
        username="admin",
        display_name="Admin",
        role="admin",
        is_admin=True,
        is_active=True,
        must_change_password=False,
        location_access_mode="ALL_LOCATIONS",
        permissions=list(ROLE_PERMISSIONS["admin"]),
    )


def _write_sales_csv(path: Path, rows: list[tuple[str, str, str, str, str, int, int, str]]) -> None:
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
    for oid, odate, pid, pname, cat, qty, price, ch in rows:
        lines.append(f"{oid},{odate},{pid},{pname},{cat},{qty},{price},{ch}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _build_gold_settings(tmp_path: Path, csv_rows: list[tuple[str, str, str, str, str, int, int, str]]) -> Settings:
    csv_path = tmp_path / "sales.csv"
    _write_sales_csv(csv_path, csv_rows)
    settings = Settings(
        api_env="development",
        database_url="",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        analytics_source_mode="gold",
        sales_default_namespace="unit_analytics_32",
    )
    res = run_medallion_pipeline(
        source_path=csv_path,
        settings=settings,
        force_new_batch=True,
        min_forecasting_days=30,
        source_namespace="unit_analytics_32",
    )
    assert res.status == "SUCCEEDED"
    return settings


def test_same_scope_distinct_orders_and_incomplete_month_comparison_guard(tmp_path: Path) -> None:
    rows: list[tuple[str, str, str, str, str, int, int, str]] = []
    # Full Sept (30 days) + Full Oct (31 days) + Partial Nov (10 days: Nov 1..10)
    d = date(2026, 9, 1)
    while d <= date(2026, 11, 10):
        ds = d.isoformat()
        # Same order_id has TWO lines across TWO categories -> tests non-duplication of distinct_orders!
        oid = f"ORD-{ds}"
        mult = 2 if d.month == 10 else 1
        rows.append((oid, ds, "SP-CF", "Cà phê Phin", "Đồ uống", 2 * mult, 50000, "Online"))
        rows.append((oid, ds, "SP-BN", "Bánh mì bơ", "Bánh ngọt", 1 * mult, 40000, "Online"))
        d += timedelta(days=1)

    settings = _build_gold_settings(tmp_path, rows)
    resp = query_deep_analytics(
        settings,
        current_user=_admin_user(),
        grain="month",
        compare_mode="previous_period",
    )

    assert resp.totals.reconciliation_verified is True
    # 30 + 31 + 10 = 71 unique orders (NOT 142 line items!)
    assert resp.totals.distinct_orders == 71
    assert resp.totals.total_records == 142
    sum_cat_orders = sum(c.orders_count for c in resp.category_breakdown)
    assert sum_cat_orders == 142 > resp.totals.distinct_orders
    assert sum(c.revenue for c in resp.category_breakdown) == resp.totals.total_revenue
    assert sum(ch.revenue for ch in resp.channel_breakdown) == resp.totals.total_revenue

    assert len(resp.grain_series) == 3
    m_sep, m_oct, m_nov = resp.grain_series
    assert m_sep.completeness_status == "COMPLETE_BUCKET"
    assert m_sep.bucket_comparison_status == "NO_COMPARISON_DATA"

    assert m_oct.completeness_status == "COMPLETE_BUCKET"
    assert m_oct.bucket_comparison_status == "COMPARABLE"
    assert m_oct.comparison_revenue == m_sep.revenue
    assert m_oct.comparison_pct_change is not None and m_oct.comparison_pct_change > 100.0

    # Partial November (10/30 days) MUST NOT be compared as a full month!
    assert m_nov.expected_calendar_days == 30
    assert m_nov.in_scope_days == 10
    assert m_nov.completeness_status == "PARTIAL_BUCKET"
    assert m_nov.bucket_comparison_status == "INCOMPLETE_CURRENT_BUCKET"
    assert m_nov.comparison_pct_change is None


def test_abc_xyz_thresholds_sales_absence_caveat_and_short_window(tmp_path: Path) -> None:
    rows: list[tuple[str, str, str, str, str, int, int, str]] = []
    start = date(2026, 10, 1)
    # 20 calendar days:
    # SP-A: sold every day, 10 * 100,000 = 1,000,000/day -> 20,000,000 (~85.1%) -> AX
    # SP-B: sold 12 of 20 days, 5 * 50,000 = 250,000 -> 3,000,000 (~12.8%) -> BY
    # SP-C: sold 1 of 20 days, 1 * 500,000 = 500,000 (~2.1%) -> CZ
    for i in range(20):
        ds = (start + timedelta(days=i)).isoformat()
        rows.append((f"OA-{i}", ds, "SP-A", "Hạt điều rang", "Thực phẩm", 10, 100000, "Tại quầy"))
        if i % 2 == 0 or i < 4:  # 12 days
            rows.append((f"OB-{i}", ds, "SP-B", "Trà ô long", "Đồ uống", 5, 50000, "Online"))
        if i == 0:
            rows.append(("OC-0", ds, "SP-C", "Hộp quà tết", "Quà tặng", 1, 500000, "Tại quầy"))

    settings = _build_gold_settings(tmp_path, rows)
    resp = query_deep_analytics(settings, current_user=_admin_user())
    pareto = resp.pareto_abc_xyz

    assert pareto.thresholds.policy_version == "abc-xyz-v1.0"
    assert pareto.thresholds.abc_a_cumulative_pct == 80.0
    assert pareto.thresholds.abc_b_cumulative_pct == 95.0
    assert "không tự suy diễn là hết hàng tồn kho" in pareto.thresholds.sales_absence_caveat
    assert (
        pareto.class_a_revenue_vnd
        + pareto.class_b_revenue_vnd
        + pareto.class_c_revenue_vnd
        == resp.totals.total_revenue
    )

    by_id = {it.product_id: it for it in pareto.items}
    assert by_id["SP-A"].abc_class == "A"
    assert by_id["SP-A"].xyz_class == "X"
    assert by_id["SP-A"].combined_class == "AX"
    assert by_id["SP-B"].abc_class == "B"
    assert by_id["SP-C"].abc_class == "C"
    assert by_id["SP-C"].xyz_class == "Z"
    assert by_id["SP-C"].combined_class == "CZ"

    # Short 5-day window must mark XYZ as INSUFFICIENT_WINDOW (< 14 days)
    short_resp = query_deep_analytics(
        settings,
        current_user=_admin_user(),
        start_date=date(2026, 10, 1),
        end_date=date(2026, 10, 5),
    )
    assert all(it.xyz_class == "INSUFFICIENT_WINDOW" for it in short_resp.pareto_abc_xyz.items)


def test_exact_price_volume_assortment_waterfall_and_seasonality(tmp_path: Path) -> None:
    rows: list[tuple[str, str, str, str, str, int, int, str]] = []
    # Period 1: Oct 1..14 (14 days)
    for i in range(14):
        ds = (date(2026, 10, 1) + timedelta(days=i)).isoformat()
        rows.append((f"P1-C-{i}", ds, "SP-CONT", "Cà phê sữa", "Đồ uống", 4, 50000, "Online"))
        rows.append((f"P1-D-{i}", ds, "SP-DROP", "Trà đào cũ", "Đồ uống", 2, 30000, "Tại quầy"))

    # Period 2: Oct 15..28 (14 days): SP-CONT increases BOTH qty (4->6) and price (50k->60k), SP-DROP stops, SP-NEW launches!
    for i in range(14):
        d_cur = date(2026, 10, 15) + timedelta(days=i)
        ds = d_cur.isoformat()
        weekend_bonus = 2 if d_cur.weekday() >= 5 else 0
        rows.append((f"P2-C-{i}", ds, "SP-CONT", "Cà phê sữa", "Đồ uống", 6 + weekend_bonus, 60000, "Online"))
        rows.append((f"P2-N-{i}", ds, "SP-NEW", "Cold Brew Mới", "Đồ uống", 3, 70000, "Online"))

    settings = _build_gold_settings(tmp_path, rows)
    resp = query_deep_analytics(
        settings,
        current_user=_admin_user(),
        start_date=date(2026, 10, 15),
        end_date=date(2026, 10, 28),
        compare_mode="previous_period",
    )

    vd = resp.variance_decomposition
    assert vd.status == "COMPUTED"
    assert vd.interpretation_type == "ARITHMETIC_ACCOUNTING_BRIDGE"
    assert "không phải kết luận nguyên nhân nhân quả" in vd.non_causal_disclaimer
    assert vd.reconciles_exact is True
    assert vd.previous_revenue_vnd is not None
    assert vd.volume_effect_vnd is not None and vd.volume_effect_vnd > 0
    assert vd.price_effect_vnd is not None and vd.price_effect_vnd > 0
    assert vd.new_items_effect_vnd == 14 * 3 * 70000
    assert vd.dropped_items_effect_vnd == -(14 * 2 * 30000)
    assert (
        vd.previous_revenue_vnd
        + vd.volume_effect_vnd
        + vd.price_effect_vnd
        + vd.new_items_effect_vnd
        + vd.dropped_items_effect_vnd
        == vd.current_revenue_vnd
    )
    assert vd.price_volume_waterfall[-1].running_total_vnd == vd.current_revenue_vnd
    assert vd.category_bridge[-1].running_total_vnd == vd.current_revenue_vnd

    # Seasonality & additive decomposition check
    seas = resp.seasonality
    assert seas.status == "COMPUTED"
    assert len(seas.weekday_profile) == 7
    assert seas.benchmarks is not None
    assert seas.benchmarks.daily_mean_revenue_vnd > 0
    for pt in seas.decomposition_series:
        assert pt.actual_revenue_vnd == pt.trend_7d_vnd + pt.seasonal_dow_vnd + pt.residual_vnd
