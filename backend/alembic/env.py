"""Alembic configuration: explicit, validated settings and shared metadata."""

import sys

from pydantic import ValidationError
from pydantic_settings import SettingsError
from sqlalchemy.exc import SQLAlchemyError

from alembic import context
from app.config import load_settings
from app.database.connection import Database
from app.models import Base


def run_migrations() -> None:
    if context.is_offline_mode():
        # The dialect alone suffices to generate SQL without credentials or network I/O.
        context.configure(
            dialect_name="postgresql",
            target_metadata=Base.metadata,
            literal_binds=True,
            dialect_opts={"paramstyle": "named"},
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    try:
        settings = load_settings()
    except (ValidationError, SettingsError, OSError, UnicodeError):
        print(
            "QX migration configuration invalid. Check required QX_DB_* settings.", file=sys.stderr
        )
        raise SystemExit(2) from None

    database = Database(settings)
    try:
        with database.engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=Base.metadata,
                compare_type=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    except SQLAlchemyError:
        print("QX migration database operation failed.", file=sys.stderr)
        raise SystemExit(1) from None
    finally:
        database.dispose()


run_migrations()
