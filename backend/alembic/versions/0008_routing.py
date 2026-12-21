"""Per-account benchmark observations and immutable training snapshots."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0008_routing"
down_revision = "0007_executions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table, key, payload, parent in (
        ("qx_benchmarks", "execution_id", "record", "qx_executions"),
        ("qx_router_models", "version", "artifact", "qx_accounts"),
    ):
        scope = ["tenant_id", "user_id"]
        if parent == "qx_executions":
            scope.append("execution_id")
        op.create_table(
            table,
            sa.Column("tenant_id", sa.Uuid(), primary_key=True),
            sa.Column("user_id", sa.Uuid(), primary_key=True),
            sa.Column(key, sa.Uuid(), primary_key=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column(payload, JSONB(), nullable=False),
            sa.ForeignKeyConstraint(
                scope, [f"{parent}.{column}" for column in scope], ondelete="CASCADE"
            ),
        )


def downgrade() -> None:
    op.drop_table("qx_router_models")
    op.drop_table("qx_benchmarks")
