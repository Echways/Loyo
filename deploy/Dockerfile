FROM python:3.15-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

FROM python:3.15-slim
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ALEMBIC_CONFIG=/app/db/alembic.ini
COPY --from=build /app/.venv .venv
COPY db db
COPY loyo loyo
COPY data data
USER 10001:10001
CMD ["python", "-m", "loyo"]
