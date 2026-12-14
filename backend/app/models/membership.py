import uuid
from enum import StrEnum

from sqlalchemy import Enum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAt


class Role(StrEnum):
    """What a member may do in a tenant. Checked by the API in step 1.4."""

    ADMIN = "admin"  # manage members and settings
    EDITOR = "editor"  # upload, review, ask
    VIEWER = "viewer"  # read and ask


class Membership(CreatedAt, Base):
    """Links a user to a tenant with a role. A user has at most one role per tenant."""

    __tablename__ = "memberships"

    # The pair (tenant_id, user_id) is the primary key, so the same user cannot
    # be added twice to the same tenant. ondelete="CASCADE": deleting a tenant or
    # a user removes their memberships too, never leaving orphans behind.
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[Role] = mapped_column(
        Enum(Role, name="membership_role", values_callable=lambda roles: [r.value for r in roles])
    )
