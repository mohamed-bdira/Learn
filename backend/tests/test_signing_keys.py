"""The provider's public keys: downloaded once, kept, and fetched again when the
provider starts signing with a new key (key rotation)."""

import httpx
import pytest

from app.auth.tokens import InvalidToken, JwksCache, TokenVerifier
from tests.tokens import AUDIENCE, ISSUER, FakeProvider


class KeyServer:
    """Serves whichever provider's keys it currently holds, and counts downloads."""

    def __init__(self, provider: FakeProvider) -> None:
        self.provider = provider
        self.downloads = 0

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.downloads += 1
        return httpx.Response(200, json=self.provider.jwks())


def make_verifier(server: KeyServer, min_refresh_seconds: float = 60) -> TokenVerifier:
    http = httpx.AsyncClient(transport=httpx.MockTransport(server.handle))
    keys = JwksCache("https://sign-in.test/jwks", http, min_refresh_seconds=min_refresh_seconds)
    return TokenVerifier(ISSUER, AUDIENCE, keys)


async def test_keys_are_downloaded_once_not_on_every_request() -> None:
    provider = FakeProvider()
    server = KeyServer(provider)
    verifier = make_verifier(server)

    for _ in range(5):
        await verifier.verify(provider.token())

    assert server.downloads == 1


async def test_a_new_key_from_the_provider_is_picked_up() -> None:
    old, new = FakeProvider(key_id="2026-11"), FakeProvider(key_id="2026-12")
    server = KeyServer(old)
    verifier = make_verifier(server, min_refresh_seconds=0)
    await verifier.verify(old.token())

    server.provider = new  # the provider rotates its key
    identity = await verifier.verify(new.token(email="bob@example.com"))

    assert identity.email == "bob@example.com"
    assert server.downloads == 2


async def test_unknown_keys_do_not_trigger_a_download_storm() -> None:
    provider = FakeProvider()
    server = KeyServer(provider)
    verifier = make_verifier(server)
    await verifier.verify(provider.token())

    stranger = FakeProvider(key_id="made-up")
    for _ in range(5):
        with pytest.raises(InvalidToken):
            await verifier.verify(stranger.token())

    assert server.downloads == 1  # at most one refresh a minute


async def test_an_unreachable_key_server_refuses_the_token() -> None:
    def down(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    http = httpx.AsyncClient(transport=httpx.MockTransport(down))
    verifier = TokenVerifier(ISSUER, AUDIENCE, JwksCache("https://sign-in.test/jwks", http))

    with pytest.raises(InvalidToken):
        await verifier.verify(FakeProvider().token())
