"""Tenant permissions, usage, audit and cost reservations."""

import sqlalchemy as sa

from alembic import op

revision = "0012_security"
down_revision = "0011_memory"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "qx_accounts", sa.Column("role", sa.String(), nullable=False, server_default="operator")
    )
    op.alter_column("qx_accounts", "role", server_default="viewer")
    op.create_check_constraint(
        "account_role", "qx_accounts", "role IN ('viewer','operator','admin')"
    )
    op.add_column(
        "qx_jobs",
        sa.Column("reserved_microusd", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.create_table(
        "qx_counters",
        sa.Column("tenant_id", sa.Uuid(), primary_key=True),
        sa.Column("metric", sa.String(), primary_key=True),
        sa.Column("subject", sa.String(), primary_key=True),
        sa.Column("window", sa.DateTime(timezone=True), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "qx_audit",
        sa.Column("tenant_id", sa.Uuid(), primary_key=True),
        sa.Column("event_id", sa.Uuid(), primary_key=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid()),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("outcome", sa.String(), nullable=False),
        sa.Column("reference", sa.Uuid()),
    )
    op.create_index("ix_audit_tenant_time", "qx_audit", ["tenant_id", "occurred_at", "event_id"])


def downgrade() -> None:
    op.drop_table("qx_audit")
    op.drop_table("qx_counters")
    op.drop_column("qx_jobs", "reserved_microusd")
    op.drop_constraint("account_role", "qx_accounts", type_="check")
    op.drop_column("qx_accounts", "role")
