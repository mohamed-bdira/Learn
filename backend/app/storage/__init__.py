"""File storage: where uploaded files' bytes live.

The rest of the code only knows the FileStore interface. Locally the bytes go
to a folder on disk (LocalFileStore); in production they will go to object
storage (Phase 4), by adding a second class with the same three methods.
"""

from app.storage.base import FileNotFound, FileStore, InvalidKey
from app.storage.local import LocalFileStore

__all__ = ["FileNotFound", "FileStore", "InvalidKey", "LocalFileStore"]
