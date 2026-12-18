"""Dependencies that endpoints ask for: a database session, the signed-in user,
and their access to a tenant.

FastAPI builds these for each request. An endpoint only lists what it needs:

    async def endpoint(access: TenantAccess = Depends(require_role(Role.EDITOR))): ...

and FastAPI runs the chain: read the token, find the user, check the membership,
check the role. If any step fails, the endpoint never runs.

Status codes:
- 401 Unauthorized: we don't know who you are (no token, or a bad one).
- 403 Forbidden: we know who you are, but you may not do this.
- 404 Not Found: you are not a member of this tenant. We don't say 403 there,
  because that would confirm the tenant exists to someone outside it.
"""

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.tokens import Identity, InvalidToken, TokenVerifier
from app.auth.users import SignInRefused, find_or_create_user
from app.db.after_commit import run_after_commit
from app.db.tenancy import set_tenant
from app.models import Membership, Role, User

logger = logging.getLogger(__name__)

# Reads "Authorization: Bearer <token>". auto_error=False: we raise our own 401.
bearer = HTTPBearer(auto_error=False)

# Higher number, more rights. Each role can do everything the roles below it can.
ROLE_RANK = {Role.VIEWER: 1, Role.EDITOR: 2, Role.ADMIN: 3}


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """One database transaction per request: committed if the request succeeds,
    rolled back if it raises. Then, only after a commit, whatever the endpoint
    registered with after_commit() runs (step 2.2: putting jobs on the queue)."""
    async with request.app.state.session_factory() as session:
        async with session.begin():
            yield session
        await run_after_commit(session)


def get_token_verifier(request: Request) -> TokenVerifier | None:
    verifier: TokenVerifier | None = request.app.state.token_verifier
    return verifier


def _not_signed_in() -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        detail="Not signed in",
        headers={"WWW-Authenticate": "Bearer"},  # tells the client how to sign in
    )


async def get_identity(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),  # noqa: B008
    verifier: TokenVerifier | None = Depends(get_token_verifier),  # noqa: B008
) -> Identity:
    if credentials is None:
        raise _not_signed_in()
    if verifier is None:
        logger.error("Sign-in is not configured: set OIDC_ISSUER, OIDC_AUDIENCE, OIDC_JWKS_URL")
        raise _not_signed_in()
    try:
        return await verifier.verify(credentials.credentials)
    except InvalidToken as error:
        # The reason goes to our logs only: telling an attacker why their forged
        # token failed would help them fix it.
        logger.info("Rejected a token: %s", error)
        raise _not_signed_in() from None


async def get_current_user(
    identity: Identity = Depends(get_identity),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> User:
    try:
        return await find_or_create_user(session, identity)
    except SignInRefused as error:
        logger.warning("Refused sign-in for %s: %s", identity.subject, error)
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Sign-in refused") from None


@dataclass(frozen=True)
class TenantAccess:
    """Who is acting, for which tenant, with which role."""

    user: User
    tenant_id: uuid.UUID
    role: Role


async def get_tenant_access(
    tenant_id: uuid.UUID,  # from the URL: /api/tenants/{tenant_id}/...
    user: User = Depends(get_current_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> TenantAccess:
    # From here on, row-level security limits this transaction to tenant_id.
    await set_tenant(session, tenant_id)
    role = await session.scalar(
        select(Membership.role).where(
            Membership.tenant_id == tenant_id,
            Membership.user_id == user.id,
        )
    )
    if role is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    return TenantAccess(user=user, tenant_id=tenant_id, role=role)


def require_role(minimum: Role) -> Callable[..., Awaitable[TenantAccess]]:
    """A dependency that lets the request through only for `minimum` or a higher role."""

    async def check_role(
        access: TenantAccess = Depends(get_tenant_access),  # noqa: B008
    ) -> TenantAccess:
        if ROLE_RANK[access.role] < ROLE_RANK[minimum]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Your role does not allow this")
        return access

    return check_role
