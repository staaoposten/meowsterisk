FROM python:3.13-slim-trixie
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /usr/local/bin/
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev && useradd --system bot
COPY alembic.ini .
COPY migrations migrations
COPY bot bot
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
USER bot
CMD ["sh", "-ec", "rm -f /tmp/migrated && alembic upgrade head && python -m bot.configure && touch /tmp/migrated && exec python -m bot"]
