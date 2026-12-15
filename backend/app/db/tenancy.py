"""Act on behalf of one tenant, with the database enforcing it.

Every query the API runs for a request goes through tenant_scope(): it switches
the transaction to the restricted role app_user and records the tenant id.
Postgres row-level security (migration 0003) then hides every other tenant's
rows, even from a query that forgets to filter by tenant.
"""

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

APP_ROLE = "app_user"


async def set_tenant(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    """Make the rest of the current transaction act for tenant_id only.

    LOCAL / is_local=true: both settings end with the transaction, so a pooled
    connection never carries one request's tenant into the next request.
    """
    await session.execute(text(f"SET LOCAL ROLE {APP_ROLE}"))
    await session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(tenant_id)},
    )


async def act_as_user(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Make the rest of the current transaction read only what user_id may see
    across tenants: their own memberships and those tenants (migration 0005).

    Used by GET /api/me only. No tenant is set, so every tenant table's
    tenant_isolation policy still shows nothing.
    """
    await session.execute(text(f"SET LOCAL ROLE {APP_ROLE}"))
    await session.execute(
        text("SELECT set_config('app.user_id', :user_id, true)"),
        {"user_id": str(user_id)},
    )
