import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

# Defaults match docker-compose.yml, so tests run against the local stack.
os.environ.setdefault("DATABASE_URL", "postgresql://learn:learn@localhost:5432/learn")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("ENVIRONMENT", "test")

from app.core.config import Settings
from app.main import create_app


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


@pytest.fixture
def settings() -> Settings:
    return Settings()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    # Using TestClient as a context manager runs the app's startup and shutdown.
    with TestClient(create_app(settings)) as test_client:
        yield test_client
