/**
 * Calling our API from the Next.js server, with the signed-in person's token.
 *
 * Only the server calls the API, so the browser never needs the token and the
 * API needs no CORS settings (CORS is a browser rule).
 */
import "server-only";

import type { Session } from "@/lib/auth/session";
import { apiUrl } from "@/lib/config";

/** Either the data, or the HTTP status that came back instead (0: no answer at all). */
export type ApiResult<T> = { ok: true; data: T } | { ok: false; status: number };

export async function apiGet<T>(path: string, session: Session): Promise<ApiResult<T>> {
  try {
    const response = await fetch(new URL(path, apiUrl()), {
      headers: { Authorization: `Bearer ${session.idToken}` },
      cache: "no-store", // every person sees their own data: never cache it
    });
    if (!response.ok) {
      return { ok: false, status: response.status };
    }
    return { ok: true, data: (await response.json()) as T };
  } catch (error) {
    console.error(`API call to ${path} failed:`, error);
    return { ok: false, status: 0 };
  }
}

/** What GET /api/me returns. */
export type Me = {
  id: string;
  email: string;
  name: string;
};
