"""Store feature vectors and their placement inputs per problem and version."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0003_features"
down_revision = "0002_problems"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "qx_features",
        sa.Column(
            "problem_id",
            sa.Uuid(),
            sa.ForeignKey("qx_problems.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("schema_version", sa.String(), primary_key=True),
        sa.Column("input_digest", sa.String(), primary_key=True),
        sa.Column("placement", JSONB(), nullable=True),
        sa.Column("vector", JSONB(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("qx_features")
