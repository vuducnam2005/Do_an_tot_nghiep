"""Read verified forecast caches without training or selecting new data in HTTP."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import duckdb
from fastapi import HTTPException

from app.core.config import DEFAULT_DATA_PATH, Settings, get_settings
from app.core.errors import (
    DataSourceUnavailableError,
    ForecastSourceMismatchError,
    GoldDatasetNotReadyError,
)
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot
from app.ml.artifacts import DEFAULT_MODELS_DIR, ModelArtifactManager
from app.ml.dataset import ForecastingDatasetBuilder, MissingObservationDaysError
from app.ml.schemas import (
    PROTOCOL_VERSION,
    BaselineComparison,
    DataReadinessStatus,
    EvaluationDetailResponse,
    ForecastResponse,
    ForecastStatusResponse,
    IntervalStatus,
    ModelMetadata,
    ModelStatus,
)


class ForecastRepository:
    """Read-only access to the active model and its matching forecast/report."""

    def __init__(self, models_dir: Path | None = None, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.models_dir = models_dir or self.settings.forecast_models_dir or DEFAULT_MODELS_DIR
        self._run_dir = self.models_dir
        self.artifact_mgr = ModelArtifactManager(models_dir=self.models_dir)

    def _active_metadata(self) -> ModelMetadata | None:
        try:
            self._run_dir = self.artifact_mgr.resolve_active_directory()
            active = ModelArtifactManager(self._run_dir).get_active_model()
            if active is None:
                return None
            metadata = active[1]
            if metadata.status != ModelStatus.RELEASED:
                raise ValueError("Active model is not released")
            return metadata
        except Exception:
            # Artifact loading is a trust boundary; never return loader/validation details.
            raise DataSourceUnavailableError("Mô hình dự báo hiện không khả dụng.") from None

    def _require_active_metadata(self) -> ModelMetadata:
        metadata = self._active_metadata()
        if metadata is None:
            raise HTTPException(404, "Chưa có mô hình dự báo nào được kích hoạt.")
        return metadata

    def _detect_gold_source_mismatch(
        self,
        metadata: ModelMetadata,
    ) -> tuple[bool, str | None]:
        """Check whether the active published Gold snapshot belongs to a different source/scope."""
        if self.settings.analytics_source_mode == "csv":
            return metadata.source_identity is not None, None
        paths = PipelinePaths.from_settings(self.settings)
        uses_gold = self.settings.analytics_source_mode == "gold" or (
            self.settings.analytics_source_mode == "auto"
            and self.settings.data_source_path == DEFAULT_DATA_PATH
        )
        if not uses_gold:
            return metadata.source_identity is not None, None

        try:
            snapshot = load_active_gold_snapshot(paths, verify_checksums=True)
        except GoldDatasetNotReadyError:
            raise DataSourceUnavailableError("Dữ liệu bán hàng hiện chưa sẵn sàng để đối chiếu dự báo.") from None

        manifest = snapshot.manifest
        classification_differs = (
            manifest.data_classification != metadata.data_classification
        )
        currency_differs = (
            manifest.currency.strip().upper() != metadata.source_currency.strip().upper()
        )
        if metadata.source_identity is not None:
            from app.ml.source import is_same_sales, snapshot_identity
            operational_source_differs = (
                not is_same_sales(snapshot_identity(snapshot), metadata.source_identity)
                or metadata.dataset_checksum != metadata.source_identity.get("daily_revenue_sha256")
                or manifest.source_namespace != self.settings.sales_default_namespace
            )
        else:
            operational_source_differs = (
                manifest.source_origin == "postgresql_sales"
                or manifest.source_namespace is not None
            ) and manifest.source_checksum_sha256 != metadata.dataset_checksum

        if classification_differs or currency_differs or operational_source_differs:
            return True, manifest.data_classification
        return False, manifest.data_classification

    def get_status(self) -> ForecastStatusResponse:
        metadata = self._active_metadata()
        is_mismatched, active_cls = self._detect_gold_source_mismatch(metadata) if metadata else (False, None)
        readiness = DataReadinessStatus.NOT_READY
        days = 0
        observed_days = 0
        missing_days = 0
        calendar_policy = "reject"
        try:
            fallback_cls = (
                metadata.data_classification
                if metadata is not None
                and metadata.data_classification in ("REAL_DATA", "DEMO_SYNTHETIC_DATA", "EXTERNAL_RESEARCH_DATA")
                else "DEMO_SYNTHETIC_DATA"
            )
            evidence = metadata.calendar_evidence if metadata and not is_mismatched else None
            if evidence and active_cls is not None:
                # The closed days were proven for these same sales; carry the proof to the current publish.
                from app.ml.source import pin_active_snapshot, snapshot_identity

                evidence = {**evidence, "source_identity": snapshot_identity(pin_active_snapshot(self.settings))}
            daily, report = ForecastingDatasetBuilder.load_configured_source(
                self.settings,
                default_csv_classification=fallback_cls,  # type: ignore[arg-type]
                missing_day_policy="explicit_zero_fill" if evidence else "reject",
                calendar_evidence=evidence,
            )
            readiness, _, days = ForecastingDatasetBuilder.evaluate_readiness(daily)
            observed_days = report.valid_row_count if report.source_type == "gold_daily_revenue" else len(daily)
            missing_days = report.missing_days_count
            calendar_policy = report.missing_day_policy
        except MissingObservationDaysError as exc:
            observed_days = days = exc.observed_days
            missing_days = exc.missing_days
        except (OSError, ValueError, duckdb.Error, GoldDatasetNotReadyError):
            pass

        if metadata is None:
            return ForecastStatusResponse(
                status="NOT_TRAINED",
                model_status=ModelStatus.NOT_TRAINED,
                data_readiness=readiness,
                training_data_days=days,
                observed_data_days=observed_days, missing_days_count=missing_days, calendar_policy=calendar_policy,
                message="Chưa có mô hình Machine Learning nào được huấn luyện và kích hoạt.",
            )

        if is_mismatched:
            return ForecastStatusResponse(
                status="SOURCE_MISMATCH",
                model_status=ModelStatus.NOT_TRAINED,
                data_readiness=readiness,
                training_data_days=days,
                observed_data_days=observed_days, missing_days_count=missing_days, calendar_policy=calendar_policy,
                forecast_horizon=metadata.forecast_horizon,
                data_classification=active_cls or metadata.data_classification,
                message=(
                    "Nguồn dữ liệu bán hàng hiện tại đã thay đổi so với mô hình dự báo đã lưu. "
                    "Chưa có dự báo phù hợp cho phiên dữ liệu mới; cần huấn luyện lại mô hình "
                    "ngoại tuyến khi nguồn dữ liệu đạt đủ ngưỡng ngày lịch sử."
                ),
            )

        is_legacy = metadata.protocol_version != PROTOCOL_VERSION
        if is_legacy:
            msg = (
                f"Mô hình legacy {metadata.display_name} đang kích hoạt (chưa tái kiểm định theo chuẩn {PROTOCOL_VERSION}); "
                f"nguồn dữ liệu hiện cấu hình có {days} ngày ({readiness.value})."
            )
        elif readiness != DataReadinessStatus.READY:
            msg = (
                f"Mô hình {metadata.display_name} đã kích hoạt (huấn luyện trên {metadata.total_days} ngày); "
                f"nguồn dữ liệu hiện cấu hình có {days} ngày ({readiness.value}), chưa đủ để huấn luyện lại."
            )
        else:
            msg = (
                f"Mô hình {metadata.display_name} đã được kích hoạt; "
                f"nguồn dữ liệu hiện cấu hình sẵn sàng ({days} ngày)."
            )

        return ForecastStatusResponse(
            status="READY",
            model_status=metadata.status,
            data_readiness=readiness,
            active_model_id=metadata.model_id,
            active_model_type=metadata.model_type.value,
            active_model_name=metadata.display_name,
            protocol_version=metadata.protocol_version,
            last_trained_at=metadata.trained_at,
            training_data_days=metadata.total_days,
            observed_data_days=observed_days, missing_days_count=missing_days, calendar_policy=calendar_policy,
            forecast_horizon=metadata.forecast_horizon,
            active_mae=metadata.metrics.mae,
            active_wape=metadata.metrics.wape,
            data_classification=metadata.data_classification,
            message=msg,
        )

    def get_latest_forecast(self) -> ForecastResponse:
        metadata = self._require_active_metadata()
        is_mismatched, _ = self._detect_gold_source_mismatch(metadata)
        if is_mismatched:
            raise ForecastSourceMismatchError()
        try:
            forecast = ForecastResponse.model_validate_json(
                (self._run_dir / "latest_forecast.json").read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            raise DataSourceUnavailableError(
                "Kết quả dự báo chưa sẵn sàng. Hãy tạo lại kết quả bằng quy trình ngoại tuyến."
            ) from None

        horizon = metadata.forecast_horizon
        if (
            forecast.model_id != metadata.model_id
            or forecast.source_identity != metadata.source_identity
            or forecast.currency != metadata.source_currency
            or forecast.model_type != metadata.model_type.value
            or forecast.data_classification != metadata.data_classification
            or forecast.is_demo != metadata.is_demo
            or forecast.forecast_horizon != horizon
            or len(forecast.predictions) != horizon
            or forecast.forecast_start_date != forecast.cutoff_date + timedelta(days=1)
            or forecast.forecast_end_date != forecast.cutoff_date + timedelta(days=horizon)
            or forecast.total_forecast_revenue != sum(p.predicted_revenue for p in forecast.predictions)
            or any(
                p.step != step
                or p.date != forecast.cutoff_date + timedelta(days=step)
                for step, p in enumerate(forecast.predictions, start=1)
            )
        ):
            raise DataSourceUnavailableError("Kết quả dự báo không khớp với mô hình đang kích hoạt.")

        is_verified_protocol = (
            metadata.protocol_version == PROTOCOL_VERSION
            and forecast.metrics_summary.get("protocol_version") == PROTOCOL_VERSION
        )

        if not is_verified_protocol:
            # Legacy cache: preserve compatibility without overwriting disk, but strip unverified intervals.
            stripped_points = [
                p.model_copy(update={"lower_bound": None, "upper_bound": None, "confidence_level": None})
                for p in forecast.predictions
            ]
            return forecast.model_copy(
                update={
                    "interval_status": IntervalStatus.LEGACY_UNVERIFIED,
                    "interval_method": None,
                    "predictions": stripped_points,
                }
            )

        if forecast.interval_status == IntervalStatus.CALIBRATED:
            if any(
                p.lower_bound is None or p.upper_bound is None or p.confidence_level is None
                for p in forecast.predictions
            ):
                raise DataSourceUnavailableError("Khoảng dự báo không nhất quán với trạng thái đã hiệu chuẩn.")
        elif forecast.interval_status == IntervalStatus.UNAVAILABLE:
            if any(
                p.lower_bound is not None or p.upper_bound is not None or p.confidence_level is not None
                for p in forecast.predictions
            ):
                raise DataSourceUnavailableError("Khoảng dự báo không nhất quán với trạng thái unavailable.")

        return forecast

    def get_evaluation_detail(self) -> EvaluationDetailResponse:
        metadata = self._require_active_metadata()
        is_mismatched, _ = self._detect_gold_source_mismatch(metadata)
        if is_mismatched:
            raise ForecastSourceMismatchError()
        try:
            report = EvaluationDetailResponse.model_validate_json(
                (self._run_dir / "latest_evaluation.json").read_text(encoding="utf-8")
            )
        except FileNotFoundError:
            raise HTTPException(404, "Chưa có báo cáo đánh giá mô hình.") from None
        except (OSError, ValueError):
            raise HTTPException(500, "Không thể đọc báo cáo đánh giá mô hình.") from None
        if report.model_id != metadata.model_id or report.model_type != metadata.model_type.value or report.source_identity != metadata.source_identity:
            raise DataSourceUnavailableError("Báo cáo đánh giá không khớp với mô hình đang kích hoạt.")
        return report

    def get_models_comparison(self) -> list[BaselineComparison]:
        return self.get_evaluation_detail().comparison_table
