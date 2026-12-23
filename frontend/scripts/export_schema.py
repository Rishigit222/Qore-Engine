"""Export the sibling backend schema without credentials or a database."""
import json
import secrets
import sys
from pathlib import Path

from pydantic import SecretStr

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root.parent / "backend"))

from app.config import BackendSettings
from app.main import create_app

config = BackendSettings(
    environment="test",
    db_name="qx_schema",
    db_user="qx_schema",
    db_password=SecretStr(secrets.token_urlsafe(24)),
    queue_backend="mock",
)
print(json.dumps(create_app(config).openapi(), sort_keys=True))
