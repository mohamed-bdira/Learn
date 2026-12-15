import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";

import { apiGet, type Me, type Workspace } from "@/lib/api";
import { getSession } from "@/lib/auth/session";
import { describeProblem } from "@/lib/problems";

const SIGN_IN_ERRORS: Record<string, string> = {
  "sign-in-expired": "Signing in took too long. Please try again.",
  "sign-in-failed": "Signing in didn't work. Please try again.",
};

export default function Home({ searchParams }: PageProps<"/">) {
  return (
    <main className="mx-auto flex w-full max-w-xl flex-1 flex-col justify-center gap-6 p-8">
      <div>
        <h1 className="text-3xl font-semibold">Learn</h1>
        <p className="mt-2 text-zinc-600 dark:text-zinc-400">
          Document intelligence: upload contracts and invoices, extract their fields, and ask
          questions with cited answers.
        </p>
      </div>
      {/* Account depends on cookies, so it is rendered for each request, while the
          rest of the page can be prepared in advance. */}
      <Suspense fallback={<p>Loading…</p>}>
        <Account searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

async function Account({ searchParams }: Pick<PageProps<"/">, "searchParams">) {
  await connection(); // personal content: always rendered for this request, never in advance
  const session = await getSession();

  if (!session) {
    const { error } = await searchParams;
    const message = typeof error === "string" ? SIGN_IN_ERRORS[error] : undefined;
    return (
      <div className="flex flex-col items-start gap-3">
        {message && <p role="alert">{message}</p>}
        {/* A plain link, not <Link>: /auth/login is a server route, not a page. */}
        <a
          href="/auth/login"
          className="rounded-md bg-zinc-900 px-4 py-2 text-white dark:bg-zinc-100 dark:text-zinc-900"
        >
          Sign in with Google
        </a>
      </div>
    );
  }

  // Our Next.js server asks the API who this is, with the token from the session.
  const me = await apiGet<Me>("/api/me", session);

  return (
    <div className="flex flex-col items-start gap-3">
      {me.ok ? (
        <>
          <p>
            Signed in as <strong>{me.data.name}</strong> ({me.data.email})
          </p>
          <Workspaces workspaces={me.data.workspaces} />
        </>
      ) : (
        <p role="alert">{describeProblem(me.status)}</p>
      )}
      <form action="/auth/logout" method="post">
        <button type="submit" className="rounded-md border px-4 py-2">
          Sign out
        </button>
      </form>
    </div>
  );
}

function Workspaces({ workspaces }: { workspaces: Workspace[] }) {
  if (workspaces.length === 0) {
    return <p>You aren&apos;t in any workspace yet. Ask a workspace admin to add you.</p>;
  }
  return (
    <div>
      <h2 className="font-semibold">Your workspaces</h2>
      <ul className="mt-2 list-disc pl-6">
        {workspaces.map((workspace) => (
          <li key={workspace.id}>
            <Link href={`/workspaces/${workspace.id}`} className="underline">
              {workspace.name}
            </Link>{" "}
            <span className="text-zinc-600 dark:text-zinc-400">({workspace.role})</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
