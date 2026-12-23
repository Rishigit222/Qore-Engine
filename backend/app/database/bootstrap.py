"""One-off migration identity for dedicated QX RDS instances."""

from alembic.config import Config

from alembic import command
from app.config import load_settings
from app.database.connection import Database

GRANTS = (
    """
DO $$
BEGIN
 IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='qx_api') THEN
   CREATE ROLE qx_api LOGIN;
 END IF;
 IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='qx_worker') THEN
   CREATE ROLE qx_worker LOGIN;
 END IF;
END
$$
""",
    "GRANT rds_iam TO qx_api, qx_worker",
    "REVOKE CREATE ON SCHEMA public FROM PUBLIC",
    "GRANT USAGE ON SCHEMA public TO qx_api, qx_worker",
    "GRANT SELECT ON qx_problems, qx_confirmations, qx_decisions, qx_jobs TO qx_api, qx_worker",
    "GRANT INSERT ON qx_audit TO qx_api, qx_worker",
    "GRANT SELECT ON qx_accounts, qx_features, qx_benchmarks, qx_router_models, "
    "qx_learning_grants, qx_executions, qx_audit TO qx_api",
    "GRANT INSERT ON qx_problems, qx_features, qx_confirmations, qx_decisions, qx_jobs TO qx_api",
    "GRANT SELECT, INSERT, UPDATE ON qx_counters TO qx_api",
    "GRANT SELECT, INSERT, DELETE ON qx_sessions TO qx_api",
    "GRANT UPDATE (status, reason, finished_at, dispatched) ON qx_jobs TO qx_api",
    "GRANT SELECT (tenant_id,user_id,role,active) ON qx_accounts TO qx_worker",
    "GRANT INSERT ON qx_executions TO qx_worker",
    "GRANT UPDATE (status, reason, started_at, finished_at, attempts, execution_id) "
    "ON qx_jobs TO qx_worker",
)


def main() -> None:
    command.upgrade(Config("alembic.ini"), "head")
    db = Database(load_settings())
    try:
        with db.engine.begin() as conn:
            for statement in GRANTS:
                conn.exec_driver_sql(statement)
    finally:
        db.dispose()


if __name__ == "__main__":
    main()
