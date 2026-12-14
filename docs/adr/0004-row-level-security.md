# 4. Enforce tenant isolation with Postgres row-level security

Date: 2026-12-14
Status: Accepted

## Context

All tenants share the same tables (ADR 3). A single query missing its `tenant_id` filter would expose one customer's data to another, the most damaging bug a multi-tenant product can have. Code review alone cannot reliably catch every such query.

## Decision

- Tenant-owned tables have row-level security enabled and forced, with a `tenant_isolation` policy comparing `tenant_id` to the transaction setting `app.tenant_id`.
- The API runs its queries as the role `app_user`, switched to per transaction with `SET LOCAL ROLE`, after setting the tenant with `set_config('app.tenant_id', ..., true)` (see `app/db/tenancy.py`). Both settings end with the transaction.
- An unset tenant matches no rows: the system fails closed.
- Policies use `USING` (read, update, delete) and `WITH CHECK` (insert, update) so rows can neither be seen in nor written to another tenant.
- `users` has no tenant policy: people belong to several tenants. Access to users is enforced in the API.
- Every new tenant-owned table must get a policy in the same migration that creates it, and isolation tests.

## Consequences

- A forgotten filter in application code can no longer leak data between tenants; dedicated tests prove it, and they fail if the protection is removed.
- Superusers and roles with `BYPASSRLS` ignore policies. In production the API must connect as an ordinary login role that is a member of `app_user` (Phase 4, Terraform), never as a superuser. Locally the API's connection is a superuser, so the protection depends on `set_tenant()` switching role.
- Policies add a condition to every query; with `tenant_id` leading the indexes, the cost is negligible.
- Background jobs must also call `set_tenant()` for the tenant whose document they process.
