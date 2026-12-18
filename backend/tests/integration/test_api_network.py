"""Actual localhost HTTP requests against a spawned Uvicorn process."""

import json
import re
import subprocess
import sys
import time
from pathlib import Path
from uuid import UUID

import httpx2


def test_live_http_gateway(tmp_path: Path) -> None:
    log_path = tmp_path / "server.log"
    # Port 0 lets the OS reserve a free port without a check/bind race.
    with log_path.open("w", encoding="utf-8") as log_file:
        process = subprocess.Popen(
            [sys.executable, "-m", "qx.api.server", "--port", "0"],
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 15
            base_url: str | None = None
            while time.monotonic() < deadline:
                text = log_path.read_text(encoding="utf-8")
                match = re.search(r"Uvicorn running on (http://127\.0\.0\.1:\d+)", text)
                if match:
                    base_url = match.group(1)
                    break
                assert process.poll() is None, text
                time.sleep(0.05)
            assert base_url is not None, log_path.read_text(encoding="utf-8")
            with httpx2.Client(base_url=base_url, timeout=3, trust_env=False) as client:
                live = client.get("/api/v1/health/live")
                ready = client.get("/api/v1/health/ready")
                missing = client.get("/not-found?secret=private-query")
                assert live.status_code == 200
                assert ready.status_code == 200
                assert missing.status_code == 404
                assert UUID(ready.headers["X-Request-ID"]).version == 4
                assert missing.json()["request_id"] == missing.headers["X-Request-ID"]
                assert ready.json()["status"] == "ready"
                assert "server" not in ready.headers
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)

    text = log_path.read_text(encoding="utf-8")
    assert "private-query" not in text
    json_entries = [json.loads(line) for line in text.splitlines() if line.startswith("{")]
    assert len(json_entries) == 3
    assert {item["status_code"] for item in json_entries} == {200, 404}
