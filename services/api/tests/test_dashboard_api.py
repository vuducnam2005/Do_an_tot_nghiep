from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import csv
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import DEFAULT_DATA_PATH, Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.main import app
from app.modules.auth.schemas import AuthUserPublic


@contextmanager
def _override_csv(tmp_csv: Path) -> Iterator[None]:
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: Settings(
        data_source_path=tmp_csv
    )
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


@contextmanager
def _override_demo_gold(tmp_path: Path) -> Iterator[None]:
    """Build a hermetic Gold snapshot from data/demo_sales.csv without reading mutable live data/lake/gold."""
    demo_settings = Settings(
        data_source_path=DEFAULT_DATA_PATH,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
        analytics_source_mode="gold",
    )
    paths = PipelinePaths.from_settings(demo_settings)
    bronze = ingest_csv_to_bronze(source_path=DEFAULT_DATA_PATH, paths=paths, force_new_batch=True)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.0)
    build_and_publish_gold(bronze=bronze, silver=silver, paths=paths)

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: demo_settings
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_health_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["data_mode"] == "DEMO_SYNTHETIC_DATA"
    assert payload["auth_status"] == "IMPLEMENTED"
    assert "timestamp" in payload


def test_dashboard_summary_with_demo_csv(
    tmp_path: Path,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    with _override_demo_gold(tmp_path):
        client = TestClient(app)
        response = client.get("/api/v1/dashboard/summary")

        assert response.status_code == 200
        payload = response.json()

        # Cross-check totals independently against data/demo_sales.csv
        csv_path = get_settings().data_source_path
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))

        expected_revenue = sum(int(r["quantity"]) * int(r["unit_price"]) for r in rows)
        expected_units = sum(int(r["quantity"]) for r in rows)
        expected_orders = len({r["order_id"] for r in rows})

        assert payload["data_mode"] == "DEMO_SYNTHETIC_DATA"
        assert payload["is_demo"] is True
        assert payload["source_label"] == "Dữ liệu giả lập"
        assert payload["currency"] == "VND"
        assert payload["total_revenue"] == expected_revenue
        assert payload["total_orders"] == expected_orders
        assert payload["total_units_sold"] == expected_units
        assert payload["total_records"] == len(rows)
        assert payload["date_range"] == {"start_date": "2026-11-01", "end_date": "2026-11-14"}

        top_products = payload["top_products"]
        assert len(top_products) == 5
        revenues = [item["revenue"] for item in top_products]
        assert revenues == sorted(revenues, reverse=True)
        assert [item["rank"] for item in top_products] == [1, 2, 3, 4, 5]


def test_revenue_trend_matches_summary_total(
    tmp_path: Path,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    with _override_demo_gold(tmp_path):
        client = TestClient(app)
        summary_res = client.get("/api/v1/dashboard/summary")
        trend_res = client.get("/api/v1/dashboard/revenue-trend")

        assert summary_res.status_code == 200
        assert trend_res.status_code == 200

        summary = summary_res.json()
        trend = trend_res.json()

        assert trend["data_mode"] == "DEMO_SYNTHETIC_DATA"
        assert trend["is_demo"] is True
        points = trend["points"]
        assert len(points) == 14
        dates = [point["date"] for point in points]
        assert dates == sorted(dates)
        assert sum(point["revenue"] for point in points) == summary["total_revenue"]
        assert sum(point["units_sold"] for point in points) == summary["total_units_sold"]


def test_revenue_trend_days_filter_and_validation(
    tmp_path: Path,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    with _override_demo_gold(tmp_path):
        client = TestClient(app)

        sliced = client.get("/api/v1/dashboard/revenue-trend?days=5")
        assert sliced.status_code == 200
        points = sliced.json()["points"]
        assert len(points) == 5
        assert points[0]["date"] == "2026-11-10"
        assert points[-1]["date"] == "2026-11-14"

        invalid_days = client.get("/api/v1/dashboard/revenue-trend?days=0")
        assert invalid_days.status_code == 422
        assert invalid_days.json()["error_code"] == "VALIDATION_ERROR"

        invalid_limit = client.get("/api/v1/dashboard/summary?top_limit=50")
        assert invalid_limit.status_code == 422
        assert invalid_limit.json()["error_code"] == "VALIDATION_ERROR"


def test_revenue_calculation_rules_with_multi_line_order(
    tmp_path: Path,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    sample_csv = tmp_path / "sales.csv"
    sample_csv.write_text(
        "\n".join(
            [
                "order_id,order_date,product_id,product_name,category,quantity,unit_price",
                "O-1,2026-11-10,P-1,Sản phẩm A,Nhóm 1,2,50000",
                "O-1,2026-11-10,P-2,Sản phẩm B,Nhóm 2,3,20000",
                "O-2,2026-11-11,P-2,Sản phẩm B,Nhóm 2,4,20000",
            ]
        ),
        encoding="utf-8",
    )
    with _override_csv(sample_csv):
        client = TestClient(app)
        res = client.get("/api/v1/dashboard/summary")
        assert res.status_code == 200
        data = res.json()

        # O-1: 2*50000 + 3*20000 = 160000; O-2: 4*20000 = 80000 => 240000
        assert data["total_revenue"] == 240000
        assert data["total_orders"] == 2
        assert data["total_units_sold"] == 9
        assert data["top_products"][0]["product_id"] == "P-2"
        assert data["top_products"][0]["revenue"] == 140000
        assert data["top_products"][0]["units_sold"] == 7


def test_empty_dataset_returns_zero_metrics(
    tmp_path: Path,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text(
        "order_id,order_date,product_id,product_name,category,quantity,unit_price\n",
        encoding="utf-8",
    )
    with _override_csv(empty_csv):
        client = TestClient(app)
        summary = client.get("/api/v1/dashboard/summary")
        trend = client.get("/api/v1/dashboard/revenue-trend")

        assert summary.status_code == 200
        s_data = summary.json()
        assert s_data["total_revenue"] == 0
        assert s_data["total_orders"] == 0
        assert s_data["total_units_sold"] == 0
        assert s_data["top_products"] == []
        assert s_data["date_range"] is None

        assert trend.status_code == 200
        t_data = trend.json()
        assert t_data["points"] == []
        assert t_data["date_range"] is None


def test_invalid_dataset_and_missing_file_do_not_leak_paths(
    tmp_path: Path,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    bad_csv = tmp_path / "bad_secret_path.csv"
    bad_csv.write_text(
        "order_id,order_date,product_id,product_name,category,quantity,unit_price\n"
        "O-1,2026-11-10,P-1,Sản phẩm A,Nhóm 1,-5,50000\n",
        encoding="utf-8",
    )
    with _override_csv(bad_csv):
        client = TestClient(app)
        res = client.get("/api/v1/dashboard/summary")
        assert res.status_code == 422
        payload = res.json()
        assert payload["error_code"] == "INVALID_SALES_DATA"
        assert "bad_secret_path" not in res.text
        assert str(tmp_path) not in res.text

    missing_csv = tmp_path / "missing_secret_file.csv"
    with _override_csv(missing_csv):
        client = TestClient(app)
        res = client.get("/api/v1/dashboard/summary")
        assert res.status_code == 503
        payload = res.json()
        assert payload["error_code"] == "DATA_SOURCE_UNAVAILABLE"
        assert "missing_secret_file" not in res.text
        assert str(tmp_path) not in res.text
