import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message
from sqlalchemy.exc import SQLAlchemyError

from bot.commands import dispatch
from bot.database import engine


async def respond(message: Message, db):
    user = message.from_user
    if not message.text.strip():
        return
    try:
        reply = await dispatch(
            db, user.id, user.full_name, message.text, user.language_code
        )
    except (OSError, SQLAlchemyError) as exc:
        logging.getLogger(__name__).error("Command failed (%s)", type(exc).__name__)
        reply = "Ошибка сервиса" if user.language_code == "ru" else "Service error"
    await message.answer(reply, protect_content=True)


async def main():
    db = engine()
    dispatcher = Dispatcher()
    dispatcher.message.register(respond, F.chat.type == "private", F.text)
    async with Bot(os.environ["BOT_TOKEN"]) as bot:
        await bot.delete_webhook()
        try:
            await dispatcher.start_polling(bot, db=db)
        finally:
            await db.dispose()


if __name__ == "__main__":
    asyncio.run(main())
