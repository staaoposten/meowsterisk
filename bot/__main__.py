import asyncio
import os

from aiogram import Bot, Dispatcher


async def main():
    async with Bot(os.environ["BOT_TOKEN"]) as bot:
        await bot.delete_webhook()
        await Dispatcher().start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
