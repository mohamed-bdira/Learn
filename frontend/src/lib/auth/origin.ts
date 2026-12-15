/**
 * Was this request started by our own website?
 *
 * Browsers send an Origin header with every form POST: the website the form was
 * on. A form on evil.example that posts to us says "Origin: https://evil.example".
 * Checking it stops other websites from making a signed-in person upload or
 * change things without knowing (cross-site request forgery). Our sameSite=lax
 * cookie already blocks most of this; the check is a second lock.
 */
import "server-only";

import { authConfig } from "@/lib/config";

export function fromOurSite(request: Request): boolean {
  return request.headers.get("origin") === new URL(authConfig().appUrl).origin;
}
