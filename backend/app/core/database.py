"""Database engine lifecycle.

One engine (and its connection pool) per process, created at startup and
closed at shutdown. Requests borrow connections from the pool.
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import Settings


def create_engine(settings: Settings) -> AsyncEngine:
    # SQLAlchemy needs the async driver named in the URL.
    url = str(settings.database_url).replace("postgresql://", "postgresql+asyncpg://", 1)
    return create_async_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)


async def ping_database(engine: AsyncEngine) -> None:
    """Raise if the database cannot answer a trivial query."""
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
