import asyncio
import os
import tempfile
from pathlib import Path

from app.storage.base import FileNotFound, check_key


class LocalFileStore:
    """Keeps files in a folder on this computer. For local development and tests.

    Disk work blocks, so each method runs it in a worker thread (asyncio.to_thread):
    the API keeps answering other requests while a file is written.
    """

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / check_key(key)).resolve()
        # check_key already refuses "..", but checking the final path too costs
        # nothing: two locks on the same door.
        if not path.is_relative_to(self.root):
            raise FileNotFound(key)
        return path

    async def put(self, key: str, data: bytes) -> None:
        await asyncio.to_thread(self._write, self._path(key), data)

    async def get(self, key: str) -> bytes:
        try:
            return await asyncio.to_thread(self._path(key).read_bytes)
        except FileNotFoundError:
            raise FileNotFound(key) from None

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._path(key).unlink, missing_ok=True)

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temporary file, then rename it into place. A crash halfway
        # leaves a stray temporary file, never a half-written document.
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(data)
        os.replace(tmp.name, path)
