# 5. Sign-in with an external OpenID Connect provider; the API checks JWTs

Date: 2026-12-15
Status: Accepted

## Context

The API must know who sends each request and what they may do in each tenant. Storing passwords ourselves means hashing, resets, breach exposure and multi-factor sign-in: work that providers already do well, and for free. Everything in this project must stay on free tiers.

## Decision

- People sign in with an OpenID Connect provider (Google in step 1.5; any compliant provider works). We never store passwords.
- The frontend obtains the provider's signed token (a JWT) and sends it to the API as `Authorization: Bearer <token>`. The API is stateless: it checks the token on every request and keeps no sessions.
- The API accepts only RS256 signatures, checked against the provider's published keys (JWKS), and requires `iss` (our provider), `aud` (our client id), `exp`, `iat` and `sub`, with 30 seconds of clock leeway. The algorithm named in a token is never trusted.
- Keys are cached for an hour and fetched again when a token names an unknown key, at most once a minute (key rotation without a download storm).
- Users are created on first sign-in (just-in-time provisioning), only with an email the provider has verified, and found afterwards by `(issuer, subject)`, never by email. An email already used by another sign-in is refused, not linked.
- Tenant routes are `/api/tenants/{tenant_id}/...`. A dependency switches the transaction to that tenant (ADR 4), then loads the caller's membership. Roles are ranked viewer < editor < admin; each endpoint declares the lowest role it needs with `require_role()`.
- 401 when we don't know who the caller is; 403 when we do but the role is too low; 404 when the caller is not a member, so outsiders cannot learn which tenants exist. Rejection reasons go to logs, never to the client.
- With no sign-in settings, every request that needs sign-in gets 401 (fail closed).

## Consequences

- No password storage, and multi-factor sign-in comes from the provider.
- Tokens cannot be revoked before they expire; providers issue short-lived tokens (about an hour). Removing a membership takes effect at once, because roles are read from the database on every request, not from the token.
- Each request performs one or two extra queries (user, membership). Acceptable now; can be cached later if measurements show a need.
- Tests use a fake provider with its own key, so they need no network and no real accounts.
- Two simultaneous first requests from a brand-new user can race on the user insert; one fails with a 500 and a retry succeeds. Acceptable for now.
