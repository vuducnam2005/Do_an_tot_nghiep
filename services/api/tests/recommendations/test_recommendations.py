from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.data_pipeline.pipeline import run_medallion_pipeline
from app.main import app
from app.modules.analytics.repository import CsvDemoAnalyticsRepository
from app.modules.analytics.schemas import (
    AnalyticsFilterState,
    BusinessAnalyticsResponse,
    CategoryBreakdownItem,
    DateRange,
    RevenueTrendPoint,
    TopProductItem,
)
from app.modules.auth.schemas import AuthUserPublic
from app.modules.recommendations.service import build_recommendations_overview


@pytest.fixture
def api_client(auth_user_override: AuthUserPublic) -> Iterator[TestClient]:
    del auth_user_override
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: Settings(
        api_env="development",
        database_url="",
        sales_worker_enabled=False,
    )
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def _write_csv(path: Path, rows: list[tuple[str, str, str, str, str, int, int, str]]) -> Path:
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
    for order_id, order_date, product_id, product_name, category, quantity, unit_price, channel in rows:
        lines.append(
            f"{order_id},{order_date},{product_id},{product_name},{category},{quantity},{unit_price},{channel}"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _rule_map(payload: dict) -> dict[str, dict]:
    return {item["rule_id"]: item for item in payload["rules"]}


def _make_daily_series(
    *,
    start_day: date,
    days: int,
    product_id: str,
    product_name: str,
    category: str,
    daily_revenue: int,
    prefix: str,
) -> list[tuple[str, str, str, str, str, int, int, str]]:
    rows = []
    for offset in range(days):
        day = start_day + timedelta(days=offset)
        rows.append(
            (
                f"{prefix}-{offset:02d}",
                day.isoformat(),
                product_id,
                product_name,
                category,
                1,
                daily_revenue,
                "Cửa hàng Q1",
            )
        )
    return rows


def test_recommendations_overview_default_demo_contract(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/recommendations/overview")
    assert resp.status_code == 200
    payload = resp.json()

    # Provenance & rule metadata without leaking file paths
    assert payload["rule_set_version"] == "ds-06-v1"
    assert payload["method"] == "RULE_BASED"
    assert payload["is_demo"] is True
    assert payload["data_mode"] == "DEMO_SYNTHETIC_DATA"
    assert payload["currency"] == "VND"
    assert "source_name" not in payload
    assert "demo_sales.csv" not in json.dumps(payload, ensure_ascii=False)

    assert payload["applied_filters"] == {
        "window_days": 7,
        "as_of_date": payload["available_date_range"]["end_date"],
        "category": None,
    }
    assert payload["current_period"]["expected_days"] == 7
    assert payload["previous_period"]["expected_days"] == 7
    assert payload["current_period"]["end_date"] == payload["available_date_range"]["end_date"]
    assert payload["previous_period"]["end_date"] < payload["current_period"]["start_date"]

    # Cross-check against analytics repository dynamically (no hardcoded demo revenue)
    analytics = api_client.get("/api/v1/analytics/overview")
    assert analytics.status_code == 200
    analytics_payload = analytics.json()
    assert payload["available_categories"] == analytics_payload["available_categories"]

    # Also verify valid window_days=14 and window_days=30
    for w in (14, 30):
        rw = api_client.get(f"/api/v1/recommendations/overview?window_days={w}")
        assert rw.status_code == 200
        assert rw.json()["applied_filters"]["window_days"] == w
        assert rw.json()["current_period"]["expected_days"] == w

    rules = _rule_map(payload)
    assert [r["rule_id"] for r in payload["rules"]] == ["R1", "R2", "R3"]
    assert payload["triggered_count"] == sum(1 for r in payload["rules"] if r["status"] == "TRIGGERED")

    prev_rev = payload["previous_period"]["total_revenue"]
    curr_rev = payload["current_period"]["total_revenue"]
    if (
        payload["current_period"]["observed_days"] == 7
        and payload["previous_period"]["observed_days"] == 7
        and prev_rev > 0
    ):
        expected_change = float(
            ((Decimal(curr_rev - prev_rev) * Decimal(100)) / Decimal(prev_rev)).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )
        )
        assert rules["R1"]["observed_value"] == expected_change
        assert rules["R1"]["status"] == ("TRIGGERED" if expected_change <= -10.0 else "NOT_TRIGGERED")


def test_r1_revenue_decline_exact_threshold_boundaries(tmp_path: Path) -> None:
    start = date(2026, 1, 1)

    # Case 1: exact -10.00% (700 -> 630 across 7+7 days) -> TRIGGERED
    rows_trigger = _make_daily_series(
        start_day=start,
        days=7,
        product_id="P1",
        product_name="Cà phê A",
        category="Đồ uống",
        daily_revenue=100,
        prefix="PREV",
    ) + _make_daily_series(
        start_day=start + timedelta(days=7),
        days=7,
        product_id="P1",
        product_name="Cà phê A",
        category="Đồ uống",
        daily_revenue=90,
        prefix="CURR",
    )
    csv_trigger = _write_csv(tmp_path / "r1_trigger.csv", rows_trigger)
    res_trigger = build_recommendations_overview(CsvDemoAnalyticsRepository(csv_trigger), window_days=7)
    r1_trigger = {r.rule_id: r for r in res_trigger.rules}["R1"]
    assert r1_trigger.status == "TRIGGERED"
    assert r1_trigger.severity == "WARNING"
    assert r1_trigger.observed_value == -10.0
    assert r1_trigger.evidence is not None
    assert r1_trigger.evidence.absolute_change == -70

    # Case 2: -9.99% (10000 -> 9001) -> NOT_TRIGGERED
    rows_border: list[tuple[str, str, str, str, str, int, int, str]] = []
    for d in range(7):
        day_prev = (start + timedelta(days=d)).isoformat()
        day_curr = (start + timedelta(days=7 + d)).isoformat()
        rows_border.append((f"P-{d}", day_prev, "P1", "SP1", "Cat1", 1, 10000 if d == 0 else 0, "Q1"))
        rows_border.append((f"C-{d}", day_curr, "P1", "SP1", "Cat1", 1, 9001 if d == 0 else 0, "Q1"))
    csv_border = _write_csv(tmp_path / "r1_border.csv", rows_border)
    res_border = build_recommendations_overview(CsvDemoAnalyticsRepository(csv_border), window_days=7)
    r1_border = {r.rule_id: r for r in res_border.rules}["R1"]
    assert r1_border.status == "NOT_TRIGGERED"
    assert r1_border.severity == "INFO"
    assert r1_border.observed_value == -9.99


def test_r1_insufficient_data_on_incomplete_and_zero_previous(tmp_path: Path) -> None:
    start = date(2026, 2, 1)

    # Only 6 observed days in previous period, 7 in current -> PARTIAL overview, R1 INSUFFICIENT_DATA
    rows_incomplete_prev = _make_daily_series(
        start_day=start + timedelta(days=1),
        days=6,
        product_id="P1",
        product_name="SP1",
        category="Đồ uống",
        daily_revenue=100,
        prefix="PREV",
    ) + _make_daily_series(
        start_day=start + timedelta(days=7),
        days=7,
        product_id="P1",
        product_name="SP1",
        category="Đồ uống",
        daily_revenue=100,
        prefix="CURR",
    )
    res_prev = build_recommendations_overview(
        CsvDemoAnalyticsRepository(_write_csv(tmp_path / "inc_prev.csv", rows_incomplete_prev)),
        window_days=7,
        as_of_date=start + timedelta(days=13),
    )
    assert res_prev.status == "PARTIAL"
    rules_prev = {r.rule_id: r for r in res_prev.rules}
    assert rules_prev["R1"].status == "INSUFFICIENT_DATA"
    assert rules_prev["R1"].reason_code == "INCOMPLETE_PREVIOUS_PERIOD"
    assert rules_prev["R1"].observed_value is None
    assert rules_prev["R2"].status == "TRIGGERED"  # R2 still evaluates with 100%

    # 5 observed days in current period -> INCOMPLETE_CURRENT_PERIOD
    rows_incomplete_curr = _make_daily_series(
        start_day=start,
        days=7,
        product_id="P1",
        product_name="SP1",
        category="Đồ uống",
        daily_revenue=100,
        prefix="PREV",
    ) + _make_daily_series(
        start_day=start + timedelta(days=7),
        days=5,
        product_id="P1",
        product_name="SP1",
        category="Đồ uống",
        daily_revenue=100,
        prefix="CURR",
    )
    res_curr = build_recommendations_overview(
        CsvDemoAnalyticsRepository(_write_csv(tmp_path / "inc_curr.csv", rows_incomplete_curr)),
        window_days=7,
        as_of_date=start + timedelta(days=13),
    )
    assert res_curr.status == "PARTIAL"
    assert {r.rule_id: r for r in res_curr.rules}["R1"].reason_code == "INCOMPLETE_CURRENT_PERIOD"

    # Empty previous period -> PREVIOUS_PERIOD_EMPTY
    rows_empty_prev = _make_daily_series(
        start_day=start + timedelta(days=7),
        days=7,
        product_id="P1",
        product_name="SP1",
        category="Đồ uống",
        daily_revenue=100,
        prefix="CURR",
    )
    res_empty_prev = build_recommendations_overview(
        CsvDemoAnalyticsRepository(_write_csv(tmp_path / "empty_prev.csv", rows_empty_prev)),
        window_days=7,
    )
    assert {r.rule_id: r for r in res_empty_prev.rules}["R1"].reason_code == "PREVIOUS_PERIOD_EMPTY"

    # Zero revenue across full 7 previous days -> ZERO_PREVIOUS_REVENUE
    rows_zero_prev = _make_daily_series(
        start_day=start,
        days=7,
        product_id="P1",
        product_name="SP1",
        category="Đồ uống",
        daily_revenue=0,
        prefix="PREV",
    ) + _make_daily_series(
        start_day=start + timedelta(days=7),
        days=7,
        product_id="P1",
        product_name="SP1",
        category="Đồ uống",
        daily_revenue=100,
        prefix="CURR",
    )
    res_zero_prev = build_recommendations_overview(
        CsvDemoAnalyticsRepository(_write_csv(tmp_path / "zero_prev.csv", rows_zero_prev)),
        window_days=7,
    )
    assert {r.rule_id: r for r in res_zero_prev.rules}["R1"].reason_code == "ZERO_PREVIOUS_REVENUE"


def test_r2_and_r3_thresholds_tie_breaks_and_category_filter(tmp_path: Path) -> None:
    day = "2026-03-14"

    # Exact R2=40.00% (400/1000) and R3=60.00% (600/1000) -> both TRIGGERED
    rows_exact = [
        ("O1", day, "SKU-B", "Sản phẩm B", "Nhóm 1", 1, 400, "Q1"),
        ("O2", day, "SKU-C", "Sản phẩm C", "Nhóm 1", 1, 200, "Q1"),
        ("O3", day, "SKU-D", "Sản phẩm D", "Nhóm 2", 1, 200, "Q1"),
        ("O4", day, "SKU-E", "Sản phẩm E", "Nhóm 3", 1, 200, "Q1"),
    ]
    res_exact = build_recommendations_overview(
        CsvDemoAnalyticsRepository(_write_csv(tmp_path / "r2_r3_exact.csv", rows_exact)),
        window_days=7,
        as_of_date=date(2026, 3, 14),
    )
    rules_exact = {r.rule_id: r for r in res_exact.rules}
    assert rules_exact["R2"].status == "TRIGGERED"
    assert rules_exact["R2"].observed_value == 40.0
    assert rules_exact["R3"].status == "TRIGGERED"
    assert rules_exact["R3"].observed_value == 60.0

    # Just below boundaries: R2=39.99%, R3=59.99% -> NOT_TRIGGERED
    rows_below = [
        ("O1", day, "SKU-1", "Sản phẩm 1", "Nhóm A", 1, 3999, "Q1"),
        ("O2", day, "SKU-2", "Sản phẩm 2", "Nhóm A", 1, 2000, "Q1"),
        ("O3", day, "SKU-3", "Sản phẩm 3", "Nhóm B", 1, 3001, "Q1"),
        ("O4", day, "SKU-4", "Sản phẩm 4", "Nhóm C", 1, 1000, "Q1"),
    ]
    res_below = build_recommendations_overview(
        CsvDemoAnalyticsRepository(_write_csv(tmp_path / "r2_r3_below.csv", rows_below)),
        window_days=7,
        as_of_date=date(2026, 3, 14),
    )
    rules_below = {r.rule_id: r for r in res_below.rules}
    assert rules_below["R2"].status == "NOT_TRIGGERED"
    assert rules_below["R2"].observed_value == 39.99
    assert rules_below["R3"].status == "NOT_TRIGGERED"
    assert rules_below["R3"].observed_value == 59.99

    # Deterministic tie-break: 500 vs 500 -> SKU-A beats SKU-B, Alpha beats Beta
    rows_tie = [
        ("O1", day, "SKU-B", "Sản phẩm Z", "Beta", 1, 500, "Q1"),
        ("O2", day, "SKU-A", "Sản phẩm M", "Alpha", 1, 500, "Q1"),
    ]
    res_tie = build_recommendations_overview(
        CsvDemoAnalyticsRepository(_write_csv(tmp_path / "r2_r3_tie.csv", rows_tie)),
        window_days=7,
        as_of_date=date(2026, 3, 14),
    )
    rules_tie = {r.rule_id: r for r in res_tie.rules}
    assert rules_tie["R2"].evidence is not None
    assert rules_tie["R2"].evidence.entity_id == "SKU-A"
    assert rules_tie["R3"].evidence is not None
    assert rules_tie["R3"].evidence.entity_name == "Alpha"

    # Active category filter (with surrounding whitespace) -> R3 NOT_APPLICABLE / CATEGORY_FILTER_ACTIVE
    rows_cat = _make_daily_series(
        start_day=date(2026, 3, 1),
        days=14,
        product_id="SKU-1",
        product_name="Trà xanh",
        category="Đồ uống",
        daily_revenue=100,
        prefix="DRK",
    ) + _make_daily_series(
        start_day=date(2026, 3, 1),
        days=14,
        product_id="SKU-2",
        product_name="Bánh mì",
        category="Thực phẩm",
        daily_revenue=200,
        prefix="FD",
    )
    res_cat = build_recommendations_overview(
        CsvDemoAnalyticsRepository(_write_csv(tmp_path / "cat_filter.csv", rows_cat)),
        window_days=7,
        category="  Đồ uống  ",
    )
    assert res_cat.status == "READY"
    assert res_cat.applied_filters.category == "Đồ uống"
    r3_cat = {r.rule_id: r for r in res_cat.rules}["R3"]
    assert r3_cat.status == "NOT_APPLICABLE"
    assert r3_cat.reason_code == "CATEGORY_FILTER_ACTIVE"
    assert r3_cat.observed_value is None
    assert r3_cat.evidence is None


def test_empty_source_and_zero_current_revenue(tmp_path: Path) -> None:
    empty_csv = _write_csv(tmp_path / "empty.csv", [])
    res_empty = build_recommendations_overview(
        CsvDemoAnalyticsRepository(empty_csv),
        window_days=7,
        category="Đồ uống",
    )
    assert res_empty.status == "EMPTY"
    assert res_empty.triggered_count == 0
    assert res_empty.applied_filters.as_of_date is None
    for rule in res_empty.rules:
        assert rule.status == "INSUFFICIENT_DATA"
        assert rule.reason_code == "CURRENT_PERIOD_EMPTY"
        assert rule.evidence is None

    # Non-empty records but zero revenue -> R1 ZERO_PREVIOUS_REVENUE / R2 & R3 ZERO_CURRENT_REVENUE
    start = date(2026, 4, 1)
    rows_zero = _make_daily_series(
        start_day=start,
        days=14,
        product_id="SKU-FREE",
        product_name="Mẫu thử",
        category="Khác",
        daily_revenue=0,
        prefix="FREE",
    )
    res_zero = build_recommendations_overview(
        CsvDemoAnalyticsRepository(_write_csv(tmp_path / "zero_rev.csv", rows_zero)),
        window_days=7,
    )
    rules_zero = {r.rule_id: r for r in res_zero.rules}
    assert rules_zero["R1"].reason_code == "ZERO_PREVIOUS_REVENUE"
    assert rules_zero["R2"].reason_code == "ZERO_CURRENT_REVENUE"
    assert rules_zero["R3"].reason_code == "ZERO_CURRENT_REVENUE"


def test_recommendations_with_gold_duckdb_lakehouse_and_missing_gold(
    api_client: TestClient,
    tmp_path: Path,
) -> None:
    lakehouse_dir = tmp_path / "lakehouse"
    settings_gold = Settings(
        analytics_source_mode="gold",
        lakehouse_dir=lakehouse_dir,
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
    )
    app.dependency_overrides[get_settings] = lambda: settings_gold

    # Before Gold publish -> 503 LAKEHOUSE_NOT_READY
    resp_not_ready = api_client.get("/api/v1/recommendations/overview")
    assert resp_not_ready.status_code == 503
    assert resp_not_ready.json()["error_code"] == "LAKEHOUSE_NOT_READY"

    # Publish Bronze -> Silver -> Gold from existing demo CSV
    demo_csv = Path(__file__).resolve().parents[4] / "data" / "demo_sales.csv"
    run_medallion_pipeline(source_path=demo_csv, settings=settings_gold)

    resp_ready = api_client.get("/api/v1/recommendations/overview?window_days=7")
    assert resp_ready.status_code == 200
    payload = resp_ready.json()
    assert payload["source_layer"] == "gold_parquet"
    assert payload["is_demo"] is True
    assert payload["data_mode"] == "DEMO_SYNTHETIC_DATA"
    assert payload["updated_at"] is not None
    assert "source_name" not in payload


def test_query_validation_422_and_date_underflow(api_client: TestClient) -> None:
    # Invalid window_days
    for bad_window in ["10", "0", "-7", "abc", "true"]:
        r = api_client.get(f"/api/v1/recommendations/overview?window_days={bad_window}")
        assert r.status_code == 422
        assert r.json()["error_code"] == "VALIDATION_ERROR"

    # Invalid dates
    for bad_date in ["2026-02-30", "invalid-date"]:
        r = api_client.get(f"/api/v1/recommendations/overview?as_of_date={bad_date}")
        assert r.status_code == 422
        assert r.json()["error_code"] == "VALIDATION_ERROR"

    # Date arithmetic underflow (0001-01-05 minus 13 days would overflow date.min)
    r_underflow = api_client.get("/api/v1/recommendations/overview?window_days=7&as_of_date=0001-01-05")
    assert r_underflow.status_code == 422
    assert r_underflow.json()["error_code"] == "VALIDATION_ERROR"

    # Oversized category (> 120 chars after trim) -> 422; whitespace-only normalizes to None
    long_cat = "A" * 121
    r_long_cat = api_client.get(f"/api/v1/recommendations/overview?category={long_cat}")
    assert r_long_cat.status_code == 422
    assert r_long_cat.json()["error_code"] == "VALIDATION_ERROR"

    r_blank_cat = api_client.get("/api/v1/recommendations/overview?category=%20%20%20")
    assert r_blank_cat.status_code == 200
    assert r_blank_cat.json()["applied_filters"]["category"] is None


class _MockAnalyticsRepository:
    def __init__(self, responses: list[BusinessAnalyticsResponse]) -> None:
        self._responses = list(responses)

    def get_business_analytics(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
        category: str | None = None,
    ) -> BusinessAnalyticsResponse:
        del start_date, end_date, category
        return self._responses.pop(0)


def _valid_analytics(
    *,
    day: date,
    revenue: int = 1000,
    total_orders: int = 1,
    daily_orders_count: int = 1,
    currency: str = "VND",
    source_layer: str = "csv",
) -> BusinessAnalyticsResponse:
    return BusinessAnalyticsResponse(
        data_mode="DEMO_SYNTHETIC_DATA",
        is_demo=True,
        source_label="Dữ liệu giả lập",
        source_name="secret/internal/path.csv",
        source_layer=source_layer,  # type: ignore[arg-type]
        currency=currency,
        available_date_range=DateRange(start_date=date(2026, 5, 1), end_date=date(2026, 5, 14)),
        available_categories=["Đồ uống"],
        applied_filters=AnalyticsFilterState(),
        total_revenue=revenue,
        total_orders=total_orders,
        total_units_sold=2,
        total_records=1,
        average_order_value=revenue // max(total_orders, 1),
        daily_trend=[
            RevenueTrendPoint(
                date=day,
                revenue=revenue,
                orders_count=daily_orders_count,
                units_sold=2,
            )
        ],
        category_breakdown=[
            CategoryBreakdownItem(
                category="Đồ uống",
                revenue=revenue,
                units_sold=2,
                orders_count=total_orders,
                product_count=1,
                share_percent=100.0,
            )
        ],
        product_breakdown=[
            TopProductItem(
                rank=1,
                product_id="P1",
                product_name="Cà phê",
                category="Đồ uống",
                units_sold=2,
                revenue=revenue,
            )
        ],
    )


def test_corrupt_context_returns_503_decision_context_invalid_and_allows_order_span(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    meta = _valid_analytics(day=date(2026, 5, 14))
    curr_mismatch_prod = _valid_analytics(day=date(2026, 5, 14), revenue=1000)
    curr_mismatch_prod.product_breakdown[0].revenue = 999  # Sum != total_revenue
    prev_ok = _valid_analytics(day=date(2026, 5, 1), revenue=1000)

    monkeypatch.setattr(
        "app.modules.recommendations.router.resolve_analytics_repository",
        lambda _settings: _MockAnalyticsRepository([meta, curr_mismatch_prod, prev_ok]),
    )
    resp = api_client.get("/api/v1/recommendations/overview?as_of_date=2026-05-14")
    assert resp.status_code == 503
    body = resp.json()
    assert body["error_code"] == "DECISION_CONTEXT_INVALID"
    assert "secret/internal/path.csv" not in body["message"]

    # Currency mismatch between current and previous -> 503 DECISION_CONTEXT_INVALID
    curr_gbp = _valid_analytics(day=date(2026, 5, 14), currency="GBP")
    monkeypatch.setattr(
        "app.modules.recommendations.router.resolve_analytics_repository",
        lambda _settings: _MockAnalyticsRepository([meta, curr_gbp, prev_ok]),
    )
    resp_currency = api_client.get("/api/v1/recommendations/overview?as_of_date=2026-05-14")
    assert resp_currency.status_code == 503
    assert resp_currency.json()["error_code"] == "DECISION_CONTEXT_INVALID"

    # Duplicate date in daily_trend -> 503 DECISION_CONTEXT_INVALID
    curr_dup = _valid_analytics(day=date(2026, 5, 14), revenue=1000)
    curr_dup.daily_trend = [
        RevenueTrendPoint(date=date(2026, 5, 14), revenue=500, orders_count=1, units_sold=1),
        RevenueTrendPoint(date=date(2026, 5, 14), revenue=500, orders_count=1, units_sold=1),
    ]
    monkeypatch.setattr(
        "app.modules.recommendations.router.resolve_analytics_repository",
        lambda _settings: _MockAnalyticsRepository([meta, curr_dup, prev_ok]),
    )
    resp_dup = api_client.get("/api/v1/recommendations/overview?as_of_date=2026-05-14")
    assert resp_dup.status_code == 503
    assert resp_dup.json()["error_code"] == "DECISION_CONTEXT_INVALID"

    # Non-summable multi-day orders_count (sum(daily orders_count) != total_orders) MUST STILL PASS
    curr_span = _valid_analytics(day=date(2026, 5, 14), revenue=1000, total_orders=1, daily_orders_count=2)
    monkeypatch.setattr(
        "app.modules.recommendations.router.resolve_analytics_repository",
        lambda _settings: _MockAnalyticsRepository([meta, curr_span, prev_ok]),
    )
    resp_span = api_client.get("/api/v1/recommendations/overview?as_of_date=2026-05-14")
    assert resp_span.status_code == 200
