import json
import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import pytest


def test_module_entrypoint_reads_process_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QX_ENVIRONMENT", "staging")
    monkeypatch.setenv("QX_LOG_LEVEL", "CRITICAL")
    result = subprocess.run(
        [sys.executable, "-m", "qx"],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "environment": "staging",
        "log_level": "CRITICAL",
        "status": "configuration_valid",
        "version": version("qx-backend"),
    }


def test_module_entrypoint_fails_on_invalid_settings() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "qx"],
        env={**os.environ, "QX_ENVIRONMENT": "unsupported_environment"},
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert "unsupported_environment" not in result.stderr


def test_module_entrypoint_with_explicit_dotenv(tmp_path: Path) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text("QX_ENVIRONMENT=test\nQX_LOG_LEVEL=DEBUG\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "qx", "--env-file", str(dotenv)],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["environment"] == "test"
    assert json.loads(result.stdout)["log_level"] == "DEBUG"


def test_version_flag() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "qx", "--version"],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    assert result.stdout.strip() == version("qx-backend")
