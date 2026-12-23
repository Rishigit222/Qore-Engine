from datetime import datetime
from uuid import UUID

from app.schemas.problems import IR


class Event(IR):
    event_id: UUID
    occurred_at: datetime
    user_id: UUID | None
    action: str
    outcome: str
    reference: UUID | None


class Usage(IR):
    day_utc: datetime
    requests: int
    jobs: int
    execution_seconds: float
    executions: int
    reserved_microusd: int
    daily_cap_microusd: int
