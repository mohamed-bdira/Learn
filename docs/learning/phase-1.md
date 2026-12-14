# Phase 1: Foundation, learning guide

Phase 1 builds the base every later feature stands on: a reproducible local stack, a typed API, automated checks, and (in later steps) sign-in, roles and tenant isolation.

## Step 1.1: skeleton, local stack, health checks, CI

### Concepts

**Twelve-factor configuration.** Settings that differ between environments (database address, log level) come from environment variables, never from code. `backend/app/core/config.py` reads them with Pydantic, which validates them at startup: a missing `DATABASE_URL` stops the app at once with a clear error, instead of failing on the first real request.

**App factory.** `create_app()` in `backend/app/main.py` builds a new app each time it is called. Tests build their own app with their own settings; the server builds one with `uvicorn --factory`. Nothing global is created at import time, so importing the code never needs a database.

**Lifespan: shared resources per process.** Opening a database connection per request is slow. The lifespan function creates one connection pool at startup, stores it on `app.state`, and closes it at shutdown. Requests borrow connections from the pool.

**Liveness vs readiness.** Two different questions a platform such as Cloud Run or Kubernetes asks:

| Endpoint | Question | Checks | On failure the platform... |
| --- | --- | --- | --- |
| `/healthz` | Is the process alive? | Nothing external | restarts the container |
| `/readyz` | Can it serve traffic now? | Database, Redis, ... | stops sending it requests |

If liveness checked the database, a database outage would make the platform restart every healthy container in a loop, making things worse.

**Dependency injection.** `/readyz` gets its list of checks from `get_readiness_checks`, a FastAPI dependency. Tests replace it with `app.dependency_overrides` to simulate a broken database without breaking a real one (see `test_readyz_returns_503_and_hides_details_when_a_check_fails`).

**Don't leak internals.** When a check fails, the error is logged for operators, and the client only sees `"failed"`. Error messages often contain hostnames or connection strings that help an attacker.

**Containers.** The `Dockerfile` has two stages: a build stage that installs dependencies, and a slim runtime stage that copies only the result. The app runs as an unprivileged user, so a compromised process cannot act as root. Dependencies are copied before the code, so Docker reuses the cached dependency layer when only code changes.

**CI.** `.github/workflows/ci.yml` runs on every pull request: lint (Ruff), type check (mypy, strict), tests against real Postgres and Redis containers, and an image build. A red check blocks the merge, so `main` always works.

### Try it

```bash
make up                         # start the stack
curl localhost:8000/healthz     # {"status":"ok"}
curl localhost:8000/readyz      # {"status":"ok","checks":{"database":"ok"}}
docker compose stop postgres
curl -i localhost:8000/readyz   # 503, database failed; /healthz still 200
docker compose start postgres
make test
```

### Exercise 1: add Redis to the readiness check

Redis will hold the job queue and rate limits, so an instance that cannot reach Redis is not ready.

**Goal:** `/readyz` reports `"redis": "ok"` when Redis answers, and returns 503 with `"redis": "failed"` when it does not.

**Tests that must pass:** `backend/tests/exercises/test_exercise_1_redis_readiness.py`

```bash
make exercises
```

**Where:** the two `EXERCISE 1` comments in `backend/app/main.py` and `backend/app/api/health.py`.

**Steps**

1. Create a branch: `git checkout -b feature/redis-readiness`.
2. In the lifespan, create one async Redis client from `settings.redis_url` and store it as `app.state.redis`.
3. At shutdown, close it.
4. Add a `"redis"` entry to `get_readiness_checks` that pings Redis.
5. Run `make exercises`, then `make check`.
6. Commit, push, open a pull request, and paste the link to me for review.

Hint 1: the client

`from redis.asyncio import Redis`, then `Redis.from_url(str(settings.redis_url))`. Look at how the database engine is created and closed in the same function.

Hint 2: the check

A check is a function with no arguments that returns something awaitable and raises on failure. `redis.ping()` raises when Redis is unreachable. Look at how the `"database"` entry wraps `ping_database(engine)` in a lambda.

Hint 3: closing

The async client has an `aclose()` method.

### Check-in questions

Answer in your own words in the journal below before step 1.2.

1. Why does `/healthz` not check the database?
2. What would go wrong if the Redis client were created inside the `/readyz` handler on every request?
3. Why does the response say `"failed"` instead of the exception message?
4. Why are dependencies copied into the Docker image before the code?

## Step 1.2: database tables and migrations

This step creates the first three tables: **tenants** (organizations), **users** (people) and **memberships** (which person belongs to which organization, with which role).

### The big picture

```
tenants                 memberships                users
-------                 -----------                -----
id          <────────── tenant_id                  id
name                    user_id  ──────────────>   email
slug                    role (admin/editor/viewer) name
created_at              created_at                 oidc_issuer, oidc_subject
                                                   created_at
```

A user can belong to several organizations (like being in several Slack workspaces), with a different role in each. The memberships table is the link between them.

### Concepts

**Models: tables described in Python.** Each file in `backend/app/models/` describes one table. For example, in `user.py`:

```python
email: Mapped[str] = mapped_column(String(320), unique=True)
```

Read it as: "there is a column called `email`, it holds text (`str`) of at most 320 characters, and no two users can have the same one." This style of describing tables as Python classes is called an ORM (object-relational mapper); ours is SQLAlchemy.

**Migrations: a history of database changes.** The database in production already has real data in it, so you can't just delete it and recreate the tables whenever the design changes. Instead, every change is written as a small numbered script in `backend/migrations/versions/`:

- `upgrade()` applies the change (for example, "create the users table").
- `downgrade()` undoes it, so a bad deploy can be rolled back.

The database remembers which migrations it has already applied (in a table called `alembic_version`), so `make migrate` only runs the new ones. The tool doing this is Alembic.

Two rules every team follows:

1. **Never edit a migration that has already been merged.** Other databases have already run it. Write a new migration instead.
2. **Always read a generated migration before committing it.** Alembic guesses the change by comparing models with the database; it is usually right, but not always (it cannot tell a renamed column from a deleted one plus a new one, for example).

**The database enforces the rules, not only Python.** The tables have constraints:

| Rule | How | Why |
| --- | --- | --- |
| Two organizations cannot share a slug | `unique=True` | Slugs appear in URLs |
| Slugs look like `acme-corp` | a check constraint | No spaces or capitals in URLs |
| Emails are stored lowercase | a check constraint | `Ana@x.com` and `ana@x.com` are the same person |
| A user joins an organization once | the primary key is the pair (tenant_id, user_id) | One role per organization |
| Deleting an organization deletes its memberships | `ondelete="CASCADE"` | No orphan rows left behind |

Even if the Python code has a bug one day, the database still refuses bad data. This is called defense in depth: several independent layers of protection.

**Random UUID ids, not 1, 2, 3.** An id like `3f2a9c1e-5b7d-...` instead of `42` means nobody can guess other customers' URLs by changing a number, and ids don't reveal how many customers you have.

**Tests that clean up after themselves.** Every database test runs inside a transaction that is cancelled (rolled back) at the end. Whatever a test inserts disappears afterwards, so every test starts from empty tables and tests never affect each other. Tests use their own database, `learn_test`, rebuilt from the migrations on every run, so your local data is never touched.

**The drift test.** `tests/test_migrations.py` compares the models with the database the migrations built. If someone changes a model but forgets the migration, this test fails in CI before the mistake reaches production.

### Try it

```bash
make up
make migrate           # creates the tables in your local database
make db-shell          # opens a SQL prompt
```

At the `learn=#` prompt, type these one at a time:

```sql
\dt
\d users
INSERT INTO tenants (id, name, slug) VALUES (gen_random_uuid(), 'Acme', 'Acme Corp');
SELECT * FROM alembic_version;
\q
```

- `\dt` lists the tables.
- `\d users` shows the users table: its columns and constraints.
- The `INSERT` fails, because `Acme Corp` breaks the slug rule. Read the error: it names the constraint, `ck_tenants_slug_format`.
- `alembic_version` shows which migration the database is at.

### Exercise 2: remember when a user last logged in

We want to show admins when each person last signed in. That needs a new column on the users table, `last_login_at`: a date and time, empty for someone who has never logged in.

**Tests that must pass:** `backend/tests/exercises/test_exercise_2_last_login.py`, plus everything in `make check` (including the drift test).

Do the steps in order and run the command each one gives you.

**Step 1: create a branch**

```bash
git checkout main
git pull
git checkout -b feature/last-login
make exercises        # the 2 new tests fail: that's your starting point
```

**Step 2: add the column to the model**

Open `backend/app/models/user.py`. You need to change two places.

At the top, the imports. A column holding a date and time needs two things imported: Python's `datetime` type and SQLAlchemy's `DateTime` column type. Change the top of the file to:

```python
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String, UniqueConstraint
```

Then, inside the `User` class, below the `oidc_subject` line, add one line for the new column. Look at how the other columns are written. Yours needs:

- the name `last_login_at`
- the Python type `datetime | None`. The `| None` means "it can be empty".
- the column type `DateTime(timezone=True)`. Always store times with their time zone: a time without a zone is ambiguous.

Save the file. If you run `make test` now, the drift test fails: the model has a column the database doesn't. That's expected, and it's exactly the mistake that test exists to catch.

**Step 3: generate the migration**

```bash
make migration name="add last login to users"
```

A new file appears in `backend/migrations/versions/`. **Open it and read it.** In `upgrade()` you should find one `op.add_column(...)` for `last_login_at`, and in `downgrade()` one `op.drop_column(...)`. If you see anything else, stop and ask.

**Step 4: apply it and test**

```bash
make migrate
make exercises        # 4 passed
make check            # all green
```

**Step 5: check that undo works**

```bash
make downgrade        # removes the column from your local database
make migrate          # adds it back
```

**Step 6: commit, push, pull request.** Include the model change and the new migration file in the same commit: they belong together. Then send me the link.

Hint: the model line

It has the same shape as the `email` line, with a different name, type and column type: `name: Mapped[python type] = mapped_column(column type)`.

Hint: "Target database is not up to date"

Run `make migrate` first, then `make migration ...` again. Alembic only creates a new migration when your database already has all the previous ones.

### Check-in questions

1. Why can't we just delete and recreate the tables when the design changes, like we can locally?
2. Why does the database check the slug format when the API could check it too?
3. What happens to a user when the organization they belong to is deleted? What happens to their membership?
4. Why does every database test run inside a transaction that gets rolled back?

## Step 1.3: row-level security (tenant isolation)

This step makes the **database itself** guarantee that one organization can never see another organization's data, even if our code has a bug.

### The problem

Every organization's memberships live in the same `memberships` table. To show Acme its members, the code must remember to ask for Acme's rows only:

```sql
SELECT * FROM memberships WHERE tenant_id = '<acme id>';
```

Now imagine one day someone writes a new feature and forgets the `WHERE tenant_id = ...` part. Acme would see Globex's members. In a real product that is a data breach: the worst kind of bug a multi-tenant SaaS can have, and one of the most common.

Checking every query in code review is not enough: people miss things. We want a safety net that works even when the code is wrong.

### The idea: the database adds the filter by itself

Postgres has a feature called **row-level security** (RLS). You attach a rule, called a **policy**, to a table:

> "Only show rows whose `tenant_id` equals the tenant this request is acting for."

From then on, Postgres adds that condition to **every** query on the table, automatically. The forgotten `WHERE` no longer matters: the database adds it anyway.

Think of a hotel key card: it opens only your own room, whichever door you try. You don't need to remember which doors not to open.

### How it works in our code, step by step

1. **A restricted role.** The migration creates a database role called `app_user`. The policies apply to it. The table owner (who runs migrations) is not restricted, like a hotel manager's master key.
2. **Saying which tenant we act for.** Before running a request's queries, the API calls `set_tenant()` in `backend/app/db/tenancy.py`. It runs two commands:
   ```sql
     SET LOCAL ROLE app_user;                              -- use the restricted key card
     SELECT set_config('app.tenant_id', '<acme id>', true); -- the card is for Acme's rooms
   ```

     `LOCAL` and the `true` mean: only for this transaction. When the request ends, both are forgotten, so the next request on the same connection can't inherit Acme's card by accident.
3. **The policies** (in `backend/migrations/versions/20261214_0003_row_level_security.py`):
   - On `tenants`: a tenant sees only its own row.
   - On `memberships`: a tenant sees, changes and deletes only its own rows (`USING`), and cannot create a row for another tenant (`WITH CHECK`).
4. **No tenant set = nothing visible.** If someone forgets to call `set_tenant()`, the setting is empty, and the policy matches no rows. Failing *closed* (showing nothing) is safe; failing *open* (showing everything) would be the breach.

The `users` table has no policy: a person can belong to several organizations, so users don't belong to one tenant. The API will control access to users in step 1.4.

### The tests

`backend/tests/test_tenant_isolation.py` creates two tenants, Acme and Globex, then acts as Acme and runs queries **without any tenant filter**, simulating the bug. It checks that Acme:

- sees only its own memberships and its own tenant row
- cannot update or delete Globex's rows (0 rows affected)
- cannot insert a membership into Globex (the database refuses)

It also checks that with no tenant set, or with an unknown tenant, nothing is visible.

These are some of the most valuable tests in the project. If they ever fail, stop everything.

### Try it

```bash
make migrate
make db-shell
```

At the `learn=#` prompt, paste these one at a time. First, as the owner, create two organizations:

```sql
INSERT INTO tenants (id, name, slug) VALUES
  ('11111111-1111-1111-1111-111111111111', 'Acme', 'acme'),
  ('22222222-2222-2222-2222-222222222222', 'Globex', 'globex');
SELECT slug FROM tenants;
```

You see both: the owner has the master key.

Now act like the API does:

```sql
BEGIN;
SET LOCAL ROLE app_user;
SELECT slug FROM tenants;
```

**0 rows.** The restricted role with no tenant set sees nothing.

```sql
SELECT set_config('app.tenant_id', '11111111-1111-1111-1111-111111111111', true);
SELECT slug FROM tenants;
```

**Only** `acme`**.** The query has no `WHERE`, yet Globex is hidden.

```sql
ROLLBACK;
SELECT slug FROM tenants;
\q
```

After `ROLLBACK` the transaction is over, the role and tenant are forgotten, and you see both again as the owner.

### Exercise 3: break it on purpose

Security code is only trustworthy if you've seen its tests catch a failure. In this exercise you switch the protection off, watch the tests catch it, then put it back. No Python to write.

**Step 1: create a branch, and check everything is green**

```bash
git checkout main
git pull
git checkout -b test/break-row-level-security
make test
```

**Step 2: switch off row-level security on** `memberships`

Open `backend/migrations/versions/20261214_0003_row_level_security.py`. Find these two lines:

```python
    op.execute("ALTER TABLE memberships ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE memberships FORCE ROW LEVEL SECURITY")
```

Put a `#` at the start of each line (after the spaces), which turns them into comments that Python ignores:

```python
    # op.execute("ALTER TABLE memberships ENABLE ROW LEVEL SECURITY")
    # op.execute("ALTER TABLE memberships FORCE ROW LEVEL SECURITY")
```

Save.

**Step 3: run the tests**

```bash
make test
```

Several tests in `test_tenant_isolation.py` now fail. Read the short summary at the bottom: which tests failed? Pick one and read its error. What did Acme see or do that it shouldn't have?

**Step 4: write down what you saw** in your journal (Step 1.3 below): which tests failed, and in one sentence what each failure would mean for a real customer.

**Step 5: put it back**

```bash
git checkout -- backend/migrations/versions/20261214_0003_row_level_security.py
make test
```

`git checkout -- <file>` throws away your changes to that file. All green again.

**Step 6: one more experiment (optional).** Instead, remove only the `FORCE` line, and run the tests. Do they still pass? Look up what `FORCE ROW LEVEL SECURITY` does and write the answer in your journal. (Hint: it's about who owns the table. Our tests act as `app_user`, not the owner, so think about why it is still worth having.)

**Step 7: commit only your journal**, then push and open a pull request:

```bash
git status            # the migration file must NOT be listed
git add docs/
git commit -m "Exercise 3: journal on breaking row-level security"
git push -u origin test/break-row-level-security
```

### Check-in questions

1. In your own words: what problem does row-level security solve that code review doesn't?
2. Why does a missing tenant show *nothing* instead of *everything*? Why does that matter?
3. Why are the role and tenant set with `LOCAL` (only for the current transaction)?
4. Why doesn't the `users` table have a tenant policy?

## Journal

Write a few lines per step: what you learned, what confused you, what broke and how you fixed it.

### Step 1.1

- 1) the /healthz only checks my own process not the database, if it checked the database it would fail.
- 2) each request would be slow and would pay the cost and with a lot of connections it would overload redis
- 3) it says failed instead of showing the ports or the secrets
- 4) for build speed, if nothing changed it just uses the build from last time

### Step 1.2

- 1) Production already has real data, so a migration changes the tables and keeps the rows, while dropping and recreating them would delete everything.
- 2) The API is only one way data gets in, so the database still rejects a bad slug if a script, a SQL prompt, or a bug skips that check.
- 3) Deleting an organization deletes that person's membership in it and leaves the person, because they may belong to other organizations.
- 4) Each test writes inside a transaction that is rolled back, so its rows disappear and the next test still starts from empty tables.

### Step 1.3

- - Failed tests (after switching off RLS on memberships):

    - `test_a_tenant_sees_only_its_own_memberships`: Acme saw 3 rows instead of 2. A customer would see another company's members.

    - `test_without_a_tenant_nothing_is_visible`: with no tenant set, 3 rows were visible instead of 0. A bug that forgets to set the tenant would show everyone's data.

    - `test_an_unknown_tenant_sees_nothing`: a fake tenant id saw 3 rows. Anyone with a made-up id could read all data.

    - `test_a_tenant_cannot_change_another_tenants_rows`: Acme changed 1 of Globex's rows. A customer could change another company's roles.

    - `test_a_tenant_cannot_delete_another_tenants_rows`: Acme deleted Globex's row. A customer could remove another company's members.

    - `test_a_tenant_cannot_add_rows_to_another_tenant`: the database accepted the insert. A customer could add themselves to another company.

  - Questions:

    1. RLS checks every query inside the database, even when a developer forgets the tenant filter. A code review can miss a forgotten filter; the database never does.

    2. An empty tenant becomes NULL, and `tenant_id = NULL` is never true, so no rows match. It fails closed: if something is wrong, show nothing instead of leaking everything.

    3. Connections are reused between requests. LOCAL means the role and tenant are forgotten when the transaction ends, so the next request can't inherit the previous customer's tenant.

    4. `users` has no tenant_id: one person can belong to several tenants. Tenant links live in `memberships`, which is protected. Which users you can see will be checked in the API (step 1.4).
