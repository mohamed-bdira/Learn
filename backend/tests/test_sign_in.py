"""Sign-in: the API accepts only valid tokens from our provider, made for us.

Each "refused" test is one way an attacker (or a bug) could try to get in.
"""

from typing import Any

import httpx
import jwt
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_token_verifier
from app.models import User
from tests.factories import make_user
from tests.tokens import ISSUER, FakeProvider


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def count_users(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(User)) or 0


# --- Accepted ---


async def test_a_valid_token_signs_in_and_creates_the_user(
    api: httpx.AsyncClient, provider: FakeProvider, db_session: AsyncSession
) -> None:
    response = await api.get("/api/me", headers=bearer(provider.token(email="Ana@Example.com")))

    assert response.status_code == 200
    assert response.json()["email"] == "ana@example.com"  # stored lowercase
    assert await count_users(db_session) == 1


async def test_signing_in_again_finds_the_same_user(
    api: httpx.AsyncClient, provider: FakeProvider, db_session: AsyncSession
) -> None:
    first = await api.get("/api/me", headers=bearer(provider.token(subject="ana-123")))
    second = await api.get("/api/me", headers=bearer(provider.token(subject="ana-123")))

    assert first.json()["id"] == second.json()["id"]
    assert await count_users(db_session) == 1


# --- Refused: no token, or a broken one ---


async def test_no_token_is_refused(api: httpx.AsyncClient) -> None:
    response = await api.get("/api/me")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_a_token_that_is_not_a_jwt_is_refused(api: httpx.AsyncClient) -> None:
    response = await api.get("/api/me", headers=bearer("not-a-token"))

    assert response.status_code == 401


# --- Refused: a forged or changed token ---


async def test_a_token_signed_by_another_key_is_refused(api: httpx.AsyncClient) -> None:
    # Same key id, but a different private key: an attacker's own key.
    forger = FakeProvider(key_id="test-key-1")

    response = await api.get("/api/me", headers=bearer(forger.token()))

    assert response.status_code == 401


async def test_a_token_whose_content_was_changed_is_refused(
    api: httpx.AsyncClient, provider: FakeProvider
) -> None:
    header, _payload, signature = provider.token(email="ana@example.com").split(".")
    _, forged_payload, _ = provider.token(email="admin@example.com").split(".")
    tampered = f"{header}.{forged_payload}.{signature}"  # new content, old signature

    response = await api.get("/api/me", headers=bearer(tampered))

    assert response.status_code == 401


async def test_an_unsigned_token_is_refused(api: httpx.AsyncClient) -> None:
    unsigned = jwt.encode({"iss": ISSUER, "sub": "x"}, key="", algorithm="none")

    response = await api.get("/api/me", headers=bearer(unsigned))

    assert response.status_code == 401


async def test_a_token_signed_with_a_shared_secret_is_refused(api: httpx.AsyncClient) -> None:
    forged = jwt.encode(
        {"iss": ISSUER, "sub": "x"},
        key="a-secret-the-attacker-chose-32-bytes!",
        algorithm="HS256",
        headers={"kid": "test-key-1"},
    )

    response = await api.get("/api/me", headers=bearer(forged))

    assert response.status_code == 401


# --- Refused: a real token, but not for us, or not any more ---


@pytest.mark.parametrize(
    "claims",
    [
        pytest.param({"expires_in": -120}, id="expired"),
        pytest.param({"aud": "another-app"}, id="made for another app"),
        pytest.param({"iss": "https://evil.example"}, id="from another provider"),
        pytest.param({"email": None}, id="no email"),
    ],
)
async def test_a_signed_but_unacceptable_token_is_refused(
    api: httpx.AsyncClient, provider: FakeProvider, claims: dict[str, Any]
) -> None:
    response = await api.get("/api/me", headers=bearer(provider.token(**claims)))

    assert response.status_code == 401


# --- Refused: a valid token, but we won't create an account from it ---


async def test_an_unverified_email_cannot_create_an_account(
    api: httpx.AsyncClient, provider: FakeProvider, db_session: AsyncSession
) -> None:
    response = await api.get("/api/me", headers=bearer(provider.token(email_verified=False)))

    assert response.status_code == 403
    assert await count_users(db_session) == 0


async def test_an_email_used_by_another_sign_in_is_not_taken_over(
    api: httpx.AsyncClient, provider: FakeProvider, db_session: AsyncSession
) -> None:
    db_session.add(make_user(email="ana@example.com", issuer=ISSUER))
    await db_session.flush()

    # A different person (another subject) claims the same email.
    response = await api.get(
        "/api/me", headers=bearer(provider.token(subject="someone-else", email="ana@example.com"))
    )

    assert response.status_code == 403
    assert await count_users(db_session) == 1


async def test_without_sign_in_settings_everyone_is_refused(
    api: httpx.AsyncClient, api_app: FastAPI, provider: FakeProvider
) -> None:
    api_app.dependency_overrides[get_token_verifier] = lambda: None  # nothing configured

    response = await api.get("/api/me", headers=bearer(provider.token()))

    assert response.status_code == 401
