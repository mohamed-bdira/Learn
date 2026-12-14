from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAt, UUIDPrimaryKey


class User(UUIDPrimaryKey, CreatedAt, Base):
    """A person. One user can belong to several tenants, through memberships."""

    __tablename__ = "users"
    __table_args__ = (
        # The sign-in provider (issuer) and its id for the person (subject) identify
        # a user. We never store passwords: Google or GitHub checks those for us.
        UniqueConstraint("oidc_issuer", "oidc_subject"),
        # Store emails lowercase, so Ana@x.com and ana@x.com are the same person.
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    oidc_issuer: Mapped[str] = mapped_column(String(255))
    oidc_subject: Mapped[str] = mapped_column(String(255))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
