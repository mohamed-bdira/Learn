"""Tenant isolation: the database itself keeps tenants apart.

Each test creates two tenants, Acme and Globex, as the table owner (like an
administrator would), then switches to acting for Acme only, as the API will.
Every query below is written WITHOUT a tenant filter on purpose: it simulates
a bug in our code. Row-level security must still keep Globex's data out.
"""

import uuid
from dataclasses import dataclass

import pytest
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.tenancy import set_tenant
from app.models import Membership, Role, Tenant
from tests.factories import make_membership, make_tenant, make_user


@dataclass
class TwoTenants:
    acme: Tenant
    globex: Tenant


@pytest.fixture
async def two_tenants(db_session: AsyncSession) -> TwoTenants:
    acme, globex = make_tenant(slug="acme"), make_tenant(slug="globex", name="Globex")
    ana, bob = make_user(), make_user()
    db_session.add_all([acme, globex, ana, bob])
    await db_session.flush()
    db_session.add_all(
        [
            make_membership(acme, ana, Role.ADMIN),
            make_membership(acme, bob, Role.VIEWER),
            make_membership(globex, bob, Role.EDITOR),
        ]
    )
    await db_session.flush()
    db_session.expunge_all()  # forget what we created, so reads really go to the database
    return TwoTenants(acme, globex)


async def count_memberships(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(Membership)) or 0


async def test_a_tenant_sees_only_its_own_memberships(
    db_session: AsyncSession, two_tenants: TwoTenants
) -> None:
    await set_tenant(db_session, two_tenants.acme.id)

    memberships = (await db_session.scalars(select(Membership))).all()

    assert len(memberships) == 2
    assert {m.tenant_id for m in memberships} == {two_tenants.acme.id}


async def test_a_tenant_sees_only_its_own_tenant_row(
    db_session: AsyncSession, two_tenants: TwoTenants
) -> None:
    await set_tenant(db_session, two_tenants.acme.id)

    slugs = (await db_session.scalars(select(Tenant.slug))).all()

    assert slugs == ["acme"]


async def test_without_a_tenant_nothing_is_visible(
    db_session: AsyncSession, two_tenants: TwoTenants
) -> None:
    # The restricted role, but no tenant set: a forgotten set_tenant must
    # show nothing, never everything.
    await db_session.execute(text("SET LOCAL ROLE app_user"))

    assert await count_memberships(db_session) == 0
    assert await db_session.scalar(select(func.count()).select_from(Tenant)) == 0


async def test_an_unknown_tenant_sees_nothing(
    db_session: AsyncSession, two_tenants: TwoTenants
) -> None:
    await set_tenant(db_session, uuid.uuid4())

    assert await count_memberships(db_session) == 0


async def test_a_tenant_cannot_change_another_tenants_rows(
    db_session: AsyncSession, two_tenants: TwoTenants
) -> None:
    await set_tenant(db_session, two_tenants.acme.id)

    result = await db_session.execute(
        update(Membership)
        .where(Membership.tenant_id == two_tenants.globex.id)
        .values(role=Role.ADMIN)
    )

    assert result.rowcount == 0  # type: ignore[attr-defined]  # Globex's row is invisible, so 0 rows changed


async def test_a_tenant_cannot_delete_another_tenants_rows(
    db_session: AsyncSession, two_tenants: TwoTenants
) -> None:
    await set_tenant(db_session, two_tenants.acme.id)

    await db_session.execute(delete(Membership))  # "delete everything": only Acme's go
    await db_session.execute(text("RESET ROLE"))  # back to the owner, who sees all tenants

    remaining = (await db_session.scalars(select(Membership))).all()
    assert [m.tenant_id for m in remaining] == [two_tenants.globex.id]


async def test_a_tenant_cannot_add_rows_to_another_tenant(
    db_session: AsyncSession, two_tenants: TwoTenants
) -> None:
    await db_session.execute(text("RESET ROLE"))
    eve = make_user()
    db_session.add(eve)
    await db_session.flush()
    await set_tenant(db_session, two_tenants.acme.id)

    with pytest.raises(DBAPIError, match="row-level security policy"):
        async with db_session.begin_nested():
            db_session.add(make_membership(two_tenants.globex, eve, Role.ADMIN))
            await db_session.flush()
