"""Private chat navigation. Telegram sends reply keyboard labels as plain text."""

import logging

from aiogram.types import (
    KeyboardButton,
    LinkPreviewOptions,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from sqlalchemy.exc import SQLAlchemyError

from bot.accounts import Rejected, telegram_id, valid_number
from bot.commands import is_admin, run_command

LABELS = {
    "account": ("My account", "Мой аккаунт"),
    "mine": ("Numbers", "Номера"),
    "online": ("Online", "В сети"),
    "settings": ("Settings", "Настройки"),
    "help": ("Help", "Помощь"),
    "menu": ("Main menu", "Главное меню"),
    "devices": ("My devices", "Мои устройства"),
    "history": ("Call history", "История звонков"),
    "test": ("Test phone", "Проверить телефон"),
    "room": ("Conference room", "Конференция"),
    "book": ("Directory", "Справочник"),
    "sounds": ("Funny sounds", "Приколы"),
    "find": ("Find a number", "Поиск номера"),
    "register": ("Add my number", "Добавить себе"),
    "assign": ("Assign number", "Назначить номер"),
    "accounts": ("All numbers", "Все номера"),
    "invite": ("Create invite", "Приглашение"),
    "manage": ("Manage access", "Управление доступом"),
    "status": ("Server status", "Статус сервера"),
    "revoke": ("Revoke number", "Удалить номер"),
    "block": ("Block", "Блокировать"),
    "unblock": ("Unblock", "Разблокировать"),
    "hide on": ("Hide me", "Скрыть меня"),
    "hide off": ("Show me", "Показывать меня"),
    "notify on": ("Alerts on", "Вкл. уведомления"),
    "notify off": ("Alerts off", "Выкл. уведомления"),
    "lang en": ("English", "English"),
    "lang ru": ("Русский", "Русский"),
    "reset": ("Reset password", "Сменить пароль"),
    "guide": ("Phone setup", "Настройка телефона"),
    "calls": ("Calling guide", "Как звонить"),
    "commands": ("Commands", "Команды"),
    "cancel": ("Cancel", "Отмена"),
    "random": ("Pick a free number", "Выбрать свободный номер"),
    "confirm": ("Confirm", "Подтвердить"),
    "previous": ("‹ Previous", "‹ Назад"),
    "following": ("Next ›", "Далее ›"),
    "refresh": ("Refresh", "Обновить"),
}
BUTTONS = {label: key for key, labels in LABELS.items() for label in labels}
HOME = [("account", "mine"), ("online", "settings"), ("help",)]


def keyboard(ru, *rows):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=LABELS[key][ru]) for key in row] for row in rows
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


def navigation(command, result, admin):
    if result.remove_keyboard:
        return ReplyKeyboardRemove()
    rows = []
    arrows = [key for key in ("previous", "following") if getattr(result, key)]
    if arrows:
        rows.append(arrows)
    if command in ("account", "devices", "history", "test", "room", "status"):
        rows += [("mine", "devices"), ("history", "test"), ("room", "settings")]
        if admin:
            rows.append(("status",))
    elif command in (
        "mine",
        "book",
        "sounds",
        "find",
        "accounts",
        "assign",
        "invite",
        "revoke",
        "block",
        "unblock",
    ):
        rows += [("book", "find"), ("mine", "reset"), ("sounds",)]
        if admin:
            rows += [("register", "assign"), ("accounts", "invite"), ("manage",)]
    elif command == "online":
        rows.append(("refresh", "book"))
    elif command in ("settings", "hide", "notify", "lang", "reset"):
        rows += [
            ("hide on", "hide off"),
            ("notify on", "notify off"),
            ("lang en", "lang ru"),
            ("reset",),
        ]
    elif command in ("help", "guide", "calls", "commands"):
        rows += [("guide", "calls"), ("commands", "test")]
    else:
        return keyboard(result.ru, *HOME)
    return keyboard(result.ru, *rows, ("menu",))


async def send(message, text, markup):
    return await message.answer(
        text,
        reply_markup=markup,
        protect_content=True,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


PROMPTS = {
    "find": (
        "Send a name or extension to search for.",
        "Введите имя или номер для поиска.",
    ),
    "reset": (
        "Send your extension to reset its SIP password.",
        "Введите свой номер для смены пароля SIP.",
    ),
    "assign": (
        "Send the recipient’s numeric Telegram ID.",
        "Введите Telegram ID получателя.",
    ),
    "block": ("Send the Telegram ID to block.", "Введите Telegram ID для блокировки."),
    "unblock": (
        "Send the Telegram ID to unblock.",
        "Введите Telegram ID для разблокировки.",
    ),
    "revoke": ("Send the extension to revoke.", "Введите номер для удаления."),
}
ACTIONS = {
    "reset": (
        "Reset the password and sign out all devices for",
        "Сменить пароль и отключить все устройства для",
    ),
    "register": ("Add to my account", "Добавить себе"),
    "assign": ("Assign to", "Назначить"),
    "revoke": ("Revoke extension", "Удалить номер"),
    "block": (
        "Block and remove all extensions and the room for",
        "Заблокировать и удалить все номера и комнату",
    ),
    "unblock": ("Unblock", "Разблокировать"),
}


async def prompt(message, state, ru, step, action, value="", number="", *, error=""):
    data = {"step": step, "action": action, "value": value}
    buttons = []
    if step == "target":
        text = PROMPTS[action][ru]
    elif step == "number":
        target = (
            f"Telegram ID {value}" if value else ("Мой аккаунт" if ru else "My account")
        )
        text = (
            target
            + "\n"
            + (
                "Введите свободный номер от 2000 до 8999 или выберите случайный."
                if ru
                else "Send a free number from 2000 to 8999 or choose a random one."
            )
        )
        buttons.append("random")
    else:
        data["number"] = number
        target = f"Telegram ID {value}" if value else ""
        if action in ("revoke", "reset"):
            target = f"SIP {value}"
        text = f"{ACTIONS[action][ru]} {target}".strip() + "?"
        if action in ("register", "assign"):
            text += "\n" + (
                f"SIP {number}"
                if number
                else ("Случайный номер" if ru else "Random free number")
            )
        buttons.append("confirm")
    if error:
        text = f"{error}\n\n{text}"
    sent = await send(message, text, keyboard(ru, [*buttons, "cancel"]))
    await state.set_data(dict(data, prompt=sent.message_id))


async def advance(message, state, ru, button, raw, data):
    if button == "manage":
        await state.clear()
        return await send(
            message,
            LABELS["manage"][ru],
            keyboard(ru, ("revoke",), ("block", "unblock"), ("mine", "menu")),
        )
    if button == "register":
        return await prompt(message, state, ru, "number", button)
    if button in PROMPTS:
        return await prompt(message, state, ru, "target", button)
    if button == "random":
        return await prompt(
            message, state, ru, "confirm", data["action"], data["value"]
        )
    if button:
        return
    action = data["action"]
    if data["step"] == "target" and action not in ("revoke", "reset"):
        try:
            telegram_id(raw)
        except Rejected:
            error = "Используйте только цифры." if ru else "Use digits only."
            return await prompt(message, state, ru, "target", action, error=error)
        step = "number" if action == "assign" else "confirm"
        return await prompt(message, state, ru, step, action, raw)
    if data["step"] == "confirm":
        return await prompt(
            message, state, ru, "confirm", action, data["value"], data["number"]
        )
    if not valid_number(raw):
        error = (
            "Нужен четырёхзначный номер от 2000 до 8999."
            if ru
            else "Use four digits between 2000 and 8999."
        )
        return await prompt(
            message, state, ru, data["step"], action, data["value"], error=error
        )
    if action in ("revoke", "reset"):
        return await prompt(message, state, ru, "confirm", action, raw)
    return await prompt(message, state, ru, "confirm", action, data["value"], raw)


async def handle(message, db, state):
    user = message.from_user
    admin = is_admin(user.id)
    data = await state.get_data()
    raw = message.text.strip()
    button = BUTTONS.get(raw)

    async def run(command):
        return await run_command(
            db,
            user.id,
            user.full_name,
            command,
            user.language_code,
            first_name=user.first_name,
        )

    if button == "cancel" or raw == "/cancel":
        command = "/menu"
    elif button in ("previous", "following"):
        command = data.get(button) or "/menu"
    elif button in ("confirm", "random") and (
        data.get("step") != ("confirm" if button == "confirm" else "number")
        or message.message_id <= data["prompt"]
    ):
        command = "/menu"
    elif button == "confirm":
        command = f"/{data['action']} {data['value']} {data['number']}"
    elif button in (
        "find",
        "reset",
        "register",
        "assign",
        "manage",
        "block",
        "unblock",
        "revoke",
        "random",
    ) or (not button and "step" in data and not raw.startswith("/")):
        action = data.get("action") if button in (None, "random") else button
        if not admin and action not in ("find", "reset"):
            command = "/menu"
        elif not button and action == "find":
            command = f"/find {raw}"
        else:
            profile = await run("/menu")
            if profile.remove_keyboard:
                await state.clear()
                return await send(message, profile.text, ReplyKeyboardRemove())
            return await advance(message, state, profile.ru, button, raw, data)
    elif button:
        command = "/online" if button == "refresh" else f"/{button}"
    else:
        command = raw

    await state.clear()
    result = await run(command)
    if (
        button == "confirm"
        and result.error == "number"
        and data["action"] in ("register", "assign")
    ):
        return await prompt(
            message,
            state,
            result.ru,
            "number",
            data["action"],
            data["value"],
            error=result.text,
        )
    if result.previous or result.following:
        await state.set_data(
            {"previous": result.previous, "following": result.following}
        )
    name = command.split()[0].lstrip("/").split("@")[0].lower()
    await send(message, result.text, navigation(name, result, admin))


async def respond(message: Message, db, state):
    if not message.text.strip():
        return
    try:
        await handle(message, db, state)
    except (OSError, SQLAlchemyError) as exc:
        logging.getLogger(__name__).error("Command failed (%s)", type(exc).__name__)
        reply = (
            "Ошибка сервиса"
            if message.from_user.language_code == "ru"
            else "Service error"
        )
        await message.answer(reply, protect_content=True)
