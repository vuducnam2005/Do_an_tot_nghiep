from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class WhatIfScenario(Base):
    """Saved price-volume what-if scenario metadata, ACL policy, and pinned snapshot pointer."""

    __tablename__ = "what_if_scenarios"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "owner_user_id",
            "scenario_name",
            name="uq_what_if_scenarios_owner_name",
        ),
        CheckConstraint(
            "scenario_type IN ('PRICE_VOLUME_REVENUE')",
            name="ck_what_if_scenarios_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_what_if_scenarios_status",
        ),
        CheckConstraint(
            "share_mode IN ('PRIVATE', 'ROLES', 'USERS')",
            name="ck_what_if_scenarios_share_mode",
        ),
        CheckConstraint(
            "scope_mode IN ('ALL_LOCATIONS', 'SCOPED')",
            name="ck_what_if_scenarios_scope_mode",
        ),
        CheckConstraint(
            "current_version >= 1",
            name="ck_what_if_scenarios_ver_pos",
        ),
        Index(
            "ix_what_if_scenarios_ns_status_owner",
            "source_namespace",
            "status",
            "owner_user_id",
        ),
        Index(
            "ix_what_if_scenarios_ns_snap",
            "source_namespace",
            "pinned_snapshot_id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    scenario_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    scenario_type: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="PRICE_VOLUME_REVENUE",
        server_default=text("'PRICE_VOLUME_REVENUE'"),
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="ACTIVE",
        server_default=text("'ACTIVE'"),
    )
    share_mode: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="PRIVATE",
        server_default=text("'PRIVATE'"),
    )
    shared_roles_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=text("'[]'"),
    )
    shared_user_ids_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=text("'[]'"),
    )
    location_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    scope_mode: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ALL_LOCATIONS",
        server_default=text("'ALL_LOCATIONS'"),
    )
    pinned_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pinned_gold_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pinned_source_fingerprint: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )
    data_classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="DEMO_SYNTHETIC_DATA",
        server_default=text("'DEMO_SYNTHETIC_DATA'"),
    )
    origin_surface: Mapped[str | None] = mapped_column(String(64), nullable=True)
    origin_context_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    current_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )

    versions: Mapped[list[WhatIfScenarioVersion]] = relationship(
        "WhatIfScenarioVersion",
        back_populates="scenario",
        cascade="all, delete-orphan",
        order_by="WhatIfScenarioVersion.version_number.desc()",
    )


class WhatIfScenarioVersion(Base):
    """Immutable frozen snapshot of scenario assumptions, baseline, and deterministic outputs."""

    __tablename__ = "what_if_scenario_versions"
    __table_args__ = (
        UniqueConstraint(
            "scenario_id",
            "version_number",
            name="uq_what_if_scenario_versions_num",
        ),
        CheckConstraint(
            "version_number >= 1",
            name="ck_what_if_scenario_versions_num_pos",
        ),
        Index(
            "ix_what_if_scenario_versions_scen_ver",
            "scenario_id",
            "version_number",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    scenario_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("what_if_scenarios.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    pinned_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    filters_json: Mapped[str] = mapped_column(Text, nullable=False)
    parameters_json: Mapped[str] = mapped_column(Text, nullable=False)
    baseline_metrics_json: Mapped[str] = mapped_column(Text, nullable=False)
    computed_results_json: Mapped[str] = mapped_column(Text, nullable=False)
    ai_explanation_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    change_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
    )

    scenario: Mapped[WhatIfScenario] = relationship(
        "WhatIfScenario",
        back_populates="versions",
    )


class UserScenarioPreference(Base):
    """Stores which saved scenario a user has selected to surface on Overview D19/D20."""

    __tablename__ = "user_scenario_preferences"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "source_namespace",
            name="uq_user_scenario_prefs_user_ns",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    pinned_scenario_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("what_if_scenarios.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )
