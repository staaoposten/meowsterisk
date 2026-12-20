import asyncio
import os
import socket
import ssl

from aiogram import Bot
from sqlalchemy import text

from bot.database import engine


async def manager():
    reader, writer = await asyncio.open_connection(
        "manager", int(os.environ["AMI_PORT"])
    )
    try:
        secret = os.environ["AMI_SECRET"]
        writer.write(
            f"Action: Login\r\nUsername: monitor\r\nSecret: {secret}\r\nEvents: off\r\n\r\n".encode()
        )
        if b"Response: Success" not in await reader.readuntil(b"\r\n\r\n"):
            raise ConnectionError("AMI login")
        writer.write(b"Action: Ping\r\n\r\n")
        if b"Ping: Pong" not in await reader.readuntil(b"\r\n\r\n"):
            raise ConnectionError("AMI ping")
    finally:
        writer.close()
        await writer.wait_closed()


async def diagnose():
    host = os.environ["SIP_HOST"]
    print("SIP DNS", socket.gethostbyname(host))
    db = engine()
    async with db.connect() as conn:
        print(
            "Realtime extensions",
            await conn.scalar(text("SELECT count(*) FROM ps_endpoints")),
        )
    await db.dispose()
    await asyncio.wait_for(manager(), 8)
    print("AMI OK")
    if os.environ["SIP_MODE"] == "tls":
        context = ssl.create_default_context(cafile="/tmp/fullchain.pem")
        _, writer = await asyncio.open_connection(
            "manager", int(os.environ["SIP_PORT"]), ssl=context, server_hostname=host
        )
        print("TLS valid until", writer.get_extra_info("peercert")["notAfter"])
        writer.close()
        await writer.wait_closed()
    async with Bot(os.environ["BOT_TOKEN"]) as bot:
        print("Telegram", (await bot.get_me()).username)


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(diagnose(), 35))
