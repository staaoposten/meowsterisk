FROM python:3.13-slim-trixie
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /usr/local/bin/
RUN apt-get update && apt-get install -y --no-install-recommends sip-tester openssl make git
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen
COPY alembic.ini setup.sh Makefile .env.example ./
COPY bot bot
COPY migrations migrations
COPY tests tests
COPY scripts scripts
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app
