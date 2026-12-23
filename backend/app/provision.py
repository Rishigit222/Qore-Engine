"""Operator-only account provisioning. Never receive a password via argv."""

import argparse
from getpass import getpass
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.config import load_settings
from app.database.connection import Database
from app.repositories.auth import Accounts
from app.schemas.auth import Login
from app.services.auth import provision


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant-id", required=True, type=UUID)
    parser.add_argument("--username", required=True)
    parser.add_argument("--role", choices=["admin", "viewer", "operator"], default="viewer")
    args = parser.parse_args()
    settings = load_settings()
    if settings.tenant_id is not None and settings.tenant_id != args.tenant_id:
        parser.error("Tenant does not match deployment scope")
    password = getpass("Password (15-256 characters): ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match")
    db = Database(settings)
    try:
        body = Login.model_validate(
            {"username": args.username, "tenant_id": args.tenant_id, "password": password}
        )
        print(provision(Accounts(db), body, args.role))
    except ValidationError:
        parser.error("Invalid username or password length")
    except IntegrityError:
        parser.error("Account already exists")
    finally:
        db.dispose()


if __name__ == "__main__":
    main()
