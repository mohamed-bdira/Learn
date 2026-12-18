import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAt, UUIDPrimaryKey


class DocumentStatus(StrEnum):
    """Where a document is in its journey. Steps 2.2 to 2.4 move it along."""

    UPLOADED = "uploaded"  # the file is stored; nothing has read it yet
    PROCESSING = "processing"  # a worker is reading it (step 2.2)
    READY = "ready"  # its text is extracted and searchable
    FAILED = "failed"  # processing gave up; the file is still kept


class Document(UUIDPrimaryKey, CreatedAt, Base):
    """An uploaded file. The row describes it; the bytes live in file storage."""

    __tablename__ = "documents"
    __table_args__ = (
        # The same file twice in one tenant is almost always a mistake. The database
        # refuses it even if the API's own check (Exercise 7) is missing or races.
        UniqueConstraint("tenant_id", "sha256"),
        CheckConstraint("size_bytes > 0", name="size_positive"),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="sha256_format"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    # SET NULL: removing a person keeps the documents they uploaded.
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    filename: Mapped[str] = mapped_column(String(255))  # shown to people, never used as a path
    content_type: Mapped[str] = mapped_column(String(100))  # what we detected, not what was claimed
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))  # the file's fingerprint
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)  # where the bytes are
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(
            DocumentStatus,
            name="document_status",
            values_callable=lambda statuses: [s.value for s in statuses],
        ),
        default=DocumentStatus.UPLOADED,
    )
    # Set by the worker (step 2.2): when processing finished, and why it failed.
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(String(500))  # shown to people: no internals
