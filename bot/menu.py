"""Private Telegram menus. Only the server keeps pending assignment details."""

import logging
import re

from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.exc import SQLAlchemyError

from bot.accounts import Rejected, telegram_id, valid_number
from bot.commands import is_admin, run_command


def keyboard(ru, *rows):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=labels[ru], callback_data=action)
                for action, *labels in row
            ]
            for row in rows
        ]
    )


HOME = ("menu", "Menu", "Меню")
CANCEL = ("cancel", "Cancel", "Отмена")
RANDOM = ("random", "Pick a free number", "Выбрать свободный номер")
CONFIRM = ("confirm", "Confirm", "Подтвердить")
PROMPTS = {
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
    "register": ("Add to my account", "Добавить себе"),
    "assign": ("Assign to", "Назначить"),
    "revoke": ("Revoke extension", "Удалить номер"),
    "block": (
        "Block and remove all extensions and the room for",
        "Заблокировать и удалить все номера и комнату",
    ),
    "unblock": ("Unblock", "Разблокировать"),
}


def main_menu(ru, admin):
    rows = []
    if admin:
        rows.extend(
            [
                [
                    ("register", "Add my number", "Добавить себе"),
                    ("assign", "Assign number", "Назначить номер"),
                ],
                [
                    ("accounts", "All numbers", "Все номера"),
                    ("invite", "Create invite", "Приглашение"),
                ],
                [
                    ("manage", "Manage access", "Доступ"),
                    ("status", "Server status", "Статус сервера"),
                ],
            ]
        )
    rows.append(
        [
            ("mine", "My numbers", "Мои номера"),
            ("test", "Test phone", "Проверить телефон"),
        ]
    )
    return keyboard(ru, *rows)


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
        buttons.append(RANDOM)
    else:
        data["number"] = number
        target = f"Telegram ID {value}" if value else ""
        if action == "revoke":
            target = f"SIP {value}"
        text = f"{ACTIONS[action][ru]} {target}".strip() + "?"
        if action in ("register", "assign"):
            text += "\n" + (
                f"SIP {number}"
                if number
                else ("Случайный номер" if ru else "Random free number")
            )
        buttons.append(CONFIRM)
    if error:
        text = f"{error}\n\n{text}"
    sent = await message.answer(
        text, reply_markup=keyboard(ru, [*buttons, CANCEL]), protect_content=True
    )
    await state.set_data(dict(data, prompt=sent.message_id))


async def advance(message, state, ru, button, raw, data):
    if button == "manage":
        await state.clear()
        return await message.answer(
            "Управление доступом" if ru else "Manage access",
            reply_markup=keyboard(
                ru,
                [("revoke", "Revoke number", "Удалить номер")],
                [
                    ("block", "Block", "Блокировать"),
                    ("unblock", "Unblock", "Разблокировать"),
                ],
                [HOME],
            ),
            protect_content=True,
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
    if data["step"] == "target" and action != "revoke":
        try:
            telegram_id(raw)
        except Rejected:
            error = (
                "Нужны только цифры. ID можно узнать через /start."
                if ru
                else "Use digits only. The recipient can find their ID with /start."
            )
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
    if action == "revoke":
        return await prompt(message, state, ru, "confirm", action, raw)
    return await prompt(message, state, ru, "confirm", action, data["value"], raw)


async def handle(message, user, db, state, button=None):
    admin = is_admin(user.id)
    data = await state.get_data() if admin else {}
    raw = (message.text or "").strip()

    async def run(command):
        return await run_command(
            db, user.id, user.full_name, command, user.language_code
        )

    if button in ("random", "confirm", "cancel"):
        # A previous message must never confirm a newer operation or run twice.
        if data.get("prompt") != message.message_id:
            return
        if button == "random" and data["step"] != "number":
            return
        if button == "confirm" and data["step"] != "confirm":
            return

    if button == "confirm":
        command = f"/{data['action']} {data['value']} {data['number']}"
    elif button in ("menu", "cancel") or (not button and raw == "/cancel"):
        command = "/menu"
    elif button in ("test", "mine", "accounts", "status", "invite"):
        command = f"/{button}"
    elif button and re.fullmatch(r"(mine|accounts):[1-9][0-9]{0,3}", button):
        command = "/" + button.replace(":", " ")
    elif button or (data and not raw.startswith("/")):
        if not admin:
            return
        profile = await run("/menu")
        ru = profile.ru
        if profile.error:
            await state.clear()
            return await message.answer(profile.text, protect_content=True)
        return await advance(message, state, ru, button, raw, data)
    else:
        command = raw

    await state.clear()
    result = await run(command)
    ru = result.ru
    if (
        button == "confirm"
        and result.error == "number"
        and data["action"] in ("register", "assign")
    ):
        return await prompt(
            message,
            state,
            ru,
            "number",
            data["action"],
            data["value"],
            error=result.text,
        )
    if result.error == "blocked":
        markup = None
    elif result.previous or result.following:
        arrows = []
        if result.previous:
            arrows.append((result.previous, "‹ Previous", "‹ Назад"))
        if result.following:
            arrows.append((result.following, "Next ›", "Далее ›"))
        markup = keyboard(ru, arrows, [HOME])
    elif command.split()[0].split("@")[0].lower() in (
        "/menu",
        "/help",
        "/start",
        "/lang",
        "/register",
        "/assign",
    ):
        markup = main_menu(ru, admin)
    elif command == "/test":
        markup = keyboard(ru, [("test", "↻ Test again", "↻ Ещё раз"), HOME])
    else:
        markup = keyboard(ru, [HOME])
    await message.answer(result.text, reply_markup=markup, protect_content=True)


async def respond(message: Message, db, state):
    if message.text.strip():
        await answer(message, message.from_user, db, state)


async def callback(query: CallbackQuery, db, state):
    await query.answer()
    if (
        isinstance(query.message, Message)
        and query.message.chat.type == "private"
        and query.message.chat.id == query.from_user.id
        and query.data
    ):
        await answer(query.message, query.from_user, db, state, query.data)


async def answer(message, user, db, state, button=None):
    try:
        await handle(message, user, db, state, button)
    except (OSError, SQLAlchemyError) as exc:
        logging.getLogger(__name__).error("Command failed (%s)", type(exc).__name__)
        reply = "Ошибка сервиса" if user.language_code == "ru" else "Service error"
        await message.answer(reply, protect_content=True)
