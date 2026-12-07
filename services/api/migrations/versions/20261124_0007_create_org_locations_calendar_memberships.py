"""create organization profile, locations, channel mappings, calendar, memberships, and auth scope mode

Revision ID: 20261124_0007
Revises: 20261123_0006
Create Date: 2026-11-24 18:00:00+07:00
"""
from __future__ import annotations

import secrets
from alembic import op
import sqlalchemy as sa

revision = "20261124_0007"
down_revision = "20261123_0006"
branch_labels = None
depends_on = None


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


def _slug_code(name: str, fallback_idx: int) -> str:
    cleaned = "".join(ch if ch.isalnum() else "_" for ch in name.upper()).strip("_")
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    return (cleaned[:48] or f"LOC_{fallback_idx}").strip("_")


def upgrade() -> None:
    op.add_column(
        "auth_users",
        sa.Column(
            "location_access_mode",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'SCOPED'"),
        ),
    )
    op.execute(
        "UPDATE auth_users SET location_access_mode = 'ALL_LOCATIONS' "
        "WHERE role = 'admin' OR is_admin = true"
    )
    op.create_check_constraint(
        "ck_auth_users_location_access_mode",
        "auth_users",
        "location_access_mode IN ('ALL_LOCATIONS', 'SCOPED')",
    )

    op.create_table(
        "organization_profiles",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("business_name", sa.String(length=160), nullable=False),
        sa.Column(
            "default_timezone",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("'Asia/Ho_Chi_Minh'"),
        ),
        sa.Column(
            "default_currency",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'VND'"),
        ),
        sa.Column(
            "reporting_calendar",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'RETAIL_7DAY'"),
        ),
        sa.Column(
            "fiscal_year_start_month",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "reporting_calendar IN ('GREGORIAN', 'RETAIL_7DAY')",
            name="ck_org_profiles_calendar",
        ),
        sa.CheckConstraint(
            "fiscal_year_start_month BETWEEN 1 AND 12",
            name="ck_org_profiles_fiscal_month",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_namespace", name="uq_org_profiles_namespace"),
    )

    op.create_table(
        "org_locations",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("location_code", sa.String(length=64), nullable=False),
        sa.Column("location_name", sa.String(length=120), nullable=False),
        sa.Column("location_type", sa.String(length=24), nullable=False),
        sa.Column(
            "status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.Column("region_name", sa.String(length=120), nullable=True),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column(
            "timezone",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("'Asia/Ho_Chi_Minh'"),
        ),
        sa.Column(
            "currency",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'VND'"),
        ),
        sa.Column(
            "is_system_unknown",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("legacy_inventory_location", sa.String(length=120), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "location_type IN ('STORE', 'WAREHOUSE', 'ONLINE', 'UNKNOWN')",
            name="ck_org_locations_type",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE', 'ARCHIVED')",
            name="ck_org_locations_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_org_locations_public_id"),
        sa.UniqueConstraint("source_namespace", "location_code", name="uq_org_locations_ns_code"),
        sa.UniqueConstraint("source_namespace", "location_name", name="uq_org_locations_ns_name"),
    )
    op.create_index("ix_org_locations_ns_status", "org_locations", ["source_namespace", "status"])

    op.create_table(
        "org_channel_location_mappings",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("legacy_channel", sa.String(length=120), nullable=False),
        sa.Column("location_id", sa.BigInteger(), nullable=False),
        sa.Column("mapping_status", sa.String(length=24), nullable=False),
        sa.Column("confidence_basis", sa.String(length=64), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("updated_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "mapping_status IN ('VERIFIED', 'UNMAPPED', 'CONFLICT')",
            name="ck_org_channel_mappings_status",
        ),
        sa.ForeignKeyConstraint(["location_id"], ["org_locations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_org_channel_mappings_public_id"),
        sa.UniqueConstraint(
            "source_namespace",
            "legacy_channel",
            name="uq_org_channel_mappings_ns_channel",
        ),
    )
    op.create_index("ix_org_channel_mappings_loc_id", "org_channel_location_mappings", ["location_id"])

    op.create_table(
        "org_business_calendar_days",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("location_id", sa.BigInteger(), nullable=True),
        sa.Column("calendar_date", sa.Date(), nullable=False),
        sa.Column("day_status", sa.String(length=24), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "day_status IN ('OPEN', 'CLOSED', 'HOLIDAY', 'HALF_DAY')",
            name="ck_org_cal_day_status",
        ),
        sa.ForeignKeyConstraint(["location_id"], ["org_locations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_org_cal_public_id"),
        sa.UniqueConstraint("source_namespace", "location_id", "calendar_date", name="uq_org_cal_ns_loc_date"),
    )
    op.create_index(
        "uq_org_cal_org_wide_ns_date",
        "org_business_calendar_days",
        ["source_namespace", "calendar_date"],
        unique=True,
        postgresql_where=sa.text("location_id IS NULL"),
    )
    op.create_index("ix_org_cal_ns_date", "org_business_calendar_days", ["source_namespace", "calendar_date"])

    op.create_table(
        "user_location_memberships",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("location_id", sa.BigInteger(), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("granted_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["granted_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["location_id"], ["org_locations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["auth_users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "location_id", name="uq_user_location_membership"),
    )
    op.create_index(
        "ix_user_location_memberships_user_active",
        "user_location_memberships",
        ["user_id", "is_active"],
    )

    op.create_table(
        "user_org_preferences",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("selected_location_public_id", sa.String(length=32), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["auth_users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "source_namespace", name="uq_user_org_pref_user_ns"),
    )

    # Idempotent backfill only for namespaces that already have inventory locations in this DB.
    bind = op.get_bind()
    inv_rows = bind.execute(
        sa.text(
            "SELECT DISTINCT source_namespace, location "
            "FROM inventory_location_stocks "
            "ORDER BY source_namespace ASC, location ASC"
        )
    ).fetchall()
    namespaces_with_inv: dict[str, list[str]] = {}
    for ns, loc_name in inv_rows:
        namespaces_with_inv.setdefault(str(ns), []).append(str(loc_name))

    for ns, loc_names in namespaces_with_inv.items():
        bind.execute(
            sa.text(
                "INSERT INTO organization_profiles "
                "(source_namespace, business_name, default_timezone, default_currency, reporting_calendar, fiscal_year_start_month) "
                "VALUES (:ns, :name, 'Asia/Ho_Chi_Minh', 'VND', 'RETAIL_7DAY', 1) "
                "ON CONFLICT (source_namespace) DO NOTHING"
            ),
            {"ns": ns, "name": "Hệ thống bán lẻ Retail Decision AI"},
        )
        unknown_pub = _gen_id("loc")
        bind.execute(
            sa.text(
                "INSERT INTO org_locations "
                "(public_id, source_namespace, location_code, location_name, location_type, status, timezone, currency, is_system_unknown, legacy_inventory_location) "
                "VALUES (:pub, :ns, 'UNKNOWN', 'Chưa xác định đơn vị', 'UNKNOWN', 'ACTIVE', 'Asia/Ho_Chi_Minh', 'VND', true, NULL) "
                "ON CONFLICT (source_namespace, location_code) DO NOTHING"
            ),
            {"pub": unknown_pub, "ns": ns},
        )
        unknown_id = bind.execute(
            sa.text(
                "SELECT id FROM org_locations WHERE source_namespace = :ns AND location_code = 'UNKNOWN'"
            ),
            {"ns": ns},
        ).scalar_one()

        loc_id_by_casefold_name: dict[str, int] = {}
        used_codes: set[str] = {"UNKNOWN"}
        for idx, loc_name in enumerate(loc_names, start=1):
            base_code = _slug_code(loc_name, idx)
            code = base_code
            suffix = 2
            while code in used_codes:
                code = f"{base_code[:40]}_{suffix}"
                suffix += 1
            used_codes.add(code)
            loc_type = "WAREHOUSE" if "kho" in loc_name.casefold() else "STORE"
            bind.execute(
                sa.text(
                    "INSERT INTO org_locations "
                    "(public_id, source_namespace, location_code, location_name, location_type, status, timezone, currency, is_system_unknown, legacy_inventory_location) "
                    "VALUES (:pub, :ns, :code, :name, :ltype, 'ACTIVE', 'Asia/Ho_Chi_Minh', 'VND', false, :legacy) "
                    "ON CONFLICT (source_namespace, location_name) DO NOTHING"
                ),
                {
                    "pub": _gen_id("loc"),
                    "ns": ns,
                    "code": code,
                    "name": loc_name,
                    "ltype": loc_type,
                    "legacy": loc_name,
                },
            )
            loc_id = bind.execute(
                sa.text(
                    "SELECT id FROM org_locations WHERE source_namespace = :ns AND location_name = :name"
                ),
                {"ns": ns, "name": loc_name},
            ).scalar_one()
            loc_id_by_casefold_name[loc_name.casefold()] = int(loc_id)

        chan_rows = bind.execute(
            sa.text(
                "SELECT DISTINCT channel FROM sales_orders WHERE source_namespace = :ns ORDER BY channel ASC"
            ),
            {"ns": ns},
        ).fetchall()
        for (raw_chan,) in chan_rows:
            chan = str(raw_chan)
            matched_id = loc_id_by_casefold_name.get(chan.strip().casefold())
            if matched_id is not None:
                target_id = matched_id
                m_status = "VERIFIED"
                basis = "EXACT_LOCATION_NAME"
            else:
                target_id = int(unknown_id)
                m_status = "UNMAPPED"
                basis = "LEGACY_CHANNEL_NOT_STORE"
            bind.execute(
                sa.text(
                    "INSERT INTO org_channel_location_mappings "
                    "(public_id, source_namespace, legacy_channel, location_id, mapping_status, confidence_basis, notes) "
                    "VALUES (:pub, :ns, :chan, :loc_id, :m_status, :basis, :notes) "
                    "ON CONFLICT (source_namespace, legacy_channel) DO NOTHING"
                ),
                {
                    "pub": _gen_id("map"),
                    "ns": ns,
                    "chan": chan,
                    "loc_id": target_id,
                    "m_status": m_status,
                    "basis": basis,
                    "notes": (
                        "Khớp chính xác tên đơn vị tồn kho hiện có."
                        if m_status == "VERIFIED"
                        else "Kênh bán hàng tổng hợp, không phải mã cửa hàng vật lý."
                    ),
                },
            )


def downgrade() -> None:
    op.drop_table("user_org_preferences")
    op.drop_index("ix_user_location_memberships_user_active", table_name="user_location_memberships")
    op.drop_table("user_location_memberships")
    op.drop_index("ix_org_cal_ns_date", table_name="org_business_calendar_days")
    op.drop_index("uq_org_cal_org_wide_ns_date", table_name="org_business_calendar_days")
    op.drop_table("org_business_calendar_days")
    op.drop_index("ix_org_channel_mappings_loc_id", table_name="org_channel_location_mappings")
    op.drop_table("org_channel_location_mappings")
    op.drop_index("ix_org_locations_ns_status", table_name="org_locations")
    op.drop_table("org_locations")
    op.drop_table("organization_profiles")
    op.drop_constraint("ck_auth_users_location_access_mode", "auth_users", type_="check")
    op.drop_column("auth_users", "location_access_mode")
