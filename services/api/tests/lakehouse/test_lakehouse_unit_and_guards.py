from __future__ import annotations

from datetime import date, timedelta
import json
from pathlib import Path
import re

import pytest

from app.core.config import Settings
from app.core.errors import AppServiceError, LakehouseIntegrityError, LakehouseValidationError
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.pipeline import run_medallion_pipeline
from app.data_pipeline.schemas import LineageRecord
from app.modules.lakehouse.dictionary import DATASET_DICTIONARY
from app.modules.auth.schemas import AuthUserPublic
from app.modules.lakehouse.router import _require_lakehouse_manage
from app.modules.lakehouse.service import (
    get_lakehouse_catalog,
    get_lakehouse_lineage,
    resolve_manifest_snapshot,
    validate_snapshot_ref,
)

_BANNED_COPY_RE = re.compile(
    r"Backend|FastAPI|Python|Node|Next\.js|\bSDK\b|\bGateway\b|\bmodel\b|\bprompt\b|"
    r"\bJSON\b|\bschema\b|\bendpoint\b|\broute\b|DuckDB|Parquet|\bBronze\b|\bSilver\b|"
    r"\bGold\b|Lakehouse|pipeline|manifest|lineage|\bKPI\b|\bSKU\b|\bAOV\b|"
    r"DEMO_SYNTHETIC_DATA|REAL_DATA|\bdemo\b|giả lập|dữ liệu mẫu|\bsynthetic\b|\bmock\b|"
    r"PostgreSQL|Argon2|\bHTTP\s*\d{3}\b",
    re.IGNORECASE,
)


@pytest.mark.parametrize(
    ("role", "scope", "error_code"),
    [
        ("admin", "ALL_LOCATIONS", None),
        ("manager", "ALL_LOCATIONS", None),
        ("manager", "SCOPED", "LOCATION_ACCESS_DENIED"),
        ("analyst", "ALL_LOCATIONS", "ROLE_PERMISSION_DENIED"),
        ("viewer", "ALL_LOCATIONS", "ROLE_PERMISSION_DENIED"),
        ("branch_manager", "SCOPED", "ROLE_PERMISSION_DENIED"),
        ("branch_staff", "SCOPED", "ROLE_PERMISSION_DENIED"),
    ],
)
def test_lakehouse_mutations_preserve_scope_denial_without_granting_permissions(
    role: str, scope: str, error_code: str | None,
) -> None:
    user = AuthUserPublic(
        id=1, username="lakehouse_guard", display_name="Lakehouse guard",
        is_admin=role == "admin", role=role, location_access_mode=scope,
        must_change_password=False,
    )
    original_permissions = user.permissions.copy()
    if error_code is None:
        assert _require_lakehouse_manage(user) is user
    else:
        assert "lakehouse:manage" not in user.permissions
        with pytest.raises(AppServiceError) as error:
            _require_lakehouse_manage(user)
        assert error.value.status_code == 403
        assert error.value.error_code == error_code
    assert user.permissions == original_permissions


def _write_sample_csv(target: Path, days: int = 35) -> None:
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
    start = date(2026, 10, 1)
    for i in range(days):
        d = (start + timedelta(days=i)).isoformat()
        lines.append(
            f"ORD-{i + 1:03d},{d},P-{(i % 3) + 1},Cà phê Phin {(i % 3) + 1},Đồ uống,2,50000,Tại quầy"
        )
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_snapshot_ref_blocks_traversal_and_dictionary_uses_plain_vietnamese() -> None:
    for unsafe in [
        "",
        "   ",
        "../published_gold_manifest",
        "..\\secret",
        "snap_123/../evil",
        "snap_abc\x00def",
        "/etc/passwd",
        "gold_20261124_bad",
        "DROP TABLE",
    ]:
        with pytest.raises(LakehouseValidationError):
            validate_snapshot_ref(unsafe)

    assert validate_snapshot_ref("snap_ace19adddebb442dca41") == "snap_ace19adddebb442dca41"
    assert (
        validate_snapshot_ref("gold_20261123T203819603477Z_43ea0e64")
        == "gold_20261123T203819603477Z_43ea0e64"
    )

    for ds in DATASET_DICTIONARY:
        for text_val in (
            ds.layer_label,
            ds.display_name,
            ds.business_description,
            ds.grain_description,
            ds.update_cadence_label,
        ):
            assert not _BANNED_COPY_RE.search(text_val), f"Banned term in {ds.dataset_id}: {text_val}"
        for col in ds.columns:
            for col_text in (
                col.display_name,
                col.friendly_type,
                col.description,
                col.transformation_rule,
            ):
                assert not _BANNED_COPY_RE.search(col_text), (
                    f"Banned term in {ds.dataset_id}.{col.column_name}: {col_text}"
                )


def test_catalog_search_schema_drift_and_manifest_checksum_namespace_guards(
    tmp_path: Path,
) -> None:
    csv_path = tmp_path / "sales.csv"
    _write_sample_csv(csv_path, days=35)
    settings = Settings(
        data_source_path=csv_path,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        sales_default_namespace="default_retail",
        sales_default_classification="DEMO_SYNTHETIC_DATA",
    )
    res = run_medallion_pipeline(source_path=csv_path, settings=settings)
    assert res.status == "SUCCEEDED"
    assert res.lineage is not None

    # Lightweight local architecture honesty check + semantic metric linkage
    catalog = get_lakehouse_catalog(None, settings=settings)
    assert catalog.architecture.architecture_mode == "LIGHTWEIGHT_LOCAL_LAKEHOUSE"
    assert catalog.architecture.iceberg_enabled is False
    assert catalog.architecture.distributed_catalog_enabled is False
    assert catalog.architecture.upgrade_target_code == "LAKE-72"
    assert catalog.architecture.metric_registry_version == "1.0.0"
    assert catalog.total_datasets == len(DATASET_DICTIONARY)

    gold_only = get_lakehouse_catalog(None, settings=settings, query="doanh thu", layer="GOLD")
    assert gold_only.matched_datasets >= 3
    daily_item = next(i for i in gold_only.items if i.dataset_id == "daily_revenue")
    assert daily_item.row_count == 35
    assert daily_item.schema_compatibility == "COMPATIBLE"
    assert any(m.metric_id == "gross_revenue" for m in daily_item.linked_metrics)

    lineage = get_lakehouse_lineage(settings=settings)
    assert lineage.is_active_snapshot is True
    assert len(lineage.nodes) == 6
    assert len(lineage.edges) == 5

    paths = PipelinePaths.from_settings(settings)
    manifest = LineageRecord.model_validate_json(
        paths.published_gold_manifest_path.read_text(encoding="utf-8")
    )

    # 1. Cross-namespace guard rejects foreign namespace
    foreign_manifest = manifest.model_copy(update={"source_namespace": "other_tenant_ns"})
    with pytest.raises(LakehouseIntegrityError) as ns_exc:
        resolve_manifest_snapshot(
            paths,
            foreign_manifest,
            expected_namespace="default_retail",
            verify_checksums=True,
        )
    assert ns_exc.value.error_code == "SNAPSHOT_NAMESPACE_MISMATCH"

    # 2. Path escape outside version_dir or lakehouse_dir rejected
    escaped_datasets = [
        ds.model_copy(update={"parquet_relpath": "../../sales.csv"})
        if ds.dataset_name == "daily_revenue"
        else ds
        for ds in manifest.datasets
    ]
    escaped_manifest = manifest.model_copy(update={"datasets": escaped_datasets})
    with pytest.raises(LakehouseIntegrityError):
        resolve_manifest_snapshot(
            paths,
            escaped_manifest,
            expected_namespace="default_retail",
            verify_checksums=True,
        )

    # 3. Tampered Parquet file byte rejected by SHA-256 checksum guard
    daily_art = next(ds for ds in manifest.datasets if ds.dataset_name == "daily_revenue")
    assert daily_art.parquet_relpath is not None
    daily_file = paths.lakehouse_dir / daily_art.parquet_relpath
    orig_bytes = daily_file.read_bytes()
    try:
        daily_file.write_bytes(orig_bytes[:-1] + bytes([orig_bytes[-1] ^ 0xFF]))
        with pytest.raises(LakehouseIntegrityError) as chk_exc:
            resolve_manifest_snapshot(
                paths,
                manifest,
                expected_namespace="default_retail",
                verify_checksums=True,
            )
        assert chk_exc.value.error_code == "SNAPSHOT_CHECKSUM_MISMATCH"
    finally:
        daily_file.write_bytes(orig_bytes)

    # 4. Schema drift surfaced in catalog when manifest schema_columns diverge
    drifted_json = json.loads(paths.published_gold_manifest_path.read_text(encoding="utf-8"))
    for ds in drifted_json["datasets"]:
        if ds["dataset_name"] == "daily_revenue":
            ds["schema_columns"] = ["date", "revenue", "unexpected_extra_col"]
    paths.published_gold_manifest_path.write_text(
        json.dumps(drifted_json),
        encoding="utf-8",
    )
    drifted_cat = get_lakehouse_catalog(None, settings=settings, layer="GOLD")
    drifted_daily = next(i for i in drifted_cat.items if i.dataset_id == "daily_revenue")
    assert drifted_daily.schema_compatibility == "SCHEMA_DRIFT_DETECTED"
    assert "order_count" in drifted_daily.missing_columns
    assert "unexpected_extra_col" in drifted_daily.extra_columns
