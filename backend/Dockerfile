# syntax=docker/dockerfile:1

# ---- Build stage: install dependencies with uv ----
FROM python:3.12-slim AS build
RUN pip install --no-cache-dir "uv>=0.5,<1"
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
# Dependencies first: this layer is cached until the lock file changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations

# ---- Runtime stage: only what the app needs to run ----
FROM python:3.12-slim AS runtime
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1
# Run as an unprivileged user, never as root.
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /data/files && chown appuser /data/files  # where uploads go (STORAGE_DIR)
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY --from=build /app/app ./app
# Migrations ship with the image, so a deploy can run them with the exact same code.
COPY --from=build /app/alembic.ini ./
COPY --from=build /app/migrations ./migrations
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz')"
CMD ["uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8000"]
