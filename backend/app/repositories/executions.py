import json
from uuid import UUID

from sqlalchemy import select

from app.database.connection import Database
from app.models.execution import ExecutionRow
from app.schemas.executions import Execution
from app.schemas.quantum import QuantumExecution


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
            if row is None:
                return None
            model = QuantumExecution if "quantum" in row.record else Execution
            return model.model_validate_json(json.dumps(row.record))

    def for_evaluation(self, keys: set[UUID]) -> dict[UUID, Execution]:
        if not keys:
            return {}
        with self.db.session() as session:
            rows = session.scalars(
                select(ExecutionRow).where(
                    ExecutionRow.tenant_id == self.tenant_id,
                    ExecutionRow.user_id == self.user_id,
                    ExecutionRow.execution_id.in_(keys),
                )
            )
            return {
                row.execution_id: (
                    QuantumExecution if "quantum" in row.record else Execution
                ).model_validate_json(json.dumps(row.record))
                for row in rows
            }
