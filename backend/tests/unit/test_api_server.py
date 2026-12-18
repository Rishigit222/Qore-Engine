from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI

from qx.api.server import main


def test_invalid_configuration_rejected_before_server_starts(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("QX_LOG_LEVEL", "invalid-private-value")
    assert main([]) == 2
    output = capsys.readouterr()
    assert "configuration invalid" in output.err
    assert "invalid-private-value" not in output.err


@pytest.mark.parametrize("args", [["--port", "-1"], ["--port", "65536"], ["--host", ""]])
def test_invalid_bind_arguments(args: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == 2


def test_server_passes_safe_uvicorn_options(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Test double for the local runner only. The real server is exercised in
    # tests/integration/test_api_network.py.
    options: dict[str, object] = {}

    def capture_run(app: FastAPI, **kwargs: object) -> None:
        assert isinstance(app, FastAPI)
        options.update(kwargs)

    monkeypatch.setattr(uvicorn, "run", capture_run)
    dotenv = tmp_path / ".env"
    dotenv.write_text("QX_LOG_LEVEL=WARNING\n", encoding="utf-8")
    assert main(["--env-file", str(dotenv), "--port", "8081"]) == 0
    assert options == {
        "host": "127.0.0.1",
        "port": 8081,
        "lifespan": "on",
        "ws": "none",
        "log_level": "warning",
        "access_log": False,
        "proxy_headers": False,
        "server_header": False,
        "timeout_keep_alive": 5,
        "timeout_graceful_shutdown": 10,
    }
