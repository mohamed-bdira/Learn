"""Run something only once the current transaction is saved.

Why: if the API put a job on the queue *before* its transaction was saved, the
worker could start before the row exists (it would find nothing), or for a row
that is then rolled back (it would process a document that doesn't exist). So
the endpoint says "after commit, enqueue this", and get_session runs it once
the commit has succeeded. If the request fails, the transaction is rolled back
and the callbacks are dropped.
"""

import logging
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

AfterCommit = Callable[[], Awaitable[None]]
_KEY = "after_commit"


def after_commit(session: AsyncSession, callback: AfterCommit) -> None:
    """Run callback once this session's transaction has been committed."""
    session.info.setdefault(_KEY, []).append(callback)


async def run_after_commit(session: AsyncSession) -> None:
    """Called by get_session right after a successful commit.

    A failing callback is logged, not raised: the data is already saved and the
    person's request succeeded. (A document whose job was never queued stays
    "uploaded", and an editor can ask for it to be processed again.)
    """
    callbacks: list[AfterCommit] = session.info.pop(_KEY, [])
    for callback in callbacks:
        try:
            await callback()
        except Exception:
            logger.exception("An after-commit callback failed")
