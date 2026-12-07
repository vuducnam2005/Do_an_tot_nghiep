"""add catalog category tree, product variants, price lists, and price audit history

Revision ID: 20261124_0008
Revises: 20261124_0007
Create Date: 2026-11-24 18:45:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261124_0008"
down_revision = "20261124_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Extend product_categories into an explicit parent-child tree
    op.add_column("product_categories", sa.Column("public_id", sa.String(length=32), nullable=True))
    op.add_column("product_categories", sa.Column("parent_id", sa.BigInteger(), nullable=True))
    op.add_column("product_categories", sa.Column("description", sa.String(length=255), nullable=True))
    op.add_column(
        "product_categories",
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.execute(
        sa.text(
            "UPDATE product_categories "
            "SET public_id = 'cat_' || substr(md5(id::text || ':' || source_namespace || ':' || normalized_name), 1, 16) "
            "WHERE public_id IS NULL"
        )
    )
    op.alter_column("product_categories", "public_id", nullable=False)
    op.create_unique_constraint("uq_product_categories_public_id", "product_categories", ["public_id"])
    op.create_foreign_key(
        "fk_product_categories_parent_id",
        "product_categories",
        "product_categories",
        ["parent_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_product_categories_no_self_parent",
        "product_categories",
        "parent_id IS NULL OR parent_id <> id",
    )
    op.create_index(
        "ix_product_categories_ns_parent",
        "product_categories",
        ["source_namespace", "parent_id", "sort_order"],
    )

    # 2. Extend products with purchase unit & Decimal unit conversion factor
    op.add_column("products", sa.Column("purchase_unit", sa.String(length=32), nullable=True))
    op.add_column(
        "products",
        sa.Column(
            "unit_conversion_factor",
            sa.Numeric(precision=18, scale=4),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )
    op.create_check_constraint(
        "ck_products_unit_conversion_pos",
        "products",
        "unit_conversion_factor > 0",
    )

    # 3. product_variants
    op.create_table(
        "product_variants",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=False),
        sa.Column("variant_sku", sa.String(length=128), nullable=False),
        sa.Column("variant_name", sa.String(length=255), nullable=False),
        sa.Column("attributes_json", sa.Text(), nullable=True),
        sa.Column("selling_unit", sa.String(length=32), nullable=True),
        sa.Column("purchase_unit", sa.String(length=32), nullable=True),
        sa.Column(
            "unit_conversion_factor",
            sa.Numeric(precision=18, scale=4),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column("selling_price", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("cost_price", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=16), nullable=False, server_default=sa.text("'VND'")),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_product_variants_public_id"),
        sa.UniqueConstraint("source_namespace", "variant_sku", name="uq_product_variants_ns_sku"),
        sa.CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_product_variants_status"),
        sa.CheckConstraint("unit_conversion_factor > 0", name="ck_product_variants_unit_conv_pos"),
        sa.CheckConstraint(
            "selling_price IS NULL OR selling_price >= 0",
            name="ck_product_variants_sell_nonneg",
        ),
        sa.CheckConstraint(
            "cost_price IS NULL OR cost_price >= 0",
            name="ck_product_variants_cost_nonneg",
        ),
    )
    op.create_index("ix_product_variants_product_id", "product_variants", ["product_id", "status"])

    # 4. product_price_lists
    op.create_table(
        "product_price_lists",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("price_list_code", sa.String(length=64), nullable=False),
        sa.Column("price_list_name", sa.String(length=160), nullable=False),
        sa.Column("scope_type", sa.String(length=16), nullable=False),
        sa.Column("channel", sa.String(length=120), nullable=True),
        sa.Column("location_id", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.String(length=16), nullable=False, server_default=sa.text("'VND'")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["location_id"], ["org_locations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_product_price_lists_public_id"),
        sa.UniqueConstraint("source_namespace", "price_list_code", name="uq_product_price_lists_ns_code"),
        sa.CheckConstraint("scope_type IN ('GLOBAL', 'CHANNEL', 'LOCATION')", name="ck_product_price_lists_scope"),
        sa.CheckConstraint("currency = 'VND'", name="ck_product_price_lists_currency"),
    )
    op.create_index("ix_product_price_lists_ns_active", "product_price_lists", ["source_namespace", "is_active"])

    # 5. product_price_list_items
    op.create_table(
        "product_price_list_items",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("price_list_id", sa.BigInteger(), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=False),
        sa.Column("variant_id", sa.BigInteger(), nullable=True),
        sa.Column("unit_price", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["price_list_id"], ["product_price_lists.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["variant_id"], ["product_variants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_product_price_list_items_public_id"),
        sa.CheckConstraint("unit_price >= 0", name="ck_product_price_list_items_price_nonneg"),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="ck_product_price_list_items_date_range",
        ),
    )
    op.create_index(
        "ix_product_price_list_items_lookup",
        "product_price_list_items",
        ["price_list_id", "product_id", "effective_from"],
    )

    # 6. product_price_audits
    op.create_table(
        "product_price_audits",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=False),
        sa.Column("variant_id", sa.BigInteger(), nullable=True),
        sa.Column("price_list_id", sa.BigInteger(), nullable=True),
        sa.Column("price_field", sa.String(length=32), nullable=False),
        sa.Column("old_price", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("new_price", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=16), nullable=False, server_default=sa.text("'VND'")),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("changed_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["variant_id"], ["product_variants.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["price_list_id"], ["product_price_lists.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["changed_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_product_price_audits_public_id"),
        sa.CheckConstraint(
            "price_field IN ('BASE_SELLING_PRICE', 'BASE_COST_PRICE', 'VARIANT_SELLING_PRICE', 'VARIANT_COST_PRICE', 'PRICE_LIST_UNIT_PRICE')",
            name="ck_product_price_audits_field",
        ),
        sa.CheckConstraint("old_price IS NULL OR old_price >= 0", name="ck_product_price_audits_old_nonneg"),
        sa.CheckConstraint("new_price IS NULL OR new_price >= 0", name="ck_product_price_audits_new_nonneg"),
    )
    op.create_index(
        "ix_product_price_audits_product_created",
        "product_price_audits",
        ["product_id", "created_at", "id"],
    )


def downgrade() -> None:
    op.drop_index("ix_product_price_audits_product_created", table_name="product_price_audits")
    op.drop_table("product_price_audits")

    op.drop_index("ix_product_price_list_items_lookup", table_name="product_price_list_items")
    op.drop_table("product_price_list_items")

    op.drop_index("ix_product_price_lists_ns_active", table_name="product_price_lists")
    op.drop_table("product_price_lists")

    op.drop_index("ix_product_variants_product_id", table_name="product_variants")
    op.drop_table("product_variants")

    op.drop_constraint("ck_products_unit_conversion_pos", "products", type_="check")
    op.drop_column("products", "unit_conversion_factor")
    op.drop_column("products", "purchase_unit")

    op.drop_index("ix_product_categories_ns_parent", table_name="product_categories")
    op.drop_constraint("ck_product_categories_no_self_parent", "product_categories", type_="check")
    op.drop_constraint("fk_product_categories_parent_id", "product_categories", type_="foreignkey")
    op.drop_constraint("uq_product_categories_public_id", "product_categories", type_="unique")
    op.drop_column("product_categories", "sort_order")
    op.drop_column("product_categories", "description")
    op.drop_column("product_categories", "parent_id")
    op.drop_column("product_categories", "public_id")
