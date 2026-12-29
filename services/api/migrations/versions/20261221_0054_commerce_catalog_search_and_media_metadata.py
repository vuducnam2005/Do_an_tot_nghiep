"""Add shared catalog search normalization, product specs, commerce order-qty rules, media provenance, and cart price snapshot.

Revision ID: 20261221_0054
Revises: 20261220_0053
"""

from __future__ import annotations

import re
import unicodedata

from alembic import op
import sqlalchemy as sa

revision = "20261221_0054"
down_revision = "20261220_0053"
branch_labels = None
depends_on = None

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def _normalize_vi(value: str | None) -> str:
    if not value:
        return ""
    text = value.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return _NON_ALNUM_RE.sub(" ", stripped.lower()).strip()


def _current_schema(bind: sa.Connection) -> str:
    return str(bind.execute(sa.text("SELECT current_schema()")).scalar() or "public")


def _has_col(bind: sa.Connection, schema: str, table: str, col: str) -> bool:
    return (
        bind.execute(
            sa.text(
                """
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = :schema
                  AND table_name = :table
                  AND column_name = :col
                LIMIT 1
                """
            ),
            {"schema": schema, "table": table, "col": col},
        ).first()
        is not None
    )


def _has_index(bind: sa.Connection, schema: str, table: str, index_name: str) -> bool:
    return (
        bind.execute(
            sa.text(
                """
                SELECT 1
                FROM pg_indexes
                WHERE schemaname = :schema
                  AND tablename = :table
                  AND indexname = :idx
                LIMIT 1
                """
            ),
            {"schema": schema, "table": table, "idx": index_name},
        ).first()
        is not None
    )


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

    # 1. Canonical product enrichment & accent-folded search column (no pg_trgm/unaccent extension required)
    if not _has_col(bind, schema, "products", "brand_name"):
        op.add_column("products", sa.Column("brand_name", sa.String(length=120), nullable=True))
    if not _has_col(bind, schema, "products", "barcode"):
        op.add_column("products", sa.Column("barcode", sa.String(length=64), nullable=True))
    if not _has_col(bind, schema, "products", "pack_spec"):
        op.add_column("products", sa.Column("pack_spec", sa.String(length=120), nullable=True))
    if not _has_col(bind, schema, "products", "search_text_normalized"):
        op.add_column(
            "products",
            sa.Column(
                "search_text_normalized",
                sa.Text(),
                nullable=False,
                server_default=sa.text("''"),
            ),
        )
    if not _has_index(bind, schema, "products", "ix_products_ns_status_sku_lower"):
        op.create_index(
            "ix_products_ns_status_sku_lower",
            "products",
            ["source_namespace", "status", sa.text("lower(external_product_id)")],
        )
    if not _has_index(bind, schema, "products", "ix_products_ns_search_norm_prefix"):
        op.create_index(
            "ix_products_ns_search_norm_prefix",
            "products",
            ["source_namespace", "search_text_normalized"],
            postgresql_ops={"search_text_normalized": "text_pattern_ops"},
        )

    # 2. Online product profile order-quantity constraints & curated ordering
    # Note: on fresh/disposable schemas, 20261219_0051 calls Base.metadata.create_all() and may already include these.
    if not _has_col(bind, schema, "commerce_product_profiles", "min_order_qty"):
        op.add_column(
            "commerce_product_profiles",
            sa.Column("min_order_qty", sa.Integer(), nullable=False, server_default=sa.text("1")),
        )
    if not _has_col(bind, schema, "commerce_product_profiles", "max_order_qty"):
        op.add_column(
            "commerce_product_profiles",
            sa.Column("max_order_qty", sa.Integer(), nullable=False, server_default=sa.text("50")),
        )
    if not _has_col(bind, schema, "commerce_product_profiles", "qty_step"):
        op.add_column(
            "commerce_product_profiles",
            sa.Column("qty_step", sa.Integer(), nullable=False, server_default=sa.text("1")),
        )
    if not _has_col(bind, schema, "commerce_product_profiles", "display_order"):
        op.add_column(
            "commerce_product_profiles",
            sa.Column("display_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        )
    if not _has_col(bind, schema, "commerce_product_profiles", "search_keywords_normalized"):
        op.add_column(
            "commerce_product_profiles",
            sa.Column("search_keywords_normalized", sa.String(length=320), nullable=True),
        )
    if not _has_constraint(bind, schema, "commerce_product_profiles", "ck_com_prod_min_qty"):
        op.create_check_constraint(
            "ck_com_prod_min_qty",
            "commerce_product_profiles",
            "min_order_qty >= 1 AND min_order_qty <= 1000",
        )
    if not _has_constraint(bind, schema, "commerce_product_profiles", "ck_com_prod_max_qty"):
        op.create_check_constraint(
            "ck_com_prod_max_qty",
            "commerce_product_profiles",
            "max_order_qty >= min_order_qty AND max_order_qty <= 1000",
        )
    if not _has_constraint(bind, schema, "commerce_product_profiles", "ck_com_prod_qty_step"):
        op.create_check_constraint(
            "ck_com_prod_qty_step",
            "commerce_product_profiles",
            "qty_step >= 1 AND qty_step <= 100",
        )
    if not _has_index(bind, schema, "commerce_product_profiles", "ix_com_prod_profile_ns_pub_feat"):
        op.create_index(
            "ix_com_prod_profile_ns_pub_feat",
            "commerce_product_profiles",
            ["source_namespace", "is_published_online", "is_featured", "display_order"],
        )

    # 3. Media provenance & SKU-match verification metadata
    if not _has_col(bind, schema, "commerce_product_media", "source_type"):
        op.add_column(
            "commerce_product_media",
            sa.Column(
                "source_type",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'UPLOAD_STAFF'"),
            ),
        )
    if not _has_col(bind, schema, "commerce_product_media", "source_ref"):
        op.add_column(
            "commerce_product_media",
            sa.Column("source_ref", sa.String(length=500), nullable=True),
        )
    if not _has_col(bind, schema, "commerce_product_media", "license_note"):
        op.add_column(
            "commerce_product_media",
            sa.Column("license_note", sa.String(length=255), nullable=True),
        )
    if not _has_col(bind, schema, "commerce_product_media", "match_level"):
        op.add_column(
            "commerce_product_media",
            sa.Column(
                "match_level",
                sa.String(length=40),
                nullable=False,
                server_default=sa.text("'UNVERIFIED'"),
            ),
        )
    if not _has_col(bind, schema, "commerce_product_media", "verified_at"):
        op.add_column(
            "commerce_product_media",
            sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_col(bind, schema, "commerce_product_media", "verified_by_user_id"):
        op.add_column(
            "commerce_product_media",
            sa.Column(
                "verified_by_user_id",
                sa.BigInteger(),
                sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )
    if not _has_constraint(bind, schema, "commerce_product_media", "ck_com_media_source_type"):
        op.create_check_constraint(
            "ck_com_media_source_type",
            "commerce_product_media",
            "source_type IN ('PROJECT_ASSET', 'MANUFACTURER_OFFICIAL', 'LICENSED_STOCK', 'AI_GENERATED_STUDIO', 'UPLOAD_STAFF')",
        )
    if not _has_constraint(bind, schema, "commerce_product_media", "ck_com_media_match_level"):
        op.create_check_constraint(
            "ck_com_media_match_level",
            "commerce_product_media",
            "match_level IN ('EXACT_BRANDED_SKU', 'GENERIC_UNBRANDED_SKU_EXACT_PACK', 'CATEGORY_ILLUSTRATION', 'STAFF_UPLOADED', 'UNVERIFIED')",
        )
    if not _has_index(bind, schema, "commerce_product_media", "ix_com_media_ns_sha256"):
        op.create_index(
            "ix_com_media_ns_sha256",
            "commerce_product_media",
            ["source_namespace", "sha256_hex"],
        )

    # 4. Cart unit price snapshot for detecting price changes while customer holds a cart
    if not _has_col(bind, schema, "commerce_cart_items", "added_unit_price_vnd"):
        op.add_column(
            "commerce_cart_items",
            sa.Column("added_unit_price_vnd", sa.Numeric(precision=18, scale=0), nullable=True),
        )

    # 5. Backfill search_text_normalized for existing products
    rows = bind.execute(
        sa.text(
            """
            SELECT p.id, p.external_product_id, p.product_name, c.name AS category_name
            FROM products p
            LEFT JOIN product_categories c ON c.id = p.category_id
            """
        )
    ).mappings().all()
    if rows:
        update_stmt = sa.text(
            "UPDATE products SET search_text_normalized = :val WHERE id = :pid"
        )
        for row in rows:
            parts = [
                _normalize_vi(row["external_product_id"]),
                _normalize_vi(row["product_name"]),
                _normalize_vi(row["category_name"]),
            ]
            norm_text = " ".join(p for p in parts if p)[:1000]
            bind.execute(update_stmt, {"val": norm_text, "pid": row["id"]})


def downgrade() -> None:
    bind = op.get_bind()
    schema = _current_schema(bind)

    if _has_col(bind, schema, "commerce_cart_items", "added_unit_price_vnd"):
        op.drop_column("commerce_cart_items", "added_unit_price_vnd")

    if _has_index(bind, schema, "commerce_product_media", "ix_com_media_ns_sha256"):
        op.drop_index("ix_com_media_ns_sha256", table_name="commerce_product_media")
    if _has_constraint(bind, schema, "commerce_product_media", "ck_com_media_match_level"):
        op.drop_constraint("ck_com_media_match_level", "commerce_product_media", type_="check")
    if _has_constraint(bind, schema, "commerce_product_media", "ck_com_media_source_type"):
        op.drop_constraint("ck_com_media_source_type", "commerce_product_media", type_="check")
    for col in ("verified_by_user_id", "verified_at", "match_level", "license_note", "source_ref", "source_type"):
        if _has_col(bind, schema, "commerce_product_media", col):
            op.drop_column("commerce_product_media", col)

    if _has_index(bind, schema, "commerce_product_profiles", "ix_com_prod_profile_ns_pub_feat"):
        op.drop_index("ix_com_prod_profile_ns_pub_feat", table_name="commerce_product_profiles")
    for con in ("ck_com_prod_qty_step", "ck_com_prod_max_qty", "ck_com_prod_min_qty"):
        if _has_constraint(bind, schema, "commerce_product_profiles", con):
            op.drop_constraint(con, "commerce_product_profiles", type_="check")
    for col in ("search_keywords_normalized", "display_order", "qty_step", "max_order_qty", "min_order_qty"):
        if _has_col(bind, schema, "commerce_product_profiles", col):
            op.drop_column("commerce_product_profiles", col)

    if _has_index(bind, schema, "products", "ix_products_ns_search_norm_prefix"):
        op.drop_index("ix_products_ns_search_norm_prefix", table_name="products")
    if _has_index(bind, schema, "products", "ix_products_ns_status_sku_lower"):
        op.drop_index("ix_products_ns_status_sku_lower", table_name="products")
    for col in ("search_text_normalized", "pack_spec", "barcode", "brand_name"):
        if _has_col(bind, schema, "products", col):
            op.drop_column("products", col)
