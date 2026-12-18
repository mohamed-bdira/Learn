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

/**
 * Send any request to the API, as the signed-in person. Returns the API's
 * response, or null if the API didn't answer at all.
 */
export async function apiFetch(
  path: string,
  session: Session,
  init: RequestInit = {},
): Promise<Response | null> {
  try {
    return await fetch(new URL(path, apiUrl()), {
      ...init,
      headers: { ...init.headers, Authorization: `Bearer ${session.idToken}` },
      cache: "no-store", // every person sees their own data: never cache it
    });
  } catch (error) {
    console.error(`API call to ${path} failed:`, error);
    return null;
  }
}

export async function apiGet<T>(path: string, session: Session): Promise<ApiResult<T>> {
  const response = await apiFetch(path, session);
  if (!response) {
    return { ok: false, status: 0 };
  }
  if (!response.ok) {
    return { ok: false, status: response.status };
  }
  return { ok: true, data: (await response.json()) as T };
}

export type Role = "admin" | "editor" | "viewer";

/** A workspace (tenant) the person belongs to, with their role in it. */
export type Workspace = {
  id: string;
  name: string;
  slug: string;
  role: Role;
};

/** What GET /api/me returns. */
export type Me = {
  id: string;
  email: string;
  name: string;
  workspaces: Workspace[];
};

/** What GET /api/tenants/{id}/documents returns, one per document. */
export type DocumentInfo = {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  status: "uploaded" | "processing" | "ready" | "failed";
  uploaded_by: string | null;
  created_at: string;
  processed_at: string | null;
  error: string | null; // why processing failed, in words for people
};

/** Ids in our URLs are UUIDs. Checking them stops a crafted URL like
 * /workspaces/..%2F..%2Fadmin from changing which API path we call. */
export function isId(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value);
}
