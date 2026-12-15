# Phase 2: ingestion

In Phase 1 you built the foundation: the API, the database with tenants kept apart, sign-in, the website, and the cloud's foundation. Phase 2 is about **getting documents in**, all on your own computer, with no cloud account and no card:

| Step | What | You'll see |
| --- | --- | --- |
| 2.1 | **Uploads**: the documents table, file storage, upload on the website | Your PDF in a list, downloadable |
| 2.2 | **Background jobs**: a worker program and a job queue on Redis | A document's status move from `uploaded` to `ready` by itself |
| 2.3 | **Reading documents**: text from PDFs, OCR for scanned images | The text of your own invoice |
| 2.4 | **Chunks and embeddings**: split the text, turn each piece into numbers that capture its meaning | Search by meaning, the base of Phase 3's answers |

Same rhythm as Phase 1: concepts first, then the code, a "Try it", an exercise, and check-in questions.

## Step 2.1: uploading documents

At the end of this step, you open a **workspace** on the website, choose a PDF, click **Upload**, and see it in a list. Click its name and you get the same file back.

Behind that click, a lot has to be right: who may upload, what kind of file it is, where the bytes go, and that no other workspace can ever see it.

### The big picture: one upload, step by step

```
Browser ──(1) form with the file──▶ Next.js server ──(2) file + your token──▶ API
                                                                               │
                                     (3) checks: role, size, type, duplicate   │
                                     (4) a row in the documents table  ◀───────┤
                                     (5) the bytes in file storage     ◀───────┘
Browser ◀──(6) "go back to the workspace page, upload=done"── Next.js server
```

1. The workspace page has a plain HTML form. The browser sends the file to **our Next.js server** (`frontend/src/app/workspaces/[tenantId]/upload/route.ts`).
2. The Next.js server passes it on to the API with your token, like every API call since step 1.5. The browser never talks to the API directly.
3. The API checks everything (`backend/app/api/documents.py`).
4. It writes a **row** describing the document in the `documents` table.
5. It writes the file's **bytes** to file storage.
6. The Next.js server sends the browser back to the workspace page, with a short code in the address (`?upload=done`) that becomes a message.

### Concepts

**1. Workspaces.** A **workspace** is what the website calls a tenant: a company or team using the product. You've had tenants since step 1.2, but nobody could create one, and the website didn't know which ones you're in. Now:

- `make workspace name="..." email=...` creates one and makes that person its **admin**. It's a tool for whoever runs the system (`backend/app/scripts/create_workspace.py`), like the first admin account in any product. Inviting people from the website comes later.
- `GET /api/me` now also lists **your workspaces**, with your role in each. The home page shows them as links.

**2. Row-level security, part 2: "which workspaces am I in?"** The policies from step 1.3 show **one tenant at a time**: the tenant in the URL. But "which workspaces am I in?" crosses tenants by nature. With only those policies, `/api/me` would see nothing.

Migration `0005` adds two **read-only** policies that answer exactly that question, and nothing more:

- on `memberships`: you may read **your own** memberships, in any tenant;
- on `tenants`: you may read the tenants you have a membership in.

They only apply when the API says who is asking, with `act_as_user()` in `backend/app/db/tenancy.py`. Only `/api/me` does that. Postgres combines policies with **OR**: a row is visible if any policy allows it.

**3. The row and the bytes live apart.** A database is great at small facts you search and filter (names, dates, statuses), and bad at storing 20 MB files: backups get huge, and every query gets slower. So, like almost every real product:

- the `documents` **table** holds the facts: name, type, size, fingerprint, status, who uploaded it, and `storage_key`, the place where its bytes are;
- **file storage** holds the bytes.

On your computer, file storage is a folder: `backend/data/files/`. In production (Phase 4) it will be **object storage**, a cloud service made for files. The code only knows an **interface**, `FileStore` (`backend/app/storage/base.py`): three methods, `put`, `get` and `delete`. `LocalFileStore` is the folder version. Production gets a second class with the same three methods, and nothing else in the code changes. (In Python, that kind of interface is called a `Protocol`: any class with those methods counts.)

The documents table has `tenant_id` and the same **row-level security** as the other tenant tables (migration `0004`). A document from another workspace is invisible, even to a buggy query.

**4. Never trust the browser about a file.** A file's name and the type the browser sends are whatever the sender typed. Rename `virus.exe` to `invoice.pdf` and the browser happily says "PDF". So we look at the **bytes**:

- **The type comes from the first bytes** (`backend/app/documents/files.py`). Every PDF starts with `%PDF-`, every PNG with the same 8 bytes. These are called **magic numbers**. We accept PDF, PNG, JPEG and TIFF (scanners often make TIFFs). Anything else gets **415 Unsupported Media Type**.
- **The size is checked**: over 20 MB is **413 Content Too Large**, and an empty file is **400**.
- **The name is only for showing.** We clean it (`../../etc/passwd` becomes `passwd`), store it in the row, and never use it as a path. The bytes are stored under a **key made of ids**: `tenants/<workspace id>/documents/<document id>`. No filename can ever decide where something is written.

**5. A fingerprint for every file.** We compute the file's **SHA-256**: 64 characters calculated from every byte. Change one byte and the whole fingerprint changes; two files with the same fingerprint are the same file. We store it, and the database refuses the **same fingerprint twice in one workspace** (a unique constraint on `tenant_id` and `sha256`). Exercise 7 gives that case a friendly answer.

**6. Both, or neither.** An upload writes two things: the row and the bytes. If only one of them happened, we'd have a row pointing at nothing, or a file nobody knows about. The order makes that hard:

1. write the row (`flush`): if the database refuses it, nothing has been stored yet;
2. write the bytes: if that fails, the error **rolls back** the row (one transaction per request, since step 1.4);
3. the transaction commits when the request ends.

One rare case remains: the bytes are written, then the final commit fails. That leaves a file without a row: harmless and invisible, but it wastes space. Real systems run a cleanup job for those. We'll keep it in mind for step 2.2, when we have background jobs.

**7. Forms from other websites.** Your session cookie goes with every request to our site. So could a page on `evil.example` contain a hidden form that posts a file to our upload route, using **your** session? That's called **cross-site request forgery** (CSRF). Two locks stop it:

- the cookie is `sameSite: lax` (step 1.5): browsers don't send it with a POST that another website started;
- the upload route checks the **Origin** header, which browsers add to every form POST: it must be our own site (`frontend/src/lib/auth/origin.ts`). Otherwise: **403**.

### What's new in the code

| File | What it does |
| --- | --- |
| `backend/app/models/document.py` | The `Document` model and its statuses |
| `backend/migrations/versions/..._0004_documents.py` | The documents table, with row-level security |
| `backend/migrations/versions/..._0005_my_workspaces.py` | The two "my workspaces" policies |
| `backend/app/storage/` | `FileStore` (the interface) and `LocalFileStore` (a folder) |
| `backend/app/documents/files.py` | Type from the first bytes, fingerprint, clean filename |
| `backend/app/api/documents.py` | Upload, list, read, download, delete |
| `backend/app/api/me.py` | `/api/me` now lists your workspaces |
| `backend/app/scripts/create_workspace.py` | `make workspace` |
| `frontend/src/app/workspaces/[tenantId]/page.tsx` | The workspace page: upload form and document list |
| `frontend/src/app/workspaces/[tenantId]/upload/route.ts` | Receives the form, passes the file to the API |
| `frontend/src/app/workspaces/.../file/route.ts` | Download: asks the API for the file and passes it on |
| `frontend/src/lib/uploads.ts` | The messages after an upload, and sizes like "1.2 MB" |

Who may do what, as in step 1.4: a **viewer** can list, open and download; an **editor** or **admin** can also upload and delete. Someone outside the workspace gets **404**.

### The tests

- `tests/test_documents.py`: an editor uploads a PDF and the bytes really are in storage; the key is made of ids even for a name like `../../etc/passwd.pdf`; a PNG called `scan.pdf` is stored as a PNG; a Windows program is refused; empty and too-big files are refused; a viewer can't upload or delete; Globex can't see, list or download Acme's document.
- `tests/test_workspaces.py`: `/api/me` lists exactly your workspaces with your roles; and directly in the database: acting as Ana shows only Ana's memberships and tenants, can't change any of them, and with no user set shows nothing at all (failing closed, like step 1.3).
- `tests/test_file_checks.py`: magic numbers, fingerprints, filename cleaning, and that `LocalFileStore` refuses keys like `../outside` that could escape its folder.

### Try it

You need **four terminals** this time. In each one, start with `cd ~/Learn`.

**1. Get the code.** In **Terminal 1**:

```bash
git checkout main
git pull
```

**2. Start the database and the API.** Still in **Terminal 1**:

```bash
docker compose up -d postgres redis
docker compose stop api
make migrate
make api
```

`make migrate` applies the two new migrations (`0004` and `0005`). `make api` installs the one new Python package by itself the first time (`python-multipart`, which reads uploaded files), then starts the API.

**3. Start the website.** In **Terminal 2**:

```bash
make web
```

**4. Sign in.** Open http://localhost:3000 and sign in with Google. Under your name, it says **You aren't in any workspace yet**. That's right: nobody has added you to one.

**5. Create your workspace.** In **Terminal 3**, with the email you just signed in with:

```bash
make workspace name="My Workspace" email=you@gmail.com
```

It prints `Created workspace 'My Workspace' (my-workspace), id ...` and says you're its admin. Reload the website: **Your workspaces** shows it. Click it.

**6. Upload.** Choose any PDF on your computer (an old invoice or a bill is perfect), click **Upload**: it says **Uploaded.** and the document is in the list, with status `uploaded`. Click its name: your browser downloads the same file.

**7. Try to cheat.** The file picker shows only PDFs and images at first. To pick other files, change its file type list (bottom right on Windows) to **All files**.

- Upload a `.txt` or `.docx` file: **Only PDF, PNG, JPEG and TIFF files can be uploaded.**
- Rename a `.txt` file to `fake.pdf` and upload it: same message. The name says PDF, the bytes don't.
- Upload **the same PDF again**: **The service isn't available right now.** Look at Terminal 1: a long error ending in `UniqueViolationError: duplicate key value violates unique constraint "uq_documents_tenant_id_sha256"`. The database refused the duplicate: the safety net worked. But "the service isn't available" is a lie, and the person deserves better. That's **Exercise 7**.

**8. Look behind the scenes.** In **Terminal 4**:

```bash
find backend/data/files -type f
```

You see a path like `backend/data/files/tenants/2dab.../documents/327e...`: ids only, no filename. Then:

```bash
make db-shell
```

```sql
SELECT filename, content_type, size_bytes, status, sha256 FROM documents;
\q
```

That's the row. The `sha256` is your file's fingerprint.

When you're done, stop the API and the website with **Ctrl+C** in Terminals 1 and 2.

### Exercise 7: refuse the same file twice, nicely

Right now, a duplicate upload crashes into the database's unique constraint, and the person sees "The service isn't available". You'll make the API notice the duplicate **first** and answer **409 Conflict**, with the id of the document that's already there. The website already has a message for 409: **This file is already in the workspace.**

The endpoint already calls your function and answers 409 when it finds something. You only write the body of `find_duplicate` in `backend/app/api/documents.py`: find the document in this workspace (`tenant_id`) with this fingerprint (`sha256`), or return `None`.

**Steps:**

1. Create a branch:
   ```bash
    git checkout main
    git pull
    git checkout -b feature/duplicate-uploads
   ```
2. See the exercise's tests fail (in `test_exercise_7_duplicates.py`, 2 fail and 2 pass already):
   ```bash
    make exercises
   ```

    The failures end with the same `UniqueViolationError` you saw in Terminal 1.
3. In `find_duplicate`, replace the two TODO lines (the comment and `return None`) with your code. Save with **Ctrl+S**.
4. Run `make exercises` until it's all green, then `make check`.
5. Try it on the website: upload the same PDF twice. You should see **This file is already in the workspace.**
6. Write your answers to the check-in questions in the journal (Step 2.1, at the bottom of this file).
7. Commit, push, open a pull request, and send me the link:
   ```bash
    git add backend/ docs/
    git commit -m "Exercise 7: refuse duplicate uploads"
    git push -u origin feature/duplicate-uploads
   ```

**Hint 1 (read only if stuck): copy from below.** Look at `_get_document`, right under your function. It finds one document by two conditions, with `session.scalar(select(...).where(..., ...))`. Yours is almost the same: you `return` the result instead of checking it, and the two conditions are different.

**Hint 2 (read only if stuck): the two conditions.** The document's workspace is the one given, and its fingerprint is the one given. In SQLAlchemy, a condition is written with `==`, like `Document.id == document_id`. Separate the two with a comma.

**Hint 3 (read only if stuck): why both conditions matter.** One test calls your function directly, as the table owner. Row-level security doesn't apply to the owner, so if you forget the `tenant_id` condition, it finds Acme's file when asked about Globex. Always write the tenant filter, even when row-level security is there.

### Check-in questions

1. Why do we read the file's first bytes, instead of trusting its name or the type the browser sends?
2. Why are the bytes stored under `tenants/<id>/documents/<id>`, and not under the file's own name?
3. The upload writes the row first and the bytes second. What happens if storing the bytes fails?
4. After Exercise 7, the API checks for duplicates **and** the database has a unique constraint. Why keep both? (Hint: two uploads of the same file at the same moment.)
5. Why couldn't the row-level security policies from step 1.3 answer "which workspaces am I in?"

## Journal

Write a few lines per step: what you learned, what confused you, what broke and how you fixed it.

### Step 2.1

- 1. We don't trust the file's name or the type the browser sends, because the sender chooses them. The first bytes show what the file really is.

  2. The path is built only from ids, so a filename like ../../etc/passwd can't write outside the storage folder, and two files with the same name can't overwrite each other.

  3. If storing the bytes fails, the error rolls the row back, so we never keep a row that points at a file that was never saved.

  4. The API check answers 409 with the existing document's id. The unique constraint still blocks the duplicate when two uploads of the same file pass that check at the same moment.

  5. The step 1.3 policies only show the one tenant in the URL. "Which workspaces am I in?" has to look across tenants, so those policies would return nothing.
