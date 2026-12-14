# Learn: Document Intelligence System

A multi-tenant SaaS that turns business documents (contracts, invoices, reports) into structured, searchable data and answers questions about them with cited sources.

It is a learning project built to the standard of a real product, running entirely on free tiers.

## Status

Phase 1 (foundation) in progress. See [docs/progress.md](docs/progress.md).

## Quick start

You need [Docker](https://docs.docker.com/get-docker/), [uv](https://docs.astral.sh/uv/) and `make`.

```bash
make up          # start Postgres, Redis and the API in Docker
make migrate     # create the database tables
curl localhost:8000/readyz
make test        # run the backend tests (needs `make up` first)
make help        # list every command
```

The API's interactive docs are at http://localhost:8000/docs.

## Repository layout

| Path | What lives there |
| --- | --- |
| `backend/` | FastAPI service: `app/` code, `migrations/` database changes, `tests/` tests |
| `docs/architecture.md` | System design summary |
| `docs/adr/` | Architecture decision records |
| `docs/learning/` | Learning guide and journal per phase, with exercises |
| `docs/progress.md` | Where the project stands and what is next |
| `.github/workflows/` | CI: lint, type check, tests, image build |

## Tech stack

FastAPI, PostgreSQL with pgvector, Redis, Next.js (coming in Phase 1), Google Cloud Run, Terraform, GitHub Actions. AI: Gemini free tier and Ollama behind a provider interface. Full reasoning in [docs/architecture.md](docs/architecture.md).
