import os
import secrets

from sqlalchemy import text

from bot.accounts import Rejected


async def room(conn, uid, args, ru):
    maximum = int(os.environ["ROOM_LIMIT"])
    capacity = (
        int(args[0])
        if len(args) == 1
        and args[0].isascii()
        and args[0].isdigit()
        and len(args[0]) <= 3
        else maximum
    )
    if args and args != [str(capacity)] or not 2 <= capacity <= maximum:
        raise Rejected("usage")
    await conn.execute(text("DELETE FROM rooms WHERE expires<=now()"))
    result = (
        await conn.execute(
            text("""
        SELECT number,pin,capacity,expires FROM rooms WHERE owner=:id
    """),
            {"id": uid},
        )
    ).first()
    if not result:
        result = (
            await conn.execute(
                text("""
            INSERT INTO rooms
            SELECT n::varchar,:id,:pin,:limit,now()+make_interval(mins=>:minutes)
            FROM generate_series(1000,1999) n
            WHERE NOT EXISTS (SELECT FROM rooms WHERE number=n::varchar)
            ORDER BY random() LIMIT 1 ON CONFLICT DO NOTHING
            RETURNING number,pin,capacity,expires
        """),
                {
                    "id": uid,
                    "pin": f"{secrets.randbelow(1000000):06d}",
                    "limit": capacity,
                    "minutes": int(os.environ["ROOM_MINUTES"]),
                },
            )
        ).first()
    if not result:
        raise Rejected("number")
    n, pin, limit, expires = result
    label = "Комната" if ru else "Room"
    return f"{label} {n} · PIN {pin} · 👥 {limit} · {expires:%Y-%m-%d %H:%M} UTC"


async def test_phone(conn, uid, ru):
    rows = await conn.execute(
        text("""
        SELECT e.number,(SELECT count(*) FROM ps_contacts WHERE endpoint=e.number
            AND expiration_time>extract(epoch FROM now())), rx,tx,created
        FROM extensions e LEFT JOIN LATERAL (
          SELECT rx,tx,created FROM media WHERE number=e.number AND created>now()-interval '10 minutes'
          ORDER BY created DESC LIMIT 1
        ) last_test ON true WHERE owner=:id ORDER BY e.number LIMIT 25
    """),
        {"id": uid},
    )
    lines = []
    for n, count, rx, tx, date in rows:
        lines.append(f"{n} · {'🟢' if count else '⚪'} {count}/3")
        if date:
            if rx and tx:
                result = "Двусторонний RTP на АТС" if ru else "Two-way RTP at PBX"
            elif not rx:
                result = "Нет звука от телефона" if ru else "No incoming audio at PBX"
            else:
                result = "АТС не отправляет звук" if ru else "No outgoing audio at PBX"
            lines.append(f"{date:%H:%M:%S} UTC · RX {rx} TX {tx} · {result}")
    lines.append(
        "Зарегистрируйте телефон, позвоните на 600, скажите несколько слов и нажмите #. Повторите /test."
        if ru
        else "Register a phone, dial 600, speak and press #. Run /test again."
    )
    return "\n".join(lines)
