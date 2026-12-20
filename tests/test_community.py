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
