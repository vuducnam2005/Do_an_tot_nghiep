"""Standardize business product codes (SP0001, SP0002, ..., SP10000) with atomic DB counter and legacy mapping.

Revision ID: 20261228_0061
Revises: 20261227_0060
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text

revision = "20261228_0061"
down_revision = "20261227_0060"
branch_labels = None
depends_on = None


def _backfill_missing_product_codes(bind: sa.Connection) -> None:
    """Idempotently assign SPxxxx codes to any Product or ProductVariant with NULL product_code.

    Ordering rule (deterministic and explainable):
      - Scoped per `source_namespace` (one monotonic sequence shared across products and variants
        in the same business/enterprise so codes never collide and are identical across all branches).
      - Existing rows ordered strictly by `(created_at ASC, id ASC)`.
      - Running this backfill a second time is a complete no-op for rows that already have a code.
    """
    ns_rows = bind.execute(
        text(
            """
            SELECT DISTINCT source_namespace FROM (
                SELECT source_namespace FROM products
                UNION
                SELECT source_namespace FROM product_variants
            ) t
            ORDER BY source_namespace ASC
            """
        )
    ).fetchall()

    for (ns,) in ns_rows:
        # Ensure counter row exists and starts at least at the highest already-assigned SP number
        existing_max = bind.execute(
            text(
                """
                SELECT COALESCE(MAX(num), 0) FROM (
                    SELECT CAST(SUBSTRING(product_code FROM 3) AS BIGINT) AS num
                    FROM products
                    WHERE source_namespace = :ns AND product_code ~ '^SP[0-9]{4,}$'
                    UNION ALL
                    SELECT CAST(SUBSTRING(product_code FROM 3) AS BIGINT) AS num
                    FROM product_variants
                    WHERE source_namespace = :ns AND product_code ~ '^SP[0-9]{4,}$'
                    UNION ALL
                    SELECT COALESCE(last_number, 0) AS num
                    FROM product_code_counters
                    WHERE source_namespace = :ns
                ) u
                """
            ),
            {"ns": ns},
        ).scalar_one()
        current_seq = int(existing_max or 0)

        missing_products = bind.execute(
            text(
                """
                SELECT id, public_id, external_product_id, search_text_normalized
                FROM products
                WHERE source_namespace = :ns
                  AND (product_code IS NULL OR btrim(product_code) = '')
                ORDER BY created_at ASC, id ASC
                """
            ),
            {"ns": ns},
        ).fetchall()

        for prod_id, pub_id, ext_id, search_norm in missing_products:
            current_seq += 1
            code = f"SP{current_seq:04d}"
            lower_code = code.lower()
            existing_norm = str(search_norm or "").strip()
            if lower_code not in existing_norm.split():
                new_norm = f"{lower_code} {existing_norm}".strip()[:1000]
            else:
                new_norm = existing_norm
            bind.execute(
                text(
                    """
                    UPDATE products
                    SET product_code = :code,
                        search_text_normalized = :search_norm
                    WHERE id = :pid
                      AND (product_code IS NULL OR btrim(product_code) = '')
                    """
                ),
                {"code": code, "search_norm": new_norm, "pid": int(prod_id)},
            )
            bind.execute(
                text(
                    """
                    INSERT INTO product_code_mappings (
                        source_namespace, entity_type, entity_id,
                        entity_public_id, legacy_code, product_code
                    )
                    VALUES (:ns, 'PRODUCT', :eid, :pub_id, :legacy, :code)
                    ON CONFLICT (source_namespace, entity_type, entity_id) DO NOTHING
                    """
                ),
                {
                    "ns": ns,
                    "eid": int(prod_id),
                    "pub_id": str(pub_id),
                    "legacy": str(ext_id),
                    "code": code,
                },
            )

        missing_variants = bind.execute(
            text(
                """
                SELECT id, public_id, variant_sku
                FROM product_variants
                WHERE source_namespace = :ns
                  AND (product_code IS NULL OR btrim(product_code) = '')
                ORDER BY created_at ASC, id ASC
                """
            ),
            {"ns": ns},
        ).fetchall()

        for var_id, pub_id, var_sku in missing_variants:
            current_seq += 1
            code = f"SP{current_seq:04d}"
            bind.execute(
                text(
                    """
                    UPDATE product_variants
                    SET product_code = :code
                    WHERE id = :vid
                      AND (product_code IS NULL OR btrim(product_code) = '')
                    """
                ),
                {"code": code, "vid": int(var_id)},
            )
            bind.execute(
                text(
                    """
                    INSERT INTO product_code_mappings (
                        source_namespace, entity_type, entity_id,
                        entity_public_id, legacy_code, product_code
                    )
                    VALUES (:ns, 'VARIANT', :eid, :pub_id, :legacy, :code)
                    ON CONFLICT (source_namespace, entity_type, entity_id) DO NOTHING
                    """
                ),
                {
                    "ns": ns,
                    "eid": int(var_id),
                    "pub_id": str(pub_id),
                    "legacy": str(var_sku),
                    "code": code,
                },
            )

        # Persist monotonic high-water mark so future allocations never collide or reuse codes
        bind.execute(
            text(
                """
                INSERT INTO product_code_counters (source_namespace, last_number, updated_at)
                VALUES (:ns, :seq, NOW())
                ON CONFLICT (source_namespace)
                DO UPDATE SET
                    last_number = GREATEST(product_code_counters.last_number, EXCLUDED.last_number),
                    updated_at = NOW()
                """
            ),
            {"ns": ns, "seq": current_seq},
        )

    # Also ensure every already-coded row has a durable mapping record (idempotent repair)
    bind.execute(
        text(
            """
            INSERT INTO product_code_mappings (
                source_namespace, entity_type, entity_id,
                entity_public_id, legacy_code, product_code
            )
            SELECT source_namespace, 'PRODUCT', id, public_id, external_product_id, product_code
            FROM products
            WHERE product_code IS NOT NULL AND btrim(product_code) <> ''
            ON CONFLICT (source_namespace, entity_type, entity_id) DO NOTHING
            """
        )
    )
    bind.execute(
        text(
            """
            INSERT INTO product_code_mappings (
                source_namespace, entity_type, entity_id,
                entity_public_id, legacy_code, product_code
            )
            SELECT source_namespace, 'VARIANT', id, public_id, variant_sku, product_code
            FROM product_variants
            WHERE product_code IS NOT NULL AND btrim(product_code) <> ''
            ON CONFLICT (source_namespace, entity_type, entity_id) DO NOTHING
            """
        )
    )


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Counter table (atomic per-namespace monotonic allocator)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS product_code_counters (
            source_namespace VARCHAR(64) PRIMARY KEY,
            last_number BIGINT NOT NULL DEFAULT 0,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT ck_product_code_counters_nonneg CHECK (last_number >= 0)
        )
        """
    )

    # 2. Legacy -> standardized SP code audit mapping table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS product_code_mappings (
            id BIGSERIAL PRIMARY KEY,
            source_namespace VARCHAR(64) NOT NULL,
            entity_type VARCHAR(16) NOT NULL,
            entity_id BIGINT NOT NULL,
            entity_public_id VARCHAR(32) NOT NULL,
            legacy_code VARCHAR(128) NOT NULL,
            product_code VARCHAR(32) NOT NULL,
            assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_product_code_mappings_ns_entity UNIQUE (source_namespace, entity_type, entity_id),
            CONSTRAINT uq_product_code_mappings_ns_code UNIQUE (source_namespace, product_code),
            CONSTRAINT ck_product_code_mappings_entity_type CHECK (entity_type IN ('PRODUCT', 'VARIANT')),
            CONSTRAINT ck_product_code_mappings_code_format CHECK (product_code ~ '^SP[0-9]{4,}$')
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_product_code_mappings_ns_legacy
        ON product_code_mappings (source_namespace, legacy_code)
        """
    )

    # 3. Add product_code columns (nullable first for safe backfill)
    op.execute("ALTER TABLE products ADD COLUMN IF NOT EXISTS product_code VARCHAR(32)")
    op.execute("ALTER TABLE product_variants ADD COLUMN IF NOT EXISTS product_code VARCHAR(32)")

    # 4. Idempotent deterministic backfill
    _backfill_missing_product_codes(bind)

    # 5. Enforce NOT NULL, uniqueness, regex format check, and lookup indexes
    op.execute("ALTER TABLE products ALTER COLUMN product_code SET NOT NULL")
    op.execute("ALTER TABLE product_variants ALTER COLUMN product_code SET NOT NULL")

    op.execute(
        """
        DO $$
        DECLARE
            cur_ns OID := (SELECT oid FROM pg_namespace WHERE nspname = current_schema());
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'uq_products_ns_product_code' AND connamespace = cur_ns
            ) THEN
                ALTER TABLE products ADD CONSTRAINT uq_products_ns_product_code UNIQUE (source_namespace, product_code);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'ck_products_product_code_format' AND connamespace = cur_ns
            ) THEN
                ALTER TABLE products ADD CONSTRAINT ck_products_product_code_format CHECK (product_code ~ '^SP[0-9]{4,}$');
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'uq_product_variants_ns_product_code' AND connamespace = cur_ns
            ) THEN
                ALTER TABLE product_variants ADD CONSTRAINT uq_product_variants_ns_product_code UNIQUE (source_namespace, product_code);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'ck_product_variants_product_code_format' AND connamespace = cur_ns
            ) THEN
                ALTER TABLE product_variants ADD CONSTRAINT ck_product_variants_product_code_format CHECK (product_code ~ '^SP[0-9]{4,}$');
            END IF;
        END $$;
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_products_ns_product_code ON products (source_namespace, product_code)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_product_variants_ns_product_code ON product_variants (source_namespace, product_code)"
    )

    # 6. Database-level BEFORE INSERT trigger to guarantee atomic SPxxxx assignment even on direct inserts
    op.execute(
        """
        CREATE OR REPLACE FUNCTION assign_product_code_if_missing()
        RETURNS TRIGGER AS $$
        DECLARE
            next_num BIGINT;
        BEGIN
            IF NEW.product_code IS NULL OR btrim(NEW.product_code) = '' THEN
                INSERT INTO product_code_counters (source_namespace, last_number, updated_at)
                VALUES (NEW.source_namespace, 1, NOW())
                ON CONFLICT (source_namespace)
                DO UPDATE SET
                    last_number = product_code_counters.last_number + 1,
                    updated_at = NOW()
                RETURNING last_number INTO next_num;

                NEW.product_code := 'SP' || LPAD(next_num::TEXT, GREATEST(4, LENGTH(next_num::TEXT)), '0');
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION record_product_code_mapping_after_insert()
        RETURNS TRIGGER AS $$
        BEGIN
            IF TG_TABLE_NAME = 'products' THEN
                INSERT INTO product_code_mappings (
                    source_namespace, entity_type, entity_id,
                    entity_public_id, legacy_code, product_code
                )
                VALUES (
                    NEW.source_namespace, 'PRODUCT', NEW.id,
                    NEW.public_id, NEW.external_product_id, NEW.product_code
                )
                ON CONFLICT (source_namespace, entity_type, entity_id) DO NOTHING;
            ELSIF TG_TABLE_NAME = 'product_variants' THEN
                INSERT INTO product_code_mappings (
                    source_namespace, entity_type, entity_id,
                    entity_public_id, legacy_code, product_code
                )
                VALUES (
                    NEW.source_namespace, 'VARIANT', NEW.id,
                    NEW.public_id, NEW.variant_sku, NEW.product_code
                )
                ON CONFLICT (source_namespace, entity_type, entity_id) DO NOTHING;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    op.execute("DROP TRIGGER IF EXISTS trg_products_assign_product_code ON products")
    op.execute(
        """
        CREATE TRIGGER trg_products_assign_product_code
        BEFORE INSERT ON products
        FOR EACH ROW
        EXECUTE FUNCTION assign_product_code_if_missing()
        """
    )
    op.execute("DROP TRIGGER IF EXISTS trg_products_record_code_mapping ON products")
    op.execute(
        """
        CREATE TRIGGER trg_products_record_code_mapping
        AFTER INSERT ON products
        FOR EACH ROW
        EXECUTE FUNCTION record_product_code_mapping_after_insert()
        """
    )

    op.execute("DROP TRIGGER IF EXISTS trg_product_variants_assign_product_code ON product_variants")
    op.execute(
        """
        CREATE TRIGGER trg_product_variants_assign_product_code
        BEFORE INSERT ON product_variants
        FOR EACH ROW
        EXECUTE FUNCTION assign_product_code_if_missing()
        """
    )
    op.execute("DROP TRIGGER IF EXISTS trg_product_variants_record_code_mapping ON product_variants")
    op.execute(
        """
        CREATE TRIGGER trg_product_variants_record_code_mapping
        AFTER INSERT ON product_variants
        FOR EACH ROW
        EXECUTE FUNCTION record_product_code_mapping_after_insert()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_product_variants_record_code_mapping ON product_variants")
    op.execute("DROP TRIGGER IF EXISTS trg_product_variants_assign_product_code ON product_variants")
    op.execute("DROP TRIGGER IF EXISTS trg_products_record_code_mapping ON products")
    op.execute("DROP TRIGGER IF EXISTS trg_products_assign_product_code ON products")
    op.execute("DROP FUNCTION IF EXISTS record_product_code_mapping_after_insert()")
    op.execute("DROP FUNCTION IF EXISTS assign_product_code_if_missing()")
    op.execute("DROP INDEX IF EXISTS ix_product_variants_ns_product_code")
    op.execute("DROP INDEX IF EXISTS ix_products_ns_product_code")
    op.execute("ALTER TABLE product_variants DROP CONSTRAINT IF EXISTS ck_product_variants_product_code_format")
    op.execute("ALTER TABLE product_variants DROP CONSTRAINT IF EXISTS uq_product_variants_ns_product_code")
    op.execute("ALTER TABLE products DROP CONSTRAINT IF EXISTS ck_products_product_code_format")
    op.execute("ALTER TABLE products DROP CONSTRAINT IF EXISTS uq_products_ns_product_code")
    op.execute("ALTER TABLE product_variants DROP COLUMN IF EXISTS product_code")
    op.execute("ALTER TABLE products DROP COLUMN IF EXISTS product_code")
    op.execute("DROP INDEX IF EXISTS ix_product_code_mappings_ns_legacy")
    op.execute("DROP TABLE IF EXISTS product_code_mappings")
    op.execute("DROP TABLE IF EXISTS product_code_counters")
