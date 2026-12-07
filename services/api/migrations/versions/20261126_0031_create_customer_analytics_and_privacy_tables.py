"""Create 3NF customer profiles, isolated PII vault, order links, and privacy governance tables (CUSTOMER-38).

Revision ID: 20261126_0031
Revises: 20261126_0030
Create Date: 2026-11-26 14:25:00+00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0031"
down_revision = "20261126_0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "customer_privacy_policies",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "inactive_pii_retention_days",
            sa.Integer(),
            server_default=sa.text("365"),
            nullable=False,
        ),
        sa.Column(
            "rfm_window_days",
            sa.Integer(),
            server_default=sa.text("365"),
            nullable=False,
        ),
        sa.Column(
            "at_risk_inactivity_days",
            sa.Integer(),
            server_default=sa.text("60"),
            nullable=False,
        ),
        sa.Column(
            "lapsed_inactivity_days",
            sa.Integer(),
            server_default=sa.text("120"),
            nullable=False,
        ),
        sa.Column(
            "mask_pii_by_default",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "allow_behavioral_segmentation",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column("updated_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "inactive_pii_retention_days >= 30 AND inactive_pii_retention_days <= 3650",
            name="ck_cust_priv_policies_ret_bounds",
        ),
        sa.CheckConstraint(
            "rfm_window_days IN (90, 180, 365, 730)",
            name="ck_cust_priv_policies_rfm_win",
        ),
        sa.CheckConstraint(
            "at_risk_inactivity_days >= 7 AND at_risk_inactivity_days <= 365",
            name="ck_cust_priv_policies_at_risk_bounds",
        ),
        sa.CheckConstraint(
            "lapsed_inactivity_days > at_risk_inactivity_days AND lapsed_inactivity_days <= 1095",
            name="ck_cust_priv_policies_lapsed_bounds",
        ),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("source_namespace", name="uq_cust_priv_policies_ns"),
    )

    op.create_table(
        "customer_profiles",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("customer_code", sa.String(length=32), nullable=False),
        sa.Column("external_customer_ref", sa.String(length=64), nullable=False),
        sa.Column("home_location_id", sa.BigInteger(), nullable=True),
        sa.Column("acquisition_channel", sa.String(length=120), nullable=True),
        sa.Column(
            "privacy_status",
            sa.String(length=32),
            server_default=sa.text("'ACTIVE'"),
            nullable=False,
        ),
        sa.Column(
            "consent_status",
            sa.String(length=32),
            server_default=sa.text("'ANALYTICS_OPT_IN'"),
            nullable=False,
        ),
        sa.Column(
            "data_classification",
            sa.String(length=32),
            server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
            nullable=False,
        ),
        sa.Column(
            "profile_origin",
            sa.String(length=32),
            server_default=sa.text("'MANUAL_REGISTRATION'"),
            nullable=False,
        ),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("opted_out_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("anonymized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "privacy_status IN ('ACTIVE', 'OPTED_OUT_ANALYTICS', 'ANONYMIZED')",
            name="ck_customer_profiles_privacy_status",
        ),
        sa.CheckConstraint(
            "consent_status IN ('TRANSACTIONAL_ONLY', 'ANALYTICS_OPT_IN', 'OPTED_OUT', 'ANONYMIZED_ERASED')",
            name="ck_customer_profiles_consent_status",
        ),
        sa.CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_customer_profiles_classification",
        ),
        sa.CheckConstraint(
            "profile_origin IN ('MANUAL_REGISTRATION', 'OPERATIONAL_POS_AUTO_REF', 'CSV_RESEARCH_IMPORT')",
            name="ck_customer_profiles_origin",
        ),
        sa.ForeignKeyConstraint(["home_location_id"], ["org_locations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint(
            "source_namespace",
            "external_customer_ref",
            name="uq_customer_profiles_ns_ext_ref",
        ),
        sa.UniqueConstraint(
            "source_namespace",
            "customer_code",
            name="uq_customer_profiles_ns_code",
        ),
    )
    op.create_index(
        "ix_customer_profiles_ns_privacy",
        "customer_profiles",
        ["source_namespace", "privacy_status", "id"],
    )
    op.create_index(
        "ix_customer_profiles_ns_home_loc",
        "customer_profiles",
        ["source_namespace", "home_location_id"],
    )

    op.create_table(
        "customer_pii_identities",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("customer_id", sa.BigInteger(), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("phone_masked", sa.String(length=32), nullable=True),
        sa.Column("email", sa.String(length=160), nullable=True),
        sa.Column("email_masked", sa.String(length=160), nullable=True),
        sa.Column("address_region", sa.String(length=160), nullable=True),
        sa.Column("updated_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["customer_id"], ["customer_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("customer_id", name="uq_customer_pii_customer_id"),
    )
    op.create_index("ix_customer_pii_ns", "customer_pii_identities", ["source_namespace"])

    op.create_table(
        "customer_order_links",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("customer_id", sa.BigInteger(), nullable=False),
        sa.Column("sales_order_id", sa.BigInteger(), nullable=True),
        sa.Column("operational_sale_id", sa.BigInteger(), nullable=True),
        sa.Column("location_id", sa.BigInteger(), nullable=True),
        sa.Column("link_source", sa.String(length=32), nullable=False),
        sa.Column(
            "data_classification",
            sa.String(length=32),
            server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
            nullable=False,
        ),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "link_source IN ('OPERATIONAL_POS_REF', 'EXPLICIT_CSV_IMPORT', 'MANUAL_VERIFIED_LINK')",
            name="ck_cust_order_links_source",
        ),
        sa.CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_cust_order_links_classification",
        ),
        sa.CheckConstraint(
            "sales_order_id IS NOT NULL OR operational_sale_id IS NOT NULL",
            name="ck_cust_order_links_has_target",
        ),
        sa.ForeignKeyConstraint(["customer_id"], ["customer_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["sales_order_id"], ["sales_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["operational_sale_id"], ["operational_sale_orders.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["location_id"], ["org_locations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("sales_order_id", name="uq_cust_order_links_sales_order"),
        sa.UniqueConstraint("operational_sale_id", name="uq_cust_order_links_op_sale"),
    )
    op.create_index(
        "ix_cust_order_links_ns_cust",
        "customer_order_links",
        ["source_namespace", "customer_id"],
    )
    op.create_index(
        "ix_cust_order_links_ns_loc",
        "customer_order_links",
        ["source_namespace", "location_id"],
    )

    op.create_table(
        "customer_privacy_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("customer_id", sa.BigInteger(), nullable=True),
        sa.Column("customer_code_snapshot", sa.String(length=32), nullable=True),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("reason_note", sa.String(length=500), nullable=True),
        sa.Column("affected_count", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("scrubbed_metadata_json", sa.Text(), nullable=True),
        sa.Column("actor_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "event_type IN ('PROFILE_CREATED', 'PROFILE_UPDATED', 'PII_REVEALED', 'OPT_OUT_ANALYTICS', "
            "'OPT_IN_ANALYTICS', 'ANONYMIZED_PII', 'RETENTION_POLICY_UPDATED', "
            "'RETENTION_PURGE_DRY_RUN', 'RETENTION_PURGE_EXECUTED', 'EXPLICIT_LINKS_IMPORTED')",
            name="ck_cust_priv_events_type",
        ),
        sa.CheckConstraint("affected_count >= 0", name="ck_cust_priv_events_count_nonneg"),
        sa.ForeignKeyConstraint(["customer_id"], ["customer_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
    )
    op.create_index(
        "ix_cust_priv_events_ns_created",
        "customer_privacy_events",
        ["source_namespace", "created_at", "id"],
    )
    op.create_index(
        "ix_cust_priv_events_cust_id",
        "customer_privacy_events",
        ["customer_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_cust_priv_events_cust_id", table_name="customer_privacy_events")
    op.drop_index("ix_cust_priv_events_ns_created", table_name="customer_privacy_events")
    op.drop_table("customer_privacy_events")

    op.drop_index("ix_cust_order_links_ns_loc", table_name="customer_order_links")
    op.drop_index("ix_cust_order_links_ns_cust", table_name="customer_order_links")
    op.drop_table("customer_order_links")

    op.drop_index("ix_customer_pii_ns", table_name="customer_pii_identities")
    op.drop_table("customer_pii_identities")

    op.drop_index("ix_customer_profiles_ns_home_loc", table_name="customer_profiles")
    op.drop_index("ix_customer_profiles_ns_privacy", table_name="customer_profiles")
    op.drop_table("customer_profiles")

    op.drop_table("customer_privacy_policies")
