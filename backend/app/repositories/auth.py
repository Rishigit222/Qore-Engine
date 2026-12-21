"""All identity lookups use the tenant as part of the key."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select

from app.database.connection import Database
from app.models.auth import Account, LoginSession


class Accounts:
    def __init__(self, database: Database) -> None:
        self.db = database

    def add(self, account: Account) -> None:
        with self.db.session() as db, db.begin():
            db.add(account)

    def find(self, tenant: UUID, name: str) -> Account | None:
        with self.db.session() as db:
            return db.scalar(
                select(Account).where(Account.tenant_id == tenant, Account.username == name)
            )

    def issue(self, session: LoginSession, now: datetime) -> None:
        with self.db.session() as db, db.begin():
            db.execute(
                delete(LoginSession).where(
                    LoginSession.tenant_id == session.tenant_id,
                    LoginSession.user_id == session.user_id,
                    LoginSession.expires_at <= now,
                )
            )
            db.add(session)

    def resolve(self, tenant: UUID, digest: str, now: datetime) -> tuple[Account, datetime] | None:
        with self.db.session() as db:
            row = db.execute(
                select(Account, LoginSession.expires_at)
                .join(LoginSession)
                .where(
                    Account.tenant_id == tenant,
                    LoginSession.tenant_id == tenant,
                    Account.active.is_(True),
                    LoginSession.digest == digest,
                    LoginSession.expires_at > now,
                )
            ).one_or_none()
            return (row[0], row[1]) if row else None

    def revoke(self, tenant: UUID, digest: str) -> None:
        with self.db.session() as db, db.begin():
            db.execute(
                delete(LoginSession).where(
                    LoginSession.tenant_id == tenant, LoginSession.digest == digest
                )
            )
