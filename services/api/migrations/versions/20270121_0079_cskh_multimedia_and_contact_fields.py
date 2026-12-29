"""Extend cskh_conversations with topic/contact fields and allow STAGED unattached cskh_attachments.

Revision ID: 20270121_0079
Revises: 20270120_0078
Create Date: 2026-12-29 12:25:00+07:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20270121_0079"
down_revision = "20270120_0078"
branch_labels = None
depends_on = None


def _has_column(insp: sa.Inspector, table: str, name: str) -> bool:
    return any(col.get("name") == name for col in insp.get_columns(table))


def _has_check(insp: sa.Inspector, table: str, name: str) -> bool:
    return any(ck.get("name") == name for ck in insp.get_check_constraints(table))


def _has_index(insp: sa.Inspector, table: str, name: str) -> bool:
    return any(ix.get("name") == name for ix in insp.get_indexes(table))


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if insp.has_table("cskh_conversations"):
        if not _has_column(insp, "cskh_conversations", "topic_category"):
            op.add_column(
                "cskh_conversations",
                sa.Column(
                    "topic_category",
                    sa.String(length=32),
                    nullable=False,
                    server_default=sa.text("'GENERAL'"),
                ),
            )
        if not _has_column(insp, "cskh_conversations", "contact_phone"):
            op.add_column(
                "cskh_conversations",
                sa.Column("contact_phone", sa.String(length=32), nullable=True),
            )
        if not _has_column(insp, "cskh_conversations", "preferred_contact_method"):
            op.add_column(
                "cskh_conversations",
                sa.Column(
                    "preferred_contact_method",
                    sa.String(length=24),
                    nullable=False,
                    server_default=sa.text("'WEB_AND_PHONE'"),
                ),
            )

        insp = sa.inspect(bind)
        if not _has_check(insp, "cskh_conversations", "ck_cskh_conv_topic"):
            op.create_check_constraint(
                "ck_cskh_conv_topic",
                "cskh_conversations",
                "topic_category IN ('ORDER_DELIVERY', 'PRODUCT_QUALITY', 'RETURN_REFUND', 'PAYMENT_VOUCHER', 'GENERAL')",
            )
        if not _has_check(insp, "cskh_conversations", "ck_cskh_conv_contact_method"):
            op.create_check_constraint(
                "ck_cskh_conv_contact_method",
                "cskh_conversations",
                "preferred_contact_method IN ('WEB_AND_PHONE', 'PHONE_CALL', 'ZALO_MESSAGE')",
            )

    if insp.has_table("cskh_attachments"):
        cols = {col["name"]: col for col in insp.get_columns("cskh_attachments")}
        conv_col = cols.get("conversation_id")
        if conv_col is not None and not conv_col.get("nullable", False):
            op.alter_column(
                "cskh_attachments",
                "conversation_id",
                existing_type=sa.BigInteger(),
                nullable=True,
            )

        insp = sa.inspect(bind)
        if not _has_check(insp, "cskh_attachments", "ck_cskh_att_conv_bound"):
            op.create_check_constraint(
                "ck_cskh_att_conv_bound",
                "cskh_attachments",
                "(status IN ('STAGED', 'DELETED')) OR (conversation_id IS NOT NULL)",
            )
        if not _has_index(insp, "cskh_attachments", "ix_cskh_att_staged_owner"):
            op.create_index(
                "ix_cskh_att_staged_owner",
                "cskh_attachments",
                ["source_namespace", "uploaded_by_type", "uploaded_by_ref_id", "status", "created_at"],
                unique=False,
            )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if insp.has_table("cskh_attachments"):
        if _has_index(insp, "cskh_attachments", "ix_cskh_att_staged_owner"):
            op.drop_index("ix_cskh_att_staged_owner", table_name="cskh_attachments")
        if _has_check(insp, "cskh_attachments", "ck_cskh_att_conv_bound"):
            op.drop_constraint("ck_cskh_att_conv_bound", "cskh_attachments", type_="check")
        op.execute("DELETE FROM cskh_attachments WHERE conversation_id IS NULL")
        op.alter_column(
            "cskh_attachments",
            "conversation_id",
            existing_type=sa.BigInteger(),
            nullable=False,
        )

    if insp.has_table("cskh_conversations"):
        if _has_check(insp, "cskh_conversations", "ck_cskh_conv_contact_method"):
            op.drop_constraint("ck_cskh_conv_contact_method", "cskh_conversations", type_="check")
        if _has_check(insp, "cskh_conversations", "ck_cskh_conv_topic"):
            op.drop_constraint("ck_cskh_conv_topic", "cskh_conversations", type_="check")
        if _has_column(insp, "cskh_conversations", "preferred_contact_method"):
            op.drop_column("cskh_conversations", "preferred_contact_method")
        if _has_column(insp, "cskh_conversations", "contact_phone"):
            op.drop_column("cskh_conversations", "contact_phone")
        if _has_column(insp, "cskh_conversations", "topic_category"):
            op.drop_column("cskh_conversations", "topic_category")
