"""Health endpoints.

- /healthz (liveness): is the process running? Never touches dependencies, so a
  database outage does not make the platform restart healthy containers.
- /readyz (readiness): can this instance serve traffic right now? Checks every
  dependency; the platform stops routing requests here while it returns 503.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Depends, Request, Response, status

from app.core.config import Settings, get_settings
from app.core.database import ping_database

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])

# A readiness check is an async function that raises if its dependency is unhealthy.
ReadinessCheck = Callable[[], Awaitable[None]]


def get_readiness_checks(request: Request) -> dict[str, ReadinessCheck]:
    """The dependencies /readyz verifies, by name.

    It is a FastAPI dependency, so tests can swap in fake checks with
    app.dependency_overrides.
    """
    engine = request.app.state.db_engine
    redis = request.app.state.redis
    return {
        "database": lambda: ping_database(engine),
        "redis": lambda: redis.ping(),
    }


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(
    response: Response,
    checks: dict[str, ReadinessCheck] = Depends(get_readiness_checks),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> dict[str, object]:
    results: dict[str, str] = {}
    for name, check in checks.items():
        try:
            await asyncio.wait_for(check(), timeout=settings.readiness_timeout_seconds)
            results[name] = "ok"
        except Exception:
            # Log the details for operators; never send them to the client.
            logger.exception("Readiness check failed: %s", name)
            results[name] = "failed"

    ready = all(result == "ok" for result in results.values())
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok" if ready else "unavailable", "checks": results}
