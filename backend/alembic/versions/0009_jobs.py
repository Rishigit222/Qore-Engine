"""Persist account-scoped job claims and deduplicate submissions."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0009_jobs"
down_revision = "0008_routing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    owner = ["tenant_id", "user_id"]
    approval = [*owner, "problem_id", "digest"]
    result = [*owner, "execution_id"]
    op.create_table(
        "qx_jobs",
        *(sa.Column(k, sa.Uuid(), primary_key=True) for k in (*owner, "job_id")),
        sa.Column("problem_id", sa.Uuid(), nullable=False),
        *(
            sa.Column(k, sa.String(), nullable=False)
            for k in ("digest", "request_key", "solver_id", "status")
        ),
        sa.Column("payload", JSONB(), nullable=False),
        sa.Column("dispatched", sa.Boolean(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("time_limit_seconds", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("execution_id", sa.Uuid()),
        sa.Column("reason", sa.String()),
        sa.UniqueConstraint(*owner, "request_key"),
        sa.ForeignKeyConstraint(
            approval, [f"qx_confirmations.{k}" for k in approval], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(result, [f"qx_executions.{k}" for k in result], ondelete="CASCADE"),
    )
    op.create_index("ix_jobs_owner_created", "qx_jobs", [*owner, "created_at", "job_id"])


def downgrade() -> None:
    op.drop_table("qx_jobs")
