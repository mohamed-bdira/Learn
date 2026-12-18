"""The worker: a separate program that runs background jobs.

Start it with `make worker`. It waits for jobs in Redis and runs them, a few at
a time. The API never waits for it: an upload answers at once, and the worker
catches up.

arq calls each job function with `ctx` first: a dictionary shared by all jobs,
where on_startup puts what they need (database sessions, file storage).
"""

import logging
import uuid
from typing import Any, ClassVar

from arq.connections import RedisSettings
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import get_settings
from app.core.database import create_engine
from app.documents import processing
from app.storage import LocalFileStore

logger = logging.getLogger(__name__)


async def process_document(ctx: dict[str, Any], tenant_id: str, document_id: str) -> None:
    """The job the API queues after each upload."""
    await processing.process_document(
        ctx["sessions"],
        ctx["file_store"],
        uuid.UUID(tenant_id),
        uuid.UUID(document_id),
        attempt=ctx["job_try"],  # 1 the first time, 2 for the first retry...
    )


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    logging.getLogger("arq").propagate = False  # arq prints its own lines; don't print them twice
    ctx["engine"] = create_engine(settings)
    ctx["sessions"] = async_sessionmaker(ctx["engine"], expire_on_commit=False)
    ctx["file_store"] = LocalFileStore(settings.storage_dir)
    logger.info("Worker ready")


async def shutdown(ctx: dict[str, Any]) -> None:
    await ctx["engine"].dispose()


class WorkerSettings:
    """What arq reads: `arq app.worker.WorkerSettings`."""

    functions: ClassVar = [process_document]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(str(get_settings().redis_url))
    max_tries = processing.MAX_TRIES
    max_jobs = 4  # at most 4 documents at the same time
    job_timeout = 300  # a job running longer than 5 minutes is stopped
