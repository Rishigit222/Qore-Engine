"""Password verification and opaque, server-revocable login sessions."""

import re
import secrets
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from threading import BoundedSemaphore
from typing import cast
from uuid import UUID, uuid4

from pwdlib import PasswordHash

from app.models.auth import Account, LoginSession
from app.repositories.auth import Accounts
from app.repositories.security import Controls
from app.schemas.auth import Identity, Login, Role

LIFETIME = timedelta(hours=8)
passwords = PasswordHash.recommended()
# Bound concurrent Argon2 memory consumption per process.
slots = BoundedSemaphore(2)


class Denied(Exception):
    """Do not disclose whether the account exists."""


class Busy(Exception):
    """Password hashing capacity is exhausted."""


def provision(repo: Accounts, login: Login, role: Role = "viewer") -> UUID:
    user_id = uuid4()
    repo.add(
        Account(
            user_id=user_id,
            tenant_id=login.tenant_id,
            username=login.username,
            active=True,
            role=role,
            password_hash=passwords.hash(login.password.get_secret_value()),
        )
    )
    return user_id


def digest(cookie: str) -> str:
    return sha256(cookie.encode()).hexdigest()


def identity(account: Account, cookie: str, expires: datetime) -> Identity:
    return Identity(
        tenant_id=account.tenant_id,
        user_id=account.user_id,
        username=account.username,
        role=cast(Role, account.role),
        expires_at=expires,
        csrf_token=sha256(b"qx-csrf:" + cookie.encode()).hexdigest(),
    )


class Auth:
    def __init__(self, repo: Accounts, pin: UUID | None, controls: Controls) -> None:
        self.controls = controls
        self.repo = repo
        self.pin = pin
        self.dummy = passwords.hash(secrets.token_urlsafe(32))

    def login(self, body: Login) -> tuple[Identity, str]:
        if self.pin is not None and body.tenant_id != self.pin:
            raise Denied
        self.controls.login(body.tenant_id, body.username)
        account = self.repo.find(body.tenant_id, body.username)
        if not slots.acquire(blocking=False):
            raise Busy
        try:
            valid = passwords.verify(
                body.password.get_secret_value(), account.password_hash if account else self.dummy
            )
        finally:
            slots.release()
        if not valid or not account or not account.active:
            self.repo.denied(body.tenant_id, account.user_id if account else None)
            raise Denied
        cookie = f"{account.tenant_id.hex}.{secrets.token_urlsafe(32)}"
        now = datetime.now(UTC)
        expires = now + LIFETIME
        self.repo.issue(
            LoginSession(
                tenant_id=account.tenant_id,
                user_id=account.user_id,
                digest=digest(cookie),
                expires_at=expires,
            ),
            now,
        )
        return identity(account, cookie, expires), cookie

    def authenticate(self, cookie: str | None) -> Identity:
        if not cookie or not re.fullmatch(r"[0-9a-f]{32}\.[A-Za-z0-9_-]{43}", cookie):
            raise Denied
        tenant = UUID(hex=cookie[:32])
        if self.pin is not None and tenant != self.pin:
            raise Denied
        row = self.repo.resolve(tenant, digest(cookie), datetime.now(UTC))
        if row is None:
            raise Denied
        return identity(row[0], cookie, row[1])

    def logout(self, user: Identity, cookie: str) -> None:
        self.repo.revoke(user.tenant_id, digest(cookie), user.user_id)
