"""Allow the daily stock reconciliation job.

Revision ID: 20270106_0070
Revises: 20270105_0069
"""

from __future__ import annotations

from alembic import op


revision = "20270106_0070"
down_revision = "20270105_0069"
branch_labels = None
depends_on = None

_BEFORE = "'SOURCE_SYNC', 'REPORT_SNAPSHOT', 'ML_FORECAST_RETRAIN', 'ALERT_EVALUATION'"


def _allow(job_types: str) -> None:
    op.execute("ALTER TABLE platform_jobs DROP CONSTRAINT IF EXISTS ck_platform_jobs_type")
    op.execute(f"ALTER TABLE platform_jobs ADD CONSTRAINT ck_platform_jobs_type CHECK (job_type IN ({job_types}))")


def upgrade() -> None:
    _allow(f"{_BEFORE}, 'STOCK_RECONCILIATION'")


def downgrade() -> None:
    """The previous release cannot read this kind of job. Only check results are removed; stock is never touched."""
    op.execute("DELETE FROM platform_jobs WHERE job_type = 'STOCK_RECONCILIATION'")
    _allow(_BEFORE)
