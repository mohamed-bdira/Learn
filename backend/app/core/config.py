"""Application settings, read from environment variables.

Twelve-factor rule: configuration that changes between environments (local,
staging, production) lives in the environment, never in the code. Pydantic
validates every value at startup, so a missing or malformed setting stops the
app immediately instead of failing later on a real request.
"""

from functools import lru_cache
from typing import Literal

from pydantic import HttpUrl, PostgresDsn, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Literal["local", "test", "staging", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    database_url: PostgresDsn
    redis_url: RedisDsn

    # How long a readiness check may take before it counts as failed.
    readiness_timeout_seconds: float = 2.0

    # Sign-in (step 1.4). The API accepts only tokens signed by this provider, made
    # for this API. Left empty, every request that needs sign-in is refused.
    oidc_issuer: str | None = None  # who issues the tokens, e.g. https://accounts.google.com
    oidc_audience: str | None = None  # who the tokens are for: our client id at the provider
    oidc_jwks_url: HttpUrl | None = None  # where the provider publishes its public keys


@lru_cache
def get_settings() -> Settings:
    """Return the settings, built once and reused (also easy to override in tests)."""
    return Settings()  # values come from the environment
