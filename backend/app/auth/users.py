"""Turn a checked Identity into one of our users.

The first time someone signs in, we create their user ("just-in-time"
provisioning). After that, we find them by (issuer, subject): the provider's
permanent id for them. We never find people by email alone: an email address
can change hands, a subject never does.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.tokens import Identity
from app.models import User

# Every API request carries a token, so "signing in" happens on every request.
# Writing last_login_at each time would turn every read into a write; once per
# 15 minutes is precise enough.
LOGIN_UPDATE_INTERVAL = timedelta(minutes=15)


class SignInRefused(Exception):
    """The token is valid, but we won't create or use an account from it."""


def record_login(user: User, now: datetime) -> None:
    """Exercise 4: remember when the user last signed in.

    Set user.last_login_at to `now` when:
    - the user has never signed in (last_login_at is None), or
    - the last recorded sign-in is LOGIN_UPDATE_INTERVAL old or older.
    Otherwise leave it unchanged.

    Instructions: docs/learning/phase-1.md, step 1.4, Exercise 4.
    """
    if user.last_login_at is None or now - user.last_login_at >= LOGIN_UPDATE_INTERVAL:
        user.last_login_at = now


async def find_or_create_user(session: AsyncSession, identity: Identity) -> User:
    user = await session.scalar(
        select(User).where(
            User.oidc_issuer == identity.issuer,
            User.oidc_subject == identity.subject,
        )
    )
    if user is None:
        user = await _create_user(session, identity)
    record_login(user, datetime.now(UTC))
    return user


async def _create_user(session: AsyncSession, identity: Identity) -> User:
    # An unverified email could belong to someone else.
    if not identity.email_verified:
        raise SignInRefused("email is not verified by the provider")
    # Someone already uses this email with another sign-in. Linking the two
    # automatically would let whoever controls the second sign-in take over the
    # account, so we refuse and leave it to a person to sort out.
    taken = await session.scalar(select(User.id).where(User.email == identity.email))
    if taken is not None:
        raise SignInRefused("email already belongs to another sign-in")

    user = User(
        email=identity.email,
        name=identity.name[:200],
        oidc_issuer=identity.issuer,
        oidc_subject=identity.subject,
    )
    session.add(user)
    await session.flush()  # sends the INSERT now, so user.id is set
    return user
