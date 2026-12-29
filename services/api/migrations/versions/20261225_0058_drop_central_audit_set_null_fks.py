"""Drop ON DELETE SET NULL foreign keys from immutable central_audit_events so deleting retired auth_users/org_locations never triggers CENTRAL_AUDIT_APPEND_ONLY_IMMUTABLE.

Revision ID: 20261225_0058
Revises: 20261224_0057
"""

from __future__ import annotations

from alembic import op

revision = "20261225_0058"
down_revision = "20261224_0057"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        DECLARE
            fk_rec RECORD;
        BEGIN
            FOR fk_rec IN
                SELECT con.conname
                FROM pg_constraint con
                JOIN pg_class rel ON rel.oid = con.conrelid
                JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
                WHERE nsp.nspname = current_schema()
                  AND rel.relname = 'central_audit_events'
                  AND con.contype = 'f'
            LOOP
                EXECUTE format(
                    'ALTER TABLE %I.central_audit_events DROP CONSTRAINT IF EXISTS %I',
                    current_schema(),
                    fk_rec.conname
                );
            END LOOP;
        END;
        $$;
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_central_audit_actor_user "
        "ON central_audit_events (actor_user_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_central_audit_actor_user")
    op.execute(
        "ALTER TABLE central_audit_events "
        "ADD CONSTRAINT central_audit_events_actor_user_id_fkey "
        "FOREIGN KEY (actor_user_id) REFERENCES auth_users(id) ON DELETE SET NULL NOT VALID"
    )
    op.execute(
        "ALTER TABLE central_audit_events "
        "ADD CONSTRAINT central_audit_events_location_id_fkey "
        "FOREIGN KEY (location_id) REFERENCES org_locations(id) ON DELETE SET NULL NOT VALID"
    )
