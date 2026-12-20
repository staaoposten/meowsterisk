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


async def check_tls(host, port):
    context = ssl.create_default_context(cafile="/tmp/fullchain.pem")
    _, writer = await asyncio.open_connection(
        "manager", port, ssl=context, server_hostname=host
    )
    try:
        print("TLS valid until", writer.get_extra_info("peercert")["notAfter"])
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except ssl.SSLError as exc:
            # A SIP keepalive can arrive while the verified TLS session closes.
            if exc.reason != "APPLICATION_DATA_AFTER_CLOSE_NOTIFY":
                raise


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
        await check_tls(host, int(os.environ["SIP_PORT"]))
    async with Bot(os.environ["BOT_TOKEN"]) as bot:
        print("Telegram", (await bot.get_me()).username)


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(diagnose(), 35))
