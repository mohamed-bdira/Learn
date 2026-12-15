"""Small helpers that build valid rows, so each test only spells out what it is about."""

import uuid

from app.models import Membership, Role, Tenant, User


def make_tenant(slug: str = "acme", name: str = "Acme Ltd") -> Tenant:
    return Tenant(name=name, slug=slug)


def make_user(
    email: str | None = None,
    name: str = "Ana Silva",
    issuer: str = "https://accounts.google.com",
) -> User:
    unique = uuid.uuid4().hex[:8]
    return User(
        email=email or f"user-{unique}@example.com",
        name=name,
        oidc_issuer=issuer,
        oidc_subject=f"subject-{unique}",
    )


def make_membership(tenant: Tenant, user: User, role: Role = Role.VIEWER) -> Membership:
    return Membership(tenant_id=tenant.id, user_id=user.id, role=role)
