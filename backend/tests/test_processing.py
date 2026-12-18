"""Background processing: the upload queues a job, and the worker processes it.

The worker's code is called directly here, as arq would call it, with the test's
database and a temporary folder for files. No real worker or Redis is needed.
"""

import uuid
from typing import Any

import httpx
import pytest
from arq import Retry
from sqlalchemy.ext.asyncio import AsyncSession

from app import worker
from app.documents.processing import MAX_TRIES, SessionFactory, process_document, retry_delay
from app.models import Document, DocumentStatus
from app.storage import LocalFileStore
from tests.conftest import RecordingJobQueue, reset_tenant
from tests.test_documents import PDF, World, as_user, documents_url, upload, world  # noqa: F401


async def uploaded_document(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    db_session: AsyncSession,
) -> Document:
    response = await upload(api, provider, world.ana, world.acme)
    assert response.status_code == 201
    document = await db_session.get(Document, uuid.UUID(response.json()["id"]))
    assert document is not None
    return document


async def run(
    sessions: SessionFactory,
    store: LocalFileStore,
    db_session: AsyncSession,
    document: Document,
    attempt: int = 1,
) -> Document:
    """Process the document as the worker would, then read it back."""
    try:
        await process_document(sessions, store, document.tenant_id, document.id, attempt)
    finally:
        await reset_tenant(db_session)
    await db_session.refresh(document)
    return document


# --- Queueing ---


async def test_an_upload_queues_one_processing_job(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    job_queue: RecordingJobQueue,
) -> None:
    response = await upload(api, provider, world.ana, world.acme)

    assert job_queue.jobs == [
        (
            "process_document",
            {"tenant_id": str(world.acme.id), "document_id": response.json()["id"]},
        )
    ]


async def test_a_refused_upload_queues_nothing(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    job_queue: RecordingJobQueue,
) -> None:
    response = await upload(api, provider, world.ana, world.acme, data=b"not a pdf")

    assert response.status_code == 415
    assert job_queue.jobs == []


# --- Processing ---


async def test_processing_marks_a_good_document_ready(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    db_session: AsyncSession,
    sessions: SessionFactory,
    file_store: LocalFileStore,
) -> None:
    document = await uploaded_document(api, provider, world, db_session)

    document = await run(sessions, file_store, db_session, document)

    assert document.status == DocumentStatus.READY
    assert document.processed_at is not None
    assert document.error is None


async def test_processing_twice_is_harmless(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    db_session: AsyncSession,
    sessions: SessionFactory,
    file_store: LocalFileStore,
) -> None:
    document = await uploaded_document(api, provider, world, db_session)
    first = (await run(sessions, file_store, db_session, document)).processed_at

    document = await run(sessions, file_store, db_session, document)

    assert document.status == DocumentStatus.READY
    assert document.processed_at == first  # the second run changed nothing


async def test_a_deleted_document_is_skipped(
    db_session: AsyncSession,
    sessions: SessionFactory,
    file_store: LocalFileStore,
    world: World,
) -> None:
    # No error: the document was deleted between the upload and the job.
    await process_document(sessions, file_store, world.acme.id, uuid.uuid4(), attempt=1)
    await reset_tenant(db_session)


async def test_the_worker_cannot_reach_another_tenants_document(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    db_session: AsyncSession,
    sessions: SessionFactory,
    file_store: LocalFileStore,
) -> None:
    document = await uploaded_document(api, provider, world, db_session)

    # A job naming Acme's document but Globex as the tenant finds nothing.
    await process_document(sessions, file_store, world.globex.id, document.id, attempt=1)
    await reset_tenant(db_session)
    await db_session.refresh(document)

    assert document.status == DocumentStatus.UPLOADED


async def test_a_damaged_file_fails_at_once(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    db_session: AsyncSession,
    sessions: SessionFactory,
    file_store: LocalFileStore,
) -> None:
    document = await uploaded_document(api, provider, world, db_session)
    await file_store.put(document.storage_key, b"%PDF- changed on disk")

    document = await run(sessions, file_store, db_session, document)

    assert document.status == DocumentStatus.FAILED
    assert document.error is not None
    assert "fingerprint" in document.error


async def test_a_missing_file_fails_at_once(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    db_session: AsyncSession,
    sessions: SessionFactory,
    file_store: LocalFileStore,
) -> None:
    document = await uploaded_document(api, provider, world, db_session)
    await file_store.delete(document.storage_key)

    document = await run(sessions, file_store, db_session, document)

    assert document.status == DocumentStatus.FAILED
    assert document.error == "The file is missing from storage"


async def test_unreachable_storage_is_retried_later(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    db_session: AsyncSession,
    sessions: SessionFactory,
    file_store: LocalFileStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = await uploaded_document(api, provider, world, db_session)

    async def unreachable(key: str) -> bytes:
        raise ConnectionError("storage timed out")  # a kind of OSError

    monkeypatch.setattr(file_store, "get", unreachable)

    with pytest.raises(Retry) as retry:
        await run(sessions, file_store, db_session, document, attempt=1)

    assert retry.value.defer_score == retry_delay(1) * 1000  # arq counts in milliseconds
    await db_session.refresh(document)
    assert document.status == DocumentStatus.PROCESSING  # still in progress


async def test_after_the_last_attempt_the_document_fails(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    db_session: AsyncSession,
    sessions: SessionFactory,
    file_store: LocalFileStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = await uploaded_document(api, provider, world, db_session)

    async def unreachable(key: str) -> bytes:
        raise ConnectionError("storage timed out")

    monkeypatch.setattr(file_store, "get", unreachable)

    document = await run(sessions, file_store, db_session, document, attempt=MAX_TRIES)

    assert document.status == DocumentStatus.FAILED
    assert document.error == "Storage wasn't reachable"


async def test_the_worker_job_calls_the_processing(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    db_session: AsyncSession,
    sessions: SessionFactory,
    file_store: LocalFileStore,
) -> None:
    document = await uploaded_document(api, provider, world, db_session)
    ctx = {"sessions": sessions, "file_store": file_store, "job_try": 1}

    await worker.process_document(ctx, str(world.acme.id), str(document.id))
    await reset_tenant(db_session)

    await db_session.refresh(document)
    assert document.status == DocumentStatus.READY
    assert worker.WorkerSettings.max_tries == MAX_TRIES


# --- Processing again ---


async def test_an_editor_can_ask_to_process_a_failed_document_again(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    db_session: AsyncSession,
    job_queue: RecordingJobQueue,
) -> None:
    document = await uploaded_document(api, provider, world, db_session)
    document.status, document.error = DocumentStatus.FAILED, "Storage wasn't reachable"
    await db_session.flush()
    job_queue.jobs.clear()

    response = await api.post(
        f"{documents_url(world.acme.id)}/{document.id}/process",
        headers=as_user(provider, world.ana),
    )

    assert response.status_code == 202
    assert response.json()["status"] == "uploaded"
    assert response.json()["error"] is None
    assert [name for name, _ in job_queue.jobs] == ["process_document"]


async def test_a_ready_document_is_not_processed_again(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    db_session: AsyncSession,
    job_queue: RecordingJobQueue,
) -> None:
    document = await uploaded_document(api, provider, world, db_session)
    document.status = DocumentStatus.READY
    await db_session.flush()
    job_queue.jobs.clear()

    response = await api.post(
        f"{documents_url(world.acme.id)}/{document.id}/process",
        headers=as_user(provider, world.ana),
    )

    assert response.status_code == 409
    assert job_queue.jobs == []


async def test_a_viewer_cannot_ask_for_processing(
    api: httpx.AsyncClient,
    provider: Any,
    world: World,
    db_session: AsyncSession,
) -> None:
    document = await uploaded_document(api, provider, world, db_session)

    response = await api.post(
        f"{documents_url(world.acme.id)}/{document.id}/process",
        headers=as_user(provider, world.vic),
    )

    assert response.status_code == 403
