import secrets
import sys
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app import provision
from app.config import BackendSettings
from app.repositories.auth import Accounts
from app.schemas.auth import Login
from app.services.auth import Auth, Busy, Denied, slots


def test_pinned_identity() -> None:
    repo = Mock(spec=Accounts)
    service = Auth(repo, uuid4(), Mock())
    tenant = uuid4()
    body = Login.model_validate(
        {"tenant_id": tenant, "username": "user", "password": secrets.token_urlsafe(32)}
    )
    with pytest.raises(Denied):
        service.login(body)
    for token in ("bad", f"{tenant.hex}.{secrets.token_urlsafe(32)}"):
        with pytest.raises(Denied):
            service.authenticate(token)
    repo.find.assert_not_called()
    repo.resolve.assert_not_called()


def test_hash_capacity() -> None:
    service = Auth(Mock(spec=Accounts), None, Mock())
    body = Login.model_validate(
        {"tenant_id": uuid4(), "username": "user", "password": secrets.token_urlsafe(32)}
    )
    with slots, slots, pytest.raises(Busy):
        service.login(body)


@pytest.mark.parametrize("length", [0, 14, 257])
def test_password_bounds(length: int) -> None:
    with pytest.raises(ValidationError):
        Login.model_validate(
            {"tenant_id": uuid4(), "username": "operator", "password": "x" * length}
        )


@pytest.mark.parametrize("case", ["pin", "mismatch", "short"])
def test_provisioning_errors(
    backend_settings: BackendSettings, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    monkeypatch.setattr(
        sys, "argv", ["provision", "--tenant-id", str(uuid4()), "--username", "tester"]
    )
    tenant = uuid4() if case == "pin" else None
    monkeypatch.setattr(
        provision,
        "load_settings",
        lambda: backend_settings.model_copy(update={"tenant_id": tenant}),
    )
    secret = secrets.token_hex(4)
    monkeypatch.setattr(
        provision, "getpass", Mock(side_effect=[secret, secret if case == "short" else ""])
    )
    with pytest.raises(SystemExit) as failure:
        provision.main()
    assert failure.value.code == 2
