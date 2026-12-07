from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import re

from app.core.config import Settings
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.pipeline import run_medallion_pipeline
from app.modules.quality.service import (
    get_quality_overview,
    profile_dataset_columns,
)

_BANNED_COPY_RE = re.compile(
    r"Grounded\s*AI|Backend|FastAPI|Python|Node|Next\.js|\bSDK\b|\bGateway\b|\bmodel\b|"
    r"\bprompt\b|\bJSON\b|\bschema\b|\bendpoint\b|\broute\b|DuckDB|Parquet|\bBronze\b|"
    r"\bSilver\b|\bGold\b|Lakehouse|pipeline|manifest|lineage|\bKPI\b|\bSKU\b|\bAOV\b|"
    r"order_id|product_id|DEMO_SYNTHETIC_DATA|REAL_DATA|\bdemo\b|giả lập|dữ liệu mẫu|"
    r"\bsynthetic\b|\bmock\b|PostgreSQL|Argon2|\bHTTP\s*\d{3}\b|SOURCE_MISMATCH",
    re.IGNORECASE,
)


def test_column_profiling_preserves_outliers_and_same_batch_denominators(
    tmp_path: Path,
) -> None:
    # Batch 1: 34 normal rows (qty=2, price=50,000) + 1 extreme outlier row (qty=400, price=50,000)
    csv_v1 = tmp_path / "batch_v1.csv"
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
    start = date(2026, 9, 1)
    for i in range(34):
        d = (start + timedelta(days=i)).isoformat()
        lines.append(
            f"Q-ORD-{i + 1:03d},{d},P-01,Cà phê Hạt Rang,Đồ uống,2,50000,Tại quầy"
        )
    outlier_day = (start + timedelta(days=34)).isoformat()
    lines.append(
        f"Q-ORD-OUTLIER,{outlier_day},P-01,Cà phê Hạt Rang,Đồ uống,400,50000,Bán buôn"
    )
    csv_v1.write_text("\n".join(lines) + "\n", encoding="utf-8")

    settings = Settings(
        data_source_path=csv_v1,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        sales_default_namespace="quality_unit_ns",
        sales_default_classification="DEMO_SYNTHETIC_DATA",
    )
    res_v1 = run_medallion_pipeline(source_path=csv_v1, settings=settings)
    assert res_v1.status == "SUCCEEDED"
    assert res_v1.lineage is not None

    paths = PipelinePaths.from_settings(settings)
    active_manifest_bytes_v1 = paths.published_gold_manifest_path.read_bytes()

    prof = profile_dataset_columns(None, settings=settings, dataset_id="silver_valid_sales")
    assert prof.total_rows == 35
    assert prof.business_key_duplicate_rows == 0
    qty_col = next(c for c in prof.columns if c.column_name == "quantity")
    assert qty_col.non_null_count == 35
    assert qty_col.null_count == 0
    assert qty_col.outlier_count == 1
    assert qty_col.outliers_preserved is True
    assert sum(b.count for b in qty_col.buckets) == 35

    # Batch 2: 90% invalid rows (negative quantities) -> Quality Gate FAILS
    csv_bad = tmp_path / "batch_bad.csv"
    bad_lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
    bad_lines.append("BAD-OK-1,2026-10-10,P-01,Cà phê Hạt Rang,Đồ uống,2,50000,Tại quầy")
    for k in range(9):
        bad_lines.append(
            f"BAD-ERR-{k + 1},2026-10-11,P-01,Cà phê Hạt Rang,Đồ uống,-5,50000,Tại quầy"
        )
    csv_bad.write_text("\n".join(bad_lines) + "\n", encoding="utf-8")

    res_bad = run_medallion_pipeline(
        source_path=csv_bad,
        settings=settings,
        max_rejection_rate=0.2,
    )
    assert res_bad.status == "FAILED"
    assert res_bad.lineage is None

    # Active Gold manifest MUST remain byte-identical to v1, while Bronze + Silver rejected of Batch 2 exist
    assert paths.published_gold_manifest_path.read_bytes() == active_manifest_bytes_v1
    assert (paths.lakehouse_dir / res_bad.bronze.raw_file_relpath).is_file()
    assert (paths.lakehouse_dir / res_bad.silver.rejected_parquet_relpath).is_file()

    # Overview MUST keep Batch 1's exact same-batch denominator (35/35 = 100.0%, NOT mixed with Batch 2's 9 rejects!)
    overview = get_quality_overview(None, settings=settings)
    assert overview.same_batch_input_rows == 35
    assert overview.same_batch_valid_rows == 35
    assert overview.same_batch_rejected_rows == 0
    assert overview.same_batch_pass_rate_pct == 100.0
    assert overview.score.overall_score_pct == 100.0
    assert overview.score.denominator_scope == "MATCHED_ACTIVE_SNAPSHOT_BATCH"
    assert overview.halted_batch_alert is not None
    assert overview.halted_batch_alert.batch_id == res_bad.bronze.batch_id
    assert overview.halted_batch_alert.rejected_row_count == 9
    assert overview.halted_batch_alert.active_gold_preserved is True

    # Verify plain-Vietnamese UI copy has zero banned terms
    assert not _BANNED_COPY_RE.search(overview.score.formula_text)
    assert not _BANNED_COPY_RE.search(overview.freshness.sla_explanation)
    for dim in overview.score.dimensions:
        assert not _BANNED_COPY_RE.search(dim.display_name)
        assert not _BANNED_COPY_RE.search(dim.formula_label)
        assert not _BANNED_COPY_RE.search(dim.scope_note)
    for imp in overview.impact_dependencies:
        assert not _BANNED_COPY_RE.search(imp.consumer_name)
        assert not _BANNED_COPY_RE.search(imp.status_label)
        assert not _BANNED_COPY_RE.search(imp.impact_explanation)
    for col in prof.columns:
        assert not _BANNED_COPY_RE.search(col.display_name)
        assert not _BANNED_COPY_RE.search(col.friendly_type)
        for b in col.buckets:
            assert not _BANNED_COPY_RE.search(b.label)
