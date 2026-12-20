import asyncio

from alembic import context

from bot.database import engine


def migrate(connection):
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


async def run():
    db = engine()
    async with db.connect() as connection:
        await connection.run_sync(migrate)
    await db.dispose()


asyncio.run(run())
