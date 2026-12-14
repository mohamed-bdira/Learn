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

## Journal

Write a few lines per step: what you learned, what confused you, what broke and how you fixed it.

### Step 1.1

- 1) the /healthz only checks my own process not the database, if it checked the database it would fail.
- 2) each request would be slow and would pay the cost and with a lot of connections it would overload redis
- 3) it says failed instead of showing the ports or the secrets 
- 4) for build speed, if nothing changed it just uses the build from last time
