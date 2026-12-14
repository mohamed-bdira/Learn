"""Row-level security: each tenant sees only its own rows

Revision ID: 0003
Revises: 97915087c6d9
Create Date: 2026-12-14

How it works, in short:
- The API runs its queries as the role app_user, never as the table owner.
- Before each request's queries, the API says which tenant it is acting for:
      SET LOCAL ROLE app_user;
      SELECT set_config('app.tenant_id', '<tenant id>', true);
- Postgres then adds "AND tenant_id = <that tenant>" to every query on these
  tables by itself. A query that forgets the filter still cannot see, change
  or create another tenant's rows.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "97915087c6d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The tenant the current transaction acts for, or NULL when none was set.
# NULLIF turns an empty setting into NULL, and "tenant_id = NULL" is never true,
# so forgetting to set a tenant shows nothing instead of everything.
CURRENT_TENANT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"

TABLES = ["tenants", "users", "memberships"]


def upgrade() -> None:
    # A role for the application. NOLOGIN: nobody can sign in as it directly;
    # the API's connection switches to it with SET ROLE.
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_user') THEN
                CREATE ROLE app_user NOLOGIN;
            END IF;
        END
        $$;
        """
    )
    for table in TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user")

    # tenants: a tenant sees only its own row.
    op.execute("ALTER TABLE tenants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenants FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON tenants TO app_user USING (id = {CURRENT_TENANT})"
    )

    # memberships: a tenant sees and writes only its own memberships.
    # USING filters what can be read, updated and deleted; WITH CHECK refuses
    # inserting or moving a row into another tenant.
    op.execute("ALTER TABLE memberships ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE memberships FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON memberships TO app_user "
        f"USING (tenant_id = {CURRENT_TENANT}) "
        f"WITH CHECK (tenant_id = {CURRENT_TENANT})"
    )

    # users is not tenant-owned: one person can belong to several tenants, so it
    # has no tenant_id. Access to users is checked in the API (step 1.4).


def downgrade() -> None:
    for table in ["memberships", "tenants"]:
        op.execute(f"DROP POLICY tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    for table in TABLES:
        op.execute(f"REVOKE ALL ON {table} FROM app_user")
    # The app_user role is shared by every database on the server (the test
    # database too), so it is kept; dropping it here would fail while another
    # database still grants it anything.
