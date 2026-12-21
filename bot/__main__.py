import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import (
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
)
from aiogram.fsm.storage.memory import SimpleEventIsolation

from bot.community import maintain
from bot.database import engine
from bot.menu import callback, respond


async def prepare_polling(bot):
    delay = 2
    while True:
        try:
            # aiogram caches this lookup for its first polling request.
            await bot.me()
            await bot.delete_webhook()
            return
        except TelegramRetryAfter as exc:
            wait = max(1, exc.retry_after)
            reason = "rate limited"
        except (TelegramNetworkError, TelegramServerError) as exc:
            wait = delay
            delay = min(delay * 2, 60)
            reason = type(exc).__name__
        logging.getLogger(__name__).warning(
            "Telegram startup failed (%s). Retrying api.telegram.org in %ds",
            reason,
            wait,
        )
        await asyncio.sleep(wait)


def create_dispatcher():
    dispatcher = Dispatcher(events_isolation=SimpleEventIsolation())
    dispatcher.callback_query.register(callback)
    dispatcher.message.register(respond, F.chat.type == "private", F.text)
    return dispatcher


async def main():
    dispatcher = create_dispatcher()
    async with Bot(os.environ["BOT_TOKEN"]) as bot:
        await prepare_polling(bot)
        db = engine()
        cleanup = asyncio.create_task(maintain(bot, db))
        try:
            await dispatcher.start_polling(bot, db=db)
        finally:
            cleanup.cancel()
            await asyncio.gather(cleanup, return_exceptions=True)
            await db.dispose()


if __name__ == "__main__":
    asyncio.run(main())
