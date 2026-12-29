"""Inventory lot & expiry tracking ORM models (BUSINESS-ADVISOR, additive migration 20261216_0048)."""

from __future__ import annotations

from datetime import date, datetime, timezone

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class InventoryLot(Base):
    """Per-(namespace, location, product, lot_code) lot tracking with expiry & reconciliation bounds."""

    __tablename__ = "inventory_lots"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "location_id",
            "product_id",
            "lot_code",
            name="uq_inventory_lots_ns_loc_prod_code",
        ),
        Index(
            "uq_inventory_lots_ns_idempotency",
            "source_namespace",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        ),
        CheckConstraint(
            "expiry_date_type IN ('EXPIRY', 'BEST_BEFORE', 'NONE')",
            name="ck_inventory_lots_expiry_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'QUARANTINED', 'DEPLETED', 'EXPIRED_BLOCKED')",
            name="ck_inventory_lots_status",
        ),
        CheckConstraint(
            "source_type IN ('MANUAL_ENTRY', 'CSV_IMPORT', 'PURCHASE_RECEIPT', 'OPENING_ASSIGNMENT', "
            "'TRANSFER_RECEIPT', 'CUSTOMER_RETURN')",
            name="ck_inventory_lots_source_type",
        ),
        CheckConstraint("initial_quantity >= 0", name="ck_inventory_lots_initial_nonneg"),
        CheckConstraint("remaining_quantity >= 0", name="ck_inventory_lots_remaining_nonneg"),
        CheckConstraint(
            "quarantined_quantity >= 0 AND quarantined_quantity <= remaining_quantity",
            name="ck_inventory_lots_quarantined_bounds",
        ),
        CheckConstraint(
            "manufactured_date IS NULL OR expiry_date IS NULL OR manufactured_date <= expiry_date",
            name="ck_inventory_lots_mfg_le_expiry",
        ),
        Index("ix_inventory_lots_ns_expiry", "source_namespace", "expiry_date"),
        Index("ix_inventory_lots_ns_loc_prod", "source_namespace", "location_id", "product_id"),
        Index("ix_inventory_lots_ns_status", "source_namespace", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    lot_code: Mapped[str] = mapped_column(String(64), nullable=False)
    manufactured_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="EXPIRY",
        server_default=sa.text("'EXPIRY'"),
    )
    received_date: Mapped[date] = mapped_column(Date, nullable=False)
    initial_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    remaining_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quarantined_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
    )
    source_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="OPENING_ASSIGNMENT",
        server_default=sa.text("'OPENING_ASSIGNMENT'"),
    )
    source_ref_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    last_inspected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    movements: Mapped[list[InventoryLotMovement]] = relationship(
        back_populates="lot",
        cascade="all, delete-orphan",
        order_by="InventoryLotMovement.id.desc()",
    )


class InventoryLotMovement(Base):
    """Append-only movement ledger linking inventory lot changes to stock_ledger_entries."""

    __tablename__ = "inventory_lot_movements"
    __table_args__ = (
        CheckConstraint(
            "movement_type IN ("
            "'LOT_RECEIPT', 'LOT_ASSIGN_EXISTING', 'FEFO_SALE_ALLOCATION', "
            "'LOT_ADJUSTMENT', 'LOT_TRANSFER_OUT', 'LOT_TRANSFER_IN', 'LOT_TRANSFER_RETURN', 'LOT_SUPPLIER_RETURN', "
            "'LOT_RETURN_RESTOCK', 'LOT_RETURN_QUARANTINE', "
            "'LOT_QUARANTINE', 'LOT_UNQUARANTINE', 'LOT_INSPECTION'"
            ")",
            name="ck_inventory_lot_movements_type",
        ),
        CheckConstraint("remaining_after >= 0", name="ck_inventory_lot_movements_rem_nonneg"),
        Index("ix_inventory_lot_movements_lot_created", "lot_id", "created_at"),
        Index("ix_inventory_lot_movements_ns_created", "source_namespace", "created_at"),
        Index("ix_inventory_lot_movements_ledger_id", "stock_ledger_entry_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    lot_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("inventory_lots.id", ondelete="CASCADE"),
        nullable=False,
    )
    stock_ledger_entry_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("stock_ledger_entries.id", ondelete="SET NULL"),
        nullable=True,
    )
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    # Part of `quantity_delta` that was in quarantine.
    quarantined_delta: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=sa.text("0"))
    remaining_after: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    lot: Mapped[InventoryLot] = relationship(back_populates="movements")
