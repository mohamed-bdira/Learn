"""The signed-in user."""

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import get_current_user
from app.models import User

router = APIRouter(tags=["me"])


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str


@router.get("/me")
async def read_me(user: User = Depends(get_current_user)) -> MeOut:  # noqa: B008
    return MeOut(id=user.id, email=user.email, name=user.name)
