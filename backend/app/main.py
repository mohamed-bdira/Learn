"""Application entry point.

create_app() is an app factory: each caller (the server, every test) builds
its own app with its own settings. Run it with:
    uvicorn --factory app.main:create_app
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis

from app.api import health
from app.core.config import Settings, get_settings
from app.core.database import create_engine


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Startup: open shared resources once per process.
        app.state.db_engine = create_engine(settings)
        app.state.redis = Redis.from_url(str(settings.redis_url))

        yield
        # Shutdown: close them so connections are not left hanging.
        await app.state.db_engine.dispose()
        await app.state.redis.aclose()

    app = FastAPI(
        title="Learn API",
        version="0.1.0",
        lifespan=lifespan,
        # Interactive docs only outside production.
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None,
        openapi_url=None if settings.environment == "production" else "/openapi.json",
    )
    app.include_router(health.router)
    return app
