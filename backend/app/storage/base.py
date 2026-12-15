import re
from typing import Protocol

# Keys are made by our code, never taken from a user: lowercase letters, digits,
# hyphens, and slashes between parts. Anything else (like "..") is refused.
KEY_PATTERN = re.compile(r"^[a-z0-9-]+(/[a-z0-9-]+)*$")


class InvalidKey(ValueError):
    """A key that doesn't match KEY_PATTERN."""


class FileNotFound(LookupError):
    """No file is stored under this key."""


def check_key(key: str) -> str:
    if not KEY_PATTERN.fullmatch(key) or len(key) > 500:
        raise InvalidKey(f"Invalid storage key: {key!r}")
    return key


class FileStore(Protocol):
    """What any file storage must offer. A Protocol is a promise about methods:
    any class with these three methods counts as a FileStore."""

    async def put(self, key: str, data: bytes) -> None:
        """Store data under key, replacing what was there."""
        ...

    async def get(self, key: str) -> bytes:
        """Return the data stored under key, or raise FileNotFound."""
        ...

    async def delete(self, key: str) -> None:
        """Remove the data under key. Removing a missing key is not an error."""
        ...
