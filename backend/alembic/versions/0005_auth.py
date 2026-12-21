"""Tenant-scoped credentials and revocable sessions."""

import sqlalchemy as sa

from alembic import op

revision = "0005_auth"
down_revision = "0004_tenants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "qx_accounts",
        sa.Column("tenant_id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("username", sa.String(), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("tenant_id", "username"),
    )
    op.create_table(
        "qx_sessions",
        sa.Column("tenant_id", sa.Uuid(), primary_key=True),
        sa.Column("digest", sa.String(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["qx_accounts.tenant_id", "qx_accounts.user_id"],
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("qx_sessions")
    op.drop_table("qx_accounts")
