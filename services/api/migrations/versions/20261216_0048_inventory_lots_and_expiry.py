"""Add inventory_lots and inventory_lot_movements tables for lot & expiry tracking (BUSINESS-ADVISOR).

Revision ID: 20261216_0048
Revises: 20261216_0047
Create Date: 2026-12-14 16:00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261216_0048"
down_revision = "20261216_0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventory_lots",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.BigInteger(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("lot_code", sa.String(length=64), nullable=False),
        sa.Column("manufactured_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column(
            "expiry_date_type",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'EXPIRY'"),
        ),
        sa.Column("received_date", sa.Date(), nullable=False),
        sa.Column("initial_quantity", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("remaining_quantity", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "quarantined_quantity",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.Column(
            "source_type",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'OPENING_ASSIGNMENT'"),
        ),
        sa.Column("source_ref_id", sa.String(length=64), nullable=True),
        sa.Column("idempotency_key", sa.String(length=80), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("last_inspected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "updated_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "source_namespace",
            "location_id",
            "product_id",
            "lot_code",
            name="uq_inventory_lots_ns_loc_prod_code",
        ),
        sa.CheckConstraint(
            "expiry_date_type IN ('EXPIRY', 'BEST_BEFORE', 'NONE')",
            name="ck_inventory_lots_expiry_type",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'QUARANTINED', 'DEPLETED', 'EXPIRED_BLOCKED')",
            name="ck_inventory_lots_status",
        ),
        sa.CheckConstraint(
            "source_type IN ('MANUAL_ENTRY', 'CSV_IMPORT', 'PURCHASE_RECEIPT', 'OPENING_ASSIGNMENT')",
            name="ck_inventory_lots_source_type",
        ),
        sa.CheckConstraint("initial_quantity >= 0", name="ck_inventory_lots_initial_nonneg"),
        sa.CheckConstraint("remaining_quantity >= 0", name="ck_inventory_lots_remaining_nonneg"),
        sa.CheckConstraint(
            "quarantined_quantity >= 0 AND quarantined_quantity <= remaining_quantity",
            name="ck_inventory_lots_quarantined_bounds",
        ),
        sa.CheckConstraint(
            "manufactured_date IS NULL OR expiry_date IS NULL OR manufactured_date <= expiry_date",
            name="ck_inventory_lots_mfg_le_expiry",
        ),
    )
    op.create_index(
        "uq_inventory_lots_ns_idempotency",
        "inventory_lots",
        ["source_namespace", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "ix_inventory_lots_ns_expiry",
        "inventory_lots",
        ["source_namespace", "expiry_date"],
    )
    op.create_index(
        "ix_inventory_lots_ns_loc_prod",
        "inventory_lots",
        ["source_namespace", "location_id", "product_id"],
    )
    op.create_index(
        "ix_inventory_lots_ns_status",
        "inventory_lots",
        ["source_namespace", "status"],
    )

    op.create_table(
        "inventory_lot_movements",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "lot_id",
            sa.BigInteger(),
            sa.ForeignKey("inventory_lots.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "stock_ledger_entry_id",
            sa.BigInteger(),
            sa.ForeignKey("stock_ledger_entries.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("movement_type", sa.String(length=32), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("remaining_after", sa.Integer(), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "movement_type IN ("
            "'LOT_RECEIPT', 'LOT_ASSIGN_EXISTING', 'FEFO_SALE_ALLOCATION', "
            "'LOT_ADJUSTMENT', 'LOT_TRANSFER_OUT', 'LOT_TRANSFER_IN', "
            "'LOT_RETURN_RESTOCK', 'LOT_QUARANTINE', 'LOT_UNQUARANTINE', 'LOT_INSPECTION'"
            ")",
            name="ck_inventory_lot_movements_type",
        ),
        sa.CheckConstraint("remaining_after >= 0", name="ck_inventory_lot_movements_rem_nonneg"),
    )
    op.create_index(
        "ix_inventory_lot_movements_lot_created",
        "inventory_lot_movements",
        ["lot_id", "created_at"],
    )
    op.create_index(
        "ix_inventory_lot_movements_ns_created",
        "inventory_lot_movements",
        ["source_namespace", "created_at"],
    )
    op.create_index(
        "ix_inventory_lot_movements_ledger_id",
        "inventory_lot_movements",
        ["stock_ledger_entry_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_inventory_lot_movements_ledger_id", table_name="inventory_lot_movements")
    op.drop_index("ix_inventory_lot_movements_ns_created", table_name="inventory_lot_movements")
    op.drop_index("ix_inventory_lot_movements_lot_created", table_name="inventory_lot_movements")
    op.drop_table("inventory_lot_movements")

    op.drop_index("ix_inventory_lots_ns_status", table_name="inventory_lots")
    op.drop_index("ix_inventory_lots_ns_loc_prod", table_name="inventory_lots")
    op.drop_index("ix_inventory_lots_ns_expiry", table_name="inventory_lots")
    op.drop_index("uq_inventory_lots_ns_idempotency", table_name="inventory_lots")
    op.drop_table("inventory_lots")
