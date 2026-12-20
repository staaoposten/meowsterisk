import pytest
from sqlalchemy import text

from bot.accounts import allocate
from bot.commands import dispatch
from bot.community import pending

pytestmark = pytest.mark.integration


async def test_history_and_privacy(db, monkeypatch):
    monkeypatch.setenv("ADMIN_TELEGRAM_IDS", "1")

    async def send(user, msg):
        return await dispatch(db, user, f"User {user}", msg, "en")

    async with db.begin() as conn:
        for i in range(1, 4):
            await allocate(conn, i, admin=True, number=str(2000 + i))
    assert "2002" in await send(1, "/find 2002")
    await send(2, "/hide on")
    assert "2002" not in await send(1, "/book")
    await send(2, "/notify on")
    async with db.begin() as conn:
        await conn.execute(text("SET LOCAL ROLE pbx"))
        await conn.execute(text("SELECT begin_call('2001','2002')"))
        await conn.execute(text("UPDATE calls SET result='NOANSWER'"))
    assert (await pending(db))[0].recipient == 2
    assert "2002" in await send(1, "/history")
    assert "2002" not in await send(3, "/history")
    async with db.begin() as conn:
        await conn.execute(text("UPDATE calls SET started=now()-interval '8 days'"))
    assert not await pending(db)


async def test_rooms_and_media(db, monkeypatch):
    monkeypatch.setenv("ADMIN_TELEGRAM_IDS", "1")
    monkeypatch.setenv("ROOM_LIMIT", "8")
    monkeypatch.setenv("ROOM_MINUTES", "10")

    async def send(msg):
        return await dispatch(db, 1, "User", msg, "en")

    async with db.begin() as conn:
        await allocate(conn, 1, admin=True, number="2222")
    room = await send("/room 4")
    assert "PIN" in room and "👥 4" in room
    assert await send("/room") == room
    assert "usage" in await send("/room 9")
    async with db.begin() as conn:
        await conn.execute(text("UPDATE rooms SET expires=now()"))
        await conn.execute(
            text("INSERT INTO media(number,rx,tx) VALUES ('2222',40,42)")
        )
    await pending(db)
    async with db.connect() as conn:
        assert not await conn.scalar(text("SELECT count(*) FROM rooms"))
    assert "Two-way RTP" in await send("/test")


async def test_delivery_and_opt_out(db, monkeypatch):
    from unittest.mock import AsyncMock

    from bot.community import deliver

    monkeypatch.setenv("ADMIN_TELEGRAM_IDS", "1")
    bot = AsyncMock()
    async with db.begin() as conn:
        for i in [1, 2]:
            await allocate(conn, i, admin=True, number=str(2000 + i))
    await dispatch(db, 2, "User", "/notify on", "en")

    async def missed():
        async with db.begin() as conn:
            await conn.execute(text("SELECT begin_call('2001','2002')"))
            await conn.execute(text("UPDATE calls SET result='OFFLINE'"))

    await missed()
    await deliver(bot, db)
    await deliver(bot, db)
    bot.send_message.assert_awaited_once_with(
        2, "Missed call · 2001 → 2002", protect_content=True
    )
    await missed()
    await dispatch(db, 2, "User", "/notify off", "en")
    await dispatch(db, 2, "User", "/notify on", "en")
    assert not await pending(db)
