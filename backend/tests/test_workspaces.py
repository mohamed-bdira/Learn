"""Your workspaces: GET /api/me lists the tenants you belong to, and only those.

Acme has Ana (admin) and Bob (viewer). Globex has Bob (editor). Initech has Carol.
"""

from dataclasses import dataclass

import httpx
import pytest
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.tenancy import act_as_user
from app.models import Membership, Role, Tenant, User
from app.scripts.create_workspace import WorkspaceError, create_workspace, make_slug
from tests.factories import make_membership, make_tenant, make_user
from tests.tokens import ISSUER, FakeProvider


@dataclass
class World:
    acme: Tenant
    globex: Tenant
    initech: Tenant
    ana: User
    bob: User
    carol: User


@pytest.fixture
async def world(db_session: AsyncSession) -> World:
    acme = make_tenant(slug="acme")
    globex = make_tenant(slug="globex", name="Globex")
    initech = make_tenant(slug="initech", name="Initech")
    ana = make_user(email="ana@acme.test", issuer=ISSUER)
    bob = make_user(email="bob@acme.test", issuer=ISSUER)
    carol = make_user(email="carol@initech.test", issuer=ISSUER)
    db_session.add_all([acme, globex, initech, ana, bob, carol])
    await db_session.flush()
    db_session.add_all(
        [
            make_membership(acme, ana, Role.ADMIN),
            make_membership(acme, bob, Role.VIEWER),
            make_membership(globex, bob, Role.EDITOR),
            make_membership(initech, carol, Role.ADMIN),
        ]
    )
    await db_session.flush()
    return World(acme, globex, initech, ana, bob, carol)


def as_user(provider: FakeProvider, user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {provider.token_for(user)}"}


# --- Through the API ---


async def test_me_lists_my_workspaces_with_my_role_in_each(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    response = await api.get("/api/me", headers=as_user(provider, world.bob))

    assert response.status_code == 200
    assert response.json()["workspaces"] == [
        {"id": str(world.acme.id), "name": "Acme Ltd", "slug": "acme", "role": "viewer"},
        {"id": str(world.globex.id), "name": "Globex", "slug": "globex", "role": "editor"},
    ]


async def test_a_new_user_has_no_workspaces(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    response = await api.get("/api/me", headers={"Authorization": f"Bearer {provider.token()}"})

    assert response.status_code == 200
    assert response.json()["workspaces"] == []


# --- In the database: the policies from migration 0005 ---


async def test_acting_as_a_user_shows_only_their_memberships_and_tenants(
    db_session: AsyncSession, world: World
) -> None:
    await act_as_user(db_session, world.ana.id)

    # No filters on purpose: row-level security must do the filtering.
    memberships = (await db_session.scalars(select(Membership))).all()
    tenants = (await db_session.scalars(select(Tenant.slug))).all()

    assert [(m.tenant_id, m.user_id) for m in memberships] == [(world.acme.id, world.ana.id)]
    assert tenants == ["acme"]  # not Bob's Globex, even though Ana and Bob share Acme


async def test_acting_as_a_user_cannot_change_anything(
    db_session: AsyncSession, world: World
) -> None:
    await act_as_user(db_session, world.ana.id)

    # Ana tries to change her own role and to rename her tenant: no row changes.
    changed = await db_session.execute(
        update(Membership).where(Membership.user_id == world.ana.id).values(role=Role.EDITOR)
    )
    renamed = await db_session.execute(update(Tenant).values(name="Mine now"))

    assert changed.rowcount == 0  # type: ignore[attr-defined]
    assert renamed.rowcount == 0  # type: ignore[attr-defined]


async def test_without_a_user_nothing_is_visible(db_session: AsyncSession, world: World) -> None:
    await act_as_user(db_session, world.ana.id)
    await db_session.execute(text("SELECT set_config('app.user_id', '', true)"))

    # Failing closed: no user and no tenant set means no rows, not all rows.
    assert (await db_session.scalars(select(Tenant))).all() == []
    assert (await db_session.scalars(select(Membership))).all() == []


# --- make workspace ---


@pytest.mark.parametrize(
    ("name", "slug"),
    [("Acme Ltd.", "acme-ltd"), ("  My   Company  ", "my-company"), ("Café 2", "caf-2")],
)
def test_the_short_name_is_made_from_the_name(name: str, slug: str) -> None:
    assert make_slug(name) == slug


def test_a_name_without_enough_letters_is_refused() -> None:
    with pytest.raises(WorkspaceError):
        make_slug("!!")


async def test_create_workspace_makes_the_person_its_admin(
    db_session: AsyncSession, world: World
) -> None:
    tenant = await create_workspace(db_session, "Umbrella Corp", "CAROL@initech.test")

    assert tenant.slug == "umbrella-corp"
    membership = await db_session.get(Membership, (tenant.id, world.carol.id))
    assert membership is not None
    assert membership.role == Role.ADMIN


async def test_create_workspace_needs_someone_who_signed_in(
    db_session: AsyncSession, world: World
) -> None:
    with pytest.raises(WorkspaceError, match="signed in"):
        await create_workspace(db_session, "Umbrella", "nobody@example.com")


async def test_create_workspace_refuses_a_short_name_already_taken(
    db_session: AsyncSession, world: World
) -> None:
    with pytest.raises(WorkspaceError, match="already exists"):
        await create_workspace(db_session, "Globex", "carol@initech.test")
