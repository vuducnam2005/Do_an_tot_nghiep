"""Scoped multi-window forecasting pipeline & tamper-evident artifact store (FORECAST-33A & FORECAST-33B).

Supports:
- Scopes:
  * overall ("ALL")
  * category (each product category in Gold/Silver)
  * product (each SKU / product_id in Gold/Silver & catalog, with intermittent/cold-start regime handling)
  * location (each active branch: sales that carry the branch, then sales of its VERIFIED channels)
- Targets: revenue (VND), quantity (UNITS), and order_count (ORDERS) — each trained independently
  (never dividing revenue by price/AOV or allocating overall forecast by revenue share).
- Horizons:
  * H=7  (min 93 days,  warmup=14, embargo=7,  cal=14, test=14)
  * H=14 (min 125 days, warmup=14, embargo=14, cal=14, test=14)
  * H=30 (min 231 days, warmup=28, embargo=30, cal=20, test=20, extended 28-day causal covariates)
- Cold / low-count series policy:
  * Never zero-fills missing store dates without explicit CLOSED/HOLIDAY business calendar evidence:
    days cut off by such a gap are left out, and the latest unbroken stretch long enough to train on is used.
  * Never zero-fills pre-introduction days before an item/category/branch's first sale.
  * Classifies ADI & CV^2 into smooth / erratic / intermittent / lumpy / low_count_sparse / cold_start.
  * Enforces baseline-only (Croston-SBA, Moving Average, Seasonal Naive, Naive) on low_count_sparse series
    and abstains honestly (INSUFFICIENT_DATA / NOT_READY) on cold-start, ultra-sparse, or unmapped series.
- Immutable versioned suite storage under <models_dir>/scoped/, leaving root active_model.json 100% untouched.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import threading
import time
from typing import Any, Literal

import duckdb
from fastapi import HTTPException
import joblib
import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, Settings
from app.core.errors import DataSourceUnavailableError, GoldDatasetNotReadyError
from app.data_pipeline.duckdb_rows import insert_rows
from app.data_pipeline.gold_manifest import ResolvedGoldSnapshot, compute_file_sha256
from app.db.session import session_scope
from app.ml.backtest import (
    BASELINE_MODEL_TYPES,
    MultiWindowBacktester,
    build_fresh_candidate_factories,
    resolve_candidate_order,
)
from app.ml.evaluation import (
    calibrate_prediction_intervals,
    compare_models,
    compute_metrics,
    evaluate_interval_coverage,
)
from app.ml.features import (
    FeatureEngineer,
    select_feature_specs_for_scope_and_horizon,
)
from app.ml.schemas import (
    DataReadinessStatus,
    IntervalStatus,
    ModelStatus,
    ModelType,
)
from app.ml.scoped_schemas import (
    PROTOCOL_VERSION_H14_V2,
    PROTOCOL_VERSION_H30_V2,
    PROTOCOL_VERSION_H7_V2,
    CategorySeriesReadinessItem,
    CausalFeatureSpecItem,
    CovariateAvailabilityItem,
    DemandRegime,
    ForecastHorizon,
    ForecastPolicyMode,
    ForecastScopeType,
    ForecastTargetMetric,
    ForecastUnitCode,
    HoldoutEvaluationWindowSummary,
    LocationSeriesReadinessItem,
    ProductSeriesReadinessItem,
    ScopedEvaluationResponse,
    ScopedForecastCapabilitiesResponse,
    ScopedForecastPoint,
    ScopedForecastResponse,
    ScopedHistoricalPoint,
)
from app.ml.source import pin_active_snapshot
from app.ml.split import SplitConfig, TimeSeriesDataSplitter
from app.modules.organization.access import UserLocationScope
from app.modules.organization.models import (
    OrgBusinessCalendarDay,
    OrgChannelLocationMapping,
    OrgLocation,
)
from app.modules.products.models import Product, ProductCategory

DEFAULT_MODELS_DIR = REPO_ROOT / "data" / "models"

SPLIT_CONFIG_BY_HORIZON: dict[int, SplitConfig] = {
    7: SplitConfig(
        horizon=7,
        warmup_days=14,
        min_train_origins=10,
        val_origins=14,
        cal_origins=14,
        test_origins=14,
    ),
    14: SplitConfig(
        horizon=14,
        warmup_days=14,
        min_train_origins=14,
        val_origins=14,
        cal_origins=14,
        test_origins=14,
    ),
    30: SplitConfig(
        horizon=30,
        warmup_days=28,
        min_train_origins=30,
        val_origins=14,
        cal_origins=20,
        test_origins=20,
    ),
}

PROTOCOL_BY_HORIZON: dict[int, str] = {
    7: PROTOCOL_VERSION_H7_V2,
    14: PROTOCOL_VERSION_H14_V2,
    30: PROTOCOL_VERSION_H30_V2,
}

UNIT_CODE_BY_TARGET: dict[ForecastTargetMetric, ForecastUnitCode] = {
    "revenue": "VND",
    "quantity": "UNITS",
    "order_count": "ORDERS",
}

MIN_ACTIVE_SALES_DAYS_SPARSE = 15
# How many days of newer sales a forecast may miss and still be shown (with its own data date on it)
MAX_FORECAST_AGE_DAYS = 7
ULTRA_SPARSE_NONZERO_RATIO = 0.08
LOW_COUNT_BASELINE_ONLY_RATIO = 0.25
SYNTETOS_BOYLAN_ADI_CUTOFF = 1.32
SYNTETOS_BOYLAN_CV2_CUTOFF = 0.49

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SLUG_CLEAN_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _atomic_write_json(target: Path, payload: dict[str, Any], *, compact: bool = False) -> str:
    target.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        raw_bytes = json.dumps(
            payload, separators=(",", ":"), ensure_ascii=False, default=str
        ).encode("utf-8")
    else:
        raw_bytes = json.dumps(payload, indent=2, ensure_ascii=False, default=str).encode("utf-8")
    digest = hashlib.sha256(raw_bytes).hexdigest()
    tmp = target.with_name(f".tmp_{target.name}_{secrets.token_hex(4)}")
    try:
        tmp.write_bytes(raw_bytes)
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return digest


def make_series_slot_key(
    scope_type: ForecastScopeType,
    segment_key: str,
    target_metric: ForecastTargetMetric,
    horizon: int,
) -> str:
    norm_seg = "ALL" if scope_type == "overall" else segment_key.strip()
    if scope_type == "overall":
        return f"overall__ALL__{target_metric}__h{horizon}"
    seg_hash = hashlib.sha256(norm_seg.encode("utf-8")).hexdigest()[:12]
    ascii_hint = _SLUG_CLEAN_RE.sub(
        "_", norm_seg.encode("ascii", "ignore").decode("ascii")
    ).strip("_")[:20]
    default_prefix = (
        "cat" if scope_type == "category" else ("sku" if scope_type == "product" else "loc")
    )
    prefix = ascii_hint if ascii_hint else default_prefix
    return f"{scope_type}__{prefix}_{seg_hash}__{target_metric}__h{horizon}"


def build_covariate_availability_for_horizon(
    horizon: ForecastHorizon,
) -> list[CovariateAvailabilityItem]:
    """Return transparent horizon-specific covariate availability declarations."""
    return [
        CovariateAvailabilityItem(
            covariate_group="calendar_deterministic",
            label_vi="Cấu trúc lịch thứ/ngày/tháng/cuối tuần tại ngày chốt và các bước dự báo",
            available_for_horizon=True,
            availability_basis="deterministic_calendar",
            note_vi=(
                f"Xác định tất định cho toàn bộ bước +1..+{horizon} từ ngày chốt mà không đọc dữ liệu tương lai."
            ),
        ),
        CovariateAvailabilityItem(
            covariate_group="short_term_history_14d",
            label_vi="Chuỗi trễ 1..7 ngày, trễ 14 ngày, trung bình trượt 7 ngày và nhịp cầu 14 ngày",
            available_for_horizon=True,
            availability_basis="known_at_cutoff",
            note_vi="Cố định nghiêm ngặt tại ngày chốt T (<= T), không cuộn bằng quan sát thực tế sau ngày T.",
        ),
        CovariateAvailabilityItem(
            covariate_group="monthly_cycle_history_28d",
            label_vi="Chuỗi trễ 21/28 ngày, độ biến thiên 28 ngày và nhịp cầu ngắt quãng 28 ngày",
            available_for_horizon=horizon >= 30,
            availability_basis="known_at_cutoff",
            note_vi=(
                "Được kích hoạt riêng cho giao thức kỳ hạn 30 ngày (yêu cầu tối thiểu 28 ngày khởi động trước gốc đầu tiên)."
                if horizon >= 30
                else "Không bắt buộc ở kỳ hạn 7–14 ngày để giữ ngưỡng lịch sử tối thiểu gọn cho mặt hàng mới."
            ),
        ),
        CovariateAvailabilityItem(
            covariate_group="future_promotions_and_price_schedule",
            label_vi="Lịch khuyến mãi và điều chỉnh giá bán tương lai",
            available_for_horizon=False,
            availability_basis="unavailable_future_input",
            note_vi="Nguồn hiện hành chưa có lịch khuyến mãi/giá tương lai xác nhận trước ngày chốt; không giả định biết trước.",
        ),
        CovariateAvailabilityItem(
            covariate_group="future_stockout_and_lead_time",
            label_vi="Trạng thái đứt hàng tại quầy và lịch giao hàng nhà cung cấp tương lai",
            available_for_horizon=False,
            availability_basis="unavailable_future_input",
            note_vi="Chưa có sổ kiểm duyệt đứt hàng theo ngày và lịch cung ứng tương lai; không tự suy diễn.",
        ),
    ]


@dataclass(frozen=True)
class ExtractedScopedSeries:
    scope_type: ForecastScopeType
    segment_key: str
    category: str | None
    df: pd.DataFrame  # columns: date, revenue, quantity, order_count
    first_active_date: date | None
    last_active_date: date | None
    pre_introduction_days: int
    observed_in_life_days: int
    active_sales_days: int
    in_life_zero_days: int
    nonzero_ratio: float
    total_revenue_vnd: int
    total_quantity_sold: int
    total_orders_count: int = 0
    product_id: str | None = None
    product_name: str | None = None
    catalog_status: Literal["ACTIVE", "INACTIVE", "UNLISTED"] = "ACTIVE"
    location_id: str | None = None
    location_code: str | None = None
    location_name: str | None = None
    location_type: str | None = None
    mapping_verified: bool = True
    mapped_channels: tuple[str, ...] = ()
    calendar_closed_zero_days: int = 0


@dataclass(frozen=True)
class SnapshotSeriesCatalog:
    snapshot: ResolvedGoldSnapshot
    store_start: date | None
    store_end: date | None
    store_observed_days: int
    calendar_closed_zero_days: int
    overall_series: ExtractedScopedSeries
    category_series: dict[str, ExtractedScopedSeries]
    product_series: dict[str, ExtractedScopedSeries]
    location_series: dict[str, ExtractedScopedSeries]
    # Days that hold sales but sit outside the unbroken stretch the forecasts use
    skipped_days: int = 0


def recent_history(
    series_info: ExtractedScopedSeries,
    target_metric: ForecastTargetMetric,
    horizon: int,
    *,
    until: date | None = None,
) -> list[ScopedHistoricalPoint]:
    """The last days of real sales before a forecast: four weeks, or the length of the forecast if longer."""
    frame = series_info.df
    if frame.empty:
        return []
    if until is not None:
        frame = frame[frame["date"].map(lambda day: day <= until)]
    return [
        ScopedHistoricalPoint(date=row["date"], actual_value=max(0, int(row[target_metric])))
        for _, row in frame.tail(max(28, horizon)).iterrows()
    ]


def compute_demand_diagnostics(
    series_info: ExtractedScopedSeries,
    target_metric: ForecastTargetMetric = "revenue",
) -> tuple[float | None, float | None, DemandRegime, ForecastPolicyMode]:
    """Compute Syntetos-Boylan ADI & CV^2 and classify demand regime & policy mode."""
    if series_info.scope_type == "location" and not series_info.mapping_verified:
        return None, None, "cold_start", "abstain_unmapped"

    obs = series_info.observed_in_life_days
    if obs <= 0 or series_info.df.empty or target_metric not in series_info.df.columns:
        return None, None, "cold_start", "abstain_cold_start"

    vals = series_info.df[target_metric].to_numpy(dtype=float)
    pos = vals[vals > 0.0]
    nonzero_days = int(pos.size)
    if nonzero_days == 0:
        return None, None, "cold_start", "abstain_cold_start"

    nz_ratio = float(nonzero_days / obs)
    adi = round(float(obs / nonzero_days), 4)
    mean_pos = float(np.mean(pos))
    if pos.size >= 2 and mean_pos > 0.0:
        std_pos = float(np.std(pos, ddof=1))
        cv2 = round(float((std_pos / mean_pos) ** 2), 4)
    else:
        cv2 = 0.0

    if obs < SPLIT_CONFIG_BY_HORIZON[7].minimum_required_days:
        return adi, cv2, "cold_start", "abstain_cold_start"

    if nonzero_days < MIN_ACTIVE_SALES_DAYS_SPARSE or nz_ratio < ULTRA_SPARSE_NONZERO_RATIO:
        return adi, cv2, "low_count_sparse", "abstain_ultra_sparse"

    if nz_ratio < LOW_COUNT_BASELINE_ONLY_RATIO:
        return adi, cv2, "low_count_sparse", "baseline_only_sparse"

    if adi < SYNTETOS_BOYLAN_ADI_CUTOFF:
        regime: DemandRegime = "smooth" if cv2 < SYNTETOS_BOYLAN_CV2_CUTOFF else "erratic"
        policy: ForecastPolicyMode = "full_competition"
    else:
        regime = "intermittent" if cv2 < SYNTETOS_BOYLAN_CV2_CUTOFF else "lumpy"
        policy = "intermittent_and_ml_competition"
    return adi, cv2, regime, policy


def evaluate_series_readiness_for_horizon(
    series_info: ExtractedScopedSeries,
    horizon: ForecastHorizon,
    target_metric: ForecastTargetMetric = "revenue",
) -> tuple[DataReadinessStatus, int, str]:
    cfg = SPLIT_CONFIG_BY_HORIZON[horizon]
    min_days = cfg.minimum_required_days
    obs = series_info.observed_in_life_days

    if series_info.scope_type == "location" and not series_info.mapping_verified:
        return (
            DataReadinessStatus.NOT_READY,
            min_days,
            "Đơn vị chưa có kênh bán hàng hoặc nguồn giao dịch định danh đã xác minh; hệ thống không tự gán doanh thu toàn chuỗi cho chi nhánh.",
        )

    if obs == 0 or series_info.df.empty:
        return (
            DataReadinessStatus.NOT_READY,
            min_days,
            "Chưa có ngày giao dịch hợp lệ nào được ghi nhận cho phạm vi này.",
        )

    scope_noun = (
        "mặt hàng"
        if series_info.scope_type == "product"
        else ("chi nhánh" if series_info.scope_type == "location" else "danh mục")
    )

    if obs < min_days:
        pre_note = (
            f" ({scope_noun} phát sinh từ {series_info.first_active_date.strftime('%d/%m/%Y')}, "
            f"không điền 0 cho {series_info.pre_introduction_days} ngày trước mở bán)"
            if series_info.pre_introduction_days > 0 and series_info.first_active_date is not None
            else ""
        )
        return (
            DataReadinessStatus.INSUFFICIENT_DATA,
            min_days,
            f"Chuỗi dữ liệu hiện có {obs} ngày quan sát{pre_note}, cần tối thiểu {min_days} ngày liên tục cho kỳ hạn {horizon} ngày.",
        )

    target_vals = series_info.df[target_metric].to_numpy(dtype=float)
    nonzero_days = int(np.sum(target_vals > 0))
    nz_ratio = float(nonzero_days / obs) if obs > 0 else 0.0

    # Preserve strict 25% density rule for aggregated overall/category scopes,
    # while applying explicit low-count baseline-only (8%..25%) vs ultra-sparse abstain (<8% or <15d) on SKU/location!
    if series_info.scope_type in ("overall", "category"):
        if nonzero_days < 20 or nz_ratio < LOW_COUNT_BASELINE_ONLY_RATIO:
            return (
                DataReadinessStatus.INSUFFICIENT_DATA,
                min_days,
                f"Chuỗi giao dịch quá thưa ({nonzero_days}/{obs} ngày phát sinh > 0), chưa đủ mật độ tối thiểu để dự báo tin cậy.",
            )
    else:
        if nonzero_days < MIN_ACTIVE_SALES_DAYS_SPARSE or nz_ratio < ULTRA_SPARSE_NONZERO_RATIO:
            return (
                DataReadinessStatus.INSUFFICIENT_DATA,
                min_days,
                f"Chuỗi giao dịch quá thưa ({nonzero_days}/{obs} ngày phát sinh > 0), hệ thống chủ động dừng dự báo thay vì suy diễn.",
            )

    if nz_ratio < LOW_COUNT_BASELINE_ONLY_RATIO:
        return (
            DataReadinessStatus.READY,
            min_days,
            f"Đủ lịch sử ({obs} ngày, {nonzero_days} ngày có đơn) — áp dụng chính sách đối chứng chuyên biệt cho chuỗi thưa giao dịch.",
        )

    return (
        DataReadinessStatus.READY,
        min_days,
        f"Đủ điều kiện huấn luyện và kiểm chứng lùi ({obs} ngày quan sát, {nonzero_days} ngày phát sinh giao dịch).",
    )


def _load_db_org_and_catalog_metadata(
    source_namespace: str,
    *,
    settings: Settings | None = None,
    session: Session | None = None,
) -> tuple[
    set[date],
    dict[int, set[date]],
    list[tuple[int, str, str, str, str]],
    dict[int, list[str]],
    dict[str, tuple[str, str, Literal["ACTIVE", "INACTIVE", "UNLISTED"]]],
]:
    """Read-only load of calendar closed dates, active locations, verified channel mappings, and product catalog."""
    if session is None and (settings is None or not settings.database_url.strip()):
        return set(), {}, [], {}, {}

    def _query(db: Session) -> tuple[
        set[date],
        dict[int, set[date]],
        list[tuple[int, str, str, str, str]],
        dict[int, list[str]],
        dict[str, tuple[str, str, Literal["ACTIVE", "INACTIVE", "UNLISTED"]]],
    ]:
        org_closed: set[date] = set()
        loc_closed: dict[int, set[date]] = {}
        loc_open_override: dict[int, set[date]] = {}
        try:
            cal_rows = list(
                db.scalars(
                    select(OrgBusinessCalendarDay).where(
                        OrgBusinessCalendarDay.source_namespace == source_namespace
                    )
                )
            )
            for crow in cal_rows:
                is_closed = crow.day_status in ("CLOSED", "HOLIDAY")
                if crow.location_id is None:
                    if is_closed:
                        org_closed.add(crow.calendar_date)
                else:
                    if is_closed:
                        loc_closed.setdefault(int(crow.location_id), set()).add(crow.calendar_date)
                    else:
                        loc_open_override.setdefault(int(crow.location_id), set()).add(
                            crow.calendar_date
                        )
        except Exception:
            org_closed = set()
            loc_closed = {}
            loc_open_override = {}

        locs_out: list[tuple[int, str, str, str, str]] = []
        verified_by_loc: dict[int, list[str]] = {}
        try:
            loc_rows = list(
                db.scalars(
                    select(OrgLocation)
                    .where(
                        OrgLocation.source_namespace == source_namespace,
                        OrgLocation.is_system_unknown.is_(False),
                        OrgLocation.status == "ACTIVE",
                    )
                    .order_by(OrgLocation.location_name.asc(), OrgLocation.id.asc())
                )
            )
            for lrow in loc_rows:
                locs_out.append(
                    (
                        int(lrow.id),
                        str(lrow.public_id),
                        str(lrow.location_code),
                        str(lrow.location_name),
                        str(lrow.location_type),
                    )
                )
                eff_closed = (set(org_closed) | loc_closed.get(int(lrow.id), set())) - loc_open_override.get(
                    int(lrow.id), set()
                )
                loc_closed[int(lrow.id)] = eff_closed

            map_rows = list(
                db.scalars(
                    select(OrgChannelLocationMapping).where(
                        OrgChannelLocationMapping.source_namespace == source_namespace,
                        OrgChannelLocationMapping.mapping_status == "VERIFIED",
                    )
                )
            )
            for mrow in map_rows:
                verified_by_loc.setdefault(int(mrow.location_id), []).append(
                    str(mrow.legacy_channel).strip()
                )
            for lid in list(verified_by_loc.keys()):
                verified_by_loc[lid] = sorted(set(c for c in verified_by_loc[lid] if c))
        except Exception:
            locs_out = []
            verified_by_loc = {}

        prod_meta: dict[str, tuple[str, str, Literal["ACTIVE", "INACTIVE", "UNLISTED"]]] = {}
        try:
            cat_name_by_id = {
                int(c.id): str(c.name)
                for c in db.scalars(
                    select(ProductCategory).where(
                        ProductCategory.source_namespace == source_namespace
                    )
                )
            }
            for prow in db.execute(
                select(
                    Product.external_product_id, Product.product_name, Product.category_id, Product.status
                ).where(Product.source_namespace == source_namespace)
            ):
                ext_id = str(prow.external_product_id).strip()
                if not ext_id:
                    continue
                cname = (
                    cat_name_by_id.get(int(prow.category_id), "Chưa phân loại")
                    if prow.category_id is not None
                    else "Chưa phân loại"
                )
                st: Literal["ACTIVE", "INACTIVE", "UNLISTED"] = (
                    "INACTIVE" if str(prow.status).upper() == "INACTIVE" else "ACTIVE"
                )
                prod_meta[ext_id] = (str(prow.product_name), cname, st)
        except Exception:
            prod_meta = {}

        return org_closed, loc_closed, locs_out, verified_by_loc, prod_meta

    if session is not None:
        return _query(session)
    assert settings is not None
    try:
        with session_scope(settings) as scoped_db:
            return _query(scoped_db)
    except Exception:
        return set(), {}, [], {}, {}


_EMPTY_CATALOG_CACHE_LOCK = threading.Lock()
_EMPTY_CATALOG_CACHE_TTL_SEC = 8.0
_EMPTY_CATALOG_CACHE_MAX = 16
_EMPTY_CATALOG_CACHE: dict[tuple[str, str, int], tuple[float, SnapshotSeriesCatalog]] = {}

# Building the series of a few hundred products takes seconds, while the read endpoints only look at them.
# The key holds everything the result depends on, so a new snapshot or an edited product, branch, channel
# mapping or closing day is seen at once.
_READ_CATALOG_CACHE_LOCK = threading.Lock()
_READ_CATALOG_CACHE_MAX = 4
_READ_CATALOG_CACHE: dict[tuple[Any, ...], SnapshotSeriesCatalog] = {}


def _read_catalog_key(snapshot: ResolvedGoldSnapshot, metadata: tuple[Any, ...]) -> tuple[Any, ...]:
    files = tuple(
        (str(path), path.stat().st_mtime_ns, path.stat().st_size)
        for path in (snapshot.daily_parquet, snapshot.silver_valid_parquet)
        if path is not None and path.is_file()
    )
    closed, closed_by_location, locations, channels, products = metadata
    return (
        snapshot.manifest.source_namespace,
        snapshot.manifest.gold_run_id,
        files,
        frozenset(closed),
        frozenset((loc_id, frozenset(days)) for loc_id, days in closed_by_location.items()),
        tuple(locations),
        frozenset((loc_id, tuple(names)) for loc_id, names in channels.items()),
        frozenset(products.items()),
    )


def _usable_stretch(
    days: list[date], *, closed: set[date], fallback_to_latest: bool
) -> tuple[tuple[date, date] | None, int]:
    """(first and last day of the stretch to use, number of unexplained missing days).

    A missing day breaks a stretch unless the calendar says the shops were closed. Without any break the whole
    history is used, whatever its length. After a break it is the latest stretch long enough for the shortest
    forecast. If none is, readers still get the latest one and see why there is no forecast; training gets None.
    """
    stretches: list[tuple[date, date]] = [(days[0], days[0])]
    missing = 0
    for previous, day in zip(days, days[1:]):
        gap = [d for i in range(1, (day - previous).days) if (d := previous + timedelta(days=i)) not in closed]
        missing += len(gap)
        if gap:
            stretches.append((day, day))
        else:
            stretches[-1] = (stretches[-1][0], day)
    if len(stretches) == 1:
        return stretches[0], 0
    needed = SPLIT_CONFIG_BY_HORIZON[7].minimum_required_days
    for first, last in reversed(stretches):
        if (last - first).days + 1 >= needed:
            return (first, last), missing
    return (stretches[-1] if fallback_to_latest else None), missing


def extract_snapshot_series_catalog(
    snapshot: ResolvedGoldSnapshot,
    *,
    settings: Settings | None = None,
    session: Session | None = None,
    allow_explicit_zero_fill_store_gaps: bool = False,
    allow_empty: bool = False,
) -> SnapshotSeriesCatalog:
    """Extract verified overall, category, product (SKU), and location daily series from Gold/Silver."""
    source_ns = snapshot.manifest.source_namespace or "default"
    empty_cache_key: tuple[str, str, int] | None = None
    if allow_empty and session is None:
        try:
            mtime_ns = snapshot.daily_parquet.stat().st_mtime_ns
            empty_cache_key = (source_ns, str(snapshot.daily_parquet), int(mtime_ns))
            with _EMPTY_CATALOG_CACHE_LOCK:
                hit = _EMPTY_CATALOG_CACHE.get(empty_cache_key)
                if hit is not None and hit[0] > time.monotonic():
                    return hit[1]
        except OSError:
            empty_cache_key = None

    metadata = _load_db_org_and_catalog_metadata(source_ns, settings=settings, session=session)
    (
        org_closed_dates,
        loc_closed_by_id,
        active_locations,
        verified_channels_by_loc,
        catalog_products_meta,
    ) = metadata
    read_key: tuple[Any, ...] | None = None
    if allow_empty and not allow_explicit_zero_fill_store_gaps:
        read_key = _read_catalog_key(snapshot, metadata)
        with _READ_CATALOG_CACHE_LOCK:
            known = _READ_CATALOG_CACHE.get(read_key)
        if known is not None:
            return known

    con = duckdb.connect()
    try:
        daily_cols = {
            str(r[0])
            for r in con.execute(
                "DESCRIBE SELECT * FROM read_parquet(?)",
                [str(snapshot.daily_parquet)],
            ).fetchall()
        }
        order_col_expr = (
            "CAST(COALESCE(order_count, 0) AS BIGINT)"
            if "order_count" in daily_cols
            else "CAST(0 AS BIGINT)"
        )
        daily_df = con.execute(
            f"""
            SELECT
                CAST(date AS DATE) AS date,
                CAST(COALESCE(revenue, 0) AS BIGINT) AS revenue,
                CAST(COALESCE(quantity_sold, 0) AS BIGINT) AS quantity,
                {order_col_expr} AS order_count
            FROM read_parquet(?)
            ORDER BY date ASC
            """,
            [str(snapshot.daily_parquet)],
        ).df()

        if daily_df.empty:
            if not allow_empty:
                raise ValueError(
                    "Tập daily_revenue.parquet trống, không thể trích xuất chuỗi dự báo."
                )
            empty_cols_df = pd.DataFrame(columns=["date", "revenue", "quantity", "order_count"])
            overall_empty = ExtractedScopedSeries(
                scope_type="overall",
                segment_key="ALL",
                category=None,
                df=empty_cols_df,
                first_active_date=None,
                last_active_date=None,
                pre_introduction_days=0,
                observed_in_life_days=0,
                active_sales_days=0,
                in_life_zero_days=0,
                nonzero_ratio=0.0,
                total_revenue_vnd=0,
                total_quantity_sold=0,
                total_orders_count=0,
                calendar_closed_zero_days=0,
            )
            cat_empty_map: dict[str, ExtractedScopedSeries] = {}
            prod_empty_map: dict[str, ExtractedScopedSeries] = {}
            for ext_id, (pname, pcat, c_status) in sorted(catalog_products_meta.items()):
                prod_empty_map[ext_id] = ExtractedScopedSeries(
                    scope_type="product",
                    segment_key=ext_id,
                    category=pcat,
                    df=empty_cols_df,
                    first_active_date=None,
                    last_active_date=None,
                    pre_introduction_days=0,
                    observed_in_life_days=0,
                    active_sales_days=0,
                    in_life_zero_days=0,
                    nonzero_ratio=0.0,
                    total_revenue_vnd=0,
                    total_quantity_sold=0,
                    total_orders_count=0,
                    product_id=ext_id,
                    product_name=pname,
                    catalog_status=c_status,
                )
                cat_clean = (pcat or "").strip()
                if cat_clean and cat_clean not in cat_empty_map:
                    cat_empty_map[cat_clean] = ExtractedScopedSeries(
                        scope_type="category",
                        segment_key=cat_clean,
                        category=cat_clean,
                        df=empty_cols_df,
                        first_active_date=None,
                        last_active_date=None,
                        pre_introduction_days=0,
                        observed_in_life_days=0,
                        active_sales_days=0,
                        in_life_zero_days=0,
                        nonzero_ratio=0.0,
                        total_revenue_vnd=0,
                        total_quantity_sold=0,
                        total_orders_count=0,
                    )
            loc_empty_map: dict[str, ExtractedScopedSeries] = {}
            for loc_db_id, loc_pub_id, loc_code, loc_name, loc_type in active_locations:
                v_chans = tuple(verified_channels_by_loc.get(loc_db_id, []))
                loc_empty_map[loc_pub_id] = ExtractedScopedSeries(
                    scope_type="location",
                    segment_key=loc_pub_id,
                    category=None,
                    df=empty_cols_df,
                    first_active_date=None,
                    last_active_date=None,
                    pre_introduction_days=0,
                    observed_in_life_days=0,
                    active_sales_days=0,
                    in_life_zero_days=0,
                    nonzero_ratio=0.0,
                    total_revenue_vnd=0,
                    total_quantity_sold=0,
                    total_orders_count=0,
                    location_id=loc_pub_id,
                    location_code=loc_code,
                    location_name=loc_name,
                    location_type=loc_type,
                    mapping_verified=bool(v_chans),
                    mapped_channels=v_chans,
                    calendar_closed_zero_days=0,
                )
            empty_cat = SnapshotSeriesCatalog(
                snapshot=snapshot,
                store_start=None,
                store_end=None,
                store_observed_days=0,
                calendar_closed_zero_days=0,
                overall_series=overall_empty,
                category_series=dict(sorted(cat_empty_map.items())),
                product_series=prod_empty_map,
                location_series=loc_empty_map,
            )
            if empty_cache_key is not None:
                with _EMPTY_CATALOG_CACHE_LOCK:
                    if len(_EMPTY_CATALOG_CACHE) >= _EMPTY_CATALOG_CACHE_MAX:
                        _EMPTY_CATALOG_CACHE.clear()
                    _EMPTY_CATALOG_CACHE[empty_cache_key] = (
                        time.monotonic() + _EMPTY_CATALOG_CACHE_TTL_SEC,
                        empty_cat,
                    )
            return empty_cat

        daily_df["date"] = pd.to_datetime(daily_df["date"]).dt.date
        if (
            (daily_df["revenue"] < 0).any()
            or (daily_df["quantity"] < 0).any()
            or (daily_df["order_count"] < 0).any()
        ):
            raise ValueError(
                "Phát hiện doanh thu, sản lượng hoặc số đơn âm trong daily_revenue.parquet."
            )
        if daily_df["date"].duplicated().any():
            raise ValueError("Phát hiện ngày trùng lặp trong daily_revenue.parquet.")

        skipped_days = 0
        if not allow_explicit_zero_fill_store_gaps:
            traded_days = daily_df["date"].tolist()
            stretch, gap_days = _usable_stretch(
                traded_days, closed=set(org_closed_dates), fallback_to_latest=allow_empty
            )
            if stretch is None:
                raise ValueError(
                    f"Chuỗi ngày toàn hệ thống có {gap_days} ngày thiếu chưa có bằng chứng lịch nghỉ."
                )
            inside = (daily_df["date"] >= stretch[0]) & (daily_df["date"] <= stretch[1])
            skipped_days = int((~inside).sum())
            daily_df = daily_df[inside].reset_index(drop=True)
        store_start: date = daily_df["date"].min()
        store_end: date = daily_df["date"].max()
        expected_span = (store_end - store_start).days + 1
        all_calendar_dates = [store_start + timedelta(days=i) for i in range(expected_span)]
        observed_dates_set = set(daily_df["date"].tolist())
        missing_dates = [d for d in all_calendar_dates if d not in observed_dates_set]

        evidenced_closed_count = 0
        if missing_dates:
            evidenced_closed_count = sum(1 for d in missing_dates if d in org_closed_dates)
            full_spine = pd.DataFrame({"date": all_calendar_dates})
            daily_df = full_spine.merge(daily_df, on="date", how="left")
            for col in ("revenue", "quantity", "order_count"):
                daily_df[col] = daily_df[col].fillna(0).astype("int64")

        store_dates: list[date] = daily_df["date"].tolist()
        store_days = len(store_dates)

        has_silver = (
            snapshot.silver_valid_parquet is not None and snapshot.silver_valid_parquet.is_file()
        )
        silver_columns: set[str] = set()
        if has_silver:
            # Every series below reads the same days as the overall one
            con.execute(
                "CREATE TEMP TABLE stretch_sales AS SELECT * FROM read_parquet($path)"
                " WHERE CAST(order_date AS DATE) BETWEEN $first AND $last",
                {"path": str(snapshot.silver_valid_parquet), "first": store_start, "last": store_end},
            )
            silver_columns = {str(r[0]) for r in con.execute("DESCRIBE stretch_sales").fetchall()}
        if has_silver and "order_count" not in daily_cols:
            sv_orders_df = con.execute(
                """
                SELECT
                    CAST(order_date AS DATE) AS date,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count
                FROM stretch_sales
                GROUP BY 1
                ORDER BY 1 ASC
                """
            ).df()
            if not sv_orders_df.empty:
                sv_orders_df["date"] = pd.to_datetime(sv_orders_df["date"]).dt.date
                daily_df = daily_df.drop(columns=["order_count"]).merge(
                    sv_orders_df, on="date", how="left"
                )
                daily_df["order_count"] = daily_df["order_count"].fillna(0).astype("int64")

        overall_active = int(
            ((daily_df["revenue"] > 0) | (daily_df["quantity"] > 0) | (daily_df["order_count"] > 0)).sum()
        )
        overall_zeros = max(0, store_days - overall_active - evidenced_closed_count)
        overall_series = ExtractedScopedSeries(
            scope_type="overall",
            segment_key="ALL",
            category=None,
            df=daily_df.reset_index(drop=True),
            first_active_date=store_start,
            last_active_date=store_end,
            pre_introduction_days=0,
            observed_in_life_days=store_days,
            active_sales_days=overall_active,
            in_life_zero_days=overall_zeros,
            nonzero_ratio=round(overall_active / store_days, 4) if store_days > 0 else 0.0,
            total_revenue_vnd=int(daily_df["revenue"].sum()),
            total_quantity_sold=int(daily_df["quantity"].sum()),
            total_orders_count=int(daily_df["order_count"].sum()),
            calendar_closed_zero_days=evidenced_closed_count,
        )

        cat_series_map: dict[str, ExtractedScopedSeries] = {}
        prod_series_map: dict[str, ExtractedScopedSeries] = {}
        loc_series_map: dict[str, ExtractedScopedSeries] = {}

        if has_silver:
            # Verify overall daily order_count reconciliation when order_count was in daily_revenue
            if "order_count" in daily_cols:
                silver_daily_orders_sum = int(
                    con.execute(
                        """
                        SELECT COALESCE(SUM(cnt), 0)
                        FROM (
                            SELECT CAST(order_date AS DATE) AS d, COUNT(DISTINCT order_id) AS cnt
                            FROM stretch_sales
                            GROUP BY 1
                        )
                        """
                    ).fetchone()[0]  # type: ignore[index]
                )
                if silver_daily_orders_sum != overall_series.total_orders_count:
                    raise ValueError(
                        "Tổng số đơn theo ngày từ Silver không khớp với Gold daily_revenue.order_count."
                    )

            # 1. Category daily series
            cat_daily = con.execute(
                """
                SELECT
                    TRIM(CAST(category AS VARCHAR)) AS category,
                    CAST(order_date AS DATE) AS date,
                    CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT) AS revenue,
                    CAST(COALESCE(SUM(quantity), 0) AS BIGINT) AS quantity,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count
                FROM stretch_sales
                WHERE category IS NOT NULL AND TRIM(CAST(category AS VARCHAR)) <> ''
                GROUP BY 1, 2
                ORDER BY 1 ASC, 2 ASC
                """
            ).df()

            if not cat_daily.empty:
                cat_daily["date"] = pd.to_datetime(cat_daily["date"]).dt.date
                cat_rev_sum = int(cat_daily["revenue"].sum())
                cat_qty_sum = int(cat_daily["quantity"].sum())
                if (
                    cat_rev_sum != overall_series.total_revenue_vnd
                    or cat_qty_sum != overall_series.total_quantity_sold
                ):
                    raise ValueError(
                        "Tổng doanh thu/sản lượng theo danh mục từ Silver không khớp với Gold daily_revenue."
                    )

                cat_totals = (
                    cat_daily.groupby("category", as_index=False)[
                        ["revenue", "quantity", "order_count"]
                    ]
                    .sum()
                    .sort_values(by=["revenue", "category"], ascending=[False, True])
                )
                for _, crow in cat_totals.iterrows():
                    cat_name = str(crow["category"])
                    sub = cat_daily[cat_daily["category"] == cat_name][
                        ["date", "revenue", "quantity", "order_count"]
                    ].copy()
                    active_sub = sub[
                        (sub["revenue"] > 0) | (sub["quantity"] > 0) | (sub["order_count"] > 0)
                    ]
                    if active_sub.empty:
                        cat_series_map[cat_name] = ExtractedScopedSeries(
                            scope_type="category",
                            segment_key=cat_name,
                            category=cat_name,
                            df=pd.DataFrame(columns=["date", "revenue", "quantity", "order_count"]),
                            first_active_date=None,
                            last_active_date=None,
                            pre_introduction_days=store_days,
                            observed_in_life_days=0,
                            active_sales_days=0,
                            in_life_zero_days=0,
                            nonzero_ratio=0.0,
                            total_revenue_vnd=0,
                            total_quantity_sold=0,
                            total_orders_count=0,
                        )
                        continue

                    first_act: date = active_sub["date"].min()
                    last_act: date = active_sub["date"].max()
                    pre_intro = sum(1 for d in store_dates if d < first_act)
                    in_life_dates = [d for d in store_dates if d >= first_act]
                    closed_in_life = sum(1 for d in in_life_dates if d in org_closed_dates)
                    spine_df = pd.DataFrame({"date": in_life_dates})
                    merged = spine_df.merge(sub, on="date", how="left")
                    for col in ("revenue", "quantity", "order_count"):
                        merged[col] = merged[col].fillna(0).astype("int64")

                    obs_days = len(merged)
                    act_days = int(
                        (
                            (merged["revenue"] > 0)
                            | (merged["quantity"] > 0)
                            | (merged["order_count"] > 0)
                        ).sum()
                    )
                    zero_days = max(0, obs_days - act_days - closed_in_life)
                    cat_series_map[cat_name] = ExtractedScopedSeries(
                        scope_type="category",
                        segment_key=cat_name,
                        category=cat_name,
                        df=merged.reset_index(drop=True),
                        first_active_date=first_act,
                        last_active_date=last_act,
                        pre_introduction_days=pre_intro,
                        observed_in_life_days=obs_days,
                        active_sales_days=act_days,
                        in_life_zero_days=zero_days,
                        nonzero_ratio=round(act_days / obs_days, 4) if obs_days > 0 else 0.0,
                        total_revenue_vnd=int(merged["revenue"].sum()),
                        total_quantity_sold=int(merged["quantity"].sum()),
                        total_orders_count=int(merged["order_count"].sum()),
                        calendar_closed_zero_days=closed_in_life,
                    )

            # 2. Product / SKU daily series (independent per product_id)
            prod_daily = con.execute(
                """
                SELECT
                    TRIM(CAST(product_id AS VARCHAR)) AS product_id,
                    MIN(TRIM(CAST(product_name AS VARCHAR))) AS product_name,
                    MIN(TRIM(CAST(category AS VARCHAR))) AS category,
                    CAST(order_date AS DATE) AS date,
                    CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT) AS revenue,
                    CAST(COALESCE(SUM(quantity), 0) AS BIGINT) AS quantity,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count
                FROM stretch_sales
                WHERE product_id IS NOT NULL AND TRIM(CAST(product_id AS VARCHAR)) <> ''
                GROUP BY 1, 4
                ORDER BY 1 ASC, 4 ASC
                """
            ).df()

            if not prod_daily.empty:
                prod_daily["date"] = pd.to_datetime(prod_daily["date"]).dt.date
                prod_rev_sum = int(prod_daily["revenue"].sum())
                prod_qty_sum = int(prod_daily["quantity"].sum())
                if (
                    prod_rev_sum != overall_series.total_revenue_vnd
                    or prod_qty_sum != overall_series.total_quantity_sold
                ):
                    raise ValueError(
                        "Tổng doanh thu/sản lượng theo mặt hàng từ Silver không khớp với Gold daily_revenue."
                    )

                # Fast index split by product_id instead of O(P * rows) boolean scans
                grouped_by_pid = {
                    str(pid): grp for pid, grp in prod_daily.groupby("product_id", sort=False)
                }
                prod_totals = (
                    prod_daily.groupby("product_id", as_index=False)
                    .agg(
                        product_name=("product_name", "first"),
                        category=("category", "first"),
                        revenue=("revenue", "sum"),
                        quantity=("quantity", "sum"),
                        order_count=("order_count", "sum"),
                    )
                    .sort_values(by=["revenue", "product_id"], ascending=[False, True])
                )
                store_dates_arr = np.array(store_dates, dtype=object)

                for _, prow in prod_totals.iterrows():
                    pid = str(prow["product_id"])
                    db_meta = catalog_products_meta.get(pid)
                    pname = db_meta[0] if db_meta is not None else str(prow["product_name"] or pid)
                    pcat = (
                        str(prow["category"])
                        if prow["category"]
                        else (db_meta[1] if db_meta is not None else "Chưa phân loại")
                    )
                    c_status: Literal["ACTIVE", "INACTIVE", "UNLISTED"] = (
                        db_meta[2] if db_meta is not None else "UNLISTED"
                    )

                    sub = grouped_by_pid[pid][
                        ["date", "revenue", "quantity", "order_count"]
                    ].copy()
                    active_sub = sub[
                        (sub["revenue"] > 0) | (sub["quantity"] > 0) | (sub["order_count"] > 0)
                    ]
                    if active_sub.empty:
                        prod_series_map[pid] = ExtractedScopedSeries(
                            scope_type="product",
                            segment_key=pid,
                            category=pcat,
                            df=pd.DataFrame(columns=["date", "revenue", "quantity", "order_count"]),
                            first_active_date=None,
                            last_active_date=None,
                            pre_introduction_days=store_days,
                            observed_in_life_days=0,
                            active_sales_days=0,
                            in_life_zero_days=0,
                            nonzero_ratio=0.0,
                            total_revenue_vnd=0,
                            total_quantity_sold=0,
                            total_orders_count=0,
                            product_id=pid,
                            product_name=pname,
                            catalog_status=c_status,
                        )
                        continue

                    first_act_p: date = active_sub["date"].min()
                    last_act_p: date = active_sub["date"].max()
                    mask_in_life = store_dates_arr >= first_act_p
                    pre_intro_p = int(np.sum(~mask_in_life))
                    in_life_dates_p = store_dates_arr[mask_in_life].tolist()
                    closed_in_life_p = (
                        sum(1 for d in in_life_dates_p if d in org_closed_dates)
                        if org_closed_dates
                        else 0
                    )

                    spine_p = pd.DataFrame({"date": in_life_dates_p})
                    merged_p = spine_p.merge(sub, on="date", how="left")
                    for col in ("revenue", "quantity", "order_count"):
                        merged_p[col] = merged_p[col].fillna(0).astype("int64")

                    obs_p = len(merged_p)
                    act_p = int(
                        (
                            (merged_p["revenue"] > 0)
                            | (merged_p["quantity"] > 0)
                            | (merged_p["order_count"] > 0)
                        ).sum()
                    )
                    zero_p = max(0, obs_p - act_p - closed_in_life_p)
                    prod_series_map[pid] = ExtractedScopedSeries(
                        scope_type="product",
                        segment_key=pid,
                        category=pcat,
                        df=merged_p.reset_index(drop=True),
                        first_active_date=first_act_p,
                        last_active_date=last_act_p,
                        pre_introduction_days=pre_intro_p,
                        observed_in_life_days=obs_p,
                        active_sales_days=act_p,
                        in_life_zero_days=zero_p,
                        nonzero_ratio=round(act_p / obs_p, 4) if obs_p > 0 else 0.0,
                        total_revenue_vnd=int(merged_p["revenue"].sum()),
                        total_quantity_sold=int(merged_p["quantity"].sum()),
                        total_orders_count=int(merged_p["order_count"].sum()),
                        product_id=pid,
                        product_name=pname,
                        catalog_status=c_status,
                        calendar_closed_zero_days=closed_in_life_p,
                    )

            # Append any zero-sale products present in PostgreSQL catalog
            for ext_id, (pname, pcat, c_status) in sorted(catalog_products_meta.items()):
                if ext_id in prod_series_map:
                    continue
                prod_series_map[ext_id] = ExtractedScopedSeries(
                    scope_type="product",
                    segment_key=ext_id,
                    category=pcat,
                    df=pd.DataFrame(columns=["date", "revenue", "quantity", "order_count"]),
                    first_active_date=None,
                    last_active_date=None,
                    pre_introduction_days=store_days,
                    observed_in_life_days=0,
                    active_sales_days=0,
                    in_life_zero_days=0,
                    nonzero_ratio=0.0,
                    total_revenue_vnd=0,
                    total_quantity_sold=0,
                    total_orders_count=0,
                    product_id=ext_id,
                    product_name=pname,
                    catalog_status=c_status,
                )

            # 3. Branch daily series: a sale belongs to the branch written on it, else to the branch of its verified channel
            if active_locations:
                channel_rows = [
                    (channel, loc_pub_id)
                    for loc_db_id, loc_pub_id, *_ in active_locations
                    for channel in verified_channels_by_loc.get(loc_db_id, [])
                ]
                con.execute("CREATE TEMP TABLE channel_places (channel VARCHAR, place VARCHAR)")
                if channel_rows:
                    insert_rows(con, "channel_places", channel_rows)
                own_place = (
                    "NULLIF(TRIM(CAST(s.location_id AS VARCHAR)), '')"
                    if "location_id" in silver_columns
                    else "CAST(NULL AS VARCHAR)"
                )
                place_daily = con.execute(
                    f"""
                    SELECT
                        COALESCE({own_place}, m.place) AS place,
                        CAST(s.order_date AS DATE) AS date,
                        CAST(COALESCE(SUM(s.line_revenue), 0) AS BIGINT) AS revenue,
                        CAST(COALESCE(SUM(s.quantity), 0) AS BIGINT) AS quantity,
                        CAST(COUNT(DISTINCT s.order_id) AS BIGINT) AS order_count
                    FROM stretch_sales s
                    LEFT JOIN channel_places m ON m.channel = TRIM(CAST(s.channel AS VARCHAR))
                    WHERE COALESCE({own_place}, m.place) IS NOT NULL
                    GROUP BY 1, 2
                    ORDER BY 1 ASC, 2 ASC
                    """
                ).df()
                if not place_daily.empty:
                    place_daily["date"] = pd.to_datetime(place_daily["date"]).dt.date

                for loc_db_id, loc_pub_id, loc_code, loc_name, loc_type in active_locations:
                    v_chans = tuple(verified_channels_by_loc.get(loc_db_id, []))
                    loc_closed_set = loc_closed_by_id.get(loc_db_id, org_closed_dates)
                    loc_sub = place_daily[place_daily["place"] == loc_pub_id][
                        ["date", "revenue", "quantity", "order_count"]
                    ].copy()
                    has_source = bool(v_chans) or not loc_sub.empty

                    active_loc_sub = loc_sub[
                        (loc_sub["revenue"] > 0)
                        | (loc_sub["quantity"] > 0)
                        | (loc_sub["order_count"] > 0)
                    ]
                    if active_loc_sub.empty:
                        loc_series_map[loc_pub_id] = ExtractedScopedSeries(
                            scope_type="location",
                            segment_key=loc_pub_id,
                            category=None,
                            df=pd.DataFrame(columns=["date", "revenue", "quantity", "order_count"]),
                            first_active_date=None,
                            last_active_date=None,
                            pre_introduction_days=store_days,
                            observed_in_life_days=0,
                            active_sales_days=0,
                            in_life_zero_days=0,
                            nonzero_ratio=0.0,
                            total_revenue_vnd=0,
                            total_quantity_sold=0,
                            total_orders_count=0,
                            location_id=loc_pub_id,
                            location_code=loc_code,
                            location_name=loc_name,
                            location_type=loc_type,
                            mapping_verified=has_source,
                            mapped_channels=v_chans,
                            calendar_closed_zero_days=0,
                        )
                        continue

                    first_act_l: date = active_loc_sub["date"].min()
                    last_act_l: date = active_loc_sub["date"].max()
                    pre_intro_l = sum(1 for d in store_dates if d < first_act_l)
                    in_life_dates_l = [d for d in store_dates if d >= first_act_l]
                    closed_in_life_l = sum(1 for d in in_life_dates_l if d in loc_closed_set)

                    spine_l = pd.DataFrame({"date": in_life_dates_l})
                    merged_l = spine_l.merge(loc_sub, on="date", how="left")
                    for col in ("revenue", "quantity", "order_count"):
                        merged_l[col] = merged_l[col].fillna(0).astype("int64")

                    obs_l = len(merged_l)
                    act_l = int(
                        (
                            (merged_l["revenue"] > 0)
                            | (merged_l["quantity"] > 0)
                            | (merged_l["order_count"] > 0)
                        ).sum()
                    )
                    zero_l = max(0, obs_l - act_l - closed_in_life_l)
                    loc_series_map[loc_pub_id] = ExtractedScopedSeries(
                        scope_type="location",
                        segment_key=loc_pub_id,
                        category=None,
                        df=merged_l.reset_index(drop=True),
                        first_active_date=first_act_l,
                        last_active_date=last_act_l,
                        pre_introduction_days=pre_intro_l,
                        observed_in_life_days=obs_l,
                        active_sales_days=act_l,
                        in_life_zero_days=zero_l,
                        nonzero_ratio=round(act_l / obs_l, 4) if obs_l > 0 else 0.0,
                        total_revenue_vnd=int(merged_l["revenue"].sum()),
                        total_quantity_sold=int(merged_l["quantity"].sum()),
                        total_orders_count=int(merged_l["order_count"].sum()),
                        location_id=loc_pub_id,
                        location_code=loc_code,
                        location_name=loc_name,
                        location_type=loc_type,
                        mapping_verified=True,
                        mapped_channels=v_chans,
                        calendar_closed_zero_days=closed_in_life_l,
                    )
    finally:
        con.close()

    catalog = SnapshotSeriesCatalog(
        snapshot=snapshot,
        store_start=store_start,
        store_end=store_end,
        store_observed_days=store_days,
        calendar_closed_zero_days=evidenced_closed_count,
        overall_series=overall_series,
        category_series=cat_series_map,
        product_series=prod_series_map,
        location_series=loc_series_map,
        skipped_days=skipped_days,
    )
    if read_key is not None:
        with _READ_CATALOG_CACHE_LOCK:
            while len(_READ_CATALOG_CACHE) >= _READ_CATALOG_CACHE_MAX:
                _READ_CATALOG_CACHE.pop(next(iter(_READ_CATALOG_CACHE)))
            _READ_CATALOG_CACHE[read_key] = catalog
    return catalog


def _build_honest_assessment_vi(
    *,
    champion_type: ModelType,
    champion_is_ml: bool,
    ml_beats_cv: bool,
    ml_beats_holdout: bool,
    policy_mode: ForecastPolicyMode,
) -> str:
    method_labels: dict[ModelType, str] = {
        ModelType.NAIVE: "phương pháp giữ mức ngày gần nhất",
        ModelType.SEASONAL_NAIVE: "phương pháp lặp theo cùng thứ tuần trước",
        ModelType.MOVING_AVERAGE: "phương pháp trung bình trượt 7 ngày",
        ModelType.CROSTON_SBA: "phương pháp ước lượng cầu ngắt quãng hiệu chỉnh độ chệch",
        ModelType.RIDGE: "hồi quy tuyến tính có điều chuẩn",
        ModelType.HIST_GRADIENT_BOOSTING: "cây tăng cường độ dốc theo bước dự báo",
    }
    champ_name = method_labels[champion_type]
    if policy_mode == "baseline_only_sparse":
        return (
            f"Do chuỗi có tần suất phát sinh thưa (nhiều ngày 0 đơn xen kẽ), hệ thống chủ động áp dụng "
            f"chính sách chỉ chọn trong nhóm đối chứng thích ứng chuỗi thưa ({champ_name}) để tránh quá khớp nhiễu."
        )
    if not champion_is_ml or not ml_beats_cv:
        return (
            f"Qua các cửa sổ kiểm chứng lùi độc lập, {champ_name} đạt sai số ổn định hơn các phương pháp học máy "
            "nên được giữ làm phương án chính thức trung thực, không ép chọn học máy khi không vượt đối chứng."
        )
    if ml_beats_cv and not ml_beats_holdout:
        return (
            f"Phương pháp học máy ({champ_name}) vượt nhóm đối chứng trên chuỗi cửa sổ kiểm chứng lùi, "
            "nhưng trên tập kiểm tra độc lập cuối kỳ mức chênh lệch thu hẹp; cần kết hợp theo dõi sai số thực tế."
        )
    return (
        f"Phương pháp học máy ({champ_name}) vượt toàn bộ nhóm phương pháp đối chứng cả trên chuỗi kiểm chứng lùi nhiều cửa sổ "
        "lẫn trên tập kiểm tra độc lập cuối kỳ."
    )


def _train_and_serialize_single_slot(
    *,
    series_info: ExtractedScopedSeries,
    target_metric: ForecastTargetMetric,
    horizon: ForecastHorizon,
    suite_run_id: str,
    slot_dir: Path,
    data_classification: str,
    is_demo: bool,
    currency: str,
    snapshot_id: str | None,
    data_fingerprint: str | None,
    max_folds: int = 4,
    hgbr_max_iter: int = 60,
) -> dict[str, Any]:
    """Train, multi-window backtest, conformal-calibrate, holdout-test, and serialize one scoped slot."""
    split_cfg = SPLIT_CONFIG_BY_HORIZON[horizon]
    protocol_version = PROTOCOL_BY_HORIZON[horizon]
    unit_code = UNIT_CODE_BY_TARGET[target_metric]

    adi, cv2, demand_regime, policy_mode = compute_demand_diagnostics(series_info, target_metric)
    use_intermittent_covs = (
        series_info.scope_type in ("product", "location")
        or demand_regime in ("intermittent", "lumpy", "low_count_sparse")
    )
    allow_ml = policy_mode != "baseline_only_sparse"
    include_intermittent_bl = use_intermittent_covs

    feature_specs = select_feature_specs_for_scope_and_horizon(
        horizon=horizon,
        use_intermittent_covariates=use_intermittent_covs,
    )
    feature_names = [s.name for s in feature_specs]

    X, Y, cutoff_dates = FeatureEngineer.build_direct_forecasting_dataset(
        series_info.df,
        horizon=horizon,
        min_history_required=split_cfg.warmup_days,
        target_col=target_metric,
        specs=feature_specs,
    )

    split_data = TimeSeriesDataSplitter.split(
        X,
        Y,
        cutoff_dates,
        test_size=split_cfg.test_origins,
        val_size=split_cfg.val_origins,
        cal_size=split_cfg.cal_origins,
        min_train_size=split_cfg.min_train_origins,
        horizon=horizon,
    )

    min_cal_origin = pd.Timestamp(split_data.dates_cal[0])
    dev_indices = [
        i
        for i, d in enumerate(cutoff_dates)
        if (pd.Timestamp(d) + pd.Timedelta(days=horizon)) < min_cal_origin
    ]
    X_dev = X.iloc[dev_indices].reset_index(drop=True)
    Y_dev = Y.iloc[dev_indices].reset_index(drop=True)
    dates_dev = [cutoff_dates[i] for i in dev_indices]

    max_dev_target = pd.Timestamp(dates_dev[-1]) + pd.Timedelta(days=horizon)
    if max_dev_target >= min_cal_origin:
        raise RuntimeError("Target-date embargo violated between dev pool and calibration split.")
    if max(split_data.target_dates_cal) >= min(split_data.dates_test):
        raise RuntimeError("Target-date embargo violated between calibration and holdout test split.")

    eff_hgbr_iter = (
        min(hgbr_max_iter, 40) if series_info.scope_type == "product" else hgbr_max_iter
    )

    expanding_bt = MultiWindowBacktester.run_suite(
        X_dev,
        Y_dev,
        dates_dev,
        horizon=horizon,
        strategy="expanding",
        max_folds=max_folds,
        fold_eval_origins=split_cfg.val_origins,
        min_train_origins=split_cfg.min_train_origins,
        rolling_window_origins=120,
        hgbr_max_iter=eff_hgbr_iter,
        include_intermittent_baseline=include_intermittent_bl,
        allow_ml_candidates=allow_ml,
    )
    rolling_bt = MultiWindowBacktester.run_suite(
        X_dev,
        Y_dev,
        dates_dev,
        horizon=horizon,
        strategy="rolling",
        max_folds=max_folds,
        fold_eval_origins=split_cfg.val_origins,
        min_train_origins=split_cfg.min_train_origins,
        rolling_window_origins=120,
        hgbr_max_iter=eff_hgbr_iter,
        include_intermittent_baseline=include_intermittent_bl,
        allow_ml_candidates=allow_ml,
    )

    champion_type = expanding_bt.selected_champion_type
    champion_is_ml = expanding_bt.champion_is_ml
    ml_beats_cv = expanding_bt.ml_beats_best_baseline

    candidate_display_names: dict[ModelType, str] = {
        ModelType.NAIVE: "Giữ mức ngày gần nhất",
        ModelType.SEASONAL_NAIVE: "Lặp theo cùng thứ tuần trước",
        ModelType.MOVING_AVERAGE: "Trung bình trượt 7 ngày",
        ModelType.CROSTON_SBA: "Nhịp cầu ngắt quãng hiệu chỉnh độ chệch",
        ModelType.RIDGE: "Hồi quy tuyến tính có điều chuẩn",
        ModelType.HIST_GRADIENT_BOOSTING: "Cây tăng cường độ dốc theo bước dự báo",
    }
    active_candidates = resolve_candidate_order(
        include_intermittent_baseline=include_intermittent_bl,
        allow_ml_candidates=allow_ml,
    )
    factories = build_fresh_candidate_factories(horizon, hgbr_max_iter=eff_hgbr_iter)
    fitted_dev_models: dict[ModelType, object] = {}
    models_dict_for_compare: dict[str, tuple[str, object]] = {}
    for mtype in active_candidates:
        inst = factories[mtype]()
        if hasattr(inst, "fit"):
            inst.fit(X_dev, Y_dev)  # type: ignore[attr-defined]
        fitted_dev_models[mtype] = inst
        models_dict_for_compare[mtype.value] = (candidate_display_names[mtype], inst)

    nominal_coverage = 0.80
    champ_dev = fitted_dev_models[champion_type]
    conformal_radii, cal_status, cal_method, cal_n = calibrate_prediction_intervals(
        champ_dev,
        split_data.X_cal,
        split_data.Y_cal,
        nominal_level=nominal_coverage,
    )

    holdout_comparisons, _, _ = compare_models(
        models_dict_for_compare,
        split_data.X_test,
        split_data.Y_test,
        split_data.dates_test,
        champion_model_id=champion_type.value,
        selection_mode="validation_champion",
    )
    y_test_true = split_data.Y_test.to_numpy(dtype=float)
    y_test_pred = np.maximum(0.0, np.asarray(champ_dev.predict(split_data.X_test), dtype=float))  # type: ignore[attr-defined]
    holdout_eval_m = compute_metrics(
        y_test_true,
        y_test_pred,
        start_date=pd.Timestamp(split_data.dates_test[0]).date(),
        end_date=pd.Timestamp(split_data.dates_test[-1]).date(),
    )
    holdout_mae = holdout_eval_m.mae
    holdout_rmse = holdout_eval_m.rmse
    holdout_wape = holdout_eval_m.wape
    holdout_steps = holdout_eval_m.horizon_step_metrics

    cov_report = evaluate_interval_coverage(
        champ_dev,
        split_data.X_test,
        split_data.Y_test,
        conformal_radii,
        nominal_level=nominal_coverage,
        interval_status=cal_status,
        interval_method=cal_method,
        calibration_sample_count=cal_n,
    )
    emp_overall = cov_report.empirical_coverage
    step_coverage = cov_report.step_coverage

    baseline_id_set = {m.value for m in BASELINE_MODEL_TYPES}
    best_holdout_bl = min(
        [c for c in holdout_comparisons if c.model_type in baseline_id_set],
        key=lambda c: (c.wape if c.wape is not None else float("inf"), c.mae),
    )
    holdout_ml_list = [c for c in holdout_comparisons if c.model_type not in baseline_id_set]
    if not holdout_ml_list:
        ml_beats_holdout = False
    else:
        best_holdout_ml = min(
            holdout_ml_list,
            key=lambda c: (c.wape if c.wape is not None else float("inf"), c.mae),
        )
        if best_holdout_ml.wape is not None and best_holdout_bl.wape is not None:
            ml_beats_holdout = best_holdout_ml.wape < (best_holdout_bl.wape - 1e-9)
        else:
            ml_beats_holdout = best_holdout_ml.mae < (best_holdout_bl.mae - 1e-9)

    # Final production refit of selected champion on full observed X, Y
    final_champion = factories[champion_type]()
    if hasattr(final_champion, "fit"):
        final_champion.fit(X, Y)  # type: ignore[attr-defined]

    series_vals = series_info.df[target_metric].reset_index(drop=True)
    date_ts = pd.to_datetime(series_info.df["date"]).reset_index(drop=True)
    latest_idx = len(series_info.df) - 1
    cutoff_dt = date_ts.iloc[latest_idx].date()
    latest_feats = FeatureEngineer.extract_features_at_cutoff(
        series_vals, date_ts, cutoff_idx=latest_idx, specs=feature_specs
    )
    X_latest = pd.DataFrame([latest_feats], columns=feature_names)
    raw_preds = np.maximum(0.0, np.asarray(final_champion.predict(X_latest), dtype=float)[0])  # type: ignore[attr-defined]

    now_utc = _utc_now()
    predictions: list[ScopedForecastPoint] = []
    for h in range(1, horizon + 1):
        pred_int = max(0, int(round(float(raw_preds[h - 1]))))
        if cal_status == IntervalStatus.CALIBRATED and conformal_radii is not None:
            radius = float(conformal_radii[h - 1])
            low_int: int | None = max(0, int(round(max(0.0, float(raw_preds[h - 1]) - radius))))
            high_int: int | None = max(pred_int, int(round(float(raw_preds[h - 1]) + radius)))
            assert low_int is not None
            low_int = min(low_int, pred_int)
            conf_lvl: float | None = nominal_coverage
        else:
            low_int = None
            high_int = None
            conf_lvl = None
        predictions.append(
            ScopedForecastPoint(
                step=h,
                date=cutoff_dt + timedelta(days=h),
                predicted_value=pred_int,
                lower_bound=low_int,
                upper_bound=high_int,
                confidence_level=conf_lvl,
            )
        )

    hist_points = recent_history(series_info, target_metric, horizon)

    total_pred = sum(p.predicted_value for p in predictions)
    avg_pred = int(round(total_pred / horizon))
    champ_cv_entry = next(
        (c for c in expanding_bt.aggregated_candidates if c.model_type == champion_type),
        None,
    )
    cv_mean_wape = champ_cv_entry.mean_wape if champ_cv_entry is not None else None

    model_id = (
        f"scoped_{champion_type.value}_h{horizon}_{target_metric}_"
        f"{now_utc.strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(3)}"
    )

    readiness_note = (
        f"Đã huấn luyện và kiểm chứng lùi {expanding_bt.n_folds} cửa sổ thời gian độc lập "
        "(áp dụng chính sách đối chứng chuyên biệt cho chuỗi thưa)."
        if policy_mode == "baseline_only_sparse"
        else f"Đã huấn luyện và kiểm chứng lùi {expanding_bt.n_folds} cửa sổ thời gian độc lập."
    )

    forecast_payload = ScopedForecastResponse(
        status="READY",
        scope_type=series_info.scope_type,
        segment_key=series_info.segment_key,
        category=series_info.category,
        product_id=series_info.product_id,
        product_name=series_info.product_name,
        location_id=series_info.location_id,
        location_name=series_info.location_name,
        target_metric=target_metric,
        unit_code=unit_code,
        currency=currency,
        horizon=horizon,
        protocol_version=protocol_version,
        demand_regime=demand_regime,
        policy_mode=policy_mode,
        adi=adi,
        cv2=cv2,
        suite_run_id=suite_run_id,
        model_id=model_id,
        model_type=champion_type,
        model_status=ModelStatus.RELEASED,
        champion_is_ml=champion_is_ml,
        ml_beats_best_baseline_cv=ml_beats_cv,
        ml_beats_best_baseline_holdout=ml_beats_holdout,
        data_readiness=DataReadinessStatus.READY,
        observed_days=series_info.observed_in_life_days,
        active_sales_days=series_info.active_sales_days,
        in_life_zero_days=series_info.in_life_zero_days,
        calendar_closed_zero_days=series_info.calendar_closed_zero_days,
        pre_introduction_days=series_info.pre_introduction_days,
        minimum_required_days=split_cfg.minimum_required_days,
        readiness_message_vi=readiness_note,
        generated_at=now_utc,
        cutoff_date=cutoff_dt,
        forecast_start_date=predictions[0].date,
        forecast_end_date=predictions[-1].date,
        total_predicted_value=total_pred,
        average_daily_predicted=avg_pred,
        holdout_mae=holdout_mae,
        holdout_rmse=holdout_rmse,
        holdout_wape=holdout_wape,
        cv_mean_wape=cv_mean_wape,
        interval_status=cal_status,
        interval_method=cal_method,
        nominal_coverage=nominal_coverage if cal_status == IntervalStatus.CALIBRATED else None,
        empirical_coverage=emp_overall,
        snapshot_id=snapshot_id,
        data_fingerprint=data_fingerprint,
        data_classification=data_classification,
        is_demo=is_demo,
        historical_context=hist_points,
        predictions=predictions,
    )

    test_distinct_dates = len(
        {pd.Timestamp(td).date() for td in split_data.target_dates_test}
    )
    test_cells = len(split_data.dates_test) * horizon
    test_overlap = test_cells - test_distinct_dates

    limitations = [
        (
            f"Mỗi cửa sổ kiểm chứng đánh giá {split_cfg.val_origins} điểm gốc liên tiếp ({split_cfg.val_origins * horizon} ô mục tiêu, "
            f"trong đó có {max(0, split_cfg.val_origins * horizon - (split_cfg.val_origins + horizon - 1))} ô cùng ngày giao nhau giữa các bước dự báo); "
            "cần đọc đồng thời sai số gộp và sai số tách riêng từng bước +1..+H."
        ),
        "Chưa tích hợp biến ngoại sinh tương lai như lịch khuyến mãi, thay đổi giá bán, ngày lễ âm lịch hoặc tình trạng đứt hàng tại quầy.",
    ]
    if horizon >= 30:
        limitations.append(
            "Ở kỳ hạn 30 ngày (bước +15..+30), độ bất định tăng dần do các biến lịch sử được khóa cứng tại ngày chốt; cần dùng khoảng tham khảo kèm kế hoạch rà soát định kỳ."
        )
    if series_info.in_life_zero_days > 0:
        limitations.append(
            f"Chuỗi lịch sử có {series_info.in_life_zero_days} ngày không phát sinh giao dịch trong giai đoạn vẫn mở bán."
        )
    if series_info.calendar_closed_zero_days > 0:
        limitations.append(
            f"Chuỗi bao gồm {series_info.calendar_closed_zero_days} ngày đóng cửa/nghỉ lễ có bằng chứng từ lịch vận hành."
        )
    if series_info.scope_type == "product" and series_info.catalog_status == "INACTIVE":
        limitations.append(
            "Mặt hàng đang gắn trạng thái ngừng bán trong danh mục vận hành; cần xác nhận lại trạng thái kinh doanh trước khi dùng dự báo để nhập hàng."
        )

    evaluation_payload = ScopedEvaluationResponse(
        scope_type=series_info.scope_type,
        segment_key=series_info.segment_key,
        category=series_info.category,
        product_id=series_info.product_id,
        product_name=series_info.product_name,
        location_id=series_info.location_id,
        location_name=series_info.location_name,
        target_metric=target_metric,
        unit_code=unit_code,
        currency=currency,
        horizon=horizon,
        protocol_version=protocol_version,
        demand_regime=demand_regime,
        policy_mode=policy_mode,
        suite_run_id=suite_run_id,
        model_id=model_id,
        champion_model_type=champion_type,
        champion_is_ml=champion_is_ml,
        ml_beats_best_baseline_cv=ml_beats_cv,
        ml_beats_best_baseline_holdout=ml_beats_holdout,
        honest_assessment_vi=_build_honest_assessment_vi(
            champion_type=champion_type,
            champion_is_ml=champion_is_ml,
            ml_beats_cv=ml_beats_cv,
            ml_beats_holdout=ml_beats_holdout,
            policy_mode=policy_mode,
        ),
        snapshot_id=snapshot_id,
        data_fingerprint=data_fingerprint,
        data_classification=data_classification,
        is_demo=is_demo,
        holdout_window=HoldoutEvaluationWindowSummary(
            protocol_version=protocol_version,
            warmup_days=split_cfg.warmup_days,
            embargo_days=horizon,
            dev_origins=len(dates_dev),
            cal_origins=len(split_data.dates_cal),
            test_origins=len(split_data.dates_test),
            test_origin_start=pd.Timestamp(split_data.dates_test[0]).date(),
            test_origin_end=pd.Timestamp(split_data.dates_test[-1]).date(),
            test_target_start=min(pd.Timestamp(d).date() for d in split_data.target_dates_test),
            test_target_end=max(pd.Timestamp(d).date() for d in split_data.target_dates_test),
            evaluated_cells=test_cells,
            distinct_target_dates=test_distinct_dates,
            overlapping_target_cells=test_overlap,
            calibration_method=cal_method,
            nominal_coverage=nominal_coverage if cal_status == IntervalStatus.CALIBRATED else None,
            empirical_coverage_overall=emp_overall,
        ),
        holdout_candidates=holdout_comparisons,
        holdout_step_metrics=holdout_steps,
        step_coverage=step_coverage,
        expanding_backtest=expanding_bt,
        rolling_backtest=rolling_bt,
        causal_features=[
            CausalFeatureSpecItem(
                name=s.name,
                label_vi=s.label_vi,
                source_kind=s.source_kind,
                min_offset_from_cutoff=s.min_offset_from_cutoff,
                max_offset_from_cutoff=s.max_offset_from_cutoff,
                required_warmup_days=s.required_warmup_days,
            )
            for s in feature_specs
        ],
        covariate_availability=build_covariate_availability_for_horizon(horizon),
        limitations=limitations,
    )

    slot_dir.mkdir(parents=True, exist_ok=True)
    joblib_path = slot_dir / "model.joblib"
    joblib.dump(final_champion, joblib_path, compress=3)
    joblib_sha = compute_file_sha256(joblib_path)

    fc_sha = _atomic_write_json(
        slot_dir / "forecast.json",
        forecast_payload.model_dump(mode="json"),
        compact=True,
    )
    ev_sha = _atomic_write_json(
        slot_dir / "evaluation.json",
        evaluation_payload.model_dump(mode="json"),
        compact=True,
    )

    return {
        "status": "READY",
        "scope_type": series_info.scope_type,
        "segment_key": series_info.segment_key,
        "category": series_info.category,
        "product_id": series_info.product_id,
        "location_id": series_info.location_id,
        "mapped_channels": list(series_info.mapped_channels) if series_info.scope_type == "location" else None,
        "target_metric": target_metric,
        "horizon": horizon,
        "demand_regime": demand_regime,
        "policy_mode": policy_mode,
        "model_id": model_id,
        "model_type": champion_type.value,
        "champion_is_ml": champion_is_ml,
        "ml_beats_best_baseline_cv": ml_beats_cv,
        "ml_beats_best_baseline_holdout": ml_beats_holdout,
        "holdout_wape": holdout_wape,
        "cv_mean_wape": cv_mean_wape,
        "total_predicted_value": total_pred,
        "slot_relpath": slot_dir.name,
        "model_joblib_sha256": joblib_sha,
        "forecast_json_sha256": fc_sha,
        "evaluation_json_sha256": ev_sha,
    }


def run_scoped_forecast_suite(
    *,
    settings: Settings,
    models_dir: Path | None = None,
    scopes: tuple[ForecastScopeType, ...] = ("overall", "category", "product", "location"),
    horizons: tuple[ForecastHorizon, ...] = (7, 14, 30),
    targets: tuple[ForecastTargetMetric, ...] = ("revenue", "quantity", "order_count"),
    categories_filter: list[str] | None = None,
    products_filter: list[str] | None = None,
    locations_filter: list[str] | None = None,
    products_limit: int | None = None,
    include_overall: bool | None = None,
    max_folds: int = 4,
    hgbr_max_iter: int = 60,
    max_workers: int = 4,
    strict_require_ready: bool = False,
    activate_immediately: bool = True,
) -> dict[str, Any]:
    """Run multi-window backtest & scoped training into an immutable run directory with atomic cutover.

    Guarantees:
    - Root <models_dir>/active_model.json is NEVER touched.
    - If any unexpected error (or strict readiness failure) occurs, staging is cleaned up and
      any previously active scoped suite remains 100% intact.
    - When updating a subset of scopes/horizons/segments on the same snapshot, previously trained
      valid slots for other combinations are preserved atomically in the new suite.
    """
    snapshot = pin_active_snapshot(settings)
    catalog = extract_snapshot_series_catalog(snapshot, settings=settings)
    resolved_models_dir = (models_dir or settings.forecast_models_dir or DEFAULT_MODELS_DIR).resolve()
    scoped_root = resolved_models_dir / "scoped"
    runs_root = scoped_root / "runs"
    runs_root.mkdir(parents=True, exist_ok=True)

    now_utc = _utc_now()
    suite_run_id = f"suite_{now_utc.strftime('%Y%m%d_%H%M%S_%f')}_{secrets.token_hex(3)}"
    staging_dir = runs_root / f".staging_{suite_run_id}"
    final_run_dir = runs_root / suite_run_id

    data_classification = snapshot.manifest.data_classification
    is_demo = data_classification != "REAL_DATA"
    currency = snapshot.manifest.currency or "VND"
    snapshot_id = snapshot.manifest.snapshot_id or snapshot.manifest.gold_run_id
    data_fingerprint = snapshot.manifest.data_fingerprint

    active_pointer_path = scoped_root / "active_scoped_suite.json"
    prior_suite_id: str | None = None
    prior_slots: dict[str, dict[str, Any]] = {}
    prior_run_dir: Path | None = None
    if active_pointer_path.is_file():
        try:
            ptr = json.loads(active_pointer_path.read_text(encoding="utf-8"))
            prev_id = ptr.get("active_suite_run_id")
            if isinstance(prev_id, str) and _SAFE_ID_RE.match(prev_id):
                cand_dir = (runs_root / prev_id).resolve()
                if cand_dir.is_dir():
                    prior_suite_id = prev_id
                    mcand = cand_dir / "suite_manifest.json"
                    if mcand.is_file():
                        mp = json.loads(mcand.read_text(encoding="utf-8"))
                        if mp.get("data_fingerprint") == data_fingerprint:
                            prior_slots = dict(mp.get("slots", {}))
                            prior_run_dir = cand_dir
        except Exception:
            prior_slots = {}

    eff_scopes = set(scopes)
    if include_overall is False:
        eff_scopes.discard("overall")
    elif include_overall is True:
        eff_scopes.add("overall")

    series_to_process: list[ExtractedScopedSeries] = []
    if "overall" in eff_scopes:
        series_to_process.append(catalog.overall_series)

    if "category" in eff_scopes:
        cat_allow = set(categories_filter) if categories_filter is not None else None
        for cat_name, cat_series in catalog.category_series.items():
            if cat_allow is not None and cat_name not in cat_allow:
                continue
            series_to_process.append(cat_series)

    if "product" in eff_scopes:
        prod_allow = set(products_filter) if products_filter is not None else None
        chosen = [
            prod_series
            for pid, prod_series in catalog.product_series.items()
            if prod_allow is None or pid in prod_allow
        ]
        if products_limit is not None:
            # The products that brought in the most money over the last 90 days
            chosen.sort(key=lambda item: (-int(item.df["revenue"].tail(90).sum()), item.segment_key))
            chosen = chosen[:products_limit]
        series_to_process.extend(chosen)

    if "location" in eff_scopes:
        loc_allow = set(locations_filter) if locations_filter is not None else None
        for lid, loc_series in catalog.location_series.items():
            if loc_allow is not None and lid not in loc_allow:
                continue
            series_to_process.append(loc_series)

    try:
        staging_dir.mkdir(parents=True, exist_ok=False)
        merged_slots: dict[str, dict[str, Any]] = {}

        if prior_run_dir is not None and prior_slots:
            for skey, smeta in prior_slots.items():
                rel = smeta.get("slot_relpath")
                if smeta.get("status") == "READY" and isinstance(rel, str) and _SAFE_ID_RE.match(rel):
                    src_slot = prior_run_dir / rel
                    if src_slot.is_dir():
                        shutil.copytree(src_slot, staging_dir / rel)
                        merged_slots[skey] = dict(smeta)
                elif smeta.get("status") != "READY":
                    merged_slots[skey] = dict(smeta)

        insufficient_count = 0
        ready_work_items: list[tuple[str, ExtractedScopedSeries, ForecastTargetMetric, ForecastHorizon]] = []

        for s_info in series_to_process:
            for t_metric in targets:
                for hz in horizons:
                    skey = make_series_slot_key(
                        s_info.scope_type, s_info.segment_key, t_metric, hz
                    )
                    r_status, min_days, r_msg = evaluate_series_readiness_for_horizon(
                        s_info, hz, t_metric
                    )
                    if r_status != DataReadinessStatus.READY:
                        if strict_require_ready:
                            raise ValueError(r_msg)
                        insufficient_count += 1
                        _, _, d_regime, p_mode = compute_demand_diagnostics(s_info, t_metric)
                        merged_slots[skey] = {
                            "status": "INSUFFICIENT_DATA",
                            "scope_type": s_info.scope_type,
                            "segment_key": s_info.segment_key,
                            "category": s_info.category,
                            "product_id": s_info.product_id,
                            "location_id": s_info.location_id,
                            "target_metric": t_metric,
                            "horizon": hz,
                            "demand_regime": d_regime,
                            "policy_mode": p_mode,
                            "observed_days": s_info.observed_in_life_days,
                            "active_sales_days": s_info.active_sales_days,
                            "in_life_zero_days": s_info.in_life_zero_days,
                            "calendar_closed_zero_days": s_info.calendar_closed_zero_days,
                            "pre_introduction_days": s_info.pre_introduction_days,
                            "minimum_required_days": min_days,
                            "readiness_message_vi": r_msg,
                        }
                        continue

                    slot_dir = staging_dir / skey
                    if slot_dir.exists():
                        shutil.rmtree(slot_dir)
                    ready_work_items.append((skey, s_info, t_metric, hz))

        def _execute_item(
            item: tuple[str, ExtractedScopedSeries, ForecastTargetMetric, ForecastHorizon],
        ) -> tuple[str, dict[str, Any]]:
            skey, s_info, t_metric, hz = item
            meta = _train_and_serialize_single_slot(
                series_info=s_info,
                target_metric=t_metric,
                horizon=hz,
                suite_run_id=suite_run_id,
                slot_dir=staging_dir / skey,
                data_classification=data_classification,
                is_demo=is_demo,
                currency=currency,
                snapshot_id=snapshot_id,
                data_fingerprint=data_fingerprint,
                max_folds=max_folds,
                hgbr_max_iter=hgbr_max_iter,
            )
            return skey, meta

        trained_count = 0
        if len(ready_work_items) <= 4 or max_workers <= 1:
            for item in ready_work_items:
                skey, slot_meta = _execute_item(item)
                merged_slots[skey] = slot_meta
                trained_count += 1
        else:
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                for skey, slot_meta in pool.map(_execute_item, ready_work_items):
                    merged_slots[skey] = slot_meta
                    trained_count += 1

        suite_manifest = {
            "suite_run_id": suite_run_id,
            "trained_at": now_utc.isoformat(),
            "previous_suite_run_id": prior_suite_id,
            "source_namespace": snapshot.manifest.source_namespace,
            "snapshot_id": snapshot_id,
            "gold_run_id": snapshot.manifest.gold_run_id,
            "data_fingerprint": data_fingerprint,
            "daily_parquet_sha256": compute_file_sha256(snapshot.daily_parquet),
            "silver_parquet_sha256": (
                compute_file_sha256(snapshot.silver_valid_parquet)
                if snapshot.silver_valid_parquet and snapshot.silver_valid_parquet.is_file()
                else None
            ),
            "data_classification": data_classification,
            "is_demo": is_demo,
            "currency": currency,
            "store_period_start": catalog.store_start.isoformat(),
            "store_period_end": catalog.store_end.isoformat(),
            "store_observed_days": catalog.store_observed_days,
            "calendar_closed_zero_days": catalog.calendar_closed_zero_days,
            "trained_slots_count": sum(1 for v in merged_slots.values() if v.get("status") == "READY"),
            "insufficient_slots_count": sum(
                1 for v in merged_slots.values() if v.get("status") != "READY"
            ),
            "slots": merged_slots,
        }
        manifest_sha = _atomic_write_json(staging_dir / "suite_manifest.json", suite_manifest)
        os.replace(staging_dir, final_run_dir)
    except Exception:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise

    if activate_immediately:
        if prior_suite_id:
            _atomic_write_json(
                scoped_root / "rollback_scoped_suite.json",
                {
                    "rollback_suite_run_id": prior_suite_id,
                    "recorded_at": now_utc.isoformat(),
                },
            )

        _atomic_write_json(
            active_pointer_path,
            {
                "active_suite_run_id": suite_run_id,
                "suite_manifest_sha256": manifest_sha,
                "snapshot_id": snapshot_id,
                "data_fingerprint": data_fingerprint,
                "updated_at": now_utc.isoformat(),
            },
        )

    return {
        "suite_run_id": suite_run_id,
        "suite_manifest_sha256": manifest_sha,
        "activated": activate_immediately,
        "snapshot_id": snapshot_id,
        "data_fingerprint": data_fingerprint,
        "trained_in_this_run": trained_count,
        "insufficient_in_this_run": insufficient_count,
        "total_ready_slots": suite_manifest["trained_slots_count"],
    }


def _still_usable(suite: dict[str, Any], *, snapshot: ResolvedGoldSnapshot, last_day: date | None) -> bool:
    """A forecast made a few sales ago is still worth showing, as long as it comes from the same shop's data."""
    try:
        cutoff = date.fromisoformat(str(suite.get("store_period_end")))
    except ValueError:
        return False
    return (
        suite.get("source_namespace") == snapshot.manifest.source_namespace
        and suite.get("data_classification") == snapshot.manifest.data_classification
        and last_day is not None
        and timedelta(0) <= last_day - cutoff <= timedelta(days=MAX_FORECAST_AGE_DAYS)
    )


class ScopedForecastRepository:
    """Read-only tamper-evident repository serving overall, category, product (SKU), and location forecasts."""

    def __init__(self, settings: Settings, models_dir: Path | None = None) -> None:
        self.settings = settings
        self.models_dir = (models_dir or settings.forecast_models_dir or DEFAULT_MODELS_DIR).resolve()
        self.scoped_root = self.models_dir / "scoped"

    def load_verified_suite(self) -> tuple[Path, dict[str, Any]] | None:
        pointer_path = self.scoped_root / "active_scoped_suite.json"
        if not pointer_path.is_file():
            return None
        try:
            ptr = json.loads(pointer_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise DataSourceUnavailableError(
                "Con trỏ dự báo mở rộng bị hỏng hoặc không hợp lệ."
            ) from exc

        if not isinstance(ptr, dict):
            raise DataSourceUnavailableError("Con trỏ dự báo mở rộng không đúng định dạng.")

        run_id = ptr.get("active_suite_run_id")
        expected_sha = ptr.get("suite_manifest_sha256")
        if not isinstance(run_id, str) or not _SAFE_ID_RE.match(run_id):
            raise DataSourceUnavailableError("Định danh phiên dự báo mở rộng không hợp lệ.")

        runs_root = (self.scoped_root / "runs").resolve()
        run_dir = (runs_root / run_id).resolve()
        try:
            run_dir.relative_to(runs_root)
        except ValueError as exc:
            raise DataSourceUnavailableError("Đường dẫn phiên dự báo nằm ngoài phạm vi.") from exc

        manifest_file = run_dir / "suite_manifest.json"
        if not manifest_file.is_file():
            raise DataSourceUnavailableError("Thiếu tệp mô tả phiên dự báo mở rộng.")

        if isinstance(expected_sha, str) and expected_sha:
            if compute_file_sha256(manifest_file) != expected_sha:
                raise DataSourceUnavailableError(
                    "Mã kiểm tra toàn vẹn của phiên dự báo mở rộng không khớp."
                )

        try:
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        except Exception as exc:
            raise DataSourceUnavailableError("Tệp mô tả phiên dự báo mở rộng bị lỗi.") from exc

        return run_dir, manifest

    def active_data_fingerprint(self) -> str | None:
        """Which sales the forecast in use was made from. None when there is no readable forecast."""
        try:
            loaded = self.load_verified_suite()
        except DataSourceUnavailableError:
            return None
        return str(loaded[1].get("data_fingerprint") or "") or None if loaded is not None else None

    def _verify_slot_artifacts(
        self,
        run_dir: Path,
        slot_meta: dict[str, Any],
    ) -> Path:
        rel = slot_meta.get("slot_relpath")
        if not isinstance(rel, str) or not _SAFE_ID_RE.match(rel):
            raise DataSourceUnavailableError("Đường dẫn thành phần dự báo không hợp lệ.")
        slot_dir = (run_dir / rel).resolve()
        try:
            slot_dir.relative_to(run_dir)
        except ValueError as exc:
            raise DataSourceUnavailableError("Đường dẫn thành phần dự báo không hợp lệ.") from exc

        for fname, sha_key in (
            ("model.joblib", "model_joblib_sha256"),
            ("forecast.json", "forecast_json_sha256"),
            ("evaluation.json", "evaluation_json_sha256"),
        ):
            fpath = slot_dir / fname
            expected = slot_meta.get(sha_key)
            if not fpath.is_file() or not isinstance(expected, str):
                raise DataSourceUnavailableError("Thiếu tệp thành phần dự báo bắt buộc.")
            if compute_file_sha256(fpath) != expected:
                raise DataSourceUnavailableError(
                    "Phát hiện sai lệch mã kiểm tra toàn vẹn của thành phần dự báo."
                )
        return slot_dir

    def get_capabilities(
        self,
        *,
        location_scope: UserLocationScope | None = None,
        session: Session | None = None,
    ) -> ScopedForecastCapabilitiesResponse:
        min_h7 = SPLIT_CONFIG_BY_HORIZON[7].minimum_required_days
        min_h14 = SPLIT_CONFIG_BY_HORIZON[14].minimum_required_days
        min_h30 = SPLIT_CONFIG_BY_HORIZON[30].minimum_required_days

        is_branch_scoped = (
            location_scope is not None
            and location_scope.enforced
            and not location_scope.has_all_access
        )
        allowed_loc_ids = (
            set(location_scope.allowed_location_public_ids)
            if is_branch_scoped and location_scope is not None
            else None
        )

        boundary_note = (
            "Tài khoản đang được phân quyền theo chi nhánh: chỉ hiển thị và phục vụ dự báo của các đơn vị được cấp phép (7, 14 và 30 ngày cho doanh thu, sản lượng và số đơn hàng)."
            if is_branch_scoped
            else (
                "Hỗ trợ dự báo độc lập 7, 14 và 30 ngày cho toàn hệ thống, danh mục ngành hàng, từng mặt hàng đủ lịch sử "
                "và các chi nhánh đã xác minh ánh xạ kênh bán (theo doanh thu, sản lượng bán và số đơn hàng)."
            )
        )
        cov_by_hz = {
            "7": build_covariate_availability_for_horizon(7),
            "14": build_covariate_availability_for_horizon(14),
            "30": build_covariate_availability_for_horizon(30),
        }

        try:
            snapshot = pin_active_snapshot(self.settings)
            catalog = extract_snapshot_series_catalog(
                snapshot, settings=self.settings, session=session, allow_empty=True
            )
        except (GoldDatasetNotReadyError, ValueError):
            return ScopedForecastCapabilitiesResponse(
                status="NOT_READY",
                location_access_mode="SCOPED" if is_branch_scoped else "ALL_LOCATIONS",
                data_classification=self.settings.sales_default_classification,
                is_demo=self.settings.sales_default_classification != "REAL_DATA",
                store_observed_days=0,
                minimum_days_h7=min_h7,
                minimum_days_h14=min_h14,
                minimum_days_h30=min_h30,
                overall_readiness_h7=DataReadinessStatus.NOT_READY,
                overall_readiness_h14=DataReadinessStatus.NOT_READY,
                overall_readiness_h30=DataReadinessStatus.NOT_READY,
                supported_scopes=["location"]
                if is_branch_scoped
                else ["overall", "category", "product", "location"],
                scope_boundary_note_vi=boundary_note,
                covariate_availability_by_horizon=cov_by_hz,
            )

        loaded = self.load_verified_suite()
        suite_manifest = loaded[1] if loaded is not None else None
        slots = suite_manifest.get("slots", {}) if suite_manifest is not None else {}

        snap_id = snapshot.manifest.snapshot_id or snapshot.manifest.gold_run_id
        snap_fp = snapshot.manifest.data_fingerprint

        suite_matches = (
            suite_manifest is not None
            and suite_manifest.get("data_fingerprint") == snap_fp
        )
        if suite_manifest is None:
            top_status = "NOT_TRAINED"
        elif not suite_matches:
            top_status = "SOURCE_MISMATCH"
        else:
            top_status = "READY"

        def _is_slot_ready(
            sc: ForecastScopeType,
            seg: str,
            tm: ForecastTargetMetric,
            hz: ForecastHorizon,
            expected_chans: tuple[str, ...] | None = None,
        ) -> bool:
            if not suite_matches:
                return False
            sk = make_series_slot_key(sc, seg, tm, hz)
            smeta = slots.get(sk, {})
            if smeta.get("status") != "READY":
                return False
            if sc == "location" and expected_chans is not None:
                if smeta.get("mapped_channels") != list(expected_chans):
                    return False
            return True

        cat_items: list[CategorySeriesReadinessItem] = []
        prod_items: list[ProductSeriesReadinessItem] = []
        if not is_branch_scoped:
            for cat_name, c_info in catalog.category_series.items():
                r7, _, msg7 = evaluate_series_readiness_for_horizon(c_info, 7, "revenue")
                r14, _, msg14 = evaluate_series_readiness_for_horizon(c_info, 14, "revenue")
                r30, _, msg30 = evaluate_series_readiness_for_horizon(c_info, 30, "revenue")
                adi, cv2, d_reg, p_mode = compute_demand_diagnostics(c_info, "revenue")
                note = (
                    msg7
                    if r7 != DataReadinessStatus.READY
                    else (msg14 if r14 != DataReadinessStatus.READY else msg30)
                )
                cat_items.append(
                    CategorySeriesReadinessItem(
                        category=cat_name,
                        first_active_date=c_info.first_active_date,
                        last_active_date=c_info.last_active_date,
                        pre_introduction_days=c_info.pre_introduction_days,
                        observed_in_life_days=c_info.observed_in_life_days,
                        active_sales_days=c_info.active_sales_days,
                        in_life_zero_days=c_info.in_life_zero_days,
                        nonzero_ratio=c_info.nonzero_ratio,
                        adi=adi,
                        cv2=cv2,
                        demand_regime=d_reg,
                        policy_mode=p_mode,
                        total_revenue_vnd=c_info.total_revenue_vnd,
                        total_quantity_sold=c_info.total_quantity_sold,
                        total_orders_count=c_info.total_orders_count,
                        readiness_h7=r7,
                        readiness_h14=r14,
                        readiness_h30=r30,
                        trained_h7_revenue=_is_slot_ready("category", cat_name, "revenue", 7),
                        trained_h7_quantity=_is_slot_ready("category", cat_name, "quantity", 7),
                        trained_h7_order_count=_is_slot_ready("category", cat_name, "order_count", 7),
                        trained_h14_revenue=_is_slot_ready("category", cat_name, "revenue", 14),
                        trained_h14_quantity=_is_slot_ready("category", cat_name, "quantity", 14),
                        trained_h14_order_count=_is_slot_ready("category", cat_name, "order_count", 14),
                        trained_h30_revenue=_is_slot_ready("category", cat_name, "revenue", 30),
                        trained_h30_quantity=_is_slot_ready("category", cat_name, "quantity", 30),
                        trained_h30_order_count=_is_slot_ready("category", cat_name, "order_count", 30),
                        status_note_vi=note,
                    )
                )

            for pid, p_info in catalog.product_series.items():
                r7, _, msg7 = evaluate_series_readiness_for_horizon(p_info, 7, "quantity")
                r14, _, msg14 = evaluate_series_readiness_for_horizon(p_info, 14, "quantity")
                r30, _, msg30 = evaluate_series_readiness_for_horizon(p_info, 30, "quantity")
                adi, cv2, d_reg, p_mode = compute_demand_diagnostics(p_info, "quantity")
                note = (
                    msg7
                    if r7 != DataReadinessStatus.READY
                    else (msg14 if r14 != DataReadinessStatus.READY else msg30)
                )
                prod_items.append(
                    ProductSeriesReadinessItem(
                        product_id=pid,
                        product_name=p_info.product_name or pid,
                        category=p_info.category or "Chưa phân loại",
                        catalog_status=p_info.catalog_status,
                        first_active_date=p_info.first_active_date,
                        last_active_date=p_info.last_active_date,
                        pre_introduction_days=p_info.pre_introduction_days,
                        observed_in_life_days=p_info.observed_in_life_days,
                        active_sales_days=p_info.active_sales_days,
                        in_life_zero_days=p_info.in_life_zero_days,
                        nonzero_ratio=p_info.nonzero_ratio,
                        adi=adi,
                        cv2=cv2,
                        demand_regime=d_reg,
                        policy_mode=p_mode,
                        total_revenue_vnd=p_info.total_revenue_vnd,
                        total_quantity_sold=p_info.total_quantity_sold,
                        total_orders_count=p_info.total_orders_count,
                        readiness_h7=r7,
                        readiness_h14=r14,
                        readiness_h30=r30,
                        trained_h7_revenue=_is_slot_ready("product", pid, "revenue", 7),
                        trained_h7_quantity=_is_slot_ready("product", pid, "quantity", 7),
                        trained_h7_order_count=_is_slot_ready("product", pid, "order_count", 7),
                        trained_h14_revenue=_is_slot_ready("product", pid, "revenue", 14),
                        trained_h14_quantity=_is_slot_ready("product", pid, "quantity", 14),
                        trained_h14_order_count=_is_slot_ready("product", pid, "order_count", 14),
                        trained_h30_revenue=_is_slot_ready("product", pid, "revenue", 30),
                        trained_h30_quantity=_is_slot_ready("product", pid, "quantity", 30),
                        trained_h30_order_count=_is_slot_ready("product", pid, "order_count", 30),
                        status_note_vi=note,
                    )
                )

        loc_items: list[LocationSeriesReadinessItem] = []
        for lid, l_info in catalog.location_series.items():
            if allowed_loc_ids is not None and lid not in allowed_loc_ids:
                continue
            r7, _, msg7 = evaluate_series_readiness_for_horizon(l_info, 7, "revenue")
            r14, _, msg14 = evaluate_series_readiness_for_horizon(l_info, 14, "revenue")
            r30, _, msg30 = evaluate_series_readiness_for_horizon(l_info, 30, "revenue")
            adi, cv2, d_reg, p_mode = compute_demand_diagnostics(l_info, "revenue")
            note = (
                msg7
                if r7 != DataReadinessStatus.READY
                else (msg14 if r14 != DataReadinessStatus.READY else msg30)
            )
            chans = l_info.mapped_channels
            loc_items.append(
                LocationSeriesReadinessItem(
                    location_id=lid,
                    location_code=l_info.location_code or lid,
                    location_name=l_info.location_name or lid,
                    location_type=l_info.location_type or "STORE",
                    mapping_verified=l_info.mapping_verified,
                    mapped_channels=list(chans),
                    calendar_closed_zero_days=l_info.calendar_closed_zero_days,
                    first_active_date=l_info.first_active_date,
                    last_active_date=l_info.last_active_date,
                    pre_introduction_days=l_info.pre_introduction_days,
                    observed_in_life_days=l_info.observed_in_life_days,
                    active_sales_days=l_info.active_sales_days,
                    in_life_zero_days=l_info.in_life_zero_days,
                    nonzero_ratio=l_info.nonzero_ratio,
                    adi=adi,
                    cv2=cv2,
                    demand_regime=d_reg,
                    policy_mode=p_mode,
                    total_revenue_vnd=l_info.total_revenue_vnd,
                    total_quantity_sold=l_info.total_quantity_sold,
                    total_orders_count=l_info.total_orders_count,
                    readiness_h7=r7,
                    readiness_h14=r14,
                    readiness_h30=r30,
                    trained_h7_revenue=_is_slot_ready("location", lid, "revenue", 7, chans),
                    trained_h7_quantity=_is_slot_ready("location", lid, "quantity", 7, chans),
                    trained_h7_order_count=_is_slot_ready("location", lid, "order_count", 7, chans),
                    trained_h14_revenue=_is_slot_ready("location", lid, "revenue", 14, chans),
                    trained_h14_quantity=_is_slot_ready("location", lid, "quantity", 14, chans),
                    trained_h14_order_count=_is_slot_ready("location", lid, "order_count", 14, chans),
                    trained_h30_revenue=_is_slot_ready("location", lid, "revenue", 30, chans),
                    trained_h30_quantity=_is_slot_ready("location", lid, "quantity", 30, chans),
                    trained_h30_order_count=_is_slot_ready("location", lid, "order_count", 30, chans),
                    status_note_vi=note,
                )
            )

        ov_h7, _, _ = evaluate_series_readiness_for_horizon(catalog.overall_series, 7, "revenue")
        ov_h14, _, _ = evaluate_series_readiness_for_horizon(catalog.overall_series, 14, "revenue")
        ov_h30, _, _ = evaluate_series_readiness_for_horizon(catalog.overall_series, 30, "revenue")

        trained_at_dt: datetime | None = None
        if suite_manifest and isinstance(suite_manifest.get("trained_at"), str):
            try:
                trained_at_dt = datetime.fromisoformat(suite_manifest["trained_at"])
            except ValueError:
                trained_at_dt = None

        return ScopedForecastCapabilitiesResponse(
            status=top_status,  # type: ignore[arg-type]
            location_access_mode="SCOPED" if is_branch_scoped else "ALL_LOCATIONS",
            suite_run_id=suite_manifest.get("suite_run_id") if suite_manifest else None,
            trained_at=trained_at_dt,
            snapshot_id=snap_id,
            data_fingerprint=snap_fp,
            source_namespace=snapshot.manifest.source_namespace,
            data_classification=snapshot.manifest.data_classification,
            is_demo=snapshot.manifest.data_classification != "REAL_DATA",
            currency=snapshot.manifest.currency or "VND",
            store_period_start=None if is_branch_scoped else catalog.store_start,
            store_period_end=None if is_branch_scoped else catalog.store_end,
            store_observed_days=0 if is_branch_scoped else catalog.store_observed_days,
            calendar_closed_zero_days=0 if is_branch_scoped else catalog.calendar_closed_zero_days,
            minimum_days_h7=min_h7,
            minimum_days_h14=min_h14,
            minimum_days_h30=min_h30,
            overall_readiness_h7=DataReadinessStatus.NOT_READY if is_branch_scoped else ov_h7,
            overall_readiness_h14=DataReadinessStatus.NOT_READY if is_branch_scoped else ov_h14,
            overall_readiness_h30=DataReadinessStatus.NOT_READY if is_branch_scoped else ov_h30,
            supported_scopes=["location"]
            if is_branch_scoped
            else ["overall", "category", "product", "location"],
            supported_targets=["revenue", "quantity", "order_count"],
            supported_horizons=[7, 14, 30],
            unsupported_horizons=[],
            sku_scope_supported=not is_branch_scoped,
            location_scope_supported=True,
            scope_boundary_note_vi=boundary_note,
            categories=cat_items,
            products=prod_items,
            locations=loc_items,
            covariate_availability_by_horizon=cov_by_hz,
        )

    def _resolve_requested_series(
        self,
        catalog: SnapshotSeriesCatalog,
        scope_type: ForecastScopeType,
        *,
        category: str | None = None,
        product_id: str | None = None,
        location_id: str | None = None,
    ) -> ExtractedScopedSeries:
        if scope_type == "overall":
            return catalog.overall_series
        if scope_type == "category":
            cat_clean = (category or "").strip()
            if not cat_clean:
                raise HTTPException(
                    status_code=422,
                    detail="Cần chỉ rõ tên danh mục ngành hàng khi truy vấn phạm vi theo danh mục.",
                )
            if cat_clean not in catalog.category_series:
                raise HTTPException(
                    status_code=404,
                    detail="Không tìm thấy danh mục ngành hàng được yêu cầu trong dữ liệu hiện hành.",
                )
            return catalog.category_series[cat_clean]
        if scope_type == "product":
            pid_clean = (product_id or "").strip()
            if not pid_clean:
                raise HTTPException(
                    status_code=422,
                    detail="Cần chỉ rõ mã mặt hàng khi truy vấn phạm vi dự báo theo mặt hàng.",
                )
            if pid_clean not in catalog.product_series:
                raise HTTPException(
                    status_code=404,
                    detail="Không tìm thấy mặt hàng được yêu cầu trong dữ liệu hiện hành.",
                )
            return catalog.product_series[pid_clean]

        lid_clean = (location_id or "").strip()
        if not lid_clean:
            raise HTTPException(
                status_code=422,
                detail="Cần chỉ rõ mã đơn vị/chi nhánh khi truy vấn phạm vi dự báo theo chi nhánh.",
            )
        if lid_clean not in catalog.location_series:
            raise HTTPException(
                status_code=404,
                detail="Không tìm thấy đơn vị/chi nhánh được yêu cầu trong dữ liệu hiện hành.",
            )
        return catalog.location_series[lid_clean]

    def get_scoped_latest(
        self,
        *,
        scope_type: ForecastScopeType = "overall",
        category: str | None = None,
        product_id: str | None = None,
        location_id: str | None = None,
        target_metric: ForecastTargetMetric = "revenue",
        horizon: ForecastHorizon = 7,
        session: Session | None = None,
    ) -> ScopedForecastResponse:
        try:
            snapshot = pin_active_snapshot(self.settings)
            catalog = extract_snapshot_series_catalog(
                snapshot, settings=self.settings, session=session, allow_empty=True
            )
        except (GoldDatasetNotReadyError, ValueError) as exc:
            raise DataSourceUnavailableError(
                "Nguồn dữ liệu phân tích chưa sẵn sàng để cung cấp kết quả dự báo."
            ) from exc

        s_info = self._resolve_requested_series(
            catalog,
            scope_type,
            category=category,
            product_id=product_id,
            location_id=location_id,
        )
        r_status, min_days, r_msg = evaluate_series_readiness_for_horizon(
            s_info, horizon, target_metric
        )
        adi, cv2, d_reg, p_mode = compute_demand_diagnostics(s_info, target_metric)
        unit_code = UNIT_CODE_BY_TARGET[target_metric]
        protocol = PROTOCOL_BY_HORIZON[horizon]
        snap_id = snapshot.manifest.snapshot_id or snapshot.manifest.gold_run_id
        snap_fp = snapshot.manifest.data_fingerprint
        data_cls = snapshot.manifest.data_classification
        is_demo = data_cls != "REAL_DATA"
        currency = snapshot.manifest.currency or "VND"

        hist_points = recent_history(s_info, target_metric, horizon)

        base_fields: dict[str, Any] = {
            "scope_type": s_info.scope_type,
            "segment_key": s_info.segment_key,
            "category": s_info.category,
            "product_id": s_info.product_id,
            "product_name": s_info.product_name,
            "location_id": s_info.location_id,
            "location_name": s_info.location_name,
            "target_metric": target_metric,
            "unit_code": unit_code,
            "currency": currency,
            "horizon": horizon,
            "protocol_version": protocol,
            "demand_regime": d_reg,
            "policy_mode": p_mode,
            "adi": adi,
            "cv2": cv2,
            "data_readiness": r_status,
            "observed_days": s_info.observed_in_life_days,
            "active_sales_days": s_info.active_sales_days,
            "in_life_zero_days": s_info.in_life_zero_days,
            "calendar_closed_zero_days": s_info.calendar_closed_zero_days,
            "pre_introduction_days": s_info.pre_introduction_days,
            "minimum_required_days": min_days,
            "interval_status": IntervalStatus.UNAVAILABLE,
            "snapshot_id": snap_id,
            "data_fingerprint": snap_fp,
            "data_classification": data_cls,
            "is_demo": is_demo,
            "historical_context": hist_points,
            "predictions": [],
        }

        if r_status != DataReadinessStatus.READY:
            return ScopedForecastResponse(
                status="INSUFFICIENT_DATA",
                model_status=ModelStatus.INSUFFICIENT_DATA,
                readiness_message_vi=r_msg,
                **base_fields,
            )

        loaded = self.load_verified_suite()
        if loaded is None:
            return ScopedForecastResponse(
                status="NOT_TRAINED",
                model_status=ModelStatus.NOT_TRAINED,
                readiness_message_vi="Chuỗi dữ liệu đã đủ điều kiện nhưng chưa chạy tiến trình tạo dự báo mở rộng.",
                **base_fields,
            )

        run_dir, suite_manifest = loaded
        is_outdated = suite_manifest.get("data_fingerprint") != snap_fp
        if is_outdated and not _still_usable(suite_manifest, snapshot=snapshot, last_day=catalog.store_end):
            return ScopedForecastResponse(
                status="SOURCE_MISMATCH",
                suite_run_id=suite_manifest.get("suite_run_id"),
                model_status=ModelStatus.NOT_TRAINED,
                readiness_message_vi="Dữ liệu bán hàng đã sang phiên bản mới; cần cập nhật lại dự báo.",
                **base_fields,
            )

        skey = make_series_slot_key(s_info.scope_type, s_info.segment_key, target_metric, horizon)
        slot_meta = suite_manifest.get("slots", {}).get(skey)
        if not isinstance(slot_meta, dict) or slot_meta.get("status") != "READY":
            return ScopedForecastResponse(
                status="NOT_TRAINED",
                suite_run_id=suite_manifest.get("suite_run_id"),
                model_status=ModelStatus.NOT_TRAINED,
                readiness_message_vi="Tổ hợp phạm vi, chỉ tiêu và kỳ hạn này chưa được tạo dự báo trong phiên hiện hành.",
                **base_fields,
            )

        if s_info.scope_type == "location":
            saved_chans = slot_meta.get("mapped_channels")
            if saved_chans is not None and list(saved_chans) != list(s_info.mapped_channels):
                return ScopedForecastResponse(
                    status="SOURCE_MISMATCH",
                    suite_run_id=suite_manifest.get("suite_run_id"),
                    model_status=ModelStatus.NOT_TRAINED,
                    readiness_message_vi="Ánh xạ kênh bán của chi nhánh vừa thay đổi; cần cập nhật lại dự báo chi nhánh.",
                    **base_fields,
                )

        slot_dir = self._verify_slot_artifacts(run_dir, slot_meta)
        try:
            parsed = ScopedForecastResponse.model_validate_json(
                (slot_dir / "forecast.json").read_text(encoding="utf-8")
            )
        except Exception as exc:
            raise DataSourceUnavailableError("Nội dung dự báo mở rộng không hợp lệ.") from exc

        # Enrich read-only temporal honesty metadata & any realized actuals (never mutates verified artifact!)
        from app.modules.inventory.lot_service import business_today_vn

        today_vn = business_today_vn()
        window_status: Literal["UPCOMING", "PARTIAL_PAST", "HISTORICAL_PAST"] | None = None
        window_note_vi: str | None = None
        if parsed.forecast_start_date is not None and parsed.forecast_end_date is not None:
            f_start = parsed.forecast_start_date.strftime("%d/%m/%Y")
            f_end = parsed.forecast_end_date.strftime("%d/%m/%Y")
            today_str = today_vn.strftime("%d/%m/%Y")
            cutoff_str = (
                parsed.cutoff_date.strftime("%d/%m/%Y")
                if parsed.cutoff_date is not None
                else "không rõ"
            )
            if parsed.forecast_end_date < today_vn:
                window_status = "HISTORICAL_PAST"
                window_note_vi = (
                    f"Khoảng dự báo {f_start} – {f_end} đã nằm trong quá khứ so với ngày hiện tại "
                    f"({today_str}) vì dữ liệu đầu vào gần nhất dừng ở ngày {cutoff_str}."
                )
            elif parsed.forecast_start_date <= today_vn:
                window_status = "PARTIAL_PAST"
                window_note_vi = (
                    f"Khoảng dự báo {f_start} – {f_end} (tính từ mốc dữ liệu {cutoff_str}) bao gồm "
                    f"một phần ngày đã qua và các ngày sắp tới so với hôm nay ({today_str})."
                )
            else:
                window_status = "UPCOMING"

        actual_by_date: dict[date, int] = {}
        if not s_info.df.empty:
            for _, row in s_info.df.iterrows():
                d_val = row["date"]
                if isinstance(d_val, datetime):
                    d_val = d_val.date()
                actual_by_date[d_val] = max(0, int(row[target_metric]))

        enriched_predictions = [
            pt.model_copy(update={"actual_value": actual_by_date.get(pt.date)})
            if pt.date in actual_by_date
            else pt
            for pt in parsed.predictions
        ]
        history = recent_history(s_info, target_metric, horizon, until=parsed.cutoff_date)
        previous = [point.actual_value for point in history[-horizon:]] if len(history) >= horizon else []
        total = parsed.total_predicted_value
        updates: dict[str, Any] = {
            "historical_context": history,
            "previous_total_value": sum(previous) if previous else None,
            "previous_start_date": history[-horizon].date if previous else None,
            "change_pct": (
                round((total - sum(previous)) / sum(previous) * 100, 2)
                if total is not None and sum(previous) > 0
                else None
            ),
            "evaluated_as_of_date": today_vn,
            "forecast_window_status": window_status,
            "forecast_window_note_vi": window_note_vi,
            "predictions": enriched_predictions,
        }
        if is_outdated:
            # The numbers stay true to the day they were made for; the status and the note say they are not the newest
            updates["status"] = "SOURCE_MISMATCH"
            updates["readiness_message_vi"] = (
                f"Dự báo lập từ dữ liệu bán đến ngày {parsed.cutoff_date:%d/%m/%Y}. "
                "Đơn ghi nhận sau lần lập này sẽ được tính khi cập nhật dự báo."
                if parsed.cutoff_date is not None
                else "Có đơn mới sau lần lập dự báo này. Hãy cập nhật dự báo để tính thêm."
            )
        if catalog.skipped_days:
            message = updates.get("readiness_message_vi") or parsed.readiness_message_vi or ""
            updates["readiness_message_vi"] = (
                f"{message} Dữ liệu bán có quãng trống, nên {catalog.skipped_days} ngày bán "
                "nằm ngoài đoạn liên tục gần nhất không được dùng."
            ).strip()
        return parsed.model_copy(update=updates)

    def get_scoped_evaluation(
        self,
        *,
        scope_type: ForecastScopeType = "overall",
        category: str | None = None,
        product_id: str | None = None,
        location_id: str | None = None,
        target_metric: ForecastTargetMetric = "revenue",
        horizon: ForecastHorizon = 7,
        session: Session | None = None,
    ) -> ScopedEvaluationResponse:
        try:
            snapshot = pin_active_snapshot(self.settings)
            catalog = extract_snapshot_series_catalog(
                snapshot, settings=self.settings, session=session, allow_empty=True
            )
        except (GoldDatasetNotReadyError, ValueError) as exc:
            raise DataSourceUnavailableError(
                "Nguồn dữ liệu phân tích chưa sẵn sàng để cung cấp đánh giá dự báo."
            ) from exc

        s_info = self._resolve_requested_series(
            catalog,
            scope_type,
            category=category,
            product_id=product_id,
            location_id=location_id,
        )
        r_status, _, r_msg = evaluate_series_readiness_for_horizon(s_info, horizon, target_metric)
        if r_status != DataReadinessStatus.READY:
            raise HTTPException(status_code=404, detail=r_msg)

        loaded = self.load_verified_suite()
        if loaded is None:
            raise HTTPException(
                status_code=404,
                detail="Chưa có phiên đánh giá dự báo mở rộng nào được tạo.",
            )

        run_dir, suite_manifest = loaded
        if suite_manifest.get("data_fingerprint") != snapshot.manifest.data_fingerprint:
            raise DataSourceUnavailableError(
                "Phiên đánh giá dự báo hiện có không khớp với phiên bản dữ liệu mới nhất."
            )

        skey = make_series_slot_key(s_info.scope_type, s_info.segment_key, target_metric, horizon)
        slot_meta = suite_manifest.get("slots", {}).get(skey)
        if not isinstance(slot_meta, dict) or slot_meta.get("status") != "READY":
            raise HTTPException(
                status_code=404,
                detail="Chưa có kết quả đánh giá cho tổ hợp phạm vi và kỳ hạn này.",
            )

        if s_info.scope_type == "location":
            saved_chans = slot_meta.get("mapped_channels")
            if saved_chans is not None and list(saved_chans) != list(s_info.mapped_channels):
                raise DataSourceUnavailableError(
                    "Ánh xạ kênh bán của chi nhánh đã thay đổi so với phiên đánh giá dự báo hiện có."
                )

        slot_dir = self._verify_slot_artifacts(run_dir, slot_meta)
        try:
            parsed = ScopedEvaluationResponse.model_validate_json(
                (slot_dir / "evaluation.json").read_text(encoding="utf-8")
            )
        except Exception as exc:
            raise DataSourceUnavailableError("Nội dung đánh giá dự báo mở rộng không hợp lệ.") from exc
        return parsed
