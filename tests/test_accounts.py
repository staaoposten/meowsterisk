import asyncio

import pytest
from sqlalchemy import text

from bot.accounts import Rejected, allocate, invite, reset
from bot.commands import dispatch

pytestmark = pytest.mark.integration


async def test_invite_race_and_reset(db):
    async with db.begin() as conn:
        token = await invite(conn)

    async def join(user):
        async with db.begin() as conn:
            return await allocate(conn, user, token=token)

    results = await asyncio.gather(
        *(join(i) for i in range(1, 11)), return_exceptions=True
    )
    assert sum(isinstance(x, Rejected) for x in results) == 9
    async with db.begin() as conn:
        n, owner, before = (await conn.execute(text("SELECT * FROM extensions"))).one()
        await conn.execute(
            text("INSERT INTO ps_contacts(id,endpoint) VALUES ('test',:n)"), {"n": n}
        )
        await reset(conn, owner, n)
        assert before != await conn.scalar(text("SELECT digest FROM extensions"))
        assert not await conn.scalar(text("SELECT count(*) FROM ps_contacts"))
        expired = await invite(conn)
        await conn.execute(text("UPDATE invitations SET expires=now()"))
        with pytest.raises(Rejected):
            await allocate(conn, 100, token=expired)


async def test_commands(db, monkeypatch):
    for k, v in {
        "ADMIN_TELEGRAM_IDS": "1",
        "SIP_PORT": "5061",
        "SIP_HOST": "localhost",
        "SIP_MODE": "tls",
        "OPEN_REGISTRATION": "no",
    }.items():
        monkeypatch.setenv(k, v)

    async def send(user, msg):
        return await dispatch(db, user, "User", msg, "en")

    assert "invitation" in await send(2, "/register")
    assert "SIP 2000" in await send(1, "/assign 2 2000")
    assert "SIP 2001" in await send(1, "/assign 2 2001")
    assert "SIP 3000" in await send(1, "/assign 3 3000")
    assert "unavailable" in await send(3, "/reset 2001")
    assert "usage" in await send(3, "/block 2")
    assert "usage" in await send(3, "/assign 3")
    assert "2000" in await send(2, "/mine")
    assert "OK" in await send(1, "/revoke 2000")
    assert "2000" not in await send(2, "/mine")
    await send(2, "/lang ru")
    await send(1, "/block 2")
    assert "заблокирован" in await send(2, "/register")
