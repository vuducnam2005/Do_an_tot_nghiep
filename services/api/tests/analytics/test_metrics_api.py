from __future__ import annotations

import csv
from datetime import date
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.ai.context_builder import build_ai_context_from_report_preview, build_ai_context_with_json
from app.core.config import Settings, get_settings
from app.data_pipeline.pipeline import run_medallion_pipeline
from app.main import app
from app.modules.analytics.repository import resolve_analytics_repository
from app.modules.auth.dependencies import require_business_user
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS, UserRole


def _make_user(role: UserRole) -> AuthUserPublic:
    return AuthUserPublic(
        id=101,
        username=f"test_{role}",
        display_name=f"User {role}",
        role=role,
        is_admin=role == "admin",
        is_active=True,
        must_change_password=False,
        permissions=list(ROLE_PERMISSIONS[role]),
    )


def _write_sample_sales_csv(csv_path: Path, *, include_channel: bool = True) -> None:
    """Write deterministic multi-item/multi-category/multi-year sales CSV for metric parity tests."""
    rows = [
        # 2025 same-period comparison baseline (2025-11-10..2025-11-12)
        ["ORD-Y25-1", "2025-11-10", "P-A1", "Trà xanh 500ml", "Đồ uống", "2", "15000", "Tại cửa hàng"],
        ["ORD-Y25-2", "2025-11-12", "P-B1", "Bánh quy bơ", "Bánh kẹo", "1", "40000", "Trực tuyến"],
        # Previous period (2026-11-04..2026-11-09) — partial days active
        ["ORD-PREV-1", "2026-11-05", "P-A1", "Trà xanh 500ml", "Đồ uống", "3", "15000", "Tại cửa hàng"],
        # Current window (2026-11-10..2026-11-12)
        # ORD-CUR-1 spans TWO categories & TWO products -> must count as 1 distinct order overall!
        ["ORD-CUR-1", "2026-11-10", "P-A1", "Trà xanh 500ml", "Đồ uống", "2", "15000", "Trực tuyến"],
        ["ORD-CUR-1", "2026-11-10", "P-B1", "Bánh quy bơ", "Bánh kẹo", "1", "50000", "Trực tuyến"],
        # 2026-11-11 intentionally missing to test calendar fill & missing_days_count
        ["ORD-CUR-2", "2026-11-12", "P-A1", "Trà xanh 500ml", "Đồ uống", "4", "15000", "Giao hàng"],
    ]
    headers = [
        "order_id",
        "order_date",
        "product_id",
        "product_name",
        "category",
        "quantity",
        "unit_price",
    ]
    if include_channel:
        headers.append("channel")

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row if include_channel else row[:-1])


@pytest.fixture
def gold_client(tmp_path: Path) -> Iterator[tuple[TestClient, Settings]]:
    source_csv = tmp_path / "source_sales.csv"
    _write_sample_sales_csv(source_csv, include_channel=True)

    settings = Settings(
        data_source_path=source_csv,
        analytics_source_mode="gold",
        sales_default_namespace="test_metrics_ns",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
    )
    run_medallion_pipeline(
        source_path=source_csv,
        settings=settings,
        data_classification="DEMO_SYNTHETIC_DATA",
        min_forecasting_days=1,
    )

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[require_business_user] = lambda: _make_user("analyst")
    try:
        with TestClient(app) as client:
            yield client, settings
    finally:
        app.dependency_overrides.clear()


def test_metric_definitions_and_auth_guards(gold_client: tuple[TestClient, Settings]) -> None:
    client, _ = gold_client

    res = client.get("/api/v1/metrics/definitions")
    assert res.status_code == 200
    body = res.json()
    assert body["registry_version"] == "1.0.0"
    assert body["source_layer"] == "gold_parquet"
    assert body["snapshot_id"]
    assert body["available_channels"] == ["Giao hàng", "Trực tuyến", "Tại cửa hàng"]
    assert body["available_categories"] == ["Bánh kẹo", "Đồ uống"]

    defs = {item["metric_id"]: item for item in body["definitions"]}
    assert set(defs.keys()) == {
        "gross_revenue",
        "distinct_orders",
        "units_sold",
        "average_order_value",
        "total_cogs",
        "gross_profit",
        "gross_margin_pct",
        "cost_coverage_pct",
        "returned_revenue",
        "net_revenue",
        "cogs_after_returns",
        "gross_profit_after_returns",
    }
    assert defs["gross_revenue"]["null_policy"] == "ZERO_WHEN_EMPTY"
    assert defs["average_order_value"]["null_policy"] == "NULL_WHEN_ZERO_DENOMINATOR"
    assert defs["gross_profit"]["null_policy"] == "NULL_WHEN_COST_UNAVAILABLE"

    # Unauthenticated access must fail closed with 401
    app.dependency_overrides.pop(require_business_user, None)
    unauth = client.get("/api/v1/metrics/definitions")
    assert unauth.status_code == 401
    unauth_query = client.post("/api/v1/metrics/query", json={})
    assert unauth_query.status_code == 401

    # Viewer role IS permitted analytics:view
    app.dependency_overrides[require_business_user] = lambda: _make_user("viewer")
    viewer_res = client.get("/api/v1/metrics/definitions")
    assert viewer_res.status_code == 200


@pytest.mark.parametrize(
    ("start_date", "end_date", "category"),
    [
        (None, None, None),
        ("2026-11-10", "2026-11-12", None),
        ("2026-11-10", "2026-11-12", "Đồ uống"),
    ],
)
def test_cross_consumer_metric_parity_gold_analytics_reports_and_ai(
    gold_client: tuple[TestClient, Settings],
    start_date: str | None,
    end_date: str | None,
    category: str | None,
) -> None:
    """Dashboard/Analytics, Reports, AI Context, and Metric Query API must agree exactly."""
    client, settings = gold_client

    query_filters: dict[str, str] = {}
    params: dict[str, str] = {}
    if start_date:
        query_filters["start_date"] = start_date
        params["start_date"] = start_date
    if end_date:
        query_filters["end_date"] = end_date
        params["end_date"] = end_date
    if category:
        query_filters["category"] = category
        params["category"] = category

    metric_res = client.post("/api/v1/metrics/query", json={"filters": query_filters})
    assert metric_res.status_code == 200
    m_body = metric_res.json()

    analytics_res = client.get("/api/v1/analytics/overview", params=params)
    assert analytics_res.status_code == 200
    a_body = analytics_res.json()

    daily_report_res = client.get(
        "/api/v1/reports/preview",
        params={"report_type": "daily_revenue", **params},
    )
    assert daily_report_res.status_code == 200
    dr_body = daily_report_res.json()

    prod_report_res = client.get(
        "/api/v1/reports/preview",
        params={"report_type": "product_performance", **params},
    )
    assert prod_report_res.status_code == 200
    pr_body = prod_report_res.json()

    assert m_body["source_fingerprint"] == a_body["source_fingerprint"]
    assert m_body["metrics"]["gross_revenue"]["value"] == a_body["total_revenue"]
    assert m_body["metrics"]["distinct_orders"]["value"] == a_body["total_orders"]
    assert m_body["metrics"]["units_sold"]["value"] == a_body["total_units_sold"]
    assert m_body["metrics"]["average_order_value"]["value"] == a_body["average_order_value"]

    assert dr_body["summary"]["total_revenue"] == m_body["metrics"]["gross_revenue"]["value"]
    assert dr_body["summary"]["total_distinct_orders"] == m_body["metrics"]["distinct_orders"]["value"]
    assert dr_body["summary"]["total_units_sold"] == m_body["metrics"]["units_sold"]["value"]
    assert dr_body["summary"]["average_order_value"] == m_body["metrics"]["average_order_value"]["value"]

    assert pr_body["summary"]["total_revenue"] == m_body["metrics"]["gross_revenue"]["value"]
    assert pr_body["summary"]["total_distinct_orders"] == m_body["metrics"]["distinct_orders"]["value"]
    assert pr_body["summary"]["total_units_sold"] == m_body["metrics"]["units_sold"]["value"]
    assert pr_body["summary"]["average_order_value"] == m_body["metrics"]["average_order_value"]["value"]

    # AI context builder parity + metric_references
    repo = resolve_analytics_repository(settings)
    analytics_obj = repo.get_business_analytics(
        start_date=date.fromisoformat(start_date) if start_date else None,
        end_date=date.fromisoformat(end_date) if end_date else None,
        category=category,
    )
    ai_ctx, _ = build_ai_context_with_json(analytics_obj)
    assert ai_ctx.metric_registry_version == "1.0.0"
    refs_by_id = {ref.metric_id: ref for ref in ai_ctx.metric_references}
    assert refs_by_id["gross_revenue"].value == m_body["metrics"]["gross_revenue"]["value"]
    assert refs_by_id["distinct_orders"].value == m_body["metrics"]["distinct_orders"]["value"]
    assert refs_by_id["units_sold"].value == m_body["metrics"]["units_sold"]["value"]
    assert refs_by_id["average_order_value"].value == m_body["metrics"]["average_order_value"]["value"]

    # Report AI context builder also emits exact metric_references for sales reports
    from app.modules.analytics.reports_service import build_report_preview

    preview_obj = build_report_preview(
        settings,
        report_type="daily_revenue",
        start_date=analytics_obj.applied_filters.start_date,
        end_date=analytics_obj.applied_filters.end_date,
        category=category,
    )
    report_ai_ctx, _ = build_ai_context_from_report_preview(preview_obj)
    rep_refs = {ref.metric_id: ref for ref in report_ai_ctx.metric_references}
    assert rep_refs["distinct_orders"].value == m_body["metrics"]["distinct_orders"]["value"]


def test_distinct_orders_never_double_counted_across_overlapping_groups_and_grains(
    gold_client: tuple[TestClient, Settings],
) -> None:
    client, _ = gold_client

    # In 2026-11-10..2026-11-12: ORD-CUR-1 (2 categories, 2 products) + ORD-CUR-2 = 2 distinct orders total
    res = client.post(
        "/api/v1/metrics/query",
        json={
            "grain": "week",
            "filters": {"start_date": "2026-11-10", "end_date": "2026-11-12"},
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["metrics"]["gross_revenue"]["value"] == 140000
    assert body["metrics"]["distinct_orders"]["value"] == 2
    assert body["metrics"]["units_sold"]["value"] == 7
    assert body["metrics"]["average_order_value"]["value"] == 70000
    assert len(body["series"]) == 1
    assert body["series"][0]["values"]["distinct_orders"] == 2

    # Month grain across Nov 2026 has ORD-PREV-1 + ORD-CUR-1 + ORD-CUR-2 = 3 distinct orders
    month_res = client.post(
        "/api/v1/metrics/query",
        json={
            "grain": "month",
            "filters": {"start_date": "2026-11-01", "end_date": "2026-11-30"},
        },
    )
    assert month_res.status_code == 200
    m_body = month_res.json()
    assert m_body["metrics"]["distinct_orders"]["value"] == 3
    assert m_body["series"][0]["values"]["distinct_orders"] == 3


def test_comparisons_zero_denominator_missing_days_and_channel_filters(
    gold_client: tuple[TestClient, Settings],
) -> None:
    client, _ = gold_client

    # 1. Same-period last year (2026-11-10..2026-11-12 vs 2025-11-10..2025-11-12)
    yoy = client.post(
        "/api/v1/metrics/query",
        json={
            "grain": "day",
            "filters": {"start_date": "2026-11-10", "end_date": "2026-11-12"},
            "compare_mode": "same_period_last_year",
            "fill_missing_days": True,
        },
    )
    assert yoy.status_code == 200
    y_body = yoy.json()
    assert y_body["expected_days"] == 3
    assert y_body["observed_days"] == 2
    assert y_body["missing_days_count"] == 1
    assert len(y_body["series"]) == 3
    assert y_body["series"][1]["is_missing_day"] is True
    assert y_body["series"][1]["values"]["gross_revenue"] == 0
    assert y_body["series"][1]["values"]["average_order_value"] is None

    rev_comp = y_body["metrics"]["gross_revenue"]["comparison"]
    assert rev_comp["comparison_status"] == "READY"
    assert rev_comp["previous_value"] == 70000
    assert rev_comp["delta"] == 70000
    assert rev_comp["pct_change"] == 100.0
    assert rev_comp["pct_change_status"] == "COMPUTED"

    # 2. Previous period where comparison window has 0 orders -> ZERO_DENOMINATOR
    prev_zero = client.post(
        "/api/v1/metrics/query",
        json={
            "filters": {"start_date": "2026-11-01", "end_date": "2026-11-03"},
            "compare_mode": "previous_period",
        },
    )
    assert prev_zero.status_code == 200
    pz_body = prev_zero.json()
    assert pz_body["metrics"]["gross_revenue"]["value"] == 0
    assert pz_body["metrics"]["average_order_value"]["value"] is None
    assert pz_body["metrics"]["average_order_value"]["null_reason"] == "ZERO_DENOMINATOR"
    assert pz_body["metrics"]["gross_revenue"]["comparison"]["pct_change"] is None
    assert pz_body["metrics"]["gross_revenue"]["comparison"]["pct_change_status"] == "ZERO_DENOMINATOR"

    # 3. Insufficient history when comparison window ends before dataset start_date (2025-11-10)
    insuff = client.post(
        "/api/v1/metrics/query",
        json={
            "filters": {"start_date": "2025-11-10", "end_date": "2025-11-12"},
            "compare_mode": "previous_period",
        },
    )
    assert insuff.status_code == 200
    assert insuff.json()["metrics"]["gross_revenue"]["comparison"]["comparison_status"] == "INSUFFICIENT_HISTORY"

    # 4. Channel & product_id dimensions
    chan_res = client.post(
        "/api/v1/metrics/query",
        json={
            "filters": {
                "start_date": "2026-11-10",
                "end_date": "2026-11-12",
                "channel": "Trực tuyến",
                "product_id": "P-A1",
            }
        },
    )
    assert chan_res.status_code == 200
    assert chan_res.json()["metrics"]["gross_revenue"]["value"] == 30000
    assert chan_res.json()["metrics"]["distinct_orders"]["value"] == 1


def test_validation_rejects_arbitrary_expressions_and_missing_channel_column(
    tmp_path: Path,
) -> None:
    csv_no_channel = tmp_path / "no_channel.csv"
    _write_sample_sales_csv(csv_no_channel, include_channel=False)
    settings = Settings(data_source_path=csv_no_channel, analytics_source_mode="csv")

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[require_business_user] = lambda: _make_user("analyst")
    try:
        with TestClient(app) as client:
            # Unknown field / arbitrary formula expression must fail closed with 422
            bad_expr = client.post(
                "/api/v1/metrics/query",
                json={"formula": "1+1", "metric_ids": ["gross_revenue"]},
            )
            assert bad_expr.status_code == 422

            # Unsupported channel dimension must fail closed with 422 INVALID_METRIC_QUERY
            bad_chan = client.post(
                "/api/v1/metrics/query",
                json={"filters": {"channel": "Trực tuyến"}},
            )
            assert bad_chan.status_code == 422
            assert bad_chan.json()["error_code"] == "INVALID_METRIC_QUERY"

            # fill_missing_days on non-day grain rejected cleanly
            bad_fill = client.post(
                "/api/v1/metrics/query",
                json={"grain": "month", "fill_missing_days": True},
            )
            assert bad_fill.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_csv_repository_parity_grains_and_partial_coverage(tmp_path: Path) -> None:
    csv_with_channel = tmp_path / "with_channel.csv"
    _write_sample_sales_csv(csv_with_channel, include_channel=True)
    settings = Settings(data_source_path=csv_with_channel, analytics_source_mode="csv")

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[require_business_user] = lambda: _make_user("analyst")
    try:
        with TestClient(app) as client:
            m_res = client.post(
                "/api/v1/metrics/query",
                json={
                    "grain": "year",
                    "filters": {"start_date": "2025-11-10", "end_date": "2026-11-12"},
                },
            )
            a_res = client.get(
                "/api/v1/analytics/overview",
                params={"start_date": "2025-11-10", "end_date": "2026-11-12"},
            )
            assert m_res.status_code == 200
            assert a_res.status_code == 200
            m_body = m_res.json()
            a_body = a_res.json()
            assert m_body["source_layer"] == "csv"
            assert m_body["metrics"]["gross_revenue"]["value"] == a_body["total_revenue"]
            assert m_body["metrics"]["distinct_orders"]["value"] == a_body["total_orders"]
            assert m_body["metrics"]["units_sold"]["value"] == a_body["total_units_sold"]
            assert m_body["metrics"]["average_order_value"]["value"] == a_body["average_order_value"]
            assert len(m_body["series"]) == 2  # 2025 & 2026

            # Partial coverage check: window 2025-11-11..2025-11-13 -> previous period 2025-11-08..2025-11-10
            # (dataset starts at 2025-11-10, so only 1/3 days is in bounds -> PARTIAL_COVERAGE)
            partial = client.post(
                "/api/v1/metrics/query",
                json={
                    "filters": {"start_date": "2025-11-11", "end_date": "2025-11-13"},
                    "compare_mode": "previous_period",
                },
            )
            assert partial.status_code == 200
            comp = partial.json()["metrics"]["gross_revenue"]["comparison"]
            assert comp["comparison_status"] == "PARTIAL_COVERAGE"
            assert comp["expected_days"] == 3
            assert comp["coverage_ratio"] == pytest.approx(0.3333, abs=0.001)
    finally:
        app.dependency_overrides.clear()


def test_overview56_comparison_series_and_overview_channel_product_parity(
    gold_client: tuple[TestClient, Settings],
) -> None:
    client, _ = gold_client

    # 1. Comparison series populated when compare_mode != "none" and overlaps data
    yoy = client.post(
        "/api/v1/metrics/query",
        json={
            "grain": "day",
            "filters": {"start_date": "2026-11-10", "end_date": "2026-11-12"},
            "compare_mode": "same_period_last_year",
            "fill_missing_days": True,
        },
    )
    assert yoy.status_code == 200
    y_body = yoy.json()
    assert len(y_body["series"]) == 3
    assert len(y_body["comparison_series"]) == 3
    assert [pt["bucket_start"] for pt in y_body["comparison_series"]] == [
        "2025-11-10",
        "2025-11-11",
        "2025-11-12",
    ]
    assert y_body["comparison_series"][0]["values"]["gross_revenue"] == 30000
    assert y_body["comparison_series"][1]["is_missing_day"] is True
    assert y_body["comparison_series"][1]["values"]["gross_revenue"] == 0
    assert y_body["comparison_series"][2]["values"]["gross_revenue"] == 40000

    # 2. compare_mode == "none" leaves comparison_series empty
    no_comp = client.post(
        "/api/v1/metrics/query",
        json={
            "grain": "day",
            "filters": {"start_date": "2026-11-10", "end_date": "2026-11-12"},
            "compare_mode": "none",
        },
    )
    assert no_comp.status_code == 200
    assert no_comp.json()["comparison_series"] == []

    # 3. GET /api/v1/analytics/overview supports channel & product_id with exact Metric Query parity
    overview_unfiltered = client.get("/api/v1/analytics/overview")
    assert overview_unfiltered.status_code == 200
    ou = overview_unfiltered.json()
    assert ou["available_channels"] == ["Giao hàng", "Trực tuyến", "Tại cửa hàng"]

    overview_filtered = client.get(
        "/api/v1/analytics/overview",
        params={
            "start_date": "2026-11-10",
            "end_date": "2026-11-12",
            "channel": "Trực tuyến",
            "product_id": "P-A1",
        },
    )
    assert overview_filtered.status_code == 200
    of = overview_filtered.json()
    assert of["applied_filters"] == {
        "start_date": "2026-11-10",
        "end_date": "2026-11-12",
        "category": None,
        "product_id": "P-A1",
        "channel": "Trực tuyến",
        "location_id": None,
    }
    assert of["total_revenue"] == 30000
    assert of["total_orders"] == 1
    assert [p["product_id"] for p in of["product_breakdown"]] == ["P-A1"]
    assert [c["category"] for c in of["category_breakdown"]] == ["Đồ uống"]


def test_overview56_overview_missing_channel_column_fails_closed(tmp_path: Path) -> None:
    csv_no_channel = tmp_path / "no_channel_overview.csv"
    _write_sample_sales_csv(csv_no_channel, include_channel=False)
    settings = Settings(data_source_path=csv_no_channel, analytics_source_mode="csv")

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[require_business_user] = lambda: _make_user("analyst")
    try:
        with TestClient(app) as client:
            ok_res = client.get("/api/v1/analytics/overview", params={"product_id": "P-A1"})
            assert ok_res.status_code == 200
            assert ok_res.json()["available_channels"] == []
            assert ok_res.json()["applied_filters"]["product_id"] == "P-A1"

            bad_res = client.get("/api/v1/analytics/overview", params={"channel": "Trực tuyến"})
            assert bad_res.status_code == 422
    finally:
        app.dependency_overrides.clear()
