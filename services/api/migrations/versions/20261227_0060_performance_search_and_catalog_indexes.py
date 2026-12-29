"""Add pg_trgm search indexes and composite catalog/branch-listing/media indexes for end-to-end latency optimization.

Revision ID: 20261227_0060
Revises: 20261226_0059
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision = "20261227_0060"
down_revision = "20261226_0059"
branch_labels = None
depends_on = None


def _ensure_pg_trgm_schema() -> str:
    """Install/relocate pg_trgm in `public` when available and return its quoted schema name.

    PostgreSQL allows only one `pg_trgm` extension instance per database. When isolated schemas set
    `search_path` without `public` (e.g. `SET search_path TO "sales_test_..."`), an unqualified
    `gin_trgm_ops` cannot resolve if `pg_trgm` lives in `public`, and placing `pg_trgm` inside an
    ephemeral schema would drop it on `DROP SCHEMA ... CASCADE`. Anchoring `pg_trgm` in `public`
    and schema-qualifying `<ext_schema>.gin_trgm_ops` works identically in production (`public`)
    and in strict isolated schema harnesses.
    """
    bind = op.get_bind()
    has_public = bool(
        bind.execute(
            text("SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname = 'public')")
        ).scalar()
    )
    ext_schema = bind.execute(
        text(
            "SELECT n.nspname "
            "FROM pg_extension e "
            "JOIN pg_namespace n ON n.oid = e.extnamespace "
            "WHERE e.extname = 'pg_trgm'"
        )
    ).scalar()

    if ext_schema is None:
        if has_public:
            op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm SCHEMA public")
        else:
            op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    elif has_public and str(ext_schema) != "public":
        op.execute("ALTER EXTENSION pg_trgm SET SCHEMA public")

    resolved_schema = bind.execute(
        text(
            "SELECT n.nspname "
            "FROM pg_extension e "
            "JOIN pg_namespace n ON n.oid = e.extnamespace "
            "WHERE e.extname = 'pg_trgm'"
        )
    ).scalar()
    if not resolved_schema:
        raise RuntimeError("pg_trgm extension could not be resolved after installation.")
    return bind.dialect.identifier_preparer.quote(str(resolved_schema))


def upgrade() -> None:
    # 1. Trigram extension for leading-wildcard Vietnamese accent-folded LIKE '%tok%' queries
    trgm_schema = _ensure_pg_trgm_schema()

    # 2. GIN trigram indexes on normalized product search columns
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_products_search_norm_trgm "
        f"ON products USING gin (search_text_normalized {trgm_schema}.gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_com_profile_keywords_trgm "
        f"ON commerce_product_profiles USING gin (search_keywords_normalized {trgm_schema}.gin_trgm_ops)"
    )

    # 3. Composite lookup index on commerce_branch_listings (source_namespace, product_id)
    # Eliminates the 24,325-row full Seq Scan when loading branch listings by product_ids across stores.
    # (commerce_product_profiles already has ix_com_prod_profile_ns_pub_feat and commerce_product_media
    # already has ix_com_media_product_sort, so we avoid creating duplicate indexes.)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_com_branch_listing_ns_prod "
        "ON commerce_branch_listings (source_namespace, product_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_com_branch_listing_ns_prod")
    op.execute("DROP INDEX IF EXISTS ix_com_profile_keywords_trgm")
    op.execute("DROP INDEX IF EXISTS ix_products_search_norm_trgm")
