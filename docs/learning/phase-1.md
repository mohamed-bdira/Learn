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

## Step 1.4: sign-in and roles

This step answers two questions on every request: **who are you?** (sign-in) and **what may you do here?** (roles). Take it slowly: read one part, then look at the file it points to.

### The big picture: three players

1. **The sign-in provider** (Google, for example). It checks the person's password and two-factor code. We never see or store passwords: that is the provider's job, and it does it better than we could.
2. **The frontend** (step 1.5). It sends the person to Google, and Google sends them back with a **token**.
3. **Our API** (this step). Every request from the frontend carries that token. The API checks it, then decides what the person may do.

```
person -> Google: "I'm Ana, here's my password"
Google -> frontend: "here is a signed token saying this is Ana"
frontend -> API: GET /api/me   with header   Authorization: Bearer <token>
API: checks the token, finds Ana's account, answers
```

This standard way of doing it is called **OpenID Connect** (OIDC). Because it is a standard, our API works with any provider that follows it.

### Concepts

**1. A token is like a passport.** A passport says who you are, who issued it (a government), and until when it is valid. A border officer doesn't call your government: they check the passport's security features and trust it. Our API does the same with tokens: it checks them itself, on every request, without calling Google.

**2. What a token (JWT) looks like.** A JWT ("JSON Web Token", say "jot") is three pieces of text joined by dots:

```
header.payload.signature
```

- **header**: which key and algorithm signed it.
- **payload**: the facts, called **claims**: who issued it (`iss`), who it is for (`aud`), the person's id (`sub`), their email, and when it expires (`exp`).
- **signature**: the proof that the provider wrote it, and that nobody changed a single letter since.

**Important:** the header and payload are **not secret**. They are only encoded (base64), not encrypted. Anyone holding a token can read it. So we never put secrets in tokens, and we never trust one just because it's readable. You'll see this yourself in *Try it*.

**3. The signature: a wax seal.** The provider has two keys that belong together:

- a **private key**, which only the provider has: it *makes* the seal;
- a **public key**, which anyone can download: it *checks* the seal.

The provider publishes its public keys at a URL (the **JWKS**, "JSON Web Key Set"). Our API downloads them and checks each token's seal. Someone who changes the payload (say, swaps in another email) breaks the seal. Someone who makes their own token can't make Google's seal, because they don't have Google's private key.

**4. A valid seal is not enough.** A real Google token can still be the wrong token. We also check the claims:

| Claim | Question | Why |
| --- | --- | --- |
| `iss` (issuer) | Was it issued by *our* provider? | Don't trust passports from a country we don't know. |
| `aud` (audience) | Was it made *for our app*? | A token Google made for another website must not open ours. |
| `exp` (expires) | Is it still valid? | A stolen token stops working soon (about an hour). |
| `sub` (subject) | Who is it? | The provider's permanent id for the person. |

**5. Never let the token choose how it's checked.** The header says which algorithm was used. Attackers write `"alg": "none"` (meaning "no seal, trust me"), or pick a different algorithm to trick the checker. So our API accepts **one** algorithm, RS256, whatever the token claims. That's `ALLOWED_ALGORITHMS` in `backend/app/auth/tokens.py`.

**6. Three different "no" answers.**

| Code | Meaning | Example |
| --- | --- | --- |
| **401** Unauthorized | We don't know who you are. | No token, a forged one, an expired one. |
| **403** Forbidden | We know you, but you may not do this. | A viewer tries to remove a member. |
| **404** Not Found | You are not a member of this tenant. | Carol (Globex) asks for Acme's members. |

Why 404 and not 403 for Carol? A 403 would tell her "Acme exists, you just can't see it". 404 tells her nothing.

**7. Roles.** Each membership has a role: **viewer** < **editor** < **admin**. Each role can do everything the roles below it can. Each endpoint says the lowest role it needs:

```python
access: TenantAccess = Depends(require_role(Role.ADMIN))
```

You can read that line as: "before running this endpoint, make sure the caller is at least admin of this tenant".

**8. The first sign-in creates the account.** The first time Ana's token arrives, we create her user ("just-in-time provisioning"). Afterwards we find her by issuer + subject, **never by email**: email addresses can be given to someone else, subjects never are. Two safety rules:

- The provider must have **verified** the email.
- If another sign-in already uses that email, we refuse. Linking them automatically would let a stranger take over Ana's account.

### How a request flows through the code

FastAPI **dependencies** are small functions that run before an endpoint. An endpoint lists what it needs, and FastAPI runs the chain. For `DELETE /api/tenants/{tenant_id}/members/{user_id}`:

1. `get_identity` (`backend/app/api/deps.py`) reads the `Authorization` header and asks `TokenVerifier.verify()` (`backend/app/auth/tokens.py`) to check the token. If anything is wrong: **401**.
2. `get_current_user` finds or creates the user (`backend/app/auth/users.py`). If refused: **403**.
3. `get_tenant_access` calls `set_tenant()` from step 1.3, so row-level security now protects the rest of the request, then loads the caller's membership. If there's none: **404**.
4. `require_role(Role.ADMIN)` compares the roles. If the role is too low: **403**.
5. Only now does the endpoint `remove_member` (`backend/app/api/members.py`) run.

All of it happens in one database transaction (`get_session`). If anything fails, nothing is saved.

**Settings.** The API trusts the provider named by three settings: `OIDC_ISSUER`, `OIDC_AUDIENCE` and `OIDC_JWKS_URL` (see `.env.example`). We set them in step 1.5. Until then, every request that needs sign-in gets 401. That's failing closed again, like step 1.3.

### The tests

We can't sign in to Google in a test. So `backend/tests/tokens.py` has a **fake provider**: it creates its own key pair and makes real, signed tokens. The tests tell the API to trust that fake provider.

- `tests/test_sign_in.py`: one valid token is accepted. Then each way to cheat is refused: no token, garbage, another key, a changed payload, `alg: none`, an expired token, a token for another app, from another issuer, an unverified email, someone else's email.
- `tests/test_roles.py`: Acme has Ana (admin) and Bob (viewer); Globex has Carol (admin). Bob can list members but not remove them; Ana can remove Bob but not herself; Carol can't even see that Acme exists.
- `tests/test_signing_keys.py`: keys are downloaded once, not on every request, and fetched again when the provider changes its key.

### Try it

**1. Look inside a token.** In the WSL terminal, in `~/Learn`:

```bash
git checkout main
git pull
make token
```

You'll see a long token, then its header and payload, readable by anyone. Find `iss`, `aud`, `sub` and `exp`. (`exp` is a number of seconds since 1 January 1970: computers count time that way.)

**2. Knock on the API's door.** Start Postgres and Redis only, then run the API on your machine:

```bash
docker compose up -d postgres redis
docker compose stop api   # in case `make up` started the API container: it uses port 8000 too
make migrate
make api
```

Why not `make up`? It also starts the API **in Docker**, on port 8000. `make api` starts a second copy on your machine, on the same port 8000, and two programs can't listen on one port: you'd get `Address already in use`.

Open a **second** terminal (the first one is busy running the API), go to `~/Learn`, and try:

```bash
curl -i http://localhost:8000/api/me
```

`401 Unauthorized`, and a header `www-authenticate: Bearer`: the API is saying "show me a token".

Now send the token from `make token`. Copy the long line and paste it instead of `PASTE_HERE`:

```bash
curl -i -H "Authorization: Bearer PASTE_HERE" http://localhost:8000/api/me
```

Still **401**. The token is real and well-formed, but our API doesn't trust the fake provider's key. That's exactly what should happen: making a token is easy for anyone, and only a token sealed by the provider we trust gets in. In the first terminal, the API's log says why: `Sign-in is not configured`.

Stop the API with **Ctrl+C**.

**3. Run the tests**, and read `tests/test_sign_in.py` from top to bottom. Each test is short, and its name says what it proves.

```bash
make test
```

### Exercise 4: remember when a user signs in

In step 1.2 you added the `last_login_at` column. Now you'll fill it in.

The catch: with tokens, "signing in" happens on **every** request, because each request carries the token. Writing the time to the database on every request would turn every read into a write. So we update it **at most every 15 minutes**.

Your job is to write the body of one small function, `record_login`, in `backend/app/auth/users.py`:

```python
def record_login(user: User, now: datetime) -> None:
    ...
    # TODO(exercise 4): replace this line with your code.
    return
```

The rule, in plain words. Set `user.last_login_at` to `now` when **either**:

- the user has never signed in: `user.last_login_at` is `None`, **or**
- the last recorded sign-in is 15 minutes old or older: `now - user.last_login_at` is greater than or equal to `LOGIN_UPDATE_INTERVAL`.

Otherwise, do nothing.

**Steps:**

1. Create a branch:
   ```bash
    git checkout main
    git pull
    git checkout -b feature/record-last-login
   ```
2. See the exercise's tests fail (3 fail, 1 passes already):
   ```bash
    make exercises
   ```
3. Write your code in `record_login` (delete the two TODO lines: the comment and `return`). Save with **Ctrl+S**.
4. Run `make exercises` until it's all green, then `make check`.
5. Write your answers to the check-in questions in the journal (Step 1.4, at the bottom of this file).
6. Commit, push, open a pull request, and send me the link:
   ```bash
    git add backend/ docs/
    git commit -m "Exercise 4: record when a user signs in"
    git push -u origin feature/record-last-login
   ```

**Hint 1 (read only if stuck): the shape.** It's one `if` with two conditions joined by `or`, and one line inside it:

```python
if <first condition> or <second condition>:
    user.last_login_at = now
```

**Hint 2 (read only if stuck): the conditions.** In Python, "is nothing" is written `x is None`. Subtracting two dates gives a duration, so `now - user.last_login_at` is a duration, and you can compare it with `>=` to `LOGIN_UPDATE_INTERVAL`, which is also a duration (15 minutes).

**Hint 3 (read only if stuck): why the order matters.** Python checks the left side of `or` first, and stops as soon as it's true. If `last_login_at` is `None`, the right side is never run. That's good, because `now - None` would crash. So put the `is None` check **first**.

### Check-in questions

1. A JWT's payload can be read by anyone. Why is it still safe to trust what it says?
2. Why do we check `aud` (audience), when the token's seal is valid and it really comes from Google?
3. Why do we find users by issuer + subject, and not by email?
4. Carol (Globex) asks for Acme's members. Why does she get 404 and not 403?
5. Removing Bob from Acme works straight away, even though his token is still valid for up to an hour. Why? (Hint: where does the API read his role from?)

## Step 1.5: the website, with a real Google sign-in

This step adds the website (the **frontend**) in `frontend/`. At the end, you click "Sign in with Google", choose your account, and the page says **Signed in as <your name>**. That sentence comes from **our API**, which checked your Google token with the code from step 1.4.

This step has more setup than coding. Do it in order, and don't skip any steps.

### The big picture: the sign-in dance

There are four players now: you (the browser), our website (Next.js), Google, and our API.

```
1. You click "Sign in with Google"          browser  -> website  /auth/login
2. The website sends you to Google          website  -> browser  "go to accounts.google.com"
3. You choose your account at Google        browser  -> Google
4. Google sends you back with a code        Google   -> browser  "go to /auth/callback?code=..."
5. The website trades the code for tokens   website  -> Google   (directly, server to server)
6. The website keeps the token in a cookie  website  -> browser  (encrypted: you can't read it)
7. Each page asks the API who you are       website  -> API      Authorization: Bearer <token>
```

Steps 1 to 6 happen once. Step 7 happens on every page.

Why a **code** first, and the token only in step 5? The code travels through your browser's address bar, where it could leak (browser history, extensions). On its own it's worthless: only our website's server can trade it for tokens, because it needs our **client secret**, which only the server knows.

### Concepts

**1. Next.js runs code in two places.** Some of our TypeScript runs on the **server** (the `next` process in your terminal), and some can run in the **browser**. Everything in this step runs on the server:

- `src/app/page.tsx` is a **server component**: the server builds the HTML and sends it, ready-made.
- `src/app/auth/*/route.ts` are **route handlers**: small server endpoints, like FastAPI endpoints.

The files that hold secrets start with `import "server-only"`. If a browser component ever imports one, the build fails, so a secret can't end up in the browser by mistake.

**2. Where the token lives: in a cookie the browser can't read.** A **cookie** is a small value the browser stores and sends back to the website on every request. Ours has these settings (in `src/lib/auth/session.ts`):

| Setting | Meaning | Protects against |
| --- | --- | --- |
| `httpOnly` | The page's JavaScript can't read it | A malicious script stealing the token |
| `sameSite: "lax"` | Not sent when another website starts the request | Other websites acting as you |
| `secure` | Only sent over HTTPS (in production) | Someone listening on public Wi-Fi |
| encrypted | The value is scrambled with `AUTH_SECRET` | You (or anyone) reading or changing it |

This pattern is called **backend for frontend**: the token stays on our server side, and the browser only holds a sealed envelope it can't open.

**3. No CORS needed.** You may have heard of CORS errors. CORS is a browser rule about which websites may call an API *from the browser*. Our browser never calls the API: only our website's server does (step 7). So there's nothing to configure.

**4. Three random values protect the dance.** In `src/app/auth/login/route.ts`, before sending you to Google, we create three random values and keep them in a short-lived cookie:

- **state**: Google sends it back unchanged in step 4. If it doesn't match ours, someone else started this sign-in, so we refuse.
- **nonce**: Google puts it inside the token. If it doesn't match, the token wasn't made for this sign-in.
- **PKCE** (say "pixie"): we send only a fingerprint (hash) of a secret value. Trading the code in step 5 needs the original value, so a stolen code is useless.

You don't need to remember the details. The idea is: **every step checks that it belongs to the same sign-in.** The library `openid-client` does these checks for us in `src/app/auth/callback/route.ts`.

**5. The session lasts one hour.** Google's token expires after about an hour, and our cookie expires at the same time. Then the page shows "Sign in with Google" again. Real products renew tokens silently; we'll keep it simple for now.

### Setup, part 1: install Node.js

Node.js runs JavaScript and TypeScript outside the browser. We use version 24 (the number is in the `.nvmrc` file). In the **WSL terminal**:

```bash
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
```

**Close the terminal and open a new one** (so it finds the new `nvm` command), then:

```bash
cd ~/Learn
nvm install
node --version
```

`nvm install` reads `.nvmrc` and installs Node 24. `node --version` should print `v24.` and some numbers.

Then install the website's packages:

```bash
git checkout main
git pull
make web-install
```

### Setup, part 2: create a Google sign-in client

Google needs to know our website before it will sign people in to it. It's free and needs no credit card. Google sometimes renames these menus: if something looks different, look for the closest name, or ask me.

1. Go to **https://console.cloud.google.com** and sign in with your Google account.
2. At the top, click the project list, then **New project**. Name it `learn`, click **Create**, and make sure it is selected at the top.
3. In the search bar, type **Google Auth Platform** and open it. Click **Get started**:
   - App name: `Learn`; user support email: your email. **Next**.
   - Audience: **External**. **Next**.
   - Contact email: your email. **Next**, tick the agreement, **Create**.
4. In the left menu, click **Audience**. Under **Test users**, click **Add users** and add **your own Gmail address**. While the app is in "Testing", only these people can sign in.
5. In the left menu, click **Clients**, then **Create client**:
   - Application type: **Web application**
   - Name: `Learn local`
   - Under **Authorized redirect URIs**, click **Add URI** and enter exactly: `http://localhost:3000/auth/callback`
   - Click **Create**.
6. A window shows your **Client ID** and **Client secret**. Keep it open for the next part.

The **client secret** is a password. Never commit it, never paste it in a chat (including to me), never put it in a screenshot. It only goes in the `.env` files below, which git ignores.

### Setup, part 3: the settings files

**The website's settings.** In the WSL terminal:

```bash
cd ~/Learn/frontend
cp .env.example .env.local
openssl rand -base64 32
```

The last command prints a random string. Open `frontend/.env.local` in Cursor and fill in:

- `AUTH_SECRET=` the random string you just printed
- `OIDC_CLIENT_ID=` your Client ID (it ends with `.apps.googleusercontent.com`)
- `OIDC_CLIENT_SECRET=` your Client secret

**The API's settings.** The API must trust Google's tokens made for your Client ID:

```bash
cd ~/Learn
cp .env.example backend/.env
```

Open `backend/.env` in Cursor. At the bottom, remove the `# ` at the start of the three `OIDC_` lines, and put your **Client ID** after `OIDC_AUDIENCE=`:

```
OIDC_ISSUER=https://accounts.google.com
OIDC_AUDIENCE=your-client-id.apps.googleusercontent.com
OIDC_JWKS_URL=https://www.googleapis.com/oauth2/v3/certs
```

Save both files. Check that git ignores them: `git status` must **not** list `.env.local` or `backend/.env`.

### Try it

You need **three terminals** this time, all in `~/Learn`. In Cursor, the **+** in the terminal panel opens a new one.

**Terminal 1**, the database, then the API:

```bash
docker compose up -d postgres redis
docker compose stop api
make migrate
make api
```

**Terminal 2**, the website:

```bash
make web
```

Wait for `Ready`.

**In your browser on Windows**, open **http://localhost:3000**. Click **Sign in with Google**, choose your account, and you should see **Signed in as** your name. 🎉

Now look at what happened:

1. **Terminal 1** (API) shows `GET /api/me HTTP/1.1" 200 OK`: the website asked the API who you are, with your Google token.
2. **The cookie:** press **F12** in the browser, open the **Application** tab, then **Cookies** > `http://localhost:3000`. There's one cookie, `session`. Its value is unreadable, and **HttpOnly** is ticked.
3. **Your user row**, in **Terminal 3**:
   ```bash
   make db-shell
   ```
   ```sql
   SELECT email, name, last_login_at FROM users;
   \q
   ```
   That's you, created by step 1.4 on your first sign-in. `last_login_at` is filled in by **your Exercise 4 code**.
4. Click **Sign out**: the cookie disappears from the Application tab.
5. **When the API is down:** sign in again, stop the API in Terminal 1 (**Ctrl+C**), and reload the page. It says "Something went wrong." That's not a very helpful message, and it's what you'll fix in Exercise 5. Start the API again with `make api`.

When you're done, stop the website and the API with **Ctrl+C** in their terminals.

If something fails, the reason is usually in **Terminal 2** (the website's log). The most common causes are a typo in `.env.local`, or a redirect URI that isn't exactly `http://localhost:3000/auth/callback`. Send me the error, never the secrets.

### Exercise 5: helpful error messages

When the API call fails, the page shows `describeProblem(status)`, from `frontend/src/lib/problems.ts`. Right now it always says "Something went wrong.". Your job is to choose the right message for each status code.

This is **TypeScript**, not Python, but the idea is the same as Exercise 4: a few `if`s. The messages are already written, in `MESSAGES`. You only choose which one to return:

| Status | Return |
| --- | --- |
| 401 | `MESSAGES.expired` |
| 403 | `MESSAGES.forbidden` |
| 404 | `MESSAGES.notFound` |
| 0 (the API didn't answer at all), or 500 to 599 | `MESSAGES.unavailable` |
| anything else | `MESSAGES.unknown` |

**Steps:**

1. Create a branch:
   ```bash
   git checkout main
   git pull
   git checkout -b feature/error-messages
   ```
2. See the tests fail:
   ```bash
   cd frontend
   npm run exercises
   ```
3. In `describeProblem`, replace the two TODO lines (`void status;` and `return MESSAGES.unknown;`) with your code. Save with **Ctrl+S**.
4. Run `npm run exercises` until it's all green. Then go back with `cd ..` and run `make check`.
5. Try it in the browser: sign in, stop the API, and reload. You should now see your "unavailable" message.
6. Write your answers to the check-in questions in the journal (Step 1.5).
7. Commit, push, open a pull request, and send me the link:
   ```bash
   git add frontend/ docs/
   git commit -m "Exercise 5: helpful error messages"
   git push -u origin feature/error-messages
   ```

**Hint 1 (read only if stuck): TypeScript's `if`.** It looks like this. Note the brackets `( )` around the condition, the braces `{ }` around the body, three `=` signs for "equals", and `;` at the end of the line:

```typescript
if (status === 401) {
  return MESSAGES.expired;
}
```

**Hint 2 (read only if stuck): "or" and "and".** TypeScript writes "or" as `||` and "and" as `&&`. "Between 500 and 599" is `status >= 500 && status <= 599`. Put brackets around it when you combine it with an `||`.

**Hint 3 (read only if stuck): the last line.** After all your `if`s, the function still needs to return something for every other status. That's the last line: `return MESSAGES.unknown;`.

### Check-in questions

1. In the sign-in dance, why does Google send back a **code**, and not the token directly?
2. Why do we keep the token in an `httpOnly` cookie, and not somewhere the page's JavaScript can read?
3. Why does our project not need any CORS settings?
4. Where is the client secret stored, and why must it never be in the repository?
5. After an hour, the page asks you to sign in again. Why?

## Step 1.6: the cloud, described as code (OpenTofu)

Until now, everything ran on your computer. This step prepares **Google Cloud**, where the product will run in Phase 4. Before anything runs there, we set up its **foundation**:

- a safe place for OpenTofu's memory (the "state"),
- the Google services we'll need, switched on,
- **protection against costs**: a budget, emails, and a guard that switches billing off.

You won't click around the Google Cloud console to create things. You'll write what you want in files, and a tool called **OpenTofu** makes it happen.

**OpenTofu and Terraform.** The best-known tool for this is **Terraform**, by HashiCorp. In 2023 HashiCorp changed Terraform's licence, and the community created **OpenTofu**: an open-source copy, run by the Linux Foundation. Both read the **same files**, in the same language (often called "the Terraform language" or HCL), and work the same way. We use OpenTofu: it's fully open source, and in December 2026 HashiCorp's own systems were broken into, which made us prefer a tool built and published elsewhere. What you learn here applies to Terraform word for word: you'd type `terraform plan` instead of `tofu plan`. You'll still see the word `terraform` in our files (`terraform { ... }`, `terraform.tfvars`): that's the language's name, kept by OpenTofu so both tools read the same files.

### Concepts

**1. Infrastructure as code.** Clicking in a console works once, but nobody can review it, repeat it, or see later what was done and why. With **infrastructure as code**, the cloud setup lives in files in the repository, like the app's code:

- changes go through a pull request, so they're reviewed and CI checks them;
- the same files can build the setup again in a new project (staging, production);
- `git log` shows who changed what, and why.

**2. OpenTofu is declarative.** You don't write steps ("create a bucket, then..."). You describe the **result** you want, and OpenTofu works out the steps. This is a bucket, from `infra/bootstrap/main.tf`:

```hcl
resource "google_storage_bucket" "state" {
  name     = "${var.project_id}-tfstate"
  location = var.region
  ...
}
```

Read it as: "there should be a storage bucket, which OpenTofu calls `state`, with this name and location". If it doesn't exist, OpenTofu creates it. If it exists but differs, OpenTofu changes it. If it already matches, OpenTofu does nothing.

The words you'll meet:

| Word | Meaning | Example |
| --- | --- | --- |
| **provider** | A plugin that talks to one platform | `google` |
| **resource** | Something OpenTofu creates and manages | a bucket, a topic, a function |
| **data** | Something OpenTofu only reads | the project's number |
| **variable** | An input you give | `project_id`, `region` |
| **output** | A value OpenTofu prints at the end | the state bucket's name |

**3. Plan, then apply.** Two commands do the work:

- `tofu plan`: "what **would** you change?" It shows each resource with `+` (create), `~` (change) or `-` (delete), and **changes nothing**.
- `tofu apply`: shows the plan again, waits for you to type `yes`, and only then makes the changes.

Always read the plan, especially any `-` lines: in the cloud, deleting a database deletes its data.

**4. The state: OpenTofu's memory.** After creating something, OpenTofu writes down what it created in a **state** file. Next time, it compares three things: your files (what you want), the state (what it made), and the cloud (what exists now).

On one laptop, that file can get lost, or two people end up with different copies. So we keep it in a Cloud Storage bucket, with old versions kept so a mistake can be undone. But OpenTofu needs the bucket before it can store its state there: a chicken-and-egg problem. That's why there are two folders:

- `infra/bootstrap/` creates **only** the state bucket, and keeps its own state on your machine. You run it **once**.
- `infra/foundation/` holds everything else, with its state in that bucket.

**5. Protection against costs: three layers.**

1. **The free trial.** New Google Cloud accounts get a free trial. While it lasts, Google **can't charge you**: when it ends, things simply stop until you choose to upgrade.
2. **A budget** (`budget.tf`). When this project's spending reaches 50%, 90% and 100% of 1 (in your account's currency), Google emails you.
3. **A budget guard** (`budget_guard.tf` and `infra/functions/budget_guard/main.py`). Emails don't stop anything, so the budget also sends each update to a small function. When spending goes **over** the budget, the function **unlinks the billing account** from the project. Every paid service stops, so nothing more can be charged.

Google's billing data arrives a few hours late, so spending could pass 1 by a few cents before the guard acts. Small limits everywhere (the guard itself runs at most one copy) keep that tiny.

**6. Least privilege again.** The guard runs as its own **service account** (an identity for a program, not a person) with **one** permission: change this project's billing link. Even if someone found a bug in it, it couldn't read data or create anything.

### What's in `infra/`

| File | What it describes |
| --- | --- |
| `bootstrap/main.tf` | The state bucket (run once) |
| `foundation/versions.tf` | OpenTofu and provider versions (exact versions), where the state lives, labels on everything |
| `foundation/variables.tf` | The inputs: project, billing account, region, budget |
| `foundation/apis.tf` | The Google services we switch on |
| `foundation/budget.tf` | The budget and its Pub/Sub topic |
| `foundation/budget_guard.tf` | The guard function, its permissions, where its code is uploaded |
| `foundation/tests/` | Checks that run with a **fake** Google, in CI, with no account |
| `functions/budget_guard/` | The guard's Python code, with its own tests |
| `terraform.tfvars.example` | Your settings, to copy |

### Setup, part 1: link billing (with the free trial)

1. Go to **https://console.cloud.google.com** and select the project **learn** at the top.
2. In the search bar, type **Billing** and open it. Google offers to **start a free trial** or **link a billing account**. Choose the **free trial**. It asks for a card to check you're a real person. It won't charge it: during the trial nothing is charged, and when the trial ends nothing is charged unless you click "upgrade" yourself.
3. Once it's done, write down two values:
   - **Billing account ID**: on the Billing page, it looks like `012345-6789AB-CDEF01`.
   - **Project ID**: click the project list at the top. It's in the **ID** column, often with numbers added, like `learn-481207`. It's not always the same as the name.

### Setup, part 2: install OpenTofu and the Google Cloud CLI

In the **WSL terminal**, install **OpenTofu** with its official installer. It checks the download's signature before installing:

```bash
cd ~
curl --proto '=https' --tlsv1.2 -fsSL https://get.opentofu.org/install-opentofu.sh -o install-opentofu.sh
chmod +x install-opentofu.sh
./install-opentofu.sh --install-method deb
rm install-opentofu.sh
tofu version
```

`tofu version` should print `OpenTofu v1.` and some numbers.

Then the **Google Cloud CLI** (`gcloud`), so OpenTofu can act as you:

```bash
curl https://packages.cloud.google.com/apt/doc/apt-key.gpg | sudo gpg --dearmor -o /usr/share/keyrings/cloud.google.gpg
echo "deb [signed-by=/usr/share/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" | sudo tee /etc/apt/sources.list.d/google-cloud-sdk.list
sudo apt update && sudo apt install -y google-cloud-cli
gcloud version
```

If `apt update` complains that a repository "does not have a Release file", send me the message: your Ubuntu may be newer than the repository supports, and there's another way to install it.

### Setup, part 3: sign in and fill in your settings

Sign in twice: once for `gcloud` itself, once for programs like OpenTofu ("application default credentials"):

```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project YOUR_PROJECT_ID
```

Each login prints a link (or opens your browser). Sign in with the same Google account, then come back to the terminal.

Then your settings:

```bash
cd ~/Learn
cp infra/terraform.tfvars.example infra/terraform.tfvars
```

Open `infra/terraform.tfvars` in Cursor and fill in your **project ID** and **billing account ID**. These aren't secrets, but they're personal, so git ignores this file.

### Try it: build the foundation

**1. Create the state bucket** (once):

```bash
make infra-bootstrap
```

OpenTofu shows its plan: `+ create` for the bucket and for switching on Cloud Storage. Read it, type `yes`, and press Enter. At the end, it prints `state_bucket = "..."`.

**2. Connect the foundation to that bucket:**

```bash
make infra-init
```

This downloads the Google **provider** (the plugin that talks to Google) and writes its fingerprints into a **lock file**: `infra/foundation/.terraform.lock.hcl` (`infra/bootstrap/` has one too). From now on, OpenTofu refuses any download whose fingerprint differs, so nobody can swap the plugin without it showing up in a pull request.

Before trusting it, check where the plugin came from. OpenTofu doesn't hand out HashiCorp's own files: it **builds the plugins itself**, from the same source code (the same git commit), and publishes them on GitHub under `opentofu/terraform-provider-google`. So we compare your lock file with OpenTofu's published fingerprints:

```bash
SUM=$(curl -sL https://github.com/opentofu/terraform-provider-google/releases/download/v8.12.0/terraform-provider-google_8.12.0_SHA256SUMS | grep linux_amd64 | cut -d' ' -f1)
echo "Published: $SUM"
grep -q "zh:$SUM" infra/foundation/.terraform.lock.hcl && echo "OK: same file OpenTofu published" || echo "DIFFERENT: stop and tell me"
```

If it says **DIFFERENT**, don't continue: send me the output. You'll commit both lock files with Exercise 6.

**3. Look at the plan,** without changing anything:

```bash
make infra-plan
```

Scroll through it. You'll see about 20 resources to create (`+`): the services, the topic, the budget, the two service accounts, the function... At the bottom: `Plan: N to add, 0 to change, 0 to destroy.`

**4. Apply it:**

```bash
make infra-apply
```

Type `yes`. It takes a few minutes, mostly building the function. If it fails with an error about a service "not enabled" or "not been used before", wait one minute and run `make infra-apply` again: switching services on takes a moment to reach all of Google.

**5. Run the plan again:**

```bash
make infra-plan
```

This time it says **No changes**. Your files, the state and the cloud all match. That's the normal, healthy state.

**6. See it in the console:**

- **Billing > Budgets & alerts**: "learn monthly budget".
- **Cloud Run functions** (search for it): `budget-guard`.

**7. Send the guard a pretend update.** This message says you spent 0.10 of a budget of 1:

```bash
gcloud pubsub topics publish budget-alerts --message='{"costAmount": 0.10, "budgetAmount": 1.0}'
```

Wait a minute, then open `budget-guard` in the console, then the **Logs** tab. You should see `Cost 0.1 is within budget 1.0`. The guard read the message and correctly did nothing.

**Don't** send a message with `costAmount` above `budgetAmount`: the guard would really switch billing off. (If that ever happens, go to **Billing** in the console and link the project to your billing account again.)

### Exercise 6: only free-tier regions

`region` decides where things are built. Cloud Storage's free tier only covers three US regions: `us-central1`, `us-east1` and `us-west1`. Right now, nothing stops someone from typing `europe-west1`, or `us-centrall1` with a typo.

Your job is to add a **validation** rule to the `region` variable in `infra/foundation/variables.tf`, so OpenTofu refuses any other value before it touches Google.

There's already an example in the same file: look at `monthly_budget`. Its `validation` block has a `condition` (true means the value is accepted) and an `error_message` (shown when it's false).

**Steps:**

1. Create a branch:
   ```bash
   git checkout main
   git pull
   git checkout -b feature/region-validation
   ```
2. See the exercise's tests fail:
   ```bash
   cd infra/foundation
   tofu init -backend=false
   tofu test -test-directory=exercises
   ```
   The 3 allowed regions pass; `europe-west1` fails because nothing refuses it yet.
3. In `variables.tf`, replace the two `# TODO(exercise 6)` comment lines with a `validation` block. Save with **Ctrl+S**.
4. Run `tofu test -test-directory=exercises` again until it's all green. Then run `tofu fmt` (it fixes spacing), go back with `cd ~/Learn`, and run `make check`.
5. Run `make infra-plan`: it should still say **No changes**, because the region you use is allowed.
6. Write your answers to the check-in questions in the journal (Step 1.6).
7. Commit, push, open a pull request, and send me the link:
   ```bash
   git add infra/ docs/
   git commit -m "Exercise 6: only free-tier regions"
   git push -u origin feature/region-validation
   ```

**Hint 1 (read only if stuck): the shape.** Copy the shape of the `monthly_budget` validation:

```hcl
  validation {
    condition     = <true when the region is allowed>
    error_message = "<what to tell the person>"
  }
```

**Hint 2 (read only if stuck): the condition.** OpenTofu has a function `contains(list, value)`, which is true when the value is in the list. A list is written with square brackets: `["a", "b", "c"]`. The value is `var.region`.

**Hint 3 (read only if stuck): the error message.** It's shown to whoever typed the wrong region, so tell them how to fix it: name the three regions that are allowed.

### Check-in questions

1. Why describe the cloud setup in files instead of clicking in the console?
2. What does `tofu plan` do, and why read it before `tofu apply`?
3. Why is OpenTofu's state kept in a bucket, and not only on your laptop? Why is the bucket versioned?
4. The budget already sends emails. Why do we also need the budget guard?
5. What happens to the project when the guard acts? How would you get it running again?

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

- Failed tests (after switching off RLS on memberships):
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

### Step 1.4

1. it's not encrypted but we still trust it because of the signature that only google can provide
2. we check aud to check who the token belongs to even though it's seal is valid and comes from google and to check which app a token was made for
3. the subject is the id for a person
4. either she doesn't have the needed permisions to check or they are just not a member, we use 404 because it's more secure, 403 says that they exist but you can't see it so it leaks info
5. because the api reads his role from the database?

### Step 1.5

1. google sends me a code that tells me that my login worked, sending me the token would be a security vulnerability and only our server can trade it for a token
2. if we keep the token somewhere the page's javascript can read that means if we inspect the element we will be able to read it and can inject anything we want
3. the browser doesn't call the api only the website's server does
4. the client secret is stored on the machine, if it's in the repo anybody can read it
5. the sessions and the cookie expire at the same time and we don't renew them

### Step 1.6

1. Files can be reviewed, repeated, and looked up later in git; a click in the console happens once and leaves no record of what changed or why.
2. `tofu plan` lists what it would create, change, or delete, and changes nothing. You read it first so you can catch a deletion before `tofu apply` does it for real.
3. A file only on your laptop can be lost, and two people can end up with different copies. The bucket keeps one shared copy, and old versions stay so a bad state can be undone.
4. An email only tells you spending is high. The guard is what actually stops new charges.
5. The guard unlinks billing, so every paid service in the project stops. To start it again, open Billing in the console and link the project to your billing account.
