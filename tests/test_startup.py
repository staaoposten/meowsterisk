import asyncio
from unittest.mock import AsyncMock, call

import pytest
from aiogram.exceptions import (
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
    TelegramUnauthorizedError,
)
from aiogram.methods import DeleteWebhook, GetMe

from bot.__main__ import prepare_polling


async def test_telegram_recovers_before_polling(monkeypatch, caplog):
    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)
    bot = AsyncMock()
    bot.me.side_effect = [TelegramServerError(GetMe(), "unavailable")] + [True] * 8
    bot.delete_webhook.side_effect = [
        *[TelegramNetworkError(DeleteWebhook(), "private details") for _ in range(6)],
        TelegramRetryAfter(DeleteWebhook(), "wait", retry_after=83),
        True,
    ]
    await prepare_polling(bot)
    assert sleep.await_args_list == [call(n) for n in (2, 4, 8, 16, 32, 60, 60, 83)]
    assert "private details" not in caplog.text
    assert bot.delete_webhook.await_count == 8


async def test_invalid_token_fails_startup(monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)
    bot = AsyncMock()
    bot.me.side_effect = TelegramUnauthorizedError(GetMe(), "invalid token")
    with pytest.raises(TelegramUnauthorizedError):
        await prepare_polling(bot)
    sleep.assert_not_awaited()
    bot.delete_webhook.assert_not_awaited()
