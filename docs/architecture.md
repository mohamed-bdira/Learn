# Architecture

The full architecture document, with diagrams, lives here:
https://claude.ai/artifact/Jaznhpc1aSTWehLsYup3Dt

This file keeps a summary in the repository so the design survives with the code.

## Summary

- **Product:** upload documents, extract typed fields with confidence scores, review uncertain ones, search by meaning and keyword, ask questions answered with page citations.
- **Tenancy:** one shared Postgres database; every tenant-owned table has `tenant_id`, enforced by row-level security.
- **Services:** web (Next.js), API (FastAPI), worker (Python), all on Google Cloud Run, scaling to zero.
- **Background jobs:** Cloud Tasks in production, ARQ on Redis locally, behind one `JobQueue` interface.
- **Data:** Neon Postgres with pgvector, Upstash Redis, Cloudflare R2 for files.
- **AI:** an `LLMProvider` interface; Gemini free tier in production, Ollama locally, a fake in tests. Embeddings with fastembed on CPU.
- **Security:** OpenID Connect sign-in, short-lived JWTs, roles (admin, editor, viewer), audit log, secrets in Secret Manager, keyless deploys.
- **Delivery:** OpenTofu (Terraform language) for infrastructure (ADR 7); GitHub Actions for tests, scans, builds and deploys (staging on merge, production on release tag).

## Roadmap

1. Foundation: repo, local stack, CI, sign-in and roles, tenants and row-level security, infrastructure as code (OpenTofu)
2. Ingestion: uploads to storage, job queue, parsing and OCR, chunking and embeddings
3. AI features: LLM interface, field extraction, review queue, hybrid search, cited answers
4. Production: Cloud Run deploys, staging and production, tracing and alerts, budget guards
5. Hardening: isolation and load tests, audit log UI, renewal alerts, docs and demo
