import pytest

from app.clients.platform_client import HttpPlatformClient
from app.config import PlatformConfig
from app.models.account import AccountConfig


def _cfg(mock):
    return PlatformConfig.model_validate(
        {
            "platform": {
                "base_http_url": mock["http"],
                "base_ws_url": mock["ws"],
                "channel_login": "demo_channel",
                "room_name": "demo_channel",
            }
        }
    )


@pytest.mark.asyncio
async def test_http_client_reuses_persistent_session(running_mock_server):
    cfg = _cfg(running_mock_server)
    account = AccountConfig(username="viewer01", access_token="token-1")
    client = HttpPlatformClient(
        running_mock_server["http"],
        cfg.platform.client_id,
        account,
        cfg.auth,
        cfg.platform.endpoints,
        cfg.platform.gql_operations,
    )
    await client.open()
    sid = id(client._session)

    assert await client.bootstrap()
    channel = await client.resolve_channel("demo_channel")
    stream = await client.resolve_stream(channel)
    assert stream.is_live is True
    assert stream.broadcast_id == stream.stream_id

    watch = await client.ensure_watch_session()
    assert watch.user_id == "u-01"
    assert watch.client_session_id

    assert id(client._session) == sid
    await client.close()


@pytest.mark.asyncio
async def test_http_client_refresh_path(running_mock_server):
    cfg = _cfg(running_mock_server)
    account = AccountConfig(username="viewer01", access_token="wrong", refresh_token="refresh-1")
    client = HttpPlatformClient(
        running_mock_server["http"],
        cfg.platform.client_id,
        account,
        cfg.auth,
        cfg.platform.endpoints,
        cfg.platform.gql_operations,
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
                "channel_login": "demo_channel",
                "room_name": "demo_channel",
            },
            "auth": {"mode": "cookie"},
        }
    )
    account = AccountConfig(username="viewer01", access_token="ignored", session_cookie="cookie-1")
    client = HttpPlatformClient(
        running_mock_server["http"],
        cfg.platform.client_id,
        account,
        cfg.auth,
        cfg.platform.endpoints,
        cfg.platform.gql_operations,
    )
    await client.open()

    assert await client.bootstrap()
    await client.close()


@pytest.mark.asyncio
async def test_http_client_watch_event_uses_required_headers(running_mock_server):
    cfg = _cfg(running_mock_server)
    account = AccountConfig(username="viewer01", access_token="token-1")
    client = HttpPlatformClient(
        running_mock_server["http"],
        cfg.platform.client_id,
        account,
        cfg.auth,
        cfg.platform.endpoints,
        cfg.platform.gql_operations,
    )
    await client.open()
    assert await client.bootstrap()

    channel = await client.resolve_channel("demo_channel")
    stream = await client.resolve_stream(channel)
    await client.send_minute_watched(channel, stream)

    events = running_mock_server["app"]["state"].auth_validate_events
    with_client = [e for e in events if e["client_session"] and e["device_id"]]
    assert with_client
    await client.close()
