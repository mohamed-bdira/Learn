"""Exercise 1: add Redis to the readiness check.

Instructions: docs/learning/phase-1.md. Run with:
    uv run pytest --run-exercises tests/exercises
"""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

pytestmark = pytest.mark.exercise


def test_readyz_checks_redis(client: TestClient) -> None:
    response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json()["checks"].get("redis") == "ok"


def test_readyz_fails_when_redis_is_unreachable(settings: Settings) -> None:
    # Port 1 has nothing listening, so every Redis call fails.
    broken = settings.model_copy(update={"redis_url": "redis://localhost:1/0"})

    with TestClient(create_app(broken)) as client:
        response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "redis": "failed"}
