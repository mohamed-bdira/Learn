# 6. Next.js frontend signs people in and holds the token on the server

Date: 2026-12-15
Status: Accepted

## Context

The API checks ID tokens (ADR 5) but someone has to obtain them: send the person to the provider, receive them back, and keep the token between page loads. Tokens kept in the browser's JavaScript (localStorage, readable cookies) can be stolen by any script injected into the page (XSS).

## Decision

- The frontend is Next.js (App Router, TypeScript) in `frontend/`, run on its own server.
- Sign-in uses the OpenID Connect authorization code flow with PKCE, state and nonce, through `openid-client` (a certified implementation), in our own three routes: `/auth/login`, `/auth/callback`, `/auth/logout`. We chose this over an all-in-one auth library to keep every step visible, and because the main candidate (Auth.js v5) is still in beta.
- The Next.js server exchanges the code for tokens, checks the ID token, and stores it in a session cookie that is encrypted (JWE, A256GCM, key from `AUTH_SECRET`), `httpOnly`, `SameSite=Lax`, and `Secure` outside local development. Browser JavaScript never sees the token ("backend for frontend").
- Only the Next.js server calls the API, with `Authorization: Bearer <ID token>`. The API needs no CORS configuration.
- The session ends when the ID token expires (about an hour with Google); the person signs in again. No refresh tokens for now.
- Secrets (`AUTH_SECRET`, the client secret) live in `frontend/.env.local`, never in the repository; in production they will come from Secret Manager (Phase 4).

## Consequences

- An XSS bug cannot read the token. It could still act as the person while they have the page open, so XSS remains important to prevent.
- The session is stateless (no session table), so any number of frontend instances can serve it.
- Signing out deletes our cookie but does not sign the person out of Google, and a copied cookie stays valid until the token expires.
- People sign in again every hour. Refreshing tokens can be added later without changing the API.
- Our own sign-in code is a security surface we maintain; it is small, uses a certified library for the protocol, and has tests for the cookie encryption.
