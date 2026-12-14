# Progress

Where the project stands, so anyone (or any tool) can pick up where it stopped.

## Current phase: 1, Foundation

| Step | What | Status |
| --- | --- | --- |
| 1.1 | Repo skeleton, local stack, API health checks, CI | Done |
| 1.2 | Database migrations (Alembic), tenants, users, memberships | Done |
| 1.3 | Row-level security for tenant isolation | In review |
| 1.4 | Sign-in with OpenID Connect, JWT checks, roles | Planned |
| 1.5 | Next.js frontend skeleton with sign-in | Planned |
| 1.6 | Terraform base | Planned |

## Exercises

| Exercise | Status |
| --- | --- |
| 1. Add Redis to the readiness check | Done |
| 2. Add last login time to users | Done |
| 3. Break row-level security on purpose | Open |

## Log

- 2026-12-14: Step 1.1 built on branch `feature/phase-1-skeleton`.
- 2026-12-14: Exercise 1 merged. Step 1.2 built on branch `feature/phase-1-database`.
- 2026-12-14: Step 1.2 and exercise 2 merged. Step 1.3 built on branch `feature/row-level-security`.
