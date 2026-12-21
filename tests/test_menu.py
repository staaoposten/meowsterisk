from itertools import count

import pytest
from aiogram import Bot
from aiogram.methods import AnswerCallbackQuery, SendMessage
from aiogram.types import Message, Update
from sqlalchemy import text

from bot.__main__ import create_dispatcher
from bot.commands import dispatch
from bot.menu import main_menu


@pytest.fixture
def settings(monkeypatch):
    monkeypatch.setenv("ADMIN_TELEGRAM_IDS", "1,3")
    monkeypatch.setenv("SIP_HOST", "pbx.test")
    monkeypatch.setenv("SIP_PORT", "5061")
    monkeypatch.setenv("SIP_MODE", "tls")
    monkeypatch.setenv("OPEN_REGISTRATION", "no")


def buttons(markup):
    return {b.callback_data: b.text for row in markup.inline_keyboard for b in row}


def test_menu_roles():
    assert set(buttons(main_menu(False, False))) == {"mine", "test"}
    assert buttons(main_menu(False, True))["register"] == "Add my number"
    assert buttons(main_menu(True, True))["assign"] == "Назначить номер"


@pytest.fixture
def chat(settings, db):
    """Run real Telegram updates through aiogram with a local transport."""
    dispatcher = create_dispatcher()
    ids = count(1)
    sent = []

    async def transport(bot, method, **kwargs):
        if isinstance(method, AnswerCallbackQuery):
            return True
        assert isinstance(method, SendMessage)
        assert method.protect_content
        reply = Message(
            message_id=next(ids),
            date=1,
            chat={"type": "private", "id": method.chat_id},
            text=method.text,
            reply_markup=method.reply_markup,
        )
        sent.append(reply)
        return reply

    bot = Bot("100:fake", session=transport)

    async def send(value, uid=1, *, on=None):
        sender = {
            "id": uid,
            "first_name": "User",
            "is_bot": False,
            "language_code": "en",
        }
        index = next(ids)
        if value.startswith("@"):
            event = {
                "callback_query": {
                    "id": str(index),
                    "from": sender,
                    "chat_instance": "private",
                    "message": on or sent[-1],
                    "data": value[1:],
                }
            }
        else:
            event = {
                "message": {
                    "message_id": index,
                    "date": 1,
                    "from": sender,
                    "text": value,
                    "chat": {"type": "private", "id": uid},
                }
            }
        before = len(sent)
        await dispatcher.feed_update(bot, Update(update_id=index, **event), db=db)
        return sent[-1] if len(sent) > before else None

    return send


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
    menu = await chat("/menu")
    assert "register" in buttons(menu.reply_markup)
    await chat("@register")
    assert "four digits" in (await chat("9999")).text
    confirm = await chat("8500")
    assert "8500" in confirm.text
    assert "8500" not in (await chat("/mine", 2)).text
    assert await chat("@confirm", 2, on=confirm) is None
    result = await chat("@confirm", on=confirm)
    assert "SIP 8500" in result.text
    assert "Save this password" in result.text
    await chat("@register")
    random = await chat("@random")
    assert await chat("@confirm", on=confirm) is None
    assert "SIP " in (await chat("@confirm", on=random)).text
    assert await chat("@confirm", on=random) is None

    await chat("@assign")
    assert "Telegram ID" in (await chat("not an ID")).text
    await chat("2")
    await chat("8500")
    retry = await chat("@confirm")
    assert "unavailable" in retry.text
    assert "Telegram ID 2" in retry.text
    assert "random" in buttons(retry.reply_markup)
    await chat("@random")
    assert "Telegram ID 2" in (await chat("@confirm")).text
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
    await chat("/lang ru", 3)
    assert "Введите" in (await chat("@assign", 3)).text
    await chat("2", 3)
    await chat("7777", 3)
    await chat("@cancel", 3)
    assert "7777" not in (await chat("/mine", 2)).text
    assert await chat("@register", 2) is None
    assert await chat("@assign", 2) is None
    await chat("@assign", 3, on=await chat("/menu", 3))
    await chat("2", 3)
    await chat("7777", 3)
    assert "Сохраните" in (await chat("@confirm", 3)).text
    assert "7777" in (await chat("/mine", 2)).text
    await chat("/menu")
    await chat("@manage")
    await chat("@block")
    await chat("3")
    await chat("@confirm")
    assert "заблокирован" in (await chat("/register", 3)).text
    assert "заблокирован" in (await chat("@register", 3)).text
    assert "blocked" in (await chat("/assign 3 8888")).text


@pytest.mark.integration
async def test_two_admins_choose_same_number(chat):
    await chat("/menu")
    await chat("@register")
    first = await chat("8200")
    await chat("/menu", 3)
    await chat("@register", 3)
    second = await chat("8200", 3)
    assert "SIP 8200" in (await chat("@confirm", 3, on=second)).text
    assert "unavailable" in (await chat("@confirm", on=first)).text
    await chat("8201")
    assert "SIP 8201" in (await chat("@confirm")).text
    assert "8200" not in (await chat("/mine")).text
    assert "8200" in (await chat("/mine", 3)).text


@pytest.mark.integration
async def test_admin_menu_invite_and_access(chat):
    await chat("/start")
    invitation = await chat("@invite")
    token = invitation.text.split()[-1]
    result = await chat(f"/register {token}", 2)
    number = result.text.split("\nSIP ")[1].splitlines()[0]
    assert "invitation" in (await chat(f"/register {token}", 4)).text
    await chat("/menu")
    await chat("@revoke")
    await chat(number)
    await chat("/cancel")
    assert number in (await chat("/mine", 2)).text.splitlines()[1]
    await chat("/menu")
    await chat("@revoke")
    await chat(number)
    assert (await chat("@confirm")).text == "OK"
    assert number not in (await chat("/mine", 2)).text.splitlines()[1]
    await chat("/menu")
    await chat("@block")
    await chat("2")
    assert (await chat("@confirm")).text == "OK"
    await chat("@unblock")
    await chat("2")
    assert (await chat("@confirm")).text == "OK"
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
    await chat("/menu")
    for action in ("accounts", "mine"):
        first = await chat("@" + action)
        assert "2025" not in first.text
        assert action + ":2" in buttons(first.reply_markup)
        last = await chat("@" + action + ":2")
        assert "2025" in last.text
        assert action + ":1" in buttons(last.reply_markup)
