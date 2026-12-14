"""Exercise 2: add a last_login_at column to users, with a migration.

Instructions: docs/learning/phase-1.md, step 1.2. Run with:
    make exercises
The test tests/test_migrations.py must also keep passing (make test).
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from tests.factories import make_user

pytestmark = pytest.mark.exercise


async def test_a_new_user_has_never_logged_in(db_session: AsyncSession) -> None:
    db_session.add(make_user())
    await db_session.flush()
    db_session.expunge_all()

    user = await db_session.scalar(select(User))
    assert user is not None
    assert user.last_login_at is None  # type: ignore[attr-defined]


async def test_last_login_is_stored_with_its_time_zone(db_session: AsyncSession) -> None:
    logged_in = datetime(2026, 12, 14, 9, 30, tzinfo=UTC)
    user = make_user()
    user.last_login_at = logged_in  # type: ignore[attr-defined]
    db_session.add(user)
    await db_session.flush()
    db_session.expunge_all()

    stored = await db_session.scalar(select(User))
    assert stored is not None
    assert stored.last_login_at == logged_in  # type: ignore[attr-defined]
