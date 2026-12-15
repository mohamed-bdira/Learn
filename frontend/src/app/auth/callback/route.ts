/**
 * Step 2 of signing in: the provider sends the person back here with a one-time
 * code. Our server exchanges the code for tokens directly with the provider
 * (the browser never sees that exchange), checks everything, and starts the
 * session.
 */
import { connection, type NextRequest, NextResponse } from "next/server";
import * as client from "openid-client";

import { oidcClient, redirectUri } from "@/lib/auth/oidc";
import { nowInSeconds, open, seal } from "@/lib/auth/seal";
import {
  cookieOptions,
  LOGIN_COOKIE,
  type LoginChecks,
  type Session,
  SESSION_COOKIE,
} from "@/lib/auth/session";
import { authConfig } from "@/lib/config";

export async function GET(request: NextRequest) {
  await connection(); // run on every request, never built in advance
  const { appUrl, secret } = authConfig();
  const home = (error?: string) =>
    NextResponse.redirect(new URL(error ? `/?error=${error}` : "/", appUrl));

  const sealedChecks = request.cookies.get(LOGIN_COOKIE)?.value;
  const checks = sealedChecks ? await open<LoginChecks>(sealedChecks, secret) : null;
  if (!checks) {
    return home("sign-in-expired"); // no login cookie: took too long, or not started here
  }

  let session: Session;
  try {
    // The address the provider sent the person to, with ?code=...&state=...
    const currentUrl = new URL(request.nextUrl.search, redirectUri());
    // Checks state, exchanges the code (with the PKCE verifier), and checks the
    // ID token: signature, issuer, audience, expiry and nonce.
    const tokens = await client.authorizationCodeGrant(await oidcClient(), currentUrl, {
      pkceCodeVerifier: checks.codeVerifier,
      expectedState: checks.state,
      expectedNonce: checks.nonce,
      idTokenExpected: true,
    });
    const claims = tokens.claims();
    if (!tokens.id_token || !claims || typeof claims.email !== "string") {
      throw new Error("the provider sent no ID token or no email");
    }
    session = {
      idToken: tokens.id_token,
      email: claims.email,
      name: typeof claims.name === "string" ? claims.name : claims.email,
      expiresAt: claims.exp,
    };
  } catch (error) {
    // Details go to the server log only.
    console.error("Sign-in failed:", error);
    return home("sign-in-failed");
  }

  // The session ends when the ID token expires (about an hour with Google).
  const lifetime = session.expiresAt - nowInSeconds();
  const response = home();
  response.cookies.set(
    SESSION_COOKIE,
    await seal(session, secret, session.expiresAt),
    cookieOptions(lifetime),
  );
  response.cookies.delete(LOGIN_COOKIE);
  return response;
}
