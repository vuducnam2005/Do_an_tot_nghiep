"""Add commerce_order_service_reviews table for post-delivery service quality reviews.

Revision ID: 20270120_0078
Revises: 20270119_0077
Create Date: 2026-12-29 11:30:00+07:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20270120_0078"
down_revision = "20270119_0077"
branch_labels = None
depends_on = None


def _has_index(insp: sa.Inspector, table: str, name: str) -> bool:
    return any(ix.get("name") == name for ix in insp.get_indexes(table))


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if not insp.has_table("commerce_order_service_reviews"):
        op.create_table(
            "commerce_order_service_reviews",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("public_id", sa.String(length=36), nullable=False, unique=True),
            sa.Column("source_namespace", sa.String(length=64), nullable=False),
            sa.Column(
                "order_id",
                sa.BigInteger(),
                sa.ForeignKey("commerce_orders.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "customer_account_id",
                sa.BigInteger(),
                sa.ForeignKey("storefront_customer_accounts.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "location_id",
                sa.BigInteger(),
                sa.ForeignKey("org_locations.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column("overall_service_rating", sa.Integer(), nullable=False),
            sa.Column("packaging_rating", sa.Integer(), nullable=False),
            sa.Column("delivery_speed_rating", sa.Integer(), nullable=False),
            sa.Column("quick_tags_json", sa.Text(), nullable=True),
            sa.Column("comment_text", sa.String(length=1200), nullable=True),
            sa.Column("store_reply_text", sa.String(length=800), nullable=True),
            sa.Column(
                "store_replied_by_user_id",
                sa.BigInteger(),
                sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("store_replied_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("order_id", name="uq_com_order_service_review"),
            sa.CheckConstraint(
                "overall_service_rating >= 1 AND overall_service_rating <= 5",
                name="ck_com_osrv_overall_rating",
            ),
            sa.CheckConstraint(
                "packaging_rating >= 1 AND packaging_rating <= 5",
                name="ck_com_osrv_packaging_rating",
            ),
            sa.CheckConstraint(
                "delivery_speed_rating >= 1 AND delivery_speed_rating <= 5",
                name="ck_com_osrv_delivery_rating",
            ),
        )

    insp = sa.inspect(bind)
    if not _has_index(insp, "commerce_order_service_reviews", "ix_com_order_srv_rev_ns_loc_created"):
        op.create_index(
            "ix_com_order_srv_rev_ns_loc_created",
            "commerce_order_service_reviews",
            ["source_namespace", "location_id", "created_at"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("commerce_order_service_reviews"):
        if _has_index(insp, "commerce_order_service_reviews", "ix_com_order_srv_rev_ns_loc_created"):
            op.drop_index(
                "ix_com_order_srv_rev_ns_loc_created",
                table_name="commerce_order_service_reviews",
            )
        op.drop_table("commerce_order_service_reviews")
