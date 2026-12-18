"""Test isolation for process-level QX settings."""

import os

import pytest


@pytest.fixture(autouse=True)
def isolate_qx_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent a developer's QX variables from changing test outcomes."""
    for key in os.environ:
        if key.upper().startswith("QX_"):
            monkeypatch.delenv(key, raising=False)
