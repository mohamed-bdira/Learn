from typing import Any

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

import app.models  # noqa: F401  (registers every table)
from app.db.base import Base


def _differences(connection: Connection) -> list[Any]:
    context = MigrationContext.configure(connection, opts={"compare_type": True})
    return list(compare_metadata(context, Base.metadata))


async def test_models_match_the_migrations(db_engine: AsyncEngine) -> None:
    """The database built by the migrations must match the Python models exactly.

    If this fails, a model was changed without a migration (or the other way
    round). Fix it with: make migration name="describe your change"
    """
    async with db_engine.connect() as connection:
        differences = await connection.run_sync(_differences)

    assert differences == []
