.PHONY: install lint format test test-integration run worker worker-once infra-up infra-down migrate

install:
	uv sync

lint:
	uv run ruff check .
	uv run mypy src

format:
	uv run ruff format .
	uv run ruff check --fix .

test:
	uv run pytest

test-integration:
	KC_RUN_INTEGRATION=1 uv run pytest -m integration

run:
	uv run uvicorn knowledge_core.main:app --reload --host 127.0.0.1 --port 8100

worker:
	uv run knowledge-worker

worker-once:
	uv run knowledge-worker --once

infra-up:
	docker compose up -d postgres qdrant

infra-down:
	docker compose down

migrate:
	uv run alembic upgrade head
