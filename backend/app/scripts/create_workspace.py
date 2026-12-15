"""Create a workspace (a tenant) and make someone its admin.

    make workspace name="Acme Ltd" email=ana@example.com

The person must have signed in on the website once, so their user exists.
This runs as the table owner, like an administrator would: it is a tool for
whoever runs the system, not something the API offers to everyone.
"""

import argparse
import asyncio
import re
import sys

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.database import create_engine
from app.models import Membership, Role, Tenant, User


class WorkspaceError(Exception):
    """Why the workspace couldn't be created, in words for a person."""


def make_slug(name: str) -> str:
    """'Acme Ltd.' -> 'acme-ltd': lowercase letters and digits, joined by hyphens."""
    slug = "-".join(re.findall(r"[a-z0-9]+", name.lower()))[:63].strip("-")
    if len(slug) < 3:
        raise WorkspaceError(f"The name {name!r} needs at least 3 letters or digits")
    return slug


async def create_workspace(session: AsyncSession, name: str, admin_email: str) -> Tenant:
    user = await session.scalar(select(User).where(User.email == admin_email.lower()))
    if user is None:
        raise WorkspaceError(
            f"Nobody with the email {admin_email} has signed in yet: sign in on the website once"
        )
    slug = make_slug(name)
    if await session.scalar(select(Tenant.id).where(Tenant.slug == slug)):
        raise WorkspaceError(f"A workspace with the short name {slug!r} already exists")

    tenant = Tenant(name=name.strip(), slug=slug)
    session.add(tenant)
    await session.flush()  # gives the tenant its id
    session.add(Membership(tenant_id=tenant.id, user_id=user.id, role=Role.ADMIN))
    await session.flush()
    return tenant


async def main(name: str, email: str) -> int:
    engine = create_engine(Settings())
    try:
        async with async_sessionmaker(engine)() as session, session.begin():
            tenant = await create_workspace(session, name, email)
            print(f"Created workspace {tenant.name!r} ({tenant.slug}), id {tenant.id}")
            print(f"{email} is its admin.")
        return 0
    except WorkspaceError as error:
        print(f"Not created: {error}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--name", required=True, help="The workspace's name, e.g. 'Acme Ltd'")
    parser.add_argument("--email", required=True, help="Who becomes its admin")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.name, args.email)))
