# 3. Shared tables with tenant_id, UUID keys, Alembic migrations

Date: 2026-12-14
Status: Accepted

## Context

Several organizations (tenants) use the product, and their data must never mix. The database schema will change many times, including after real data exists. Ids appear in URLs.

## Decision

- **Tenancy:** all tenants share the same tables. Every tenant-owned table has a `tenant_id` column. Step 1.3 adds Postgres row-level security so the database itself enforces the separation.
- **Users and tenants:** a user can belong to several tenants through `memberships`, with one role (admin, editor, viewer) per tenant.
- **Primary keys:** random UUIDs (version 4), not sequential integers.
- **Rules in the database:** uniqueness, formats and foreign keys are database constraints with predictable names, not only application checks.
- **Migrations:** Alembic, one reviewed migration per schema change, each with a working `downgrade()`. Merged migrations are never edited. CI rebuilds a test database from the migrations on every run and fails if models and migrations differ.

## Consequences

- One database to run, back up and migrate, which fits a free tier; a database per tenant would not.
- A missing `tenant_id` filter could leak data between tenants. Row-level security (step 1.3) is the safeguard.
- UUIDs are larger than integers and make indexes slightly bigger; acceptable at this scale.
- Every schema change needs a migration in the same pull request, enforced by the drift test.
