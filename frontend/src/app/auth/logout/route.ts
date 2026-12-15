/**
 * Sign out: forget the session cookie.
 *
 * It is a POST (a form button), not a link: a link to it on another website
 * could sign people out without asking.
 */
import { NextResponse } from "next/server";

import { SESSION_COOKIE } from "@/lib/auth/session";
import { authConfig } from "@/lib/config";

export async function POST() {
  // 303 See Other: "go to this page with a normal GET".
  const response = NextResponse.redirect(new URL("/", authConfig().appUrl), 303);
  response.cookies.delete(SESSION_COOKIE);
  return response;
}
