from fastapi.testclient import TestClient

from app.api.health import ReadinessCheck, get_readiness_checks


def test_healthz_reports_ok_without_touching_dependencies(client: TestClient) -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_is_ok_when_the_database_answers(client: TestClient) -> None:
    response = client.get("/readyz")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["database"] == "ok"


def test_readyz_returns_503_and_hides_details_when_a_check_fails(client: TestClient) -> None:
    async def broken() -> None:
        raise ConnectionError("secret connection string in this message")

    def fake_checks() -> dict[str, ReadinessCheck]:
        return {"database": broken}

    client.app.dependency_overrides[get_readiness_checks] = fake_checks  # type: ignore[attr-defined]

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "checks": {"database": "failed"}}
    assert "secret" not in response.text
