"""Alembic command-line contract independent of a running database."""

import subprocess
import sys


def test_offline_baseline_sql_without_credentials() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    assert "CREATE TABLE alembic_version" in result.stdout
    assert "0001_foundation" in result.stdout


def test_online_migration_rejects_missing_configuration() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 2
    assert "migration configuration invalid" in result.stderr
    assert "Traceback" not in result.stderr
