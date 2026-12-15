/**
 * The signed-in person's session, kept in an encrypted cookie.
 *
 * The session holds the ID token Google gave us. Only our Next.js server reads
 * it (the cookie is httpOnly, so the browser's JavaScript can't), and the server
 * sends the token to the API. This is the "backend for frontend" pattern: the
 * token never reaches code running in the browser, where an injected script
 * could steal it.
 */
import "server-only";

import { cookies } from "next/headers";

import { authConfig } from "@/lib/config";
import { open } from "@/lib/auth/seal";

export const SESSION_COOKIE = "session";
export const LOGIN_COOKIE = "login"; // lives 10 minutes, during sign-in only

export type Session = {
  idToken: string; // sent to the API as "Authorization: Bearer <idToken>"
  name: string;
  email: string;
  expiresAt: number; // when the ID token expires, in seconds since 1970
};

/** What we remember between sending the person to Google and their return. */
export type LoginChecks = {
  codeVerifier: string;
  state: string;
  nonce: string;
};

export async function getSession(): Promise<Session | null> {
  const value = (await cookies()).get(SESSION_COOKIE)?.value;
  return value ? open<Session>(value, authConfig().secret) : null;
}

export function cookieOptions(maxAgeSeconds: number) {
  return {
    httpOnly: true, // the browser's JavaScript can't read it
    secure: authConfig().appUrl.startsWith("https://"), // sent over HTTPS only, outside local
    sameSite: "lax" as const, // not sent with requests that other websites start
    path: "/",
    maxAge: maxAgeSeconds,
  };
}
