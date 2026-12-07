"""Normalized 3NF ORM models for optional customer profiles, isolated PII vault, order links, and privacy governance (CUSTOMER-38)."""

from __future__ import annotations

from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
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


class CustomerPrivacyPolicy(Base):
    """Per-namespace customer data retention, masking, and RFM/inactivity window policy."""

    __tablename__ = "customer_privacy_policies"
    __table_args__ = (
        UniqueConstraint("source_namespace", name="uq_cust_priv_policies_ns"),
        CheckConstraint(
            "inactive_pii_retention_days >= 30 AND inactive_pii_retention_days <= 3650",
            name="ck_cust_priv_policies_ret_bounds",
        ),
        CheckConstraint(
            "rfm_window_days IN (90, 180, 365, 730)",
            name="ck_cust_priv_policies_rfm_win",
        ),
        CheckConstraint(
            "at_risk_inactivity_days >= 7 AND at_risk_inactivity_days <= 365",
            name="ck_cust_priv_policies_at_risk_bounds",
        ),
        CheckConstraint(
            "lapsed_inactivity_days > at_risk_inactivity_days AND lapsed_inactivity_days <= 1095",
            name="ck_cust_priv_policies_lapsed_bounds",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    inactive_pii_retention_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=365,
        server_default=sa.text("365"),
    )
    rfm_window_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=365,
        server_default=sa.text("365"),
    )
    at_risk_inactivity_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=60,
        server_default=sa.text("60"),
    )
    lapsed_inactivity_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=120,
        server_default=sa.text("120"),
    )
    mask_pii_by_default: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    allow_behavioral_segmentation: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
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


class CustomerProfile(Base):
    """Optional customer record separated from PII so anonymous retail sales remain 100% frictionless."""

    __tablename__ = "customer_profiles"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "external_customer_ref",
            name="uq_customer_profiles_ns_ext_ref",
        ),
        UniqueConstraint(
            "source_namespace",
            "customer_code",
            name="uq_customer_profiles_ns_code",
        ),
        CheckConstraint(
            "privacy_status IN ('ACTIVE', 'OPTED_OUT_ANALYTICS', 'ANONYMIZED')",
            name="ck_customer_profiles_privacy_status",
        ),
        CheckConstraint(
            "consent_status IN ('TRANSACTIONAL_ONLY', 'ANALYTICS_OPT_IN', 'OPTED_OUT', 'ANONYMIZED_ERASED')",
            name="ck_customer_profiles_consent_status",
        ),
        CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_customer_profiles_classification",
        ),
        CheckConstraint(
            "profile_origin IN ('MANUAL_REGISTRATION', 'OPERATIONAL_POS_AUTO_REF', 'CSV_RESEARCH_IMPORT')",
            name="ck_customer_profiles_origin",
        ),
        Index("ix_customer_profiles_ns_privacy", "source_namespace", "privacy_status", "id"),
        Index("ix_customer_profiles_ns_home_loc", "source_namespace", "home_location_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_code: Mapped[str] = mapped_column(String(32), nullable=False)
    external_customer_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    home_location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    acquisition_channel: Mapped[str | None] = mapped_column(String(120), nullable=True)
    privacy_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
    )
    consent_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="ANALYTICS_OPT_IN",
        server_default=sa.text("'ANALYTICS_OPT_IN'"),
    )
    data_classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="DEMO_SYNTHETIC_DATA",
        server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
    )
    profile_origin: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="MANUAL_REGISTRATION",
        server_default=sa.text("'MANUAL_REGISTRATION'"),
    )
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    opted_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    anonymized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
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

    pii_identity: Mapped[CustomerPiiIdentity | None] = relationship(
        back_populates="customer",
        uselist=False,
        cascade="all, delete-orphan",
    )
    order_links: Mapped[list[CustomerOrderLink]] = relationship(
        back_populates="customer",
        cascade="all, delete-orphan",
    )


class CustomerPiiIdentity(Base):
    """Physically isolated 1:1 PII vault — never joined by analytics, RFM, cohort, or AI services."""

    __tablename__ = "customer_pii_identities"
    __table_args__ = (
        UniqueConstraint("customer_id", name="uq_customer_pii_customer_id"),
        Index("ix_customer_pii_ns", "source_namespace"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    phone_masked: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    email_masked: Mapped[str | None] = mapped_column(String(160), nullable=True)
    address_region: Mapped[str | None] = mapped_column(String(160), nullable=True)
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

    customer: Mapped[CustomerProfile] = relationship(back_populates="pii_identity")


class CustomerOrderLink(Base):
    """3NF attribution linking an identified customer to a SalesOrder and/or OperationalSaleOrder."""

    __tablename__ = "customer_order_links"
    __table_args__ = (
        UniqueConstraint("sales_order_id", name="uq_cust_order_links_sales_order"),
        UniqueConstraint("operational_sale_id", name="uq_cust_order_links_op_sale"),
        CheckConstraint(
            "link_source IN ('OPERATIONAL_POS_REF', 'EXPLICIT_CSV_IMPORT', 'MANUAL_VERIFIED_LINK')",
            name="ck_cust_order_links_source",
        ),
        CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_cust_order_links_classification",
        ),
        CheckConstraint(
            "sales_order_id IS NOT NULL OR operational_sale_id IS NOT NULL",
            name="ck_cust_order_links_has_target",
        ),
        Index("ix_cust_order_links_ns_cust", "source_namespace", "customer_id"),
        Index("ix_cust_order_links_ns_loc", "source_namespace", "location_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("customer_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    sales_order_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("sales_orders.id", ondelete="CASCADE"),
        nullable=True,
    )
    operational_sale_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("operational_sale_orders.id", ondelete="CASCADE"),
        nullable=True,
    )
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    link_source: Mapped[str] = mapped_column(String(32), nullable=False)
    data_classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="DEMO_SYNTHETIC_DATA",
        server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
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

    customer: Mapped[CustomerProfile] = relationship(back_populates="order_links")


class CustomerPrivacyEvent(Base):
    """Append-only PII-free audit event log for customer consent, anonymization, and retention runs."""

    __tablename__ = "customer_privacy_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('PROFILE_CREATED', 'PROFILE_UPDATED', 'PII_REVEALED', 'OPT_OUT_ANALYTICS', "
            "'OPT_IN_ANALYTICS', 'ANONYMIZED_PII', 'RETENTION_POLICY_UPDATED', "
            "'RETENTION_PURGE_DRY_RUN', 'RETENTION_PURGE_EXECUTED', 'EXPLICIT_LINKS_IMPORTED')",
            name="ck_cust_priv_events_type",
        ),
        CheckConstraint("affected_count >= 0", name="ck_cust_priv_events_count_nonneg"),
        Index("ix_cust_priv_events_ns_created", "source_namespace", "created_at", "id"),
        Index("ix_cust_priv_events_cust_id", "customer_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("customer_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    customer_code_snapshot: Mapped[str | None] = mapped_column(String(32), nullable=True)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    reason_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    affected_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
    )
    scrubbed_metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_user_id: Mapped[int | None] = mapped_column(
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
