"""Persist versioned QX-IR documents."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0002_problems"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "qx_problems",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document", JSONB(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("qx_problems")
