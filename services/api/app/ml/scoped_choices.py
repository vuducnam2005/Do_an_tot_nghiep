"""What can be forecast, and how the stores compare: the light answer behind the forecast screen."""

from __future__ import annotations

from app.core.errors import GoldDatasetNotReadyError
from app.ml.scoped import ScopedForecastRepository, extract_snapshot_series_catalog
from app.ml.scoped_schemas import (
    BranchForecastItem,
    ForecastHorizon,
    ForecastProductChoice,
    ForecastTargetMetric,
    ScopedForecastChoicesResponse,
)
from app.ml.source import pin_active_snapshot
from app.modules.organization.access import UserLocationScope


def list_forecast_choices(
    repository: ScopedForecastRepository,
    scope: UserLocationScope,
    *,
    target_metric: ForecastTargetMetric,
    horizon: ForecastHorizon,
) -> ScopedForecastChoicesResponse:
    """The stores a person may see with their forecast, and the categories and products that have one."""
    sees_all = not scope.enforced or scope.has_all_access
    try:
        snapshot = pin_active_snapshot(repository.settings)
        catalog = extract_snapshot_series_catalog(snapshot, settings=repository.settings, allow_empty=True)
    except (GoldDatasetNotReadyError, ValueError):
        return ScopedForecastChoicesResponse(
            suite_status="NOT_READY",
            covers_all_locations=sees_all,
            target_metric=target_metric,
            horizon=horizon,
        )
    loaded = repository.load_verified_suite()
    suite = loaded[1] if loaded is not None else {}
    if loaded is None:
        status = "NOT_TRAINED"
    elif suite.get("data_fingerprint") == snapshot.manifest.data_fingerprint:
        status = "READY"
    else:
        status = "SOURCE_MISMATCH"

    branches = []
    for location_id, series in catalog.location_series.items():
        # The central warehouse sells nothing, so it has no demand of its own to forecast
        if not series.mapping_verified or not (sees_all or location_id in scope.allowed_location_public_ids):
            continue
        forecast = repository.get_scoped_latest(
            scope_type="location", location_id=location_id, target_metric=target_metric, horizon=horizon
        )
        branches.append(
            BranchForecastItem(
                location_id=location_id,
                location_code=series.location_code or location_id,
                location_name=series.location_name or location_id,
                status=forecast.status,
                total_predicted_value=forecast.total_predicted_value,
                previous_total_value=forecast.previous_total_value,
                change_pct=forecast.change_pct,
            )
        )

    ready = [
        slot
        for slot in suite.get("slots", {}).values()
        if slot.get("status") == "READY"
        and slot.get("target_metric") == target_metric
        and slot.get("horizon") == horizon
    ]
    products = [
        catalog.product_series[slot["segment_key"]]
        for slot in ready
        if slot.get("scope_type") == "product" and slot.get("segment_key") in catalog.product_series
    ]
    products.sort(key=lambda item: (-item.total_revenue_vnd, item.segment_key))
    return ScopedForecastChoicesResponse(
        suite_status=status,
        trained_at=suite.get("trained_at"),
        cutoff_date=suite.get("store_period_end"),
        covers_all_locations=sees_all,
        target_metric=target_metric,
        horizon=horizon,
        branches=sorted(branches, key=lambda item: item.location_code),
        categories=sorted(
            slot["segment_key"]
            for slot in ready
            if sees_all and slot.get("scope_type") == "category" and slot.get("segment_key") in catalog.category_series
        ),
        products=[
            ForecastProductChoice(product_id=item.segment_key, product_name=item.product_name or item.segment_key)
            for item in products
        ]
        if sees_all
        else [],
    )
