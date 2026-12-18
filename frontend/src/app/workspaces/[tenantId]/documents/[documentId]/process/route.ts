/**
 * "Try again": the button next to a failed document posts here. We ask the API
 * to process the document again, then go back to the workspace page.
 */
import { NextResponse, type NextRequest } from "next/server";

import { apiFetch, isId } from "@/lib/api";
import { fromOurSite } from "@/lib/auth/origin";
import { getSession } from "@/lib/auth/session";
import { authConfig } from "@/lib/config";
import { uploadCode } from "@/lib/uploads";

export async function POST(
  request: NextRequest,
  ctx: RouteContext<"/workspaces/[tenantId]/documents/[documentId]/process">,
) {
  const { tenantId, documentId } = await ctx.params;
  const appUrl = authConfig().appUrl;
  if (!isId(tenantId) || !isId(documentId) || !fromOurSite(request)) {
    return new NextResponse("Forbidden", { status: 403 });
  }
  const session = await getSession();
  if (!session) {
    return NextResponse.redirect(new URL("/", appUrl), 303);
  }

  const response = await apiFetch(
    `/api/tenants/${tenantId}/documents/${documentId}/process`,
    session,
    { method: "POST" },
  );
  const code = uploadCode(response?.status ?? 0);
  return NextResponse.redirect(new URL(`/workspaces/${tenantId}?upload=${code}`, appUrl), 303);
}
