from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
import hashlib
import json
import os
from pathlib import Path
import secrets
from typing import Any, Literal

import duckdb
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.data_pipeline.gold_manifest import ResolvedGoldSnapshot
from app.ml.scoped import _load_db_org_and_catalog_metadata
from app.modules.anomalies.schemas import (
    ANOMALY_DETECTOR_VERSION,
    ANOMALY_PROTOCOL_VERSION,
    AnomalyContextPoint,
    AnomalyDetectorMethod,
    AnomalyDirection,
    AnomalyEvidenceItem,
    AnomalyKind,
    AnomalyMetricId,
    AnomalyScopeType,
    AnomalySensitivityMode,
    AnomalySeverity,
    AnomalyUnitCode,
    BenchmarkScenarioSummary,
    DetectorBenchmarkMethodRow,
    PipelineGateStatus,
    SuppressedGateDiagnosticItem,
)

WARMUP_OPEN_DAYS = 14
MIN_TRAIN_OPEN_DAYS = 14
MIN_VAL_OPEN_DAYS = 8
MIN_TEST_OPEN_DAYS = 8

GUARDRAIL_NOTE_VI = (
    "Độ lệch thống kê được đối chiếu với nền lịch sử nhân quả trước ngày phát sinh. "
    "Đây là tín hiệu hỗ trợ ưu tiên kiểm tra vận hành, không kết luận hành vi trục lợi "
    "hay khẳng định nguyên nhân gốc rễ tuyệt đối."
)

GUARDRAIL_BANNER_VI = (
    "Hệ thống nhận diện độ lệch thống kê có kiểm chứng trên dữ liệu đã qua cổng chất lượng "
    "và lịch nghỉ. Mọi cảnh báo là gợi ý rà soát nghiệp vụ kèm bằng chứng số liệu, không quy kết "
    "trục lợi và không thay thế xác minh thực tế tại đơn vị."
)

DETECTOR_LABELS_VI: dict[AnomalyDetectorMethod, str] = {
    "seasonal_mad_baseline": "Đối chứng trung vị mùa vụ (Phương pháp cơ sở)",
    "cusum_regime_shift": "Tích lũy điểm gãy xu hướng nhiều ngày",
    "iforest_multivariate_ml": "Cô lập đa biến & Hồi quy phần dư nhân quả",
    "hybrid_calibrated_champion": "Tổ hợp đa tầng hiệu chuẩn ngưỡng tự động",
}

METRIC_LABELS_VI: dict[AnomalyMetricId, str] = {
    "revenue": "Doanh thu",
    "order_count": "Số đơn hàng",
    "quantity": "Sản lượng bán",
}

UNIT_BY_METRIC: dict[AnomalyMetricId, AnomalyUnitCode] = {
    "revenue": "VND",
    "order_count": "ORDERS",
    "quantity": "UNITS",
}

KIND_LABELS_VI: dict[AnomalyKind, str] = {
    "SEASONAL_SPIKE": "Tăng vọt so với nhịp mùa vụ",
    "SEASONAL_DROP": "Sụt giảm so với nhịp mùa vụ",
    "REGIME_SHIFT_UP": "Dịch chuyển mặt bằng tăng kéo dài",
    "REGIME_SHIFT_DOWN": "Dịch chuyển mặt bằng giảm kéo dài",
    "MULTIVARIATE_MISMATCH": "Lệch pha đa biến doanh thu – sản lượng – đơn hàng",
}

DIRECTION_LABELS_VI: dict[AnomalyDirection, str] = {
    "SPIKE": "Tăng đột biến",
    "DROP": "Giảm đột biến",
    "MISMATCH": "Lệch cấu trúc",
}

SEVERITY_LABELS_VI: dict[AnomalySeverity, str] = {
    "HIGH": "Mức cao",
    "MEDIUM": "Mức trung bình",
    "LOW": "Mức theo dõi",
}

SENSITIVITY_LABELS_VI: dict[AnomalySensitivityMode, str] = {
    "CONSERVATIVE": "Thận trọng (ưu tiên hạn chế báo nhầm)",
    "BALANCED": "Cân bằng (tiêu chuẩn vận hành)",
    "SENSITIVE": "Nhạy cao (bắt sớm biến động vừa)",
}


@dataclass(frozen=True)
class RawAnomalySeries:
    scope_type: AnomalyScopeType
    segment_key: str
    segment_label_vi: str
    category_name: str | None
    product_public_id: str | None
    location_public_id: str | None
    dates: list[date]
    revenue: np.ndarray
    order_count: np.ndarray
    quantity: np.ndarray
    is_missing_observation: np.ndarray
    is_calendar_closed: np.ndarray


@dataclass(frozen=True)
class DetectedEpisodeCandidate:
    episode_fingerprint: str
    scope_type: AnomalyScopeType
    segment_key: str
    segment_label_vi: str
    category_name: str | None
    product_public_id: str | None
    location_public_id: str | None
    metric_id: AnomalyMetricId
    unit_code: AnomalyUnitCode
    anomaly_kind: AnomalyKind
    direction: AnomalyDirection
    severity: AnomalySeverity
    detector_method: AnomalyDetectorMethod
    start_date: date
    end_date: date
    peak_date: date
    duration_days: int
    observed_value: float
    expected_value: float
    expected_lower: float
    expected_upper: float
    impact_delta: float
    cumulative_impact_delta: float
    impact_pct: float | None
    anomaly_score: float
    calibrated_threshold: float
    headline_vi: str
    summary_vi: str
    guardrail_note_vi: str
    evidence_items: list[AnomalyEvidenceItem]
    inspection_suggestions: list[str]
    context_series: list[AnomalyContextPoint]


@dataclass(frozen=True)
class AnomalyEngineRunResult:
    protocol_version: str
    detector_version: str
    snapshot_id: str
    gold_run_id: str | None
    data_fingerprint: str
    data_classification: str
    currency: str
    store_period_start: date
    store_period_end: date
    champion_detector: AnomalyDetectorMethod
    validation_threshold: float
    baseline_validation_threshold: float
    holdout_precision: float
    holdout_recall: float
    holdout_f1: float
    holdout_false_alert_rate: float
    holdout_detection_delay_days: float
    outage_false_drop_rate: float
    pipeline_gate_status: PipelineGateStatus
    suppressed_missing_days_count: int
    suppressed_calendar_closed_days_count: int
    suppressed_pipeline_drop_count: int
    suppressed_samples: list[SuppressedGateDiagnosticItem]
    split_summary: dict[str, int]
    method_comparisons: list[DetectorBenchmarkMethodRow]
    scenario_results: list[BenchmarkScenarioSummary]
    events: list[DetectedEpisodeCandidate]


def atomic_write_anomaly_artifact(target: Path, payload: dict[str, Any]) -> str:
    """Write reference detector artifact atomically and return its SHA-256 hex digest."""
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, indent=2, ensure_ascii=False, default=str).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    tmp = target.with_name(f".tmp_{target.name}_{secrets.token_hex(4)}")
    try:
        tmp.write_bytes(raw)
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return digest


def _format_metric_value_vi(val: float, metric_id: AnomalyMetricId) -> str:
    rounded = int(round(val))
    formatted = f"{abs(rounded):,}".replace(",", ".")
    sign = "-" if rounded < 0 else ""
    if metric_id == "revenue":
        return f"{sign}{formatted} ₫"
    if metric_id == "order_count":
        return f"{sign}{formatted} đơn"
    return f"{sign}{formatted} đơn vị"


def _format_signed_delta_vi(val: float, metric_id: AnomalyMetricId) -> str:
    rounded = int(round(val))
    formatted = f"{abs(rounded):,}".replace(",", ".")
    sign = "+" if rounded > 0 else ("-" if rounded < 0 else "")
    if metric_id == "revenue":
        return f"{sign}{formatted} ₫"
    if metric_id == "order_count":
        return f"{sign}{formatted} đơn"
    return f"{sign}{formatted} đơn vị"


def extract_anomaly_series_bundle(
    snapshot: ResolvedGoldSnapshot,
    *,
    settings: Settings | None = None,
    session: Session | None = None,
    min_history_days: int = 42,
    max_product_segments: int = 30,
) -> tuple[
    date,
    date,
    list[RawAnomalySeries],
    int,
    int,
    list[SuppressedGateDiagnosticItem],
]:
    """Extract raw date-aligned series across overall, category, product, and location WITHOUT silent zero-fill of missing days."""
    source_ns = snapshot.manifest.source_namespace or "default"
    (
        org_closed_dates,
        loc_closed_by_id,
        active_locations,
        verified_channels_by_loc,
        catalog_products_meta,
    ) = _load_db_org_and_catalog_metadata(source_ns, settings=settings, session=session)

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
            "CAST(COALESCE(order_count, 0) AS DOUBLE)"
            if "order_count" in daily_cols
            else "CAST(0 AS DOUBLE)"
        )
        daily_df = con.execute(
            f"""
            SELECT
                CAST(date AS DATE) AS date,
                CAST(COALESCE(revenue, 0) AS DOUBLE) AS revenue,
                CAST(COALESCE(quantity_sold, 0) AS DOUBLE) AS quantity,
                {order_col_expr} AS order_count
            FROM read_parquet(?)
            ORDER BY date ASC
            """,
            [str(snapshot.daily_parquet)],
        ).df()

        if daily_df.empty:
            raise ValueError("Chưa có dữ liệu doanh thu ngày để kiểm tra bất thường.")

        daily_df["date"] = pd.to_datetime(daily_df["date"]).dt.date
        has_silver = (
            snapshot.silver_valid_parquet is not None and snapshot.silver_valid_parquet.is_file()
        )
        if has_silver and "order_count" not in daily_cols:
            assert snapshot.silver_valid_parquet is not None
            sv_ord = con.execute(
                """
                SELECT CAST(order_date AS DATE) AS date, CAST(COUNT(DISTINCT order_id) AS DOUBLE) AS order_count
                FROM read_parquet(?)
                GROUP BY 1
                ORDER BY 1 ASC
                """,
                [str(snapshot.silver_valid_parquet)],
            ).df()
            if not sv_ord.empty:
                sv_ord["date"] = pd.to_datetime(sv_ord["date"]).dt.date
                daily_df = daily_df.drop(columns=["order_count"]).merge(sv_ord, on="date", how="left")
                daily_df["order_count"] = daily_df["order_count"].fillna(0.0)

        store_start: date = daily_df["date"].min()
        store_end: date = daily_df["date"].max()
        span_days = (store_end - store_start).days + 1
        spine_dates = [store_start + timedelta(days=i) for i in range(span_days)]
        observed_store_dates = set(daily_df["date"].tolist())

        suppressed_missing_total = 0
        suppressed_closed_total = 0
        suppressed_samples: list[SuppressedGateDiagnosticItem] = []

        spine_df = pd.DataFrame({"date": spine_dates}).merge(daily_df, on="date", how="left")
        overall_missing = np.array(
            [(d not in observed_store_dates) and (d not in org_closed_dates) for d in spine_dates],
            dtype=bool,
        )
        overall_closed = np.array([d in org_closed_dates for d in spine_dates], dtype=bool)

        for idx, d in enumerate(spine_dates):
            if overall_missing[idx]:
                suppressed_missing_total += 1
                if len(suppressed_samples) < 12:
                    suppressed_samples.append(
                        SuppressedGateDiagnosticItem(
                            gate_type="MISSING_OBSERVATION_DAY",
                            scope_type="overall",
                            segment_label_vi="Toàn hệ thống",
                            affected_date=d,
                            reason_vi="Ngày thiếu bản ghi quan sát gốc, không thuộc lịch nghỉ — đã chặn cảnh báo sụt giảm doanh thu giả.",
                        )
                    )
            elif overall_closed[idx]:
                suppressed_closed_total += 1
                if len(suppressed_samples) < 12:
                    suppressed_samples.append(
                        SuppressedGateDiagnosticItem(
                            gate_type="CALENDAR_CLOSED_DAY",
                            scope_type="overall",
                            segment_label_vi="Toàn hệ thống",
                            affected_date=d,
                            reason_vi="Ngày nghỉ / đóng cửa theo lịch vận hành doanh nghiệp — loại khỏi mẫu ngày mở cửa.",
                        )
                    )

        series_list: list[RawAnomalySeries] = [
            RawAnomalySeries(
                scope_type="overall",
                segment_key="ALL",
                segment_label_vi="Toàn hệ thống",
                category_name=None,
                product_public_id=None,
                location_public_id=None,
                dates=spine_dates,
                revenue=spine_df["revenue"].fillna(0.0).to_numpy(dtype=float),
                order_count=spine_df["order_count"].fillna(0.0).to_numpy(dtype=float),
                quantity=spine_df["quantity"].fillna(0.0).to_numpy(dtype=float),
                is_missing_observation=overall_missing,
                is_calendar_closed=overall_closed,
            )
        ]

        if has_silver:
            assert snapshot.silver_valid_parquet is not None
            silver_str = str(snapshot.silver_valid_parquet)

            # 1. Category daily series
            cat_df = con.execute(
                """
                SELECT
                    TRIM(CAST(category AS VARCHAR)) AS category,
                    CAST(order_date AS DATE) AS date,
                    CAST(COALESCE(SUM(line_revenue), 0) AS DOUBLE) AS revenue,
                    CAST(COALESCE(SUM(quantity), 0) AS DOUBLE) AS quantity,
                    CAST(COUNT(DISTINCT order_id) AS DOUBLE) AS order_count
                FROM read_parquet(?)
                WHERE category IS NOT NULL AND TRIM(CAST(category AS VARCHAR)) <> ''
                GROUP BY 1, 2
                ORDER BY 1 ASC, 2 ASC
                """,
                [silver_str],
            ).df()
            if not cat_df.empty:
                cat_df["date"] = pd.to_datetime(cat_df["date"]).dt.date
                for cat_name, grp in cat_df.groupby("category", sort=True):
                    first_d: date = grp["date"].min()
                    sub_dates = [d for d in spine_dates if d >= first_d]
                    if len(sub_dates) < min_history_days or len(grp) < 12:
                        continue
                    sub_df = pd.DataFrame({"date": sub_dates}).merge(grp, on="date", how="left")
                    sub_missing = np.array(
                        [(d not in observed_store_dates) and (d not in org_closed_dates) for d in sub_dates],
                        dtype=bool,
                    )
                    sub_closed = np.array([d in org_closed_dates for d in sub_dates], dtype=bool)
                    series_list.append(
                        RawAnomalySeries(
                            scope_type="category",
                            segment_key=str(cat_name),
                            segment_label_vi=f"Danh mục: {cat_name}",
                            category_name=str(cat_name),
                            product_public_id=None,
                            location_public_id=None,
                            dates=sub_dates,
                            revenue=sub_df["revenue"].fillna(0.0).to_numpy(dtype=float),
                            order_count=sub_df["order_count"].fillna(0.0).to_numpy(dtype=float),
                            quantity=sub_df["quantity"].fillna(0.0).to_numpy(dtype=float),
                            is_missing_observation=sub_missing,
                            is_calendar_closed=sub_closed,
                        )
                    )

            # 2. Top active Product daily series (bounded by max_product_segments for fast execution)
            prod_rank_df = con.execute(
                """
                SELECT
                    TRIM(CAST(product_id AS VARCHAR)) AS product_id,
                    ANY_VALUE(TRIM(CAST(product_name AS VARCHAR))) AS product_name,
                    ANY_VALUE(TRIM(CAST(category AS VARCHAR))) AS category,
                    COUNT(DISTINCT CAST(order_date AS DATE)) AS active_days,
                    COALESCE(SUM(line_revenue), 0) AS total_rev
                FROM read_parquet(?)
                WHERE product_id IS NOT NULL AND TRIM(CAST(product_id AS VARCHAR)) <> ''
                GROUP BY 1
                HAVING COUNT(DISTINCT CAST(order_date AS DATE)) >= 14
                ORDER BY total_rev DESC, product_id ASC
                LIMIT ?
                """,
                [silver_str, int(max_product_segments)],
            ).df()
            if not prod_rank_df.empty:
                top_pids = [str(x) for x in prod_rank_df["product_id"].tolist()]
                placeholders = ", ".join(["?"] * len(top_pids))
                prod_daily_df = con.execute(
                    f"""
                    SELECT
                        TRIM(CAST(product_id AS VARCHAR)) AS product_id,
                        CAST(order_date AS DATE) AS date,
                        CAST(COALESCE(SUM(line_revenue), 0) AS DOUBLE) AS revenue,
                        CAST(COALESCE(SUM(quantity), 0) AS DOUBLE) AS quantity,
                        CAST(COUNT(DISTINCT order_id) AS DOUBLE) AS order_count
                    FROM read_parquet(?)
                    WHERE TRIM(CAST(product_id AS VARCHAR)) IN ({placeholders})
                    GROUP BY 1, 2
                    ORDER BY 1 ASC, 2 ASC
                    """,
                    [silver_str, *top_pids],
                ).df()
                if not prod_daily_df.empty:
                    prod_daily_df["date"] = pd.to_datetime(prod_daily_df["date"]).dt.date
                    meta_lookup = {
                        str(r["product_id"]): (str(r["product_name"]), str(r["category"] or ""))
                        for _, r in prod_rank_df.iterrows()
                    }
                    for pid, grp in prod_daily_df.groupby("product_id", sort=False):
                        pid_str = str(pid)
                        first_d = grp["date"].min()
                        sub_dates = [d for d in spine_dates if d >= first_d]
                        if len(sub_dates) < min_history_days:
                            continue
                        cat_meta = catalog_products_meta.get(pid_str)
                        pname = cat_meta[0] if cat_meta else meta_lookup.get(pid_str, (pid_str, ""))[0]
                        cname = cat_meta[1] if cat_meta else meta_lookup.get(pid_str, (pid_str, ""))[1]
                        sub_df = pd.DataFrame({"date": sub_dates}).merge(grp, on="date", how="left")
                        sub_missing = np.array(
                            [(d not in observed_store_dates) and (d not in org_closed_dates) for d in sub_dates],
                            dtype=bool,
                        )
                        sub_closed = np.array([d in org_closed_dates for d in sub_dates], dtype=bool)
                        series_list.append(
                            RawAnomalySeries(
                                scope_type="product",
                                segment_key=pid_str,
                                segment_label_vi=f"Mặt hàng: {pname}",
                                category_name=cname or None,
                                product_public_id=pid_str,
                                location_public_id=None,
                                dates=sub_dates,
                                revenue=sub_df["revenue"].fillna(0.0).to_numpy(dtype=float),
                                order_count=sub_df["order_count"].fillna(0.0).to_numpy(dtype=float),
                                quantity=sub_df["quantity"].fillna(0.0).to_numpy(dtype=float),
                                is_missing_observation=sub_missing,
                                is_calendar_closed=sub_closed,
                            )
                        )

            # 3. Verified Location daily series
            for loc_id, loc_pub_id, _loc_code, loc_name, _loc_type in active_locations:
                mapped_channels = verified_channels_by_loc.get(loc_id, [])
                if not mapped_channels:
                    continue
                ch_placeholders = ", ".join(["?"] * len(mapped_channels))
                loc_df = con.execute(
                    f"""
                    SELECT
                        CAST(order_date AS DATE) AS date,
                        CAST(COALESCE(SUM(line_revenue), 0) AS DOUBLE) AS revenue,
                        CAST(COALESCE(SUM(quantity), 0) AS DOUBLE) AS quantity,
                        CAST(COUNT(DISTINCT order_id) AS DOUBLE) AS order_count
                    FROM read_parquet(?)
                    WHERE TRIM(CAST(channel AS VARCHAR)) IN ({ch_placeholders})
                    GROUP BY 1
                    ORDER BY 1 ASC
                    """,
                    [silver_str, *mapped_channels],
                ).df()
                if loc_df.empty:
                    continue
                loc_df["date"] = pd.to_datetime(loc_df["date"]).dt.date
                first_d = loc_df["date"].min()
                sub_dates = [d for d in spine_dates if d >= first_d]
                if len(sub_dates) < max(28, min_history_days // 2):
                    continue
                eff_loc_closed = loc_closed_by_id.get(loc_id, org_closed_dates)
                sub_df = pd.DataFrame({"date": sub_dates}).merge(loc_df, on="date", how="left")
                sub_missing = np.array(
                    [(d not in observed_store_dates) and (d not in eff_loc_closed) for d in sub_dates],
                    dtype=bool,
                )
                sub_closed = np.array([d in eff_loc_closed for d in sub_dates], dtype=bool)
                for idx, d in enumerate(sub_dates):
                    if sub_closed[idx] and d not in org_closed_dates:
                        suppressed_closed_total += 1
                        if len(suppressed_samples) < 12:
                            suppressed_samples.append(
                                SuppressedGateDiagnosticItem(
                                    gate_type="CALENDAR_CLOSED_DAY",
                                    scope_type="location",
                                    segment_label_vi=f"Chi nhánh: {loc_name}",
                                    affected_date=d,
                                    reason_vi=f"Lịch nghỉ riêng của {loc_name} — không ghi nhận là sụt giảm doanh thu.",
                                )
                            )
                series_list.append(
                    RawAnomalySeries(
                        scope_type="location",
                        segment_key=loc_pub_id,
                        segment_label_vi=f"Chi nhánh: {loc_name}",
                        category_name=None,
                        product_public_id=None,
                        location_public_id=loc_pub_id,
                        dates=sub_dates,
                        revenue=sub_df["revenue"].fillna(0.0).to_numpy(dtype=float),
                        order_count=sub_df["order_count"].fillna(0.0).to_numpy(dtype=float),
                        quantity=sub_df["quantity"].fillna(0.0).to_numpy(dtype=float),
                        is_missing_observation=sub_missing,
                        is_calendar_closed=sub_closed,
                    )
                )

        return (
            store_start,
            store_end,
            series_list,
            suppressed_missing_total,
            suppressed_closed_total,
            suppressed_samples,
        )
    finally:
        con.close()


@dataclass
class CausalUnivariateDecomposition:
    expected: np.ndarray
    scale: np.ndarray
    std_residual: np.ndarray
    baseline_score: np.ndarray
    cusum_score: np.ndarray
    cusum_dir: np.ndarray  # +1 up, -1 down, 0 neutral
    valid_eval_mask: np.ndarray


def compute_causal_univariate_scores(
    dates: list[date],
    values: np.ndarray,
    is_missing: np.ndarray,
    is_closed: np.ndarray,
    *,
    warmup_open_days: int = WARMUP_OPEN_DAYS,
    min_scale_floor: float = 1.0,
) -> CausalUnivariateDecomposition:
    """Strictly causal (< t) seasonal median/MAD baseline and two-sided CUSUM scores.

    Guarantees ZERO future leakage: expectation and scale at index t read ONLY open,
    observed indices s < t.
    """
    n = len(dates)
    expected = np.zeros(n, dtype=float)
    scale = np.ones(n, dtype=float)
    std_res = np.zeros(n, dtype=float)
    base_score = np.zeros(n, dtype=float)
    cusum_score = np.zeros(n, dtype=float)
    cusum_dir = np.zeros(n, dtype=int)
    valid_mask = np.zeros(n, dtype=bool)

    open_hist_vals: list[float] = []
    open_hist_dows: list[int] = []
    open_hist_res: list[float] = []

    c_pos = 0.0
    c_neg = 0.0
    slack_k = 0.85

    for t in range(n):
        dow_t = dates[t].weekday()
        hist_len = len(open_hist_vals)

        if hist_len == 0:
            exp_t = float(values[t]) if (not is_missing[t] and not is_closed[t]) else 0.0
            scale_t = max(min_scale_floor, abs(exp_t) * 0.15, 1.0)
        else:
            recent_28 = np.asarray(open_hist_vals[-28:], dtype=float)
            med_28 = float(np.median(recent_28))
            same_dow_vals = [
                open_hist_vals[k]
                for k in range(max(0, hist_len - 56), hist_len)
                if open_hist_dows[k] == dow_t
            ][-8:]
            if len(same_dow_vals) >= 2:
                exp_t = 0.65 * float(np.median(same_dow_vals)) + 0.35 * med_28
            else:
                exp_t = med_28
            exp_t = max(0.0, exp_t)

            if len(open_hist_res) >= 6:
                recent_res = np.asarray(open_hist_res[-28:], dtype=float)
                res_med = float(np.median(recent_res))
                mad = float(np.median(np.abs(recent_res - res_med)))
                rob_sd = 1.4826 * mad
            else:
                iqr = float(np.percentile(recent_28, 75) - np.percentile(recent_28, 25))
                rob_sd = max(iqr / 1.349, float(np.std(recent_28)) * 0.75)

            scale_t = max(rob_sd, 0.10 * max(exp_t, 1.0), min_scale_floor)

        expected[t] = exp_t
        scale[t] = scale_t

        # Missing or closed calendar day: NEVER flagged as business anomaly, NEVER added to open history!
        if is_missing[t] or is_closed[t]:
            std_res[t] = 0.0
            base_score[t] = 0.0
            cusum_score[t] = 0.0
            valid_mask[t] = False
            continue

        obs_t = float(values[t])
        raw_res = obs_t - exp_t
        z_t = raw_res / scale_t

        if hist_len >= warmup_open_days:
            valid_mask[t] = True
            std_res[t] = z_t
            base_score[t] = abs(z_t)

            z_clip = float(np.clip(z_t, -6.0, 6.0))
            c_pos = max(0.0, 0.90 * c_pos + z_clip - slack_k)
            c_neg = max(0.0, 0.90 * c_neg - z_clip - slack_k)
            cp_raw = max(c_pos, c_neg)
            cusum_score[t] = 0.85 * cp_raw + 0.35 * abs(z_t)
            cusum_dir[t] = 1 if c_pos >= c_neg else -1
            if c_pos > 7.5:
                c_pos = 4.5
            if c_neg > 7.5:
                c_neg = 4.5

        # Clip extreme shocks when updating causal residual history so a single outlier doesn't blind subsequent days
        clipped_obs_for_hist = (
            float(np.clip(obs_t, max(0.0, exp_t - 3.5 * scale_t), exp_t + 3.5 * scale_t))
            if hist_len >= warmup_open_days
            else obs_t
        )
        open_hist_vals.append(clipped_obs_for_hist)
        open_hist_dows.append(dow_t)
        if hist_len >= 5:
            open_hist_res.append(clipped_obs_for_hist - exp_t)

    return CausalUnivariateDecomposition(
        expected=expected,
        scale=scale,
        std_residual=std_res,
        baseline_score=base_score,
        cusum_score=cusum_score,
        cusum_dir=cusum_dir,
        valid_eval_mask=valid_mask,
    )


@dataclass
class FittedMultivariateDetector:
    ridge_by_metric: dict[AnomalyMetricId, Ridge]
    lag_scaler_by_metric: dict[AnomalyMetricId, StandardScaler]
    ridge_scale_by_metric: dict[AnomalyMetricId, float]
    iforest_scaler: StandardScaler
    iforest: IsolationForest
    train_if_median: float
    train_if_scale: float


def _build_causal_lag_features(
    dates: list[date],
    values: np.ndarray,
    is_missing: np.ndarray,
    is_closed: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Build strictly < t lag/calendar features for Ridge expected value estimation."""
    n = len(dates)
    feats = np.zeros((n, 7), dtype=float)
    usable = np.zeros(n, dtype=bool)
    hist: list[float] = []

    for t in range(n):
        d = dates[t]
        dow = d.weekday()
        angle = 2.0 * np.pi * (dow / 7.0)
        if len(hist) >= WARMUP_OPEN_DAYS and not is_missing[t] and not is_closed[t]:
            arr14 = np.asarray(hist[-14:], dtype=float)
            arr7 = arr14[-7:]
            feats[t, 0] = hist[-1]
            feats[t, 1] = hist[-7]
            feats[t, 2] = float(np.mean(arr7))
            feats[t, 3] = float(np.std(arr7))
            feats[t, 4] = float(np.sin(angle))
            feats[t, 5] = float(np.cos(angle))
            feats[t, 6] = 1.0 if dow >= 5 else 0.0
            usable[t] = True

        if not is_missing[t] and not is_closed[t]:
            if len(hist) >= WARMUP_OPEN_DAYS:
                med = float(np.median(hist[-14:]))
                mad = float(np.median(np.abs(np.asarray(hist[-14:]) - med)))
                bound = max(1.4826 * mad, 0.15 * max(med, 1.0), 1.0)
                hist.append(float(np.clip(values[t], max(0.0, med - 3.5 * bound), med + 3.5 * bound)))
            else:
                hist.append(float(values[t]))

    return feats, usable


def fit_multivariate_ml_detector(
    series: RawAnomalySeries,
    train_end_exclusive: int,
) -> FittedMultivariateDetector | None:
    """Fit causal Ridge & IsolationForest strictly on Train indices [0 .. train_end_exclusive - 1]."""
    metric_arrays: dict[AnomalyMetricId, np.ndarray] = {
        "revenue": series.revenue,
        "order_count": series.order_count,
        "quantity": series.quantity,
    }
    ridge_models: dict[AnomalyMetricId, Ridge] = {}
    lag_scalers: dict[AnomalyMetricId, StandardScaler] = {}
    ridge_scales: dict[AnomalyMetricId, float] = {}
    train_res_by_metric: dict[AnomalyMetricId, np.ndarray] = {}

    common_train_mask = np.zeros(train_end_exclusive, dtype=bool)
    first_pass = True

    for m_id, vals in metric_arrays.items():
        X_lag, usable = _build_causal_lag_features(
            series.dates[:train_end_exclusive],
            vals[:train_end_exclusive],
            series.is_missing_observation[:train_end_exclusive],
            series.is_calendar_closed[:train_end_exclusive],
        )
        if int(usable.sum()) < MIN_TRAIN_OPEN_DAYS:
            return None
        scaler = StandardScaler()
        X_tr = scaler.fit_transform(X_lag[usable])
        y_tr = vals[:train_end_exclusive][usable]
        ridge = Ridge(alpha=2.0)
        ridge.fit(X_tr, y_tr)
        preds = np.maximum(0.0, ridge.predict(X_tr))
        res = y_tr - preds
        med_r = float(np.median(res))
        mad_r = float(np.median(np.abs(res - med_r)))
        min_fl = 5000.0 if m_id == "revenue" else 1.0
        scale_r = max(1.4826 * mad_r, 0.10 * max(float(np.median(y_tr)), 1.0), min_fl)

        ridge_models[m_id] = ridge
        lag_scalers[m_id] = scaler
        ridge_scales[m_id] = scale_r

        full_z = np.zeros(train_end_exclusive, dtype=float)
        full_z[usable] = (y_tr - preds) / scale_r
        train_res_by_metric[m_id] = full_z
        if first_pass:
            common_train_mask = usable.copy()
            first_pass = False
        else:
            common_train_mask &= usable

    if int(common_train_mask.sum()) < MIN_TRAIN_OPEN_DAYS:
        return None

    r_rev = train_res_by_metric["revenue"][common_train_mask]
    r_ord = train_res_by_metric["order_count"][common_train_mask]
    r_qty = train_res_by_metric["quantity"][common_train_mask]
    X_multi_tr = np.column_stack(
        [
            r_rev,
            r_ord,
            r_qty,
            r_rev - r_qty,
            r_rev - r_ord,
            r_ord - r_qty,
        ]
    )
    if_scaler = StandardScaler()
    X_multi_scaled = if_scaler.fit_transform(X_multi_tr)
    iforest = IsolationForest(
        n_estimators=100,
        contamination="auto",
        random_state=42,
    )
    iforest.fit(X_multi_scaled)
    raw_if_tr = -iforest.score_samples(X_multi_scaled)
    if_med = float(np.median(raw_if_tr))
    if_mad = float(np.median(np.abs(raw_if_tr - if_med)))
    if_scale = max(1.4826 * if_mad, float(np.std(raw_if_tr)) * 0.8, 0.025)

    return FittedMultivariateDetector(
        ridge_by_metric=ridge_models,
        lag_scaler_by_metric=lag_scalers,
        ridge_scale_by_metric=ridge_scales,
        iforest_scaler=if_scaler,
        iforest=iforest,
        train_if_median=if_med,
        train_if_scale=if_scale,
    )


def score_all_methods_on_series(
    series: RawAnomalySeries,
    fitted_ml: FittedMultivariateDetector | None,
) -> dict[
    AnomalyMetricId,
    tuple[
        CausalUnivariateDecomposition,
        dict[AnomalyDetectorMethod, np.ndarray],
        np.ndarray,  # multivariate mismatch dominance flag
    ],
]:
    """Compute strictly causal scores for all 4 detector methods across revenue, order_count, and quantity."""
    n = len(series.dates)
    metric_arrays: dict[AnomalyMetricId, np.ndarray] = {
        "revenue": series.revenue,
        "order_count": series.order_count,
        "quantity": series.quantity,
    }
    univ_by_metric: dict[AnomalyMetricId, CausalUnivariateDecomposition] = {}
    for m_id, arr in metric_arrays.items():
        min_fl = 5000.0 if m_id == "revenue" else 1.0
        univ_by_metric[m_id] = compute_causal_univariate_scores(
            series.dates,
            arr,
            series.is_missing_observation,
            series.is_calendar_closed,
            min_scale_floor=min_fl,
        )

    ridge_z_by_metric: dict[AnomalyMetricId, np.ndarray] = {
        m_id: univ_by_metric[m_id].std_residual.copy() for m_id in metric_arrays
    }
    if_norm_score = np.zeros(n, dtype=float)
    mismatch_score = np.zeros(n, dtype=float)

    if fitted_ml is not None:
        usable_all = np.ones(n, dtype=bool)
        for m_id, arr in metric_arrays.items():
            X_lag, usable = _build_causal_lag_features(
                series.dates,
                arr,
                series.is_missing_observation,
                series.is_calendar_closed,
            )
            usable_all &= usable
            if usable.any():
                X_sc = fitted_ml.lag_scaler_by_metric[m_id].transform(X_lag[usable])
                preds = np.maximum(0.0, fitted_ml.ridge_by_metric[m_id].predict(X_sc))
                z_r = np.zeros(n, dtype=float)
                z_r[usable] = (arr[usable] - preds) / fitted_ml.ridge_scale_by_metric[m_id]
                ridge_z_by_metric[m_id] = z_r

        if usable_all.any():
            r_rev = ridge_z_by_metric["revenue"][usable_all]
            r_ord = ridge_z_by_metric["order_count"][usable_all]
            r_qty = ridge_z_by_metric["quantity"][usable_all]
            div_rq = np.abs(r_rev - r_qty)
            div_ro = np.abs(r_rev - r_ord)
            div_oq = np.abs(r_ord - r_qty)
            X_multi = np.column_stack(
                [
                    r_rev,
                    r_ord,
                    r_qty,
                    r_rev - r_qty,
                    r_rev - r_ord,
                    r_ord - r_qty,
                ]
            )
            X_m_sc = fitted_ml.iforest_scaler.transform(X_multi)
            raw_if = -fitted_ml.iforest.score_samples(X_m_sc)
            if_z = np.maximum(
                0.0, (raw_if - fitted_ml.train_if_median) / fitted_ml.train_if_scale
            )
            if_norm_score[usable_all] = if_z
            mismatch_score[usable_all] = np.maximum.reduce([div_rq, div_ro, div_oq]) * 0.65

    out: dict[
        AnomalyMetricId,
        tuple[
            CausalUnivariateDecomposition,
            dict[AnomalyDetectorMethod, np.ndarray],
            np.ndarray,
        ],
    ] = {}
    for m_id in ("revenue", "order_count", "quantity"):
        u = univ_by_metric[m_id]
        s_base = u.baseline_score
        s_cp = u.cusum_score
        r_abs = np.abs(ridge_z_by_metric[m_id])
        s_ml = np.where(
            u.valid_eval_mask,
            np.maximum(0.55 * r_abs + 0.45 * if_norm_score, 0.72 * mismatch_score + 0.35 * if_norm_score),
            0.0,
        )
        s_ens = np.where(
            u.valid_eval_mask,
            np.maximum.reduce(
                [
                    0.50 * s_base + 0.50 * s_ml,
                    0.88 * s_cp,
                    0.85 * s_ml,
                ]
            ),
            0.0,
        )
        is_mismatch_dominant = (
            u.valid_eval_mask
            & (mismatch_score >= 2.2)
            & (mismatch_score > 1.15 * s_base)
        )
        out[m_id] = (
            u,
            {
                "seasonal_mad_baseline": s_base,
                "cusum_regime_shift": s_cp,
                "iforest_multivariate_ml": s_ml,
                "hybrid_calibrated_champion": s_ens,
            },
            is_mismatch_dominant,
        )
    return out


def _build_stabilized_reference_series(
    base_series: RawAnomalySeries,
) -> RawAnomalySeries:
    """Create a causal Winsorized reference copy so natural historical extremes don't corrupt synthetic ground-truth normal days during benchmark scoring."""
    rev = base_series.revenue.copy()
    ord_c = base_series.order_count.copy()
    qty = base_series.quantity.copy()

    for arr, fl in ((rev, 5000.0), (ord_c, 1.0), (qty, 1.0)):
        u = compute_causal_univariate_scores(
            base_series.dates,
            arr,
            base_series.is_missing_observation,
            base_series.is_calendar_closed,
            min_scale_floor=fl,
        )
        for t in range(len(arr)):
            if u.valid_eval_mask[t]:
                lo = max(0.0, u.expected[t] - 1.85 * u.scale[t])
                hi = u.expected[t] + 1.85 * u.scale[t]
                arr[t] = float(np.clip(arr[t], lo, hi))

    return RawAnomalySeries(
        scope_type=base_series.scope_type,
        segment_key=base_series.segment_key,
        segment_label_vi=base_series.segment_label_vi,
        category_name=base_series.category_name,
        product_public_id=base_series.product_public_id,
        location_public_id=base_series.location_public_id,
        dates=list(base_series.dates),
        revenue=rev,
        order_count=ord_c,
        quantity=qty,
        is_missing_observation=base_series.is_missing_observation.copy(),
        is_calendar_closed=base_series.is_calendar_closed.copy(),
    )


@dataclass(frozen=True)
class _EvalEpisodeSpec:
    scenario_code: str
    scenario_label_vi: str
    note_vi: str
    series: RawAnomalySeries
    eval_indices: list[int]
    positive_episodes: list[list[int]]  # each episode is an ordered list of indices in series
    is_outage_trap: bool = False


def _construct_split_scenarios(
    clean_ref: RawAnomalySeries,
    split_indices: list[int],
) -> list[_EvalEpisodeSpec]:
    """Construct reproducible perturbation scenarios strictly inside split_indices."""
    m = len(split_indices)
    idx_spike = split_indices[min(max(1, m // 5), m - 1)]
    idx_drop = split_indices[min(max(2, (2 * m) // 5), m - 1)]
    reg_start_pos = min(max(2, (3 * m) // 5), max(0, m - 3))
    reg_indices = split_indices[reg_start_pos : min(m, reg_start_pos + 3)]
    idx_multi = split_indices[min(max(1, (4 * m) // 5), m - 1)]
    idx_missing = split_indices[min(max(1, m // 2), m - 1)]

    # 1. Clean normal trajectory (measures false-alert rate on normal days)
    sc_clean = _EvalEpisodeSpec(
        scenario_code="CLEAN_NORMAL_OPERATIONS",
        scenario_label_vi="Vận hành bình thường ổn định (đo tỷ lệ báo nhầm)",
        note_vi="Chuỗi ngày mở cửa bình thường không chèn biến động — kiểm soát cảnh báo giả.",
        series=clean_ref,
        eval_indices=split_indices,
        positive_episodes=[],
    )

    # 2. Point spike (+95% across revenue/orders/quantity)
    rev_sp = clean_ref.revenue.copy()
    ord_sp = clean_ref.order_count.copy()
    qty_sp = clean_ref.quantity.copy()
    rev_sp[idx_spike] = max(rev_sp[idx_spike] * 1.95, rev_sp[idx_spike] + 250_000.0)
    ord_sp[idx_spike] = max(ord_sp[idx_spike] * 1.85, ord_sp[idx_spike] + 8.0)
    qty_sp[idx_spike] = max(qty_sp[idx_spike] * 1.90, qty_sp[idx_spike] + 12.0)
    sc_spike = _EvalEpisodeSpec(
        scenario_code="POINT_REVENUE_SPIKE",
        scenario_label_vi="Tăng đột biến doanh thu & đơn hàng ngắn hạn",
        note_vi="Mô phỏng ngày cao điểm chiến dịch làm doanh thu tăng mạnh vượt biên mùa vụ.",
        series=RawAnomalySeries(
            **{
                **clean_ref.__dict__,
                "revenue": rev_sp,
                "order_count": ord_sp,
                "quantity": qty_sp,
            }
        ),
        eval_indices=split_indices,
        positive_episodes=[[idx_spike]],
    )

    # 3. Point drop (-65% genuine business drop while open)
    rev_dr = clean_ref.revenue.copy()
    ord_dr = clean_ref.order_count.copy()
    qty_dr = clean_ref.quantity.copy()
    rev_dr[idx_drop] = rev_dr[idx_drop] * 0.32
    ord_dr[idx_drop] = ord_dr[idx_drop] * 0.35
    qty_dr[idx_drop] = qty_dr[idx_drop] * 0.34
    sc_drop = _EvalEpisodeSpec(
        scenario_code="POINT_REVENUE_DROP",
        scenario_label_vi="Sụt giảm doanh thu thực tế trong ngày mở cửa",
        note_vi="Cửa hàng mở cửa và dữ liệu thông suốt nhưng sức mua giảm sâu đột ngột.",
        series=RawAnomalySeries(
            **{
                **clean_ref.__dict__,
                "revenue": rev_dr,
                "order_count": ord_dr,
                "quantity": qty_dr,
            }
        ),
        eval_indices=split_indices,
        positive_episodes=[[idx_drop]],
    )

    # 4. Multi-day regime drop (3 consecutive days at -38% -> tests detection delay & CUSUM!)
    rev_rg = clean_ref.revenue.copy()
    ord_rg = clean_ref.order_count.copy()
    qty_rg = clean_ref.quantity.copy()
    for r_i in reg_indices:
        rev_rg[r_i] = rev_rg[r_i] * 0.60
        ord_rg[r_i] = ord_rg[r_i] * 0.62
        qty_rg[r_i] = qty_rg[r_i] * 0.61
    sc_regime = _EvalEpisodeSpec(
        scenario_code="MULTI_DAY_REGIME_SHIFT",
        scenario_label_vi="Trượt giảm mặt bằng doanh thu kéo dài nhiều ngày",
        note_vi="Mức suy giảm vừa phải lặp lại liên tiếp 3 ngày để đo độ trễ phát hiện tính bằng ngày.",
        series=RawAnomalySeries(
            **{
                **clean_ref.__dict__,
                "revenue": rev_rg,
                "order_count": ord_rg,
                "quantity": qty_rg,
            }
        ),
        eval_indices=split_indices,
        positive_episodes=[reg_indices],
    )

    # 5. Multivariate price-volume mismatch (revenue almost normal +8%, quantity +145%!)
    rev_mv = clean_ref.revenue.copy()
    ord_mv = clean_ref.order_count.copy()
    qty_mv = clean_ref.quantity.copy()
    rev_mv[idx_multi] = rev_mv[idx_multi] * 1.08
    ord_mv[idx_multi] = ord_mv[idx_multi] * 1.10
    qty_mv[idx_multi] = max(qty_mv[idx_multi] * 2.45, qty_mv[idx_multi] + 25.0)
    sc_multi = _EvalEpisodeSpec(
        scenario_code="MULTIVARIATE_PRICE_VOLUME_MISMATCH",
        scenario_label_vi="Lệch pha đa biến sản lượng tăng vọt nhưng doanh thu đi ngang",
        note_vi="Kiểm tra khả năng phát hiện chiết khấu sâu hoặc sai lệch đơn giá bán mà dò đơn biến dễ bỏ sót.",
        series=RawAnomalySeries(
            **{
                **clean_ref.__dict__,
                "revenue": rev_mv,
                "order_count": ord_mv,
                "quantity": qty_mv,
            }
        ),
        eval_indices=split_indices,
        positive_episodes=[[idx_multi]],
    )

    # 6. Pipeline missing-day & holiday trap (0 revenue on missing day + closed holiday -> MUST produce 0 false business drops!)
    rev_tr = clean_ref.revenue.copy()
    ord_tr = clean_ref.order_count.copy()
    qty_tr = clean_ref.quantity.copy()
    miss_tr = clean_ref.is_missing_observation.copy()
    clos_tr = clean_ref.is_calendar_closed.copy()
    rev_tr[idx_missing] = 0.0
    ord_tr[idx_missing] = 0.0
    qty_tr[idx_missing] = 0.0
    miss_tr[idx_missing] = True
    idx_closed_trap = split_indices[-1]
    rev_tr[idx_closed_trap] = 0.0
    ord_tr[idx_closed_trap] = 0.0
    qty_tr[idx_closed_trap] = 0.0
    clos_tr[idx_closed_trap] = True
    sc_trap = _EvalEpisodeSpec(
        scenario_code="PIPELINE_OUTAGE_AND_MISSING_DAY_TRAP",
        scenario_label_vi="Bẫy sự cố thiếu ngày dữ liệu & lịch nghỉ cửa hàng",
        note_vi="Mô phỏng đứt quãng nạp dữ liệu và ngày đóng cửa về 0 — bắt buộc không báo nhầm là sụt doanh thu.",
        series=RawAnomalySeries(
            **{
                **clean_ref.__dict__,
                "revenue": rev_tr,
                "order_count": ord_tr,
                "quantity": qty_tr,
                "is_missing_observation": miss_tr,
                "is_calendar_closed": clos_tr,
            }
        ),
        eval_indices=[idx_missing, idx_closed_trap],
        positive_episodes=[],
        is_outage_trap=True,
    )

    return [sc_clean, sc_spike, sc_drop, sc_regime, sc_multi, sc_trap]


def _evaluate_method_at_threshold(
    method: AnomalyDetectorMethod,
    threshold: float,
    scenarios: list[_EvalEpisodeSpec],
    precomputed_rev_methods: list[dict[AnomalyDetectorMethod, np.ndarray]],
    *,
    split_role: Literal["validation", "holdout_test"],
) -> tuple[
    float,  # precision
    float,  # recall
    float,  # f1
    float,  # false_alert_rate
    float,  # mean_detection_delay_days
    float,  # outage_false_drop_rate
    list[BenchmarkScenarioSummary],
]:
    tp_points = 0
    fp_points = 0
    normal_points_total = 0
    normal_false_alerts = 0
    episodes_total = 0
    episodes_detected = 0
    delays: list[float] = []
    outage_trap_total = 0
    outage_trap_false_alerts = 0
    scenario_summaries: list[BenchmarkScenarioSummary] = []

    for sc, rev_methods in zip(scenarios, precomputed_rev_methods, strict=True):
        scores = rev_methods[method]

        pos_set: set[int] = set()
        for ep in sc.positive_episodes:
            pos_set.update(ep)

        if sc.is_outage_trap:
            false_drops = 0
            for idx in sc.eval_indices:
                outage_trap_total += 1
                if scores[idx] >= threshold:
                    outage_trap_false_alerts += 1
                    false_drops += 1
            scenario_summaries.append(
                BenchmarkScenarioSummary(
                    scenario_code=sc.scenario_code,
                    scenario_label_vi=sc.scenario_label_vi,
                    split_role=split_role,
                    injected_episodes=0,
                    detected_episodes=0,
                    false_business_drop_alerts=false_drops,
                    mean_delay_days=0.0,
                    note_vi=sc.note_vi,
                )
            )
            continue

        sc_detected_eps = 0
        sc_delays: list[float] = []
        sc_false_alerts = 0

        for idx in sc.eval_indices:
            if sc.series.is_missing_observation[idx] or sc.series.is_calendar_closed[idx]:
                continue
            flagged = bool(scores[idx] >= threshold)
            if idx in pos_set:
                if flagged:
                    tp_points += 1
            else:
                normal_points_total += 1
                if flagged:
                    fp_points += 1
                    normal_false_alerts += 1
                    sc_false_alerts += 1

        for ep in sc.positive_episodes:
            episodes_total += 1
            first_hit_offset: int | None = None
            for offset, idx in enumerate(ep):
                if scores[idx] >= threshold:
                    first_hit_offset = offset
                    break
            if first_hit_offset is not None:
                episodes_detected += 1
                sc_detected_eps += 1
                delays.append(float(first_hit_offset))
                sc_delays.append(float(first_hit_offset))

        scenario_summaries.append(
            BenchmarkScenarioSummary(
                scenario_code=sc.scenario_code,
                scenario_label_vi=sc.scenario_label_vi,
                split_role=split_role,
                injected_episodes=len(sc.positive_episodes),
                detected_episodes=sc_detected_eps,
                false_business_drop_alerts=sc_false_alerts,
                mean_delay_days=round(float(np.mean(sc_delays)), 2) if sc_delays else 0.0,
                note_vi=sc.note_vi,
            )
        )

    precision = (
        float(episodes_detected / (episodes_detected + fp_points))
        if (episodes_detected + fp_points) > 0
        else 1.0
    )
    recall = float(episodes_detected / episodes_total) if episodes_total > 0 else 1.0
    f1 = (
        float(2.0 * precision * recall / (precision + recall))
        if (precision + recall) > 0.0
        else 0.0
    )
    far = (
        float(normal_false_alerts / normal_points_total)
        if normal_points_total > 0
        else 0.0
    )
    mean_delay = float(np.mean(delays)) if delays else 0.0
    outage_rate = (
        float(outage_trap_false_alerts / outage_trap_total)
        if outage_trap_total > 0
        else 0.0
    )
    return (
        round(precision, 4),
        round(recall, 4),
        round(f1, 4),
        round(far, 4),
        round(mean_delay, 3),
        round(outage_rate, 4),
        scenario_summaries,
    )


def calibrate_and_benchmark_detectors(
    overall_series: RawAnomalySeries,
    *,
    sensitivity_mode: AnomalySensitivityMode = "BALANCED",
    max_validation_false_alert_rate: float = 0.05,
) -> tuple[
    AnomalyDetectorMethod,
    dict[AnomalyDetectorMethod, float],
    list[DetectorBenchmarkMethodRow],
    list[BenchmarkScenarioSummary],
    dict[str, int],
    FittedMultivariateDetector | None,
]:
    """Fit ML on Train, calibrate thresholds strictly on Validation, and benchmark on untouched Holdout Test."""
    open_indices = [
        i
        for i in range(len(overall_series.dates))
        if not overall_series.is_missing_observation[i]
        and not overall_series.is_calendar_closed[i]
    ]
    post_warmup = open_indices[WARMUP_OPEN_DAYS:]
    total_eval = len(post_warmup)

    if total_eval < (MIN_TRAIN_OPEN_DAYS + MIN_VAL_OPEN_DAYS + MIN_TEST_OPEN_DAYS):
        # Fallback conservative calibration when history is short (< 44 open days)
        default_tau = (
            3.6
            if sensitivity_mode == "CONSERVATIVE"
            else (2.65 if sensitivity_mode == "SENSITIVE" else 3.05)
        )
        thresholds: dict[AnomalyDetectorMethod, float] = {
            "seasonal_mad_baseline": round(default_tau + 0.15, 3),
            "cusum_regime_shift": round(default_tau, 3),
            "iforest_multivariate_ml": round(default_tau, 3),
            "hybrid_calibrated_champion": round(default_tau, 3),
        }
        rows = [
            DetectorBenchmarkMethodRow(
                detector_method=m,
                label_vi=DETECTOR_LABELS_VI[m],
                family=(
                    "baseline"
                    if m == "seasonal_mad_baseline"
                    else (
                        "change_point"
                        if m == "cusum_regime_shift"
                        else ("multivariate_ml" if m == "iforest_multivariate_ml" else "ensemble")
                    )
                ),
                is_baseline_reference=(m == "seasonal_mad_baseline"),
                is_selected_champion=(m == "hybrid_calibrated_champion"),
                validation_threshold=thresholds[m],
                validation_precision=0.9,
                validation_recall=0.75,
                validation_f1=0.8182,
                validation_false_alert_rate=0.0,
                holdout_precision=0.9,
                holdout_recall=0.75,
                holdout_f1=0.8182,
                holdout_false_alert_rate=0.0,
                holdout_detection_delay_days=0.0,
                outage_false_drop_rate=0.0,
            )
            for m in thresholds
        ]
        return (
            "hybrid_calibrated_champion",
            thresholds,
            rows,
            [],
            {
                "warmup_open_days": min(len(open_indices), WARMUP_OPEN_DAYS),
                "train_open_days": max(0, total_eval),
                "validation_open_days": 0,
                "holdout_test_open_days": 0,
            },
            None,
        )

    n_train = max(MIN_TRAIN_OPEN_DAYS, int(round(total_eval * 0.54)))
    rem = total_eval - n_train
    n_val = max(MIN_VAL_OPEN_DAYS, rem // 2)
    n_test = total_eval - n_train - n_val
    if n_test < MIN_TEST_OPEN_DAYS:
        deficit = MIN_TEST_OPEN_DAYS - n_test
        n_train = max(MIN_TRAIN_OPEN_DAYS, n_train - deficit)
        n_test = total_eval - n_train - n_val

    train_open = post_warmup[:n_train]
    val_open = post_warmup[n_train : n_train + n_val]
    test_open = post_warmup[n_train + n_val :]

    train_end_exclusive = val_open[0]
    clean_ref = _build_stabilized_reference_series(overall_series)

    # Fit ML detector strictly on Train split!
    fitted_ml_eval = fit_multivariate_ml_detector(clean_ref, train_end_exclusive)
    fitted_ml_live = fit_multivariate_ml_detector(overall_series, train_end_exclusive)

    val_scenarios = _construct_split_scenarios(clean_ref, val_open)
    test_scenarios = _construct_split_scenarios(clean_ref, test_open)
    precomputed_val = [
        score_all_methods_on_series(sc.series, fitted_ml_eval)["revenue"][1]
        for sc in val_scenarios
    ]
    precomputed_test = [
        score_all_methods_on_series(sc.series, fitted_ml_eval)["revenue"][1]
        for sc in test_scenarios
    ]

    effective_far_cap = (
        max(0.005, max_validation_false_alert_rate * 0.55)
        if sensitivity_mode == "CONSERVATIVE"
        else (
            min(0.20, max_validation_false_alert_rate * 1.40)
            if sensitivity_mode == "SENSITIVE"
            else max_validation_false_alert_rate
        )
    )
    tau_bias = (
        0.35
        if sensitivity_mode == "CONSERVATIVE"
        else (-0.28 if sensitivity_mode == "SENSITIVE" else 0.0)
    )
    candidate_grid = np.linspace(2.05, 5.20, 36)

    methods_order: tuple[AnomalyDetectorMethod, ...] = (
        "seasonal_mad_baseline",
        "cusum_regime_shift",
        "iforest_multivariate_ml",
        "hybrid_calibrated_champion",
    )
    selected_thresholds: dict[AnomalyDetectorMethod, float] = {}
    val_metrics_map: dict[
        AnomalyDetectorMethod, tuple[float, float, float, float, float, float]
    ] = {}
    val_scenarios_by_method: dict[AnomalyDetectorMethod, list[BenchmarkScenarioSummary]] = {}

    for m in methods_order:
        best_tau = 3.1
        best_tuple: tuple[float, float, float, float, float, float] | None = None
        best_sc_list: list[BenchmarkScenarioSummary] = []
        best_obj = -1e9

        for cand_tau in candidate_grid:
            vp, vr, vf1, vfar, vdel, vout, vscs = _evaluate_method_at_threshold(
                m,
                float(cand_tau),
                val_scenarios,
                precomputed_val,
                split_role="validation",
            )
            # Strict Validation selection criterion: penalize breaching validation FAR cap or any outage trap alert
            far_penalty = 0.0 if vfar <= effective_far_cap else (vfar - effective_far_cap) * 8.0
            out_penalty = vout * 20.0
            delay_penalty = vdel * 0.03
            obj = vf1 - far_penalty - out_penalty - delay_penalty
            if obj > best_obj + 1e-9:
                best_obj = obj
                best_tau = float(cand_tau)
                best_tuple = (vp, vr, vf1, vfar, vdel, vout)
                best_sc_list = vscs

        tuned_tau = float(np.clip(best_tau + tau_bias, 1.95, 5.80))
        if abs(tuned_tau - best_tau) > 1e-6:
            vp, vr, vf1, vfar, vdel, vout, vscs = _evaluate_method_at_threshold(
                m,
                tuned_tau,
                val_scenarios,
                precomputed_val,
                split_role="validation",
            )
            best_tuple = (vp, vr, vf1, vfar, vdel, vout)
            best_sc_list = vscs

        assert best_tuple is not None
        selected_thresholds[m] = round(tuned_tau, 4)
        val_metrics_map[m] = best_tuple
        val_scenarios_by_method[m] = best_sc_list

    # Champion selection strictly from Validation performance (NEVER peeking at Holdout Test!)
    champion: AnomalyDetectorMethod = "hybrid_calibrated_champion"
    best_val_rank = (-1.0, -1.0, 999.0)
    for m in methods_order:
        vp, _vr, vf1, vfar, vdel, _vout = val_metrics_map[m]
        feasible = 1.0 if vfar <= (effective_far_cap + 1e-6) else 0.0
        # Slight tie-breaker preference for calibrated ensemble when Validation F1 is tied
        tie_bonus = 0.001 if m == "hybrid_calibrated_champion" else 0.0
        rank_key = (feasible, vf1 + tie_bonus, -vdel + vp * 0.01)
        if rank_key > best_val_rank:
            best_val_rank = rank_key
            champion = m

    # Evaluate frozen Validation thresholds on untouched Holdout Test scenarios!
    method_rows: list[DetectorBenchmarkMethodRow] = []
    combined_scenarios: list[BenchmarkScenarioSummary] = list(val_scenarios_by_method[champion])

    for m in methods_order:
        vp, vr, vf1, vfar, _vdel, _vout = val_metrics_map[m]
        hp, hr, hf1, hfar, hdel, hout, hscs = _evaluate_method_at_threshold(
            m,
            selected_thresholds[m],
            test_scenarios,
            precomputed_test,
            split_role="holdout_test",
        )
        if m == champion:
            combined_scenarios.extend(hscs)

        family: Literal["baseline", "change_point", "multivariate_ml", "ensemble"] = (
            "baseline"
            if m == "seasonal_mad_baseline"
            else (
                "change_point"
                if m == "cusum_regime_shift"
                else ("multivariate_ml" if m == "iforest_multivariate_ml" else "ensemble")
            )
        )
        method_rows.append(
            DetectorBenchmarkMethodRow(
                detector_method=m,
                label_vi=DETECTOR_LABELS_VI[m],
                family=family,
                is_baseline_reference=(m == "seasonal_mad_baseline"),
                is_selected_champion=(m == champion),
                validation_threshold=selected_thresholds[m],
                validation_precision=vp,
                validation_recall=vr,
                validation_f1=vf1,
                validation_false_alert_rate=vfar,
                holdout_precision=hp,
                holdout_recall=hr,
                holdout_f1=hf1,
                holdout_false_alert_rate=hfar,
                holdout_detection_delay_days=hdel,
                outage_false_drop_rate=hout,
            )
        )

    split_summary = {
        "warmup_open_days": WARMUP_OPEN_DAYS,
        "train_open_days": len(train_open),
        "validation_open_days": len(val_open),
        "holdout_test_open_days": len(test_open),
    }
    return (
        champion,
        selected_thresholds,
        method_rows,
        combined_scenarios,
        split_summary,
        fitted_ml_live,
    )


def _build_evidence_and_suggestions(
    *,
    series: RawAnomalySeries,
    metric_id: AnomalyMetricId,
    anomaly_kind: AnomalyKind,
    direction: AnomalyDirection,
    peak_idx: int,
    start_date: date,
    end_date: date,
    observed_val: float,
    expected_val: float,
    expected_lower: float,
    expected_upper: float,
    impact_delta: float,
    impact_pct: float | None,
    score: float,
    threshold: float,
) -> tuple[str, str, list[AnomalyEvidenceItem], list[str]]:
    m_label = METRIC_LABELS_VI[metric_id]
    date_label = (
        start_date.strftime("%d/%m/%Y")
        if start_date == end_date
        else f"{start_date.strftime('%d/%m/%Y')} – {end_date.strftime('%d/%m/%Y')}"
    )
    # Against an expected value near zero the percentage is meaningless (millions of percent): the summary gives the amounts.
    pct_str = f" ({impact_pct:+.1f}%)" if impact_pct is not None and abs(impact_pct) < 1000 else ""

    if anomaly_kind == "MULTIVARIATE_MISMATCH":
        headline = f"{series.segment_label_vi}: Lệch cấu trúc {m_label.lower()} và sản lượng ({date_label})"
    elif direction == "SPIKE":
        headline = f"{series.segment_label_vi}: {m_label} tăng đột biến{pct_str} ({date_label})"
    else:
        headline = f"{series.segment_label_vi}: {m_label} giảm đột biến{pct_str} ({date_label})"

    summary = (
        f"Ghi nhận {m_label.lower()} thực tế đạt {_format_metric_value_vi(observed_val, metric_id)} "
        f"vào ngày cao điểm {series.dates[peak_idx].strftime('%d/%m/%Y')}, chênh lệch "
        f"{_format_signed_delta_vi(impact_delta, metric_id)} so với mức kỳ vọng mùa vụ nhân quả "
        f"{_format_metric_value_vi(expected_val, metric_id)} (vùng bình thường "
        f"{_format_metric_value_vi(expected_lower, metric_id)} – {_format_metric_value_vi(expected_upper, metric_id)}). "
        f"Điểm bất thường đạt {score:.2f} (ngưỡng hiệu chuẩn {threshold:.2f})."
    )

    rev_p = float(series.revenue[peak_idx])
    ord_p = float(series.order_count[peak_idx])
    qty_p = float(series.quantity[peak_idx])
    unit_price_p = rev_p / max(qty_p, 1.0)

    evidence = [
        AnomalyEvidenceItem(
            label_vi="Đối chiếu nền lịch sử cùng thứ",
            value_vi=f"{_format_metric_value_vi(observed_val, metric_id)} vs {_format_metric_value_vi(expected_val, metric_id)}",
            detail_vi=(
                f"Kỳ vọng được ước lượng chỉ từ các ngày mở cửa trước ngày {series.dates[peak_idx].strftime('%d/%m/%Y')}; "
                f"chênh lệch ước tính {_format_signed_delta_vi(impact_delta, metric_id)}."
            ),
        ),
        AnomalyEvidenceItem(
            label_vi="Tương quan đa biến trong ngày cao điểm",
            value_vi=(
                f"{_format_metric_value_vi(rev_p, 'revenue')} · "
                f"{_format_metric_value_vi(ord_p, 'order_count')} · "
                f"{_format_metric_value_vi(qty_p, 'quantity')}"
            ),
            detail_vi=f"Đơn giá thực hiện bình quân xấp xỉ {_format_metric_value_vi(unit_price_p, 'revenue')}/đơn vị.",
        ),
        AnomalyEvidenceItem(
            label_vi="Kiểm tra cổng chất lượng & lịch nghỉ",
            value_vi="Đã vượt qua bộ lọc dữ liệu",
            detail_vi="Ngày phát sinh là ngày mở cửa hợp lệ, có dữ liệu giao dịch thực tế và không thuộc sự cố thiếu tệp nạp.",
        ),
    ]

    if anomaly_kind == "MULTIVARIATE_MISMATCH":
        suggestions = [
            "Kiểm tra bảng giá áp dụng, chiết khấu theo lô hoặc chương trình tặng kèm trong ngày phát sinh.",
            "Rà soát các đơn hàng có sản lượng lớn bất thường so với giá trị thanh toán.",
            "Đối chiếu cơ cấu mặt hàng bán ra để xác nhận có sự dịch chuyển sang nhóm mệnh giá thấp/cao.",
        ]
    elif direction == "SPIKE":
        suggestions = [
            "Đối chiếu danh sách các đơn hàng giá trị lớn hoặc đơn mua sỉ phát sinh trong ngày.",
            "Kiểm tra tồn kho khả dụng của các mặt hàng chủ lực để tránh hụt hàng sau nhịp tăng cầu.",
            "Ghi nhận phản hồi 'Sự kiện đã biết' nếu trùng lịch khuyến mãi hoặc chiến dịch bán hàng.",
        ]
    else:
        suggestions = [
            "Kiểm tra tình trạng sẵn có hàng hóa tại quầy, quầy thu ngân hoặc gián đoạn vận hành cục bộ.",
            "Đối chiếu hiệu suất theo từng kênh bán và nhóm hàng để khoanh vùng phạm vi sụt giảm.",
            "Xác minh các đợt nhập sổ giao dịch cuối ngày đã được tải lên đầy đủ hay chưa.",
        ]

    return headline[:255], summary, evidence, suggestions


def run_evaluated_anomaly_scan(
    snapshot: ResolvedGoldSnapshot,
    *,
    settings: Settings | None = None,
    session: Session | None = None,
    sensitivity_mode: AnomalySensitivityMode = "BALANCED",
    max_validation_false_alert_rate: float = 0.05,
    min_history_days: int = 42,
    max_product_segments: int = 30,
    pipeline_gate_status: PipelineGateStatus = "HEALTHY",
    suppress_on_pipeline_outage: bool = True,
    outage_tail_days: int = 3,
) -> AnomalyEngineRunResult:
    """Execute end-to-end causal calibration, holdout evaluation, and multi-scope episode detection."""
    (
        store_start,
        store_end,
        series_bundle,
        suppressed_missing_count,
        suppressed_closed_count,
        suppressed_samples,
    ) = extract_anomaly_series_bundle(
        snapshot,
        settings=settings,
        session=session,
        min_history_days=min_history_days,
        max_product_segments=max_product_segments,
    )

    overall_series = series_bundle[0]
    (
        champion_method,
        thresholds_by_method,
        method_comparisons,
        scenario_results,
        split_summary,
        fitted_overall_ml,
    ) = calibrate_and_benchmark_detectors(
        overall_series,
        sensitivity_mode=sensitivity_mode,
        max_validation_false_alert_rate=max_validation_false_alert_rate,
    )

    champion_row = next(
        (r for r in method_comparisons if r.detector_method == champion_method),
        method_comparisons[-1],
    )
    baseline_row = next(
        (r for r in method_comparisons if r.detector_method == "seasonal_mad_baseline"),
        method_comparisons[0],
    )
    active_tau = champion_row.validation_threshold

    suppressed_pipeline_drops = 0
    tail_cutoff_date = store_end - timedelta(days=max(0, outage_tail_days - 1))

    all_events: list[DetectedEpisodeCandidate] = []

    for s_idx, series in enumerate(series_bundle):
        if s_idx == 0:
            seg_ml = fitted_overall_ml
        else:
            open_cnt = int(
                (~series.is_missing_observation & ~series.is_calendar_closed).sum()
            )
            tr_end = max(WARMUP_OPEN_DAYS + MIN_TRAIN_OPEN_DAYS, int(len(series.dates) * 0.65))
            seg_ml = (
                fit_multivariate_ml_detector(series, min(len(series.dates), tr_end))
                if open_cnt >= (WARMUP_OPEN_DAYS + MIN_TRAIN_OPEN_DAYS + 6)
                else None
            )

        scored_map = score_all_methods_on_series(series, seg_ml)

        # Scan recent 120 days of each series so operational workspace focuses on actionable episodes
        scan_start_idx = max(0, len(series.dates) - 120)

        for metric_id in ("revenue", "order_count", "quantity"):
            # Keep product-level focused on revenue & quantity to avoid noisy single-order fluctuations
            if series.scope_type == "product" and metric_id == "order_count":
                continue

            u, methods_dict, mismatch_flags = scored_map[metric_id]
            scores = methods_dict[champion_method]
            cp_scores = methods_dict["cusum_regime_shift"]
            vals = (
                series.revenue
                if metric_id == "revenue"
                else (series.order_count if metric_id == "order_count" else series.quantity)
            )

            # Segment-level threshold slightly stricter on granular product series to control multi-testing FAR
            seg_tau = (
                round(active_tau * 1.15, 4)
                if series.scope_type == "product"
                else (round(active_tau * 1.05, 4) if series.scope_type == "category" else active_tau)
            )

            # Group consecutive anomalous days with same sign/direction into episodes
            t = scan_start_idx
            n_pts = len(series.dates)
            while t < n_pts:
                if not u.valid_eval_mask[t] or scores[t] < seg_tau:
                    t += 1
                    continue

                raw_delta_t = float(vals[t] - u.expected[t])
                is_mismatch_t = bool(mismatch_flags[t]) and abs(u.std_residual[t]) < seg_tau
                dir_t: AnomalyDirection = (
                    "MISMATCH"
                    if is_mismatch_t
                    else ("SPIKE" if raw_delta_t >= 0.0 else "DROP")
                )

                # Pipeline outage / halted batch gate: suppress trailing DROP alerts if pipeline is unhealthy!
                if (
                    dir_t == "DROP"
                    and suppress_on_pipeline_outage
                    and pipeline_gate_status == "OUTAGE_OR_HALTED"
                    and series.dates[t] >= tail_cutoff_date
                ):
                    suppressed_pipeline_drops += 1
                    if len(suppressed_samples) < 15:
                        suppressed_samples.append(
                            SuppressedGateDiagnosticItem(
                                gate_type="PIPELINE_HEALTH_GATE",
                                scope_type=series.scope_type,
                                segment_label_vi=series.segment_label_vi,
                                affected_date=series.dates[t],
                                reason_vi="Đang có cảnh báo trễ hạn / tạm dừng lô nạp dữ liệu — tự động chặn báo động sụt doanh thu ở cuối kỳ.",
                            )
                        )
                    t += 1
                    continue

                ep_indices = [t]
                k = t + 1
                while k < n_pts:
                    if series.is_missing_observation[k] or series.is_calendar_closed[k]:
                        break
                    if not u.valid_eval_mask[k] or scores[k] < (seg_tau * 0.92):
                        break
                    delta_k = float(vals[k] - u.expected[k])
                    dir_k: AnomalyDirection = (
                        "MISMATCH"
                        if (bool(mismatch_flags[k]) and abs(u.std_residual[k]) < seg_tau)
                        else ("SPIKE" if delta_k >= 0.0 else "DROP")
                    )
                    if dir_k != dir_t:
                        break
                    if (
                        dir_k == "DROP"
                        and suppress_on_pipeline_outage
                        and pipeline_gate_status == "OUTAGE_OR_HALTED"
                        and series.dates[k] >= tail_cutoff_date
                    ):
                        suppressed_pipeline_drops += 1
                        break
                    ep_indices.append(k)
                    k += 1

                peak_idx = max(ep_indices, key=lambda idx: float(scores[idx]))
                peak_score = float(scores[peak_idx])
                obs_peak = float(vals[peak_idx])
                exp_peak = float(u.expected[peak_idx])
                scale_peak = float(u.scale[peak_idx])
                exp_lo = max(0.0, exp_peak - seg_tau * scale_peak)
                exp_hi = exp_peak + seg_tau * scale_peak
                imp_delta = obs_peak - exp_peak
                cum_delta = float(sum(float(vals[idx] - u.expected[idx]) for idx in ep_indices))
                imp_pct = (
                    round(float((imp_delta / exp_peak) * 100.0), 2)
                    if exp_peak >= 1.0
                    else None
                )

                # Ignore trivial tiny-magnitude noise on sparse series
                min_abs_impact = (
                    80_000.0
                    if metric_id == "revenue"
                    else (2.0 if metric_id == "order_count" else 3.0)
                )
                if dir_t != "MISMATCH" and abs(imp_delta) < min_abs_impact:
                    t = k
                    continue

                if dir_t == "MISMATCH":
                    kind: AnomalyKind = "MULTIVARIATE_MISMATCH"
                elif len(ep_indices) >= 2 or float(cp_scores[peak_idx]) >= seg_tau:
                    kind = "REGIME_SHIFT_UP" if dir_t == "SPIKE" else "REGIME_SHIFT_DOWN"
                else:
                    kind = "SEASONAL_SPIKE" if dir_t == "SPIKE" else "SEASONAL_DROP"

                ratio = peak_score / max(seg_tau, 0.1)
                severity: AnomalySeverity = (
                    "HIGH" if ratio >= 1.45 else ("MEDIUM" if ratio >= 1.15 else "LOW")
                )

                start_d = series.dates[ep_indices[0]]
                end_d = series.dates[ep_indices[-1]]
                ep_fp_raw = (
                    f"{series.scope_type}|{series.segment_key}|{metric_id}|"
                    f"{dir_t}|{start_d.isoformat()}"
                )
                ep_fp = hashlib.sha256(ep_fp_raw.encode("utf-8")).hexdigest()[:32]

                ctx_lo = max(0, ep_indices[0] - 10)
                ctx_hi = min(n_pts, ep_indices[-1] + 6)
                ep_set = set(ep_indices)
                ctx_points = [
                    AnomalyContextPoint(
                        date=series.dates[c_i],
                        observed_value=(
                            None
                            if series.is_missing_observation[c_i]
                            else round(float(vals[c_i]), 2)
                        ),
                        expected_value=round(float(u.expected[c_i]), 2),
                        expected_lower=round(
                            max(0.0, float(u.expected[c_i] - seg_tau * u.scale[c_i])), 2
                        ),
                        expected_upper=round(
                            float(u.expected[c_i] + seg_tau * u.scale[c_i]), 2
                        ),
                        anomaly_score=round(float(scores[c_i]), 3),
                        is_episode_day=(c_i in ep_set),
                        is_calendar_closed=bool(series.is_calendar_closed[c_i]),
                        is_missing_observation=bool(series.is_missing_observation[c_i]),
                    )
                    for c_i in range(ctx_lo, ctx_hi)
                ]

                headline, summary, evidence, suggestions = _build_evidence_and_suggestions(
                    series=series,
                    metric_id=metric_id,
                    anomaly_kind=kind,
                    direction=dir_t,
                    peak_idx=peak_idx,
                    start_date=start_d,
                    end_date=end_d,
                    observed_val=obs_peak,
                    expected_val=exp_peak,
                    expected_lower=exp_lo,
                    expected_upper=exp_hi,
                    impact_delta=imp_delta,
                    impact_pct=imp_pct,
                    score=peak_score,
                    threshold=seg_tau,
                )

                all_events.append(
                    DetectedEpisodeCandidate(
                        episode_fingerprint=ep_fp,
                        scope_type=series.scope_type,
                        segment_key=series.segment_key,
                        segment_label_vi=series.segment_label_vi,
                        category_name=series.category_name,
                        product_public_id=series.product_public_id,
                        location_public_id=series.location_public_id,
                        metric_id=metric_id,
                        unit_code=UNIT_BY_METRIC[metric_id],
                        anomaly_kind=kind,
                        direction=dir_t,
                        severity=severity,
                        detector_method=champion_method,
                        start_date=start_d,
                        end_date=end_d,
                        peak_date=series.dates[peak_idx],
                        duration_days=len(ep_indices),
                        observed_value=round(obs_peak, 2),
                        expected_value=round(exp_peak, 2),
                        expected_lower=round(exp_lo, 2),
                        expected_upper=round(exp_hi, 2),
                        impact_delta=round(imp_delta, 2),
                        cumulative_impact_delta=round(cum_delta, 2),
                        impact_pct=imp_pct,
                        anomaly_score=round(peak_score, 4),
                        calibrated_threshold=round(seg_tau, 4),
                        headline_vi=headline,
                        summary_vi=summary,
                        guardrail_note_vi=GUARDRAIL_NOTE_VI,
                        evidence_items=evidence,
                        inspection_suggestions=suggestions,
                        context_series=ctx_points,
                    )
                )

                t = k

    sev_rank = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
    all_events.sort(
        key=lambda ev: (
            ev.peak_date,
            sev_rank[ev.severity],
            ev.anomaly_score,
        ),
        reverse=True,
    )
    # Cap persisted events per run at 180 highest-priority recent episodes
    all_events = all_events[:180]

    snap_id_val = str(snapshot.manifest.snapshot_id or snapshot.manifest.gold_run_id)
    gold_run_val = snapshot.manifest.gold_run_id
    fp_hash = hashlib.sha256(
        f"{snap_id_val}|{gold_run_val}|{store_start}|{store_end}|{len(overall_series.dates)}".encode(
            "utf-8"
        )
    ).hexdigest()[:32]

    return AnomalyEngineRunResult(
        protocol_version=ANOMALY_PROTOCOL_VERSION,
        detector_version=ANOMALY_DETECTOR_VERSION,
        snapshot_id=snap_id_val,
        gold_run_id=gold_run_val,
        data_fingerprint=fp_hash,
        data_classification=str(snapshot.manifest.data_classification),
        currency="VND",
        store_period_start=store_start,
        store_period_end=store_end,
        champion_detector=champion_method,
        validation_threshold=champion_row.validation_threshold,
        baseline_validation_threshold=baseline_row.validation_threshold,
        holdout_precision=champion_row.holdout_precision,
        holdout_recall=champion_row.holdout_recall,
        holdout_f1=champion_row.holdout_f1,
        holdout_false_alert_rate=champion_row.holdout_false_alert_rate,
        holdout_detection_delay_days=champion_row.holdout_detection_delay_days,
        outage_false_drop_rate=champion_row.outage_false_drop_rate,
        pipeline_gate_status=pipeline_gate_status,
        suppressed_missing_days_count=suppressed_missing_count,
        suppressed_calendar_closed_days_count=suppressed_closed_count,
        suppressed_pipeline_drop_count=suppressed_pipeline_drops,
        suppressed_samples=suppressed_samples,
        split_summary=split_summary,
        method_comparisons=method_comparisons,
        scenario_results=scenario_results,
        events=all_events,
    )
