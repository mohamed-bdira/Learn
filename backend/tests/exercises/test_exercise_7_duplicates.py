"""Exercise 7: refuse the same file twice in one workspace.

Instructions: docs/learning/phase-2.md, step 2.1. You write the body of
find_duplicate() in backend/app/api/documents.py. Run with:
    make exercises
"""

import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.documents import find_duplicate
from app.documents.files import fingerprint

# `world` is a fixture: importing it here lets these tests use it too.
from tests.test_documents import PDF, PNG, World, as_user, documents_url, upload, world  # noqa: F401
from tests.tokens import FakeProvider

pytestmark = pytest.mark.exercise


async def test_the_same_file_twice_is_refused_with_the_first_ones_id(
    api: httpx.AsyncClient,
    provider: FakeProvider,
    world: World,  # noqa: F811
) -> None:
    first = await upload(api, provider, world.ana, world.acme, filename="invoice.pdf")
    second = await upload(api, provider, world.ana, world.acme, filename="invoice (1).pdf")

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["detail"]["document_id"] == first.json()["id"]

    listed = await api.get(documents_url(world.acme.id), headers=as_user(provider, world.ana))
    assert len(listed.json()) == 1


async def test_different_files_are_both_accepted(
    api: httpx.AsyncClient,
    provider: FakeProvider,
    world: World,  # noqa: F811
) -> None:
    assert (await upload(api, provider, world.ana, world.acme, data=PDF)).status_code == 201
    assert (await upload(api, provider, world.ana, world.acme, data=PNG)).status_code == 201


async def test_the_same_file_in_another_workspace_is_fine(
    api: httpx.AsyncClient,
    provider: FakeProvider,
    world: World,  # noqa: F811
) -> None:
    assert (await upload(api, provider, world.ana, world.acme)).status_code == 201
    assert (await upload(api, provider, world.carol, world.globex)).status_code == 201


async def test_find_duplicate_looks_only_in_the_given_tenant(
    api: httpx.AsyncClient,
    provider: FakeProvider,
    world: World,  # noqa: F811
    db_session: AsyncSession,
) -> None:
    uploaded = await upload(api, provider, world.ana, world.acme)
    sha256 = fingerprint(PDF)

    # The test runs as the table owner, so row-level security doesn't help here:
    # your query's own filter on the tenant is what keeps Globex out.
    found = await find_duplicate(db_session, world.acme.id, sha256)
    assert found is not None
    assert found.id == uuid.UUID(uploaded.json()["id"])

    assert await find_duplicate(db_session, world.globex.id, sha256) is None
    assert await find_duplicate(db_session, world.acme.id, fingerprint(b"other")) is None
