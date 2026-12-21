import asyncio
import os
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text

from bot.accounts import Rejected, allocate, invite, moderate, reset, telegram_id
from bot.community import directory
from bot.doctor import manager
from bot.sounds import recordings

UNREGISTERED = (
    "It seems like you are not registered.. Find an admin, ask him/her/they "
    "for the invite, and come back later! See ya :3"
)


def greeting(first_name, uid, ru, hour):
    host = os.environ["SIP_HOST"]
    period = (
        0 if 5 <= hour < 12 else 1 if 12 <= hour < 17 else 2 if 17 <= hour < 22 else 3
    )
    if ru:
        wish = ("Мяурного утра", "Мяурного дня", "Мяурного вечера", "Мяурной ночи")[
            period
        ]
        return (
            f"Привет, {first_name} | {uid} !\n"
            f'Это meowsterisk, бот для управления вашим аккаунтом на SIP-сервере "{host}".\n\n'
            "Если не знаете, с чего начать, нажмите «Помощь». Там всё объясняется!\n\n"
            f"{wish}!"
        )
    part = ("morning", "afternoon", "evening", "night")[period]
    return (
        f"Hi, {first_name} | {uid} !\n"
        f'This is meowsterisk, bot for managing your account on SIP Server "{host}".\n\n'
        "If you don't know what to do, just click Help and it will guide you through everything!\n\n"
        f"Meowable {part}!"
    )


def phone_guide(ru):
    if ru:
        return (
            f"Настройка телефона\n{details()}\n\n"
            "1. Откройте «Номера» и выберите свой номер.\n"
            "2. Создайте SIP-аккаунт. Введите адрес сервера без https:// и укажите порт отдельно.\n"
            "3. Для имени пользователя и ID авторизации введите номер. Укажите пароль SIP. "
            "Если вы его потеряли, в «Настройках» выберите «Сменить пароль».\n"
            "4. Выберите транспорт и шифрование, указанные выше. Для SRTP используйте SAVP. "
            "Включите G.722 или G.711.\n"
            "5. Позвоните на 600, скажите несколько слов и нажмите #. Затем отправьте /test."
        )
    return (
        f"Phone setup\n{details()}\n\n"
        "1. Open Numbers to find your extension.\n"
        "2. Add a SIP account. Enter the server without https:// and set the port separately.\n"
        "3. Use your extension for both username and authentication ID. Enter your SIP password. "
        "If you lost it, open Settings and choose Reset password.\n"
        "4. Select the transport and encryption shown above. For SRTP choose SAVP. "
        "Enable G.722 or G.711.\n"
        "5. Dial 600, speak and press #. Send /test to check the audio."
    )


def preferences(ru, hidden, notify):
    if ru:
        return (
            "Настройки\nВ справочнике — "
            + ("нет" if hidden else "да")
            + "\nУведомления о пропущенных — "
            + ("вкл" if notify else "выкл")
            + "\nЯзык — Русский"
        )
    return (
        "Settings\nDirectory visibility — "
        + ("hidden" if hidden else "visible")
        + "\nMissed call alerts — "
        + ("on" if notify else "off")
        + "\nLanguage — English"
    )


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
    guide += "\n/sounds — Приколы" if ru else "\n/sounds — Funny sounds"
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
    remove_keyboard: bool = False


async def dispatch(db, uid, name, message, language):
    return (await run_command(db, uid, name, message, language)).text


async def run_command(db, uid, name, message, language, *, first_name=None):
    command, *args = message.strip().split()
    command = command.lstrip("/").split("@")[0].lower()
    admin = is_admin(uid)
    ru = language == "ru"
    access = False
    try:
        async with db.begin() as conn:
            profile = (
                await conn.execute(
                    text("""
                INSERT INTO members(id,name,lang) VALUES(:id,:name,:lang)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name
                RETURNING lang,blocked,hidden,notify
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
            access = admin or bool(
                await conn.scalar(
                    text("SELECT 1 FROM extensions WHERE owner=:id LIMIT 1"),
                    {"id": uid},
                )
            )
            if (
                not access
                and command != "register"
                and not (command == "start" and args)
            ):
                return Reply(UNREGISTERED, ru, "unregistered", remove_keyboard=True)
            if command == "start" and not args:
                first = first_name or name.partition(" ")[0]
                return Reply(greeting(first, uid, ru, datetime.now().hour), ru)
            if command == "account" and not args:
                count = await conn.scalar(
                    text("SELECT count(*) FROM extensions WHERE owner=:id"), {"id": uid}
                )
                label = "Мой аккаунт" if ru else "My account"
                numbers_label = "Номеров" if ru else "Numbers"
                return Reply(
                    f"{label}\n{name} · ID {uid}\n{details()}\n{numbers_label} — {count}",
                    ru,
                )
            if command == "settings" and not args:
                return Reply(preferences(ru, profile.hidden, profile.notify), ru)
            if command == "lang" and args in (["en"], ["ru"]):
                await conn.execute(
                    text("UPDATE members SET lang=:lang WHERE id=:id"),
                    {"lang": args[0], "id": uid},
                )
                ru = args[0] == "ru"
                return Reply(preferences(ru, profile.hidden, profile.notify), ru)
            if command == "mine" or (admin and command == "accounts"):
                return await numbers(conn, uid, command, args, ru)
            if command == "sounds":
                offset = page(args)
                clips = await asyncio.to_thread(recordings)
                if not clips:
                    return Reply(
                        "Записей пока нет." if ru else "No sounds installed yet.", ru
                    )
                return page_reply(
                    command,
                    offset,
                    clips[offset : offset + 26],
                    ru,
                    prefix=(
                        "Приколы · Наберите номер на SIP-телефоне.\n\n"
                        if ru
                        else "Funny sounds · Dial a number on your SIP phone.\n\n"
                    ),
                )
            if command in ("book", "online", "devices", "history"):
                offset = page(args)
                rows = await directory(conn, uid, command, args, offset, ru)
                empty = "—"
                if command == "online":
                    empty = (
                        "Сейчас никого нет в сети."
                        if ru
                        else "Nobody is online right now."
                    )
                return page_reply(command, offset, rows, ru, empty=empty)
            reply = await execute(conn, uid, command, args, ru, admin)
            return Reply(reply, ru)
    except Rejected as exc:
        return Reply(ERRORS[str(exc)][ru], ru, str(exc), remove_keyboard=not access)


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
        return page_reply(
            command,
            offset,
            [n for n, _ in rows],
            ru,
            prefix=details() + "\n",
            separator=", ",
        )
    return page_reply(command, offset, [f"{n} · ID {owner}" for n, owner in rows], ru)


def page_reply(command, offset, rows, ru, *, prefix="", separator="\n", empty="—"):
    body = prefix + (separator.join(rows[:25]) or empty)
    current = offset // 25 + 1
    return Reply(
        body,
        ru,
        previous=f"/{command} {current - 1}" if offset else None,
        following=f"/{command} {current + 1}" if len(rows) > 25 else None,
    )


async def execute(conn, uid, command, args, ru, admin):
    if command == "menu" and not args:
        return "Главное меню" if ru else "Main menu"
    if command == "help" and not args:
        return (
            "Начните с «Настройка телефона», затем наберите 600 и проверьте эхо.\n"
            "«Как звонить» — звонки и конференции.\n"
            "«Проверить телефон» — регистрация и звук.\n"
            "«Команды» — список всех команд."
            if ru
            else "Start with Phone setup, then dial 600 to hear your voice back.\n"
            "Calling guide covers calls and conferences.\n"
            "Test phone checks your registration and audio.\n"
            "Commands lists the available shortcuts."
        )
    if command == "commands" and not args:
        return help_text(ru, admin)
    if command == "guide" and not args:
        return phone_guide(ru)
    if command == "calls" and not args:
        return (
            "Наберите номер из справочника или откройте «В сети».\n"
            "600 — эхо · 601 — звук · 602 — клавиши\n"
            "Для конференции отправьте /room 4 и передайте номер и PIN участникам лично."
            if ru
            else "Dial a number from the directory or choose someone in Online.\n"
            "600 — echo · 601 — playback · 602 — keypad\n"
            "For a conference, send /room 4 and share the room number and PIN privately."
        )
    if command == "start" and args:
        command = "register"
    if command in ("room", "test", "find", "hide", "notify"):
        return await directory(conn, uid, command, args, 0, ru)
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
