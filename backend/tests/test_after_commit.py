"""after_commit: jobs are queued only once the data they need is saved."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.core.config import Settings
from app.db.after_commit import after_commit, run_after_commit
from app.main import create_app


class FakeSession:
    def __init__(self) -> None:
        self.info: dict[str, Any] = {}


def recorder(calls: list[str], name: str) -> Callable[[], Any]:
    async def callback() -> None:
        calls.append(name)

    return callback


async def test_callbacks_run_in_order_once() -> None:
    session, calls = FakeSession(), list[str]()
    after_commit(session, recorder(calls, "first"))  # type: ignore[arg-type]
    after_commit(session, recorder(calls, "second"))  # type: ignore[arg-type]

    await run_after_commit(session)  # type: ignore[arg-type]
    await run_after_commit(session)  # type: ignore[arg-type]

    assert calls == ["first", "second"]


async def test_a_failing_callback_does_not_stop_the_others(
    caplog: pytest.LogCaptureFixture,
) -> None:
    session, calls = FakeSession(), list[str]()

    async def broken() -> None:
        raise ConnectionError("Redis is down")

    after_commit(session, broken)  # type: ignore[arg-type]
    after_commit(session, recorder(calls, "after"))  # type: ignore[arg-type]

    await run_after_commit(session)  # type: ignore[arg-type]

    assert calls == ["after"]
    assert "after-commit callback failed" in caplog.text


def _app_with_endpoint(settings: Settings, calls: list[str], fail: bool) -> FastAPI:
    app = create_app(settings)

    @app.post("/try")
    async def endpoint(session: AsyncSession = Depends(get_session)) -> dict[str, str]:  # noqa: B008
        after_commit(session, recorder(calls, "queued"))
        if fail:
            raise HTTPException(400, "refused")
        return {"ok": "yes"}

    return app


@pytest.mark.parametrize(("fail", "expected"), [(False, ["queued"]), (True, [])])
def test_the_real_session_runs_callbacks_only_after_a_commit(
    settings: Settings, fail: bool, expected: list[str]
) -> None:
    calls: list[str] = []
    with TestClient(_app_with_endpoint(settings, calls, fail)) as client:
        response = client.post("/try")

    assert response.status_code == (400 if fail else 200)
    assert calls == expected
