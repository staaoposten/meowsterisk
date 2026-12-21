import asyncio
import os
from dataclasses import dataclass

from sqlalchemy import text

from bot.accounts import Rejected, allocate, invite, moderate, reset, telegram_id
from bot.community import directory
from bot.doctor import manager

ERRORS = {
    "blocked": ("Account blocked.", "Аккаунт заблокирован."),
    "usage": ("Check /help for usage.", "См. /help для справки."),
    "registered": ("Already registered. See /mine.", "Номер уже есть. См. /mine."),
    "number": ("Number unavailable.", "Номер недоступен."),
    "invite": ("A valid invitation is required.", "Нужно действующее приглашение."),
    "password": (
        "Use 12–64 printable ASCII characters without spaces.",
        "Введите 12–64 печатных символа ASCII без пробелов.",
    ),
    "member": ("Register first.", "Сначала зарегистрируйтесь."),
}


def is_admin(uid):
    return str(uid) in os.environ["ADMIN_TELEGRAM_IDS"].split(",")


def help_text(ru, admin):
    if admin:
        registration = (
            "/register [номер] [пароль] — добавить номер без приглашения"
            if ru
            else "/register [number] [password] — add a number without an invite"
        )
    else:
        registration = (
            "/register [приглашение] [пароль]"
            if ru
            else "/register [invitation] [password]"
        )
    guide = (
        "Частная сеть SIP. Пароль виден один раз. Никому его не передавайте.\n"
        f"{registration}\n/mine — мои номера\n"
        "/reset номер [пароль] — сменить пароль\n/lang en — English"
        if ru
        else "Private SIP network. Save your password when shown and keep it private.\n"
        f"{registration}\n/mine — my numbers\n"
        "/reset number [password] — change password\n/lang ru — Русский"
    )
    guide += (
        "\n/find имя или номер · /book · /online · /devices\n/history · /hide on|off · /notify on|off"
        if ru
        else "\n/find name or number · /book · /online · /devices\n/history · /hide on|off · /notify on|off"
    )
    guide += (
        "\n/room [мест] · /test — Проверить телефон"
        if ru
        else "\n/room [seats] · /test — Test my phone"
    )
    if admin:
        guide += (
            "\n/invite\n/assign ID [номер]\n/revoke номер\n/accounts [страница]"
            if ru
            else "\n/invite\n/assign ID [number]\n/revoke number\n/accounts [page]"
        )
        guide += "\n/block ID\n/unblock ID\n/status"
    return guide


def details():
    mode = "TLS + SRTP (SDES)" if os.environ["SIP_MODE"] == "tls" else "UDP + RTP ⚠"
    return f"{os.environ['SIP_HOST']}:{os.environ['SIP_PORT']} · {mode}"


def page(args):
    if not args:
        return 0
    if (
        len(args) != 1
        or not args[0].isascii()
        or not args[0].isdecimal()
        or len(args[0]) > 4
        or int(args[0]) < 1
    ):
        raise Rejected("usage")
    return (int(args[0]) - 1) * 25


@dataclass(frozen=True)
class Reply:
    text: str
    ru: bool
    error: str | None = None
    previous: str | None = None
    following: str | None = None


async def dispatch(db, uid, name, message, language):
    return (await run_command(db, uid, name, message, language)).text


async def run_command(db, uid, name, message, language):
    command, *args = message.strip().split()
    command = command.lstrip("/").split("@")[0].lower()
    admin = is_admin(uid)
    ru = language == "ru"
    try:
        async with db.begin() as conn:
            profile = (
                await conn.execute(
                    text("""
                INSERT INTO members(id,name,lang) VALUES(:id,:name,:lang)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name
                RETURNING lang,blocked
            """),
                    {
                        "id": uid,
                        "name": " ".join(name.split())[:64],
                        "lang": "ru" if ru else "en",
                    },
                )
            ).one()
            ru = profile.lang == "ru"
            if profile.blocked:
                raise Rejected("blocked")
            if command == "lang" and args in (["en"], ["ru"]):
                await conn.execute(
                    text("UPDATE members SET lang=:lang WHERE id=:id"),
                    {"lang": args[0], "id": uid},
                )
                ru = args[0] == "ru"
                return Reply(help_text(ru, admin), ru)
            if command == "mine" or (admin and command == "accounts"):
                return await numbers(conn, uid, command, args, ru)
            reply = await execute(conn, uid, command, args, ru, admin)
            return Reply(reply, ru)
    except Rejected as exc:
        return Reply(ERRORS[str(exc)][ru], ru, str(exc))


async def numbers(conn, uid, command, args, ru):
    offset = page(args)
    mine = command == "mine"
    query = "SELECT number, owner FROM extensions"
    if mine:
        query += " WHERE owner=:uid"
    rows = (
        await conn.execute(
            text(query + " ORDER BY number LIMIT 26 OFFSET :offset"),
            {"offset": offset, "uid": uid},
        )
    ).all()
    if mine:
        body = details() + "\n" + (", ".join(n for n, _ in rows[:25]) or "—")
    else:
        body = "\n".join(f"{n} · ID {owner}" for n, owner in rows[:25]) or "—"
    current = offset // 25 + 1
    return Reply(
        body,
        ru,
        previous=f"{command}:{current - 1}" if offset else None,
        following=f"{command}:{current + 1}" if len(rows) > 25 else None,
    )


async def execute(conn, uid, command, args, ru, admin):
    if admin and command == "menu" and not args:
        label = "Меню администратора" if ru else "Admin menu"
        return f"{label} · ID {uid}"
    if command in ("start", "help", "menu") and not args:
        return f"ID {uid}\n" + help_text(ru, admin)
    if command == "start" and args:
        command = "register"
    if command in (
        "room",
        "test",
        "book",
        "find",
        "online",
        "history",
        "devices",
        "hide",
        "notify",
    ):
        offset = 0 if command in ("room", "find", "hide", "notify") else page(args)
        return await directory(conn, uid, command, args, offset, ru)
    if admin and command == "invite":
        token = await invite(conn)
        return ("24 ч" if ru else "24 h") + f" · /register {token}"
    if admin and command in ("revoke", "block", "unblock") and len(args) == 1:
        if command == "block" and args[0] == str(uid):
            raise Rejected("usage")
        await moderate(conn, command, args[0])
        return "OK"
    if admin and command == "status":
        count = await conn.scalar(text("SELECT count(*) FROM extensions"))
        await asyncio.wait_for(manager(), 8)
        return f"AMI OK · SIP {count}"
    if command == "register" and len(args) <= 2:
        token = args[0] if args else ""
        custom = args[1] if len(args) == 2 else None
        if admin:
            number, password = await allocate(
                conn,
                uid,
                admin=True,
                number=None if token in ("", "-") else token,
                password=custom,
            )
        else:
            if os.environ.get("OPEN_REGISTRATION") == "yes" and token in ("", "-"):
                token = None
            number, password = await allocate(conn, uid, token=token, password=custom)
    elif command == "reset" and len(args) in (1, 2):
        number, password = await reset(conn, uid, *args)
    elif admin and command == "assign" and len(args) in (1, 2):
        number, password = await allocate(
            conn,
            telegram_id(args[0]),
            admin=True,
            number=args[1] if len(args) == 2 else None,
        )
    else:
        raise Rejected("usage")
    label = "Сохраните пароль сейчас" if ru else "Save this password now"
    owner = f" · Telegram ID {args[0]}" if command == "assign" else ""
    return f"{details()}\nSIP {number}{owner}\n{label} · {password}"
