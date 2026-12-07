from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import duckdb
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    GoldDatasetNotReadyError,
    LocationAccessDeniedError,
    ScenarioCapabilityNotReadyError,
    ScenarioValidationError,
)
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.schemas import DataClassification
from app.modules.analytics.deep_service import _load_slice_lines
from app.modules.analytics.repository import (
    _sql_literal,
    resolve_analytics_repository,
)
from app.modules.analytics.schemas import DateRange
from app.modules.lakehouse.service import (
    _discover_namespace_manifests,
    _find_manifest_by_ref,
    resolve_manifest_snapshot,
)
from app.modules.metrics.service import _ResolvedMetricSource, _resolve_source
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_sales_channels_for_scope,
    resolve_user_location_scope,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import InventoryItem, InventoryLocationStock, Product
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.scenarios.schemas import (
    Q2,
    ScenarioAssumptionNature,
    ScenarioAssumptionsInput,
    ScenarioBaselineSummary,
    ScenarioCapabilityItem,
    ScenarioCaseOutcome,
    ScenarioComputationResult,
    ScenarioFilterOptions,
    ScenarioMatrixCell,
    ScenarioScopeFilters,
    ScenarioSensitivityPoint,
    ScenarioType,
)

SCENARIO_CAPABILITIES: tuple[ScenarioCapabilityItem, ...] = (
    ScenarioCapabilityItem(
        scenario_type="PRICE_VOLUME_REVENUE",
        status="ENABLED",
        title_vi="Mô phỏng Đơn giá – Sản lượng – Doanh thu",
        description_vi=(
            "Thử nghiệm tác động giả định khi điều chỉnh đơn giá và sản lượng trên phạm vi kỳ, "
            "danh mục, sản phẩm, kênh bán và chi nhánh được cấp quyền."
        ),
        blocking_reason_vi=None,
    ),
    ScenarioCapabilityItem(
        scenario_type="PROMOTION_CAMPAIGN",
        status="DISABLED_MISSING_CONTRACT",
        title_vi="Mô phỏng Chương trình Khuyến mãi & Giảm giá",
        description_vi="Mô phỏng ngân sách giảm giá và cơ cấu đơn hàng có điều kiện khuyến mãi.",
        blocking_reason_vi=(
            "Chưa khả dụng vì hệ thống chưa tích hợp dữ liệu chiến dịch khuyến mãi và giá vốn hàng bán (thuộc phân hệ bán hàng – lợi nhuận và tiếp thị ở chặng sau)."
        ),
    ),
    ScenarioCapabilityItem(
        scenario_type="INVENTORY_REPLENISHMENT",
        status="DISABLED_MISSING_CONTRACT",
        title_vi="Mô phỏng Nhập hàng & Vòng quay Tồn kho",
        description_vi="Mô phỏng đặt hàng nhà cung cấp theo tồn kho an toàn và thời gian giao hàng.",
        blocking_reason_vi=(
            "Chưa khả dụng vì hệ thống chưa có sổ nhập xuất kho chi tiết, thời gian giao hàng và định mức đặt hàng từ nhà cung cấp (chỉ hiển thị tồn kho hiện tại tham khảo khi lọc từng sản phẩm)."
        ),
    ),
)

_PRICE_SWEEP_STEPS: tuple[Decimal, ...] = (
    Decimal("-30.00"),
    Decimal("-20.00"),
    Decimal("-10.00"),
    Decimal("0.00"),
    Decimal("10.00"),
    Decimal("20.00"),
    Decimal("30.00"),
)

_VOLUME_SWEEP_STEPS: tuple[Decimal, ...] = (
    Decimal("-40.00"),
    Decimal("-20.00"),
    Decimal("-10.00"),
    Decimal("0.00"),
    Decimal("10.00"),
    Decimal("20.00"),
    Decimal("40.00"),
    Decimal("60.00"),
)

_MATRIX_GRID: tuple[Decimal, ...] = (
    Decimal("-20.00"),
    Decimal("-10.00"),
    Decimal("0.00"),
    Decimal("10.00"),
    Decimal("20.00"),
)


@dataclass(frozen=True)
class ResolvedScenarioBaselineContext:
    source_namespace: str
    data_classification: DataClassification
    pinned_snapshot_id: str | None
    pinned_gold_run_id: str | None
    pinned_source_fingerprint: str | None
    active_snapshot_id: str | None
    active_gold_run_id: str | None
    active_source_fingerprint: str | None
    scope: UserLocationScope
    scope_mode: str
    scope_summary_vi: str
    filters: ScenarioScopeFilters
    baseline: ScenarioBaselineSummary
    filter_options: ScenarioFilterOptions


def ensure_scenario_type_enabled(scenario_type: ScenarioType) -> None:
    if scenario_type != "PRICE_VOLUME_REVENUE":
        raise ScenarioCapabilityNotReadyError(
            "Loại mô phỏng khuyến mãi hoặc nhập hàng – tồn kho chưa được mở vì chưa có dữ liệu giá vốn, sổ kho và nhà cung cấp."
        )


def _clamp_decimal(val: Decimal, low: Decimal, high: Decimal) -> Decimal:
    return max(low, min(high, val)).quantize(Q2, rounding=ROUND_HALF_UP)


def resolve_effective_volume_change_pct(assumptions: ScenarioAssumptionsInput) -> Decimal:
    if assumptions.volume_mode == "USER_DECLARED_RATIO":
        return (
            assumptions.price_change_pct * assumptions.declared_price_to_volume_ratio
            + assumptions.exogenous_volume_shift_pct
        ).quantize(Q2, rounding=ROUND_HALF_UP)
    return assumptions.volume_change_pct.quantize(Q2, rounding=ROUND_HALF_UP)


def _compute_case_outcome(
    *,
    baseline: ScenarioBaselineSummary,
    case_key: str,
    case_label_vi: str,
    price_change_pct: Decimal,
    volume_change_pct: Decimal,
) -> ScenarioCaseOutcome:
    r0 = baseline.baseline_revenue_vnd
    u0 = baseline.baseline_units
    o0 = baseline.baseline_orders

    if baseline.zero_baseline or r0 <= 0 or u0 <= 0:
        return ScenarioCaseOutcome(
            case_key=case_key,  # type: ignore[arg-type]
            case_label_vi=case_label_vi,
            applied_price_change_pct=float(price_change_pct),
            applied_volume_change_pct=float(volume_change_pct),
            projected_revenue_vnd=0,
            revenue_delta_vnd=0,
            revenue_delta_pct=None,
            projected_units=0,
            units_delta=0,
            projected_orders=0,
            orders_delta=0,
            projected_aov_vnd=None,
            projected_avg_unit_price_vnd=None,
            pure_price_effect_vnd=0,
            pure_volume_effect_vnd=0,
            interaction_and_rounding_effect_vnd=0,
        )

    m_p = Decimal("1") + (price_change_pct / Decimal("100"))
    m_v = Decimal("1") + (volume_change_pct / Decimal("100"))

    proj_rev = int((Decimal(r0) * m_p * m_v).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    rev_delta = proj_rev - r0
    pure_price = int(
        (Decimal(r0) * (price_change_pct / Decimal("100"))).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    pure_vol = int(
        (Decimal(r0) * (volume_change_pct / Decimal("100"))).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    # Exact 1-VND accounting identity: r0 + pure_price + pure_vol + interaction_and_rounding == proj_rev
    interaction_and_rounding = rev_delta - pure_price - pure_vol

    proj_units = int((Decimal(u0) * m_v).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    units_delta = proj_units - u0
    proj_orders = (
        int((Decimal(o0) * m_v).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if o0 > 0
        else 0
    )
    orders_delta = proj_orders - o0

    proj_aov = (
        int((Decimal(proj_rev) / Decimal(proj_orders)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if proj_orders > 0
        else None
    )
    proj_unit_price = (
        int((Decimal(proj_rev) / Decimal(proj_units)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if proj_units > 0
        else None
    )
    rev_delta_pct = float(
        ((Decimal(rev_delta) / Decimal(r0)) * Decimal("100")).quantize(
            Q2, rounding=ROUND_HALF_UP
        )
    )

    return ScenarioCaseOutcome(
        case_key=case_key,  # type: ignore[arg-type]
        case_label_vi=case_label_vi,
        applied_price_change_pct=float(price_change_pct),
        applied_volume_change_pct=float(volume_change_pct),
        projected_revenue_vnd=proj_rev,
        revenue_delta_vnd=rev_delta,
        revenue_delta_pct=rev_delta_pct,
        projected_units=proj_units,
        units_delta=units_delta,
        projected_orders=proj_orders,
        orders_delta=orders_delta,
        projected_aov_vnd=proj_aov,
        projected_avg_unit_price_vnd=proj_unit_price,
        pure_price_effect_vnd=pure_price,
        pure_volume_effect_vnd=pure_vol,
        interaction_and_rounding_effect_vnd=interaction_and_rounding,
    )


def _compute_sensitivity_point(
    *,
    baseline: ScenarioBaselineSummary,
    change_pct: Decimal,
    price_pct: Decimal,
    volume_pct: Decimal,
) -> ScenarioSensitivityPoint:
    outcome = _compute_case_outcome(
        baseline=baseline,
        case_key="base",
        case_label_vi="Điểm nhạy",
        price_change_pct=price_pct,
        volume_change_pct=volume_pct,
    )
    return ScenarioSensitivityPoint(
        change_pct=float(change_pct),
        projected_revenue_vnd=outcome.projected_revenue_vnd,
        revenue_delta_vnd=outcome.revenue_delta_vnd,
        revenue_delta_pct=outcome.revenue_delta_pct,
        projected_units=outcome.projected_units,
        projected_orders=outcome.projected_orders,
    )


def compute_what_if_scenario(
    *,
    baseline: ScenarioBaselineSummary,
    assumptions: ScenarioAssumptionsInput,
) -> ScenarioComputationResult:
    """Pure deterministic Decimal engine (no operational DB writes, no forecast mutations)."""
    p_base = assumptions.price_change_pct.quantize(Q2, rounding=ROUND_HALF_UP)
    v_eff = resolve_effective_volume_change_pct(assumptions)

    assumption_nature: ScenarioAssumptionNature = (
        "USER_DECLARED_SENSITIVITY_RATIO"
        if assumptions.volume_mode == "USER_DECLARED_RATIO"
        else "INDEPENDENT_USER_PARAMETERS"
    )
    if assumptions.volume_mode == "USER_DECLARED_RATIO":
        disclosure_vi = (
            f"Giả định tỷ số do người dùng tự khai báo ({assumptions.declared_price_to_volume_ratio:+.2f} lần mức đổi giá, "
            f"cộng dịch chuyển ngoại sinh {assumptions.exogenous_volume_shift_pct:+.2f}%) — đây là giả định thử nghiệm, "
            "không phải hệ số co giãn cầu học tự động từ dữ liệu."
        )
    else:
        disclosure_vi = (
            "Tham số thay đổi đơn giá và sản lượng do người dùng nhập độc lập để thử phương án — "
            "không phải hệ số co giãn cầu học từ dữ liệu, không cam kết doanh thu và không ghi đè số liệu thực tế."
        )

    base_case = _compute_case_outcome(
        baseline=baseline,
        case_key="base",
        case_label_vi="Phương án cơ sở",
        price_change_pct=p_base,
        volume_change_pct=v_eff,
    )

    p_best = _clamp_decimal(
        p_base + assumptions.optimistic_price_delta_pct,
        Decimal("-50.00"),
        Decimal("100.00"),
    )
    v_best = _clamp_decimal(
        v_eff + assumptions.optimistic_volume_upside_pct,
        Decimal("-80.00"),
        Decimal("200.00"),
    )
    best_case = _compute_case_outcome(
        baseline=baseline,
        case_key="best",
        case_label_vi="Phương án thuận lợi",
        price_change_pct=p_best,
        volume_change_pct=v_best,
    )

    p_worst = _clamp_decimal(
        p_base + assumptions.pessimistic_price_delta_pct,
        Decimal("-50.00"),
        Decimal("100.00"),
    )
    v_worst = _clamp_decimal(
        v_eff - assumptions.pessimistic_volume_downside_pct,
        Decimal("-80.00"),
        Decimal("200.00"),
    )
    worst_case = _compute_case_outcome(
        baseline=baseline,
        case_key="worst",
        case_label_vi="Phương án thận trọng",
        price_change_pct=p_worst,
        volume_change_pct=v_worst,
    )

    # Gross-revenue break-even volume change: minimum ΔV% such that (1 + ΔP%)*(1 + ΔV%) >= 1
    m_p = Decimal("1") + (p_base / Decimal("100"))
    if baseline.zero_baseline or baseline.baseline_revenue_vnd <= 0:
        break_even_pct: float | None = None
        break_even_note_vi = (
            "Kỳ nền hiện có doanh thu bằng 0 nên chưa tính được điểm hòa vốn doanh thu gộp."
        )
    else:
        bev = ((Decimal("1") / m_p - Decimal("1")) * Decimal("100")).quantize(
            Q2, rounding=ROUND_HALF_UP
        )
        break_even_pct = float(bev)
        if bev < Decimal("0.00"):
            break_even_note_vi = (
                f"Với mức tăng đơn giá {p_base:+.2f}%, sản lượng tối đa có thể giảm {abs(bev):.2f}% "
                "mà tổng doanh thu gộp kỳ giả định vẫn ngang mức nền (chưa tính giá vốn hàng bán)."
            )
        elif bev > Decimal("0.00"):
            break_even_note_vi = (
                f"Với mức giảm đơn giá {p_base:+.2f}%, sản lượng cần tăng tối thiểu +{bev:.2f}% "
                "để giữ tổng doanh thu gộp ngang mức nền (chưa tính giá vốn hàng bán)."
            )
        else:
            break_even_note_vi = (
                "Đơn giá giữ nguyên mức nền nên sản lượng cần đạt tối thiểu 0,00% để giữ nguyên tổng doanh thu gộp."
            )

    price_series = [
        _compute_sensitivity_point(
            baseline=baseline,
            change_pct=step_p,
            price_pct=step_p,
            volume_pct=(
                _clamp_decimal(
                    (
                        step_p * assumptions.declared_price_to_volume_ratio
                        + assumptions.exogenous_volume_shift_pct
                    ),
                    Decimal("-95.00"),
                    Decimal("500.00"),
                )
                if assumptions.volume_mode == "USER_DECLARED_RATIO"
                else v_eff
            ),
        )
        for step_p in _PRICE_SWEEP_STEPS
    ]
    volume_series = [
        _compute_sensitivity_point(
            baseline=baseline,
            change_pct=step_v,
            price_pct=p_base,
            volume_pct=step_v,
        )
        for step_v in _VOLUME_SWEEP_STEPS
    ]

    matrix: list[ScenarioMatrixCell] = []
    for gp in _MATRIX_GRID:
        for gv in _MATRIX_GRID:
            cell_outcome = _compute_case_outcome(
                baseline=baseline,
                case_key="base",
                case_label_vi="Ô ma trận",
                price_change_pct=gp,
                volume_change_pct=gv,
            )
            matrix.append(
                ScenarioMatrixCell(
                    price_change_pct=float(gp),
                    volume_change_pct=float(gv),
                    projected_revenue_vnd=cell_outcome.projected_revenue_vnd,
                    revenue_delta_pct=cell_outcome.revenue_delta_pct,
                )
            )

    return ScenarioComputationResult(
        effective_volume_change_pct=float(v_eff),
        assumption_nature=assumption_nature,
        is_learned_elasticity=False,
        assumption_disclosure_vi=disclosure_vi,
        break_even_volume_change_pct=break_even_pct,
        break_even_note_vi=break_even_note_vi,
        base_case=base_case,
        best_case=best_case,
        worst_case=worst_case,
        price_sensitivity_series=price_series,
        volume_sensitivity_series=volume_series,
        sensitivity_matrix=matrix,
    )


def _resolve_source_from_snapshot_ref(
    settings: Settings,
    *,
    source_namespace: str,
    snapshot_ref: str,
) -> tuple[_ResolvedMetricSource, str | None]:
    paths = PipelinePaths.from_settings(settings)
    manifest = _find_manifest_by_ref(
        paths,
        source_namespace=source_namespace,
        snapshot_ref=snapshot_ref,
    )
    resolved = resolve_manifest_snapshot(
        paths,
        manifest,
        expected_namespace=source_namespace,
        verify_checksums=True,
        verify_invariants=False,
    )
    silver_parquet = resolved.silver_valid_parquet
    if silver_parquet is None or not silver_parquet.is_file():
        raise GoldDatasetNotReadyError()

    p_lit = f"{_sql_literal(silver_parquet.as_posix())}, hive_partitioning=false"
    conn = duckdb.connect(":memory:")
    try:
        cols = {
            str(r[0])
            for r in conn.execute(f"DESCRIBE SELECT * FROM read_parquet({p_lit})").fetchall()
        }
        has_channel = "channel" in cols
        bounds = conn.execute(
            f"SELECT MIN(order_date), MAX(order_date) FROM read_parquet({p_lit})"
        ).fetchone()
        avail_range = (
            DateRange(start_date=bounds[0], end_date=bounds[1])
            if bounds and bounds[0] is not None and bounds[1] is not None
            else None
        )
        cats = [
            str(r[0])
            for r in conn.execute(
                f"SELECT DISTINCT category FROM read_parquet({p_lit}) WHERE category IS NOT NULL ORDER BY category ASC"
            ).fetchall()
        ]
        chans = (
            [
                str(r[0])
                for r in conn.execute(
                    f"SELECT DISTINCT channel FROM read_parquet({p_lit}) WHERE channel IS NOT NULL AND TRIM(channel) <> '' ORDER BY channel ASC"
                ).fetchall()
            ]
            if has_channel
            else []
        )
    finally:
        conn.close()

    metric_source = _ResolvedMetricSource(
        data_mode=manifest.data_classification,
        is_demo=manifest.data_classification != "REAL_DATA",
        source_label="Dữ liệu phân tích",
        source_name=manifest.source_name,
        source_layer="gold_parquet",
        snapshot_id=manifest.snapshot_id,
        source_fingerprint=manifest.data_fingerprint,
        updated_at=manifest.published_at,
        currency=manifest.currency,
        available_date_range=avail_range,
        available_categories=cats,
        available_channels=chans,
        silver_parquet=silver_parquet,
        csv_records=None,
        has_channel_column=has_channel,
    )
    return metric_source, manifest.gold_run_id


def _load_available_products_from_source(
    source: _ResolvedMetricSource,
    *,
    allowed_channels: tuple[str, ...] | None,
) -> list[dict[str, str]]:
    if source.silver_parquet is not None:
        if allowed_channels is not None and len(allowed_channels) == 0:
            return []
        where_clause = "1 = 1"
        params: list[object] = []
        if allowed_channels is not None:
            placeholders = ", ".join("?" for _ in allowed_channels)
            where_clause = f"TRIM(CAST(channel AS VARCHAR)) IN ({placeholders})"
            params.extend(allowed_channels)
        p_lit = f"{_sql_literal(source.silver_parquet.as_posix())}, hive_partitioning=false"
        conn = duckdb.connect(":memory:")
        try:
            rows = conn.execute(
                f"""
                SELECT
                    CAST(product_id AS VARCHAR) AS pid,
                    MIN(CAST(product_name AS VARCHAR)) AS pname,
                    SUM(CAST(line_revenue AS BIGINT)) AS rev
                FROM read_parquet({p_lit})
                WHERE {where_clause}
                GROUP BY CAST(product_id AS VARCHAR)
                ORDER BY rev DESC, pid ASC
                LIMIT 200
                """,
                params,
            ).fetchall()
        finally:
            conn.close()
        return [{"product_id": str(r[0]), "product_name": str(r[1])} for r in rows]

    by_pid: dict[str, tuple[str, int]] = {}
    for rec in source.csv_records or []:
        rec_ch = (rec.channel or "").strip()
        if allowed_channels is not None and rec_ch not in allowed_channels:
            continue
        prev_name, prev_rev = by_pid.get(rec.product_id, (rec.product_name, 0))
        by_pid[rec.product_id] = (prev_name, prev_rev + rec.line_revenue)
    ranked = sorted(by_pid.items(), key=lambda item: (-item[1][1], item[0]))[:200]
    return [{"product_id": pid, "product_name": meta[0]} for pid, meta in ranked]


def _lookup_passive_product_inventory(
    session: Session | None,
    *,
    source_namespace: str,
    product_id: str | None,
    scope: UserLocationScope,
    requested_location_id: str | None,
) -> tuple[str | None, str | None, int | None, str | None]:
    if session is None or not product_id:
        return None, None, None, None
    prod = session.scalar(
        select(Product).where(
            Product.source_namespace == source_namespace,
            Product.external_product_id == product_id,
        )
    )
    if prod is None:
        return None, None, None, None

    target_inv_locs: list[str] | None = None
    if requested_location_id:
        loc_obj = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.public_id == requested_location_id,
            )
        )
        if loc_obj is not None and not loc_obj.is_system_unknown:
            target_inv_locs = [loc_obj.legacy_inventory_location or loc_obj.location_name]
        else:
            target_inv_locs = []
    elif scope.enforced and not scope.has_all_access:
        target_inv_locs = list(scope.allowed_inventory_location_names)

    if target_inv_locs is not None:
        if not target_inv_locs:
            return (
                prod.external_product_id,
                prod.product_name,
                None,
                "Tồn kho theo từng chi nhánh chưa được gán vào danh mục kho hợp lệ cho phạm vi này.",
            )
        rows = session.scalars(
            select(InventoryLocationStock.quantity_on_hand).where(
                InventoryLocationStock.source_namespace == source_namespace,
                InventoryLocationStock.product_id == prod.id,
                InventoryLocationStock.location.in_(target_inv_locs),
            )
        ).all()
        if not rows:
            return (
                prod.external_product_id,
                prod.product_name,
                None,
                "Chưa ghi nhận tồn kho riêng tại chi nhánh đang lọc; mô phỏng chỉ dùng cho đối chiếu sản lượng bán.",
            )
        total_qty = sum(int(q) for q in rows)
        return (
            prod.external_product_id,
            prod.product_name,
            total_qty,
            "Số tồn hiện có chỉ mang tính tham khảo; mô phỏng phương án không trừ tồn kho và không tự tạo đơn nhập hàng.",
        )

    inv_item = session.scalar(
        select(InventoryItem).where(
            InventoryItem.source_namespace == source_namespace,
            InventoryItem.product_id == prod.id,
        )
    )
    if inv_item is None:
        return None, None, None, None
    return (
        prod.external_product_id,
        prod.product_name,
        int(inv_item.on_hand_quantity),
        "Số tồn hiện có chỉ mang tính tham khảo; mô phỏng phương án không trừ tồn kho và không tự tạo đơn nhập hàng.",
    )


def format_scope_summary_vi(
    *,
    filters: ScenarioScopeFilters,
    location_name_map: dict[str, str],
    period_start: date | None,
    period_end: date | None,
) -> str:
    parts: list[str] = []
    if filters.start_date and filters.end_date:
        parts.append(
            f"Từ {filters.start_date.strftime('%d/%m/%Y')} đến {filters.end_date.strftime('%d/%m/%Y')}"
        )
    elif period_start and period_end:
        parts.append(
            f"Toàn kỳ ({period_start.strftime('%d/%m/%Y')} – {period_end.strftime('%d/%m/%Y')})"
        )
    else:
        parts.append("Toàn kỳ hiện có")

    if filters.location_id:
        parts.append(f"Chi nhánh: {location_name_map.get(filters.location_id, filters.location_id)}")
    else:
        parts.append("Toàn hệ thống")
    if filters.category:
        parts.append(f"Danh mục: {filters.category}")
    if filters.product_id:
        parts.append(f"Sản phẩm: {filters.product_id}")
    if filters.channel:
        parts.append(f"Kênh: {filters.channel}")
    return " · ".join(parts)


def load_scenario_baseline_context(
    settings: Settings,
    *,
    session: Session | None,
    current_user,
    filters: ScenarioScopeFilters,
    require_active_gold_if_unpinned: bool = False,
) -> ResolvedScenarioBaselineContext:
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace

    if session is not None:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=source_ns,
        )
    else:
        scope = resolve_user_location_scope(
            settings,
            current_user=current_user,
            source_namespace=source_ns,
        )

    assert_location_id_permitted(scope, filters.location_id)

    # Resolve current active source first to know active snapshot pointer
    active_repo = resolve_analytics_repository(settings)
    active_source = _resolve_source(active_repo)
    active_snapshot_id = active_source.snapshot_id
    active_source_fp = active_source.source_fingerprint

    paths = PipelinePaths.from_settings(settings)
    manifests = _discover_namespace_manifests(paths, source_ns)
    active_gold_run_id: str | None = None
    available_snapshots: list[dict[str, str]] = []
    for m in manifests[:20]:
        if active_snapshot_id and m.snapshot_id == active_snapshot_id:
            active_gold_run_id = m.gold_run_id
        snap_ref = m.snapshot_id or m.gold_run_id
        available_snapshots.append(
            {
                "snapshot_id": snap_ref,
                "gold_run_id": m.gold_run_id,
                "published_at": m.published_at.isoformat(),
                "is_active": "true" if (active_snapshot_id and m.snapshot_id == active_snapshot_id) else "false",
            }
        )

    # If caller specified a historical snapshot ref, resolve and compute directly on that snapshot's Silver Parquet
    if filters.pinned_snapshot_id and filters.pinned_snapshot_id != active_snapshot_id:
        eval_source, pinned_gold_run_id = _resolve_source_from_snapshot_ref(
            settings,
            source_namespace=source_ns,
            snapshot_ref=filters.pinned_snapshot_id,
        )
    else:
        if require_active_gold_if_unpinned and active_source.silver_parquet is None:
            eval_source = active_source
        else:
            eval_source = active_source
        pinned_gold_run_id = active_gold_run_id

    if filters.pinned_snapshot_id and eval_source.snapshot_id is None and manifests:
        raise ScenarioValidationError("Phiên chụp chỉ định không hợp lệ cho nguồn hiện tại.")

    pinned_snapshot_id = eval_source.snapshot_id or filters.pinned_snapshot_id
    pinned_source_fp = eval_source.source_fingerprint

    # Resolve ORG-45 channels & permitted location list
    allowed_channels: tuple[str, ...] | None = None
    unmapped_loc_warning = False
    loc_options: list[dict[str, str]] = []
    loc_name_map: dict[str, str] = {}

    if session is not None:
        all_locs = session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == source_ns,
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.status == "ACTIVE",
            )
            .order_by(OrgLocation.location_name.asc())
        ).all()
        for loc in all_locs:
            loc_name_map[loc.public_id] = loc.location_name
            if not scope.enforced or scope.has_all_access or loc.public_id in scope.allowed_location_public_ids:
                loc_options.append(
                    {"location_id": loc.public_id, "location_name": loc.location_name}
                )

        try:
            allowed_channels = resolve_sales_channels_for_scope(
                scope,
                session=session,
                settings=settings,
                source_namespace=source_ns,
                requested_channel=filters.channel,
                requested_location_id=filters.location_id,
            )
            unmapped_loc_warning = bool(filters.location_id and allowed_channels == ())
        except LocationAccessDeniedError:
            if (
                scope.enforced
                and not scope.has_all_access
                and scope.allowed_location_ids
                and not scope.allowed_sales_channels
                and filters.location_id is None
                and filters.channel is None
            ):
                allowed_channels = ()
                unmapped_loc_warning = True
            else:
                raise
    else:
        if scope.enforced and not scope.has_all_access:
            allowed_channels = scope.allowed_sales_channels
            if not allowed_channels:
                unmapped_loc_warning = True

    # Validate explicit channel against permitted scope channels
    if filters.channel is not None and allowed_channels is not None:
        if filters.channel not in allowed_channels:
            if scope.enforced and not scope.has_all_access and filters.channel not in (scope.allowed_sales_channels or ()):
                raise LocationAccessDeniedError(
                    "Kênh bán được chọn không nằm trong phạm vi chi nhánh được cấp quyền."
                )

    lines = _load_slice_lines(
        eval_source,
        start_date=filters.start_date,
        end_date=filters.end_date,
        category=filters.category,
        product_id=filters.product_id,
        channel=filters.channel,
        allowed_channels=allowed_channels,
    )

    rev_total = sum(int(row.line_revenue) for row in lines)
    units_total = sum(int(row.quantity) for row in lines)
    orders_total = len({row.order_id for row in lines})
    obs_days = len({row.order_date for row in lines})
    min_d = min((row.order_date for row in lines), default=filters.start_date)
    max_d = max((row.order_date for row in lines), default=filters.end_date)

    aov_vnd = (
        int((Decimal(rev_total) / Decimal(orders_total)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if orders_total > 0
        else None
    )
    avg_unit_price_vnd = (
        int((Decimal(rev_total) / Decimal(units_total)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if units_total > 0
        else None
    )
    units_per_order = (
        float((Decimal(units_total) / Decimal(orders_total)).quantize(Q2, rounding=ROUND_HALF_UP))
        if orders_total > 0
        else None
    )

    inv_pid, inv_pname, inv_qty, inv_note = _lookup_passive_product_inventory(
        session,
        source_namespace=source_ns,
        product_id=filters.product_id,
        scope=scope,
        requested_location_id=filters.location_id,
    )

    baseline = ScenarioBaselineSummary(
        currency=eval_source.currency,
        baseline_revenue_vnd=rev_total,
        baseline_orders=orders_total,
        baseline_units=units_total,
        baseline_aov_vnd=aov_vnd,
        baseline_avg_unit_price_vnd=avg_unit_price_vnd,
        baseline_units_per_order=units_per_order,
        observed_days=obs_days,
        period_start=min_d,
        period_end=max_d,
        zero_baseline=(rev_total <= 0 or units_total <= 0),
        unmapped_location_warning=unmapped_loc_warning,
        passive_inventory_product_id=inv_pid,
        passive_inventory_product_name=inv_pname,
        passive_inventory_on_hand_units=inv_qty,
        passive_inventory_note_vi=inv_note,
    )

    # Filter options respect scope
    visible_channels = list(eval_source.available_channels)
    if scope.enforced and not scope.has_all_access:
        allowed_set = set(scope.allowed_sales_channels)
        visible_channels = [ch for ch in visible_channels if ch in allowed_set]

    products_opts = _load_available_products_from_source(
        eval_source,
        allowed_channels=(
            scope.allowed_sales_channels
            if (scope.enforced and not scope.has_all_access)
            else None
        ),
    )

    avail_tuple = (
        (eval_source.available_date_range.start_date, eval_source.available_date_range.end_date)
        if eval_source.available_date_range is not None
        else None
    )
    normalized_filters = ScenarioScopeFilters(
        start_date=filters.start_date,
        end_date=filters.end_date,
        category=filters.category,
        product_id=filters.product_id,
        channel=filters.channel,
        location_id=filters.location_id,
        pinned_snapshot_id=pinned_snapshot_id,
    )
    scope_mode = "SCOPED" if filters.location_id or (scope.enforced and not scope.has_all_access) else "ALL_LOCATIONS"
    scope_summary_vi = format_scope_summary_vi(
        filters=normalized_filters,
        location_name_map=loc_name_map,
        period_start=min_d,
        period_end=max_d,
    )

    filter_opts = ScenarioFilterOptions(
        categories=list(eval_source.available_categories),
        channels=visible_channels,
        products=products_opts,
        locations=loc_options,
        available_date_range=avail_tuple,
        active_snapshot_id=active_snapshot_id,
        active_gold_run_id=active_gold_run_id,
        active_source_fingerprint=active_source_fp,
        available_snapshots=available_snapshots,
    )

    return ResolvedScenarioBaselineContext(
        source_namespace=source_ns,
        data_classification=eval_source.data_mode,
        pinned_snapshot_id=pinned_snapshot_id,
        pinned_gold_run_id=pinned_gold_run_id,
        pinned_source_fingerprint=pinned_source_fp,
        active_snapshot_id=active_snapshot_id,
        active_gold_run_id=active_gold_run_id,
        active_source_fingerprint=active_source_fp,
        scope=scope,
        scope_mode=scope_mode,
        scope_summary_vi=scope_summary_vi,
        filters=normalized_filters,
        baseline=baseline,
        filter_options=filter_opts,
    )
