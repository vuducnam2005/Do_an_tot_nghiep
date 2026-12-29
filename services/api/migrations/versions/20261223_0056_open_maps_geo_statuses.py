"""Widen geo_verification_status check constraints for provider-agnostic OpenStreetMap verification.

Revision ID: 20261223_0056
Revises: 20261222_0055
"""

from __future__ import annotations

from alembic import op

revision = "20261223_0056"
down_revision = "20261222_0055"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Widen org_locations geo_verification_status check constraint (non-destructive, retains legacy values for safety)
    op.execute("ALTER TABLE org_locations DROP CONSTRAINT IF EXISTS ck_org_locations_geo_status")
    op.execute(
        "ALTER TABLE org_locations ADD CONSTRAINT ck_org_locations_geo_status "
        "CHECK (geo_verification_status IN ("
        "'UNVERIFIED', 'PENDING_VERIFICATION', 'VERIFIED', 'MANUAL_REVIEW_REQUIRED', "
        "'PENDING_VIETMAP_VERIFICATION', 'VERIFIED_VIETMAP'"
        "))"
    )
    op.execute(
        "UPDATE org_locations SET geo_verification_status = 'PENDING_VERIFICATION' "
        "WHERE geo_verification_status = 'PENDING_VIETMAP_VERIFICATION'"
    )
    op.execute(
        "UPDATE org_locations SET geo_verification_status = 'VERIFIED' "
        "WHERE geo_verification_status = 'VERIFIED_VIETMAP'"
    )

    # 2. Widen storefront_customer_addresses geo_verification_status check constraint
    op.execute("ALTER TABLE storefront_customer_addresses DROP CONSTRAINT IF EXISTS ck_sf_cust_addr_geo_status")
    op.execute(
        "ALTER TABLE storefront_customer_addresses ADD CONSTRAINT ck_sf_cust_addr_geo_status "
        "CHECK (geo_verification_status IN ("
        "'UNVERIFIED', 'VERIFIED', 'GPS_PINNED', 'PIN_ADJUSTED', "
        "'VERIFIED_VIETMAP', 'GPS_REVERSE_VIETMAP', 'PIN_ADJUSTED_VIETMAP'"
        "))"
    )
    op.execute(
        "UPDATE storefront_customer_addresses SET geo_verification_status = 'VERIFIED' "
        "WHERE geo_verification_status = 'VERIFIED_VIETMAP'"
    )
    op.execute(
        "UPDATE storefront_customer_addresses SET geo_verification_status = 'GPS_PINNED' "
        "WHERE geo_verification_status = 'GPS_REVERSE_VIETMAP'"
    )
    op.execute(
        "UPDATE storefront_customer_addresses SET geo_verification_status = 'PIN_ADJUSTED' "
        "WHERE geo_verification_status = 'PIN_ADJUSTED_VIETMAP'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE org_locations SET geo_verification_status = 'PENDING_VIETMAP_VERIFICATION' "
        "WHERE geo_verification_status = 'PENDING_VERIFICATION'"
    )
    op.execute(
        "UPDATE org_locations SET geo_verification_status = 'VERIFIED_VIETMAP' "
        "WHERE geo_verification_status = 'VERIFIED'"
    )
    op.execute("ALTER TABLE org_locations DROP CONSTRAINT IF EXISTS ck_org_locations_geo_status")
    op.execute(
        "ALTER TABLE org_locations ADD CONSTRAINT ck_org_locations_geo_status "
        "CHECK (geo_verification_status IN ('UNVERIFIED', 'PENDING_VIETMAP_VERIFICATION', 'VERIFIED_VIETMAP', 'MANUAL_REVIEW_REQUIRED'))"
    )

    op.execute(
        "UPDATE storefront_customer_addresses SET geo_verification_status = 'VERIFIED_VIETMAP' "
        "WHERE geo_verification_status = 'VERIFIED'"
    )
    op.execute(
        "UPDATE storefront_customer_addresses SET geo_verification_status = 'GPS_REVERSE_VIETMAP' "
        "WHERE geo_verification_status = 'GPS_PINNED'"
    )
    op.execute(
        "UPDATE storefront_customer_addresses SET geo_verification_status = 'PIN_ADJUSTED_VIETMAP' "
        "WHERE geo_verification_status = 'PIN_ADJUSTED'"
    )
    op.execute("ALTER TABLE storefront_customer_addresses DROP CONSTRAINT IF EXISTS ck_sf_cust_addr_geo_status")
    op.execute(
        "ALTER TABLE storefront_customer_addresses ADD CONSTRAINT ck_sf_cust_addr_geo_status "
        "CHECK (geo_verification_status IN ('UNVERIFIED', 'VERIFIED_VIETMAP', 'GPS_REVERSE_VIETMAP', 'PIN_ADJUSTED_VIETMAP'))"
    )
