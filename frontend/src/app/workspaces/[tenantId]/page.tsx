import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { apiGet, isId, type DocumentInfo, type Me } from "@/lib/api";
import { getSession } from "@/lib/auth/session";
import { describeProblem } from "@/lib/problems";
import { AutoRefresh } from "@/components/AutoRefresh";
import { formatSize, isPending, STATUS_LABELS, uploadMessage } from "@/lib/uploads";

export default function WorkspacePage({
  params,
  searchParams,
}: PageProps<"/workspaces/[tenantId]">) {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 p-8">
      <Link href="/" className="text-sm text-zinc-600 underline dark:text-zinc-400">
        ← Home
      </Link>
      <Suspense fallback={<p>Loading…</p>}>
        <Workspace params={params} searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

async function Workspace({ params, searchParams }: PageProps<"/workspaces/[tenantId]">) {
  await connection(); // personal content: always rendered for this request
  const session = await getSession();
  if (!session) {
    redirect("/");
  }
  const { tenantId } = await params;
  if (!isId(tenantId)) {
    notFound();
  }

  // Which workspaces is this person in, and with which role?
  const me = await apiGet<Me>("/api/me", session);
  if (!me.ok) {
    return <p role="alert">{describeProblem(me.status)}</p>;
  }
  const workspace = me.data.workspaces.find((w) => w.id === tenantId);
  if (!workspace) {
    notFound();
  }

  const documents = await apiGet<DocumentInfo[]>(`/api/tenants/${tenantId}/documents`, session);
  const { upload } = await searchParams;
  const message = uploadMessage(typeof upload === "string" ? upload : undefined);
  const canUpload = workspace.role !== "viewer";
  // While the worker is busy with a document, check again every 2 seconds.
  const waiting = documents.ok && documents.data.some((document) => isPending(document.status));

  return (
    <>
      <div>
        <h1 className="text-3xl font-semibold">{workspace.name}</h1>
        <p className="mt-1 text-zinc-600 dark:text-zinc-400">Your role: {workspace.role}</p>
      </div>

      {message && <p role="status">{message}</p>}
      {waiting && <AutoRefresh everySeconds={2} />}

      {canUpload && (
        // A plain HTML form: the browser sends the file to our upload route.
        <form
          action={`/workspaces/${tenantId}/upload`}
          method="post"
          encType="multipart/form-data"
          className="flex flex-wrap items-center gap-3"
        >
          <input
            type="file"
            name="file"
            required
            accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,application/pdf,image/png,image/jpeg,image/tiff"
          />
          <button
            type="submit"
            className="rounded-md bg-zinc-900 px-4 py-2 text-white dark:bg-zinc-100 dark:text-zinc-900"
          >
            Upload
          </button>
        </form>
      )}

      {!documents.ok ? (
        <p role="alert">{describeProblem(documents.status)}</p>
      ) : documents.data.length === 0 ? (
        <p>No documents yet.</p>
      ) : (
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b">
              <th className="py-2">Name</th>
              <th>Size</th>
              <th>Status</th>
              <th>Uploaded</th>
            </tr>
          </thead>
          <tbody>
            {documents.data.map((document) => (
              <tr key={document.id} className="border-b">
                <td className="py-2">
                  {/* A plain link: the file route is a server route, not a page. */}
                  <a
                    href={`/workspaces/${tenantId}/documents/${document.id}/file`}
                    className="underline"
                  >
                    {document.filename}
                  </a>
                </td>
                <td>{formatSize(document.size_bytes)}</td>
                <td>
                  <Status document={document} tenantId={tenantId} canRetry={canUpload} />
                </td>
                <td>{new Date(document.created_at).toLocaleString("en-GB")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

function Status({
  document,
  tenantId,
  canRetry,
}: {
  document: DocumentInfo;
  tenantId: string;
  canRetry: boolean;
}) {
  const label = STATUS_LABELS[document.status];
  // A document waiting more than 2 minutes was probably never queued (Redis was
  // down at that moment, say): offer to queue it again.
  const stuck = document.status === "uploaded" && isOlderThan(document.created_at, 120);
  if (document.status !== "failed" && !stuck) {
    return <>{label}</>;
  }
  return (
    <div className="flex flex-col items-start gap-1">
      <span>
        {document.status === "failed" ? `${label}: ${document.error ?? "unknown reason"}` : label}
      </span>
      {canRetry && (
        <form action={`/workspaces/${tenantId}/documents/${document.id}/process`} method="post">
          <button type="submit" className="underline">
            Try again
          </button>
        </form>
      )}
    </div>
  );
}

function isOlderThan(isoDate: string, seconds: number): boolean {
  return Date.now() - new Date(isoDate).getTime() > seconds * 1000;
}
