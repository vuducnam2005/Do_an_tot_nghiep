"""Artifact management, checksum verification, and staged run publishing for ML models."""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib

from app.core.config import REPO_ROOT, Settings
from app.ml.schemas import (
    EvaluationDetailResponse,
    ForecastResponse,
    ModelMetadata,
    ModelStatus,
)

DEFAULT_MODELS_DIR = REPO_ROOT / "data" / "models"


def _atomic_write_text(target: Path, content: str) -> None:
    tmp_path = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
    try:
        tmp_path.write_text(content, encoding="utf-8")
        os.replace(tmp_path, target)
    finally:
        tmp_path.unlink(missing_ok=True)


class ModelArtifactManager:
    """Manages saving, loading, metadata generation, and checksum verification of model artifacts."""

    def __init__(self, models_dir: Path | None = None) -> None:
        self.models_dir = models_dir or DEFAULT_MODELS_DIR
        self.models_dir.mkdir(parents=True, exist_ok=True)

    def resolve_active_directory(self) -> Path:
        """Resolve one atomic pointer, validating every file in a versioned run."""
        pointer = self.models_dir / "active_model.json"
        if not pointer.exists():
            return self.models_dir
        payload = json.loads(pointer.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Invalid model pointer")
        if "run_dir" not in payload:
            return self.models_dir
        model_id = payload.get("active_model_id")
        if not isinstance(model_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", model_id):
            raise ValueError("Invalid model identifier")
        if payload["run_dir"] != f"runs/{model_id}":
            raise ValueError("Invalid run directory")
        directory = (self.models_dir / payload["run_dir"]).resolve()
        if directory.parent != (self.models_dir / "runs").resolve():
            raise ValueError("Run directory escape")
        checksums = payload.get("files_sha256", {})
        required = {"active_model.json", "latest_forecast.json", "latest_evaluation.json", f"{model_id}_metadata.json", f"{model_id}.joblib", "snapshot_manifest.json", "training_daily.csv"}
        if not required.issubset(checksums):
            raise ValueError("Incomplete published run")
        for name, digest in checksums.items():
            if Path(name).name != name or (directory / name).resolve().parent != directory:
                raise ValueError("Invalid run filename")
            if self._compute_checksum(directory / name) != digest:
                raise ValueError("Run file checksum mismatch")
        inner = json.loads((directory / "active_model.json").read_text(encoding="utf-8"))
        if inner.get("active_model_id") != model_id or "run_dir" in inner:
            raise ValueError("Run pointer mismatch")
        return directory

    def publish_snapshot_run(
        self, model_obj: Any, metadata: ModelMetadata,
        forecast_res: ForecastResponse, eval_detail: EvaluationDetailResponse,
        *, run_files: dict[str, str], before_activate: Callable[[], None], settings: Settings,
    ) -> Path:
        """Stage a complete immutable run; activation changes only one atomic pointer."""
        from app.ml.schemas import PROTOCOL_VERSION
        if (
            metadata.protocol_version != PROTOCOL_VERSION
            or not metadata.source_identity
            or forecast_res.source_identity != metadata.source_identity
            or eval_detail.source_identity != metadata.source_identity
            or forecast_res.metrics_summary.get("protocol_version") != PROTOCOL_VERSION
            or eval_detail.evaluation_window.get("protocol_version") != PROTOCOL_VERSION
            or metadata.dataset_checksum != metadata.source_identity.get("daily_revenue_sha256")
            or metadata.data_classification != forecast_res.data_classification
            or metadata.data_classification != metadata.source_identity.get("data_classification")
            or metadata.source_currency != metadata.source_identity.get("currency")
            or metadata.source_currency != forecast_res.currency
            or metadata.status != ModelStatus.RELEASED
        ):
            raise ValueError("Inconsistent snapshot run metadata")
        before_activate()
        stage = self.models_dir / "_staging" / f"{metadata.model_id}_{uuid.uuid4().hex}"
        stage.mkdir(parents=True, exist_ok=False)
        staged_mgr = ModelArtifactManager(stage)
        staged_mgr.publish_run_outputs(model_obj, metadata, forecast_res, eval_detail)
        staged_mgr.load_artifact(metadata.model_id)
        for name, content in run_files.items():
            if Path(name).name != name:
                raise ValueError("Invalid run filename")
            (stage / name).write_text(content, encoding="utf-8")
        from app.ml.repository import ForecastRepository
        staged_repo = ForecastRepository(stage, settings=settings)
        if staged_repo.get_status().status != "READY" or staged_repo.get_status().data_readiness.value != "READY":
            raise ValueError("Staged forecast is not ready")
        staged_repo.get_latest_forecast()
        staged_repo.get_evaluation_detail()
        pointer_path = self.models_dir / "active_model.json"
        old_pointer = pointer_path.read_text(encoding="utf-8") if pointer_path.exists() else None
        (stage / "rollback_pointer.json").write_text(old_pointer or "null", encoding="utf-8")
        checksums = {p.name: self._compute_checksum(p) for p in stage.iterdir() if p.is_file()}
        destination = self.models_dir / "runs" / metadata.model_id
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise ValueError("Refusing to overwrite historical run")
        before_activate()
        os.replace(stage, destination)
        before_activate()
        # A competing refresh must not be overwritten using an outdated rollback pointer.
        current_pointer = pointer_path.read_text(encoding="utf-8") if pointer_path.exists() else None
        if current_pointer != old_pointer:
            raise ValueError("Active forecast changed during staging")
        pointer_content = json.dumps({
            "active_model_id": metadata.model_id, "run_dir": f"runs/{metadata.model_id}",
            "files_sha256": checksums, "updated_at": datetime.now(timezone.utc).isoformat(),
        }, indent=2)
        _atomic_write_text(pointer_path, pointer_content)
        try:
            before_activate()
        except Exception:
            if pointer_path.read_text(encoding="utf-8") == pointer_content:
                if old_pointer is None:
                    pointer_path.unlink()
                else:
                    _atomic_write_text(pointer_path, old_pointer)
            raise
        return destination / metadata.artifact_filename

    @staticmethod
    def _compute_checksum(file_path: Path) -> str:
        sha = hashlib.sha256()
        with file_path.open("rb") as handle:
            while chunk := handle.read(65536):
                sha.update(chunk)
        return sha.hexdigest()

    def save_artifact(
        self,
        model_obj: Any,
        metadata: ModelMetadata,
        update_active_pointer: bool = True,
    ) -> Path:
        """Serialize model with joblib and write corresponding metadata JSON."""
        artifact_path = self.models_dir / metadata.artifact_filename
        tmp_art = artifact_path.with_suffix(artifact_path.suffix + ".tmp")
        joblib.dump(model_obj, tmp_art)
        os.replace(tmp_art, artifact_path)

        artifact_checksum = self._compute_checksum(artifact_path)
        updated_metadata = metadata.model_copy(
            update={"artifact_checksum": artifact_checksum}
        )

        metadata_path = self.models_dir / f"{metadata.model_id}_metadata.json"
        _atomic_write_text(
            metadata_path,
            json.dumps(updated_metadata.model_dump(mode="json"), indent=2, ensure_ascii=False),
        )

        if update_active_pointer and metadata.status == ModelStatus.RELEASED:
            champion_pointer = self.models_dir / "active_model.json"
            _atomic_write_text(
                champion_pointer,
                json.dumps(
                    {
                        "active_model_id": metadata.model_id,
                        "metadata_file": metadata_path.name,
                        "artifact_file": artifact_path.name,
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    },
                    indent=2,
                ),
            )

        return artifact_path

    def publish_run_outputs(
        self,
        model_obj: Any,
        metadata: ModelMetadata,
        forecast_res: ForecastResponse,
        eval_detail: EvaluationDetailResponse,
    ) -> Path:
        """Validate all run outputs, write model/metadata first, then update caches & pointer with rollback."""
        if forecast_res.model_id != metadata.model_id or eval_detail.model_id != metadata.model_id:
            raise ValueError("Run outputs model_id mismatch.")
        if forecast_res.model_type != metadata.model_type.value or eval_detail.model_type != metadata.model_type.value:
            raise ValueError("Run outputs model_type mismatch.")

        # Validate serialized schemas before touching active files
        forecast_json = forecast_res.model_dump_json(indent=2)
        eval_json = eval_detail.model_dump_json(indent=2)
        ForecastResponse.model_validate_json(forecast_json)
        EvaluationDetailResponse.model_validate_json(eval_json)

        # Write unique-ID artifact and metadata without touching active pointer yet
        artifact_path = self.save_artifact(model_obj, metadata, update_active_pointer=False)
        metadata_path = self.models_dir / f"{metadata.model_id}_metadata.json"

        fc_path = self.models_dir / "latest_forecast.json"
        ev_path = self.models_dir / "latest_evaluation.json"
        ptr_path = self.models_dir / "active_model.json"

        backups: dict[Path, str | None] = {
            path: (path.read_text(encoding="utf-8") if path.exists() else None)
            for path in (fc_path, ev_path, ptr_path)
        }

        try:
            _atomic_write_text(fc_path, forecast_json)
            _atomic_write_text(ev_path, eval_json)
            if metadata.status == ModelStatus.RELEASED:
                ptr_payload = json.dumps(
                    {
                        "active_model_id": metadata.model_id,
                        "metadata_file": metadata_path.name,
                        "artifact_file": artifact_path.name,
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    },
                    indent=2,
                )
                _atomic_write_text(ptr_path, ptr_payload)
        except Exception:
            for path, old_content in backups.items():
                if old_content is None:
                    if path.exists():
                        path.unlink()
                else:
                    _atomic_write_text(path, old_content)
            raise

        return artifact_path

    def load_artifact(self, model_id: str) -> tuple[Any, ModelMetadata]:
        """Load model object with strict checksum verification against metadata."""
        if not isinstance(model_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", model_id):
            raise ValueError("Invalid model identifier")
        meta_path = self.models_dir / f"{model_id}_metadata.json"
        if not meta_path.exists():
            raise FileNotFoundError(f"Metadata file for model {model_id} not found at {meta_path}")

        meta_dict = json.loads(meta_path.read_text(encoding="utf-8"))
        metadata = ModelMetadata.model_validate(meta_dict)
        if metadata.model_id != model_id:
            raise ValueError("Model metadata identifier mismatch")

        artifact_path = self.models_dir / metadata.artifact_filename
        if artifact_path.resolve().parent != self.models_dir.resolve():
            raise ValueError("Artifact must be inside the model directory")
        if not artifact_path.exists():
            raise FileNotFoundError(f"Artifact binary {artifact_path} not found")

        current_checksum = self._compute_checksum(artifact_path)
        if current_checksum != metadata.artifact_checksum:
            raise ValueError(
                f"Artifact checksum mismatch for {model_id}! Expected {metadata.artifact_checksum}, "
                f"got {current_checksum}. Possible corruption or tampering."
            )

        model_obj = joblib.load(artifact_path)
        return model_obj, metadata

    def get_active_model(self) -> tuple[Any, ModelMetadata] | None:
        """Resolve currently active / champion model if available."""
        resolved = self.resolve_active_directory()
        if resolved != self.models_dir.resolve():
            return ModelArtifactManager(resolved).get_active_model()
        pointer_path = self.models_dir / "active_model.json"
        if not pointer_path.exists():
            return None

        data = json.loads(pointer_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not data.get("active_model_id"):
            raise ValueError("Invalid active model pointer")
        return self.load_artifact(data["active_model_id"])
