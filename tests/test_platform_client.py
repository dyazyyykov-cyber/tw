import pytest

from app.clients.platform_client import HttpPlatformClient
from app.config import PlatformConfig
from app.models.account import AccountConfig


@pytest.mark.asyncio
async def test_http_client_reuses_persistent_session(running_mock_server):
    cfg = PlatformConfig.model_validate(
        {
            "platform": {
                "base_http_url": running_mock_server["http"],
                "base_ws_url": running_mock_server["ws"],
                "channel_name": "demo_channel",
                "room_name": "demo_channel",
            }
        }
    )
    account = AccountConfig(username="viewer01", access_token="token-1")
    client = HttpPlatformClient(
        running_mock_server["http"], account, cfg.auth, cfg.platform.endpoints
    )
    await client.open()
    session_id_before = id(client._session)

    assert await client.bootstrap()
    _ = await client.resolve_channel("demo_channel", "demo_channel")
    _ = await client.resolve_stream("channel-demo-1")

    assert id(client._session) == session_id_before
    await client.close()


@pytest.mark.asyncio
async def test_http_client_refresh_path(running_mock_server):
    cfg = PlatformConfig.model_validate(
        {
            "platform": {
                "base_http_url": running_mock_server["http"],
                "base_ws_url": running_mock_server["ws"],
                "channel_name": "demo_channel",
                "room_name": "demo_channel",
            }
        }
    )
    account = AccountConfig(username="viewer01", access_token="wrong", refresh_token="refresh-1")
    client = HttpPlatformClient(
        running_mock_server["http"], account, cfg.auth, cfg.platform.endpoints
    )
    await client.open()

    assert await client.bootstrap()
    assert account.access_token == "token-1"
    await client.close()


@pytest.mark.asyncio
async def test_http_client_cookie_auth_mode(running_mock_server):
    cfg = PlatformConfig.model_validate(
        {
            "platform": {
                "base_http_url": running_mock_server["http"],
                "base_ws_url": running_mock_server["ws"],
                "channel_name": "demo_channel",
                "room_name": "demo_channel",
            },
            "auth": {"mode": "cookie"},
        }
    )
    account = AccountConfig(username="viewer01", access_token="ignored", session_cookie="cookie-1")
    client = HttpPlatformClient(
        running_mock_server["http"], account, cfg.auth, cfg.platform.endpoints
    )
    await client.open()

    assert await client.bootstrap()
    await client.close()
