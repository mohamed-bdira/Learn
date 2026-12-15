"""The signed-in user, and the workspaces (tenants) they belong to."""

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.db.tenancy import act_as_user
from app.models import Membership, Role, Tenant, User

router = APIRouter(tags=["me"])


class WorkspaceOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    role: Role


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    workspaces: list[WorkspaceOut]


@router.get("/me")
async def read_me(
    user: User = Depends(get_current_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> MeOut:
    # From here on, row-level security shows only this user's own memberships and
    # their tenants (migration 0005). The filter on user_id says what we mean.
    await act_as_user(session, user.id)
    rows = await session.execute(
        select(Tenant.id, Tenant.name, Tenant.slug, Membership.role)
        .join(Membership, Membership.tenant_id == Tenant.id)
        .where(Membership.user_id == user.id)
        .order_by(Tenant.name)
    )
    return MeOut(
        id=user.id,
        email=user.email,
        name=user.name,
        workspaces=[
            WorkspaceOut(id=tenant_id, name=name, slug=slug, role=role)
            for tenant_id, name, slug, role in rows
        ],
    )
