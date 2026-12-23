# syntax=docker/dockerfile:1.7
# Phase 1 backend foundation, runtime-only non-root image.
FROM ghcr.io/astral-sh/uv:0.13.15 AS uv
FROM python:3.12-slim AS build

ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md MANIFEST.in alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY qx ./qx
RUN uv sync --locked --no-dev --no-editable

FROM python:3.12-slim AS runtime
ADD --chmod=0444 --checksum=sha256:90a6f1a7978a1b1b096dca6c57511ca48d3b8cf052f8e704baf358f34ea2f21b https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem /etc/qx/rds.pem
RUN apt-get update && apt-get install -y --no-install-recommends openssl libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY alembic.ini ./
COPY alembic ./alembic
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
RUN mkdir /scratch && chown 10001:10001 /scratch
VOLUME ["/scratch"]
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=8s --start-period=5s --retries=3 CMD ["python", "-c", "import http.client; c = http.client.HTTPConnection('127.0.0.1', 8000, timeout=7); c.request('GET', '/ready'); raise SystemExit(0 if c.getresponse().status == 200 else 1)"]
CMD ["qx-serve", "--host", "0.0.0.0", "--port", "8000"]
