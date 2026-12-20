import asyncio
import os
import re

from sqlalchemy import text

from bot.database import engine


async def configure():
    db = engine()
    password = os.environ["PBX_PASSWORD"]
    if not re.fullmatch("[a-f0-9]{48}", password):
        raise ValueError("Invalid PBX_PASSWORD")
    async with db.begin() as conn:
        await conn.execute(text(f"ALTER ROLE pbx PASSWORD '{password}'"))
        await conn.execute(
            text("UPDATE transport SET udp=:udp"),
            {"udp": os.environ["SIP_MODE"] == "udp"},
        )
    await db.dispose()


if __name__ == "__main__":
    asyncio.run(configure())
