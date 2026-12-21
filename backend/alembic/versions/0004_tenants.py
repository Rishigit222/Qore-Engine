"""Scope existing problem and feature rows to a reserved legacy tenant."""

import sqlalchemy as sa

from alembic import op

revision = "0004_tenants"
down_revision = "0003_features"
branch_labels = None
depends_on = None

LEGACY = "'00000000-0000-0000-0000-000000000000'::uuid"
OLD_FK = "fk_qx_features_problem_id_qx_problems"
NEW_FK = "fk_qx_features_tenant_id_qx_problems"


def upgrade() -> None:
    for table in ("qx_problems", "qx_features"):
        op.add_column(
            table, sa.Column("tenant_id", sa.Uuid(), nullable=False, server_default=sa.text(LEGACY))
        )
        op.alter_column(table, "tenant_id", server_default=None)
    op.create_unique_constraint("uq_qx_problems_tenant_id", "qx_problems", ["tenant_id", "id"])
    op.create_foreign_key(
        NEW_FK,
        "qx_features",
        "qx_problems",
        ["tenant_id", "problem_id"],
        ["tenant_id", "id"],
        ondelete="CASCADE",
    )
    op.drop_constraint(OLD_FK, "qx_features", type_="foreignkey")


def downgrade() -> None:
    # A v1.0-only application cannot decode cloud documents or isolate tenants.
    op.execute("LOCK TABLE qx_problems, qx_features IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM qx_problems
        WHERE tenant_id <> '00000000-0000-0000-0000-000000000000'::uuid
        OR document->>'schema_version' IS DISTINCT FROM '1.0.0') THEN
        RAISE EXCEPTION 'Rollback would discard tenant scope or expose unsupported QX-IR';
      END IF;
    END $$""")
    op.create_foreign_key(
        OLD_FK, "qx_features", "qx_problems", ["problem_id"], ["id"], ondelete="CASCADE"
    )
    op.drop_constraint(NEW_FK, "qx_features", type_="foreignkey")
    op.drop_constraint("uq_qx_problems_tenant_id", "qx_problems", type_="unique")
    for table in ("qx_features", "qx_problems"):
        op.drop_column(table, "tenant_id")
