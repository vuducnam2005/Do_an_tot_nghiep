from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class OrganizationProfile(Base):
    """Per-source-namespace organization configuration, timezone, currency, and calendar policy."""

    __tablename__ = "organization_profiles"
    __table_args__ = (
        UniqueConstraint("source_namespace", name="uq_org_profiles_namespace"),
        CheckConstraint(
            "reporting_calendar IN ('GREGORIAN', 'RETAIL_7DAY')",
            name="ck_org_profiles_calendar",
        ),
        CheckConstraint(
            "fiscal_year_start_month BETWEEN 1 AND 12",
            name="ck_org_profiles_fiscal_month",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    business_name: Mapped[str] = mapped_column(String(160), nullable=False)
    default_timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="Asia/Ho_Chi_Minh",
        server_default=sa.text("'Asia/Ho_Chi_Minh'"),
    )
    default_currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )
    reporting_calendar: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="RETAIL_7DAY",
        server_default=sa.text("'RETAIL_7DAY'"),
    )
    fiscal_year_start_month: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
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


class OrgLocation(Base):
    """Canonical organizational unit (store, warehouse, online hub, or system UNKNOWN bucket)."""

    __tablename__ = "org_locations"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "location_code",
            name="uq_org_locations_ns_code",
        ),
        UniqueConstraint(
            "source_namespace",
            "location_name",
            name="uq_org_locations_ns_name",
        ),
        CheckConstraint(
            "location_type IN ('STORE', 'WAREHOUSE', 'ONLINE', 'UNKNOWN')",
            name="ck_org_locations_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE', 'ARCHIVED')",
            name="ck_org_locations_status",
        ),
        CheckConstraint(
            "geo_verification_status IN ('UNVERIFIED', 'PENDING_VERIFICATION', 'VERIFIED', 'MANUAL_REVIEW_REQUIRED', 'PENDING_VIETMAP_VERIFICATION', 'VERIFIED_VIETMAP')",
            name="ck_org_locations_geo_status",
        ),
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
            name="ck_org_locations_coords_valid",
        ),
        Index("ix_org_locations_ns_status", "source_namespace", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    location_code: Mapped[str] = mapped_column(String(64), nullable=False)
    location_name: Mapped[str] = mapped_column(String(120), nullable=False)
    location_type: Mapped[str] = mapped_column(String(24), nullable=False, default="STORE")
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
    )
    region_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    normalized_address: Mapped[str | None] = mapped_column(String(320), nullable=True)
    ward_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    district_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    city_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7), nullable=True)
    vietmap_ref_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    geo_verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="UNVERIFIED",
        server_default=sa.text("'UNVERIFIED'"),
    )
    geo_verification_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    geo_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    geo_match_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_project_configured_proposal: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="Asia/Ho_Chi_Minh",
        server_default=sa.text("'Asia/Ho_Chi_Minh'"),
    )
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )
    is_system_unknown: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    legacy_inventory_location: Mapped[str | None] = mapped_column(String(120), nullable=True)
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

    channel_mappings: Mapped[list[OrgChannelLocationMapping]] = relationship(
        back_populates="location",
    )
    memberships: Mapped[list[UserLocationMembership]] = relationship(
        back_populates="location",
        cascade="all, delete-orphan",
    )


class OrgChannelLocationMapping(Base):
    """Explicit lineage-preserving mapping from legacy sales.channel values to OrgLocation."""

    __tablename__ = "org_channel_location_mappings"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "legacy_channel",
            name="uq_org_channel_mappings_ns_channel",
        ),
        CheckConstraint(
            "mapping_status IN ('VERIFIED', 'UNMAPPED', 'CONFLICT')",
            name="ck_org_channel_mappings_status",
        ),
        Index("ix_org_channel_mappings_loc_id", "location_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    legacy_channel: Mapped[str] = mapped_column(String(120), nullable=False)
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mapping_status: Mapped[str] = mapped_column(String(24), nullable=False, default="UNMAPPED")
    confidence_basis: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="LEGACY_CHANNEL_NOT_STORE",
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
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

    location: Mapped[OrgLocation] = relationship(back_populates="channel_mappings")


class OrgBusinessCalendarDay(Base):
    """Explicit operating calendar exception/holiday entry (org-wide or per-location)."""

    __tablename__ = "org_business_calendar_days"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "location_id",
            "calendar_date",
            name="uq_org_cal_ns_loc_date",
        ),
        Index(
            "uq_org_cal_org_wide_ns_date",
            "source_namespace",
            "calendar_date",
            unique=True,
            postgresql_where=sa.text("location_id IS NULL"),
        ),
        CheckConstraint(
            "day_status IN ('OPEN', 'CLOSED', 'HOLIDAY', 'HALF_DAY')",
            name="ck_org_cal_day_status",
        ),
        Index("ix_org_cal_ns_date", "source_namespace", "calendar_date"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="CASCADE"),
        nullable=True,
    )
    calendar_date: Mapped[date] = mapped_column(Date, nullable=False)
    day_status: Mapped[str] = mapped_column(String(24), nullable=False)
    label: Mapped[str | None] = mapped_column(String(120), nullable=True)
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


class UserLocationMembership(Base):
    """Explicit per-user, per-location membership enforcing deny-by-default data scope."""

    __tablename__ = "user_location_memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "location_id", name="uq_user_location_membership"),
        Index("ix_user_location_memberships_user_active", "user_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    granted_by_user_id: Mapped[int | None] = mapped_column(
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

    location: Mapped[OrgLocation] = relationship(back_populates="memberships")


class UserOrgPreference(Base):
    """Per-user saved active store selection within a source_namespace."""

    __tablename__ = "user_org_preferences"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "source_namespace",
            name="uq_user_org_pref_user_ns",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    selected_location_public_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )
