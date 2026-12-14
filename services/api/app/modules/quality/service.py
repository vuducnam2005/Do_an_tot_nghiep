from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import secrets
from typing import Any

import duckdb
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.ai.guardrails.validator import validate_provider_answer
from app.ai.providers.base import AiProvider
from app.ai.providers.gemini import GeminiProvider
from app.core.config import Settings
from app.core.errors import (
    LocationAccessDeniedError,
    QualityContractConflictError,
    QualityContractNotFoundError,
    QualitySuggestionNotFoundError,
    QualityValidationError,
)
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import resolve_safe_lakehouse_path
from app.data_pipeline.schemas import (
    BronzeBatchMetadata,
    DataQualityReport,
    LineageRecord,
    RejectedRecord,
    SilverTransformResult,
)
from app.ml import repository as forecast_repository
from app.modules.analytics.repository import probe_operational_db_status
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.jobs.models import JobSchedule
from app.modules.lakehouse.dictionary import DATASET_DICTIONARY, DatasetDictionaryEntry
from app.modules.lakehouse.service import ResolvedGoldSnapshot, resolve_manifest_snapshot
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.quality.models import (
    DataContractVersion,
    QualityFreshnessPolicy,
    QualitySuggestionDraft,
)
from app.modules.quality.schemas import (
    ColumnProfileItem,
    ContractComplianceStatus,
    CreateContractProposalRequest,
    DataContractVersionItem,
    DatasetContractEvaluationItem,
    DatasetProfileResponse,
    DistributionBucketItem,
    FreshnessMonitorSummary,
    FreshnessSlaStatus,
    GenerateQualitySuggestionsRequest,
    HaltedBatchAlert,
    ImpactDependencyItem,
    ProfileDatasetId,
    QualityDimensionScore,
    QualityOverviewResponse,
    QualityScoreSummary,
    QualitySuggestionItem,
    ReviewContractProposalRequest,
    ReviewQualitySuggestionRequest,
    UpdateFreshnessPolicyRequest,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sources.models import SourceSyncRun

_COL_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")
_PUBLIC_ID_RE = re.compile(r"^[a-z]{4}_[0-9a-f]{16,24}$")

_BANNED_UI_RE = re.compile(
    r"Grounded\s*AI|Backend|FastAPI|Python|Node|Next\.js|\bSDK\b|\bGateway\b|\bmodel\b|"
    r"\bprompt\b|\bJSON\b|\bschema\b|\bendpoint\b|\broute\b|DuckDB|Parquet|\bBronze\b|"
    r"\bSilver\b|\bGold\b|Lakehouse|pipeline|manifest|lineage|\bKPI\b|\bSKU\b|\bAOV\b|"
    r"order_id|product_id|DEMO_SYNTHETIC_DATA|REAL_DATA|\bdemo\b|giả lập|dữ liệu mẫu|"
    r"\bsynthetic\b|\bmock\b|PostgreSQL|Argon2|\bHTTP\s*\d{3}\b|SOURCE_MISMATCH",
    re.IGNORECASE,
)

GOVERNED_PROFILE_DATASETS: tuple[ProfileDatasetId, ...] = (
    "silver_valid_sales",
    "daily_revenue",
    "product_performance",
    "category_performance",
    "sales_summary",
)

_IDENTIFIER_OR_INTERNAL_COLS = frozenset(
    {
        "transaction_id",
        "order_id",
        "product_id",
        "bronze_batch_id",
        "silver_run_id",
        "gold_run_id",
        "data_classification",
        "source_row_number",
    }
)

_DATASET_DICT_BY_ID: dict[str, DatasetDictionaryEntry] = {
    entry.dataset_id: entry for entry in DATASET_DICTIONARY
}

_DEFAULT_BUSINESS_RULES: dict[str, list[str]] = {
    "silver_valid_sales": [
        "Số lượng bán phải là số nguyên lớn hơn 0; số âm được tách sang vùng cách ly.",
        "Đơn giá bán không âm; đơn giá bằng 0 được gắn cảnh báo khuyến mãi.",
        "Không cho phép trùng cặp Mã đơn hàng và Mã mặt hàng trong cùng một đơn.",
        "Các giá trị lớn bất thường được đánh dấu thống kê, tuyệt đối không tự động xóa.",
    ],
    "daily_revenue": [
        "Mỗi ngày kinh doanh xuất hiện tối đa 1 dòng tổng hợp duy nhất.",
        "Tổng doanh thu ngày phải khớp chính xác với bảng tổng hợp toàn kỳ.",
    ],
    "product_performance": [
        "Mỗi mặt hàng có 1 dòng tổng hợp duy nhất theo mã mặt hàng.",
        "Tổng doanh thu các mặt hàng khớp chính xác với tổng doanh thu ngày.",
    ],
    "category_performance": [
        "Tỷ trọng đóng góp doanh thu các nhóm hàng cộng lại xấp xỉ 100%.",
        "Tổng sản lượng và doanh thu theo nhóm hàng khớp với tổng toàn kỳ.",
    ],
    "sales_summary": [
        "Chứa đúng 1 dòng mốc đối chiếu tổng doanh thu, tổng đơn duy nhất và tổng sản lượng.",
    ],
}

_COLUMN_FALLBACK_LABELS: dict[str, str] = {
    "transaction_id": "Mã dòng giao dịch",
    "order_id": "Mã đơn hàng",
    "order_date": "Ngày giao dịch",
    "product_id": "Mã mặt hàng",
    "product_name": "Tên mặt hàng",
    "category": "Nhóm ngành hàng",
    "channel": "Kênh bán hàng",
    "currency": "Đơn vị tiền tệ",
    "quantity": "Số lượng bán",
    "unit_price": "Đơn giá bán",
    "line_revenue": "Thành tiền dòng",
    "bronze_batch_id": "Mã đợt tiếp nhận gốc",
    "data_classification": "Phân loại nguồn dữ liệu",
    "source_row_number": "Số thứ tự dòng gốc",
    "date": "Ngày kinh doanh",
    "revenue": "Doanh thu trong ngày",
    "order_count": "Số đơn hàng",
    "quantity_sold": "Sản lượng bán",
    "total_revenue": "Tổng doanh thu",
    "total_orders": "Tổng số đơn hàng",
    "total_quantity_sold": "Tổng sản lượng bán",
    "total_valid_records": "Tổng dòng hợp lệ",
    "average_order_value": "Giá trị đơn trung bình",
    "product_count": "Số mặt hàng",
    "revenue_share_pct": "Tỷ trọng doanh thu (%)",
    "location_id": "Mã chi nhánh",
    "location_code": "Mã hiệu chi nhánh",
    "location_name": "Tên chi nhánh",
    "unit_cost": "Giá vốn đơn vị",
    "line_cogs": "Giá vốn dòng hàng",
    "line_gross_profit": "Lợi nhuận gộp dòng",
    "cost_basis_source": "Nguồn căn cứ giá vốn",
    "total_cogs": "Tổng giá vốn",
    "total_gross_profit": "Tổng lợi nhuận gộp",
    "cost_covered_revenue": "Doanh thu có giá vốn",
    "cost_coverage_pct": "Độ phủ giá vốn (%)",
}

_DEFAULT_ALLOWED_EXTRA_COLUMNS: dict[str, tuple[str, ...]] = {
    "silver_valid_sales": (
        "location_id",
        "location_code",
        "location_name",
        "unit_cost",
        "line_cogs",
        "line_gross_profit",
        "cost_basis_source",
    ),
    "daily_revenue": (
        "total_cogs",
        "total_gross_profit",
        "cost_covered_revenue",
        "cost_coverage_pct",
    ),
    "product_performance": (
        "total_cogs",
        "total_gross_profit",
        "cost_covered_revenue",
        "cost_coverage_pct",
    ),
    "category_performance": (
        "total_cogs",
        "total_gross_profit",
        "cost_covered_revenue",
        "cost_coverage_pct",
    ),
    "sales_summary": (
        "total_cogs",
        "total_gross_profit",
        "cost_covered_revenue",
        "cost_coverage_pct",
    ),
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _quote_ident(col: str) -> str:
    if not _COL_IDENT_RE.fullmatch(col):
        raise QualityValidationError("Tên trường dữ liệu không hợp lệ.")
    return '"' + col + '"'


def _advisory_lock_key(namespace: str) -> int:
    import hashlib

    digest = hashlib.sha256(f"quality_gov:{namespace}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=True)


def _require_all_locations_scope(
    session: Session,
    *,
    current_user: AuthUserPublic,
    source_namespace: str,
) -> None:
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Quản trị hợp đồng cấu trúc và ngưỡng độ mới yêu cầu quyền phạm vi toàn hệ thống."
        )


def _column_label(dataset_id: str, col_name: str) -> str:
    ds_entry = _DATASET_DICT_BY_ID.get(dataset_id)
    if ds_entry is not None:
        for c in ds_entry.columns:
            if c.column_name == col_name:
                return c.display_name
    if col_name in _COLUMN_FALLBACK_LABELS:
        return _COLUMN_FALLBACK_LABELS[col_name]
    cleaned = col_name.replace("_", " ").strip()
    return f"Trường mở rộng ({cleaned})"


def _column_friendly_type(dataset_id: str, col_name: str, duck_type: str) -> str:
    ds_entry = _DATASET_DICT_BY_ID.get(dataset_id)
    if ds_entry is not None:
        for c in ds_entry.columns:
            if c.column_name == col_name:
                return c.friendly_type
    upper = duck_type.upper()
    if any(k in upper for k in ("INT", "BIGINT", "HUGEINT")):
        return "Số nguyên"
    if any(k in upper for k in ("DECIMAL", "DOUBLE", "FLOAT", "NUMERIC")):
        return "Số thập phân"
    if "DATE" in upper or "TIME" in upper:
        return "Ngày thời gian"
    return "Chuỗi ký tự"


def _is_numeric_duck_type(duck_type: str) -> bool:
    upper = duck_type.upper()
    return any(
        k in upper
        for k in ("INT", "BIGINT", "SMALLINT", "TINYINT", "HUGEINT", "DECIMAL", "DOUBLE", "FLOAT", "NUMERIC")
    )


def _format_num_vi(val: float | int | None) -> str | None:
    if val is None:
        return None
    if isinstance(val, int) or float(val).is_integer():
        return f"{int(round(float(val))):,}".replace(",", ".")
    return f"{float(val):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _load_bronze_batches(paths: PipelinePaths) -> list[BronzeBatchMetadata]:
    if not paths.bronze_index_path.is_file():
        return []
    try:
        raw = json.loads(paths.bronze_index_path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        return [BronzeBatchMetadata.model_validate(item) for item in raw]
    except Exception:
        return []


def _load_quality_report_file(path: Path) -> DataQualityReport | None:
    if not path.is_file():
        return None
    try:
        return DataQualityReport.model_validate_json(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _load_rejected_preview(parquet_path: Path | None, limit: int = 20) -> list[RejectedRecord]:
    if parquet_path is None or not parquet_path.is_file():
        return []
    conn = duckdb.connect(":memory:")
    try:
        rows = conn.execute(
            f"""
            SELECT
                row_number,
                error_code,
                error_reason,
                raw_order_id,
                raw_product_id,
                raw_payload_json
            FROM read_parquet({_sql_literal(parquet_path.as_posix())})
            ORDER BY row_number ASC
            LIMIT ?
            """,
            [limit],
        ).fetchall()
        return [
            RejectedRecord(
                row_number=int(r[0]),
                error_code=str(r[1]),
                error_reason=str(r[2]),
                raw_order_id=str(r[3]) if r[3] is not None else None,
                raw_product_id=str(r[4]) if r[4] is not None else None,
                raw_payload_json=str(r[5] or "{}"),
            )
            for r in rows
        ]
    except Exception:
        return []
    finally:
        conn.close()


def _resolve_active_snapshot_safe(
    paths: PipelinePaths,
    *,
    source_namespace: str,
) -> tuple[LineageRecord | None, ResolvedGoldSnapshot | None]:
    if not paths.published_gold_manifest_path.is_file():
        return None, None
    try:
        manifest = LineageRecord.model_validate_json(
            paths.published_gold_manifest_path.read_text(encoding="utf-8")
        )
        m_ns = (manifest.source_namespace or "").strip()
        if m_ns and m_ns != source_namespace:
            return None, None
        eff_expected = m_ns if m_ns else "default_retail"
        resolved = resolve_manifest_snapshot(
            paths,
            manifest,
            expected_namespace=eff_expected,
            verify_checksums=False,
            verify_invariants=False,
        )
        return manifest, resolved
    except Exception:
        return None, None


def _resolve_matching_and_halted_reports(
    paths: PipelinePaths,
    active_manifest: LineageRecord | None,
) -> tuple[DataQualityReport | None, HaltedBatchAlert | None]:
    latest_qr = _load_quality_report_file(paths.latest_quality_report_path)
    if active_manifest is None:
        return latest_qr, None

    matched_qr: DataQualityReport | None = None
    batch_qr_path = paths.quality_dir / f"{active_manifest.bronze_batch_id}_quality_report.json"
    cand_batch_qr = _load_quality_report_file(batch_qr_path)
    if cand_batch_qr is not None:
        matched_qr = cand_batch_qr
    elif latest_qr is not None and (
        latest_qr.silver_run_id == active_manifest.silver_run_id
        or latest_qr.batch_id == active_manifest.bronze_batch_id
    ):
        matched_qr = latest_qr

    halted_alert: HaltedBatchAlert | None = None
    if (
        latest_qr is not None
        and latest_qr.batch_id != active_manifest.bronze_batch_id
        and not latest_qr.quality_gate_passed
    ):
        halted_alert = HaltedBatchAlert(
            batch_id=latest_qr.batch_id,
            silver_run_id=latest_qr.silver_run_id,
            checked_at=latest_qr.checked_at,
            input_row_count=latest_qr.input_row_count,
            valid_row_count=latest_qr.valid_row_count,
            rejected_row_count=latest_qr.rejected_row_count,
            rejection_rate_pct=round(latest_qr.rejection_rate * 100.0, 2),
            failure_reason=(
                "Đợt dữ liệu mới nhất bị chặn tại cổng kiểm định hoặc hợp đồng cấu trúc; "
                "phiên chụp phân tích đang hoạt động vẫn được giữ nguyên an toàn."
            ),
            active_gold_preserved=True,
        )

    return matched_qr, halted_alert


def _dataset_parquet_from_snapshot(
    snapshot: ResolvedGoldSnapshot | None,
    dataset_id: ProfileDatasetId,
) -> Path | None:
    if snapshot is None:
        return None
    if dataset_id == "silver_valid_sales":
        return snapshot.silver_valid_parquet
    if dataset_id == "daily_revenue":
        return snapshot.daily_parquet
    if dataset_id == "product_performance":
        return snapshot.product_parquet
    if dataset_id == "category_performance":
        return snapshot.category_parquet
    if dataset_id == "sales_summary":
        return snapshot.summary_parquet
    return None


def _default_contract_item(
    *,
    source_namespace: str,
    dataset_id: ProfileDatasetId,
) -> DataContractVersionItem:
    ds_entry = _DATASET_DICT_BY_ID[dataset_id]
    req_cols = [c.column_name for c in ds_entry.columns]
    extra_cols = list(_DEFAULT_ALLOWED_EXTRA_COLUMNS.get(dataset_id, ()))
    return DataContractVersionItem(
        contract_id=f"dcon_default_{dataset_id}",
        source_namespace=source_namespace,
        dataset_id=dataset_id,
        dataset_display_name=ds_entry.display_name,
        version_number=1,
        status="ACTIVE",
        required_columns=req_cols,
        required_column_labels=[_column_label(dataset_id, c) for c in req_cols],
        allowed_extra_columns=extra_cols,
        allowed_extra_column_labels=[_column_label(dataset_id, c) for c in extra_cols],
        business_rules=list(_DEFAULT_BUSINESS_RULES.get(dataset_id, ())),
        max_rejection_rate_pct=50.0,
        max_null_rate_pct=5.0,
        change_summary="Hợp đồng cấu trúc chuẩn ban đầu (v1)",
        proposed_by_username="Hệ thống",
        reviewed_by_username="Hệ thống",
        review_note="Khởi tạo mặc định theo từ điển chuẩn",
        created_at=datetime(2026, 11, 24, 0, 0, tzinfo=timezone.utc),
        reviewed_at=datetime(2026, 11, 24, 0, 0, tzinfo=timezone.utc),
    )


def _contract_row_to_item(
    row: DataContractVersion,
    *,
    user_map: dict[int, str],
) -> DataContractVersionItem:
    ds_id: ProfileDatasetId = row.dataset_id  # type: ignore[assignment]
    ds_entry = _DATASET_DICT_BY_ID.get(row.dataset_id)
    req_cols = [str(x) for x in json.loads(row.required_columns_json or "[]")]
    extra_cols = [str(x) for x in json.loads(row.allowed_extra_columns_json or "[]")]
    rules = [str(x) for x in json.loads(row.business_rules_json or "[]")]
    if not rules:
        rules = list(_DEFAULT_BUSINESS_RULES.get(row.dataset_id, ()))
    return DataContractVersionItem(
        contract_id=row.public_id,
        source_namespace=row.source_namespace,
        dataset_id=ds_id,
        dataset_display_name=ds_entry.display_name if ds_entry else row.dataset_id,
        version_number=int(row.version_number),
        status=row.status,  # type: ignore[arg-type]
        required_columns=req_cols,
        required_column_labels=[_column_label(row.dataset_id, c) for c in req_cols],
        allowed_extra_columns=extra_cols,
        allowed_extra_column_labels=[_column_label(row.dataset_id, c) for c in extra_cols],
        business_rules=rules,
        max_rejection_rate_pct=round(float(row.max_rejection_rate) * 100.0, 2),
        max_null_rate_pct=round(float(row.max_null_rate) * 100.0, 2),
        change_summary=row.change_summary,
        proposed_by_username=(
            user_map.get(row.proposed_by_user_id) if row.proposed_by_user_id else None
        ),
        reviewed_by_username=(
            user_map.get(row.reviewed_by_user_id) if row.reviewed_by_user_id else None
        ),
        review_note=row.review_note,
        created_at=row.created_at,
        reviewed_at=row.reviewed_at,
    )


def _load_contracts_readonly(
    session: Session | None,
    *,
    source_namespace: str,
) -> tuple[dict[ProfileDatasetId, DataContractVersionItem], list[DataContractVersionItem], dict[ProfileDatasetId, int]]:
    active_by_ds: dict[ProfileDatasetId, DataContractVersionItem] = {
        ds_id: _default_contract_item(source_namespace=source_namespace, dataset_id=ds_id)
        for ds_id in GOVERNED_PROFILE_DATASETS
    }
    pending_counts: dict[ProfileDatasetId, int] = {ds_id: 0 for ds_id in GOVERNED_PROFILE_DATASETS}
    history: list[DataContractVersionItem] = []

    if session is None:
        return active_by_ds, list(active_by_ds.values()), pending_counts

    rows = session.scalars(
        select(DataContractVersion)
        .where(DataContractVersion.source_namespace == source_namespace)
        .order_by(DataContractVersion.created_at.desc(), DataContractVersion.id.desc())
    ).all()
    if not rows:
        return active_by_ds, list(active_by_ds.values()), pending_counts

    user_ids = {
        uid
        for r in rows
        for uid in (r.proposed_by_user_id, r.reviewed_by_user_id)
        if uid is not None
    }
    user_map: dict[int, str] = {}
    if user_ids:
        for uid, uname in session.execute(
            select(AuthUser.id, AuthUser.username).where(AuthUser.id.in_(user_ids))
        ).all():
            user_map[int(uid)] = str(uname)

    seen_ds_in_history: set[str] = set()
    for r in rows:
        if r.dataset_id not in _DATASET_DICT_BY_ID:
            continue
        item = _contract_row_to_item(r, user_map=user_map)
        history.append(item)
        seen_ds_in_history.add(r.dataset_id)
        ds_key: ProfileDatasetId = r.dataset_id  # type: ignore[assignment]
        if r.status == "ACTIVE" and ds_key in active_by_ds:
            active_by_ds[ds_key] = item
        elif r.status == "PROPOSED" and ds_key in pending_counts:
            pending_counts[ds_key] += 1

    for ds_id in GOVERNED_PROFILE_DATASETS:
        if ds_id not in seen_ds_in_history:
            history.append(active_by_ds[ds_id])

    return active_by_ds, history, pending_counts


def _inspect_parquet_schema_and_null_rate(
    parquet_path: Path | None,
    required_cols: list[str],
) -> tuple[list[str] | None, int | None, float | None, int, int]:
    """Return (actual_cols, row_count, max_null_rate_pct, non_null_req_cells, total_req_cells)."""
    if parquet_path is None or not parquet_path.is_file():
        return None, None, None, 0, 0
    conn = duckdb.connect(":memory:")
    try:
        p_lit = f"{_sql_literal(parquet_path.as_posix())}, hive_partitioning=false"
        desc_rows = conn.execute(f"DESCRIBE SELECT * FROM read_parquet({p_lit})").fetchall()
        actual_cols = [str(r[0]) for r in desc_rows]
        actual_set = set(actual_cols)
        present_req = [c for c in required_cols if c in actual_set and _COL_IDENT_RE.fullmatch(c)]

        cnt_row = conn.execute(f"SELECT COUNT(*) FROM read_parquet({p_lit})").fetchone()
        row_count = int(cnt_row[0]) if cnt_row else 0
        if row_count == 0 or not present_req:
            return actual_cols, row_count, 0.0, 0, row_count * len(required_cols)

        exprs = ", ".join(f"COUNT({_quote_ident(c)})" for c in present_req)
        counts_row = conn.execute(f"SELECT {exprs} FROM read_parquet({p_lit})").fetchone()
        assert counts_row is not None

        non_null_sum = 0
        max_null_pct = 0.0
        for idx, _ in enumerate(present_req):
            nn = int(counts_row[idx])
            non_null_sum += nn
            null_pct = (row_count - nn) * 100.0 / row_count
            if null_pct > max_null_pct:
                max_null_pct = null_pct

        missing_req_cnt = len([c for c in required_cols if c not in actual_set])
        if missing_req_cnt > 0:
            max_null_pct = 100.0

        total_req_cells = row_count * len(required_cols)
        return actual_cols, row_count, round(max_null_pct, 2), non_null_sum, total_req_cells
    except Exception:
        return None, None, None, 0, 0
    finally:
        conn.close()


def _evaluate_contracts_and_completeness(
    *,
    active_contracts: dict[ProfileDatasetId, DataContractVersionItem],
    pending_counts: dict[ProfileDatasetId, int],
    active_snapshot: ResolvedGoldSnapshot | None,
    matched_qr: DataQualityReport | None,
) -> tuple[list[DatasetContractEvaluationItem], int, int]:
    evals: list[DatasetContractEvaluationItem] = []
    total_non_null_cells = 0
    total_req_cells = 0

    for ds_id in GOVERNED_PROFILE_DATASETS:
        contract = active_contracts[ds_id]
        p_path = _dataset_parquet_from_snapshot(active_snapshot, ds_id)
        actual_cols, row_cnt, max_null_pct, nn_cells, req_cells = _inspect_parquet_schema_and_null_rate(
            p_path,
            contract.required_columns,
        )
        if actual_cols is None:
            evals.append(
                DatasetContractEvaluationItem(
                    dataset_id=ds_id,
                    dataset_display_name=contract.dataset_display_name,
                    active_contract=contract,
                    compliance_status="NOT_MATERIALIZED",
                    pending_proposals_count=pending_counts.get(ds_id, 0),
                )
            )
            continue

        total_non_null_cells += nn_cells
        total_req_cells += req_cells

        actual_set = set(actual_cols)
        req_set = set(contract.required_columns)
        allowed_set = (
            req_set
            | set(contract.allowed_extra_columns)
            | set(_DEFAULT_ALLOWED_EXTRA_COLUMNS.get(ds_id, ()))
        )

        missing_req = [c for c in contract.required_columns if c not in actual_set]
        unapproved_extra = [c for c in actual_cols if c not in allowed_set]

        obs_rej_pct: float | None = None
        if ds_id == "silver_valid_sales" and matched_qr is not None:
            obs_rej_pct = round(matched_qr.rejection_rate * 100.0, 2)

        status: ContractComplianceStatus = "COMPLIANT"
        if missing_req or unapproved_extra:
            status = "DRIFT_DETECTED"
        elif (
            obs_rej_pct is not None and obs_rej_pct > contract.max_rejection_rate_pct
        ) or (
            max_null_pct is not None and max_null_pct > contract.max_null_rate_pct
        ):
            status = "THRESHOLD_BREACHED"

        evals.append(
            DatasetContractEvaluationItem(
                dataset_id=ds_id,
                dataset_display_name=contract.dataset_display_name,
                active_contract=contract,
                compliance_status=status,
                actual_row_count=row_cnt,
                missing_required_columns=missing_req,
                unapproved_extra_columns=unapproved_extra,
                observed_rejection_rate_pct=obs_rej_pct,
                observed_max_null_rate_pct=max_null_pct,
                pending_proposals_count=pending_counts.get(ds_id, 0),
            )
        )

    return evals, total_non_null_cells, total_req_cells


def _compute_distinct_business_keys(
    active_snapshot: ResolvedGoldSnapshot | None,
) -> tuple[int, int]:
    """Return (distinct_keys, total_rows) from the single active snapshot."""
    if active_snapshot is None:
        return 0, 0
    conn = duckdb.connect(":memory:")
    try:
        if active_snapshot.silver_valid_parquet and active_snapshot.silver_valid_parquet.is_file():
            s_lit = _sql_literal(active_snapshot.silver_valid_parquet.as_posix())
            row = conn.execute(
                f"""
                SELECT
                    COUNT(DISTINCT (CAST(order_id AS VARCHAR) || '|' || CAST(product_id AS VARCHAR))),
                    COUNT(*)
                FROM read_parquet({s_lit})
                """
            ).fetchone()
            if row:
                return int(row[0]), int(row[1])

        d_lit = _sql_literal(active_snapshot.daily_parquet.as_posix())
        row = conn.execute(
            f"SELECT COUNT(DISTINCT date), COUNT(*) FROM read_parquet({d_lit})"
        ).fetchone()
        if row:
            return int(row[0]), int(row[1])
        return 0, 0
    except Exception:
        return 0, 0
    finally:
        conn.close()


def _build_quality_score_summary(
    *,
    active_manifest: LineageRecord | None,
    active_snapshot: ResolvedGoldSnapshot | None,
    matched_qr: DataQualityReport | None,
    contract_evals: list[DatasetContractEvaluationItem],
    non_null_cells: int,
    total_req_cells: int,
) -> QualityScoreSummary:
    formula_text = (
        "0,35 × Hợp lệ dòng + 0,25 × Đầy đủ trường bắt buộc + "
        "0,20 × Không trùng khóa + 0,20 × Tuân thủ hợp đồng (trên cùng một phiên dữ liệu)"
    )

    if active_manifest is None and matched_qr is None:
        return QualityScoreSummary(
            status="INSUFFICIENT_DATA",
            overall_score_pct=None,
            formula_text=formula_text,
            denominator_scope="NO_DATA",
            dimensions=[],
        )

    # 1. Validity dimension (strictly same batch / snapshot)
    val_num = 0
    val_den = 0
    val_pct: float | None = None
    denom_scope: Any = "MATCHED_ACTIVE_SNAPSHOT_BATCH"

    if matched_qr is not None:
        val_num = int(matched_qr.valid_row_count)
        val_den = int(matched_qr.input_row_count)
        val_pct = round(val_num * 100.0 / val_den, 2) if val_den > 0 else None
        if active_manifest is None:
            denom_scope = "LATEST_UNPUBLISHED_BATCH"
    elif active_snapshot is not None and active_snapshot.summary_parquet.is_file():
        denom_scope = "ACTIVE_GOLD_PARQUET_ONLY"
        conn = duckdb.connect(":memory:")
        try:
            r = conn.execute(
                f"SELECT total_valid_records FROM read_parquet({_sql_literal(active_snapshot.summary_parquet.as_posix())}) LIMIT 1"
            ).fetchone()
            if r is not None:
                val_num = int(r[0])
                val_den = int(r[0])
                val_pct = 100.0 if val_den > 0 else None
        finally:
            conn.close()

    # 2. Completeness dimension
    comp_pct = (
        round(non_null_cells * 100.0 / total_req_cells, 2)
        if total_req_cells > 0
        else None
    )

    # 3. Uniqueness dimension
    distinct_keys, key_rows = _compute_distinct_business_keys(active_snapshot)
    dup_rejects = 0
    if matched_qr is not None:
        dup_rejects = int(matched_qr.error_breakdown.get("DUPLICATE_ORDER_PRODUCT", 0)) + int(
            matched_qr.error_breakdown.get("DUPLICATE_LINE", 0)
        )
    uniq_den = key_rows + dup_rejects
    uniq_pct = round(distinct_keys * 100.0 / uniq_den, 2) if uniq_den > 0 else None

    # 4. Contract compliance dimension
    materialized_evals = [
        ev for ev in contract_evals if ev.compliance_status != "NOT_MATERIALIZED"
    ]
    compliant_cnt = sum(
        1 for ev in materialized_evals if ev.compliance_status == "COMPLIANT"
    )
    mat_cnt = len(materialized_evals)
    cont_pct = round(compliant_cnt * 100.0 / mat_cnt, 2) if mat_cnt > 0 else None

    dimensions = [
        QualityDimensionScore(
            dimension_id="validity",
            display_name="Độ hợp lệ dòng dữ liệu",
            weight=0.35,
            numerator=val_num,
            denominator=val_den,
            score_pct=val_pct,
            formula_label="Dòng hợp lệ ÷ Tổng dòng đầu vào của cùng đợt xử lý",
            scope_note=(
                "Đối chiếu trực tiếp trên báo cáo kiểm định của đúng phiên chụp đang hoạt động."
                if denom_scope == "MATCHED_ACTIVE_SNAPSHOT_BATCH"
                else "Tính trên tập bản ghi hợp lệ đã xuất bản của phiên chụp hiện hành."
            ),
        ),
        QualityDimensionScore(
            dimension_id="completeness",
            display_name="Độ đầy đủ trường bắt buộc",
            weight=0.25,
            numerator=non_null_cells,
            denominator=total_req_cells,
            score_pct=comp_pct,
            formula_label="Ô có giá trị hợp lệ ÷ Tổng ô thuộc các trường bắt buộc",
            scope_note="Đo trực tiếp trên toàn bộ bảng đã xuất bản thuộc cùng phiên chụp.",
        ),
        QualityDimensionScore(
            dimension_id="uniqueness",
            display_name="Không trùng khóa nghiệp vụ",
            weight=0.20,
            numerator=distinct_keys,
            denominator=uniq_den,
            score_pct=uniq_pct,
            formula_label="Khóa giao dịch duy nhất ÷ (Tổng dòng hợp lệ + dòng bị loại do trùng khóa)",
            scope_note="Đảm bảo không nhân đôi doanh thu từ dòng mặt hàng lặp trong cùng đơn.",
        ),
        QualityDimensionScore(
            dimension_id="contract_compliance",
            display_name="Tuân thủ hợp đồng cấu trúc",
            weight=0.20,
            numerator=compliant_cnt,
            denominator=mat_cnt,
            score_pct=cont_pct,
            formula_label="Bảng đạt chuẩn hợp đồng ÷ Tổng bảng đã xuất bản",
            scope_note="Kiểm tra đủ trường bắt buộc, không phát sinh cột lạ chưa duyệt và đạt ngưỡng tỷ lệ.",
        ),
    ]

    weighted_sum = 0.0
    weight_total = 0.0
    for dim in dimensions:
        if dim.score_pct is not None:
            weighted_sum += dim.weight * dim.score_pct
            weight_total += dim.weight

    overall = round(weighted_sum / weight_total, 2) if weight_total > 0 else None
    return QualityScoreSummary(
        status="COMPUTED" if overall is not None else "INSUFFICIENT_DATA",
        overall_score_pct=overall,
        formula_text=formula_text,
        denominator_scope=denom_scope,
        evaluated_snapshot_id=(
            active_manifest.snapshot_id or active_manifest.gold_run_id
            if active_manifest
            else None
        ),
        evaluated_snapshot_version=(
            active_manifest.snapshot_version if active_manifest else None
        ),
        evaluated_batch_id=(
            matched_qr.batch_id
            if matched_qr
            else (active_manifest.bronze_batch_id if active_manifest else None)
        ),
        evaluated_silver_run_id=(
            matched_qr.silver_run_id
            if matched_qr
            else (active_manifest.silver_run_id if active_manifest else None)
        ),
        dimensions=dimensions,
    )


def _build_freshness_summary(
    session: Session | None,
    *,
    source_namespace: str,
    active_manifest: LineageRecord | None,
    matched_qr: DataQualityReport | None,
) -> FreshnessMonitorSummary:
    now = _utc_now()
    policy_id = "qfsl_default"
    warn_h = 48
    crit_h = 168
    notes: str | None = None
    last_sync_at: datetime | None = None
    sched_min: int | None = None

    if session is not None:
        pol = session.scalar(
            select(QualityFreshnessPolicy).where(
                QualityFreshnessPolicy.source_namespace == source_namespace
            )
        )
        if pol is not None:
            policy_id = pol.public_id
            warn_h = int(pol.freshness_warn_hours)
            crit_h = int(pol.freshness_critical_hours)
            notes = pol.notes

        latest_run = session.scalar(
            select(SourceSyncRun)
            .where(
                SourceSyncRun.source_namespace == source_namespace,
                SourceSyncRun.status == "SUCCEEDED",
            )
            .order_by(SourceSyncRun.finished_at.desc())
            .limit(1)
        )
        if latest_run is not None:
            last_sync_at = latest_run.finished_at or latest_run.started_at

        sched = session.scalar(
            select(JobSchedule)
            .where(
                JobSchedule.source_namespace == source_namespace,
                JobSchedule.job_type == "SOURCE_SYNC",
                JobSchedule.is_enabled.is_(True),
            )
            .order_by(JobSchedule.interval_minutes.asc())
            .limit(1)
        )
        if sched is not None:
            sched_min = int(sched.interval_minutes)

    pub_at = _ensure_utc(active_manifest.published_at) if active_manifest else None
    chk_at = _ensure_utc(matched_qr.checked_at) if matched_qr else None
    age_h: float | None = None
    sla_status: FreshnessSlaStatus = "NO_SNAPSHOT"
    explanation = "Chưa có phiên chụp phân tích được xuất bản để đo thời gian trễ cập nhật."

    if pub_at is not None:
        age_h = max(0.0, round((now - pub_at).total_seconds() / 3600.0, 2))
        if age_h <= warn_h:
            sla_status = "WITHIN_SLA"
            explanation = (
                f"Phiên chụp được xuất bản cách đây {age_h:.1f} giờ, nằm trong ngưỡng chuẩn (≤ {warn_h} giờ)."
            )
        elif age_h <= crit_h:
            sla_status = "WARNING"
            explanation = (
                f"Phiên chụp đã xuất bản cách đây {age_h:.1f} giờ, vượt ngưỡng nhắc nhở ({warn_h} giờ) "
                f"nhưng chưa vượt ngưỡng quá hạn ({crit_h} giờ)."
            )
        else:
            sla_status = "BREACHED"
            explanation = (
                f"Phiên chụp xuất bản cách đây {age_h:.1f} giờ, đã vượt ngưỡng độ mới tối đa ({crit_h} giờ); "
                "cần đồng bộ hoặc nhập đợt bán hàng mới."
            )

    return FreshnessMonitorSummary(
        policy_id=policy_id,
        source_namespace=source_namespace,
        freshness_warn_hours=warn_h,
        freshness_critical_hours=crit_h,
        notes=notes,
        evaluated_at=now,
        snapshot_published_at=pub_at,
        snapshot_age_hours=age_h,
        quality_checked_at=chk_at,
        latest_business_date=active_manifest.period_end if active_manifest else None,
        last_source_sync_at=last_sync_at,
        sync_schedule_interval_minutes=sched_min,
        sla_status=sla_status,
        sla_explanation=explanation,
    )


def _build_impact_dependencies(
    *,
    settings: Settings,
    active_manifest: LineageRecord | None,
    freshness: FreshnessMonitorSummary,
    contract_evals: list[DatasetContractEvaluationItem],
) -> list[ImpactDependencyItem]:
    has_drift = any(
        ev.compliance_status in ("DRIFT_DETECTED", "THRESHOLD_BREACHED")
        for ev in contract_evals
    )
    no_snap = active_manifest is None
    fresh_degraded = freshness.sla_status in ("WARNING", "BREACHED")

    base_status: Any = "READY"
    base_label = "Sẵn sàng khai thác"
    base_exp = "Đang đọc từ phiên chụp hợp lệ và tuân thủ hợp đồng cấu trúc."
    if no_snap or has_drift:
        base_status = "BLOCKED_GATE_OR_CONTRACT"
        base_label = "Cần xử lý hợp đồng / dữ liệu"
        base_exp = (
            "Chưa có phiên chụp hợp lệ."
            if no_snap
            else "Có bảng dữ liệu lệch hợp đồng cấu trúc hoặc vượt ngưỡng cho phép; cần rà soát và phê duyệt."
        )
    elif fresh_degraded:
        base_status = "DEGRADED_FRESHNESS"
        base_label = "Số liệu chưa cập nhật mới"
        base_exp = freshness.sla_explanation

    forecast_status: Any = base_status
    forecast_label = base_label
    forecast_exp = base_exp
    try:
        pdir = settings.forecast_models_dir or forecast_repository.DEFAULT_MODELS_DIR
        if (pdir / "active_model.json").is_file():
            f_repo = forecast_repository.ForecastRepository(models_dir=pdir, settings=settings)
            f_st = f_repo.get_status()
            if f_st.status == "SOURCE_MISMATCH":
                forecast_status = "STALE_SNAPSHOT"
                forecast_label = "Lệch phiên bản dự báo"
                forecast_exp = (
                    "Phiên chụp bán hàng hiện tại đã thay đổi so với bản dự báo đã lưu; "
                    "cần huấn luyện lại dự báo ở trung tâm tác vụ."
                )
    except Exception:
        pass

    return [
        ImpactDependencyItem(
            consumer_id="executive_dashboard",
            consumer_name="Tổng quan kinh doanh",
            target_href="/dashboard",
            depends_on_datasets=[
                "Tổng hợp doanh thu ngày",
                "Hiệu suất mặt hàng",
                "Cơ cấu nhóm ngành hàng",
            ],
            linked_dashboard_blocks=["D03", "D04", "D06", "D07", "D08", "D11"],
            readiness_status=base_status,
            status_label=base_label,
            impact_explanation=base_exp,
        ),
        ImpactDependencyItem(
            consumer_id="semantic_metrics_and_reports",
            consumer_name="Bộ chỉ số dùng chung & Báo cáo xuất tệp",
            target_href="/reports",
            depends_on_datasets=[
                "Giao dịch bán hàng hợp lệ",
                "Tổng hợp chỉ số toàn kỳ",
            ],
            linked_dashboard_blocks=["D04", "D14"],
            readiness_status=base_status,
            status_label=base_label,
            impact_explanation=base_exp,
        ),
        ImpactDependencyItem(
            consumer_id="revenue_forecast_7d",
            consumer_name="Dự báo doanh thu 7 ngày",
            target_href="/forecasting",
            depends_on_datasets=[
                "Tổng hợp doanh thu ngày",
                "Tập chuỗi thời gian dự báo",
            ],
            linked_dashboard_blocks=["D05", "D12"],
            readiness_status=forecast_status,
            status_label=forecast_label,
            impact_explanation=forecast_exp,
        ),
        ImpactDependencyItem(
            consumer_id="decisions_and_assistant",
            consumer_name="Hỗ trợ quyết định & Trợ lý phân tích",
            target_href="/decisions",
            depends_on_datasets=[
                "Hiệu suất mặt hàng",
                "Tổng hợp chỉ số toàn kỳ",
            ],
            linked_dashboard_blocks=["D10", "D19"],
            readiness_status=forecast_status if forecast_status == "STALE_SNAPSHOT" else base_status,
            status_label=forecast_label if forecast_status == "STALE_SNAPSHOT" else base_label,
            impact_explanation=(
                "Cảnh báo tồn kho tốc độ bán vẫn hoạt động trên phiên chụp hiện hành; phần tham chiếu dự báo tạm khóa khi lệch phiên bản."
                if forecast_status == "STALE_SNAPSHOT"
                else base_exp
            ),
        ),
    ]


def _suggestion_row_to_item(
    row: QualitySuggestionDraft,
    *,
    user_map: dict[int, str],
) -> QualitySuggestionItem:
    ds_entry = _DATASET_DICT_BY_ID.get(row.target_dataset_id)
    src_type: Any = row.source_type
    return QualitySuggestionItem(
        suggestion_id=row.public_id,
        source_namespace=row.source_namespace,
        snapshot_id=row.snapshot_id,
        target_dataset_id=row.target_dataset_id,
        target_dataset_name=(
            ds_entry.display_name if ds_entry else "Toàn bộ không gian dữ liệu"
        ),
        finding_code=row.finding_code,
        source_type=src_type,
        verification_status=(
            "UNVERIFIED_LLM_OUTPUT"
            if src_type == "AI_GROUNDED_DRAFT"
            else "DETERMINISTIC_RULE"
        ),
        status=row.status,  # type: ignore[arg-type]
        title=row.title,
        evidence_summary=row.evidence_summary,
        proposed_action=row.proposed_action,
        requires_human_approval=True,
        autonomous_execution_note=(
            "Chỉ là bản nháp có dẫn chứng số liệu và cần con người phê duyệt; "
            "tuyệt đối không tự sửa dữ liệu gốc (tác vụ tự động có kiểm soát thuộc giai đoạn sau)."
        ),
        created_by_username=(
            user_map.get(row.created_by_user_id) if row.created_by_user_id else None
        ),
        reviewed_by_username=(
            user_map.get(row.reviewed_by_user_id) if row.reviewed_by_user_id else None
        ),
        review_note=row.review_note,
        created_at=row.created_at,
        reviewed_at=row.reviewed_at,
    )


def _load_suggestions_readonly(
    session: Session | None,
    *,
    source_namespace: str,
    limit: int = 20,
) -> list[QualitySuggestionItem]:
    if session is None:
        return []
    rows = session.scalars(
        select(QualitySuggestionDraft)
        .where(QualitySuggestionDraft.source_namespace == source_namespace)
        .order_by(QualitySuggestionDraft.created_at.desc(), QualitySuggestionDraft.id.desc())
        .limit(limit)
    ).all()
    if not rows:
        return []
    uids = {
        uid
        for r in rows
        for uid in (r.created_by_user_id, r.reviewed_by_user_id)
        if uid is not None
    }
    umap: dict[int, str] = {}
    if uids:
        for uid, uname in session.execute(
            select(AuthUser.id, AuthUser.username).where(AuthUser.id.in_(uids))
        ).all():
            umap[int(uid)] = str(uname)
    return [_suggestion_row_to_item(r, user_map=umap) for r in rows]


def get_quality_overview(
    session: Session | None,
    *,
    settings: Settings,
) -> QualityOverviewResponse:
    """Read-only unified Data Quality, Score, Freshness SLA, Contracts, Impact & Drafts overview."""
    profile = resolve_sales_source_profile(settings, None)
    paths = PipelinePaths.from_settings(settings)
    op_status = probe_operational_db_status(settings)
    bronze_batches = _load_bronze_batches(paths)
    active_manifest, active_snapshot = _resolve_active_snapshot_safe(
        paths,
        source_namespace=profile.source_namespace,
    )
    matched_qr, halted_alert = _resolve_matching_and_halted_reports(paths, active_manifest)

    active_contracts, contract_history, pending_counts = _load_contracts_readonly(
        session,
        source_namespace=profile.source_namespace,
    )
    contract_evals, nn_cells, req_cells = _evaluate_contracts_and_completeness(
        active_contracts=active_contracts,
        pending_counts=pending_counts,
        active_snapshot=active_snapshot,
        matched_qr=matched_qr,
    )
    score = _build_quality_score_summary(
        active_manifest=active_manifest,
        active_snapshot=active_snapshot,
        matched_qr=matched_qr,
        contract_evals=contract_evals,
        non_null_cells=nn_cells,
        total_req_cells=req_cells,
    )
    freshness = _build_freshness_summary(
        session,
        source_namespace=profile.source_namespace,
        active_manifest=active_manifest,
        matched_qr=matched_qr,
    )
    impacts = _build_impact_dependencies(
        settings=settings,
        active_manifest=active_manifest,
        freshness=freshness,
        contract_evals=contract_evals,
    )
    suggestions = _load_suggestions_readonly(
        session,
        source_namespace=profile.source_namespace,
    )

    same_in = 0
    same_val = 0
    same_rej = 0
    same_canc = 0
    pass_pct: float | None = None
    rej_pct: float | None = None
    gate_passed = False
    currencies: list[str] = []
    err_bd: dict[str, int] = {}
    assumptions: list[str] = []

    if matched_qr is not None:
        same_in = matched_qr.input_row_count
        same_val = matched_qr.valid_row_count
        same_rej = matched_qr.rejected_row_count
        same_canc = matched_qr.excluded_cancelled_count
        if same_in > 0:
            pass_pct = round(same_val * 100.0 / same_in, 2)
            rej_pct = round(same_rej * 100.0 / same_in, 2)
        gate_passed = matched_qr.quality_gate_passed
        currencies = list(matched_qr.currencies_detected)
        err_bd = dict(matched_qr.error_breakdown)
        assumptions = list(matched_qr.assumptions_applied)
    elif active_manifest is not None:
        val_dim = next((d for d in score.dimensions if d.dimension_id == "validity"), None)
        if val_dim is not None and val_dim.denominator > 0:
            same_in = val_dim.denominator
            same_val = val_dim.numerator
            pass_pct = 100.0
            rej_pct = 0.0
        gate_passed = active_manifest.gold_checks_passed
        currencies = [active_manifest.currency]

    rej_preview_path: Path | None = None
    if active_snapshot is not None and active_snapshot.silver_rejected_parquet is not None:
        rej_preview_path = active_snapshot.silver_rejected_parquet
    elif matched_qr is not None:
        cand_rej = paths.silver_sales_dir / f"batch={matched_qr.batch_id}" / "rejected_records.parquet"
        if cand_rej.is_file():
            rej_preview_path = cand_rej

    rej_preview = _load_rejected_preview(rej_preview_path, limit=20)

    return QualityOverviewResponse(
        source_namespace=profile.source_namespace,
        data_classification=(
            active_manifest.data_classification
            if active_manifest
            else profile.data_classification
        ),
        operational_db_status=op_status,
        bronze_batch_count=len(bronze_batches),
        active_snapshot_id=(
            active_manifest.snapshot_id or active_manifest.gold_run_id
            if active_manifest
            else None
        ),
        active_snapshot_version=(
            active_manifest.snapshot_version if active_manifest else None
        ),
        active_period_start=active_manifest.period_start if active_manifest else None,
        active_period_end=active_manifest.period_end if active_manifest else None,
        same_batch_input_rows=same_in,
        same_batch_valid_rows=same_val,
        same_batch_rejected_rows=same_rej,
        same_batch_excluded_cancelled_rows=same_canc,
        same_batch_pass_rate_pct=pass_pct,
        same_batch_rejection_rate_pct=rej_pct,
        quality_gate_passed=gate_passed,
        currencies_detected=currencies,
        error_breakdown=err_bd,
        assumptions_applied=assumptions,
        rejected_records_preview=rej_preview,
        halted_batch_alert=halted_alert,
        score=score,
        freshness=freshness,
        contract_evaluations=contract_evals,
        contract_history=contract_history,
        impact_dependencies=impacts,
        suggestions=suggestions,
    )


def profile_dataset_columns(
    session: Session | None,
    *,
    settings: Settings,
    dataset_id: ProfileDatasetId = "daily_revenue",
) -> DatasetProfileResponse:
    """Compute column-level null/duplicate/range/outlier/distribution profiles without modifying rows."""
    profile = resolve_sales_source_profile(settings, None)
    paths = PipelinePaths.from_settings(settings)
    active_manifest, active_snapshot = _resolve_active_snapshot_safe(
        paths,
        source_namespace=profile.source_namespace,
    )
    active_contracts, _, _ = _load_contracts_readonly(
        session,
        source_namespace=profile.source_namespace,
    )
    contract = active_contracts[dataset_id]
    req_set = set(contract.required_columns)

    p_path = _dataset_parquet_from_snapshot(active_snapshot, dataset_id)
    outliers_note = (
        "Mọi điểm giá trị vượt ngưỡng phân vị thống kê chỉ được gắn cờ quan sát; "
        "hệ thống tuyệt đối không tự động xóa hoặc cắt xén bản ghi hợp lệ."
    )
    if p_path is None or not p_path.is_file():
        return DatasetProfileResponse(
            source_namespace=profile.source_namespace,
            dataset_id=dataset_id,
            dataset_display_name=contract.dataset_display_name,
            snapshot_id=(
                active_manifest.snapshot_id or active_manifest.gold_run_id
                if active_manifest
                else None
            ),
            snapshot_version=(
                active_manifest.snapshot_version if active_manifest else None
            ),
            batch_id=active_manifest.bronze_batch_id if active_manifest else None,
            total_rows=0,
            business_key_duplicate_rows=0,
            outliers_preserved_note=outliers_note,
            columns=[],
        )

    conn = duckdb.connect(":memory:")
    try:
        p_lit = f"{_sql_literal(p_path.as_posix())}, hive_partitioning=false"
        desc_rows = conn.execute(f"DESCRIBE SELECT * FROM read_parquet({p_lit})").fetchall()
        cnt_row = conn.execute(f"SELECT COUNT(*) FROM read_parquet({p_lit})").fetchone()
        total_rows = int(cnt_row[0]) if cnt_row else 0

        key_dup_rows = 0
        col_names_present = {str(r[0]) for r in desc_rows}
        if dataset_id == "silver_valid_sales" and {"order_id", "product_id"} <= col_names_present:
            kd = conn.execute(
                f"""
                SELECT COUNT(*) - COUNT(DISTINCT (CAST(order_id AS VARCHAR) || '|' || CAST(product_id AS VARCHAR)))
                FROM read_parquet({p_lit})
                """
            ).fetchone()
            key_dup_rows = max(0, int(kd[0])) if kd else 0
        elif dataset_id == "daily_revenue" and "date" in col_names_present:
            kd = conn.execute(
                f"SELECT COUNT(*) - COUNT(DISTINCT date) FROM read_parquet({p_lit})"
            ).fetchone()
            key_dup_rows = max(0, int(kd[0])) if kd else 0
        elif dataset_id == "product_performance" and "product_id" in col_names_present:
            kd = conn.execute(
                f"SELECT COUNT(*) - COUNT(DISTINCT product_id) FROM read_parquet({p_lit})"
            ).fetchone()
            key_dup_rows = max(0, int(kd[0])) if kd else 0

        items: list[ColumnProfileItem] = []
        for raw_col_name, raw_duck_type, *_ in desc_rows:
            col_name = str(raw_col_name)
            if not _COL_IDENT_RE.fullmatch(col_name):
                continue
            duck_type = str(raw_duck_type)
            q_col = _quote_ident(col_name)
            is_num = _is_numeric_duck_type(duck_type) and col_name != "source_row_number"

            stat_row = conn.execute(
                f"SELECT COUNT({q_col}), COUNT(DISTINCT {q_col}) FROM read_parquet({p_lit})"
            ).fetchone()
            non_null = int(stat_row[0]) if stat_row else 0
            distinct_cnt = int(stat_row[1]) if stat_row else 0
            null_cnt = max(0, total_rows - non_null)
            dup_cnt = max(0, non_null - distinct_cnt)
            null_pct = round(null_cnt * 100.0 / total_rows, 2) if total_rows > 0 else 0.0
            dup_pct = round(dup_cnt * 100.0 / total_rows, 2) if total_rows > 0 else 0.0

            min_disp: str | None = None
            max_disp: str | None = None
            med_disp: str | None = None
            p95_disp: str | None = None
            outlier_cnt = 0
            buckets: list[DistributionBucketItem] = []

            if non_null > 0 and is_num:
                num_row = conn.execute(
                    f"""
                    SELECT
                        CAST(MIN({q_col}) AS DOUBLE),
                        CAST(MAX({q_col}) AS DOUBLE),
                        QUANTILE_CONT(CAST({q_col} AS DOUBLE), 0.25),
                        QUANTILE_CONT(CAST({q_col} AS DOUBLE), 0.50),
                        QUANTILE_CONT(CAST({q_col} AS DOUBLE), 0.75),
                        QUANTILE_CONT(CAST({q_col} AS DOUBLE), 0.95)
                    FROM read_parquet({p_lit})
                    WHERE {q_col} IS NOT NULL
                    """
                ).fetchone()
                if num_row and num_row[0] is not None:
                    vmin, vmax, q1, p50, q3, p95 = (
                        float(num_row[0]),
                        float(num_row[1]),
                        float(num_row[2]),
                        float(num_row[3]),
                        float(num_row[4]),
                        float(num_row[5]),
                    )
                    min_disp = _format_num_vi(vmin)
                    max_disp = _format_num_vi(vmax)
                    med_disp = _format_num_vi(p50)
                    p95_disp = _format_num_vi(p95)

                    if q3 > q1:
                        iqr = q3 - q1
                        low_fence = q1 - 3.0 * iqr
                        high_fence = q3 + 3.0 * iqr
                        out_row = conn.execute(
                            f"""
                            SELECT COUNT(*)
                            FROM read_parquet({p_lit})
                            WHERE {q_col} IS NOT NULL
                              AND (CAST({q_col} AS DOUBLE) < ? OR CAST({q_col} AS DOUBLE) > ?)
                            """,
                            [low_fence, high_fence],
                        ).fetchone()
                        outlier_cnt = int(out_row[0]) if out_row else 0
                    elif p50 > 0 and vmax > p50 * 5.0:
                        out_row = conn.execute(
                            f"""
                            SELECT COUNT(*)
                            FROM read_parquet({p_lit})
                            WHERE {q_col} IS NOT NULL
                              AND CAST({q_col} AS DOUBLE) > ?
                            """,
                            [p50 * 5.0],
                        ).fetchone()
                        outlier_cnt = int(out_row[0]) if out_row else 0

                    if vmax <= vmin:
                        buckets.append(
                            DistributionBucketItem(
                                label=f"{min_disp}",
                                count=non_null,
                                share_pct=100.0,
                            )
                        )
                    else:
                        step = (vmax - vmin) / 4.0
                        for b_idx in range(4):
                            b_low = vmin + b_idx * step
                            b_high = vmax if b_idx == 3 else (vmin + (b_idx + 1) * step)
                            op_high = "<=" if b_idx == 3 else "<"
                            b_row = conn.execute(
                                f"""
                                SELECT COUNT(*)
                                FROM read_parquet({p_lit})
                                WHERE {q_col} IS NOT NULL
                                  AND CAST({q_col} AS DOUBLE) >= ?
                                  AND CAST({q_col} AS DOUBLE) {op_high} ?
                                """,
                                [b_low, b_high],
                            ).fetchone()
                            b_cnt = int(b_row[0]) if b_row else 0
                            buckets.append(
                                DistributionBucketItem(
                                    label=f"{_format_num_vi(b_low)} – {_format_num_vi(b_high)}",
                                    count=b_cnt,
                                    share_pct=round(b_cnt * 100.0 / non_null, 2),
                                )
                            )
            elif non_null > 0 and col_name not in _IDENTIFIER_OR_INTERNAL_COLS:
                mm_row = conn.execute(
                    f"""
                    SELECT MIN(CAST({q_col} AS VARCHAR)), MAX(CAST({q_col} AS VARCHAR))
                    FROM read_parquet({p_lit})
                    WHERE {q_col} IS NOT NULL
                    """
                ).fetchone()
                if mm_row:
                    min_disp = str(mm_row[0]) if mm_row[0] is not None else None
                    max_disp = str(mm_row[1]) if mm_row[1] is not None else None

                top_rows = conn.execute(
                    f"""
                    SELECT CAST({q_col} AS VARCHAR) AS val, COUNT(*) AS cnt
                    FROM read_parquet({p_lit})
                    WHERE {q_col} IS NOT NULL
                    GROUP BY val
                    ORDER BY cnt DESC, val ASC
                    LIMIT 4
                    """
                ).fetchall()
                for val_s, b_cnt_raw in top_rows:
                    label_clean = str(val_s)[:48]
                    if _BANNED_UI_RE.search(label_clean):
                        continue
                    b_cnt = int(b_cnt_raw)
                    buckets.append(
                        DistributionBucketItem(
                            label=label_clean,
                            count=b_cnt,
                            share_pct=round(b_cnt * 100.0 / non_null, 2),
                        )
                    )
            elif non_null > 0:
                buckets.append(
                    DistributionBucketItem(
                        label=f"{distinct_cnt:,}".replace(",", ".") + " giá trị định danh",
                        count=non_null,
                        share_pct=100.0,
                    )
                )

            items.append(
                ColumnProfileItem(
                    column_name=col_name,
                    display_name=_column_label(dataset_id, col_name),
                    friendly_type=_column_friendly_type(dataset_id, col_name, duck_type),
                    is_numeric=is_num,
                    required_by_contract=col_name in req_set,
                    total_rows=total_rows,
                    non_null_count=non_null,
                    null_count=null_cnt,
                    null_rate_pct=null_pct,
                    distinct_count=distinct_cnt,
                    duplicate_count=dup_cnt,
                    duplicate_rate_pct=dup_pct,
                    min_display=min_disp,
                    max_display=max_disp,
                    median_display=med_disp,
                    p95_display=p95_disp,
                    outlier_count=outlier_cnt,
                    outliers_preserved=True,
                    buckets=buckets,
                )
            )

        return DatasetProfileResponse(
            source_namespace=profile.source_namespace,
            dataset_id=dataset_id,
            dataset_display_name=contract.dataset_display_name,
            snapshot_id=(
                active_manifest.snapshot_id or active_manifest.gold_run_id
                if active_manifest
                else None
            ),
            snapshot_version=(
                active_manifest.snapshot_version if active_manifest else None
            ),
            batch_id=active_manifest.bronze_batch_id if active_manifest else None,
            total_rows=total_rows,
            business_key_duplicate_rows=key_dup_rows,
            outliers_preserved_note=outliers_note,
            columns=items,
        )
    finally:
        conn.close()


def update_freshness_policy(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateFreshnessPolicyRequest,
) -> FreshnessMonitorSummary:
    profile = resolve_sales_source_profile(settings, None)
    _require_all_locations_scope(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if payload.freshness_critical_hours < payload.freshness_warn_hours:
        raise QualityValidationError(
            "Ngưỡng quá hạn độ mới (giờ) phải lớn hơn hoặc bằng ngưỡng nhắc nhở."
        )

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    now = _utc_now()
    row = session.scalar(
        select(QualityFreshnessPolicy).where(
            QualityFreshnessPolicy.source_namespace == profile.source_namespace
        )
    )
    clean_notes = payload.notes.strip() if payload.notes and payload.notes.strip() else None
    if row is None:
        row = QualityFreshnessPolicy(
            public_id=_gen_id("qfsl"),
            source_namespace=profile.source_namespace,
            freshness_warn_hours=int(payload.freshness_warn_hours),
            freshness_critical_hours=int(payload.freshness_critical_hours),
            notes=clean_notes,
            updated_by_user_id=current_user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(row)
    else:
        row.freshness_warn_hours = int(payload.freshness_warn_hours)
        row.freshness_critical_hours = int(payload.freshness_critical_hours)
        row.notes = clean_notes
        row.updated_by_user_id = current_user.id
        row.updated_at = now

    session.commit()
    paths = PipelinePaths.from_settings(settings)
    active_manifest, _ = _resolve_active_snapshot_safe(
        paths,
        source_namespace=profile.source_namespace,
    )
    matched_qr, _ = _resolve_matching_and_halted_reports(paths, active_manifest)
    return _build_freshness_summary(
        session,
        source_namespace=profile.source_namespace,
        active_manifest=active_manifest,
        matched_qr=matched_qr,
    )


def _normalize_column_list(cols: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in cols:
        cleaned = str(raw).strip()
        if not cleaned:
            continue
        if not _COL_IDENT_RE.fullmatch(cleaned):
            raise QualityValidationError(
                "Tên cột trong đề xuất hợp đồng chỉ được chứa chữ cái, chữ số và dấu gạch dưới."
            )
        if cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def create_contract_proposal(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateContractProposalRequest,
) -> DataContractVersionItem:
    profile = resolve_sales_source_profile(settings, None)
    _require_all_locations_scope(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )

    req_cols = _normalize_column_list(payload.required_columns)
    if not req_cols:
        raise QualityValidationError("Hợp đồng dữ liệu phải khai báo ít nhất 1 trường bắt buộc.")
    extra_cols = [
        c for c in _normalize_column_list(payload.allowed_extra_columns) if c not in set(req_cols)
    ]
    summary_clean = payload.change_summary.strip()
    if len(summary_clean) < 4:
        raise QualityValidationError("Mô tả thay đổi hợp đồng phải dài tối thiểu 4 ký tự.")

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    now = _utc_now()

    # Materialize baseline v1 ACTIVE row first if namespace has no DB rows yet for this dataset
    existing_max_ver = session.scalar(
        select(func.max(DataContractVersion.version_number)).where(
            DataContractVersion.source_namespace == profile.source_namespace,
            DataContractVersion.dataset_id == payload.dataset_id,
        )
    )
    if existing_max_ver is None:
        base_def = _default_contract_item(
            source_namespace=profile.source_namespace,
            dataset_id=payload.dataset_id,
        )
        v1_row = DataContractVersion(
            public_id=_gen_id("dcon"),
            source_namespace=profile.source_namespace,
            dataset_id=payload.dataset_id,
            version_number=1,
            status="ACTIVE",
            required_columns_json=json.dumps(base_def.required_columns),
            allowed_extra_columns_json=json.dumps(base_def.allowed_extra_columns),
            business_rules_json=json.dumps(base_def.business_rules, ensure_ascii=False),
            max_rejection_rate=base_def.max_rejection_rate_pct / 100.0,
            max_null_rate=base_def.max_null_rate_pct / 100.0,
            change_summary=base_def.change_summary,
            created_at=now,
            reviewed_at=now,
        )
        session.add(v1_row)
        session.flush()
        existing_max_ver = 1

    next_ver = int(existing_max_ver) + 1
    prop_row = DataContractVersion(
        public_id=_gen_id("dcon"),
        source_namespace=profile.source_namespace,
        dataset_id=payload.dataset_id,
        version_number=next_ver,
        status="PROPOSED",
        required_columns_json=json.dumps(req_cols),
        allowed_extra_columns_json=json.dumps(extra_cols),
        business_rules_json=json.dumps(
            list(_DEFAULT_BUSINESS_RULES.get(payload.dataset_id, ())),
            ensure_ascii=False,
        ),
        max_rejection_rate=round(float(payload.max_rejection_rate_pct) / 100.0, 6),
        max_null_rate=round(float(payload.max_null_rate_pct) / 100.0, 6),
        change_summary=summary_clean,
        proposed_by_user_id=current_user.id,
        created_at=now,
    )
    session.add(prop_row)
    session.commit()
    session.refresh(prop_row)
    return _contract_row_to_item(prop_row, user_map={current_user.id: current_user.username})


def review_contract_proposal(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    contract_id: str,
    payload: ReviewContractProposalRequest,
) -> DataContractVersionItem:
    cleaned_id = contract_id.strip()
    if not _PUBLIC_ID_RE.fullmatch(cleaned_id):
        raise QualityValidationError("Mã đề xuất hợp đồng không hợp lệ.")

    profile = resolve_sales_source_profile(settings, None)
    _require_all_locations_scope(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    note_clean = payload.review_note.strip()
    if len(note_clean) < 4:
        raise QualityValidationError("Ghi chú phê duyệt hợp đồng phải dài tối thiểu 4 ký tự.")

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    prop = session.scalar(
        select(DataContractVersion)
        .where(
            DataContractVersion.public_id == cleaned_id,
            DataContractVersion.source_namespace == profile.source_namespace,
        )
        .with_for_update()
    )
    if prop is None:
        raise QualityContractNotFoundError()
    if prop.status != "PROPOSED":
        raise QualityContractConflictError(
            "Chỉ có thể phê duyệt hoặc từ chối đề xuất hợp đồng đang ở trạng thái chờ duyệt.",
            error_code="CONTRACT_NOT_PENDING",
        )

    now = _utc_now()
    if payload.decision == "APPROVE":
        prev_actives = session.scalars(
            select(DataContractVersion)
            .where(
                DataContractVersion.source_namespace == profile.source_namespace,
                DataContractVersion.dataset_id == prop.dataset_id,
                DataContractVersion.status == "ACTIVE",
            )
            .with_for_update()
        ).all()
        for prev in prev_actives:
            prev.status = "SUPERSEDED"
        session.flush()
        prop.status = "ACTIVE"
    else:
        prop.status = "REJECTED"

    prop.reviewed_by_user_id = current_user.id
    prop.review_note = note_clean
    prop.reviewed_at = now
    session.commit()
    session.refresh(prop)

    umap: dict[int, str] = {current_user.id: current_user.username}
    if prop.proposed_by_user_id and prop.proposed_by_user_id != current_user.id:
        proposer_name = session.scalar(
            select(AuthUser.username).where(AuthUser.id == prop.proposed_by_user_id)
        )
        if proposer_name:
            umap[int(prop.proposed_by_user_id)] = str(proposer_name)
    return _contract_row_to_item(prop, user_map=umap)


def enforce_active_contract_on_silver(
    session: Session | None,
    *,
    source_namespace: str,
    silver: SilverTransformResult,
    paths: PipelinePaths,
) -> tuple[bool, str | None]:
    """Verify Silver output satisfies active DataContractVersion BEFORE swapping active Gold."""
    active_contracts, _, _ = _load_contracts_readonly(
        session,
        source_namespace=source_namespace,
    )
    contract = active_contracts["silver_valid_sales"]
    valid_path = resolve_safe_lakehouse_path(paths.lakehouse_dir, silver.valid_parquet_relpath)
    actual_cols, _, max_null_pct, _, _ = _inspect_parquet_schema_and_null_rate(
        valid_path,
        contract.required_columns,
    )
    if actual_cols is None:
        return False, "Không đọc được bảng giao dịch hợp lệ để kiểm tra hợp đồng dữ liệu."

    actual_set = set(actual_cols)
    req_set = set(contract.required_columns)
    allowed_set = (
        req_set
        | set(contract.allowed_extra_columns)
        | set(_DEFAULT_ALLOWED_EXTRA_COLUMNS.get("silver_valid_sales", ()))
    )

    missing_req = [c for c in contract.required_columns if c not in actual_set]
    if missing_req:
        labels = ", ".join(_column_label("silver_valid_sales", c) for c in missing_req)
        return False, f"Vi phạm hợp đồng cấu trúc v{contract.version_number}: thiếu trường bắt buộc ({labels})."

    unapproved_extra = [c for c in actual_cols if c not in allowed_set]
    if unapproved_extra:
        labels = ", ".join(_column_label("silver_valid_sales", c) for c in unapproved_extra)
        return (
            False,
            f"Phát hiện trường phát sinh chưa được phê duyệt trong hợp đồng v{contract.version_number} ({labels}).",
        )

    rej_pct = round(silver.quality_report.rejection_rate * 100.0, 2)
    if rej_pct > contract.max_rejection_rate_pct:
        return (
            False,
            f"Tỷ lệ bản ghi cách ly ({rej_pct:.2f}%) vượt ngưỡng hợp đồng cho phép ({contract.max_rejection_rate_pct:.2f}%).",
        )

    if max_null_pct is not None and max_null_pct > contract.max_null_rate_pct:
        return (
            False,
            f"Tỷ lệ giá trị rỗng ({max_null_pct:.2f}%) vượt ngưỡng hợp đồng cho phép ({contract.max_null_rate_pct:.2f}%).",
        )

    return True, None


def generate_quality_suggestions(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: GenerateQualitySuggestionsRequest,
    provider: AiProvider | None = None,
) -> list[QualitySuggestionItem]:
    """Generate grounded draft quality suggestions (deterministic + optional Gemini phrasing), never auto-executing."""
    profile = resolve_sales_source_profile(settings, None)
    _require_all_locations_scope(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )

    overview = get_quality_overview(session, settings=settings)
    prof_daily = profile_dataset_columns(
        session,
        settings=settings,
        dataset_id="daily_revenue",
    )
    prof_silver = profile_dataset_columns(
        session,
        settings=settings,
        dataset_id="silver_valid_sales",
    )

    draft_specs: list[dict[str, str]] = []

    # 1. Check contract drift or threshold breaches
    for ev in overview.contract_evaluations:
        if ev.compliance_status == "DRIFT_DETECTED":
            extra_lbl = ", ".join(
                _column_label(ev.dataset_id, c) for c in ev.unapproved_extra_columns
            )
            miss_lbl = ", ".join(
                _column_label(ev.dataset_id, c) for c in ev.missing_required_columns
            )
            detail_parts = []
            if miss_lbl:
                detail_parts.append(f"thiếu trường bắt buộc: {miss_lbl}")
            if extra_lbl:
                detail_parts.append(f"phát sinh trường mới chưa duyệt: {extra_lbl}")
            draft_specs.append(
                {
                    "target_dataset_id": ev.dataset_id,
                    "finding_code": "CONTRACT_DRIFT_REVIEW",
                    "title": f"Rà soát cập nhật hợp đồng cấu trúc cho {ev.dataset_display_name}",
                    "evidence_summary": (
                        f"Đối chiếu với hợp đồng v{ev.active_contract.version_number} ghi nhận: "
                        + "; ".join(detail_parts)
                        + "."
                    ),
                    "proposed_action": (
                        "Kiểm tra tính hợp lệ của thay đổi cột nguồn và tạo đề xuất phiên bản hợp đồng mới "
                        "nếu trường phát sinh là thay đổi nghiệp vụ có chủ đích."
                    ),
                }
            )

    # 2. Check halted batch or quarantined records
    if overview.halted_batch_alert is not None:
        hb = overview.halted_batch_alert
        draft_specs.append(
            {
                "target_dataset_id": "silver_valid_sales",
                "finding_code": "HALTED_BATCH_QUARANTINE",
                "title": "Xử lý các dòng bị cách ly ở đợt nhập gần nhất bị chặn",
                "evidence_summary": (
                    f"Đợt kiểm tra gần nhất có {hb.rejected_row_count}/{hb.input_row_count} dòng không hợp lệ "
                    f"({hb.rejection_rate_pct:.2f}%); hệ thống đã giữ nguyên phiên chụp đang hoạt động."
                ),
                "proposed_action": (
                    "Tải danh sách dòng lỗi để chỉnh sửa trên tệp nguồn rồi nhập lại; "
                    "không chỉnh sửa trực tiếp các gói lưu trữ gốc đã tiếp nhận."
                ),
            }
        )
    elif overview.same_batch_rejected_rows > 0:
        draft_specs.append(
            {
                "target_dataset_id": "silver_valid_sales",
                "finding_code": "QUARANTINED_ROWS_AUDIT",
                "title": "Đối soát các bản ghi bị tách sang vùng cách ly",
                "evidence_summary": (
                    f"Phiên dữ liệu hiện tại có {overview.same_batch_rejected_rows} trên "
                    f"{overview.same_batch_input_rows} dòng đầu vào bị tách riêng để bảo vệ độ chính xác doanh thu."
                ),
                "proposed_action": (
                    "Rà soát bảng dòng chưa hợp lệ theo nhóm nguyên nhân (số lượng âm, sai ngày, trùng mặt hàng trong đơn) "
                    "và bổ sung quy tắc kiểm tra đầu nguồn."
                ),
            }
        )

    # 3. Check preserved statistical outliers
    outlier_cols = [
        c for c in [*prof_silver.columns, *prof_daily.columns] if c.outlier_count > 0
    ]
    if outlier_cols:
        top_out = outlier_cols[0]
        target_ds = (
            "silver_valid_sales"
            if top_out in prof_silver.columns
            else "daily_revenue"
        )
        draft_specs.append(
            {
                "target_dataset_id": target_ds,
                "finding_code": "OUTLIER_OBSERVATION_PRESERVED",
                "title": f"Xác nhận nghiệp vụ cho {top_out.outlier_count} điểm biến động lớn ở trường {top_out.display_name}",
                "evidence_summary": (
                    f"Trường {top_out.display_name} có {top_out.outlier_count}/{top_out.total_rows} giá trị vượt ngưỡng phân vị "
                    f"(trung vị {top_out.median_display}, cực đại {top_out.max_display}); toàn bộ bản ghi vẫn được giữ nguyên."
                ),
                "proposed_action": (
                    "Đối chiếu với các đơn bán buôn hoặc đợt khuyến mãi lớn để xác nhận giao dịch thật; "
                    "không xóa tự động để tránh làm sai lệch tổng doanh thu."
                ),
            }
        )

    # 4. Check freshness SLA
    if overview.freshness.sla_status in ("WARNING", "BREACHED"):
        draft_specs.append(
            {
                "target_dataset_id": "daily_revenue",
                "finding_code": "FRESHNESS_SLA_ATTENTION",
                "title": "Làm mới dữ liệu bán hàng theo ngưỡng độ mới đã đặt",
                "evidence_summary": overview.freshness.sla_explanation,
                "proposed_action": (
                    "Thực hiện đồng bộ nguồn kết nối hoặc tải lên tệp giao dịch kỳ mới nhất tại trang Dữ liệu bán hàng / Tiến trình xử lý."
                ),
            }
        )

    # Fallback preventive draft when dataset is completely clean & fresh
    if not draft_specs:
        snap_ver = overview.active_snapshot_version or 1
        draft_specs.append(
            {
                "target_dataset_id": "silver_valid_sales",
                "finding_code": "PREVENTIVE_CONTRACT_TIGHTENING",
                "title": "Siết ngưỡng tỷ lệ lỗi tối đa trong hợp đồng dữ liệu định kỳ",
                "evidence_summary": (
                    f"Phiên bản #{snap_ver} đạt {overview.score.overall_score_pct or 100.0:.2f}% điểm chất lượng "
                    f"trên {overview.same_batch_valid_rows} dòng hợp lệ, trong khi ngưỡng chặn mặc định đang để 50%."
                ),
                "proposed_action": (
                    "Đề xuất tạo phiên bản hợp đồng mới hạ ngưỡng tỷ lệ lỗi cho phép xuống 5%–10% "
                    "để phát hiện sớm các đợt nhập tệp sai cấu trúc."
                ),
            }
        )

    selected_specs = draft_specs[:3]
    source_type = "DETERMINISTIC_DIAGNOSTIC"

    if payload.use_ai:
        active_provider = provider or GeminiProvider.from_settings(settings)
        if active_provider.get_status().can_generate:
            sys_inst = (
                "Bạn là chuyên gia kiểm soát chất lượng dữ liệu bán lẻ tiếng Việt. "
                "Dựa hoàn toàn vào danh sách phát hiện số học được cung cấp, hãy viết lại đề xuất hành động ngắn gọn, "
                "dễ hiểu bằng tiếng Việt đời thường (không dùng từ tiếng Anh kỹ thuật như Bronze, Silver, Gold, Parquet, "
                "DuckDB, PostgreSQL, schema, pipeline, KPI, SKU, AOV, JSON, API, model, demo). "
                "Chỉ trả về một JSON array gồm các chuỗi gợi ý cùng thứ tự."
            )
            prompt_body = json.dumps(
                [
                    {
                        "title": sp["title"],
                        "evidence": sp["evidence_summary"],
                        "draft_action": sp["proposed_action"],
                    }
                    for sp in selected_specs
                ],
                ensure_ascii=False,
            )
            try:
                raw_out = validate_provider_answer(
                    active_provider.generate_insight(sys_inst, prompt_body)
                )
                start_i = raw_out.find("[")
                end_i = raw_out.rfind("]")
                if start_i >= 0 and end_i > start_i:
                    parsed_arr = json.loads(raw_out[start_i : end_i + 1])
                    if isinstance(parsed_arr, list) and len(parsed_arr) == len(selected_specs):
                        all_clean = True
                        cleaned_actions: list[str] = []
                        for item_txt in parsed_arr:
                            txt = str(item_txt).strip()
                            if len(txt) < 10 or len(txt) > 500 or _BANNED_UI_RE.search(txt):
                                all_clean = False
                                break
                            cleaned_actions.append(txt)
                        if all_clean:
                            for idx, act_txt in enumerate(cleaned_actions):
                                selected_specs[idx]["proposed_action"] = act_txt
                            source_type = "AI_GROUNDED_DRAFT"
            except Exception:
                source_type = "DETERMINISTIC_DIAGNOSTIC"

    now = _utc_now()
    created_rows: list[QualitySuggestionDraft] = []
    for sp in selected_specs:
        row = QualitySuggestionDraft(
            public_id=_gen_id("qsug"),
            source_namespace=profile.source_namespace,
            snapshot_id=overview.active_snapshot_id,
            silver_run_id=overview.score.evaluated_silver_run_id,
            target_dataset_id=sp["target_dataset_id"],
            finding_code=sp["finding_code"],
            source_type=source_type,
            status="DRAFT",
            title=sp["title"][:200],
            evidence_summary=sp["evidence_summary"],
            proposed_action=sp["proposed_action"],
            requires_human_approval=True,
            created_by_user_id=current_user.id,
            created_at=now,
        )
        session.add(row)
        created_rows.append(row)

    session.commit()
    for r in created_rows:
        session.refresh(r)
    umap = {current_user.id: current_user.username}
    return [_suggestion_row_to_item(r, user_map=umap) for r in created_rows]


def review_quality_suggestion(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    suggestion_id: str,
    payload: ReviewQualitySuggestionRequest,
) -> QualitySuggestionItem:
    cleaned_id = suggestion_id.strip()
    if not _PUBLIC_ID_RE.fullmatch(cleaned_id):
        raise QualityValidationError("Mã bản nháp gợi ý chất lượng không hợp lệ.")

    profile = resolve_sales_source_profile(settings, None)
    _require_all_locations_scope(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    note_clean = payload.review_note.strip()
    if len(note_clean) < 4:
        raise QualityValidationError("Ghi chú xét duyệt phải dài tối thiểu 4 ký tự.")

    row = session.scalar(
        select(QualitySuggestionDraft)
        .where(
            QualitySuggestionDraft.public_id == cleaned_id,
            QualitySuggestionDraft.source_namespace == profile.source_namespace,
        )
        .with_for_update()
    )
    if row is None:
        raise QualitySuggestionNotFoundError()

    row.status = "APPROVED" if payload.decision == "APPROVE" else "DISMISSED"
    row.reviewed_by_user_id = current_user.id
    row.review_note = note_clean
    row.reviewed_at = _utc_now()
    session.commit()
    session.refresh(row)

    umap: dict[int, str] = {current_user.id: current_user.username}
    if row.created_by_user_id and row.created_by_user_id != current_user.id:
        creator_name = session.scalar(
            select(AuthUser.username).where(AuthUser.id == row.created_by_user_id)
        )
        if creator_name:
            umap[int(row.created_by_user_id)] = str(creator_name)
    return _suggestion_row_to_item(row, user_map=umap)
