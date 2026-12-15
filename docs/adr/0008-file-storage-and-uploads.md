# 8. Uploaded files live in file storage behind an interface; rows describe them

Date: 2026-12-15
Status: Accepted

## Context

Phase 2 starts with uploads: contracts and invoices, mostly PDFs and scans, up to tens of megabytes. They must stay inside their tenant, survive restarts, and later be read by background workers. Uploaded names and types are chosen by the sender and can't be trusted. There is no cloud account yet (no card), so everything must work locally, and the production choice (Cloudflare R2, Google Cloud Storage or another S3-compatible store) is still open.

## Decision

- A `documents` table holds one row per file: tenant, uploader, cleaned filename, detected content type, size, SHA-256, `storage_key`, and a status (`uploaded`, `processing`, `ready`, `failed`). It has the same row-level security as the other tenant tables (migration 0004).
- The bytes live in file storage behind a `FileStore` protocol (`put`, `get`, `delete`). Locally and in tests it is `LocalFileStore`, a folder (`STORAGE_DIR`, by default `backend/data/files`, or a Docker volume). An object storage implementation is added in Phase 4. The unused MinIO service is removed from Docker Compose: its image is no longer published on Docker Hub, and a folder needs no extra container.
- Storage keys are built from ids only (`tenants/<tenant id>/documents/<document id>`) and validated against a strict pattern; the uploaded filename is never part of a path.
- The content type is detected from the file's first bytes. Only PDF, PNG, JPEG and TIFF are accepted (415 otherwise). Files over `MAX_UPLOAD_BYTES` (20 MB) get 413; empty files get 400.
- A unique constraint on (`tenant_id`, `sha256`) refuses the same file twice in a tenant; the API checks first, to answer 409 with the existing document's id.
- The row is flushed before the bytes are written, inside the request's transaction, so a storage failure rolls the row back.
- Downloads are sent with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`, so a file is never shown as a page of our site.
- `GET /api/me` lists the person's workspaces. Two read-only policies (migration 0005) allow reading one's own memberships and their tenants, only when the API sets `app.user_id`.
- The website uploads through a Next.js route handler that checks the `Origin` header and forwards the file to the API; the browser never calls the API.

## Consequences

- Swapping local storage for object storage changes one class and the settings, not the endpoints.
- A crash between writing the bytes and committing the row can leave an orphaned file. It is harmless (nothing points to it) and will be cleaned by a background job once jobs exist (step 2.2).
- The web server (Starlette) receives the whole request before our size check runs, so the hard limit on request size must also be set where requests enter (Cloud Run's request limit, or a proxy) in Phase 4.
- Files are held in memory during an upload (at most 20 MB). Streaming straight to object storage can come with Phase 4 if larger files are needed.
- Duplicate detection is exact (byte for byte): a re-scanned copy of the same paper is a different file.
