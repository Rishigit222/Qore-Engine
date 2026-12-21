"""Preserve router outputs and scope revocable learning grants to specific accounts."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0011_memory"
down_revision = "0009_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    owner = ["tenant_id", "user_id"]
    review = [*owner, "problem_id", "digest"]
    decision = [*owner, "decision_id"]
    op.create_table(
        "qx_decisions",
        *(sa.Column(name, sa.Uuid(), primary_key=True) for name in decision),
        sa.Column("problem_id", sa.Uuid(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("record", JSONB(), nullable=False),
        sa.Column("options", JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            review, [f"qx_confirmations.{k}" for k in review], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_decisions_owner_created", "qx_decisions", [*owner, "created_at", "decision_id"]
    )
    op.add_column("qx_jobs", sa.Column("decision_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_jobs_decision", "qx_jobs", "qx_decisions", decision, decision)
    op.create_index("ix_jobs_owner_decision", "qx_jobs", decision)
    op.create_table(
        "qx_learning_grants",
        *(
            sa.Column(name, sa.Uuid(), primary_key=True)
            for name in (*owner, "recipient_tenant", "recipient_user")
        ),
        sa.Column("grant_id", sa.Uuid(), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(owner, [f"qx_accounts.{k}" for k in owner], ondelete="CASCADE"),
    )


def downgrade() -> None:
    # Older releases cannot enforce grants. Remove only models derived from shared data.
    op.execute("DELETE FROM qx_router_models WHERE artifact ->> 'grant' IS NOT NULL")
    op.drop_table("qx_learning_grants")
    op.drop_index("ix_jobs_owner_decision", table_name="qx_jobs")
    op.drop_constraint("fk_jobs_decision", "qx_jobs", type_="foreignkey")
    op.drop_column("qx_jobs", "decision_id")
    op.drop_table("qx_decisions")
