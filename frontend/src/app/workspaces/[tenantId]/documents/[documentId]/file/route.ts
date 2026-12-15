/**
 * Download a document's file. The link on the workspace page points here; we
 * ask the API for the file with the person's token and pass it on.
 */
import type { NextRequest } from "next/server";

import { apiFetch, isId } from "@/lib/api";
import { getSession } from "@/lib/auth/session";
import { describeProblem } from "@/lib/problems";

// The headers we pass on from the API: what the file is, and "save it, don't open it here".
const PASSED_ON = [
  "content-type",
  "content-length",
  "content-disposition",
  "x-content-type-options",
];

export async function GET(
  _request: NextRequest,
  ctx: RouteContext<"/workspaces/[tenantId]/documents/[documentId]/file">,
) {
  const { tenantId, documentId } = await ctx.params;
  if (!isId(tenantId) || !isId(documentId)) {
    return new Response(describeProblem(404), { status: 404 });
  }
  const session = await getSession();
  if (!session) {
    return new Response(describeProblem(401), { status: 401 });
  }

  const response = await apiFetch(`/api/tenants/${tenantId}/documents/${documentId}/file`, session);
  if (!response?.ok) {
    const status = response?.status ?? 0;
    return new Response(describeProblem(status), { status: status || 503 });
  }

  const headers = new Headers();
  for (const name of PASSED_ON) {
    const value = response.headers.get(name);
    if (value) {
      headers.set(name, value);
    }
  }
  // The body is passed on as it arrives, not loaded into memory first.
  return new Response(response.body, { status: 200, headers });
}
