"""Durable sandbox attempts; never mutate POS payment, inventory or BI totals."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class VnpaySandboxAttempt(Base):
    __tablename__ = "vnpay_sandbox_attempts"
    __table_args__ = (
        UniqueConstraint("source_namespace", "sale_order_id", "idempotency_key", name="uq_vnps_sale_idempotency"),
        UniqueConstraint("reference", name="uq_vnps_reference"),
        CheckConstraint("amount_vnd > 0 AND amount_vnd <= 9999999999", name="ck_vnps_amount"),
        CheckConstraint("status IN ('PENDING', 'SUCCEEDED', 'FAILED', 'REQUIRES_REVIEW')", name="ck_vnps_status"),
        Index("ix_vnps_sale", "sale_order_id"),
        Index("uq_vnps_provider_transaction", "merchant_code", "provider_transaction_no", unique=True,
              postgresql_where=text("provider_transaction_no IS NOT NULL")),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    sale_order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("operational_sale_orders.id", ondelete="RESTRICT"), nullable=False)
    created_by_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="RESTRICT"), nullable=False)
    reference: Mapped[str] = mapped_column(String(40), nullable=False)
    merchant_code: Mapped[str] = mapped_column(String(8), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    amount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    bank_code: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    review_reason: Mapped[str | None] = mapped_column(String(40))
    provider_transaction_no: Mapped[str | None] = mapped_column(String(15))
    response_code: Mapped[str | None] = mapped_column(String(2))
    transaction_status: Mapped[str | None] = mapped_column(String(2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
