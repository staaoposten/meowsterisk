import os

from sqlalchemy import URL
from sqlalchemy.ext.asyncio import create_async_engine


def engine():
    url = os.getenv("DATABASE_URL") or URL.create(
        "postgresql+asyncpg",
        username="meow",
        password=os.environ["POSTGRES_PASSWORD"],
        host="db",
        database="meow",
    )
    return create_async_engine(url, pool_pre_ping=True, hide_parameters=True)
