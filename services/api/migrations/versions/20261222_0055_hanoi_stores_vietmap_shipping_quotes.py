"""Add Hanoi geo verification fields to org_locations & addresses, versioned shipping policies, and timed shipping quotes.

Revision ID: 20261222_0055
Revises: 20261221_0054
"""

from __future__ import annotations

import secrets
from alembic import op
import sqlalchemy as sa

revision = "20261222_0055"
down_revision = "20261221_0054"
branch_labels = None
depends_on = None


def _current_schema(bind: sa.Connection) -> str:
    return str(bind.execute(sa.text("SELECT current_schema()")).scalar() or "public")


def _has_constraint(bind: sa.Connection, schema: str, table: str, con_name: str) -> bool:
    return (
        bind.execute(
            sa.text(
                """
                SELECT 1
                FROM pg_constraint c
                JOIN pg_class t ON t.oid = c.conrelid
                JOIN pg_namespace n ON n.oid = t.relnamespace
                WHERE n.nspname = :schema
                  AND t.relname = :table
                  AND c.conname = :con
                LIMIT 1
                """
            ),
            {"schema": schema, "table": table, "con": con_name},
        ).first()
        is not None
    )


def upgrade() -> None:
    bind = op.get_bind()
    schema = _current_schema(bind)

    # 1. Extend org_locations with verified geo coordinates & normalized address metadata
    op.execute("ALTER TABLE org_locations ADD COLUMN IF NOT EXISTS normalized_address VARCHAR(320)")
    op.execute("ALTER TABLE org_locations ADD COLUMN IF NOT EXISTS ward_name VARCHAR(120)")
    op.execute("ALTER TABLE org_locations ADD COLUMN IF NOT EXISTS district_name VARCHAR(120)")
    op.execute("ALTER TABLE org_locations ADD COLUMN IF NOT EXISTS city_name VARCHAR(120)")
    op.execute("ALTER TABLE org_locations ADD COLUMN IF NOT EXISTS latitude NUMERIC(10, 7)")
    op.execute("ALTER TABLE org_locations ADD COLUMN IF NOT EXISTS longitude NUMERIC(10, 7)")
    op.execute("ALTER TABLE org_locations ADD COLUMN IF NOT EXISTS vietmap_ref_id VARCHAR(255)")
    op.execute(
        "ALTER TABLE org_locations ADD COLUMN IF NOT EXISTS geo_verification_status VARCHAR(32) NOT NULL DEFAULT 'UNVERIFIED'"
    )
    op.execute("ALTER TABLE org_locations ADD COLUMN IF NOT EXISTS geo_verification_source VARCHAR(64)")
    op.execute("ALTER TABLE org_locations ADD COLUMN IF NOT EXISTS geo_verified_at TIMESTAMPTZ")
    op.execute("ALTER TABLE org_locations ADD COLUMN IF NOT EXISTS geo_match_note VARCHAR(255)")
    op.execute(
        "ALTER TABLE org_locations ADD COLUMN IF NOT EXISTS is_project_configured_proposal BOOLEAN NOT NULL DEFAULT FALSE"
    )
    if not _has_constraint(bind, schema, "org_locations", "ck_org_locations_geo_status"):
        op.execute(
            "ALTER TABLE org_locations ADD CONSTRAINT ck_org_locations_geo_status "
            "CHECK (geo_verification_status IN ('UNVERIFIED', 'PENDING_VIETMAP_VERIFICATION', 'VERIFIED_VIETMAP', 'MANUAL_REVIEW_REQUIRED'))"
        )
    if not _has_constraint(bind, schema, "org_locations", "ck_org_locations_coords_valid"):
        op.execute(
            "ALTER TABLE org_locations ADD CONSTRAINT ck_org_locations_coords_valid "
            "CHECK ((latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180))"
        )

    # 2. Extend storefront_customer_addresses with verified coordinates & separate delivery detail note
    op.execute("ALTER TABLE storefront_customer_addresses ADD COLUMN IF NOT EXISTS normalized_address VARCHAR(320)")
    op.execute("ALTER TABLE storefront_customer_addresses ADD COLUMN IF NOT EXISTS latitude NUMERIC(10, 7)")
    op.execute("ALTER TABLE storefront_customer_addresses ADD COLUMN IF NOT EXISTS longitude NUMERIC(10, 7)")
    op.execute("ALTER TABLE storefront_customer_addresses ADD COLUMN IF NOT EXISTS vietmap_ref_id VARCHAR(255)")
    op.execute(
        "ALTER TABLE storefront_customer_addresses ADD COLUMN IF NOT EXISTS geo_verification_status VARCHAR(32) NOT NULL DEFAULT 'UNVERIFIED'"
    )
    op.execute("ALTER TABLE storefront_customer_addresses ADD COLUMN IF NOT EXISTS geo_verified_at TIMESTAMPTZ")
    op.execute("ALTER TABLE storefront_customer_addresses ADD COLUMN IF NOT EXISTS address_detail_note VARCHAR(255)")
    if not _has_constraint(bind, schema, "storefront_customer_addresses", "ck_sf_cust_addr_geo_status"):
        op.execute(
            "ALTER TABLE storefront_customer_addresses ADD CONSTRAINT ck_sf_cust_addr_geo_status "
            "CHECK (geo_verification_status IN ('UNVERIFIED', 'VERIFIED_VIETMAP', 'GPS_REVERSE_VIETMAP', 'PIN_ADJUSTED_VIETMAP'))"
        )
    if not _has_constraint(bind, schema, "storefront_customer_addresses", "ck_sf_cust_addr_coords_valid"):
        op.execute(
            "ALTER TABLE storefront_customer_addresses ADD CONSTRAINT ck_sf_cust_addr_coords_valid "
            "CHECK ((latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180))"
        )

    # 3. Extend commerce_store_configs with service radius
    op.execute(
        "ALTER TABLE commerce_store_configs ADD COLUMN IF NOT EXISTS service_radius_km NUMERIC(6, 2) DEFAULT 25.00"
    )
    if not _has_constraint(bind, schema, "commerce_store_configs", "ck_com_store_service_radius"):
        op.execute(
            "ALTER TABLE commerce_store_configs ADD CONSTRAINT ck_com_store_service_radius "
            "CHECK (service_radius_km IS NULL OR (service_radius_km > 0 AND service_radius_km <= 200))"
        )

    # 4. Create commerce_shipping_policies & commerce_shipping_quotes tables
    from app.db.base import Base
    import app.modules.commerce.models as commerce_models  # noqa: F401

    Base.metadata.create_all(
        bind=bind,
        tables=[
            commerce_models.CommerceShippingPolicy.__table__,
            commerce_models.CommerceShippingQuote.__table__,
        ],
        checkfirst=True,
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_com_ship_pol_single_active "
        "ON commerce_shipping_policies (source_namespace) WHERE is_active IS TRUE"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_com_sqt_cust_status_exp "
        "ON commerce_shipping_quotes (customer_account_id, status, expires_at)"
    )

    # 5. Extend commerce_orders with immutable shipping policy/distance/quote snapshot columns
    op.execute("ALTER TABLE commerce_orders ADD COLUMN IF NOT EXISTS shipping_quote_id BIGINT")
    op.execute("ALTER TABLE commerce_orders ADD COLUMN IF NOT EXISTS shipping_policy_version INTEGER")
    op.execute("ALTER TABLE commerce_orders ADD COLUMN IF NOT EXISTS shipping_distance_basis VARCHAR(32)")
    op.execute("ALTER TABLE commerce_orders ADD COLUMN IF NOT EXISTS shipping_distance_m INTEGER")
    op.execute("CREATE INDEX IF NOT EXISTS ix_commerce_orders_shipping_quote_id ON commerce_orders (shipping_quote_id)")
    if not _has_constraint(bind, schema, "commerce_orders", "fk_com_orders_shipping_quote"):
        op.execute(
            "ALTER TABLE commerce_orders ADD CONSTRAINT fk_com_orders_shipping_quote "
            "FOREIGN KEY (shipping_quote_id) REFERENCES commerce_shipping_quotes(id) ON DELETE SET NULL"
        )

    # 6. Idempotently seed default v1 shipping policy for active existing namespaces (free <= 5km, 5,000đ/km ceil above 5km)
    existing_ns_rows = bind.execute(
        sa.text(
            """
            SELECT DISTINCT source_namespace FROM (
                SELECT source_namespace FROM organization_profiles
                UNION
                SELECT source_namespace FROM org_locations
            ) ns_src
            WHERE source_namespace IS NOT NULL AND btrim(source_namespace) <> ''
            """
        )
    ).all()
    for (ns_val,) in existing_ns_rows:
        has_pol = bind.execute(
            sa.text("SELECT 1 FROM commerce_shipping_policies WHERE source_namespace = :ns LIMIT 1"),
            {"ns": ns_val},
        ).first()
        if has_pol is None:
            bind.execute(
                sa.text(
                    """
                    INSERT INTO commerce_shipping_policies (
                        public_id, source_namespace, version_number, is_active, policy_name,
                        distance_basis, free_radius_m, step_distance_m, fee_per_step_vnd,
                        rounding_mode, max_delivery_distance_m, pickup_fee_vnd, quote_ttl_seconds,
                        notes_vi, effective_from, created_at
                    ) VALUES (
                        :pid, :ns, 1, TRUE, 'Chính sách giao hàng tiêu chuẩn Hà Nội v1',
                        'HAVERSINE_GEODESIC', 5000, 1000, 5000,
                        'CEIL', 25000, 0, 900,
                        'Miễn phí trong bán kính 5 km. Phần vượt 5 km tính 5.000 đ/km, làm tròn lên.',
                        NOW(), NOW()
                    )
                    ON CONFLICT DO NOTHING
                    """
                ),
                {"pid": f"spol_{secrets.token_hex(8)}", "ns": ns_val},
            )


def downgrade() -> None:
    op.execute("ALTER TABLE commerce_orders DROP CONSTRAINT IF EXISTS fk_com_orders_shipping_quote")
    op.execute("DROP INDEX IF EXISTS ix_commerce_orders_shipping_quote_id")
    op.execute("ALTER TABLE commerce_orders DROP COLUMN IF EXISTS shipping_distance_m")
    op.execute("ALTER TABLE commerce_orders DROP COLUMN IF EXISTS shipping_distance_basis")
    op.execute("ALTER TABLE commerce_orders DROP COLUMN IF EXISTS shipping_policy_version")
    op.execute("ALTER TABLE commerce_orders DROP COLUMN IF EXISTS shipping_quote_id")

    op.execute("DROP INDEX IF EXISTS ix_com_sqt_cust_status_exp")
    op.execute("DROP TABLE IF EXISTS commerce_shipping_quotes")
    op.execute("DROP INDEX IF EXISTS uq_com_ship_pol_single_active")
    op.execute("DROP TABLE IF EXISTS commerce_shipping_policies")

    op.execute("ALTER TABLE commerce_store_configs DROP CONSTRAINT IF EXISTS ck_com_store_service_radius")
    op.execute("ALTER TABLE commerce_store_configs DROP COLUMN IF EXISTS service_radius_km")

    op.execute("ALTER TABLE storefront_customer_addresses DROP CONSTRAINT IF EXISTS ck_sf_cust_addr_coords_valid")
    op.execute("ALTER TABLE storefront_customer_addresses DROP CONSTRAINT IF EXISTS ck_sf_cust_addr_geo_status")
    op.execute("ALTER TABLE storefront_customer_addresses DROP COLUMN IF EXISTS address_detail_note")
    op.execute("ALTER TABLE storefront_customer_addresses DROP COLUMN IF EXISTS geo_verified_at")
    op.execute("ALTER TABLE storefront_customer_addresses DROP COLUMN IF EXISTS geo_verification_status")
    op.execute("ALTER TABLE storefront_customer_addresses DROP COLUMN IF EXISTS vietmap_ref_id")
    op.execute("ALTER TABLE storefront_customer_addresses DROP COLUMN IF EXISTS longitude")
    op.execute("ALTER TABLE storefront_customer_addresses DROP COLUMN IF EXISTS latitude")
    op.execute("ALTER TABLE storefront_customer_addresses DROP COLUMN IF EXISTS normalized_address")

    op.execute("ALTER TABLE org_locations DROP CONSTRAINT IF EXISTS ck_org_locations_coords_valid")
    op.execute("ALTER TABLE org_locations DROP CONSTRAINT IF EXISTS ck_org_locations_geo_status")
    op.execute("ALTER TABLE org_locations DROP COLUMN IF EXISTS is_project_configured_proposal")
    op.execute("ALTER TABLE org_locations DROP COLUMN IF EXISTS geo_match_note")
    op.execute("ALTER TABLE org_locations DROP COLUMN IF EXISTS geo_verified_at")
    op.execute("ALTER TABLE org_locations DROP COLUMN IF EXISTS geo_verification_source")
    op.execute("ALTER TABLE org_locations DROP COLUMN IF EXISTS geo_verification_status")
    op.execute("ALTER TABLE org_locations DROP COLUMN IF EXISTS vietmap_ref_id")
    op.execute("ALTER TABLE org_locations DROP COLUMN IF EXISTS longitude")
    op.execute("ALTER TABLE org_locations DROP COLUMN IF EXISTS latitude")
    op.execute("ALTER TABLE org_locations DROP COLUMN IF EXISTS city_name")
    op.execute("ALTER TABLE org_locations DROP COLUMN IF EXISTS district_name")
    op.execute("ALTER TABLE org_locations DROP COLUMN IF EXISTS ward_name")
    op.execute("ALTER TABLE org_locations DROP COLUMN IF EXISTS normalized_address")
