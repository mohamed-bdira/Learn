# Common tasks. Run `make help` to list them.
.PHONY: help up down logs api worker web web-install test exercises lint format typecheck check check-backend check-web check-infra infra-bootstrap infra-init infra-plan infra-apply infra-test migrate migration downgrade db-shell token workspace

# Local defaults, matching docker-compose.yml. Variables already set in your shell win.
DATABASE_URL ?= postgresql://learn:learn@localhost:5432/learn
REDIS_URL ?= redis://localhost:6379/0
export DATABASE_URL REDIS_URL

help:  ## Show this list
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

up:  ## Start the local stack (Postgres, Redis, API, worker) in Docker
	docker compose up -d --build

down:  ## Stop the local stack (data is kept)
	docker compose down

logs:  ## Follow the API's and the worker's logs
	docker compose logs -f api worker

api:  ## Run the API on your machine with auto-reload (needs `make up` for Postgres and Redis)
	cd backend && uv run uvicorn --factory app.main:create_app --reload

worker:  ## Run the background worker on your machine (step 2.2; needs `make up` for Postgres and Redis)
	cd backend && uv run arq app.worker.WorkerSettings

web-install:  ## Install the frontend's packages (after cloning, or when package-lock.json changes)
	cd frontend && npm ci

web:  ## Run the frontend on your machine with auto-reload, at http://localhost:3000
	cd frontend && npm run dev

test:  ## Run the backend tests
	cd backend && uv run pytest

exercises:  ## Run the learning exercises' tests (backend, frontend, infra)
	cd backend && uv run pytest --run-exercises tests/exercises
	cd frontend && npm run exercises
	cd infra/foundation && tofu init -backend=false -input=false >/dev/null && tofu test -test-directory=exercises

migrate:  ## Apply all database migrations to your local database
	cd backend && uv run alembic upgrade head

migration:  ## Create a migration from model changes: make migration name="add last login"
	@test -n "$(name)" || (echo 'Usage: make migration name="describe the change"' && exit 1)
	cd backend && uv run alembic revision --autogenerate -m "$(name)"

downgrade:  ## Undo the most recent migration on your local database
	cd backend && uv run alembic downgrade -1

token:  ## Print a test sign-in token and what is inside it (step 1.4)
	@cd backend && uv run python -m tests.tokens

workspace:  ## Create a workspace and make someone its admin: make workspace name="Acme" email=you@example.com
	@test -n "$(name)" -a -n "$(email)" || (echo 'Usage: make workspace name="Acme Ltd" email=you@example.com' && exit 1)
	cd backend && uv run python -m app.scripts.create_workspace --name "$(name)" --email "$(email)"

db-shell:  ## Open a SQL prompt on your local database (\q to quit)
	docker compose exec postgres psql -U learn -d learn

lint:  ## Check code style and common bugs
	cd backend && uv run ruff check . && uv run ruff format --check .

format:  ## Fix formatting and import order
	cd backend && uv run ruff format . && uv run ruff check --fix .

typecheck:  ## Check types
	cd backend && uv run mypy app tests

check-backend: lint typecheck test  ## The backend's checks

check-web:  ## The frontend's checks: lint, types, tests, build
	cd frontend && npm run lint && npm run typecheck && npm test && npm run build

check-infra: infra-test  ## The infrastructure's checks

check: check-backend check-web check-infra  ## Everything CI runs

# Infrastructure with OpenTofu (step 1.6). Settings come from infra/terraform.tfvars.
TFVARS := $(CURDIR)/infra/terraform.tfvars

infra-bootstrap:  ## Once: create the bucket that stores OpenTofu's state
	@test -f $(TFVARS) || (echo "Create infra/terraform.tfvars first: see infra/terraform.tfvars.example" && exit 1)
	cd infra/bootstrap && tofu init -input=false && tofu apply -var-file=$(TFVARS)

infra-init:  ## Connect infra/foundation to the state bucket (after infra-bootstrap)
	cd infra/foundation && tofu init -input=false -reconfigure \
		-backend-config=bucket=$$(tofu -chdir=../bootstrap output -raw state_bucket)

infra-plan:  ## Show what OpenTofu would change in Google Cloud, without changing anything
	cd infra/foundation && tofu plan -var-file=$(TFVARS)

infra-apply:  ## Make the changes (shows the plan and asks for "yes" first)
	cd infra/foundation && tofu apply -var-file=$(TFVARS)

infra-test:  ## Check the infrastructure code without touching Google Cloud
	tofu fmt -check -recursive infra
	cd infra/bootstrap && tofu init -backend=false -input=false >/dev/null && tofu validate
	cd infra/foundation && tofu init -backend=false -input=false >/dev/null && tofu validate && tofu test
	cd infra/functions/budget_guard && uv run --no-project --with pytest pytest -q -p no:cacheprovider
