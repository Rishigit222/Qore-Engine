.PHONY: setup format lint typecheck test check build config serve

setup:
	cd backend && uv sync --locked

format:
	cd backend && uv run --locked ruff format .

lint:
	cd backend && uv run --locked ruff check .

typecheck:
	cd backend && uv run --locked mypy

test:
	cd backend && uv run --locked pytest --cov=app --cov=qx --cov-report=term-missing

check:
	cd backend && uv run --locked ruff format --check .
	cd backend && uv run --locked ruff check .
	cd backend && uv run --locked mypy
	cd backend && uv run --locked pytest --cov=app --cov=qx --cov-report=term-missing

build:
	cd backend && uv build

config:
	cd backend && uv run --locked qx-config

serve:
	cd backend && uv run --locked qx-serve
