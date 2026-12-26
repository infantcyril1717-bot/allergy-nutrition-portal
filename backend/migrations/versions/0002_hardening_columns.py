"""Add optimistic concurrency version, invalidation timestamp, and portal audit log.

Strictly additive and reversible. Never drops, resets, or alters existing data.

Revision ID: 0002_hardening_columns
Revises: 0001_initial_schema
Create Date: 2026-12-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_hardening_columns"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_names(bind) -> set[str]:
    return set(sa.inspect(bind).get_table_names())


def _column_names(bind, table: str) -> set[str]:
    return {col["name"] for col in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    existing_tables = _table_names(bind)

    if "meal_plans" in existing_tables:
        cols = _column_names(bind, "meal_plans")
        if "invalidated_at" not in cols:
            op.add_column(
                "meal_plans",
                sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
            )
        if "version" not in cols:
            op.add_column(
                "meal_plans",
                sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            )

    if "portal_audit_events" not in existing_tables:
        op.create_table(
            "portal_audit_events",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("subject_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("actor_role", sa.String(length=20), nullable=False),
            sa.Column("actor_name", sa.String(length=100), nullable=False),
            sa.Column("action", sa.String(length=60), nullable=False),
            sa.Column("entity_type", sa.String(length=40), nullable=False),
            sa.Column("entity_id", sa.Integer(), nullable=True),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("details", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_portal_audit_events_id", "portal_audit_events", ["id"])
        op.create_index("ix_portal_audit_events_subject_user_id", "portal_audit_events", ["subject_user_id"])
        op.create_index("ix_portal_audit_events_actor_id", "portal_audit_events", ["actor_id"])
        op.create_index("ix_portal_audit_events_action", "portal_audit_events", ["action"])


def downgrade() -> None:
    bind = op.get_bind()
    existing_tables = _table_names(bind)

    if "portal_audit_events" in existing_tables:
        op.drop_index("ix_portal_audit_events_action", table_name="portal_audit_events")
        op.drop_index("ix_portal_audit_events_actor_id", table_name="portal_audit_events")
        op.drop_index("ix_portal_audit_events_subject_user_id", table_name="portal_audit_events")
        op.drop_index("ix_portal_audit_events_id", table_name="portal_audit_events")
        op.drop_table("portal_audit_events")

    if "meal_plans" in existing_tables:
        cols = _column_names(bind, "meal_plans")
        if "version" in cols:
            op.drop_column("meal_plans", "version")
        if "invalidated_at" in cols:
            op.drop_column("meal_plans", "invalidated_at")
