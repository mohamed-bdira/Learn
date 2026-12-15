"""Exercise 4: record when a user last signed in, at most every 15 minutes.

Instructions: docs/learning/phase-1.md, step 1.4. You write the body of
record_login() in backend/app/auth/users.py. Run with:
    make exercises
"""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.users import LOGIN_UPDATE_INTERVAL, record_login
from app.models import User
from tests.factories import make_user
from tests.tokens import FakeProvider

pytestmark = pytest.mark.exercise

NOON = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def test_a_first_sign_in_is_recorded() -> None:
    user = make_user()  # last_login_at is None: never signed in

    record_login(user, NOON)

    assert user.last_login_at == NOON


def test_a_recent_sign_in_is_not_written_again() -> None:
    user = make_user()
    user.last_login_at = NOON

    record_login(user, NOON + timedelta(minutes=5))

    assert user.last_login_at == NOON  # unchanged: saves a database write


def test_an_old_sign_in_is_updated() -> None:
    user = make_user()
    user.last_login_at = NOON
    later = NOON + LOGIN_UPDATE_INTERVAL

    record_login(user, later)

    assert user.last_login_at == later


async def test_signing_in_through_the_api_records_the_time(
    api: httpx.AsyncClient, provider: FakeProvider, db_session: AsyncSession
) -> None:
    before = datetime.now(UTC)

    response = await api.get("/api/me", headers={"Authorization": f"Bearer {provider.token()}"})

    assert response.status_code == 200
    user = await db_session.scalar(select(User))
    assert user is not None
    assert user.last_login_at is not None
    assert user.last_login_at >= before
