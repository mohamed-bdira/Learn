"""Uploading and reading documents.

Acme has Ana (editor) and Vic (viewer). Globex has Carol (editor).
"""

import uuid
from dataclasses import dataclass

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.documents import get_max_upload_bytes
from app.models import Document, Role, Tenant, User
from app.storage import FileNotFound, LocalFileStore
from tests.factories import make_membership, make_tenant, make_user
from tests.tokens import ISSUER, FakeProvider

PDF = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@dataclass
class World:
    acme: Tenant
    globex: Tenant
    ana: User
    vic: User
    carol: User


@pytest.fixture
async def world(db_session: AsyncSession) -> World:
    acme, globex = make_tenant(slug="acme"), make_tenant(slug="globex", name="Globex")
    ana = make_user(email="ana@acme.test", issuer=ISSUER)
    vic = make_user(email="vic@acme.test", issuer=ISSUER)
    carol = make_user(email="carol@globex.test", issuer=ISSUER)
    db_session.add_all([acme, globex, ana, vic, carol])
    await db_session.flush()
    db_session.add_all(
        [
            make_membership(acme, ana, Role.EDITOR),
            make_membership(acme, vic, Role.VIEWER),
            make_membership(globex, carol, Role.EDITOR),
        ]
    )
    await db_session.flush()
    return World(acme, globex, ana, vic, carol)


def as_user(provider: FakeProvider, user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {provider.token_for(user)}"}


def documents_url(tenant_id: uuid.UUID) -> str:
    return f"/api/tenants/{tenant_id}/documents"


async def upload(
    api: httpx.AsyncClient,
    provider: FakeProvider,
    user: User,
    tenant: Tenant,
    data: bytes = PDF,
    filename: str = "invoice.pdf",
    content_type: str = "application/pdf",
) -> httpx.Response:
    return await api.post(
        documents_url(tenant.id),
        headers=as_user(provider, user),
        files={"file": (filename, data, content_type)},
    )


# --- Uploading ---


async def test_an_editor_can_upload_a_pdf(
    api: httpx.AsyncClient,
    provider: FakeProvider,
    world: World,
    db_session: AsyncSession,
    file_store: LocalFileStore,
) -> None:
    response = await upload(api, provider, world.ana, world.acme)

    assert response.status_code == 201
    body = response.json()
    assert body["filename"] == "invoice.pdf"
    assert body["content_type"] == "application/pdf"
    assert body["size_bytes"] == len(PDF)
    assert body["status"] == "uploaded"
    assert body["uploaded_by"] == str(world.ana.id)

    document = await db_session.get(Document, uuid.UUID(body["id"]))
    assert document is not None
    assert document.tenant_id == world.acme.id
    assert await file_store.get(document.storage_key) == PDF


async def test_the_file_is_stored_under_ids_never_under_its_name(
    api: httpx.AsyncClient, provider: FakeProvider, world: World, db_session: AsyncSession
) -> None:
    response = await upload(api, provider, world.ana, world.acme, filename="../../etc/passwd.pdf")

    assert response.status_code == 201
    assert response.json()["filename"] == "passwd.pdf"
    document = await db_session.get(Document, uuid.UUID(response.json()["id"]))
    assert document is not None
    assert document.storage_key == f"tenants/{world.acme.id}/documents/{document.id}"


async def test_the_type_comes_from_the_bytes_not_from_the_browser(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    # Claims to be a PDF, but its bytes say it's a PNG: we believe the bytes.
    response = await upload(api, provider, world.ana, world.acme, data=PNG, filename="scan.pdf")

    assert response.status_code == 201
    assert response.json()["content_type"] == "image/png"


async def test_a_file_we_do_not_accept_is_refused(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    program = b"MZ\x90\x00" + b"\x00" * 60  # how Windows programs start
    response = await upload(api, provider, world.ana, world.acme, data=program, filename="a.pdf")

    assert response.status_code == 415


async def test_an_empty_file_is_refused(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    response = await upload(api, provider, world.ana, world.acme, data=b"")

    assert response.status_code == 400


async def test_a_file_over_the_limit_is_refused(
    api: httpx.AsyncClient,
    api_app: FastAPI,
    provider: FakeProvider,
    world: World,
    file_store: LocalFileStore,
) -> None:
    api_app.dependency_overrides[get_max_upload_bytes] = lambda: 100
    response = await upload(api, provider, world.ana, world.acme, data=PDF + b"x" * 100)

    assert response.status_code == 413
    assert not file_store.root.exists()  # nothing was written


async def test_a_viewer_cannot_upload(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    response = await upload(api, provider, world.vic, world.acme)

    assert response.status_code == 403


async def test_nobody_can_upload_into_another_tenant(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    response = await upload(api, provider, world.carol, world.acme)

    assert response.status_code == 404


async def test_uploading_needs_sign_in(api: httpx.AsyncClient, world: World) -> None:
    response = await api.post(
        documents_url(world.acme.id), files={"file": ("a.pdf", PDF, "application/pdf")}
    )

    assert response.status_code == 401


# --- Reading ---


async def test_a_viewer_can_list_read_and_download(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    uploaded = (await upload(api, provider, world.ana, world.acme, filename="façade.pdf")).json()
    headers = as_user(provider, world.vic)

    listed = await api.get(documents_url(world.acme.id), headers=headers)
    assert listed.status_code == 200
    assert [d["id"] for d in listed.json()] == [uploaded["id"]]

    one = await api.get(f"{documents_url(world.acme.id)}/{uploaded['id']}", headers=headers)
    assert one.status_code == 200
    assert one.json() == uploaded

    file = await api.get(f"{documents_url(world.acme.id)}/{uploaded['id']}/file", headers=headers)
    assert file.status_code == 200
    assert file.content == PDF
    assert file.headers["content-type"] == "application/pdf"
    assert file.headers["content-disposition"] == "attachment; filename*=UTF-8''fa%C3%A7ade.pdf"
    assert file.headers["x-content-type-options"] == "nosniff"


async def test_another_tenant_cannot_see_or_download_a_document(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    uploaded = (await upload(api, provider, world.ana, world.acme)).json()
    headers = as_user(provider, world.carol)
    # Carol asks for Acme's document through her own tenant's URL.
    url = f"{documents_url(world.globex.id)}/{uploaded['id']}"

    assert (await api.get(url, headers=headers)).status_code == 404
    assert (await api.get(f"{url}/file", headers=headers)).status_code == 404
    assert (await api.get(documents_url(world.globex.id), headers=headers)).json() == []


# --- Deleting ---


async def test_an_editor_can_delete_a_document_and_its_file(
    api: httpx.AsyncClient,
    provider: FakeProvider,
    world: World,
    db_session: AsyncSession,
    file_store: LocalFileStore,
) -> None:
    uploaded = (await upload(api, provider, world.ana, world.acme)).json()
    document = await db_session.get(Document, uuid.UUID(uploaded["id"]))
    assert document is not None
    key = document.storage_key

    response = await api.delete(
        f"{documents_url(world.acme.id)}/{uploaded['id']}", headers=as_user(provider, world.ana)
    )

    assert response.status_code == 204
    with pytest.raises(FileNotFound):
        await file_store.get(key)
    listed = await api.get(documents_url(world.acme.id), headers=as_user(provider, world.ana))
    assert listed.json() == []


async def test_a_viewer_cannot_delete(
    api: httpx.AsyncClient, provider: FakeProvider, world: World
) -> None:
    uploaded = (await upload(api, provider, world.ana, world.acme)).json()

    response = await api.delete(
        f"{documents_url(world.acme.id)}/{uploaded['id']}", headers=as_user(provider, world.vic)
    )

    assert response.status_code == 403
