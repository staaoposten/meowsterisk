import ssl
from unittest.mock import AsyncMock, Mock

import pytest

from bot.doctor import check_tls


async def test_tls_keepalive_at_shutdown(monkeypatch):
    context = ssl.create_default_context()
    monkeypatch.setattr("bot.doctor.ssl.create_default_context", lambda **kw: context)
    writer = Mock()
    writer.get_extra_info.return_value = {"notAfter": "test"}
    error = ssl.SSLError()
    error.reason = "APPLICATION_DATA_AFTER_CLOSE_NOTIFY"
    writer.wait_closed = AsyncMock(side_effect=error)
    connect = AsyncMock(return_value=(None, writer))
    monkeypatch.setattr("bot.doctor.asyncio.open_connection", connect)
    await check_tls("pbx.test", 5061)
    connect.assert_awaited_once_with(
        "manager", 5061, ssl=context, server_hostname="pbx.test"
    )
    writer.close.assert_called_once()
    error.reason = "OTHER"
    with pytest.raises(ssl.SSLError):
        await check_tls("pbx.test", 5061)
    connect.side_effect = ssl.SSLCertVerificationError()
    with pytest.raises(ssl.SSLCertVerificationError):
        await check_tls("pbx.test", 5061)
