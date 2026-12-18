import json
from pathlib import Path

import pytest

from qx.cli import main


def test_default_diagnostic(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result["status"] == "configuration_valid"
    assert result["environment"] == "local"
    assert result["log_level"] == "INFO"
    assert set(result) == {"status", "version", "environment", "log_level"}
    assert captured.err == ""


def test_invalid_values_are_not_disclosed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    invalid_value = "sensitive-value-must-not-be-printed"
    monkeypatch.setenv("QX_LOG_LEVEL", invalid_value)

    assert main([]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "configuration invalid" in captured.err
    assert invalid_value not in captured.err


def test_missing_file_returns_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--env-file", str(tmp_path / "missing.env")]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "configuration invalid" in captured.err


def test_invalid_file_encoding_returns_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_bytes(b"QX_ENVIRONMENT=\xff\n")
    assert main(["--env-file", str(dotenv)]) == 2
    assert "configuration invalid" in capsys.readouterr().err
