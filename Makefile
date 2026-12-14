# Common tasks. Run `make help` to list them.
.PHONY: help up down logs api test exercises lint format typecheck check

help:  ## Show this list
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

up:  ## Start the local stack (Postgres, Redis, MinIO, API) in Docker
	docker compose up -d --build

down:  ## Stop the local stack (data is kept)
	docker compose down

logs:  ## Follow the API's logs
	docker compose logs -f api

api:  ## Run the API on your machine with auto-reload (needs `make up` for Postgres and Redis)
	cd backend && uv run uvicorn --factory app.main:create_app --reload

test:  ## Run the backend tests
	cd backend && uv run pytest

exercises:  ## Run the learning exercises' tests
	cd backend && uv run pytest --run-exercises tests/exercises

lint:  ## Check code style and common bugs
	cd backend && uv run ruff check . && uv run ruff format --check .

format:  ## Fix formatting and import order
	cd backend && uv run ruff format . && uv run ruff check --fix .

typecheck:  ## Check types
	cd backend && uv run mypy app tests

check: lint typecheck test  ## Everything CI runs
