"""Application entry point.

create_app() is an app factory: each caller (the server, every test) builds
its own app with its own settings. Run it with:
    uvicorn --factory app.main:create_app
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from arq.connections import ArqRedis
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api import documents, health, me, members
from app.auth.tokens import JwksCache, TokenVerifier
from app.core.config import Settings, get_settings
from app.core.database import create_engine
from app.jobs import ArqJobQueue
from app.storage import LocalFileStore

logger = logging.getLogger(__name__)


def create_token_verifier(settings: Settings, http: httpx.AsyncClient) -> TokenVerifier | None:
    if not (settings.oidc_issuer and settings.oidc_audience and settings.oidc_jwks_url):
        logger.warning("Sign-in is not configured: requests that need it will get 401")
        return None
    keys = JwksCache(str(settings.oidc_jwks_url), http)
    return TokenVerifier(settings.oidc_issuer, settings.oidc_audience, keys)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Startup: open shared resources once per process.
        app.state.db_engine = create_engine(settings)
        app.state.session_factory = async_sessionmaker(app.state.db_engine, expire_on_commit=False)
        # One Redis client for both the readiness check and the job queue. ArqRedis
        # is a Redis client with arq's job methods added; it connects on first use.
        app.state.redis = ArqRedis.from_url(str(settings.redis_url))
        app.state.job_queue = ArqJobQueue(app.state.redis)
        app.state.http = httpx.AsyncClient(timeout=5.0)
        app.state.token_verifier = create_token_verifier(settings, app.state.http)
        app.state.file_store = LocalFileStore(settings.storage_dir)

        yield
        # Shutdown: close them so connections are not left hanging.
        await app.state.db_engine.dispose()
        await app.state.redis.aclose()
        await app.state.http.aclose()

    app = FastAPI(
        title="Learn API",
        version="0.1.0",
        lifespan=lifespan,
        # Interactive docs only outside production.
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None,
        openapi_url=None if settings.environment == "production" else "/openapi.json",
    )
    app.state.settings = settings
    app.include_router(health.router)
    app.include_router(me.router, prefix="/api")
    app.include_router(members.router, prefix="/api")
    app.include_router(documents.router, prefix="/api")
    return app
