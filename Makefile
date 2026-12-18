.PHONY: setup format lint typecheck test check build config serve

setup:
	uv sync --locked

format:
	uv run --locked ruff format .

lint:
	uv run --locked ruff check .

typecheck:
	uv run --locked mypy

test:
	uv run --locked pytest --cov=qx --cov-report=term-missing

check:
	uv run --locked ruff format --check .
	uv run --locked ruff check .
	uv run --locked mypy
	uv run --locked pytest --cov=qx --cov-report=term-missing

build:
	uv build

config:
	uv run --locked qx-config

serve:
	uv run --locked qx-serve
