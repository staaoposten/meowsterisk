import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import (
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
)
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.exc import SQLAlchemyError

from bot.commands import dispatch
from bot.community import maintain
from bot.database import engine


async def respond(message: Message, db):
    if message.text.strip():
        await answer(message, message.from_user, message.text, db)


async def refresh(query: CallbackQuery, db):
    await query.answer()
    if (
        isinstance(query.message, Message)
        and query.message.chat.id == query.from_user.id
    ):
        await answer(query.message, query.from_user, "/test", db)


async def answer(message, user, command, db):
    try:
        reply = await dispatch(db, user.id, user.full_name, command, user.language_code)
    except (OSError, SQLAlchemyError) as exc:
        logging.getLogger(__name__).error("Command failed (%s)", type(exc).__name__)
        reply = "Ошибка сервиса" if user.language_code == "ru" else "Service error"
    keyboard = None
    if command.split()[0].split("@")[0] in (
        "/test",
        "/start",
        "/help",
        "/menu",
        "/lang",
    ):
        button = InlineKeyboardButton(text="↻  /test", callback_data="test")
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[button]])
    await message.answer(reply, protect_content=True, reply_markup=keyboard)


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


async def main():
    dispatcher = Dispatcher()
    dispatcher.callback_query.register(refresh, F.data == "test")
    dispatcher.message.register(respond, F.chat.type == "private", F.text)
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
