from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI

from app.config import BackendSettings
from app.server import main


def test_runner_requires_database_settings(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 2
    assert "configuration invalid" in capsys.readouterr().err


@pytest.mark.parametrize("args", [["--port", "-1"], ["--host", ""], ["--port", "65536"]])
def test_runner_rejects_invalid_bind(args: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == 2


def test_runner_passes_validated_options(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, backend_settings: BackendSettings
) -> None:
    path = tmp_path / ".env"
    assert backend_settings.db_password
    path.write_text(
        f"QX_DB_USER={backend_settings.db_user}\nQX_DB_NAME={backend_settings.db_name}\n"
        f"QX_DB_PASSWORD={backend_settings.db_password.get_secret_value()}\n",
        encoding="utf-8",
    )
    options: dict[str, object] = {}

    def capture(app: FastAPI, **kwargs: object) -> None:
        assert isinstance(app, FastAPI)
        options.update(kwargs)

    monkeypatch.setattr(uvicorn, "run", capture)
    assert main(["--env-file", str(path), "--port", "0"]) == 0
    assert options["host"] == "127.0.0.1"
    assert options["port"] == 0
    assert options["lifespan"] == "on"
    assert options["access_log"] is False
    assert options["proxy_headers"] is False
