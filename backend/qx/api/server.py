"""Run the gateway using Uvicorn with validated QX configuration."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import uvicorn
from pydantic import ValidationError
from pydantic_settings import SettingsError

from qx.api.app import create_app
from qx.config import load_settings


class _ServerArguments(argparse.Namespace):
    host: str
    port: int
    env_file: Path | None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="qx-serve", description="Start the QX API gateway.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: loopback).")
    parser.add_argument("--port", type=int, default=8000, help="TCP port (0 chooses a free port).")
    parser.add_argument("--env-file", type=Path, help="Explicit local QX dotenv file.")
    args = _ServerArguments()
    parser.parse_args(argv, namespace=args)
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    if not args.host.strip():
        parser.error("host must not be empty")

    try:
        settings = load_settings(env_file=args.env_file)
    except (OSError, SettingsError, ValidationError, UnicodeError):
        print("QX configuration invalid. Run qx-config to check settings.", file=sys.stderr)
        return 2

    # Do not trust forwarded headers or use Uvicorn's raw URL access logs.
    # WebSockets are not supported by this gateway phase.
    uvicorn.run(
        create_app(settings),
        host=args.host,
        port=args.port,
        lifespan="on",
        ws="none",
        log_level=settings.log_level.lower(),
        access_log=False,
        proxy_headers=False,
        server_header=False,
        timeout_keep_alive=5,
        timeout_graceful_shutdown=10,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
