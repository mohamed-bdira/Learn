/**
 * Upload a file: the form on the workspace page posts here, and we pass the
 * file on to the API with the person's token. Then we send the browser back to
 * the workspace page, with a code saying how it went (?upload=done).
 *
 * A plain form and a redirect: it works even with JavaScript turned off.
 */
import { NextResponse, type NextRequest } from "next/server";

import { apiFetch, isId } from "@/lib/api";
import { fromOurSite } from "@/lib/auth/origin";
import { getSession } from "@/lib/auth/session";
import { authConfig } from "@/lib/config";
import { uploadCode } from "@/lib/uploads";

// The API refuses files over 20 MB; refuse much bigger requests before reading them.
const MAX_REQUEST_BYTES = 21 * 1024 * 1024;

export async function POST(
  request: NextRequest,
  ctx: RouteContext<"/workspaces/[tenantId]/upload">,
) {
  const { tenantId } = await ctx.params;
  const appUrl = authConfig().appUrl;
  const back = (code: string) =>
    // 303 See Other: "now go to this page with a normal GET".
    NextResponse.redirect(new URL(`/workspaces/${tenantId}?upload=${code}`, appUrl), 303);

  if (!isId(tenantId) || !fromOurSite(request)) {
    return new NextResponse("Forbidden", { status: 403 });
  }
  const session = await getSession();
  if (!session) {
    return NextResponse.redirect(new URL("/", appUrl), 303);
  }
  if (Number(request.headers.get("content-length") ?? 0) > MAX_REQUEST_BYTES) {
    return back("too-big");
  }

  const file = (await request.formData()).get("file");
  // With no file chosen, browsers still send an empty, nameless file.
  if (!(file instanceof File) || (file.size === 0 && file.name === "")) {
    return back("no-file");
  }

  const body = new FormData();
  body.append("file", file, file.name);
  const response = await apiFetch(`/api/tenants/${tenantId}/documents`, session, {
    method: "POST",
    body,
  });
  return back(uploadCode(response?.status ?? 0));
}
