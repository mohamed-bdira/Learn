# Learn: Document Intelligence System

A multi-tenant SaaS that turns business documents (contracts, invoices, reports) into structured, searchable data and answers questions about them with cited sources.

It is a learning project built to the standard of a real product, running entirely on free tiers.

## Status

Phase 1 (foundation) done; Phase 2 (ingestion) in progress. See [docs/progress.md](docs/progress.md).

## Quick start

You need [Docker](https://docs.docker.com/get-docker/), [uv](https://docs.astral.sh/uv/), [Node.js 24](https://nodejs.org/) and `make`.

```bash
make up          # start Postgres, Redis and the API in Docker
make migrate     # create the database tables
curl localhost:8000/readyz
make test        # run the backend tests (needs `make up` first)
make help        # list every command
```

The API's interactive docs are at http://localhost:8000/docs.

The website: `make web-install` once, fill in `frontend/.env.local` from `frontend/.env.example` (a Google sign-in client: see `docs/learning/phase-1.md`, step 1.5), then `make web` and open http://localhost:3000.

## Repository layout

| Path | What lives there |
| --- | --- |
| `backend/` | FastAPI service: `app/` code, `migrations/` database changes, `tests/` tests |
| `frontend/` | Next.js website: `src/app/` pages and routes, `src/lib/` sign-in, API calls |
| `infra/` | OpenTofu (Terraform language) for Google Cloud: `bootstrap/` state bucket, `foundation/` APIs and cost protection |
| `docs/architecture.md` | System design summary |
| `docs/adr/` | Architecture decision records |
| `docs/learning/` | Learning guide and journal per phase, with exercises |
| `docs/progress.md` | Where the project stands and what is next |
| `.github/workflows/` | CI: lint, type check, tests and build for backend and frontend, OpenTofu checks, image build |

## Tech stack

FastAPI, PostgreSQL with pgvector, Redis, Next.js, Google Cloud Run, OpenTofu, GitHub Actions. AI: Gemini free tier and Ollama behind a provider interface. Full reasoning in [docs/architecture.md](docs/architecture.md).
