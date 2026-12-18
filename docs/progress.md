# Progress

Where the project stands, so anyone (or any tool) can pick up where it stopped.

## Current phase: 2, Ingestion

## Phase 1: Foundation

| Step | What | Status |
| --- | --- | --- |
| 1.1 | Repo skeleton, local stack, API health checks, CI | Done |
| 1.2 | Database migrations (Alembic), tenants, users, memberships | Done |
| 1.3 | Row-level security for tenant isolation | Done |
| 1.4 | Sign-in with OpenID Connect, JWT checks, roles | Done |
| 1.5 | Next.js frontend skeleton with sign-in | Done |
| 1.6 | Infrastructure as code (OpenTofu): state, APIs, budget and budget guard | Done (applying it to Google Cloud waits for a card) |

## Phase 2: Ingestion

| Step | What | Status |
| --- | --- | --- |
| 2.1 | Uploads: documents table, file storage, workspaces on the website | Done |
| 2.2 | Background jobs: worker and job queue | In review |
| 2.3 | Reading documents: PDF text and OCR | To do |
| 2.4 | Chunks and embeddings | To do |

## Exercises

| Exercise | Status |
| --- | --- |
| 1. Add Redis to the readiness check | Done |
| 2. Add last login time to users | Done |
| 3. Break row-level security on purpose | Done |
| 4. Record when a user signs in | Done |
| 5. Helpful error messages on the website | Done |
| 6. Only free-tier regions in OpenTofu | Done |
| 7. Refuse duplicate uploads | Done |
| 8. Exponential backoff for retries | Open |

## Log

- 2026-12-14: Step 1.1 built on branch `feature/phase-1-skeleton`.
- 2026-12-14: Exercise 1 merged. Step 1.2 built on branch `feature/phase-1-database`.
- 2026-12-14: Step 1.2 and exercise 2 merged. Step 1.3 built on branch `feature/row-level-security`.
- 2026-12-15: Exercise 3 merged. Step 1.4 built on branch `feature/sign-in-and-roles`.
- 2026-12-15: Step 1.4 and exercise 4 merged. Step 1.5 built on branch `feature/frontend-sign-in`.
- 2026-12-15: Step 1.5 and exercise 5 merged. Step 1.6 built on branch `feature/terraform-foundation`.
- 2026-12-15: Step 1.6 and exercise 6 merged (Google Cloud setup postponed: no card yet). Step 2.1 built on branch `feature/document-uploads`.
- 2026-12-15: Step 2.1 and exercise 7 merged.
- 2026-12-18: Step 2.2 built on branch `feature/background-jobs`.
