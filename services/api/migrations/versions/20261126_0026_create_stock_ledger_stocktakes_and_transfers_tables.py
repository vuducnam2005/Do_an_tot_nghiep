"""create stock cutover, balances, ledger entries, stocktakes, transfers, and adjustment docs tables

Revision ID: 20261126_0026
Revises: 20261126_0025
Create Date: 2026-11-26 06:15:00.000000
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import secrets

from alembic import op
import sqlalchemy as sa


revision = "20261126_0026"
down_revision = "20261126_0025"
branch_labels = None
depends_on = None


def _bootstrap_opening_cutovers(bind: sa.Connection) -> None:
    """Reconcile existing verified snapshots into stock_balances without modifying historical sales."""
    ns_rows = bind.execute(
        sa.text(
            """
            SELECT DISTINCT source_namespace
            FROM products
            UNION
            SELECT DISTINCT source_namespace
            FROM inventory_location_stocks
            ORDER BY 1
            """
        )
    ).scalars().all()

    now = datetime.now(timezone.utc)
    for ns in ns_rows:
        loc_rows = bind.execute(
            sa.text(
                """
                SELECT id, public_id, location_code, location_name, legacy_inventory_location, is_system_unknown
                FROM org_locations
                WHERE source_namespace = :ns
                ORDER BY id ASC
                """
            ),
            {"ns": ns},
        ).mappings().all()
        if not loc_rows:
            continue

        prod_rows = bind.execute(
            sa.text(
                """
                SELECT p.id AS product_id,
                       p.cost_price AS cost_price,
                       p.reorder_point AS reorder_point,
                       COALESCE(i.on_hand_quantity, 0) AS item_qty
                FROM products p
                LEFT JOIN inventory_items i ON i.product_id = p.id
                WHERE p.source_namespace = :ns
                ORDER BY p.id ASC
                """
            ),
            {"ns": ns},
        ).mappings().all()
        if not prod_rows:
            continue

        item_qty_by_pid: dict[int, int] = {int(r["product_id"]): int(r["item_qty"]) for r in prod_rows}
        prod_ref_cost: dict[int, object] = {int(r["product_id"]): r["cost_price"] for r in prod_rows}
        prod_reorder: dict[int, int | None] = {int(r["product_id"]): r["reorder_point"] for r in prod_rows}
        total_item_qty = sum(item_qty_by_pid.values())

        snap_rows = bind.execute(
            sa.text(
                """
                SELECT product_id, location, snapshot_date, quantity_on_hand, reorder_level
                FROM inventory_location_stocks
                WHERE source_namespace = :ns
                ORDER BY product_id ASC, id ASC
                """
            ),
            {"ns": ns},
        ).mappings().all()
        if not snap_rows and total_item_qty == 0:
            continue

        unknown_loc = next((r for r in loc_rows if bool(r["is_system_unknown"])), None)
        by_legacy = {
            str(r["legacy_inventory_location"]).strip().casefold(): r
            for r in loc_rows
            if r["legacy_inventory_location"]
        }
        by_name = {
            str(r["location_name"]).strip().casefold(): r
            for r in loc_rows
        }
        by_code = {
            str(r["location_code"]).strip().casefold(): r
            for r in loc_rows
        }

        aggregated: dict[tuple[int, int], dict[str, object]] = {}
        unmapped_raw: set[str] = set()
        unknown_bucket_qty = 0
        snapshot_sum_by_pid: dict[int, int] = {}
        max_snap_date = None
        cannot_auto_map = False

        if snap_rows:
            for s in snap_rows:
                pid = int(s["product_id"])
                qty = int(s["quantity_on_hand"])
                raw_loc = str(s["location"])
                norm_loc = raw_loc.strip().casefold()
                snap_date = s["snapshot_date"]
                if max_snap_date is None or (snap_date is not None and snap_date > max_snap_date):
                    max_snap_date = snap_date

                matched = by_legacy.get(norm_loc) or by_name.get(norm_loc) or by_code.get(norm_loc)
                mapping_status = "VERIFIED_LOCATION"
                if matched is None:
                    if unknown_loc is None:
                        cannot_auto_map = True
                        unmapped_raw.add(raw_loc)
                        continue
                    matched = unknown_loc
                    mapping_status = "UNMAPPED_TO_UNKNOWN"
                    unmapped_raw.add(raw_loc)
                    unknown_bucket_qty += qty

                loc_id = int(matched["id"])
                snapshot_sum_by_pid[pid] = snapshot_sum_by_pid.get(pid, 0) + qty
                key = (loc_id, pid)
                if key in aggregated:
                    existing = aggregated[key]
                    existing["opening_quantity"] = int(existing["opening_quantity"]) + qty  # type: ignore[arg-type]
                else:
                    aggregated[key] = {
                        "location_id": loc_id,
                        "product_id": pid,
                        "raw_snapshot_location": raw_loc,
                        "mapping_status": mapping_status,
                        "snapshot_date": snap_date,
                        "opening_quantity": qty,
                        "reorder_level": s["reorder_level"] if s["reorder_level"] is not None else prod_reorder.get(pid),
                        "reference_catalog_cost": prod_ref_cost.get(pid),
                    }

        mismatch_reasons: list[str] = []
        if cannot_auto_map:
            mismatch_reasons.append(f"Thiếu đơn vị UNKNOWN để gán địa điểm chưa ánh xạ: {sorted(unmapped_raw)}")

        for pid, item_qty in item_qty_by_pid.items():
            snap_qty = snapshot_sum_by_pid.get(pid, 0)
            if snap_qty > item_qty:
                mismatch_reasons.append(f"product_id={pid}: tổng snapshot ({snap_qty}) > inventory_items ({item_qty})")
            elif snap_qty < item_qty:
                residual = item_qty - snap_qty
                if unknown_loc is None:
                    mismatch_reasons.append(f"product_id={pid}: còn dư {residual} chưa gán kho và thiếu UNKNOWN")
                else:
                    loc_id = int(unknown_loc["id"])
                    unknown_bucket_qty += residual
                    snapshot_sum_by_pid[pid] = snap_qty + residual
                    key = (loc_id, pid)
                    if key in aggregated:
                        aggregated[key]["opening_quantity"] = int(aggregated[key]["opening_quantity"]) + residual  # type: ignore[arg-type]
                        aggregated[key]["mapping_status"] = "RESIDUAL_TO_UNKNOWN"
                    else:
                        aggregated[key] = {
                            "location_id": loc_id,
                            "product_id": pid,
                            "raw_snapshot_location": "CHUA_PHAN_BO_KHO",
                            "mapping_status": "RESIDUAL_TO_UNKNOWN",
                            "snapshot_date": max_snap_date,
                            "opening_quantity": residual,
                            "reorder_level": prod_reorder.get(pid),
                            "reference_catalog_cost": prod_ref_cost.get(pid),
                        }

        total_snapshot_qty = sum(snapshot_sum_by_pid.values())
        reconcile_ok = (not mismatch_reasons) and (total_snapshot_qty == total_item_qty) and bool(aggregated)

        cutover_pub = f"scut_{secrets.token_hex(10)}"
        cutover_code = f"CUT-{now.strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"
        distinct_locs = len({k[0] for k in aggregated})
        distinct_prods = len({k[1] for k in aggregated})

        run_row = bind.execute(
            sa.text(
                """
                INSERT INTO stock_cutover_runs (
                    public_id, source_namespace, cutover_code, status, reconcile_status,
                    snapshot_date, locations_count, products_count,
                    total_snapshot_qty, total_inventory_item_qty,
                    unmapped_locations_count, unknown_bucket_qty,
                    historical_sales_deducted, opening_cost_status,
                    notes, reconcile_summary_json,
                    staged_by_user_id, applied_by_user_id, staged_at, applied_at
                ) VALUES (
                    :public_id, :ns, :code, :status, :reconcile_status,
                    :snap_date, :locs_cnt, :prods_cnt,
                    :tot_snap, :tot_item,
                    :unmapped_cnt, :unknown_qty,
                    FALSE, 'UNVERIFIED_OPENING_COST',
                    :notes, :summary_json,
                    NULL, NULL, :now, :applied_at
                )
                RETURNING id
                """
            ),
            {
                "public_id": cutover_pub,
                "ns": ns,
                "code": cutover_code,
                "status": "APPLIED" if reconcile_ok else "STAGED",
                "reconcile_status": "RECONCILED_OK" if reconcile_ok else "MISMATCH_BLOCKED",
                "snap_date": max_snap_date,
                "locs_cnt": distinct_locs,
                "prods_cnt": distinct_prods,
                "tot_snap": total_snapshot_qty,
                "tot_item": total_item_qty,
                "unmapped_cnt": len(unmapped_raw),
                "unknown_qty": unknown_bucket_qty,
                "notes": (
                    "Khởi tạo mở sổ tồn kho tự động theo snapshot đã xác minh (không trừ doanh số lịch sử, không bịa giá vốn)."
                    if reconcile_ok
                    else "Cần rà soát đối soát chênh lệch trước khi áp dụng mở sổ."
                ),
                "summary_json": json.dumps(
                    {
                        "issues": mismatch_reasons,
                        "total_snapshot_qty": total_snapshot_qty,
                        "total_inventory_item_qty": total_item_qty,
                    },
                    ensure_ascii=False,
                ),
                "now": now,
                "applied_at": now if reconcile_ok else None,
            },
        ).scalar_one()

        for (loc_id, pid), entry in sorted(aggregated.items()):
            open_qty = int(entry["opening_quantity"])  # type: ignore[arg-type]
            bind.execute(
                sa.text(
                    """
                    INSERT INTO stock_cutover_lines (
                        cutover_run_id, source_namespace, product_id, location_id,
                        raw_snapshot_location, mapping_status, snapshot_date,
                        opening_quantity, reorder_level, unit_cost, reference_catalog_cost
                    ) VALUES (
                        :run_id, :ns, :pid, :loc_id,
                        :raw_loc, :map_status, :snap_date,
                        :open_qty, :reorder_lvl, NULL, :ref_cost
                    )
                    """
                ),
                {
                    "run_id": int(run_row),
                    "ns": ns,
                    "pid": pid,
                    "loc_id": loc_id,
                    "raw_loc": entry["raw_snapshot_location"],
                    "map_status": entry["mapping_status"],
                    "snap_date": entry["snapshot_date"],
                    "open_qty": open_qty,
                    "reorder_lvl": entry["reorder_level"],
                    "ref_cost": entry["reference_catalog_cost"],
                },
            )

            if reconcile_ok:
                bind.execute(
                    sa.text(
                        """
                        INSERT INTO stock_balances (
                            source_namespace, location_id, product_id,
                            opening_quantity, posted_movements_net, on_hand_quantity,
                            reserved_quantity, inbound_in_transit_quantity, outbound_in_transit_quantity,
                            reorder_level, cutover_snapshot_date, last_movement_at, updated_at
                        ) VALUES (
                            :ns, :loc_id, :pid,
                            :open_qty, 0, :open_qty,
                            0, 0, 0,
                            :reorder_lvl, :snap_date, :now, :now
                        )
                        """
                    ),
                    {
                        "ns": ns,
                        "loc_id": loc_id,
                        "pid": pid,
                        "open_qty": open_qty,
                        "reorder_lvl": entry["reorder_level"],
                        "snap_date": entry["snapshot_date"],
                        "now": now,
                    },
                )
                bind.execute(
                    sa.text(
                        """
                        INSERT INTO stock_ledger_entries (
                            public_id, source_namespace, location_id, product_id,
                            movement_type, quantity_before, quantity_delta, quantity_after,
                            unit_cost, cost_basis_status,
                            reference_doc_type, reference_doc_id, reference_code,
                            counterparty_location_id, reason, idempotency_key,
                            created_by_user_id, occurred_at, created_at
                        ) VALUES (
                            :pub_id, :ns, :loc_id, :pid,
                            'OPENING_CUTOVER', 0, :open_qty, :open_qty,
                            NULL, 'UNVERIFIED_OPENING_COST',
                            'CUTOVER', :ref_id, :ref_code,
                            NULL, :reason, :idemp,
                            NULL, :now, :now
                        )
                        """
                    ),
                    {
                        "pub_id": f"sled_{secrets.token_hex(10)}",
                        "ns": ns,
                        "loc_id": loc_id,
                        "pid": pid,
                        "open_qty": open_qty,
                        "ref_id": cutover_pub,
                        "ref_code": cutover_code,
                        "reason": f"Mở sổ tồn kho đầu kỳ theo snapshot ({entry['raw_snapshot_location']})"[:500],
                        "idemp": f"cut:{cutover_pub}:{loc_id}:{pid}"[:64],
                        "now": now,
                    },
                )


def upgrade() -> None:
    op.create_table(
        "stock_cutover_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("cutover_code", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("reconcile_status", sa.String(length=32), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=True),
        sa.Column("locations_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("products_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_snapshot_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_inventory_item_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("unmapped_locations_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("unknown_bucket_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("historical_sales_deducted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("opening_cost_status", sa.String(length=32), nullable=False, server_default=sa.text("'UNVERIFIED_OPENING_COST'")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("reconcile_summary_json", sa.Text(), nullable=True),
        sa.Column("staged_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("applied_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("staged_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("source_namespace", "cutover_code", name="uq_stock_cutover_runs_ns_code"),
        sa.CheckConstraint("status IN ('STAGED', 'APPLIED', 'CANCELLED')", name="ck_stock_cutover_runs_status"),
        sa.CheckConstraint("reconcile_status IN ('RECONCILED_OK', 'MISMATCH_BLOCKED')", name="ck_stock_cutover_runs_reconcile"),
        sa.CheckConstraint("locations_count >= 0", name="ck_stock_cutover_runs_loc_nonneg"),
        sa.CheckConstraint("products_count >= 0", name="ck_stock_cutover_runs_prod_nonneg"),
        sa.CheckConstraint("total_snapshot_qty >= 0", name="ck_stock_cutover_runs_snap_qty_nonneg"),
        sa.CheckConstraint("total_inventory_item_qty >= 0", name="ck_stock_cutover_runs_item_qty_nonneg"),
        sa.CheckConstraint("unmapped_locations_count >= 0", name="ck_stock_cutover_runs_unmapped_nonneg"),
        sa.CheckConstraint("unknown_bucket_qty >= 0", name="ck_stock_cutover_runs_unknown_nonneg"),
        sa.CheckConstraint("historical_sales_deducted IS FALSE", name="ck_stock_cutover_no_historical_sales_deduction"),
        sa.CheckConstraint("opening_cost_status IN ('UNVERIFIED_OPENING_COST')", name="ck_stock_cutover_opening_cost_status"),
    )
    op.create_index("ix_stock_cutover_runs_ns_status", "stock_cutover_runs", ["source_namespace", "status"])
    op.create_index(
        "uq_stock_cutover_single_applied",
        "stock_cutover_runs",
        ["source_namespace"],
        unique=True,
        postgresql_where=sa.text("status = 'APPLIED'"),
    )

    op.create_table(
        "stock_cutover_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("cutover_run_id", sa.BigInteger(), sa.ForeignKey("stock_cutover_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("raw_snapshot_location", sa.String(length=120), nullable=False),
        sa.Column("mapping_status", sa.String(length=32), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=True),
        sa.Column("opening_quantity", sa.Integer(), nullable=False),
        sa.Column("reorder_level", sa.Integer(), nullable=True),
        sa.Column("unit_cost", sa.Numeric(18, 2), nullable=True),
        sa.Column("reference_catalog_cost", sa.Numeric(18, 2), nullable=True),
        sa.UniqueConstraint("cutover_run_id", "location_id", "product_id", name="uq_stock_cutover_lines_run_loc_prod"),
        sa.CheckConstraint(
            "mapping_status IN ('VERIFIED_LOCATION', 'UNMAPPED_TO_UNKNOWN', 'RESIDUAL_TO_UNKNOWN')",
            name="ck_stock_cutover_lines_mapping",
        ),
        sa.CheckConstraint("opening_quantity >= 0", name="ck_stock_cutover_lines_qty_nonneg"),
        sa.CheckConstraint("reorder_level IS NULL OR reorder_level >= 0", name="ck_stock_cutover_lines_reorder_nonneg"),
        sa.CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="ck_stock_cutover_lines_cost_nonneg"),
        sa.CheckConstraint(
            "reference_catalog_cost IS NULL OR reference_catalog_cost >= 0",
            name="ck_stock_cutover_lines_ref_cost_nonneg",
        ),
    )
    op.create_index("ix_stock_cutover_lines_run_id", "stock_cutover_lines", ["cutover_run_id"])

    op.create_table(
        "stock_balances",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("opening_quantity", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("posted_movements_net", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("on_hand_quantity", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("reserved_quantity", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("inbound_in_transit_quantity", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("outbound_in_transit_quantity", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("reorder_level", sa.Integer(), nullable=True),
        sa.Column("cutover_snapshot_date", sa.Date(), nullable=True),
        sa.Column("last_movement_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_namespace", "location_id", "product_id", name="uq_stock_balances_ns_loc_prod"),
        sa.CheckConstraint("opening_quantity >= 0", name="ck_stock_balances_opening_nonneg"),
        sa.CheckConstraint("on_hand_quantity >= 0", name="ck_stock_balances_on_hand_nonneg"),
        sa.CheckConstraint("on_hand_quantity = opening_quantity + posted_movements_net", name="ck_stock_balances_equation"),
        sa.CheckConstraint("reserved_quantity >= 0 AND reserved_quantity <= on_hand_quantity", name="ck_stock_balances_reserved_bounds"),
        sa.CheckConstraint("inbound_in_transit_quantity >= 0", name="ck_stock_balances_inbound_nonneg"),
        sa.CheckConstraint("outbound_in_transit_quantity >= 0", name="ck_stock_balances_outbound_nonneg"),
        sa.CheckConstraint("reorder_level IS NULL OR reorder_level >= 0", name="ck_stock_balances_reorder_nonneg"),
    )
    op.create_index("ix_stock_balances_ns_loc", "stock_balances", ["source_namespace", "location_id"])
    op.create_index("ix_stock_balances_ns_prod", "stock_balances", ["source_namespace", "product_id"])

    op.create_table(
        "stock_ledger_entries",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("movement_type", sa.String(length=32), nullable=False),
        sa.Column("quantity_before", sa.Integer(), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("quantity_after", sa.Integer(), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 2), nullable=True),
        sa.Column("cost_basis_status", sa.String(length=32), nullable=False, server_default=sa.text("'NOT_APPLICABLE_NO_COST'")),
        sa.Column("reference_doc_type", sa.String(length=32), nullable=False),
        sa.Column("reference_doc_id", sa.String(length=40), nullable=False),
        sa.Column("reference_code", sa.String(length=48), nullable=False),
        sa.Column("counterparty_location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "movement_type IN ('OPENING_CUTOVER', 'STOCKTAKE_GAIN', 'STOCKTAKE_LOSS', 'TRANSFER_OUT', 'TRANSFER_IN', 'TRANSFER_RETURN_IN', 'DAMAGE_LOSS', 'DISCREPANCY_IN', 'DISCREPANCY_OUT', 'REVERSAL_IN', 'REVERSAL_OUT', 'LEGACY_ADJUSTMENT', 'SNAPSHOT_RECONCILE')",
            name="ck_stock_ledger_movement_type",
        ),
        sa.CheckConstraint("quantity_before >= 0", name="ck_stock_ledger_before_nonneg"),
        sa.CheckConstraint("quantity_after >= 0", name="ck_stock_ledger_after_nonneg"),
        sa.CheckConstraint("quantity_delta <> 0 OR movement_type = 'OPENING_CUTOVER'", name="ck_stock_ledger_delta_nonzero"),
        sa.CheckConstraint("quantity_after = quantity_before + quantity_delta", name="ck_stock_ledger_math"),
        sa.CheckConstraint("cost_basis_status IN ('UNVERIFIED_OPENING_COST', 'NOT_APPLICABLE_NO_COST')", name="ck_stock_ledger_cost_status"),
        sa.CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="ck_stock_ledger_unit_cost_nonneg"),
        sa.CheckConstraint(
            "reference_doc_type IN ('CUTOVER', 'STOCKTAKE', 'TRANSFER', 'TRANSFER_RECEIPT', 'ADJUSTMENT_DOC', 'LEGACY_ADJUSTMENT', 'INVENTORY_IMPORT')",
            name="ck_stock_ledger_ref_doc_type",
        ),
    )
    op.create_index(
        "ix_stock_ledger_ns_loc_prod_occurred",
        "stock_ledger_entries",
        ["source_namespace", "location_id", "product_id", "occurred_at", "id"],
    )
    op.create_index(
        "ix_stock_ledger_ns_ref",
        "stock_ledger_entries",
        ["source_namespace", "reference_doc_type", "reference_doc_id"],
    )
    op.create_index(
        "uq_stock_ledger_ns_loc_prod_idemp",
        "stock_ledger_entries",
        ["source_namespace", "location_id", "product_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "stocktake_sessions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("stocktake_code", sa.String(length=40), nullable=False),
        sa.Column("location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'DRAFT'")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("post_idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("posted_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("freeze_book_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_namespace", "stocktake_code", name="uq_stocktake_ns_code"),
        sa.CheckConstraint("status IN ('DRAFT', 'POSTED', 'CANCELLED')", name="ck_stocktake_sessions_status"),
    )
    op.create_index("ix_stocktake_ns_loc_created", "stocktake_sessions", ["source_namespace", "location_id", "created_at"])
    op.create_index(
        "uq_stocktake_ns_post_idemp",
        "stocktake_sessions",
        ["source_namespace", "post_idempotency_key"],
        unique=True,
        postgresql_where=sa.text("post_idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "stocktake_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("stocktake_id", sa.BigInteger(), sa.ForeignKey("stocktake_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("book_quantity", sa.Integer(), nullable=False),
        sa.Column("counted_quantity", sa.Integer(), nullable=False),
        sa.Column("variance_quantity", sa.Integer(), nullable=False),
        sa.Column("posted_delta", sa.Integer(), nullable=True),
        sa.Column("line_note", sa.String(length=300), nullable=True),
        sa.UniqueConstraint("stocktake_id", "product_id", name="uq_stocktake_lines_sess_prod"),
        sa.CheckConstraint("book_quantity >= 0", name="ck_stocktake_lines_book_nonneg"),
        sa.CheckConstraint("counted_quantity >= 0", name="ck_stocktake_lines_counted_nonneg"),
        sa.CheckConstraint("variance_quantity = counted_quantity - book_quantity", name="ck_stocktake_lines_variance_math"),
    )

    op.create_table(
        "stock_transfers",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("transfer_code", sa.String(length=40), nullable=False),
        sa.Column("source_location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("destination_location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'DRAFT'")),
        sa.Column("dispatch_idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("dispatched_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_namespace", "transfer_code", name="uq_stock_transfers_ns_code"),
        sa.CheckConstraint("source_location_id <> destination_location_id", name="ck_stock_transfers_distinct_locs"),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'IN_TRANSIT', 'PARTIALLY_RECEIVED', 'RECEIVED', 'CANCELLED')",
            name="ck_stock_transfers_status",
        ),
    )
    op.create_index("ix_stock_transfers_ns_status", "stock_transfers", ["source_namespace", "status", "created_at"])
    op.create_index(
        "uq_stock_transfers_ns_dispatch_idemp",
        "stock_transfers",
        ["source_namespace", "dispatch_idempotency_key"],
        unique=True,
        postgresql_where=sa.text("dispatch_idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "stock_transfer_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("transfer_id", sa.BigInteger(), sa.ForeignKey("stock_transfers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requested_qty", sa.Integer(), nullable=False),
        sa.Column("dispatched_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("received_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("returned_to_source_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("transit_loss_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("line_note", sa.String(length=300), nullable=True),
        sa.UniqueConstraint("transfer_id", "product_id", name="uq_stock_transfer_lines_trf_prod"),
        sa.CheckConstraint("requested_qty > 0", name="ck_stock_transfer_lines_req_pos"),
        sa.CheckConstraint("dispatched_qty >= 0", name="ck_stock_transfer_lines_disp_nonneg"),
        sa.CheckConstraint("received_qty >= 0", name="ck_stock_transfer_lines_recv_nonneg"),
        sa.CheckConstraint("returned_to_source_qty >= 0", name="ck_stock_transfer_lines_ret_nonneg"),
        sa.CheckConstraint("transit_loss_qty >= 0", name="ck_stock_transfer_lines_loss_nonneg"),
        sa.CheckConstraint(
            "received_qty + returned_to_source_qty + transit_loss_qty <= dispatched_qty",
            name="ck_stock_transfer_lines_resolved_le_dispatched",
        ),
    )

    op.create_table(
        "stock_transfer_receipts",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("receipt_code", sa.String(length=40), nullable=False),
        sa.Column("transfer_id", sa.BigInteger(), sa.ForeignKey("stock_transfers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("destination_location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("received_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_namespace", "receipt_code", name="uq_stock_trf_receipts_ns_code"),
    )
    op.create_index("ix_stock_trf_receipts_trf", "stock_transfer_receipts", ["transfer_id", "received_at"])
    op.create_index(
        "uq_stock_trf_receipts_trf_idemp",
        "stock_transfer_receipts",
        ["transfer_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "stock_transfer_receipt_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("receipt_id", sa.BigInteger(), sa.ForeignKey("stock_transfer_receipts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("transfer_line_id", sa.BigInteger(), sa.ForeignKey("stock_transfer_lines.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("received_qty", sa.Integer(), nullable=False),
        sa.Column("discrepancy_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("discrepancy_resolution", sa.String(length=32), nullable=True),
        sa.Column("discrepancy_reason", sa.String(length=300), nullable=True),
        sa.Column("linked_adjustment_doc_id", sa.String(length=32), nullable=True),
        sa.CheckConstraint("received_qty >= 0", name="ck_stock_trf_recv_lines_recv_nonneg"),
        sa.CheckConstraint("discrepancy_qty >= 0", name="ck_stock_trf_recv_lines_disc_nonneg"),
        sa.CheckConstraint("received_qty + discrepancy_qty > 0", name="ck_stock_trf_recv_lines_any_pos"),
        sa.CheckConstraint(
            "discrepancy_resolution IS NULL OR discrepancy_resolution IN ('WRITE_OFF_TRANSIT_LOSS', 'RETURN_TO_SOURCE')",
            name="ck_stock_trf_recv_lines_resolution",
        ),
        sa.CheckConstraint(
            "(discrepancy_qty = 0 AND discrepancy_resolution IS NULL) OR (discrepancy_qty > 0 AND discrepancy_resolution IS NOT NULL)",
            name="ck_stock_trf_recv_lines_disc_consistent",
        ),
    )

    op.create_table(
        "stock_adjustment_docs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("doc_code", sa.String(length=40), nullable=False),
        sa.Column("doc_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'POSTED'")),
        sa.Column("location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reverses_doc_id", sa.BigInteger(), sa.ForeignKey("stock_adjustment_docs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reversed_by_doc_id", sa.BigInteger(), sa.ForeignKey("stock_adjustment_docs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("source_namespace", "doc_code", name="uq_stock_adj_docs_ns_code"),
        sa.CheckConstraint(
            "doc_type IN ('DAMAGE_WRITE_OFF', 'DISCREPANCY_ADJUSTMENT', 'TRANSIT_DISCREPANCY_WRITE_OFF', 'REVERSAL')",
            name="ck_stock_adj_docs_type",
        ),
        sa.CheckConstraint("status IN ('POSTED', 'REVERSED')", name="ck_stock_adj_docs_status"),
    )
    op.create_index("ix_stock_adj_docs_ns_loc_created", "stock_adjustment_docs", ["source_namespace", "location_id", "created_at"])
    op.create_index(
        "uq_stock_adj_docs_ns_idemp",
        "stock_adjustment_docs",
        ["source_namespace", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "stock_adjustment_doc_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("doc_id", sa.BigInteger(), sa.ForeignKey("stock_adjustment_docs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quantity_before", sa.Integer(), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("quantity_after", sa.Integer(), nullable=False),
        sa.Column("line_reason", sa.String(length=300), nullable=True),
        sa.UniqueConstraint("doc_id", "product_id", name="uq_stock_adj_doc_lines_doc_prod"),
        sa.CheckConstraint("quantity_before >= 0", name="ck_stock_adj_doc_lines_before_nonneg"),
        sa.CheckConstraint("quantity_delta <> 0", name="ck_stock_adj_doc_lines_delta_nonzero"),
        sa.CheckConstraint("quantity_after >= 0", name="ck_stock_adj_doc_lines_after_nonneg"),
        sa.CheckConstraint("quantity_after = quantity_before + quantity_delta", name="ck_stock_adj_doc_lines_math"),
    )

    _bootstrap_opening_cutovers(op.get_bind())


def downgrade() -> None:
    op.drop_table("stock_adjustment_doc_lines")
    op.drop_index("uq_stock_adj_docs_ns_idemp", table_name="stock_adjustment_docs")
    op.drop_index("ix_stock_adj_docs_ns_loc_created", table_name="stock_adjustment_docs")
    op.drop_table("stock_adjustment_docs")

    op.drop_table("stock_transfer_receipt_lines")
    op.drop_index("uq_stock_trf_receipts_trf_idemp", table_name="stock_transfer_receipts")
    op.drop_index("ix_stock_trf_receipts_trf", table_name="stock_transfer_receipts")
    op.drop_table("stock_transfer_receipts")

    op.drop_table("stock_transfer_lines")
    op.drop_index("uq_stock_transfers_ns_dispatch_idemp", table_name="stock_transfers")
    op.drop_index("ix_stock_transfers_ns_status", table_name="stock_transfers")
    op.drop_table("stock_transfers")

    op.drop_table("stocktake_lines")
    op.drop_index("uq_stocktake_ns_post_idemp", table_name="stocktake_sessions")
    op.drop_index("ix_stocktake_ns_loc_created", table_name="stocktake_sessions")
    op.drop_table("stocktake_sessions")

    op.drop_index("uq_stock_ledger_ns_loc_prod_idemp", table_name="stock_ledger_entries")
    op.drop_index("ix_stock_ledger_ns_ref", table_name="stock_ledger_entries")
    op.drop_index("ix_stock_ledger_ns_loc_prod_occurred", table_name="stock_ledger_entries")
    op.drop_table("stock_ledger_entries")

    op.drop_index("ix_stock_balances_ns_prod", table_name="stock_balances")
    op.drop_index("ix_stock_balances_ns_loc", table_name="stock_balances")
    op.drop_table("stock_balances")

    op.drop_index("ix_stock_cutover_lines_run_id", table_name="stock_cutover_lines")
    op.drop_table("stock_cutover_lines")

    op.drop_index("uq_stock_cutover_single_applied", table_name="stock_cutover_runs")
    op.drop_index("ix_stock_cutover_runs_ns_status", table_name="stock_cutover_runs")
    op.drop_table("stock_cutover_runs")
