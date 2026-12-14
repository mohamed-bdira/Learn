from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAt, UUIDPrimaryKey


class Tenant(UUIDPrimaryKey, CreatedAt, Base):
    """An organization using the product. Every piece of customer data belongs to one."""

    __tablename__ = "tenants"
    __table_args__ = (
        # Slugs appear in URLs: lowercase letters, digits and single hyphens, 3 to 63 long.
        CheckConstraint(
            r"slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND length(slug) >= 3", name="slug_format"
        ),
    )

    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(63), unique=True)
