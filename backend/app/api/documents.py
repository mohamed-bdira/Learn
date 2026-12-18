"""A tenant's documents: upload, list, read, download, delete.

Who may do what:
- viewer: list documents, see one, download its file
- editor (and admin): upload and delete

Row-level security limits every query here to the tenant in the URL
(get_tenant_access calls set_tenant). The file's bytes live in file storage,
under a key we build from ids, never from the uploaded file's name.
"""

import logging
import uuid
from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import TenantAccess, get_session, require_role
from app.db.after_commit import after_commit
from app.documents.files import clean_filename, detect_content_type, fingerprint
from app.jobs import JobQueue
from app.models import Document, DocumentStatus, Role
from app.storage import FileNotFound, FileStore

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tenants/{tenant_id}/documents", tags=["documents"])


class DocumentOut(BaseModel):
    id: uuid.UUID
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    status: DocumentStatus
    uploaded_by: uuid.UUID | None
    created_at: datetime
    processed_at: datetime | None
    error: str | None

    @classmethod
    def of(cls, document: Document) -> "DocumentOut":
        return cls(
            id=document.id,
            filename=document.filename,
            content_type=document.content_type,
            size_bytes=document.size_bytes,
            sha256=document.sha256,
            status=document.status,
            uploaded_by=document.uploaded_by,
            created_at=document.created_at,
            processed_at=document.processed_at,
            error=document.error,
        )


def get_file_store(request: Request) -> FileStore:
    store: FileStore = request.app.state.file_store
    return store


def get_job_queue(request: Request) -> JobQueue:
    queue: JobQueue = request.app.state.job_queue
    return queue


def queue_processing(session: AsyncSession, queue: JobQueue, document: Document) -> None:
    """Once this transaction is saved, ask the worker to process the document."""
    tenant_id, document_id = str(document.tenant_id), str(document.id)
    after_commit(
        session,
        lambda: queue.enqueue("process_document", tenant_id=tenant_id, document_id=document_id),
    )


def get_max_upload_bytes(request: Request) -> int:
    limit: int = request.app.state.settings.max_upload_bytes
    return limit


def storage_key(tenant_id: uuid.UUID, document_id: uuid.UUID) -> str:
    """Where a document's bytes are stored: made of ids only, so a filename like
    "../../etc/passwd" can never decide where anything is written."""
    return f"tenants/{tenant_id}/documents/{document_id}"


async def find_duplicate(
    session: AsyncSession, tenant_id: uuid.UUID, sha256: str
) -> Document | None:
    """The document in this tenant with this exact fingerprint, or None.

    Exercise 7: docs/learning/phase-2.md, step 2.1.
    """
    return await session.scalar(
        select(Document).where(Document.tenant_id == tenant_id, Document.sha256 == sha256)
    )


async def _get_document(
    session: AsyncSession, tenant_id: uuid.UUID, document_id: uuid.UUID
) -> Document:
    document = await session.scalar(
        select(Document).where(Document.tenant_id == tenant_id, Document.id == document_id)
    )
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Document not found")
    return document


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),  # noqa: B008
    access: TenantAccess = Depends(require_role(Role.EDITOR)),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
    store: FileStore = Depends(get_file_store),  # noqa: B008
    queue: JobQueue = Depends(get_job_queue),  # noqa: B008
    max_bytes: int = Depends(get_max_upload_bytes),
) -> DocumentOut:
    # Read one byte more than allowed: if we get it, the file is too big.
    data = await file.read(max_bytes + 1)
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="The file is empty")
    if len(data) > max_bytes:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"The file is bigger than {max_bytes // (1024 * 1024)} MB",
        )

    content_type = detect_content_type(data)
    if content_type is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF, PNG, JPEG and TIFF files are accepted",
        )

    sha256 = fingerprint(data)
    existing = await find_duplicate(session, access.tenant_id, sha256)
    if existing is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"message": "This file is already uploaded", "document_id": str(existing.id)},
        )

    document_id = uuid.uuid4()
    document = Document(
        id=document_id,
        tenant_id=access.tenant_id,
        uploaded_by=access.user.id,
        filename=clean_filename(file.filename),
        content_type=content_type,
        size_bytes=len(data),
        sha256=sha256,
        storage_key=storage_key(access.tenant_id, document_id),
        status=DocumentStatus.UPLOADED,
    )
    session.add(document)
    # Write the row first: if the database refuses it, no file is stored. If storing
    # the file then fails, the error rolls the row back too. Either both, or neither.
    await session.flush()
    await store.put(document.storage_key, data)
    await session.refresh(document)  # reads created_at, which the database filled in
    queue_processing(session, queue, document)
    logger.info("Tenant %s: stored document %s", access.tenant_id, document.id)
    return DocumentOut.of(document)


@router.get("")
async def list_documents(
    access: TenantAccess = Depends(require_role(Role.VIEWER)),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[DocumentOut]:
    documents = await session.scalars(
        select(Document)
        .where(Document.tenant_id == access.tenant_id)
        .order_by(Document.created_at.desc(), Document.id)
    )
    return [DocumentOut.of(document) for document in documents]


@router.get("/{document_id}")
async def read_document(
    document_id: uuid.UUID,
    access: TenantAccess = Depends(require_role(Role.VIEWER)),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> DocumentOut:
    return DocumentOut.of(await _get_document(session, access.tenant_id, document_id))


@router.get("/{document_id}/file")
async def download_document(
    document_id: uuid.UUID,
    access: TenantAccess = Depends(require_role(Role.VIEWER)),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
    store: FileStore = Depends(get_file_store),  # noqa: B008
) -> Response:
    document = await _get_document(session, access.tenant_id, document_id)
    try:
        data = await store.get(document.storage_key)
    except FileNotFound:
        logger.error("Document %s has no stored file at %s", document.id, document.storage_key)
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Document not found") from None
    return Response(
        content=data,
        media_type=document.content_type,
        headers={
            # "attachment": the browser saves the file instead of opening it in our site.
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(document.filename)}",
            # "nosniff": the browser must believe our content type, not guess its own.
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{document_id}/process", status_code=status.HTTP_202_ACCEPTED)
async def process_again(
    document_id: uuid.UUID,
    access: TenantAccess = Depends(require_role(Role.EDITOR)),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
    queue: JobQueue = Depends(get_job_queue),  # noqa: B008
) -> DocumentOut:
    """Ask for a document to be processed again: after a failure, or if it has
    waited too long. 202 Accepted: "I've taken note, it will happen soon"."""
    document = await _get_document(session, access.tenant_id, document_id)
    if document.status not in (DocumentStatus.UPLOADED, DocumentStatus.FAILED):
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail=f"The document is already {document.status.value}"
        )
    document.status = DocumentStatus.UPLOADED
    document.error = None
    document.processed_at = None
    await session.flush()
    queue_processing(session, queue, document)
    return DocumentOut.of(document)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID,
    access: TenantAccess = Depends(require_role(Role.EDITOR)),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
    store: FileStore = Depends(get_file_store),  # noqa: B008
) -> Response:
    document = await _get_document(session, access.tenant_id, document_id)
    await session.delete(document)
    await session.flush()
    # The row is gone in this transaction; now the bytes. If this fails, the error
    # rolls the deletion back, and the document is still complete.
    await store.delete(document.storage_key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
