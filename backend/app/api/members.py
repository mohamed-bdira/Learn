"""A tenant's members: who belongs to it, with which role.

Each endpoint states the lowest role it needs. The queries need no tenant filter
for safety: row-level security already limits them to the tenant in the URL. We
still write the filter, so the code says what it means.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import TenantAccess, get_session, require_role
from app.models import Membership, Role, User

router = APIRouter(prefix="/tenants/{tenant_id}/members", tags=["members"])


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    name: str
    role: Role


@router.get("")
async def list_members(
    access: TenantAccess = Depends(require_role(Role.VIEWER)),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[MemberOut]:
    rows = await session.execute(
        select(User.id, User.email, User.name, Membership.role)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.tenant_id == access.tenant_id)
        .order_by(User.email)
    )
    return [
        MemberOut(user_id=user_id, email=email, name=name, role=role)
        for user_id, email, name, role in rows
    ]


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    user_id: uuid.UUID,
    access: TenantAccess = Depends(require_role(Role.ADMIN)),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> Response:
    if user_id == access.user.id:
        # Otherwise the last admin could lock everyone out of the tenant.
        raise HTTPException(status.HTTP_409_CONFLICT, detail="You cannot remove yourself")
    membership = await session.get(Membership, (access.tenant_id, user_id))
    if membership is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Member not found")
    await session.delete(membership)
    await session.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
