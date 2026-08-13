.PHONY: install lint format test run infra-up infra-down migrate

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

run:
	uv run uvicorn knowledge_core.main:app --reload --host 127.0.0.1 --port 8100

infra-up:
	docker compose up -d postgres qdrant

infra-down:
	docker compose down

migrate:
	uv run alembic upgrade head

