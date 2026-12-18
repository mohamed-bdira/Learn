"""What the worker does with an uploaded document.

For now (step 2.2) processing checks that the stored file is intact and marks
the document ready. Step 2.3 adds reading its text, step 2.4 its meaning.

The journey of a document's status:

    uploaded ──▶ processing ──▶ ready
                     │
                     └────────▶ failed   (an editor can ask to try again)

Two kinds of problems, handled differently:
- Temporary (storage is briefly unreachable): wait, then try again, waiting a
  little longer each time (retry_delay). After MAX_TRIES attempts: failed.
- Permanent (the file is missing or damaged): trying again can't help, so the
  document is marked failed at once.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from arq import Retry
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.tenancy import set_tenant
from app.documents.files import fingerprint
from app.models import Document, DocumentStatus
from app.storage import FileNotFound, FileStore

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], AsyncSession]

MAX_TRIES = 4  # the first attempt and 3 retries
RETRY_BASE_SECONDS = 10  # wait after the first failed attempt
RETRY_MAX_SECONDS = 300  # never wait longer than 5 minutes


def retry_delay(attempt: int) -> int:
    """How many seconds to wait after failed attempt number `attempt` (1, 2, 3...).

    Exponential backoff: 10, 20, 40, 80... seconds, doubling each time, but never
    more than RETRY_MAX_SECONDS. Exercise 8: docs/learning/phase-2.md, step 2.2.
    """
    # TODO(exercise 8): double the wait for each attempt, and cap it.
    return RETRY_BASE_SECONDS


class PermanentFailure(Exception):
    """Trying again can't help. The message is shown to people."""


async def _load(
    session: AsyncSession, tenant_id: uuid.UUID, document_id: uuid.UUID
) -> Document | None:
    # The worker acts for one tenant at a time, like an API request: row-level
    # security hides every other tenant's documents from this transaction.
    await set_tenant(session, tenant_id)
    return await session.scalar(
        select(Document).where(Document.tenant_id == tenant_id, Document.id == document_id)
    )


async def _set_status(
    sessions: SessionFactory,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    status: DocumentStatus,
    error: str | None = None,
) -> None:
    async with sessions() as session, session.begin():
        document = await _load(session, tenant_id, document_id)
        if document is not None:
            document.status = status
            document.error = error
            if status in (DocumentStatus.READY, DocumentStatus.FAILED):
                document.processed_at = datetime.now(UTC)


async def check_file(store: FileStore, storage_key: str, sha256: str) -> None:
    """Read the stored file and check it is exactly what was uploaded."""
    try:
        data = await store.get(storage_key)
    except FileNotFound:
        raise PermanentFailure("The file is missing from storage") from None
    if fingerprint(data) != sha256:
        raise PermanentFailure("The stored file is damaged: it no longer matches its fingerprint")


async def process_document(
    sessions: SessionFactory,
    store: FileStore,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    attempt: int,
) -> None:
    """Process one document. Safe to run twice: a ready document is left alone.

    Each database change is its own short transaction, so nothing is held open
    while files are read (later: while text is extracted, which can be slow).
    """
    async with sessions() as session, session.begin():
        document = await _load(session, tenant_id, document_id)
        if document is None:
            logger.info("Document %s is gone (deleted?): nothing to do", document_id)
            return
        if document.status == DocumentStatus.READY:
            logger.info("Document %s is already ready: nothing to do", document_id)
            return
        document.status = DocumentStatus.PROCESSING
        document.error = None
        storage_key, sha256 = document.storage_key, document.sha256

    try:
        await check_file(store, storage_key, sha256)
    except PermanentFailure as failure:
        logger.warning("Document %s failed: %s", document_id, failure)
        await _set_status(sessions, tenant_id, document_id, DocumentStatus.FAILED, str(failure))
        return
    except OSError:
        # Temporary: the disk or the storage service didn't answer.
        if attempt < MAX_TRIES:
            delay = retry_delay(attempt)
            logger.warning(
                "Document %s: attempt %d failed, retrying in %ds", document_id, attempt, delay
            )
            raise Retry(defer=delay) from None
        logger.exception("Document %s: giving up after %d attempts", document_id, attempt)
        await _set_status(
            sessions, tenant_id, document_id, DocumentStatus.FAILED, "Storage wasn't reachable"
        )
        return

    await _set_status(sessions, tenant_id, document_id, DocumentStatus.READY)
    logger.info("Document %s is ready", document_id)
