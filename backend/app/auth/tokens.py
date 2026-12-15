"""Check sign-in tokens (JWTs) from our OpenID Connect provider.

We never see passwords. The provider (Google, for example) checks who the person
is, then gives them a token: a small JSON document, signed with the provider's
private key. On every request the API checks that token:

1. The signature: it was made with the provider's key, so nobody changed it.
   We check it with the provider's PUBLIC keys, which it publishes at a URL (the
   JWKS, "JSON Web Key Set"). Anyone can read them; only the provider can sign.
2. The claims (the fields inside): who issued it (iss), who it is for (aud),
   and when it expires (exp). A real token for another app, or an old one, is
   refused too.

See docs/learning/phase-1.md, step 1.4, and docs/adr/0005-authentication.md.
"""

import asyncio
import time
from dataclasses import dataclass
from typing import Any

import httpx
import jwt

# The only signing algorithm we accept. A token says which algorithm it used,
# but we never let the token choose: "none" (no signature) and HS256 (a shared
# secret) are classic ways to forge tokens.
ALLOWED_ALGORITHMS = ["RS256"]

# Clocks on different servers differ a little; accept that much difference.
CLOCK_LEEWAY_SECONDS = 30


class InvalidToken(Exception):
    """The token cannot be trusted. The message is for our logs, never for the client."""


@dataclass(frozen=True)
class Identity:
    """Who the provider says the person is, read from a checked token."""

    issuer: str  # the provider
    subject: str  # the provider's permanent id for the person
    email: str
    email_verified: bool
    name: str


class JwksCache:
    """The provider's public keys, fetched over HTTPS and kept for a while.

    Fetching them on every request would be slow, so we keep them for ttl_seconds.
    Providers change keys from time to time (key rotation): a token signed with a
    key we don't know yet makes us fetch the keys again, at most once a minute.
    """

    def __init__(
        self,
        url: str,
        http: httpx.AsyncClient,
        ttl_seconds: float = 3600,
        min_refresh_seconds: float = 60,
    ) -> None:
        self._url = url
        self._http = http
        self._ttl = ttl_seconds
        self._min_refresh = min_refresh_seconds
        self._keys: dict[str, jwt.PyJWK] = {}
        self._fetched_at: float | None = None
        self._lock = asyncio.Lock()  # many requests at once must not all fetch

    async def get(self, key_id: str) -> jwt.PyJWK:
        if self._is_stale() or (key_id not in self._keys and self._may_refresh()):
            await self._refresh()
        try:
            return self._keys[key_id]
        except KeyError:
            raise InvalidToken(f"unknown signing key {key_id!r}") from None

    def _age(self) -> float:
        return float("inf") if self._fetched_at is None else time.monotonic() - self._fetched_at

    def _is_stale(self) -> bool:
        return self._age() > self._ttl

    def _may_refresh(self) -> bool:
        return self._age() > self._min_refresh

    async def _refresh(self) -> None:
        seen = self._fetched_at
        async with self._lock:
            if self._fetched_at != seen:
                return  # another request refreshed the keys while we waited
            try:
                response = await self._http.get(self._url)
                response.raise_for_status()
                key_set = jwt.PyJWKSet.from_dict(response.json())
            except (httpx.HTTPError, ValueError, jwt.PyJWTError) as error:
                raise InvalidToken(f"cannot load signing keys: {error}") from error
            self._keys = {key.key_id: key for key in key_set.keys if key.key_id}
            self._fetched_at = time.monotonic()


class TokenVerifier:
    """Turns a token into an Identity, or raises InvalidToken."""

    def __init__(self, issuer: str, audience: str, keys: JwksCache) -> None:
        self._issuer = issuer
        self._audience = audience
        self._keys = keys

    async def verify(self, token: str) -> Identity:
        # 1. Read the header (not trusted yet) to learn which key signed it.
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as error:
            raise InvalidToken(f"malformed token: {error}") from error
        if header.get("alg") not in ALLOWED_ALGORITHMS:
            raise InvalidToken(f"algorithm {header.get('alg')!r} is not allowed")
        key_id = header.get("kid")
        if not isinstance(key_id, str):
            raise InvalidToken("token has no key id")
        key = await self._keys.get(key_id)

        # 2. Check the signature and the claims. Any failure raises.
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                key=key,
                algorithms=ALLOWED_ALGORITHMS,
                issuer=self._issuer,
                audience=self._audience,
                leeway=CLOCK_LEEWAY_SECONDS,
                options={"require": ["iss", "aud", "sub", "exp", "iat"]},
            )
        except jwt.PyJWTError as error:
            raise InvalidToken(f"rejected: {error}") from error

        # 3. Read who the person is.
        email = claims.get("email")
        if not isinstance(email, str) or "@" not in email:
            raise InvalidToken("token has no email")
        name = claims.get("name")
        return Identity(
            issuer=claims["iss"],
            subject=str(claims["sub"]),
            email=email.lower(),
            email_verified=claims.get("email_verified") is True,
            name=name if isinstance(name, str) and name else email,
        )
