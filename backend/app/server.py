"""Canonical Uvicorn runner with validated environment configuration."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import uvicorn
from pydantic import ValidationError
from pydantic_settings import SettingsError

from app.config import load_settings
from app.main import create_app


class Arguments(argparse.Namespace):
    host: str
    port: int
    env_file: Path | None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="qx-serve", description="Start the QX backend.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    parser.add_argument("--env-file", type=Path, help="Explicit backend dotenv file.")
    args = Arguments()
    parser.parse_args(argv, namespace=args)
    if not 0 <= args.port <= 65535 or not args.host.strip():
        parser.error("A nonempty host and port between 0 and 65535 are required.")
    try:
        settings = load_settings(env_file=args.env_file)
    except (OSError, SettingsError, ValidationError, UnicodeError):
        print("QX backend configuration invalid. Check required QX_DB_* settings.", file=sys.stderr)
        return 2

    if settings.environment in {"staging", "production"} and not settings.tls_cert:
        print("HTTPS certificate and key required", file=sys.stderr)
        return 2
    uvicorn.run(
        create_app(settings),
        host=args.host,
        ssl_certfile=str(settings.tls_cert) if settings.tls_cert else None,
        ssl_keyfile=str(settings.tls_key) if settings.tls_key else None,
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
