/**
 * Step 1 of signing in: send the person to the provider (Google).
 *
 * We create three random values, remember them in a short-lived encrypted
 * cookie, and send them along:
 * - state: proves that the person coming back is the one we sent (stops an
 *   attacker from slipping their own sign-in into your browser);
 * - nonce: goes into the ID token, proving the token was made for this sign-in;
 * - PKCE code verifier: only its hash is sent now. Exchanging the code for
 *   tokens later needs the original, so a stolen code is useless on its own.
 */
import { connection, NextResponse } from "next/server";
import * as client from "openid-client";

import { oidcClient, redirectUri } from "@/lib/auth/oidc";
import { nowInSeconds, seal } from "@/lib/auth/seal";
import { cookieOptions, LOGIN_COOKIE, type LoginChecks } from "@/lib/auth/session";
import { authConfig } from "@/lib/config";

const LOGIN_TIMEOUT_SECONDS = 600;

export async function GET() {
  // Run on every request. Without this, Next.js could build this response once,
  // in advance, and every visitor would get the same "random" values.
  await connection();
  const config = await oidcClient();
  const checks: LoginChecks = {
    codeVerifier: client.randomPKCECodeVerifier(),
    state: client.randomState(),
    nonce: client.randomNonce(),
  };

  const providerUrl = client.buildAuthorizationUrl(config, {
    redirect_uri: redirectUri(),
    scope: "openid email profile", // who you are, your email, your name
    code_challenge: await client.calculatePKCECodeChallenge(checks.codeVerifier),
    code_challenge_method: "S256",
    state: checks.state,
    nonce: checks.nonce,
    prompt: "select_account", // let the person pick which Google account
  });

  const response = NextResponse.redirect(providerUrl);
  response.cookies.set(
    LOGIN_COOKIE,
    await seal(checks, authConfig().secret, nowInSeconds() + LOGIN_TIMEOUT_SECONDS),
    cookieOptions(LOGIN_TIMEOUT_SECONDS),
  );
  return response;
}
