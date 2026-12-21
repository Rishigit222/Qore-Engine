"""Explicit per-account confirmation of reviewed QX-IR documents."""

import sqlalchemy as sa

from alembic import op

revision = "0006_confirmations"
down_revision = "0005_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "qx_confirmations",
        sa.Column("tenant_id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("problem_id", sa.Uuid(), primary_key=True),
        sa.Column("digest", sa.String(), primary_key=True),
        sa.Column(
            "confirmed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["qx_accounts.tenant_id", "qx_accounts.user_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "problem_id"],
            ["qx_problems.tenant_id", "qx_problems.id"],
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("qx_confirmations")
