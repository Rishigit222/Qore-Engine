"""Schema baseline; no business tables are authorized in Phase 1.

Alembic itself creates and maintains the alembic_version table.
"""

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Record the empty domain-schema baseline through Alembic."""


def downgrade() -> None:
    """Return to an unversioned domain schema; there are no domain tables."""
