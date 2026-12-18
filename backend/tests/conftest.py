import asyncio
import os
import subprocess
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import asyncpg
import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

# Tests always use their own database, learn_test, and rebuild it on every run, so
# they can never wipe your local data. Override with TEST_DATABASE_URL if needed.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://learn:learn@localhost:5432/learn_test"
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("ENVIRONMENT", "test")

from app.api.deps import get_session, get_token_verifier
from app.api.documents import get_file_store, get_job_queue
from app.auth.tokens import JwksCache, TokenVerifier
from app.core.config import Settings
from app.core.database import create_engine
from app.db.after_commit import run_after_commit
from app.documents.processing import SessionFactory
from app.main import create_app
from app.storage import LocalFileStore
from tests.tokens import AUDIENCE, ISSUER, FakeProvider


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-exercises",
        action="store_true",
        help="Also run the learning exercises' tests (tests marked 'exercise').",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--run-exercises"):
        return
    skip = pytest.mark.skip(reason="exercise: run with --run-exercises once you solve it")
    for item in items:
        if "exercise" in item.keywords:
            item.add_marker(skip)


async def _recreate_database(url: str) -> None:
    *server, name = url.rsplit("/", 1)
    conn = await asyncpg.connect(f"{server[0]}/postgres")
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{name}"')
    finally:
        await conn.close()


def _alembic(*args: str) -> None:
    result = subprocess.run(["alembic", *args], capture_output=True, text=True)
    if result.returncode != 0:
        pytest.exit(f"alembic {' '.join(args)} failed:\n{result.stderr}", returncode=1)


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    """Once per test run: build learn_test from nothing with the migrations.

    It also undoes every migration and applies them again, which proves each
    one can be rolled back, as a production rollback would need.
    """
    asyncio.run(_recreate_database(os.environ["DATABASE_URL"]))
    _alembic("upgrade", "head")
    _alembic("downgrade", "base")
    _alembic("upgrade", "head")


@pytest.fixture
def settings() -> Settings:
    return Settings()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    # Using TestClient as a context manager runs the app's startup and shutdown.
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def db_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_engine(Settings())
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def db_connection(db_engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    """One database connection per test, inside a transaction that is rolled back
    at the end, so every test starts from the same empty tables, and tests can
    never affect each other."""
    async with db_engine.connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()


def _session_on(connection: AsyncConnection) -> AsyncSession:
    return AsyncSession(
        bind=connection,
        expire_on_commit=False,
        # A commit() inside the test becomes a savepoint inside the outer transaction.
        join_transaction_mode="create_savepoint",
    )


async def reset_tenant(session: AsyncSession) -> None:
    """Undo what set_tenant() and act_as_user() did, so the test continues as the
    table owner. (SET LOCAL lasts until the outer transaction ends, which in tests
    is the end of the test.)"""
    await session.execute(text("RESET ROLE"))
    await session.execute(text("SELECT set_config('app.tenant_id', '', true)"))
    await session.execute(text("SELECT set_config('app.user_id', '', true)"))


@pytest_asyncio.fixture(loop_scope="session")
async def db_session(db_connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    """A database session whose changes are thrown away after each test."""
    session = _session_on(db_connection)
    try:
        yield session
    finally:
        await session.close()


@pytest.fixture
def sessions(db_connection: AsyncConnection) -> SessionFactory:
    """Like the worker's session factory: each call gives a new session, here on
    the test's connection, so what the worker saves is rolled back after the test."""
    return lambda: _session_on(db_connection)


class RecordingJobQueue:
    """A job queue that only remembers what was put on it, for tests to check."""

    def __init__(self) -> None:
        self.jobs: list[tuple[str, dict[str, Any]]] = []

    async def enqueue(self, function: str, **arguments: Any) -> None:
        self.jobs.append((function, arguments))


@pytest.fixture
def job_queue() -> RecordingJobQueue:
    return RecordingJobQueue()


@pytest.fixture(scope="session")
def provider() -> FakeProvider:
    """The fake sign-in provider that tests make tokens with."""
    return FakeProvider()


@pytest.fixture
def token_verifier(provider: FakeProvider) -> TokenVerifier:
    """A verifier that trusts the fake provider. Its key download never leaves the
    process: MockTransport answers it with the provider's public keys."""
    http = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=provider.jwks()))
    )
    return TokenVerifier(ISSUER, AUDIENCE, JwksCache("https://sign-in.test/jwks", http))


@pytest.fixture
def file_store(tmp_path: Path) -> LocalFileStore:
    """File storage in a fresh temporary folder for each test."""
    return LocalFileStore(tmp_path / "files")


@pytest.fixture
def api_app(
    settings: Settings,
    db_session: AsyncSession,
    token_verifier: TokenVerifier,
    file_store: LocalFileStore,
    job_queue: RecordingJobQueue,
) -> FastAPI:
    """The app the api client talks to. It shares the test's database transaction,
    so what the API writes is rolled back too, and the test can look at it."""
    app = create_app(settings)

    async def test_session() -> AsyncIterator[AsyncSession]:
        yield db_session
        # A request may switch the transaction to app_user and a tenant. Switch
        # back, so the test itself continues as the table owner.
        await reset_tenant(db_session)
        # The request succeeded: in the real app, this is where the commit happens.
        await run_after_commit(db_session)

    app.dependency_overrides[get_session] = test_session
    app.dependency_overrides[get_token_verifier] = lambda: token_verifier
    app.dependency_overrides[get_file_store] = lambda: file_store
    app.dependency_overrides[get_job_queue] = lambda: job_queue
    return app


@pytest_asyncio.fixture(loop_scope="session")
async def api(api_app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """An HTTP client that calls the API in-process, without a real server."""
    transport = httpx.ASGITransport(app=api_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
