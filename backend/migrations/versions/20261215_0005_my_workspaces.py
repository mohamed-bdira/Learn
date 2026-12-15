"""Let a person see the workspaces they belong to

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-15

"Which workspaces am I in?" crosses tenants by nature, so the tenant policies
from migration 0003 can't answer it: they show one tenant at a time. These two
extra policies answer it, and nothing more:

- memberships: you may READ your own memberships, in any tenant.
- tenants: you may READ the tenants you have a membership in.

They apply only when the API has said who is asking:
    SELECT set_config('app.user_id', '<user id>', true);
which only GET /api/me does (backend/app/db/tenancy.py, act_as_user). Read
only: these policies are FOR SELECT, so they never let anyone write.

Postgres combines policies with OR: a row is visible if any policy allows it.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        f"CREATE POLICY own_memberships ON memberships FOR SELECT TO app_user "
        f"USING (user_id = {CURRENT_USER})"
    )
    # The subquery reads memberships as app_user too, so it sees only the rows the
    # policy above allows: your own.
    my_tenant_ids = f"SELECT tenant_id FROM memberships WHERE user_id = {CURRENT_USER}"  # noqa: S608
    op.execute(
        f"CREATE POLICY own_tenants ON tenants FOR SELECT TO app_user "
        f"USING (id IN ({my_tenant_ids}))"
    )


def downgrade() -> None:
    op.execute("DROP POLICY own_tenants ON tenants")
    op.execute("DROP POLICY own_memberships ON memberships")
