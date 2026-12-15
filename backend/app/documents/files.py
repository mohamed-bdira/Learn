"""Checks on an uploaded file, before we keep it.

Never trust what the browser says about a file: its name and its type are
whatever the sender typed. We look at the bytes themselves instead.
"""

import hashlib
import re
import unicodedata

# The first bytes of each file type we accept ("magic numbers"). A PDF always
# starts with %PDF-, whatever its name says. Renaming virus.exe to virus.pdf
# doesn't change its first bytes, so it is refused.
SIGNATURES: list[tuple[bytes, str]] = [
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"II*\x00", "image/tiff"),  # TIFF, little-endian (scanners often make these)
    (b"MM\x00*", "image/tiff"),  # TIFF, big-endian
]

MAX_FILENAME_LENGTH = 255


def detect_content_type(data: bytes) -> str | None:
    """The file's real type, from its first bytes, or None if we don't accept it."""
    for signature, content_type in SIGNATURES:
        if data.startswith(signature):
            return content_type
    return None


def fingerprint(data: bytes) -> str:
    """The file's SHA-256 fingerprint, as 64 hexadecimal characters.

    Two files with the same fingerprint are the same file, byte for byte.
    """
    return hashlib.sha256(data).hexdigest()


def clean_filename(name: str | None) -> str:
    """A filename that is safe to store and show.

    Only for showing: files are stored under a key we make, never under this name.
    """
    # Keep only the last part: "C:\\Users\\ana\\invoice.pdf" or "../../x.pdf" -> "x.pdf".
    name = re.split(r"[\\/]", name or "")[-1]
    # Remove invisible control characters (like a line break hidden in a name).
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C").strip()
    return name[:MAX_FILENAME_LENGTH] or "document"
