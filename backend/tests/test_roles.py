"""Roles: each member can do what their role allows in their own tenant, and
nothing in other tenants.

Acme has Ana (admin) and Bob (viewer). Globex has Carol (admin).
"""

import uuid
from dataclasses import dataclass

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Role, Tenant, User
from tests.factories import make_membership, make_tenant, make_user
from tests.tokens import ISSUER, FakeProvider


@dataclass
class World:
    acme: Tenant
    globex: Tenant
    ana: User
    bob: User
    carol: User


@pytest.fixture
async def world(db_session: AsyncSession) -> World:
    acme, globex = make_tenant(slug="acme"), make_tenant(slug="globex", name="Globex")
    ana = make_user(email="ana@acme.test", issuer=ISSUER)
    bob = make_user(email="bob@acme.test", issuer=ISSUER)
    carol = make_user(email="carol@globex.test", issuer=ISSUER)
    db_session.add_all([acme, globex, ana, bob, carol])
    await db_session.flush()
    db_session.add_all(
        [
            make_membership(acme, ana, Role.ADMIN),
            make_membership(acme, bob, Role.VIEWER),
            make_membership(globex, carol, Role.ADMIN),
        ]
    )
    await db_session.flush()
    return World(acme, globex, ana, bob, carol)


def as_user(provider: FakeProvider, user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {provider.token_for(user)}"}


def members_url(tenant_id: uuid.UUID) -> str:
    return f"/api/tenants/{tenant_id}/members"


# --- Reading ---


async def test_a_viewer_can_list_the_members(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    response = await api.get(members_url(world.acme.id), headers=as_user(provider, world.bob))

    assert response.status_code == 200
    assert [(m["email"], m["role"]) for m in response.json()] == [
        ("ana@acme.test", "admin"),
        ("bob@acme.test", "viewer"),
    ]


async def test_another_tenants_member_gets_not_found(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    # 404, not 403: Carol must not even learn that Acme exists.
    response = await api.get(members_url(world.acme.id), headers=as_user(provider, world.carol))

    assert response.status_code == 404


async def test_an_unknown_tenant_gets_not_found(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    response = await api.get(members_url(uuid.uuid4()), headers=as_user(provider, world.ana))

    assert response.status_code == 404


async def test_tenant_routes_need_sign_in(api: httpx.AsyncClient, world: World) -> None:
    response = await api.get(members_url(world.acme.id))

    assert response.status_code == 401


# --- Changing: admins only ---


async def test_a_viewer_cannot_remove_a_member(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    response = await api.delete(
        f"{members_url(world.acme.id)}/{world.ana.id}", headers=as_user(provider, world.bob)
    )

    assert response.status_code == 403


async def test_an_admin_can_remove_a_member(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    removed = await api.delete(
        f"{members_url(world.acme.id)}/{world.bob.id}", headers=as_user(provider, world.ana)
    )
    remaining = await api.get(members_url(world.acme.id), headers=as_user(provider, world.ana))

    assert removed.status_code == 204
    assert [m["email"] for m in remaining.json()] == ["ana@acme.test"]


async def test_an_admin_cannot_remove_another_tenants_member(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    # Ana is admin of Acme; Carol belongs to Globex only.
    response = await api.delete(
        f"{members_url(world.acme.id)}/{world.carol.id}", headers=as_user(provider, world.ana)
    )

    assert response.status_code == 404


async def test_an_admin_cannot_remove_themselves(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    response = await api.delete(
        f"{members_url(world.acme.id)}/{world.ana.id}", headers=as_user(provider, world.ana)
    )

    assert response.status_code == 409
