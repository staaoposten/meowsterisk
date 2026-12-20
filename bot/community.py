import asyncio
import logging

from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
)
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from bot.accounts import Rejected
from bot.phone import room, test_phone


async def directory(conn, uid, command, args, offset, ru):
    params = {"id": uid}
    if not await conn.scalar(text("SELECT 1 FROM extensions WHERE owner=:id"), params):
        raise Rejected("member")
    if command == "room":
        return await room(conn, uid, args, ru)
    if command == "test":
        return await test_phone(conn, uid, ru)
    if command in ("hide", "notify"):
        if args not in (["on"], ["off"]):
            raise Rejected("usage")
        column = "hidden" if command == "hide" else "notify"
        await conn.execute(
            text(f"UPDATE members SET {column}=:on WHERE id=:id"),
            dict(params, on=args == ["on"]),
        )
        if command == "notify" and args == ["off"]:
            await conn.execute(
                text("UPDATE calls SET pending=false WHERE recipient=:id AND pending"),
                params,
            )
        return "OK"
    if command == "history":
        rows = await conn.execute(
            text("""
            SELECT to_char(started AT TIME ZONE 'UTC','MM-DD HH24:MI'), src,dst,result
            FROM calls WHERE :id IN (caller,recipient) AND started>now()-interval '7 days'
            ORDER BY id DESC LIMIT 25 OFFSET :offset
        """),
            dict(params, offset=offset),
        )
        return (
            "\n".join(
                f"{date} UTC · {src} → {dst} · {result or '…'}"
                for date, src, dst, result in rows
            )
            or "—"
        )
    if command == "devices":
        rows = await conn.execute(
            text("""
            SELECT number,user_agent FROM extensions LEFT JOIN ps_contacts ON endpoint=number
            AND expiration_time>extract(epoch FROM now()) WHERE owner=:id
            ORDER BY number LIMIT 25 OFFSET :offset
        """),
            dict(params, offset=offset),
        )
        return (
            "\n".join(f"{n} · {' '.join((ua or '—').split())[:80]}" for n, ua in rows)
            or "—"
        )
    rows = await conn.execute(
        text("""
        SELECT number,name,count(c.id) FROM extensions JOIN members m ON owner=m.id
        LEFT JOIN ps_contacts c ON endpoint=number AND expiration_time>extract(epoch FROM now())
        WHERE NOT hidden AND (strpos(lower(name),lower(:q))>0 OR strpos(number,:q)>0)
        GROUP BY number,name HAVING NOT :online OR count(c.id)>0
        ORDER BY number LIMIT 25 OFFSET :offset
    """),
        {
            "q": " ".join(args) if command == "find" else "",
            "online": command == "online",
            "offset": offset,
        },
    )
    return (
        "\n".join(
            f"{n} · {name} · {'🟢' if count else '⚪'} {count}"
            for n, name, count in rows
        )
        or "—"
    )


async def pending(db):
    async with db.begin() as conn:
        await conn.execute(
            text("DELETE FROM calls WHERE started<=now()-interval '7 days'")
        )
        await conn.execute(text("DELETE FROM rooms WHERE expires<=now()"))
        await conn.execute(
            text("DELETE FROM media WHERE created<=now()-interval '10 minutes'")
        )
        await conn.execute(text("DELETE FROM invitations WHERE expires<=now()"))
        return (
            await conn.execute(
                text("""
            SELECT c.id,recipient,lang,src,dst FROM calls c JOIN members m ON recipient=m.id
            WHERE pending AND result IS NOT NULL AND result<>'ANSWER' AND notify AND NOT blocked
            ORDER BY c.id LIMIT 30
        """)
            )
        ).all()


async def deliver(bot, db):
    for call in await pending(db):
        label = "Пропущенный вызов" if call.lang == "ru" else "Missed call"
        try:
            await bot.send_message(
                call.recipient,
                f"{label} · {call.src} → {call.dst}",
                protect_content=True,
            )
        except (TelegramForbiddenError, TelegramBadRequest):
            pass
        async with db.begin() as conn:
            await conn.execute(
                text("UPDATE calls SET pending=false WHERE id=:id"),
                {"id": call.id},
            )


async def maintain(bot, db):
    while True:
        try:
            await deliver(bot, db)
        except (SQLAlchemyError, TelegramAPIError) as exc:
            logging.getLogger(__name__).warning(
                "Maintenance failed (%s)", type(exc).__name__
            )
        await asyncio.sleep(15)
