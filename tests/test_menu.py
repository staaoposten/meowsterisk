import wave
from itertools import count

import pytest
from aiogram import Bot
from aiogram.methods import SendMessage
from aiogram.types import Message, ReplyKeyboardMarkup, ReplyKeyboardRemove, Update
from sqlalchemy import text

from bot.__main__ import create_dispatcher
from bot.commands import dispatch, greeting
from bot.sounds import recordings


@pytest.fixture
def settings(monkeypatch):
    monkeypatch.setenv("ADMIN_TELEGRAM_IDS", "1,3")
    monkeypatch.setenv("SIP_HOST", "pbx.test")
    monkeypatch.setenv("SIP_PORT", "5061")
    monkeypatch.setenv("SIP_MODE", "tls")
    monkeypatch.setenv("OPEN_REGISTRATION", "no")


def buttons(reply):
    return [b.text for row in reply.reply_markup.keyboard for b in row]


HOME = ["My account", "Numbers", "Online", "Settings", "Help"]
NO_ACCOUNT = "It seems like you are not registered.. Find an admin, ask him/her/they for the invite, and come back later! See ya :3"


@pytest.mark.parametrize(
    ("hour", "part"),
    [
        (0, "night"),
        (4, "night"),
        (5, "morning"),
        (11, "morning"),
        (12, "afternoon"),
        (16, "afternoon"),
        (17, "evening"),
        (21, "evening"),
        (22, "night"),
    ],
)
def test_greeting(settings, hour, part):
    assert greeting("Ada", 2, False, hour) == (
        'Hi, Ada | 2 !\nThis is meowsterisk, bot for managing your account on SIP Server "pbx.test".\n\n'
        "If you don't know what to do, just click Help and it will guide you through everything!\n\n"
        f"Meowable {part}!"
    )


@pytest.fixture
def chat(settings, db):
    """Reply keyboard taps arrive as private text messages, just like typed commands."""
    dispatcher = create_dispatcher()
    ids = count(1)
    sent = []

    async def transport(bot, method, **kwargs):
        assert isinstance(method, SendMessage)
        assert method.protect_content
        assert isinstance(
            method.reply_markup, (ReplyKeyboardMarkup, ReplyKeyboardRemove)
        )
        sent.append(method)
        return Message(
            message_id=next(ids),
            date=1,
            chat={"type": "private", "id": method.chat_id},
            text=method.text,
        )

    bot = Bot("100:fake", session=transport)

    async def send(value, uid=1):
        index = next(ids)
        event = {
            "message": {
                "message_id": index,
                "date": 1,
                "text": value,
                "from": {
                    "id": uid,
                    "first_name": "Ada Mae",
                    "last_name": "Smith",
                    "is_bot": False,
                    "language_code": "en",
                },
                "chat": {"type": "private", "id": uid},
            }
        }
        before = len(sent)
        await dispatcher.feed_update(bot, Update(update_id=index, **event), db=db)
        assert len(sent) == before + 1
        return sent[-1]

    return send


@pytest.mark.integration
async def test_guest_and_member_start(chat):
    for message in (
        "/start",
        "/menu",
        "My account",
        "Help",
        "Numbers",
        "Online",
        "Settings",
        "Funny sounds",
        "/sounds",
        "hi",
    ):
        reply = await chat(message, 2)
        assert reply.text == NO_ACCOUNT
        assert isinstance(reply.reply_markup, ReplyKeyboardRemove)
    invitation = await chat("Create invite")
    joined = await chat("/start " + invitation.text.split()[-1], 2)
    assert "SIP " in joined.text
    assert buttons(joined) == HOME
    welcome = await chat("/start", 2)
    assert welcome.text.startswith(
        'Hi, Ada Mae | 2 !\nThis is meowsterisk, bot for managing your account on SIP Server "pbx.test".'
    )
    assert "Smith" not in welcome.text
    assert welcome.link_preview_options.is_disabled
    assert buttons(welcome) == HOME
    assert welcome.reply_markup.is_persistent and welcome.reply_markup.resize_keyboard


def write_clip(path, rate=8000):
    with wave.open(str(path), "wb") as clip:
        clip.setparams((1, 2, rate, 0, "NONE", ""))
        clip.writeframes(b"\x00\x00" * rate)


def test_recordings(tmp_path):
    assert recordings(tmp_path / "missing") == []
    write_clip(tmp_path / "9099.wav")
    write_clip(tmp_path / "9000.wav")
    assert recordings(tmp_path) == ["9000 · 0:01", "9099 · 0:01"]
    write_clip(tmp_path / "9001.wav", rate=44100)
    write_clip(tmp_path / "9100.wav")
    write_clip(tmp_path / "8999.wav")
    (tmp_path / "9002.wav").write_bytes(b"broken")
    (tmp_path / "9003.wav").symlink_to(tmp_path / "9000.wav")
    (tmp_path / "numbersbot.txt").write_text(
        " [9000]\r\n9000 - Мяу\r\n [9004]\r\n9004 - Missing\r\n"
    )
    assert recordings(tmp_path) == ["9000 · Мяу · 0:01", "9099 · 0:01"]


@pytest.mark.integration
async def test_funny_sounds(chat, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pack = tmp_path / "soundpacks"
    pack.mkdir()
    await chat("/assign 2 8500")
    assert "Funny sounds" in buttons(await chat("Numbers", 2))
    assert "No sounds" in (await chat("Funny sounds", 2)).text
    for number in range(9000, 9026):
        write_clip(pack / f"{number}.wav")
    (pack / "numbersbot.txt").write_text("9000 - Meow\n")
    first = await chat("Funny sounds", 2)
    assert "9000 · Meow" in first.text and "9025" not in first.text
    assert "Next ›" in buttons(first)
    assert "9025" in (await chat("Next ›", 2)).text
    assert (await chat("‹ Previous", 2)).text == first.text
    await chat("Русский", 2)
    assert "Приколы" in buttons(await chat("Номера", 2))
    assert "Наберите" in (await chat("Приколы", 2)).text
    assert "9025" in (await chat("/sounds 2", 2)).text


@pytest.mark.integration
async def test_chat_sections(chat, db):
    await chat("/assign 2 8500")
    await chat("/assign 4 8501")
    account = await chat("My account", 2)
    assert "Ada Mae Smith" in account.text and "ID 2" in account.text
    assert {"My devices", "Call history", "Test phone", "Main menu"} <= set(
        buttons(account)
    )
    mine = await chat("Numbers", 2)
    assert "8500" in mine.text and "8501" not in mine.text
    assert "Assign number" not in buttons(mine)
    await chat("Find a number", 2)
    assert "8501" in (await chat("8501", 2)).text
    assert "Nobody" in (await chat("Online", 2)).text
    async with db.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO ps_contacts(id,endpoint,expiration_time) VALUES ('live','8501',extract(epoch FROM now())::bigint+3600)"
            )
        )
    online = await chat("Refresh", 2)
    assert "8501" in online.text and "8500" not in online.text
    await chat("Hide me", 4)
    assert "8501" not in (await chat("Online", 2)).text
    await chat("Alerts on", 2)
    settings = await chat("Settings", 2)
    assert "alerts — on" in settings.text
    assert "Reset password" in buttons(settings)
    assert "Phone setup" in buttons(await chat("Help", 2))
    assert "600" in (await chat("Phone setup", 2)).text
    assert "/reset" in (await chat("Commands", 2)).text
    assert buttons(await chat("Main menu", 2)) == HOME
    await chat("Reset password", 2)
    await chat("8501", 2)
    assert "unavailable" in (await chat("Confirm", 2)).text
    await chat("Reset password", 2)
    await chat("8500", 2)
    assert "Save this password" in (await chat("Confirm", 2)).text
    await chat("Reset password", 2)
    await chat("/revoke 8500")
    assert (await chat("8500", 2)).text == NO_ACCOUNT


@pytest.mark.integration
async def test_admin_registration(settings, db, monkeypatch):
    async def send(uid, cmd):
        return await dispatch(db, uid, "User", cmd, "en")

    invite = (await send(1, "/invite")).split()[-1]
    assert "SIP 2000" in await send(1, "/register 2000")
    assert "SIP 8999" in await send(1, "/register 8999 custom-test-password")
    assert "SIP " in await send(1, "/register")
    assert "SIP " in await send(1, "/register - another-password")
    for number in ("600", "1000", "1999", "9000", "9999", "abcd", "٢٠٠٠", "2000"):
        assert "unavailable" in await send(3, f"/register {number}")
    assert "invitation" in await send(2, "/register 3000")
    assert "SIP " in await send(2, f"/start {invite}")
    assert "Already registered" in await send(2, "/register")
    assert "invitation" in await send(4, f"/register {invite}")
    monkeypatch.setenv("OPEN_REGISTRATION", "yes")
    assert "invitation" in await send(4, "/register 2001")
    assert "SIP " in await send(4, "/register")
    assert "Already registered" in await send(4, "/register")
    async with db.connect() as conn:
        assert (
            await conn.scalar(text("SELECT count(*) FROM extensions WHERE owner=1"))
            == 4
        )


@pytest.mark.integration
async def test_add_and_assign(chat, db):
    assert buttons(await chat("/menu")) == HOME
    assert "Add my number" in buttons(await chat("Numbers"))
    await chat("Add my number")
    assert "four digits" in (await chat("9999")).text
    assert "8500" in (await chat("8500")).text
    assert (await chat("Confirm", 2)).text == NO_ACCOUNT
    result = await chat("Confirm")
    assert "SIP 8500" in result.text
    assert "Save this password" in result.text
    await chat("Add my number")
    await chat("Pick a free number")
    assert "SIP " in (await chat("Confirm")).text
    assert "SIP " not in (await chat("Confirm")).text
    await chat("Assign number")
    assert "Telegram ID" in (await chat("not an ID")).text
    await chat("2")
    await chat("8500")
    retry = await chat("Confirm")
    assert "unavailable" in retry.text
    assert "Telegram ID 2" in retry.text
    assert "Pick a free number" in buttons(retry)
    await chat("Pick a free number")
    assert "Telegram ID 2" in (await chat("Confirm")).text
    async with db.connect() as conn:
        assert (
            await conn.scalars(text("SELECT owner FROM extensions ORDER BY owner"))
        ).all() == [1, 1, 2]
        assert (
            await conn.scalar(text("SELECT owner FROM extensions WHERE number='8500'"))
            == 1
        )


@pytest.mark.integration
async def test_permissions_language_and_cancellation(chat):
    await chat("Русский", 3)
    assert "Назначить номер" in buttons(await chat("Номера", 3))
    assert "Введите" in (await chat("Назначить номер", 3)).text
    await chat("2", 3)
    await chat("7777", 3)
    await chat("Отмена", 3)
    assert (await chat("Confirm", 3)).text == "Главное меню"
    assert (await chat("Numbers", 2)).text == NO_ACCOUNT
    await chat("Назначить номер", 3)
    await chat("2", 3)
    await chat("7777", 3)
    assert "Сохраните" in (await chat("Подтвердить", 3)).text
    assert "7777" in (await chat("Numbers", 2)).text
    for button in ("Add my number", "Assign number", "Manage access", "Block"):
        assert buttons(await chat(button, 2)) == HOME
    assert "usage" in (await chat("All numbers", 2)).text
    assert "Block" in buttons(await chat("Manage access"))
    await chat("Block")
    await chat("3")
    await chat("Confirm")
    assert "заблокирован" in (await chat("/register", 3)).text
    assert "заблокирован" in (await chat("Добавить себе", 3)).text
    assert "blocked" in (await chat("/assign 3 8888")).text


@pytest.mark.integration
async def test_two_admins_choose_same_number(chat):
    for uid in (1, 3):
        await chat("Add my number", uid)
        await chat("8200", uid)
    assert "SIP 8200" in (await chat("Confirm", 3)).text
    assert "unavailable" in (await chat("Confirm")).text
    await chat("8201")
    assert "SIP 8201" in (await chat("Confirm")).text
    assert "8200" not in (await chat("Numbers")).text
    assert "8200" in (await chat("Numbers", 3)).text


@pytest.mark.integration
async def test_admin_menu_invite_and_access(chat):
    invitation = await chat("Create invite")
    token = invitation.text.split()[-1]
    result = await chat(f"/register {token}", 2)
    number = result.text.split("\nSIP ")[1].splitlines()[0]
    assert "invitation" in (await chat(f"/register {token}", 4)).text
    await chat("Revoke number")
    await chat(number)
    await chat("/cancel")
    assert number in (await chat("Numbers", 2)).text.splitlines()[1]
    await chat("Revoke number")
    await chat(number)
    assert (await chat("Confirm")).text == "OK"
    assert (await chat("Numbers", 2)).text == NO_ACCOUNT
    for action in ("Block", "Unblock"):
        await chat(action)
        await chat("2")
        assert (await chat("Confirm")).text == "OK"
    assert "SIP 2999" in (await chat("/assign 2 2999")).text


@pytest.mark.integration
async def test_menu_pages(chat, db):
    async with db.begin() as conn:
        await conn.execute(text("INSERT INTO members(id) VALUES(1)"))
        await conn.execute(
            text(
                "INSERT INTO extensions(number,owner,digest) SELECT n::text,1,'test' FROM generate_series(2000,2025) n"
            )
        )
    for action in ("All numbers", "Numbers", "Directory", "My devices"):
        first = await chat(action)
        assert "2025" not in first.text
        assert "Next ›" in buttons(first)
        last = await chat("Next ›")
        assert "2025" in last.text
        assert "‹ Previous" in buttons(last)
        assert (await chat("‹ Previous")).text == first.text
