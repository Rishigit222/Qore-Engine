import json
from uuid import UUID

from app.database.connection import Database
from app.models.execution import ExecutionRow
from app.schemas.executions import Execution


class Executions:
    def __init__(self, database: Database, tenant_id: UUID, user_id: UUID) -> None:
        self.db = database
        self.tenant_id = tenant_id
        self.user_id = user_id

    def save(self, value: Execution) -> None:
        with self.db.session() as session, session.begin():
            session.add(
                ExecutionRow(
                    tenant_id=self.tenant_id,
                    user_id=self.user_id,
                    execution_id=value.execution_id,
                    problem_id=value.problem_id,
                    digest=value.problem_digest,
                    record=value.model_dump(mode="json"),
                )
            )

    def get(self, key: UUID) -> Execution | None:
        with self.db.session() as session:
            row = session.get(ExecutionRow, (self.tenant_id, self.user_id, key))
            return Execution.model_validate_json(json.dumps(row.record)) if row else None
