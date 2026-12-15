"""A fake sign-in provider for tests: it makes real, signed tokens with a key
that only the tests know.

Run it on its own to print a token and what is inside it:
    make token
"""

import json
import time
import uuid
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.models import User

ISSUER = "https://sign-in.test"
AUDIENCE = "learn-api"


class FakeProvider:
    """Plays the role of Google: holds a private key, signs tokens, and publishes
    the matching public key."""

    def __init__(self, key_id: str = "test-key-1") -> None:
        self.key_id = key_id
        self._private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def jwks(self) -> dict[str, Any]:
        """The public keys, in the JSON format providers publish them in."""
        public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self._private_key.public_key()))
        public.update(kid=self.key_id, use="sig", alg="RS256")
        return {"keys": [public]}

    def token(
        self,
        subject: str | None = None,
        email: str = "ana@example.com",
        *,
        expires_in: int = 300,
        algorithm: str = "RS256",
        **claims: Any,
    ) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": subject or f"subject-{uuid.uuid4().hex[:8]}",
            "email": email,
            "email_verified": True,
            "name": "Ana Silva",
            "iat": now,
            "exp": now + expires_in,
        }
        payload.update(claims)  # tests override any claim, e.g. aud="another-app"
        return jwt.encode(
            payload, self._private_key, algorithm=algorithm, headers={"kid": self.key_id}
        )

    def token_for(self, user: User, **claims: Any) -> str:
        return self.token(subject=user.oidc_subject, email=user.email, **claims)


if __name__ == "__main__":
    token = FakeProvider().token()
    print("A token (three parts separated by dots: header.payload.signature):\n")
    print(token)
    print("\nThe header and payload are only base64, not encrypted. Anyone can read them:\n")
    print(json.dumps(jwt.get_unverified_header(token), indent=2))
    print(json.dumps(jwt.decode(token, options={"verify_signature": False}), indent=2))
