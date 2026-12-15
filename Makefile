# Common tasks. Run `make help` to list them.
.PHONY: help up down logs api test exercises lint format typecheck check migrate migration downgrade db-shell token

# Local defaults, matching docker-compose.yml. Variables already set in your shell win.
DATABASE_URL ?= postgresql://learn:learn@localhost:5432/learn
REDIS_URL ?= redis://localhost:6379/0
export DATABASE_URL REDIS_URL

help:  ## Show this list
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

up:  ## Start the local stack (Postgres, Redis, API) in Docker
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

migrate:  ## Apply all database migrations to your local database
	cd backend && uv run alembic upgrade head

migration:  ## Create a migration from model changes: make migration name="add last login"
	@test -n "$(name)" || (echo 'Usage: make migration name="describe the change"' && exit 1)
	cd backend && uv run alembic revision --autogenerate -m "$(name)"

downgrade:  ## Undo the most recent migration on your local database
	cd backend && uv run alembic downgrade -1

token:  ## Print a test sign-in token and what is inside it (step 1.4)
	@cd backend && uv run python -m tests.tokens

db-shell:  ## Open a SQL prompt on your local database (\q to quit)
	docker compose exec postgres psql -U learn -d learn

lint:  ## Check code style and common bugs
	cd backend && uv run ruff check . && uv run ruff format --check .

format:  ## Fix formatting and import order
	cd backend && uv run ruff format . && uv run ruff check --fix .

typecheck:  ## Check types
	cd backend && uv run mypy app tests

check: lint typecheck test  ## Everything CI runs
