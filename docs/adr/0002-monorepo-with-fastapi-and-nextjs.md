# 2. Monorepo with a FastAPI backend and a Next.js frontend

Date: 2026-12-14
Status: Accepted

## Context

The system has a web frontend, an API and a background worker, plus infrastructure code. Document parsing, OCR and AI libraries are strongest in Python. The frontend needs server rendering and strong typing.

## Decision

- One repository holds everything: `backend/` (API and worker share one Python codebase), `frontend/`, `infra/`, `docs/`.
- Backend: Python 3.12, FastAPI, Pydantic, SQLAlchemy 2 (async), managed with uv.
- Frontend: Next.js with TypeScript.
- Local development runs on Docker Compose.

## Consequences

- One pull request can change the API, the frontend and the infrastructure together, and CI tests them together.
- Two languages to learn and maintain; the API's OpenAPI schema will generate the frontend's types to keep them in step.
- CI must run only the jobs a change affects as the repo grows.
