"""Configuration diagnostics for developers and the Phase 0 container."""

import argparse
import json
import sys
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path

from pydantic import ValidationError
from pydantic_settings import SettingsError

from qx.config import load_settings


class _Arguments(argparse.Namespace):
    env_file: Path | None


def main(argv: Sequence[str] | None = None) -> int:
    """Validate local configuration; never start application services."""
    parser = argparse.ArgumentParser(
        prog="qx-config",
        description="Validate QX Phase 0 configuration (no server or solver is started).",
    )
    parser.add_argument("--env-file", type=Path, help="Explicit path to a local QX dotenv file.")
    installed_version = version("qx-backend")
    parser.add_argument("--version", action="version", version=installed_version)
    args = _Arguments()
    parser.parse_args(argv, namespace=args)

    try:
        settings = load_settings(env_file=args.env_file)
    except (OSError, SettingsError, ValidationError, UnicodeError):
        # Do not print raw validation errors or settings inputs: future fields
        # may contain secrets, and validation failures must not disclose them.
        print(
            "QX configuration invalid. Check QX_ENVIRONMENT, QX_LOG_LEVEL, "
            "and the explicit dotenv file (if provided).",
            file=sys.stderr,
        )
        return 2

    # An explicit allowlist avoids accidentally printing future secret fields.
    print(
        json.dumps(
            {
                "status": "configuration_valid",
                "version": installed_version,
                "environment": settings.environment,
                "log_level": settings.log_level,
            },
            sort_keys=True,
        )
    )
    return 0
