# 9. Background jobs: a JobQueue interface, arq on Redis locally, queued after commit

Date: 2026-12-18
Status: Accepted

## Context

Uploaded documents need slow work (text extraction, OCR, embeddings) that must not run inside the upload request: requests would be slow, time out, and lose the work on a crash. The architecture names Cloud Tasks for production and ARQ on Redis locally, behind one interface. There is no cloud account yet.

## Decision

- A `JobQueue` protocol with one method, `enqueue(function, **arguments)`. `ArqJobQueue` puts jobs in Redis for an arq worker (arq 0.28). A Cloud Tasks implementation can be added in Phase 4 without changing the endpoints.
- The worker is a separate process (`make worker`, or the `worker` service in Docker Compose) built from the API's image, with at most 4 jobs at a time and a 5 minute timeout per job.
- Jobs are queued only after the request's transaction commits, through `after_commit()` callbacks that `get_session` runs after a successful commit. A failure to queue is logged, not raised: the upload is already saved.
- Jobs carry ids only (tenant and document), never file contents. The worker calls `set_tenant()` before reading, so row-level security applies to jobs as to requests.
- `process_document` is idempotent (ready or missing documents are skipped) because a job can run more than once.
- Temporary failures (`OSError`, such as storage timeouts) are retried with exponential backoff (10 s doubling, at most 300 s), up to 4 attempts; permanent failures (missing or damaged file) mark the document failed at once with a message for people.
- Each status change is its own short transaction; no transaction is held during slow work.
- Editors can queue a failed document, or one waiting for more than 2 minutes, again (`POST .../documents/{id}/process`). The website polls every 2 seconds while documents are pending.

## Consequences

- If Redis is down at the moment of an upload, the job is lost and the document waits until someone presses "Try again". An automatic sweeper would need to read documents across tenants, which needs a dedicated database role and policy; it is left for later, with the cleanup of orphaned files (ADR 8).
- The same weakness exists for any queue outside the database. Keeping jobs in Postgres (a transactional outbox) would remove it, at the cost of polling the database; we keep it in mind if lost jobs become a real problem.
- Polling every 2 seconds is simple and fine for a few people; server-sent events or websockets can replace it if many people watch at once.
- Cloud Run scales to zero, so in production the worker will be triggered by Cloud Tasks over HTTP rather than polling Redis (Phase 4).
