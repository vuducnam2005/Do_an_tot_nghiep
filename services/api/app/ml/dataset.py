"""Dataset builder, Silver-aligned validation, fail-closed provenance, and readiness checks."""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

import duckdb
import pandas as pd

from app.core.config import DEFAULT_DATA_PATH, REPO_ROOT, Settings
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import ResolvedGoldSnapshot, load_active_gold_snapshot
from app.data_pipeline.schemas import DataClassification, LineageRecord
from app.data_pipeline.validation.rules import (
    _build_header_map,
    validate_and_clean_bronze_csv,
)
from app.ml.schemas import DataReadinessStatus
from app.ml.split import DEFAULT_SPLIT_CONFIG, SplitConfig

SUPPORTED_ML_CURRENCY = "VND"
MissingDayPolicy = Literal["reject", "explicit_zero_fill"]
VALID_MISSING_DAY_POLICIES = frozenset({"reject", "explicit_zero_fill"})
VALID_DATA_CLASSIFICATIONS = frozenset(
    {"REAL_DATA", "DEMO_SYNTHETIC_DATA", "EXTERNAL_RESEARCH_DATA"}
)
EXPLICIT_DEMO_CSV_PATHS = frozenset(
    {
        DEFAULT_DATA_PATH.resolve(),
        (REPO_ROOT / "data" / "sources" / "benchmark_retail_120d.csv").resolve(),
    }
)


class InsufficientDataError(ValueError):
    """Raised when the dataset has fewer days/origins than required for time-series forecasting."""


class MissingObservationDaysError(ValueError):
    def __init__(self, message: str, observed_days: int, missing_days: int) -> None:
        super().__init__(message)
        self.observed_days = observed_days
        self.missing_days = missing_days


@dataclass(frozen=True)
class DatasetValidationSummary:
    """Validation and provenance summary produced when loading a forecasting source."""

    source_type: str  # "gold_daily_revenue" | "csv"
    source_name: str
    currency: str
    currencies_detected: list[str]
    input_row_count: int
    valid_row_count: int
    rejected_row_count: int
    rejection_rate: float
    error_breakdown: dict[str, int] = field(default_factory=dict)
    warning_breakdown: dict[str, int] = field(default_factory=dict)
    excluded_cancelled_count: int = 0
    missing_days_count: int = 0
    missing_dates: list[date] = field(default_factory=list)
    missing_day_policy: str = "reject"
    total_days: int = 0
    data_classification: str = "DEMO_SYNTHETIC_DATA"


def validate_missing_day_policy(policy: object) -> MissingDayPolicy:
    """Validate missing_day_policy at runtime (never trust type hints alone)."""
    if not isinstance(policy, str) or policy not in VALID_MISSING_DAY_POLICIES:
        raise ValueError(
            f"Chính sách missing_day_policy không hợp lệ: {policy!r}. "
            f"Chỉ chấp nhận {sorted(VALID_MISSING_DAY_POLICIES)}."
        )
    return policy  # type: ignore[return-value]


def validate_data_classification(classification: object) -> DataClassification:
    """Validate data_classification enum value at runtime."""
    if not isinstance(classification, str) or classification not in VALID_DATA_CLASSIFICATIONS:
        raise ValueError(
            f"Phân loại dữ liệu data_classification không hợp lệ: {classification!r}. "
            f"Chỉ chấp nhận {sorted(VALID_DATA_CLASSIFICATIONS)}."
        )
    return classification  # type: ignore[return-value]


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _csv_has_currency_column(csv_path: Path) -> bool:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
    if not header:
        return False
    return "currency" in _build_header_map(header)


class ForecastingDatasetBuilder:
    """Builds, cleans, and validates daily continuous revenue series for ML forecasting."""

    @staticmethod
    def compute_file_checksum(file_path: Path) -> str:
        """Compute SHA-256 checksum of source dataset."""
        sha = hashlib.sha256()
        with file_path.open("rb") as handle:
            while chunk := handle.read(65536):
                sha.update(chunk)
        return sha.hexdigest()

    @classmethod
    def _validate_currency(cls, currencies: list[str]) -> str:
        if not currencies:
            raise ValueError("Thiếu thông tin tiền tệ (currency) trong nguồn dữ liệu.")
        normalized = sorted({str(c).strip().upper() for c in currencies if str(c).strip()})
        if not normalized:
            raise ValueError("Thiếu thông tin tiền tệ (currency) trong nguồn dữ liệu.")
        if len(normalized) > 1:
            raise ValueError(
                f"Tập dữ liệu trộn nhiều đơn vị tiền tệ ({', '.join(normalized)}); "
                "không tự động quy đổi khi thiếu tỷ giá."
            )
        if normalized[0] != SUPPORTED_ML_CURRENCY:
            raise ValueError(
                f"Pipeline dự báo ML hiện chỉ hỗ trợ {SUPPORTED_ML_CURRENCY}, "
                f"không hỗ trợ ngoại tệ {normalized[0]}."
            )
        return SUPPORTED_ML_CURRENCY

    @classmethod
    def _build_continuous_daily_df(
        cls,
        daily_records: dict[date, int],
        missing_day_policy: MissingDayPolicy = "reject",
    ) -> tuple[pd.DataFrame, list[date]]:
        policy = validate_missing_day_policy(missing_day_policy)
        if not daily_records:
            return pd.DataFrame(columns=["date", "revenue"]), []

        sorted_dates = sorted(daily_records.keys())
        min_date = sorted_dates[0]
        max_date = sorted_dates[-1]

        missing_dates: list[date] = []
        calendar_dates: list[date] = []
        curr = min_date
        while curr <= max_date:
            calendar_dates.append(curr)
            if curr not in daily_records:
                missing_dates.append(curr)
            curr += timedelta(days=1)

        if missing_dates and policy == "reject":
            preview = ", ".join(d.isoformat() for d in missing_dates[:3])
            suffix = "..." if len(missing_dates) > 3 else ""
            raise MissingObservationDaysError(
                f"Phát hiện {len(missing_dates)} ngày thiếu quan sát ({preview}{suffix}) trong khoảng "
                f"{min_date.isoformat()} đến {max_date.isoformat()}. "
                "Mặc định không tự fill 0 khi chưa xác nhận ngày không phát sinh doanh thu (zero-sales).",
                observed_days=len(daily_records), missing_days=len(missing_dates),
            )

        revenues = [daily_records.get(d, 0) for d in calendar_dates]
        return pd.DataFrame({"date": calendar_dates, "revenue": revenues}), missing_dates

    @classmethod
    def load_from_parquet_with_report(
        cls,
        parquet_path: Path,
        missing_day_policy: MissingDayPolicy = "reject",
        data_classification: DataClassification | None = None,
        expected_currency: str | None = None,
        manifest_path: Path | None = None,
        pinned_snapshot: ResolvedGoldSnapshot | None = None,
        calendar_evidence: dict | None = None,
    ) -> tuple[pd.DataFrame, DatasetValidationSummary]:
        """Load daily revenue from Parquet with strict fail-closed provenance and currency checks."""
        policy = validate_missing_day_policy(missing_day_policy)
        if data_classification is not None:
            validate_data_classification(data_classification)
        if not parquet_path.exists():
            raise FileNotFoundError(f"Parquet file not found: {parquet_path}")

        conn = duckdb.connect(":memory:")
        try:
            q_path = _sql_literal(parquet_path.as_posix())
            col_rows = conn.execute(f"DESCRIBE SELECT * FROM read_parquet({q_path})").fetchall()
            columns = {str(row[0]).lower(): str(row[0]) for row in col_rows}

            if "product_id" in columns or "historical_revenue" in columns:
                raise ValueError(
                    "Tệp Parquet là dữ liệu cấp ngày/SKU (forecasting_dataset.parquet), "
                    "không phải Gold daily_revenue.parquet."
                )
            if "date" not in columns or "revenue" not in columns:
                raise ValueError(
                    f"Parquet không đúng schema daily_revenue (thiếu cột date/revenue): {sorted(columns)}"
                )

            has_currency_col = "currency" in columns
            has_cls_col = "data_classification" in columns

            select_exprs = [
                f"CAST({columns['date']} AS DATE) AS dt",
                f"CAST({columns['revenue']} AS BIGINT) AS rev",
                (f"CAST({columns['currency']} AS VARCHAR) AS row_curr" if has_currency_col else "NULL AS row_curr"),
                (
                    f"CAST({columns['data_classification']} AS VARCHAR) AS row_cls"
                    if has_cls_col
                    else "NULL AS row_cls"
                ),
            ]
            rows = conn.execute(
                f"SELECT {', '.join(select_exprs)} FROM read_parquet({q_path}) ORDER BY dt ASC"
            ).fetchall()
        finally:
            conn.close()

        row_currencies: set[str] = set()
        row_classifications: set[str] = set()
        daily_records: dict[date, int] = {}

        for idx, (dt_val, rev_val, row_curr, row_cls) in enumerate(rows):
            if dt_val is None or rev_val is None:
                raise ValueError(f"Parquet chứa giá trị null ở cột date/revenue tại dòng {idx}.")
            rev_int = int(rev_val)
            if rev_int < 0:
                raise ValueError(f"Parquet chứa doanh thu âm tại ngày {dt_val}: {rev_int}.")
            if dt_val in daily_records:
                raise ValueError(f"Parquet chứa ngày trùng lặp: {dt_val}.")
            daily_records[dt_val] = rev_int

            if has_currency_col:
                curr_str = (str(row_curr).strip().upper() if row_curr is not None else "")
                if not curr_str:
                    raise ValueError(f"Parquet chứa giá trị currency null hoặc rỗng tại ngày {dt_val}.")
                row_currencies.add(curr_str)

            if has_cls_col:
                cls_str = (str(row_cls).strip() if row_cls is not None else "")
                if not cls_str:
                    raise ValueError(f"Parquet chứa giá trị data_classification null hoặc rỗng tại ngày {dt_val}.")
                validate_data_classification(cls_str)
                row_classifications.add(cls_str)

        if len(row_currencies) > 1:
            raise ValueError(
                f"Parquet trộn nhiều đơn vị tiền tệ ở cấp dòng ({', '.join(sorted(row_currencies))})."
            )
        if len(row_classifications) > 1:
            raise ValueError(
                f"Parquet trộn nhiều phân loại dữ liệu ở cấp dòng ({', '.join(sorted(row_classifications))})."
            )

        # Inspect manifest & sibling sales_summary strictly (never swallow corrupt metadata)
        manifest_record: LineageRecord | None = None
        is_v1_gold_dir = parquet_path.parent.name == "gold"
        is_v2_version_dir = (
            parquet_path.parent.parent.name == "versions"
            and parquet_path.parent.parent.parent.name == "gold"
        )
        gold_dir_candidate = is_v1_gold_dir or is_v2_version_dir
        auto_manifest = (
            parquet_path.parents[4] / "metadata" / "published_gold_manifest.json"
            if is_v2_version_dir and len(parquet_path.parents) > 4
            else parquet_path.parent.parent.parent / "metadata" / "published_gold_manifest.json"
        )
        resolved_manifest_path: Path | None = None
        if manifest_path is not None:
            if not manifest_path.is_file():
                raise FileNotFoundError(f"Không tìm thấy manifest Gold: {manifest_path}")
            resolved_manifest_path = manifest_path
        elif gold_dir_candidate and auto_manifest.exists():
            resolved_manifest_path = auto_manifest

        if pinned_snapshot is not None:
            from app.ml.source import snapshot_identity
            if parquet_path.resolve() != pinned_snapshot.daily_parquet.resolve():
                raise ValueError("Pinned dataset path mismatch")
            snapshot_identity(pinned_snapshot)
            manifest_record = pinned_snapshot.manifest
        elif resolved_manifest_path is not None:
            try:
                manifest_record = LineageRecord.model_validate_json(
                    resolved_manifest_path.read_text(encoding="utf-8")
                )
            except Exception as exc:
                raise ValueError(f"Manifest Gold không hợp lệ hoặc bị hỏng: {resolved_manifest_path.name}") from exc

            matching_ds = [
                ds
                for ds in manifest_record.datasets
                if ds.dataset_name == "daily_revenue"
                and ds.status == "PUBLISHED"
                and ds.parquet_relpath is not None
                and Path(ds.parquet_relpath).name == parquet_path.name
                and (
                    not is_v2_version_dir
                    or Path(ds.parquet_relpath).parent.name == parquet_path.parent.name
                )
            ]
            if not matching_ds:
                raise ValueError(
                    f"Manifest {resolved_manifest_path.name} không khớp với dataset {parquet_path.name}."
                )

        summary_currency: str | None = None
        summary_cls: str | None = None
        sibling_summary = parquet_path.parent / "sales_summary.parquet"
        if (resolved_manifest_path is not None or gold_dir_candidate) and sibling_summary.exists():
            s_conn = duckdb.connect(":memory:")
            try:
                s_row = s_conn.execute(
                    f"SELECT currency, data_classification FROM read_parquet({_sql_literal(sibling_summary.as_posix())}) LIMIT 1"
                ).fetchone()
            except duckdb.Error as exc:
                raise ValueError("Không thể đọc sibling sales_summary.parquet để kiểm tra provenance.") from exc
            finally:
                s_conn.close()

            if s_row is None or not s_row[0] or not s_row[1]:
                raise ValueError("Sibling sales_summary.parquet thiếu currency hoặc data_classification.")
            summary_currency = str(s_row[0]).strip().upper()
            summary_cls = str(s_row[1]).strip()
            validate_data_classification(summary_cls)

        # Reconcile ALL present provenance signals (fail-closed on conflict or missing provenance)
        currency_signals: list[tuple[str, str]] = []
        if row_currencies:
            currency_signals.append(("row_currency", next(iter(row_currencies))))
        if manifest_record is not None:
            currency_signals.append(("gold_manifest", manifest_record.currency.strip().upper()))
        if summary_currency is not None:
            currency_signals.append(("sales_summary", summary_currency))
        if expected_currency is not None:
            norm_expected = expected_currency.strip().upper()
            if not norm_expected:
                raise ValueError("expected_currency không được rỗng.")
            currency_signals.append(("caller_expected", norm_expected))

        if not currency_signals:
            raise ValueError(
                "Thiếu thông tin tiền tệ (currency) trong Parquet và không có manifest hoặc tham số xác nhận."
            )
        distinct_curr_signals = {val for _, val in currency_signals}
        if len(distinct_curr_signals) > 1:
            detail = ", ".join(f"{src}={val}" for src, val in currency_signals)
            raise ValueError(f"Mâu thuẫn tiền tệ (currency) giữa các nguồn provenance: {detail}.")
        currency = cls._validate_currency(list(distinct_curr_signals))

        cls_signals: list[tuple[str, str]] = []
        if row_classifications:
            cls_signals.append(("row_classification", next(iter(row_classifications))))
        if manifest_record is not None:
            cls_signals.append(("gold_manifest", manifest_record.data_classification))
        if summary_cls is not None:
            cls_signals.append(("sales_summary", summary_cls))
        if data_classification is not None:
            cls_signals.append(("caller_classification", data_classification))

        if not cls_signals:
            raise ValueError(
                "Thiếu thông tin phân loại dữ liệu (data_classification) trong Parquet và metadata liên kết."
            )
        distinct_cls_signals = {val for _, val in cls_signals}
        if len(distinct_cls_signals) > 1:
            detail = ", ".join(f"{src}={val}" for src, val in cls_signals)
            raise ValueError(f"Mâu thuẫn phân loại dữ liệu (data_classification) giữa các nguồn provenance: {detail}.")
        resolved_classification = next(iter(distinct_cls_signals))

        verified_missing = None
        if policy == "explicit_zero_fill":
            from app.ml.source import snapshot_identity, validate_calendar_scope
            if pinned_snapshot is None or calendar_evidence is None:
                raise ValueError("Gold zero-fill requires verified source-scoped calendar evidence")
            validate_calendar_scope(calendar_evidence, snapshot_identity(pinned_snapshot), list(daily_records))
            verified_missing = [date.fromisoformat(d) for d in calendar_evidence["zero_sales_dates"]]
            for d in verified_missing:
                daily_records[d] = 0
        df, missing_dates = cls._build_continuous_daily_df(
            daily_records, missing_day_policy=policy
        )
        if verified_missing is not None:
            missing_dates = verified_missing
        summary = DatasetValidationSummary(
            source_type="gold_daily_revenue",
            source_name=parquet_path.name,
            currency=currency,
            currencies_detected=[currency],
            input_row_count=len(rows),
            valid_row_count=len(rows),
            rejected_row_count=0,
            rejection_rate=0.0,
            missing_days_count=len(missing_dates),
            missing_dates=missing_dates,
            missing_day_policy=policy,
            total_days=len(df),
            data_classification=resolved_classification,
        )
        return df, summary

    @classmethod
    def load_from_parquet(
        cls,
        parquet_path: Path,
        missing_day_policy: MissingDayPolicy = "reject",
        data_classification: DataClassification | None = None,
        expected_currency: str | None = None,
        manifest_path: Path | None = None,
    ) -> pd.DataFrame:
        df, _ = cls.load_from_parquet_with_report(
            parquet_path=parquet_path,
            missing_day_policy=missing_day_policy,
            data_classification=data_classification,
            expected_currency=expected_currency,
            manifest_path=manifest_path,
        )
        return df

    @classmethod
    def load_from_csv_with_report(
        cls,
        csv_path: Path,
        missing_day_policy: MissingDayPolicy = "reject",
        max_rejection_rate: float = 0.5,
        data_classification: DataClassification | None = None,
        expected_currency: str | None = None,
    ) -> tuple[pd.DataFrame, DatasetValidationSummary]:
        """Validate CSV using Silver rules, fail closed on unknown policy, missing provenance, or unsupported currency."""
        policy = validate_missing_day_policy(missing_day_policy)
        if data_classification is not None:
            validate_data_classification(data_classification)
        if not csv_path.exists():
            raise FileNotFoundError(f"CSV file not found: {csv_path}")

        is_explicit_demo = csv_path.resolve() in EXPLICIT_DEMO_CSV_PATHS

        if data_classification is not None:
            resolved_cls = data_classification
        elif is_explicit_demo:
            resolved_cls = "DEMO_SYNTHETIC_DATA"
        else:
            raise ValueError(
                "Thiếu phân loại dữ liệu (data_classification) tường minh cho tệp CSV ngoài bộ demo chuẩn."
            )

        has_currency_col = _csv_has_currency_column(csv_path)
        if has_currency_col:
            default_curr_for_silver = SUPPORTED_ML_CURRENCY
        elif expected_currency is not None:
            default_curr_for_silver = cls._validate_currency([expected_currency])
        elif is_explicit_demo:
            default_curr_for_silver = SUPPORTED_ML_CURRENCY
        else:
            raise ValueError(
                "Tệp CSV ngoài bộ demo chuẩn thiếu cột 'currency' và không có tiền tệ được chỉ định tường minh."
            )

        outcome = validate_and_clean_bronze_csv(
            raw_csv_path=csv_path,
            bronze_batch_id="ml_csv_validation",
            data_classification=resolved_cls,
            default_currency=default_curr_for_silver,
        )

        if outcome.missing_columns:
            raise ValueError(
                "Thiếu cột bắt buộc trong tệp CSV nguồn: "
                + ", ".join(outcome.missing_columns)
            )

        input_count = outcome.input_row_count
        valid_count = len(outcome.valid_rows)
        rejected_count = len(outcome.rejected_rows)
        rejection_rate = round(rejected_count / input_count, 4) if input_count > 0 else 0.0

        if input_count == 0:
            currency = cls._validate_currency(
                [expected_currency] if expected_currency is not None else [default_curr_for_silver]
            )
            empty_df = pd.DataFrame(columns=["date", "revenue"])
            return empty_df, DatasetValidationSummary(
                source_type="csv",
                source_name=csv_path.name,
                currency=currency,
                currencies_detected=outcome.currencies_detected,
                input_row_count=0,
                valid_row_count=0,
                rejected_row_count=0,
                rejection_rate=0.0,
                missing_day_policy=policy,
                total_days=0,
                data_classification=resolved_cls,
            )

        if valid_count == 0:
            if outcome.currencies_detected:
                cls._validate_currency(outcome.currencies_detected)
            raise ValueError(
                f"Không có bản ghi hợp lệ sau kiểm tra Silver ({rejected_count} dòng lỗi: {outcome.error_breakdown})."
            )

        currency = cls._validate_currency(outcome.currencies_detected)
        if expected_currency is not None and expected_currency.strip().upper() != currency:
            raise ValueError(
                f"Mâu thuẫn tiền tệ: expected_currency={expected_currency.upper()}, CSV={currency}."
            )

        if rejection_rate > max_rejection_rate:
            raise ValueError(
                f"Tỷ lệ bản ghi không hợp lệ ({rejection_rate:.2%}) vượt ngưỡng {max_rejection_rate:.2%}: "
                f"{outcome.error_breakdown}."
            )

        daily_records: dict[date, int] = {}
        for row in outcome.valid_rows:
            daily_records[row.order_date] = daily_records.get(row.order_date, 0) + row.line_revenue

        df, missing_dates = cls._build_continuous_daily_df(
            daily_records, missing_day_policy=policy
        )
        summary = DatasetValidationSummary(
            source_type="csv",
            source_name=csv_path.name,
            currency=currency,
            currencies_detected=outcome.currencies_detected,
            input_row_count=input_count,
            valid_row_count=valid_count,
            rejected_row_count=rejected_count,
            rejection_rate=rejection_rate,
            error_breakdown=outcome.error_breakdown,
            warning_breakdown=outcome.warning_breakdown,
            excluded_cancelled_count=outcome.excluded_cancelled_count,
            missing_days_count=len(missing_dates),
            missing_dates=missing_dates,
            missing_day_policy=policy,
            total_days=len(df),
            data_classification=resolved_cls,
        )
        return df, summary

    @classmethod
    def load_from_csv(
        cls,
        csv_path: Path,
        missing_day_policy: MissingDayPolicy = "reject",
        max_rejection_rate: float = 0.5,
        data_classification: DataClassification | None = None,
        expected_currency: str | None = None,
    ) -> pd.DataFrame:
        df, _ = cls.load_from_csv_with_report(
            csv_path=csv_path,
            missing_day_policy=missing_day_policy,
            max_rejection_rate=max_rejection_rate,
            data_classification=data_classification,
            expected_currency=expected_currency,
        )
        return df

    @classmethod
    def load_configured_source(
        cls,
        settings: Settings,
        missing_day_policy: MissingDayPolicy = "reject",
        default_csv_classification: DataClassification | None = None,
        calendar_evidence: dict | None = None,
    ) -> tuple[pd.DataFrame, DatasetValidationSummary]:
        """Prefer verified Gold daily_revenue.parquet when active, else configured CSV."""
        policy = validate_missing_day_policy(missing_day_policy)
        paths = PipelinePaths.from_settings(settings)
        manifest_path = paths.published_gold_manifest_path
        use_gold = settings.analytics_source_mode == "gold" or (
            settings.analytics_source_mode == "auto"
            and settings.data_source_path == DEFAULT_DATA_PATH
            and manifest_path.is_file()
        )
        if use_gold:
            snapshot = load_active_gold_snapshot(paths, verify_checksums=True)
            return cls.load_from_parquet_with_report(
                parquet_path=snapshot.daily_parquet,
                missing_day_policy=policy,
                manifest_path=manifest_path,
                pinned_snapshot=snapshot,
                calendar_evidence=calendar_evidence,
            )
        return cls.load_from_csv_with_report(
            csv_path=settings.data_source_path,
            missing_day_policy=policy,
            data_classification=default_csv_classification,
        )

    @classmethod
    def evaluate_readiness(
        cls,
        df: pd.DataFrame,
        split_config: SplitConfig = DEFAULT_SPLIT_CONFIG,
    ) -> tuple[DataReadinessStatus, str, int]:
        """Check whether data length supports warm-up, H=7, all splits, and target-aware gaps."""
        total_days = len(df)
        min_days = split_config.minimum_required_days
        if total_days == 0:
            return (
                DataReadinessStatus.NOT_READY,
                "Tập dữ liệu rỗng, không có ngày giao dịch nào.",
                0,
            )

        dates = pd.to_datetime(df["date"])
        if dates.isna().any() or dates.duplicated().any() or not dates.is_monotonic_increasing or (
            dates.diff().dropna() != pd.Timedelta(days=1)
        ).any():
            return DataReadinessStatus.NOT_READY, "Cần xác nhận đầy đủ các ngày quan sát liên tục.", total_days

        available_origins = max(
            0, total_days - (split_config.warmup_days - 1) - split_config.horizon
        )
        min_origins = split_config.minimum_required_origins

        if total_days < min_days or available_origins < min_origins:
            return (
                DataReadinessStatus.INSUFFICIENT_DATA,
                (
                    f"Tập dữ liệu có {total_days} ngày liên tục ({available_origins} origins khả dụng), "
                    f"chưa đạt tối thiểu {min_days} ngày ({min_origins} origins) cho warm-up "
                    f"{split_config.warmup_days} ngày, horizon H={split_config.horizon} và phân tách "
                    f"Train/Val/Cal/Test kèm embargo {split_config.embargo_origins_per_boundary} ngày tại mỗi ranh giới. "
                    "Trạng thái: INSUFFICIENT_DATA."
                ),
                total_days,
            )

        return (
            DataReadinessStatus.READY,
            (
                f"Dữ liệu đạt chuẩn với {total_days} ngày liên tục ({available_origins} origins >= "
                f"{min_origins} tối thiểu cho H={split_config.horizon} và target-aware split)."
            ),
            total_days,
        )
