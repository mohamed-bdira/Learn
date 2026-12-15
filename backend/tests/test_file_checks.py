"""Checks on uploaded files, and the local file storage."""

from pathlib import Path

import pytest

from app.documents.files import clean_filename, detect_content_type, fingerprint
from app.storage import FileNotFound, InvalidKey, LocalFileStore


@pytest.mark.parametrize(
    ("start", "expected"),
    [
        (b"%PDF-1.4", "application/pdf"),
        (b"\x89PNG\r\n\x1a\n", "image/png"),
        (b"\xff\xd8\xff\xe0", "image/jpeg"),
        (b"II*\x00", "image/tiff"),
        (b"MM\x00*", "image/tiff"),
        (b"MZ\x90\x00", None),  # a Windows program
        (b"<html>", None),
        (b"", None),
    ],
)
def test_the_type_is_read_from_the_first_bytes(start: bytes, expected: str | None) -> None:
    assert detect_content_type(start + b"the rest of the file") == expected


def test_the_fingerprint_is_sha256_in_hexadecimal() -> None:
    assert fingerprint(b"abc") == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("invoice.pdf", "invoice.pdf"),
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\ana\\contract.pdf", "contract.pdf"),
        ("bad\nname.pdf", "badname.pdf"),
        ("  spaced.pdf  ", "spaced.pdf"),
        ("", "document"),
        (None, "document"),
        ("../", "document"),
        ("a" * 300, "a" * 255),
    ],
)
def test_filenames_are_cleaned(given: str | None, expected: str) -> None:
    assert clean_filename(given) == expected


async def test_the_local_store_keeps_and_removes_files(tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path)

    await store.put("tenants/a1/documents/b2", b"hello")
    assert await store.get("tenants/a1/documents/b2") == b"hello"

    await store.delete("tenants/a1/documents/b2")
    with pytest.raises(FileNotFound):
        await store.get("tenants/a1/documents/b2")
    await store.delete("tenants/a1/documents/b2")  # deleting twice is fine


@pytest.mark.parametrize("key", ["../outside", "/etc/passwd", "a/../../b", "A/B", "a//b", ""])
async def test_the_local_store_refuses_keys_that_could_escape_its_folder(
    tmp_path: Path, key: str
) -> None:
    store = LocalFileStore(tmp_path / "files")

    with pytest.raises(InvalidKey):
        await store.put(key, b"x")
    assert not (tmp_path / "outside").exists()
