"""The database itself enforces the rules below, not only the Python code.

If application code ever has a bug, the database still refuses bad data.
"""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Membership, Role, Tenant, User
from tests.factories import make_membership, make_tenant, make_user


async def test_a_user_can_join_a_tenant_with_a_role(db_session: AsyncSession) -> None:
    tenant, user = make_tenant(), make_user()
    db_session.add_all([tenant, user])
    await db_session.flush()
    db_session.add(make_membership(tenant, user, Role.ADMIN))
    await db_session.flush()

    membership = await db_session.scalar(select(Membership))
    assert membership is not None
    assert membership.role is Role.ADMIN
    assert membership.created_at is not None


async def test_tenant_slugs_are_unique(db_session: AsyncSession) -> None:
    db_session.add(make_tenant(slug="acme"))
    await db_session.flush()

    db_session.add(make_tenant(slug="acme", name="Another Acme"))
    with pytest.raises(IntegrityError, match="uq_tenants_slug"):
        await db_session.flush()


@pytest.mark.parametrize("slug", ["Acme", "acme corp", "-acme", "acme-", "ab", "acme--corp"])
async def test_badly_formatted_slugs_are_refused(db_session: AsyncSession, slug: str) -> None:
    db_session.add(make_tenant(slug=slug))
    with pytest.raises(IntegrityError, match="ck_tenants_slug_format"):
        await db_session.flush()


async def test_emails_must_be_stored_lowercase(db_session: AsyncSession) -> None:
    db_session.add(make_user(email="Ana@Example.com"))
    with pytest.raises(IntegrityError, match="ck_users_email_lowercase"):
        await db_session.flush()


async def test_a_user_cannot_join_the_same_tenant_twice(db_session: AsyncSession) -> None:
    tenant, user = make_tenant(), make_user()
    db_session.add_all([tenant, user])
    await db_session.flush()
    db_session.add(make_membership(tenant, user, Role.VIEWER))
    await db_session.flush()

    db_session.expunge_all()  # forget loaded objects, so the second insert reaches the database
    db_session.add(make_membership(tenant, user, Role.EDITOR))
    with pytest.raises(IntegrityError, match="pk_memberships"):
        await db_session.flush()


async def test_deleting_a_tenant_removes_its_memberships_but_keeps_the_users(
    db_session: AsyncSession,
) -> None:
    tenant, user = make_tenant(), make_user()
    db_session.add_all([tenant, user])
    await db_session.flush()
    db_session.add(make_membership(tenant, user))
    await db_session.flush()

    await db_session.delete(tenant)
    await db_session.flush()
    db_session.expunge_all()

    assert await db_session.scalar(select(Membership)) is None
    assert await db_session.scalar(select(Tenant)) is None
    assert await db_session.scalar(select(User)) is not None
