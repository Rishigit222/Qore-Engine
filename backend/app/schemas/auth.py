from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr

Role = Literal["viewer", "operator", "admin"]
Username = Annotated[str, Field(strict=True, pattern=r"^[a-zA-Z0-9_.@-]{1,128}$")]


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    tenant_id: UUID
    username: Username
    password: SecretStr = Field(min_length=15, max_length=256)


class Identity(BaseModel):
    role: Role
    model_config = ConfigDict(frozen=True, extra="forbid")
    tenant_id: UUID
    user_id: UUID
    username: Username
    expires_at: datetime
    csrf_token: str
