"""Classical execution records tied to the exact user confirmation."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0007_executions"
down_revision = "0006_confirmations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "qx_executions",
        sa.Column("tenant_id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("execution_id", sa.Uuid(), primary_key=True),
        sa.Column("problem_id", sa.Uuid(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("record", JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id", "problem_id", "digest"],
            [
                "qx_confirmations.tenant_id",
                "qx_confirmations.user_id",
                "qx_confirmations.problem_id",
                "qx_confirmations.digest",
            ],
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("qx_executions")
